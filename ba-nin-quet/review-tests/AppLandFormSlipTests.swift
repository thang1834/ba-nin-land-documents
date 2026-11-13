import AppKit
import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Sheet "Đọc phiếu bằng AI" qua `LandFormSlipModel` với bộ đọc giả và kho khóa giả: không gọi mạng, không đụng Keychain.
/// Ảnh vào sheet là được đọc ngay khi đã có khóa (chưa có khóa thì không gửi gì); mỗi nhà cung cấp một khóa và một model;
/// lỗi hiện bằng câu của bộ đọc.
@MainActor
@Suite(.serialized)
struct AppLandFormSlipTests {
    /// Ghi lại mọi lần bộ đọc giả được gọi.
    final class Calls: @unchecked Sendable {
        struct Call {
            let image: Data
            let provider: ParcelSlipProvider
            let key: String
            let model: String
        }

        private let lock = NSLock()
        private var list: [Call] = []
        private var answer: Result<ParcelSlipReading, Error>
        private var delay: Duration = .zero

        init(_ reading: ParcelSlipReading) { answer = .success(reading) }

        var all: [Call] { lock.withLock { list } }
        func respond(_ result: Result<ParcelSlipReading, Error>) { lock.withLock { answer = result } }
        func wait(_ duration: Duration) { lock.withLock { delay = duration } }

        var reader: LandFormSlipModel.Reader {
            { [self] image, provider, key, model in
                let (result, pause) = lock.withLock { () -> (Result<ParcelSlipReading, Error>, Duration) in
                    list.append(Call(image: image, provider: provider, key: key, model: model))
                    return (answer, delay)
                }
                if pause > .zero { try? await Task.sleep(for: pause) }
                return try result.get()
            }
        }
    }

    private static func reading(unsure: Int = 0, of count: Int = 4) -> ParcelSlipReading {
        ParcelSlipReading(rows: (0..<count).map {
            ParcelSlipRow(sheet: "7", number: "\(10 + $0)", area: "30\($0),5", note: $0 < unsure ? "Số bị tẩy xóa" : "",
                          unsure: $0 < unsure)
        }, holderName: "Trần Thị Mẫu", remarks: unsure > 0 ? "Phiếu có chỗ bị tẩy xóa." : "")
    }

    private func setUp(_ reading: ParcelSlipReading? = nil) -> (LandFormSlipModel, Calls) {
        LandFormBed.freshSettings()
        let calls = Calls(reading ?? Self.reading())
        return (LandFormSlipModel(reader: calls.reader), calls)
    }

    private func finished(_ model: LandFormSlipModel) async throws {
        try await LandFormBed.wait("đọc xong") { !model.isReading }
    }

    @Test func theImageIsReadAsSoonAsItArrivesWhenThereIsAKey() async throws {
        let (model, calls) = setUp()
        let photo = LandFormBed.slipPhoto()
        #expect(model.provider == .claude)
        // Chưa có khóa: có ảnh mà không gửi gì; đổi nhà cung cấp, đổi model cũng không.
        #expect(model.load(image: photo))
        #expect(model.picture != nil)
        model.provider = .openAI
        model.provider = .claude
        model.modelChoice = .stronger
        model.modelChoice = .saver
        try await Task.sleep(for: .milliseconds(150))
        #expect(calls.all.isEmpty, "chưa có khóa thì ảnh không rời máy")
        #expect(model.phase == .idle)

        // Nhập khóa: ảnh đang chờ được đọc luôn, khỏi bấm Đọc.
        model.saveKey("  khoa-claude-gia  ")
        #expect(model.hasKey)
        #expect(model.isReading)
        model.read()                                               // bấm thêm lúc đang đọc: không gửi lần hai
        try await finished(model)
        let sent = calls.all
        #expect(sent.count == 1)
        #expect(sent.first?.image == photo, "gửi đúng ảnh đã chọn, nguyên dữ liệu")
        #expect(sent.first?.provider == .claude)
        #expect(sent.first?.key == "khoa-claude-gia", "khóa được gọn khoảng trắng hai đầu")
        #expect(sent.first?.model == ParcelSlipProvider.claude.defaultModel, "mặc định là loại tiết kiệm")
        #expect(model.phase == .done)
        #expect(model.rows.count == 4)
        #expect(model.holderName == "Trần Thị Mẫu")
        #expect(!model.suggestsStronger)

        // Không phải ảnh thì không nhận, không gửi; ảnh đang có giữ nguyên.
        #expect(!model.load(image: Data("không phải ảnh".utf8)))
        #expect(model.image == photo)
        #expect(calls.all.count == 1)
        // Ảnh mới: kết quả của ảnh cũ bị bỏ, ảnh mới được đọc ngay.
        let other = LandFormBed.cardPhoto("ANH KHAC")
        #expect(model.load(image: other))
        #expect(model.isReading)
        try await finished(model)
        #expect(calls.all.count == 2)
        #expect(calls.all.last?.image == other)
        #expect(model.rows.count == 4)
    }

