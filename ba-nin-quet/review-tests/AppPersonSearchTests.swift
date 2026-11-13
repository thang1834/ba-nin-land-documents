import AppKit
import CoreGraphics
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả có chữ, tên giả.
/// Không xuất, không mở bảng chọn file, không lấy focus. Lần đọc chữ đầu của tiến trình có thể mất vài chục giây.
///
/// Ô tìm ở thanh bên tìm được hồ sơ theo tên người trên giấy tờ (tên trên căn cước, tên chủ sử dụng trên GCN), gõ có dấu
/// hay không dấu, một phần tên, ở hồ sơ đang làm lẫn lô đã mở và thư viện đã nhập từ trước khi có tính năng này.
private enum PersonFixture {
    struct Line {
        let text: String
        let x: CGFloat
        let y: CGFloat
        var size: CGFloat = 30
        var font = "Helvetica"
    }

    static func image(width: Int, height: Int, _ lines: [Line]) throws -> CGImage {
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.95, green: 0.95, blue: 0.96, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        for line in lines {
            let attributes: [NSAttributedString.Key: Any] = [
                NSAttributedString.Key(kCTFontAttributeName as String): CTFontCreateWithName(line.font as CFString, line.size, nil),
                NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(gray: 0.05, alpha: 1),
            ]
            c.textPosition = CGPoint(x: line.x, y: line.y)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: line.text, attributes: attributes)), c)
        }
        return try #require(c.makeImage())
    }

    /// Mặt trước căn cước: tên in hoa ở dòng riêng dưới nhãn.
    static func cardFront(_ name: String) throws -> CGImage {
        try image(width: 1200, height: 760, [
            Line(text: "CĂN CƯỚC CÔNG DÂN", x: 400, y: 620, size: 42, font: "Helvetica-Bold"),
            Line(text: "Số / No.: 001090012345", x: 400, y: 550),
            Line(text: "Họ và tên / Full name:", x: 400, y: 480, size: 28),
            Line(text: name, x: 400, y: 425, size: 42, font: "Helvetica-Bold"),
            Line(text: "Ngày sinh / Date of birth: 01/01/1990", x: 400, y: 360, size: 28),
        ])
    }

    /// Mặt sau: chỉ có dòng mã, tên không dấu.
    static func cardBack(_ code: String) throws -> CGImage {
        try image(width: 1200, height: 760, [
            Line(text: "Ngày, tháng, năm / Date, month, year: 01/01/2021", x: 120, y: 600, size: 26),
            Line(text: "IDVNM0900123459001090012345<<8", x: 120, y: 220, size: 38, font: "Menlo-Regular"),
            Line(text: "9001014M3001017VNM<<<<<<<<<<<6", x: 120, y: 150, size: 38, font: "Menlo-Regular"),
            Line(text: code, x: 120, y: 80, size: 38, font: "Menlo-Regular"),
        ])
    }

    /// Bìa GCN: tên chủ sử dụng sau "Ông", số seri ở góc.
    static func deed(owner: String, serial: String) throws -> CGImage {
        try image(width: 1654, height: 2339, [
            Line(text: "GIẤY CHỨNG NHẬN", x: 450, y: 1950, size: 76, font: "Helvetica-Bold"),
            Line(text: "QUYỀN SỬ DỤNG ĐẤT", x: 520, y: 1860, size: 52),
            Line(text: "I. Người sử dụng đất, chủ sở hữu nhà ở", x: 170, y: 1600, size: 36, font: "Helvetica-Bold"),
            Line(text: "Ông: \(owner), sinh năm 1960", x: 170, y: 1500, size: 36),
            Line(text: serial, x: 1200, y: 170, size: 52, font: "Helvetica-Bold"),
        ])
    }

    static func payload(_ image: CGImage) throws -> PagePayload {
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return PagePayload(jpeg: data as Data, width: image.width, height: image.height)
    }

    /// PDF nhiều trang như bản xuất.
    static func pdf(_ images: [CGImage], to url: URL) throws {
        let data = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: nil, nil))
        for image in images {
            var box = CGRect(x: 0, y: 0, width: CGFloat(image.width) * 0.5, height: CGFloat(image.height) * 0.5)
            context.beginPage(mediaBox: &box)
            context.draw(image, in: box)
            context.endPage()
        }
        context.closePDF()
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try (data as Data).write(to: url)
    }
}

@MainActor private var startupFinished = false