    /// Sheet nhớ lần trước lấy ảnh phiếu bằng gì: chụp bằng iPhone (hay chưa lần nào) thì lần sau mở sheet là mở camera
    /// iPhone; file, dán, kéo thả, điện thoại qua mã QR hay bấm mà không thấy iPhone thì thôi. Ảnh về là hết chờ iPhone.
    @Test func theSheetRemembersWhetherSlipsComeFromTheIPhone() throws {
        let (model, _) = setUp()
        #expect(LandFormAISettings.slipByIPhone, "mặc định: chụp bằng iPhone")
        #expect(!model.opensCamera && !model.claimCamera(), "chỉ mở camera khi được bảo")
        model.opensCamera = true
        #expect(model.claimCamera())
        #expect(!model.claimCamera(), "một lần")

        model.cameraPresented(true)
        #expect(model.waitsForPhone)
        #expect(LandFormAISettings.slipByIPhone)
        model.cameraPresented(false)
        #expect(!model.waitsForPhone)
        #expect(!LandFormAISettings.slipByIPhone, "không thấy iPhone: lần sau không tự mở")

        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-slip-\(UUID().uuidString)"))
        defer { board.releaseGlobally() }
        board.clearContents()
        board.setData(LandFormBed.slipPhoto(), forType: NSPasteboard.PasteboardType("public.jpeg"))
        model.cameraPresented(true)
        #expect(model.take(board))
        #expect(!model.waitsForPhone, "ảnh về là hết chờ")
        #expect(LandFormAISettings.slipByIPhone, "chụp được bằng iPhone: lần sau lại tự mở")

        #expect(model.paste(from: board))
        #expect(!LandFormAISettings.slipByIPhone, "dán ảnh")
        LandFormAISettings.slipByIPhone = true
        #expect(model.load(other: LandFormBed.slipPhoto()))
        #expect(!LandFormAISettings.slipByIPhone, "kéo thả hay điện thoại qua mã QR")
        LandFormAISettings.slipByIPhone = true
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("phieu-\(UUID().uuidString).jpg")
        try LandFormBed.slipPhoto().write(to: file)
        defer { try? FileManager.default.removeItem(at: file) }
        #expect(model.load(file: file))
        #expect(!LandFormAISettings.slipByIPhone, "chọn file")

        // Ảnh hỏng không đổi gì.
        LandFormAISettings.slipByIPhone = true
        #expect(!model.load(other: Data("không phải ảnh".utf8)))
        #expect(LandFormAISettings.slipByIPhone)
    }