@Suite(.serialized) struct AppPersonSearchTests {
    private let base = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-person-search-\(UUID().uuidString)")

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var defaults = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        defaults["exportFolder"] = root + "/Export"
        UserDefaults.standard.setVolatileDomain(defaults, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !startupFinished {
            try await settle(seconds: 15) { model.selection != nil }
            await model.reloadLibrary()
            startupFinished = true
        }
        model.searchText = ""
        return model
    }

    /// Đọc chữ chạy ở nền nên chờ theo điều kiện; lần đọc đầu của tiến trình có khi mất tới nửa phút.
    @MainActor private func settle(seconds: Int = 180, _ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(seconds)
        while !condition() {
            try #require(ContinuousClock.now < deadline, "Hết giờ chờ")
            try await Task.sleep(for: .milliseconds(50))
        }
    }

    @MainActor private func files(_ model: AppModel, _ query: String) -> [String] {
        model.documentSearchResults(for: query).map(\.filename)
    }

    private func keys(_ names: [String]) -> Set<String> { Set(names.map { PersonNameKey($0).key }) }

    /// Hồ sơ đang làm: GT có tên trên căn cước, GCN có tên chủ sử dụng.
    @MainActor private func workingCase(_ model: AppModel, holder: String, owner: String, serial: String)
        async throws -> (batch: UUID, caseID: UUID) {
        let store = model.store
        let batch = try await store.createBatch(name: "11.11.26")
        let id = try await store.commit(pages: [PersonFixture.payload(PersonFixture.deed(owner: owner, serial: serial))],
                                        to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [PersonFixture.payload(PersonFixture.cardFront(holder))], to: .gt(batchID: batch.id, caseID: id))
        _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial(serial), status: .confirmed)
        await model.reload()
        return (batch.id, id)
    }

    @MainActor @Test func workingCaseIsFoundByTheNamesOnItsPapers() async throws {
        let model = try await prepare()
        let (batch, id) = try await workingCase(model, holder: "VŨ TRÍ HỘI", owner: "NGUYỄN VĂN AN", serial: "AB 123456")
        let both = ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"]
        try await settle { files(model, "vu tri hoi") == both && files(model, "nguyen van an") == both }

        for query in ["Vũ Trí Hội", "VŨ TRÍ HỘI", "vu tri hoi", "vutrihoi", "tri hoi", "hội", "Vũ Hội", "Nguyễn Văn An", "van an"] {
            #expect(files(model, query) == both, "\(query)")
        }
        #expect(files(model, "hội gt") == ["AB 123456-GT.pdf"], "Một phần tên file, một phần tên người")
        #expect(files(model, "uyen").isEmpty, "Chỉ khớp từ đầu một chữ")
        #expect(files(model, "le thi").isEmpty)
        #expect(files(model, "123456") == both, "Tìm theo số seri vẫn như cũ")

        // Kết quả hiện tên người cạnh số seri: tên trên GT trước, rồi tên chủ sử dụng trên GCN, có dấu.
        let hits = model.documentSearchResults(for: "vu tri hoi")
        for hit in hits {
            #expect(hit.names.map { PersonNameKey($0).key } == ["vutrihoi", "nguyenvanan"], "\(hit.names)")
            #expect(hit.names.allSatisfy(HolderNameParser.hasMarks), "\(hit.names)")
            #expect(hit.source == .batch(batch) && hit.caseID == id)
        }

        // Tên đang tìm đứng đầu, để hàng hẹp không cắt mất nó.
        let owner = try #require(model.documentSearchResults(for: "van an").first)
        #expect(owner.names.map { PersonNameKey($0).key } == ["nguyenvanan", "vutrihoi"], "\(owner.names)")

        // Gõ vào ô tìm rồi chọn kết quả là mở đúng hồ sơ và đúng loại giấy.
        model.searchText = "Vũ Trí Hội"
        #expect(model.isSearching)
        let gt = try #require(model.documentSearchResults(for: model.searchText).first { $0.kind == .gt })
        model.selectDocumentRows([.file(gt)])
        #expect(model.selection == .batch(batch) && model.selectedCase == id && model.viewedKind == .gt)
        #expect(model.searchDocument == gt)
        model.searchText = ""
    }

    /// Chụp lại GT của người khác: tên cũ không còn tìm ra hồ sơ này, tên mới thì có.
    @MainActor @Test func recapturedPageIsReadAgain() async throws {
        let model = try await prepare()
        let (batch, id) = try await workingCase(model, holder: "PHAN THỊ MAI", owner: "ĐỖ VĂN HÙNG", serial: "CD 654321")
        try await settle { !files(model, "phan thi mai").isEmpty }
        let record = try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
        let gtPage = try #require(record.gtPages.first)
        _ = try await model.store.replacePage(batchID: batch, caseID: id, kind: .gt, pageID: gtPage.id,
                                              image: PersonFixture.payload(PersonFixture.cardFront("LÊ VĂN TÁM")))
        await model.reload()
        try await settle { !files(model, "le van tam").isEmpty }
        #expect(files(model, "phan thi mai").isEmpty)
        #expect(files(model, "do van hung") == ["CD 654321-GCN.pdf", "CD 654321-GT.pdf"], "GCN không đổi thì giữ tên đã đọc")
    }

    /// Lô đã xuất từ trước, mở lại bằng thư mục: tên được đọc bù từ PDF, mặt sau quét trước vẫn ra tên có dấu.
    @MainActor @Test func openedLotIsReadInTheBackground() async throws {
        let model = try await prepare()
        let folder = base.appendingPathComponent("8.11.26am")
        try PersonFixture.pdf([PersonFixture.deed(owner: "TRẦN THỊ BÍCH", serial: "EF 111222")],
                              to: folder.appendingPathComponent("EF 111222-GCN.pdf"))
        try PersonFixture.pdf([PersonFixture.cardBack("HOANG<<VAN<NAM<<<<<<<<<<<<<<<<"), PersonFixture.cardFront("HOÀNG VĂN NAM")],
                              to: folder.appendingPathComponent("EF 111222-GT.pdf"))
        model.open([folder])
        try await settle(seconds: 30) { model.lots.contains { $0.folder == folder && !$0.verifying } }
        let both = ["EF 111222-GCN.pdf", "EF 111222-GT.pdf"]
        try await settle { files(model, "hoang van nam") == both && files(model, "tran thi bich") == both }
        let hit = try #require(model.documentSearchResults(for: "Hoàng Văn Nam").first)
        #expect(hit.source == .report(folder) && hit.reportID == "EF111222")
        #expect(keys(hit.names) == ["hoangvannam", "tranthibich"], "\(hit.names)")
        #expect(hit.names.allSatisfy(HolderNameParser.hasMarks), "Mặt sau chỉ có tên không dấu: phải đọc thêm mặt trước. \(hit.names)")
    }

    /// Thư viện đã nhập từ bản trước: không mở lô vẫn tìm được theo tên, và tên đọc xong được lưu cho lần mở app sau.
    @MainActor @Test func importedLibraryIsSearchableByNameAndRemembered() async throws {
        let model = try await prepare()
        let source = base.appendingPathComponent("nguon/6.11.26pm")
        try PersonFixture.pdf([PersonFixture.deed(owner: "PHẠM MINH ĐỨC", serial: "GH 777888")],
                              to: source.appendingPathComponent("GH 777888-GCN.pdf"))
        try PersonFixture.pdf([PersonFixture.cardFront("BÙI THỊ LAN")], to: source.appendingPathComponent("GH 777888-GT.pdf"))
        _ = try await model.library.importFolder(source)
        await model.reloadLibrary()
        let lot = try #require(model.importedLots.first { $0.name == "6.11.26pm" })
        let both = ["GH 777888-GCN.pdf", "GH 777888-GT.pdf"]
        try await settle { files(model, "pham minh duc") == both && files(model, "bui thi lan") == both }
        let hit = try #require(model.documentSearchResults(for: "Bùi Thị Lan").first)
        #expect(hit.source == .imported(lot.id) && hit.reportID == "GH777888")
        #expect(model.importedReports[lot.id] == nil, "Tìm không được mở lô")

        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let saved = URL(fileURLWithPath: root).appendingPathComponent("Names.json")
        try await settle(seconds: 30) {
            let reopened = HolderNameIndex(url: saved)
            return lot.files.allSatisfy { reopened.names(for: HolderNameIndex.key(sha256: $0.sha256)) != nil }
        }
        let reopened = HolderNameIndex(url: saved)
        let gt = try #require(lot.files.first { $0.name == "GH 777888-GT.pdf" })
        #expect(keys(reopened.names(for: HolderNameIndex.key(sha256: gt.sha256)) ?? []) == ["buithilan"])
        #expect(model.holderNames.pending == 0)
    }
}