    @Test func withoutAKeyReadAsksForOneAndSendsNothing() async throws {
        let (model, calls) = setUp()
        model.load(image: LandFormBed.slipPhoto())
        #expect(!model.hasKey)
        #expect(!model.editsKey)
        model.read()
        #expect(model.editsKey, "chưa có khóa thì mở ô nhập khóa")
        #expect(!model.isReading)
        try await Task.sleep(for: .milliseconds(100))
        #expect(calls.all.isEmpty)
        // Nhập khóa rồi đọc được; xóa khóa thì lại không gọi.
        model.saveKey("khoa-gia")
        #expect(model.hasKey)
        #expect(!model.editsKey)
        model.read()
        try await finished(model)
        #expect(calls.all.count == 1)
        model.removeKey()
        #expect(!model.hasKey)
        model.read()
        try await Task.sleep(for: .milliseconds(100))
        #expect(calls.all.count == 1)
        // Chưa chọn ảnh thì Đọc không làm gì.
        let (empty, none) = setUp()
        empty.saveKey("khoa-gia")
        empty.read()
        try await Task.sleep(for: .milliseconds(100))
        #expect(none.all.isEmpty)
    }

    @Test func eachProviderUsesItsOwnKeyAndModel() async throws {
        let (model, calls) = setUp()
        model.saveKey("khoa-claude")
        model.provider = .openAI
        #expect(!model.hasKey, "khóa của Claude không dùng cho ChatGPT")
        model.saveKey("khoa-openai")
        model.modelChoice = .stronger
        // Mỗi nhà một mục riêng trong kho khóa.
        #expect(LandFormBed.vaults[.claude]?.load() == "khoa-claude")
        #expect(LandFormBed.vaults[.openAI]?.load() == "khoa-openai")
        #expect(LandFormBed.vaults[.grok]?.load() == nil)
        #expect(calls.all.isEmpty, "chưa có ảnh thì không có gì để gửi")

        // Ảnh vào: đọc bằng nhà và model đang chọn.
        model.load(image: LandFormBed.slipPhoto())
        try await finished(model)
        #expect(calls.all.count == 1)
        #expect(calls.all.last?.provider == .openAI)
        #expect(calls.all.last?.key == "khoa-openai")
        #expect(calls.all.last?.model == ParcelSlipProvider.openAI.strongerModel)

        model.provider = .claude
        #expect(model.hasKey)
        #expect(model.modelChoice == .saver, "lựa chọn model là của từng nhà")
        model.read()
        try await finished(model)
        #expect(calls.all.last?.provider == .claude)
        #expect(calls.all.last?.key == "khoa-claude")
        #expect(calls.all.last?.model == ParcelSlipProvider.claude.defaultModel)

        // Nhà chưa có khóa: không gọi.
        model.provider = .grok
        #expect(!model.hasKey)
        model.read()
        try await Task.sleep(for: .milliseconds(100))
        #expect(calls.all.count == 2)
        #expect(model.editsKey)
    }

    @Test func providerAndModelAreRememberedAndTheNoticeNamesTheCompany() async throws {
        let (model, calls) = setUp()
        #expect(model.sendNotice == "Ảnh này sẽ được gửi tới Anthropic để đọc.")
        model.provider = .openAI
        #expect(model.sendNotice == "Ảnh này sẽ được gửi tới OpenAI để đọc.")
        model.provider = .grok
        #expect(model.sendNotice == "Ảnh này sẽ được gửi tới xAI để đọc.")
        model.modelChoice = .stronger
        let defaults = LandFormAISettings.defaults
        #expect(defaults.string(forKey: "parcelSlipProvider") == "grok")
        #expect(defaults.string(forKey: "parcelSlipModel.grok") == ParcelSlipProvider.grok.strongerModel)
        #expect((defaults.string(forKey: "parcelSlipModel.claude") ?? "") == "", "rỗng là loại tiết kiệm mặc định")

        // Mở sheet lần sau: đúng nhà và đúng model đã chọn.
        let reopened = LandFormSlipModel(reader: calls.reader)
        #expect(reopened.provider == .grok)
        #expect(reopened.modelChoice == .stronger)
        #expect(reopened.modelName == ParcelSlipProvider.grok.strongerModel)

        // "Khác…": tên model tự gõ, cũng được nhớ và được dùng khi gọi.
        reopened.provider = .claude
        #expect(reopened.modelChoice == .saver)
        reopened.modelChoice = .other
        #expect(reopened.modelName == ParcelSlipProvider.claude.defaultModel, "chưa gõ tên thì vẫn là loại tiết kiệm")
        reopened.customModel = " claude-ten-moi-1 "
        #expect(defaults.string(forKey: "parcelSlipModel.claude") == "claude-ten-moi-1")
        let third = LandFormSlipModel(reader: calls.reader)
        #expect(third.provider == .claude)
        #expect(third.modelChoice == .other)
        #expect(third.customModel == "claude-ten-moi-1")
        third.load(image: LandFormBed.slipPhoto())
        third.saveKey("khoa-claude")
        third.read()
        try await finished(third)
        #expect(calls.all.last?.model == "claude-ten-moi-1")
        // Gõ đúng tên loại tiết kiệm thì lưu là rỗng (mặc định), không kẹt ở tên cũ khi mặc định đổi.
        third.customModel = ParcelSlipProvider.claude.defaultModel
        #expect(defaults.string(forKey: "parcelSlipModel.claude") == "")

        // Khóa không bao giờ nằm trong UserDefaults.
        let everything = defaults.dictionaryRepresentation().values.map { "\($0)" }.joined(separator: " ")
        #expect(!everything.contains("khoa-claude"))
    }

    @Test func aDoubtfulReadingOffersTheStrongerModelOnce() async throws {
        let (model, calls) = setUp(Self.reading(unsure: 2))
        model.load(image: LandFormBed.slipPhoto())
        model.saveKey("khoa-gia")
        model.read()
        try await finished(model)
        #expect(model.phase == .done)
        #expect(model.suggestsStronger, "từ một nửa số dòng chưa chắc thì mời đọc lại bằng loại kỹ hơn")
        #expect(calls.all.last?.model == ParcelSlipProvider.claude.defaultModel)

        model.read(stronger: true)
        try await finished(model)
        #expect(calls.all.count == 2)
        #expect(calls.all.last?.model == ParcelSlipProvider.claude.strongerModel)
        #expect(!model.suggestsStronger, "đã là loại kỹ hơn thì không mời nữa")
        #expect(model.modelChoice == .saver, "đọc lại một lần không đổi lựa chọn đã lưu")
        #expect(LandFormAISettings.model(for: .claude) == "")
        model.read()
        try await finished(model)
        #expect(calls.all.last?.model == ParcelSlipProvider.claude.defaultModel)

        // Ít dòng chưa chắc thì không mời.
        calls.respond(.success(Self.reading(unsure: 1)))
        model.read()
        try await finished(model)
        #expect(!model.suggestsStronger)
        // Kết quả không đọc được: mời đọc lại bằng loại kỹ hơn.
        calls.respond(.failure(ParcelSlipReader.Failure.unreadable("kết quả bị cắt")))
        model.read()
        try await finished(model)
        #expect(model.phase == .failed(ParcelSlipReader.Failure.unreadable("kết quả bị cắt").message(for: .claude)))
        #expect(model.suggestsStronger)
        // Không thấy dòng nào cũng vậy.
        calls.respond(.success(ParcelSlipReading(rows: [])))
        model.read()
        try await finished(model)
        #expect(model.suggestsStronger)
        #expect(model.rows.isEmpty)
        if case .failed = model.phase {} else { Issue.record("không thấy dòng nào phải báo rõ, đang là \(model.phase)") }
    }

    @Test func failuresAreShownInTheReadersOwnWords() async throws {
        let (model, calls) = setUp()
        model.load(image: LandFormBed.slipPhoto())
        model.saveKey("khoa-gia")
        let failures: [ParcelSlipReader.Failure] = [.rejectedKey, .refused, .rateLimited, .network("mất kết nối"), .unreadable("JSON sai"),
                                                    .outOfCredit("Anthropic")]
        for failure in failures {
            calls.respond(.failure(failure))
            model.editsKey = false
            model.read()
            try await finished(model)
            #expect(model.phase == .failed(failure.message(for: .claude)), "\(failure)")
            #expect(model.editsKey == (failure == .rejectedKey), "khóa bị từ chối thì mở lại ô nhập khóa")
            #expect(model.rows.isEmpty)
        }
        // Câu lỗi nói rõ khóa của nhà nào và tạo khóa ở đâu.
        if case .failed(let text) = model.phase { #expect(text.contains("Anthropic")) }
        calls.respond(.failure(ParcelSlipReader.Failure.rejectedKey))
        model.provider = .grok
        model.saveKey("khoa-grok")
        model.read()
        try await finished(model)
        #expect(model.phase == .failed(ParcelSlipReader.Failure.rejectedKey.message(for: .grok)))
        if case .failed(let text) = model.phase { #expect(text.contains("Grok") && text.contains("console.x.ai")) }
        // Lượt đọc bị hủy từ bên dưới (mạng báo hủy) không hiện thành lỗi.
        calls.respond(.failure(CancellationError()))
        model.read()
        try await finished(model)
        #expect(model.phase == .idle)
        model.provider = .claude
        // Lỗi rồi đọc lại được.
        calls.respond(.success(Self.reading()))
        model.read()
        try await finished(model)
        #expect(model.phase == .done)
        #expect(model.rows.count == 4)
    }

    @Test func cancellingDropsTheAnswerThatComesLate() async throws {
        let (model, calls) = setUp()
        model.load(image: LandFormBed.slipPhoto())
        model.saveKey("khoa-gia")
        calls.wait(.milliseconds(300))
        model.read()
        #expect(model.isReading)
        // Bấm Đọc lần nữa lúc đang đọc: không gửi thêm.
        model.read()
        model.cancel()
        #expect(model.phase == .idle)
        try await Task.sleep(for: .milliseconds(600))
        #expect(model.rows.isEmpty, "kết quả của lượt đã hủy không được hiện")
        #expect(model.phase == .idle)
        #expect(calls.all.count == 1)
    }

    @Test func deliveringPutsTheEditedRowsIntoTheFormWithTheTemplateRow() async throws {
        let (model, _) = setUp()
        model.load(image: LandFormBed.slipPhoto())
        model.saveKey("khoa-gia")
        model.read()
        try await finished(model)
        LandFormDrafts.saveDelay = .seconds(3600)
        var record = CaseRecord()
        record.form = LandFormBed.tableForm(count: 2)
        record.form?.form.fullName = ""
        let draft = LandFormDraft(batchID: UUID(), record: record)
        // Người dùng đối chiếu với ảnh rồi sửa một ô, bỏ một dòng.
        model.rows[1].area = "999,9"
        model.rows.removeLast()
        #expect(model.delivered == 0)
        #expect(model.deliver(to: draft, replacing: false) == 3)
        #expect(model.delivered == 3, "cột nhập biết sheet đóng sau khi đưa dòng")
        let parcels = draft.record.form.filledParcels
        #expect(parcels.count == 5, "thêm vào cuối, giữ hai dòng đang có")
        #expect(parcels[3].area == "999,9")
        #expect(parcels.suffix(3).allSatisfy { $0.address == LandFormBed.address }, "địa chỉ thửa là địa chỉ chung, không xứ đồng")
        #expect(parcels.suffix(3).allSatisfy { $0.landUse == "LUC" && $0.term == "50 năm" }, "áp dòng mẫu của đơn")
        #expect(draft.record.form.fullName == "Trần Thị Mẫu", "ô Họ và tên còn trống thì lấy tên trên phiếu")

        // Thay các dòng đang có; tên người dùng đã gõ thì giữ.
        draft.record.form.fullName = "Lê Văn Mẫu"
        #expect(model.deliver(to: draft, replacing: true) == 3)
        #expect(draft.record.form.filledParcels.count == 3)
        #expect(draft.record.form.fullName == "Lê Văn Mẫu")
    }

    @Test func theKeyFieldStoresAndClearsThroughTheVaultOfItsProvider() throws {
        LandFormBed.freshSettings()
        #expect(LandFormAIKeys.service == "SmartDocScanner.ai")
        #expect(LandFormAIKeys.key(for: .grok) == "")
        try LandFormAIKeys.save("  khoa-grok\n", for: .grok)
        #expect(LandFormAIKeys.key(for: .grok) == "khoa-grok")
        #expect(LandFormAIKeys.key(for: .claude) == "")
        // Lưu khóa rỗng là xóa khóa.
        try LandFormAIKeys.save("   ", for: .grok)
        #expect(LandFormBed.vaults[.grok]?.load() == nil)
        try LandFormAIKeys.save("khoa-grok", for: .grok)
        LandFormAIKeys.clear(for: .grok)
        #expect(LandFormAIKeys.key(for: .grok) == "")
    }

    /// Đường gửi giả cho ca đi qua bộ đọc thật của lõi.
    struct FakeTransport: ParcelSlipTransport {
        let status: Int
        let body: Data

        func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
            (body, HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: "HTTP/1.1", headerFields: nil)!)
        }
    }

    /// Đi qua bộ đọc thật của lõi với đường gửi giả (không có mạng). Tự tắt khi lõi còn là khung. Trả lời mẫu theo đúng
    /// dạng của Claude: khối thinking đứng trước khối text mang JSON theo schema.
    @Test(.enabled(if: !ParcelQuickEntry.parse("7 12 300,5").isEmpty))
    func theSheetReadsThroughTheCoreReaderOverAFakeTransport() async throws {
        LandFormBed.freshSettings()
        let json = #"{"holder_name":"Trần Thị Mẫu","rows":[{"sheet":"7","number":"12","area":"300,5","note":"","unsure":false},{"sheet":"9","number":"3","area":"1.120,4","note":"số thửa mờ","unsure":true}],"remarks":""}"#
        let answer: [String: Any] = ["content": [["type": "thinking", "thinking": "…"], ["type": "text", "text": json]],
                                     "stop_reason": "end_turn"]
        let good = FakeTransport(status: 200, body: try JSONSerialization.data(withJSONObject: answer))
        let model = LandFormSlipModel(reader: { image, provider, key, name in
            try await ParcelSlipReader.read(image: image, provider: provider, apiKey: key, model: name, transport: good)
        })
        model.load(image: LandFormBed.slipPhoto())
        model.saveKey("khoa-gia")
        model.read()
        try await finished(model)
        #expect(model.phase == .done)
        #expect(model.rows.map(\.number) == ["12", "3"])
        #expect(model.rows.last?.unsure == true)
        #expect(model.holderName == "Trần Thị Mẫu")

        let denied = FakeTransport(status: 401, body: Data(#"{"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}"#.utf8))
        let refused = LandFormSlipModel(reader: { image, provider, key, name in
            try await ParcelSlipReader.read(image: image, provider: provider, apiKey: key, model: name, transport: denied)
        })
        refused.load(image: LandFormBed.slipPhoto())
        refused.saveKey("khoa-sai")
        refused.read()
        try await finished(refused)
        #expect(refused.phase == .failed(ParcelSlipReader.Failure.rejectedKey.message(for: .claude)))
        #expect(refused.editsKey)
    }

    // MARK: Model và khóa trong sheet

    /// Nút menu model của sheet (SwiftUI dựng món lúc mở menu; gọi đúng móc của nó để có món mà không hiện menu lên màn hình).
    private func modelMenu(in window: NSWindow) throws -> (NSPopUpButton, NSMenu) {
        let content = try #require(window.contentView)
        let buttons = LandFormBed.subviews(of: content).compactMap { $0 as? NSPopUpButton }
        let button = try #require(buttons.first, "không thấy nút menu model")
        let menu = try #require(button.menu)
        let coordinator = try #require(menu.delegate as? NSObject)
        _ = coordinator.perform(NSSelectorFromString("popUpButtonCell:willShowMenu:"), with: button.cell, with: menu)
        return (button, menu)
    }

    /// Phần tử trợ năng theo nhãn, kèm tooltip.
    private func element(_ label: String, in window: NSWindow) throws -> (node: AnyObject, help: String)? {
        var found: (AnyObject, String)?
        func walk(_ node: AnyObject, _ depth: Int) {
            guard found == nil, depth < 40 else { return }
            if node.accessibilityLabel?() as String? == label {
                found = (node, (node.accessibilityHelp?() as String?) ?? "")
                return
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        walk(try #require(window.contentView), 0)
        return found
    }

    /// Model và khóa nằm gọn một dòng luôn thấy, không còn mục "Tùy chọn" phải mở ra: menu model nói tên model sẽ gọi,
    /// chọn trong menu là đổi và nhớ; nút chìa khóa mở rồi đóng ô khóa.
    @Test func modelAndKeySitInOneVisibleRow() async throws {
        let app = try await LandFormBed.prepare()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let (model, _) = setUp()
        try LandFormAIKeys.save("khoa-gia", for: .claude)
        model.refreshKey()
        let batch = try await LandFormBed.formBatch(app, name: "phieu-model-khoa")
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 1))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        try await LandFormBed.settle(window, ticks: 8)
        #expect(try element("Tùy chọn", in: window) == nil, "không còn mục Tùy chọn phải mở ra")

        let (button, menu) = try modelMenu(in: window)
        #expect(button.title == "Tiết kiệm · claude-haiku-5-5", "nút menu nói mức và tên model sẽ gọi")
        let shown = menu.items.filter { !$0.isHidden }
        #expect(shown.map(\.title) == ["Tiết kiệm · claude-haiku-5-5", "Kỹ hơn · claude-sonnet-5-5 (tốn hơn)", "Model khác…"])
        #expect(shown.map(\.state) == [.on, .off, .off])
        #expect(!shown.contains { $0.isSeparatorItem }, "không có vạch ngăn thừa ở đầu hay cuối menu")
        let help = try #require(try element(button.title, in: window)).help
        #expect(help.contains("tốn hơn"))

        menu.performActionForItem(at: try #require(menu.items.firstIndex { $0.title.hasPrefix("Kỹ hơn") }))
        try await LandFormBed.settle(window, ticks: 8)
        #expect(model.modelChoice == .stronger)
        #expect(LandFormAISettings.model(for: .claude) == "claude-sonnet-5-5", "lựa chọn được nhớ cho lần sau")
        #expect(try modelMenu(in: window).0.title == "Kỹ hơn · claude-sonnet-5-5")

        // Chìa khóa: đã có khóa thì tooltip nói đổi hoặc xóa; bấm mở ô khóa, bấm lần nữa đóng lại.
        let key = try #require(try element("Khóa API", in: window), "thiếu nút chìa khóa")
        #expect(key.help == "Đổi hoặc xóa khóa API của Claude")
        func secureFields() throws -> Int {
            LandFormBed.subviews(of: try #require(window.contentView)).filter { $0 is NSSecureTextField }.count
        }
        #expect(try secureFields() == 0)
        _ = key.node.accessibilityPerformPress?()
        try await LandFormBed.settle(window, ticks: 8)
        #expect(model.editsKey)
        #expect(try secureFields() == 1)
        _ = try #require(try element("Khóa API", in: window)).node.accessibilityPerformPress?()
        try await LandFormBed.settle(window, ticks: 8)
        #expect(!model.editsKey)
        #expect(try secureFields() == 0)

        // Model khác: ô tên model hiện ngay cạnh menu.
        model.modelChoice = .other
        try await LandFormBed.settle(window, ticks: 8)
        #expect(try modelMenu(in: window).0.title == "Model khác")
        let typed = LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSTextField }
            .filter { $0.isEditable && !($0 is NSSecureTextField) && $0.placeholderString == "claude-haiku-5-5" }
        #expect(typed.count == 1, "ô tên model, chữ mờ là model tiết kiệm")
    }
}
