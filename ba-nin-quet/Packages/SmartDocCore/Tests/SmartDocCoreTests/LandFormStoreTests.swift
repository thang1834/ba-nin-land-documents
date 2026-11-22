import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Dữ liệu hư cấu dùng chung cho các bộ test của lô Đơn đăng ký đất đai.
enum LandFormLot {
    static let locality = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "09876",
                                       hamlets: ["Đồng Mẫu", "An Mẫu"])

    static func tempDir() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-form-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    private static func encode(_ image: CGImage, as type: UTType) -> Data {
        let data = NSMutableData()
        let destination = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(destination, image, nil)
        CGImageDestinationFinalize(destination)
        return data as Data
    }

    private static func plain(width: Int, height: Int, gray: CGFloat) -> CGImage {
        let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return context.makeImage()!
    }

    /// Một trang JPEG trơn; `original` kèm ảnh toàn khung như trang đã cắt.
    static func page(width: Int = 400, height: Int = 300, gray: CGFloat = 1, original: Bool = false) -> PagePayload {
        let data = encode(plain(width: width, height: height, gray: gray), as: .jpeg)
        let whole = original ? encode(plain(width: width * 2, height: height * 2, gray: gray), as: .jpeg) : nil
        return PagePayload(jpeg: data, width: width, height: height, original: whole)
    }

    /// Chữ ký PNG: vài nét đen trên nền trong.
    static func signature() -> Data {
        let context = CGContext(data: nil, width: 600, height: 240, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        context.setStrokeColor(CGColor(gray: 0, alpha: 1))
        context.setLineWidth(6)
        context.move(to: CGPoint(x: 30, y: 60))
        for point in [CGPoint(x: 120, y: 200), CGPoint(x: 200, y: 50), CGPoint(x: 300, y: 180), CGPoint(x: 560, y: 160)] {
            context.addLine(to: point)
        }
        context.strokePath()
        return encode(context.makeImage()!, as: .png)
    }

    /// Đơn đất ở đã gõ đủ: mã `CHUACOGIAY_09876_<tờ>_<thửa>`.
    static func record(name: String = "Nguyễn Văn Mẫu", sheet: String = "7", number: String = "10",
                       hamlet: String = "Đồng Mẫu", template: LandFormTemplate = .residential) -> LandFormRecord {
        var form = LandForm(template: template)
        form.fullName = name
        form.idNumber = "001099000001"
        form.address = locality.address(hamlet: "Đồng Mẫu")
        form.phone = "0900000000"
        form.day = 11
        form.month = 11
        form.year = 2026
        let parcel = LandParcel(number: number, sheet: sheet, address: locality.address(hamlet: "Đồng Mẫu"), area: "250,5",
                                landUse: template == .residential ? "ONT" : "LUC", term: "Lâu dài", origin: "Nhận chuyển nhượng")
        if template.hasParcelTable {
            form.parcels = [parcel, LandParcel(number: "11", sheet: sheet, address: parcel.address, area: "120,0",
                                               landUse: "LUC", term: "50 năm", origin: "Nhà nước giao đất không thu tiền")]
        } else {
            form.parcel = parcel
            form.since = "1993"
        }
        return LandFormRecord(form: form, locality: locality, hamlet: hamlet)
    }

    /// Đơn như app vừa mở: mẫu, địa bàn đã nhớ, mã loại đất chọn sẵn, chưa gõ gì.
    static func untouched() -> LandFormRecord {
        var form = LandForm(template: .residential)
        form.parcel.landUse = LandFormTemplate.residential.fixedLandCode ?? ""
        return LandFormRecord(form: form, locality: locality)
    }

    static func manifest(_ root: URL, _ batchID: UUID) -> URL {
        root.appendingPathComponent(batchID.uuidString).appendingPathComponent("manifest.json")
    }

    static func json(_ root: URL, _ batchID: UUID) throws -> [String: Any] {
        let data = try Data(contentsOf: manifest(root, batchID))
        return try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
    }

    static func pageFiles(_ root: URL, _ batchID: UUID) throws -> Set<String> {
        let pages = root.appendingPathComponent(batchID.uuidString).appendingPathComponent("pages")
        return Set(try FileManager.default.contentsOfDirectory(atPath: pages.path))
    }
}

/// Bất biến của hồ sơ đơn trong kho: luôn có `form`, không có seri, trạng thái tên luôn `confirmed`, không bao giờ vào hàng
/// chờ đọc số seri. Lô quét giữ nguyên schema và manifest như trước.
@Suite struct LandFormStoreTests {
    private func lot(_ root: URL? = nil) async throws -> (BatchStore, URL, Batch) {
        let root = try root ?? LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        return (store, root, try await store.createBatch(name: "11.11.26", kind: .landForm))
    }

    /// Mọi hồ sơ của lô, đọc lại từ đĩa, đúng bất biến của hồ sơ đơn.
    private func expectFormInvariant(_ store: BatchStore, _ batchID: UUID, _ step: String) async throws {
        let batch = try await store.batch(batchID)
        #expect(batch.isLandForm && batch.schemaVersion == Batch.landFormSchema, "\(step)")
        for record in batch.cases {
            #expect(record.form != nil, "\(step): mất form")
            #expect(record.serial == nil && record.suggestion == nil, "\(step): có seri")
            #expect(record.serialStatus == .confirmed, "\(step): trạng thái \(record.serialStatus)")
            #expect(!record.awaitsCover, "\(step): chờ bìa")
        }
    }

    // MARK: Gắn form khi tạo

    @Test func everyWayOfOpeningACaseAttachesTheForm() async throws {
        let (store, _, batch) = try await lot()
        let typed = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record())
        let fromGCN = try await store.commit(pages: [LandFormLot.page()], to: .newCase(batchID: batch.id))
        let fromGT = try await store.commit(pages: [LandFormLot.page()], to: .newCaseFromGT(batchID: batch.id))
        let viaAddGCN = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let viaAddGT = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gt, images: [LandFormLot.page()])
        // Lô đơn không bao giờ đòi đọc số seri, kể cả khi trang đầu vào ô Đơn.
        #expect(!fromGCN.needsReading && !fromGT.needsReading)
        let loaded = try await store.batch(batch.id)
        #expect(loaded.cases.map(\.id) == [typed.1, fromGCN.caseID, fromGT.caseID, viaAddGCN.1, viaAddGT.1])
        #expect(loaded.cases[0].form?.form.fullName == "Nguyễn Văn Mẫu")
        // Hồ sơ mở bằng một trang quét mang đơn trống, chờ người dùng gõ.
        #expect(loaded.cases.dropFirst().allSatisfy { $0.form?.isBlank == true && $0.form?.locality == nil })
        #expect(loaded.cases[0].displayName == "CHUACOGIAY_09876_7_10")
        #expect(loaded.cases[1].displayName == "Đơn chưa có tên")
        #expect(loaded.cases.allSatisfy { $0.preferredKind == .gcn })
        try await expectFormInvariant(store, batch.id, "tạo hồ sơ")
    }

    @Test func aTypedSignatureNameIsNotTrustedWhenAddingAForm() async throws {
        let (store, root, batch) = try await lot()
        var record = LandFormLot.record()
        record.signature = "khong-co-that.png"
        let (after, id) = try await store.addFormCase(batchID: batch.id, form: record)
        #expect(after.cases.first { $0.id == id }?.form?.signature == nil)
        // Manifest không trỏ tới file không có, nên mở lại không coi lô là hỏng.
        let reopened = await (try BatchStore(root: root)).loadAll()
        #expect(reopened.damaged.isEmpty && reopened.batches.count == 1)
    }

    // MARK: Không bao giờ chờ đọc qua mọi thao tác trang

    @Test func noPageOperationEverPutsAFormCaseInTheReadingQueue() async throws {
        let (store, _, batch) = try await lot()
        let b = batch.id
        let typed = LandFormLot.record()
        let (_, c) = try await store.addFormCase(batchID: b, form: typed)

        // Thêm trang vào ô Đơn và ô GT.
        var commit = try await store.commit(pages: [LandFormLot.page(original: true), LandFormLot.page()], to: .gcn(batchID: b, caseID: c))
        #expect(!commit.needsReading)
        try await expectFormInvariant(store, b, "thêm Đơn")
        commit = try await store.commit(pages: [LandFormLot.page(), LandFormLot.page()], to: .gt(batchID: b, caseID: c))
        #expect(!commit.needsReading)
        try await expectFormInvariant(store, b, "thêm GT")

        func record() async throws -> CaseRecord { try #require(try await store.batch(b).cases.first { $0.id == c }) }
        var now = try await record()
        let version = now.gcnVersion

        // Chụp lại trang bìa của ô Đơn, theo cả hai đường.
        _ = try await store.replacePage(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[0].id,
                                        image: LandFormLot.page(original: true))
        try await expectFormInvariant(store, b, "chụp lại")
        commit = try await store.commit(pages: [LandFormLot.page(original: true)],
                                        to: .recapture(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[0].id))
        #expect(!commit.needsReading)
        try await expectFormInvariant(store, b, "quét lại")
        now = try await record()
        #expect(now.gcnVersion > version)

        // Cắt lại rồi về ảnh gốc.
        let cropped = try await store.recropPage(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[0].id,
                                                 basedOn: now.gcnPages[0].file, image: LandFormLot.page(width: 300, height: 200))
        #expect(!cropped.needsReading)
        try await expectFormInvariant(store, b, "cắt lại")
        let restored = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[0].id)
        #expect(!restored.needsReading)
        try await expectFormInvariant(store, b, "về ảnh gốc")

        // Sắp xếp: trang hai lên làm bìa.
        now = try await record()
        var move = try await store.reorderPage(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[1].id, to: 0)
        #expect(!move.needsReading)
        try await expectFormInvariant(store, b, "sắp xếp")

        // Chuyển trang Đơn sang GT, rồi GT sang Đơn.
        now = try await record()
        move = try await store.movePages(batchID: b, caseID: c, pageIDs: [now.gcnPages[0].id], from: .gcn)
        #expect(!move.needsReading)
        try await expectFormInvariant(store, b, "chuyển Đơn sang GT")
        now = try await record()
        move = try await store.movePages(batchID: b, caseID: c, pageIDs: [now.gtPages[0].id], from: .gt)
        #expect(!move.needsReading)
        try await expectFormInvariant(store, b, "chuyển GT sang Đơn")

        // Đổi chỗ hai ô, hai lần.
        for step in ["đổi chỗ", "đổi chỗ lại"] {
            move = try await store.swapDocuments(batchID: b, caseID: c)
            #expect(!move.needsReading)
            try await expectFormInvariant(store, b, step)
        }

        // Xoay, làm rõ, giữ khổ trang.
        now = try await record()
        _ = try await store.rotatePage(batchID: b, caseID: c, kind: .gcn, pageID: now.gcnPages[0].id)
        _ = try await store.setEnhancement(.current, batchID: b, caseID: c, kind: .gcn, pageIDs: [now.gcnPages[0].id])
        _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [now.gcnPages[0].id])
        try await expectFormInvariant(store, b, "xoay, làm rõ")

        // Xóa từng trang của ô Đơn cho tới hết: ô trống vẫn không thành "chờ GCN".
        for page in try await record().gcnPages {
            _ = try await store.deletePage(batchID: b, caseID: c, kind: .gcn, pageID: page.id)
            try await expectFormInvariant(store, b, "xóa trang Đơn")
        }
        now = try await record()
        #expect(now.gcnPages.isEmpty && !now.gtPages.isEmpty)
        #expect(now.displayName == "CHUACOGIAY_09876_7_10" && now.preferredKind == .gcn)
        // Trang đầu tiên trở lại ô Đơn trống cũng không đòi đọc.
        commit = try await store.commit(pages: [LandFormLot.page()], to: .gcn(batchID: b, caseID: c))
        #expect(!commit.needsReading)
        _ = try await store.clearGT(batchID: b, caseID: c)
        try await expectFormInvariant(store, b, "bỏ GT")
        // Những gì đã gõ đi nguyên qua mọi thao tác trang.
        now = try await record()
        #expect(now.form == typed)
    }

    @Test func serialsAndReadingsAreRefusedForFormCases() async throws {
        let (store, _, batch) = try await lot()
        let (_, c) = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record())
        _ = try await store.addPages(batchID: batch.id, caseID: c, kind: .gcn, images: [LandFormLot.page()])
        let before = try await store.batch(batch.id)
        let record = try #require(before.cases.first)

        await #expect(throws: SmartDocError.formHasNoSerial) {
            _ = try await store.setSerial(batchID: batch.id, caseID: c, serial: Serial("AB 123456"), status: .confirmed)
        }
        await #expect(throws: SmartDocError.formHasNoSerial) {
            _ = try await store.setSerial(batchID: batch.id, caseID: c, serial: nil, status: .pending)
        }
        let requested = try await store.requestReading(batchID: batch.id, caseID: c)
        #expect(requested == nil)
        for status in [SerialStatus.auto, .suggested, .missing] {
            let applied = try await store.applyReading(batchID: batch.id, caseID: c, gcnVersion: record.gcnVersion,
                                                       serialVersion: record.serialVersion, status: status,
                                                       serial: Serial("AB 123456"), suggestion: Serial("AB 123456"))
            #expect(applied == nil)
        }
        // Không lần nào ghi manifest.
        #expect(try await store.batch(batch.id) == before)
        #expect(SmartDocError.formHasNoSerial.errorDescription?.isEmpty == false)
    }

    /// Kết quả đọc đến muộn cho một hồ sơ đơn bị bỏ kể cả khi manifest (sửa tay hay hỏng) ghi nó đang chờ đọc.
    @Test func aStaleReadingNeverNamesAFormCase() async throws {
        let (store, root, batch) = try await lot()
        let (_, c) = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record())
        _ = try await store.addPages(batchID: batch.id, caseID: c, kind: .gcn, images: [LandFormLot.page()])
        let url = LandFormLot.manifest(root, batch.id)
        let text = String(decoding: try Data(contentsOf: url), as: UTF8.self)
        #expect(text.contains("\"serialStatus\" : \"confirmed\""))
        try Data(text.replacingOccurrences(of: "\"serialStatus\" : \"confirmed\"", with: "\"serialStatus\" : \"pending\"").utf8)
            .write(to: url)
        let record = try #require(try await store.batch(batch.id).cases.first)
        #expect(record.serialStatus == .pending)
        let applied = try await store.applyReading(batchID: batch.id, caseID: c, gcnVersion: record.gcnVersion,
                                                   serialVersion: record.serialVersion, status: .auto,
                                                   serial: Serial("AB 123456"), suggestion: nil)
        #expect(applied == nil)
        #expect(try await store.batch(batch.id).cases.first?.serial == nil)
    }

    // MARK: Chữ ký

    @Test func theSignatureFileSurvivesCleanupAndLeavesWithTheCase() async throws {
        let (store, root, batch) = try await lot()
        let (_, c) = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record())
        let (_, other) = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record(number: "11"))
        let signed = try await store.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        let first = try #require(signed.cases.first { $0.id == c }?.form?.signature)
        #expect(first.hasSuffix(".png"))
        #expect(try LandFormLot.pageFiles(root, batch.id) == [first])
        let signedCase = try #require(signed.cases.first { $0.id == c })
        let unsignedCase = try #require(signed.cases.first { $0.id == other })
        let url = try #require(await store.signatureURL(batchID: batch.id, record: signedCase))
        #expect(try Data(contentsOf: url) == LandFormLot.signature())
        let none = await store.signatureURL(batchID: batch.id, record: unsignedCase)
        #expect(none == nil)

        // Mở lại app: dọn file thừa không được dọn chữ ký; file lạ cạnh nó thì bị dọn.
        let pages = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("pages")
        try Data([1]).write(to: pages.appendingPathComponent("rac.png"))
        let reopened = try BatchStore(root: root)
        let loaded = await reopened.loadAll()
        #expect(loaded.damaged.isEmpty)
        #expect(try LandFormLot.pageFiles(root, batch.id) == [first])

        // Ký lại: file mới thay, file cũ bị xóa.
        let again = try await reopened.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature() + Data([0]))
        let second = try #require(again.cases.first { $0.id == c }?.form?.signature)
        #expect(second != first)
        #expect(try LandFormLot.pageFiles(root, batch.id) == [second])

        // Bỏ chữ ký.
        let cleared = try await reopened.setSignature(batchID: batch.id, caseID: c, png: nil)
        #expect(cleared.cases.first { $0.id == c }?.form?.signature == nil)
        #expect(try LandFormLot.pageFiles(root, batch.id).isEmpty)
        // Bỏ lần nữa không ghi gì.
        let untouched = try await reopened.setSignature(batchID: batch.id, caseID: c, png: nil)
        #expect(untouched.revision == cleared.revision)

        // Xóa hồ sơ (một hồ sơ, rồi cả vùng chọn): chữ ký đi cùng.
        _ = try await reopened.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        _ = try await reopened.setSignature(batchID: batch.id, caseID: other, png: LandFormLot.signature())
        #expect(try LandFormLot.pageFiles(root, batch.id).count == 2)
        _ = try await reopened.deleteCase(batchID: batch.id, caseID: c)
        #expect(try LandFormLot.pageFiles(root, batch.id).count == 1)
        _ = try await reopened.deleteCases(batchID: batch.id, caseIDs: [other])
        #expect(try LandFormLot.pageFiles(root, batch.id).isEmpty)
    }

    @Test func anEmptySignatureIsRefusedAndKeepsTheOldOne() async throws {
        let (store, root, batch) = try await lot()
        let (_, c) = try await store.addFormCase(batchID: batch.id)
        let signed = try await store.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        await #expect(throws: SmartDocError.invalidImage) {
            _ = try await store.setSignature(batchID: batch.id, caseID: c, png: Data())
        }
        let after = try await store.batch(batch.id)
        #expect(after.revision == signed.revision && after.cases == signed.cases)
        #expect(try LandFormLot.pageFiles(root, batch.id).count == 1)
    }

    // MARK: Lưu chữ đã gõ

    @Test func savingTheSameFormDoesNotBumpTheRevision() async throws {
        let (store, root, batch) = try await lot()
        let typed = LandFormLot.record()
        let (created, c) = try await store.addFormCase(batchID: batch.id, form: typed)
        let signed = try await store.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        let bytes = try Data(contentsOf: LandFormLot.manifest(root, batch.id))
        #expect(signed.revision == created.revision + 1)

        // Bản nháp của trình sửa không biết tên file chữ ký: gửi lại đúng chữ cũ thì không ghi gì, chữ ký còn nguyên.
        let same = try await store.setForm(batchID: batch.id, caseID: c, form: typed)
        #expect(same.revision == signed.revision)
        #expect(same.cases.first?.form?.signature == signed.cases.first?.form?.signature)
        #expect(try Data(contentsOf: LandFormLot.manifest(root, batch.id)) == bytes)

        var edited = typed
        edited.form.phone = "0911111111"
        edited.signature = "ten-khac.png"
        let changed = try await store.setForm(batchID: batch.id, caseID: c, form: edited)
        #expect(changed.revision == signed.revision + 1)
        let kept = try #require(changed.cases.first?.form)
        #expect(kept.form.phone == "0911111111")
        #expect(kept.signature == signed.cases.first?.form?.signature)
        #expect(changed.changedSinceExport)
    }

    // MARK: Schema và manifest

    @Test func aFormLotIsWrittenAtSchema10WithItsKind() async throws {
        let (store, root, batch) = try await lot()
        #expect(batch.kind == .landForm && batch.schemaVersion == 10)
        var json = try LandFormLot.json(root, batch.id)
        #expect(json["schemaVersion"] as? Int == 10)
        #expect(json["kind"] as? String == "landForm")
        _ = try await store.addFormCase(batchID: batch.id, form: LandFormLot.record())
        json = try LandFormLot.json(root, batch.id)
        #expect(json["schemaVersion"] as? Int == 10)
        let cases = try #require(json["cases"] as? [[String: Any]])
        #expect(cases.first?["form"] != nil)
        #expect(cases.first?["serialStatus"] as? String == "confirmed")
        #expect(cases.first?["serial"] == nil)
        // Bản 1.0.71 trở về trước đọc tới schema 9: lô đơn bị chúng từ chối nguyên vẹn, không bị coi là hồ sơ chờ GCN.
        #expect(Batch.landFormSchema > Batch.currentSchema && Batch.readableSchema == Batch.landFormSchema)
    }

    /// Lô quét mới và mọi thao tác quen thuộc trên nó không được lên schema 10, và manifest không có khóa nào mới: bản
    /// trước vẫn mở được, và file ghi ra giống hệt bản trước.
    @Test func aScanLotStaysAtSchema9WithNoNewKeys() async throws {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "11.11.26")
        #expect(batch.kind == nil && !batch.isLandForm && batch.schemaVersion == 9 && Batch.currentSchema == 9)
        var json = try LandFormLot.json(root, batch.id)
        #expect(Set(json.keys) == ["cases", "createdAt", "id", "name", "revision", "schemaVersion", "updatedAt"])
        #expect(json["schemaVersion"] as? Int == 9)

        let scan = try await store.commit(pages: [LandFormLot.page(original: true), LandFormLot.page()], to: .newCase(batchID: batch.id))
        #expect(scan.needsReading)
        _ = try await store.commit(pages: [LandFormLot.page().suited(to: .gt), LandFormLot.page()], to: .gt(batchID: batch.id, caseID: scan.caseID))
        _ = try await store.setSerial(batchID: batch.id, caseID: scan.caseID, serial: Serial("AB 123456"), status: .confirmed)
        let pages = try #require(try await store.batch(batch.id).cases.first)
        _ = try await store.setEnhancement(.color5, batchID: batch.id, caseID: scan.caseID, kind: .gt, pageIDs: [pages.gtPages[0].id])
        _ = try await store.markExported(batch.id, revision: 4)
        json = try LandFormLot.json(root, batch.id)
        #expect(json["schemaVersion"] as? Int == 9)
        #expect(Set(json.keys) == ["cases", "createdAt", "exportedAt", "exportedLayout", "exportedRevision", "id", "name",
                                   "revision", "schemaVersion", "updatedAt"])
        let record = try #require((json["cases"] as? [[String: Any]])?.first)
        #expect(Set(record.keys) == ["createdAt", "gcnPages", "gcnVersion", "gtPages", "id", "serial", "serialStatus",
                                     "serialVersion"])
        #expect(!String(decoding: try Data(contentsOf: LandFormLot.manifest(root, batch.id)), as: UTF8.self).contains("landForm"))
    }

    @Test func formCallsAreRefusedInAScanLot() async throws {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "11.11.26")
        let (_, c) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let before = try Data(contentsOf: LandFormLot.manifest(root, batch.id))
        await #expect(throws: SmartDocError.caseNotFound) { _ = try await store.addFormCase(batchID: batch.id) }
        await #expect(throws: SmartDocError.caseNotFound) {
            _ = try await store.setForm(batchID: batch.id, caseID: c, form: LandFormLot.record())
        }
        await #expect(throws: SmartDocError.caseNotFound) {
            _ = try await store.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        }
        #expect(try Data(contentsOf: LandFormLot.manifest(root, batch.id)) == before)
        #expect(try LandFormLot.pageFiles(root, batch.id).count == 1)
        // Hồ sơ quét vẫn chờ đọc số seri như trước nay.
        let record = try #require(try await store.batch(batch.id).cases.first)
        #expect(record.form == nil && record.serialStatus == .pending && record.displayName == "Đang đọc số seri…")
    }

    @Test func thisVersionReadsSchema10AndRefuses11WithoutTouchingFiles() async throws {
        let (store, root, batch) = try await lot()
        let typed = LandFormLot.record()
        let (_, c) = try await store.addFormCase(batchID: batch.id, form: typed)
        _ = try await store.setSignature(batchID: batch.id, caseID: c, png: LandFormLot.signature())
        let pages = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("pages")
        try Data([1]).write(to: pages.appendingPathComponent("khong-trong-manifest.jpg"))
        let before = try LandFormLot.pageFiles(root, batch.id)
        #expect(before.count == 2)

        var json = try LandFormLot.json(root, batch.id)
        json["schemaVersion"] = Batch.readableSchema + 1
        try JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys])
            .write(to: LandFormLot.manifest(root, batch.id))
        let refused = await (try BatchStore(root: root)).loadAll()
        #expect(refused.batches.isEmpty && refused.damaged.count == 1)
        // Lô bị từ chối không được dọn: file lạ cũng còn nguyên.
        #expect(try LandFormLot.pageFiles(root, batch.id) == before)
        await #expect(throws: SmartDocError.unsupportedSchema(11)) { _ = try await store.batch(batch.id) }

        json["schemaVersion"] = Batch.readableSchema
        try JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys])
            .write(to: LandFormLot.manifest(root, batch.id))
        let read = await (try BatchStore(root: root)).loadAll()
        #expect(read.damaged.isEmpty)
        let kept = try #require(read.batches.first?.cases.first?.form)
        #expect(kept.form == typed.form && kept.locality == LandFormLot.locality && kept.hamlet == "Đồng Mẫu")
        #expect(try LandFormLot.pageFiles(root, batch.id) == [try #require(kept.signature)])
    }

    /// Hai loại lô cùng ngày trùng tên là chuyện thường; kho phân biệt bằng mã lô.
    @Test func aScanLotAndAFormLotCanShareAName() async throws {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        let scan = try await store.createBatch(name: "11.11.26")
        let forms = try await store.createBatch(name: "11.11.26", kind: .landForm)
        let loaded = await (try BatchStore(root: root)).loadAll()
        #expect(loaded.batches.count == 2 && loaded.damaged.isEmpty)
        #expect(loaded.batches.first { $0.id == scan.id }?.kind == nil)
        #expect(loaded.batches.first { $0.id == forms.id }?.kind == .landForm)
    }

    // MARK: Dùng lại GT giữa hai loại lô

    @Test func gtIsCopiedBetweenAScanLotAndAFormLot() async throws {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        let scan = try await store.createBatch(name: "11.11.26")
        let forms = try await store.createBatch(name: "11.11.26", kind: .landForm)
        let (_, scanned) = try await store.addPages(batchID: scan.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let (withGT, _) = try await store.addPages(batchID: scan.id, caseID: scanned, kind: .gt,
                                                   images: [LandFormLot.page(gray: 0.9), LandFormLot.page(gray: 0.8)])
        let source = try #require(withGT.cases.first)
        let typed = LandFormLot.record()
        let (_, form) = try await store.addFormCase(batchID: forms.id, form: typed)
        let scanBefore = try Data(contentsOf: LandFormLot.manifest(root, scan.id))

        // GT đã quét ở khu quét dùng lại cho một đơn.
        let copied = try await store.copyGT(fromBatch: scan.id, fromCase: scanned, toBatch: forms.id, toCase: form,
                                            expectedPages: source.gtPages)
        let target = try #require(copied.cases.first)
        #expect(target.gtPages.count == 2 && target.gtCopiedFrom == scanned)
        #expect(Set(target.gtPages.map(\.file)).isDisjoint(with: source.gtPages.map(\.file)))
        for (page, original) in zip(target.gtPages, source.gtPages) {
            let made = await store.pageURL(batchID: forms.id, page: page)
            let from = await store.pageURL(batchID: scan.id, page: original)
            #expect(try Data(contentsOf: made) == Data(contentsOf: from))
        }
        try await expectFormInvariant(store, forms.id, "dùng lại GT")
        #expect(target.form == typed)
        // Lô quét không đổi gì.
        #expect(try Data(contentsOf: LandFormLot.manifest(root, scan.id)) == scanBefore)

        // Và ngược lại: GT của một đơn dùng cho hồ sơ quét cùng người.
        let (_, second) = try await store.addPages(batchID: scan.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let back = try await store.copyGT(fromBatch: forms.id, fromCase: form, toBatch: scan.id, toCase: second)
        let reused = try #require(back.cases.first { $0.id == second })
        #expect(reused.gtPages.count == 2 && reused.form == nil && reused.serialStatus == .pending)
        #expect(back.schemaVersion <= Batch.currentSchema && back.kind == nil)
    }

    // MARK: Đơn trống

    @Test func onlyAnUntouchedFormCountsAsBlank() {
        #expect(LandFormRecord().isBlank)
        #expect(LandFormLot.untouched().isBlank)
        #expect(!LandFormLot.record().isBlank)
        for template in LandFormTemplate.allCases {
            var fresh = LandFormLot.untouched()
            fresh.form.template = template
            #expect(fresh.isBlank, "\(template)")
        }
        // Gõ bất cứ ô nào hay ký là hết trống.
        let edits: [(String, (inout LandFormRecord) -> Void)] = [
            ("họ tên", { $0.form.fullName = "Nguyễn Văn Mẫu" }), ("số", { $0.form.idNumber = "001099000001" }),
            ("địa chỉ", { $0.form.address = "Thôn Đồng Mẫu" }), ("điện thoại", { $0.form.phone = "0900000000" }),
            ("hộp thư", { $0.form.email = "mau@example.com" }), ("thời điểm", { $0.form.since = "1993" }),
            ("thửa", { $0.form.parcel.number = "10" }), ("tờ", { $0.form.parcel.sheet = "7" }),
            ("diện tích", { $0.form.parcel.area = "250,5" }), ("nguồn gốc", { $0.form.parcel.origin = "Nhận chuyển nhượng" }),
            ("giấy tờ", { $0.form.attachments[1] = "Giấy viết tay năm 1993" }), ("chữ ký", { $0.signature = "a.png" }),
        ]
        for (name, edit) in edits {
            var record = LandFormLot.untouched()
            edit(&record)
            #expect(!record.isBlank, "\(name)")
        }
        // Chỉ khoảng trắng thì vẫn là chưa gõ; xóa chữ "CCCD" ghi sẵn cũng vậy.
        var spaces = LandFormLot.untouched()
        spaces.form.fullName = "  \n"
        spaces.hamlet = " "
        spaces.form.attachments = ["", "", ""]
        #expect(spaces.isBlank)
        // Mẫu nhiều thửa: dòng chỉ mang mã loại đất chọn sẵn chưa phải là chữ đã gõ; có số thửa thì là đã gõ.
        var rows = LandFormLot.untouched()
        rows.form.template = .farmMulti
        rows.form.parcels = [LandParcel(landUse: "LUC"), LandParcel()]
        #expect(rows.isBlank)
        rows.form.parcels[1].number = "12"
        #expect(!rows.isBlank)
    }

    @Test func theHamletAndTheAddressFilledFromItDoNotCountAsTyped() {
        // Đơn mới mang sẵn thôn chọn lần trước và địa chỉ theo thôn đó: vẫn là đơn trống, để bỏ không thì được dọn.
        let filled = LandFormLot.locality.address(hamlet: "Đồng Mẫu")
        var fresh = LandFormLot.untouched()
        fresh.hamlet = "Đồng Mẫu"
        #expect(fresh.isBlank)
        fresh.form.address = filled
        fresh.form.parcel.address = "  " + filled + " "
        #expect(fresh.isBlank)
        var many = fresh
        many.form.template = .farmMulti
        many.form.parcels = [LandParcel(address: filled, landUse: "LUC")]
        #expect(many.isBlank)
        // Địa chỉ khác địa chỉ của thôn là chữ người dùng gõ, ở ô nào cũng vậy.
        let other = LandFormLot.locality.address(hamlet: "An Mẫu")
        let edits: [(String, (inout LandFormRecord) -> Void)] = [
            ("địa chỉ người kê khai", { $0.form.address = other }),
            ("địa chỉ thửa", { $0.form.parcel.address = filled + ", xứ đồng Cửa Mẫu" }),
            ("dòng thửa", { $0.form.template = .farmMulti; $0.form.parcels = [LandParcel(address: other)] }),
            ("thôn khác", { $0.hamlet = "An Mẫu" }),
            ("không còn địa bàn", { $0.locality = nil }),
        ]
        for (name, edit) in edits {
            var record = fresh
            edit(&record)
            #expect(!record.isBlank, "\(name)")
        }
    }

    @Test func anEmptySingleParcelAddressIsFilledFromTheTableTheHolderOrTheHamlet() {
        // Người dùng 14/11/2026: "đơn đất ở với đất 1 thửa, địa chỉ thửa đất chưa tự điền". Đơn mới mở bằng mẫu nhiều thửa
        // (mẫu vừa dùng) chỉ điền địa chỉ chung của bảng; đổi sang Đất ở / NN 1 thửa thì ô Địa chỉ thửa đất còn trống.
        let filled = LandFormLot.locality.address(hamlet: "Đồng Mẫu")
        var record = LandFormLot.untouched()
        #expect(record.hamletAddress == "")
        var none = record
        let filledNone = none.fillParcelAddress()                     // chưa thôn, chưa địa chỉ mục 1: không có gì để điền
        #expect(!filledNone && none.form.parcel.address.isEmpty)
        record.hamlet = "Đồng Mẫu"
        #expect(record.hamletAddress == filled)
        for template in [LandFormTemplate.residential, .farmSingle] {
            var single = record
            single.form.template = template
            let done = single.fillParcelAddress()
            #expect(done, "\(template)")
            #expect(single.form.parcel.address == filled, "\(template)")
            #expect(single.isBlank, "\(template)")                   // địa chỉ máy điền không làm đơn thành đã gõ
        }
        // Thứ tự: địa chỉ chung của bảng thửa (vừa đổi từ mẫu nhiều thửa), rồi Địa chỉ mục 1, rồi địa chỉ của thôn.
        var shared = record
        shared.form.address = "Xóm 3, " + filled
        let doneShared = shared.fillParcelAddress(shared: "Xứ đồng Cửa Mẫu, " + filled)
        #expect(doneShared && shared.form.parcel.address == "Xứ đồng Cửa Mẫu, " + filled)
        var holder = record
        holder.form.address = "Xóm 3, " + filled
        let doneHolder = holder.fillParcelAddress(shared: "  ")
        #expect(doneHolder && holder.form.parcel.address == "Xóm 3, " + filled)
        var noHamlet = record
        noHamlet.hamlet = ""
        noHamlet.form.address = "Số 5, đường Mẫu"
        let doneNoHamlet = noHamlet.fillParcelAddress()
        #expect(doneNoHamlet && noHamlet.form.parcel.address == "Số 5, đường Mẫu")
        // Ô đã có chữ người gõ, hay đơn đang ở mẫu nhiều thửa: để nguyên.
        var typed = record
        typed.form.parcel.address = "Xóm Ngoài"
        let doneTyped = typed.fillParcelAddress()
        #expect(!doneTyped && typed.form.parcel.address == "Xóm Ngoài")
        var many = record
        many.form.template = .farmMulti
        let doneMany = many.fillParcelAddress()
        #expect(!doneMany && many.form.parcel.address.isEmpty)
        var noLocality = record
        noLocality.locality = nil
        let doneNoLocality = noLocality.fillParcelAddress()
        #expect(noLocality.hamletAddress == "" && !doneNoLocality)
    }

    @Test func theSingleParcelAddressFollowsTheHolderAddressUntilTypedOver() {
        // Người dùng chốt 14/11/2026: Địa chỉ thửa đất "theo Địa chỉ mục 1", trừ khi đã sửa tay; chạy cả khi chưa chọn thôn.
        func follow(_ record: inout LandFormRecord, to address: String) -> Bool {
            let old = record.form.address
            record.form.address = address
            return record.followHolderAddress(from: old)
        }
        var record = LandFormLot.untouched()                          // Đất ở, chưa chọn thôn, hai ô địa chỉ trống
        var typing = ""
        for character in "Thôn Đông, Xã Mẫu Sơn" {                    // gõ từng chữ: ô thửa theo từng lần đổi
            typing.append(character)
            let followed = follow(&record, to: typing)
            #expect(followed && record.form.parcel.address == typing)
        }
        // Chọn gợi ý thay cả ô; thêm khoảng trắng thừa vẫn coi là đang chép theo.
        let chosen = LandFormLot.locality.address(hamlet: "An Mẫu")
        let followedChoice = follow(&record, to: chosen)
        #expect(followedChoice && record.form.parcel.address == chosen)
        record.form.parcel.address = "  " + chosen + " "
        let followedSpaces = follow(&record, to: "Xóm 3, " + chosen)
        #expect(followedSpaces && record.form.parcel.address == "Xóm 3, " + chosen)
        // Mẫu NN 1 thửa cũng vậy.
        var farm = record
        farm.form.template = .farmSingle
        let followedFarm = follow(&farm, to: chosen)
        #expect(followedFarm && farm.form.parcel.address == chosen)
        // Sửa tay ô thửa: thôi chép theo.
        record.form.parcel.address = "Xứ đồng Cửa Mẫu, " + chosen
        let followedTyped = follow(&record, to: "Thôn Khác")
        #expect(!followedTyped && record.form.parcel.address == "Xứ đồng Cửa Mẫu, " + chosen)
        // Mẫu nhiều thửa: ô một thửa không dùng, không đụng (địa chỉ chung của bảng do màn đơn chép theo).
        var many = LandFormLot.untouched()
        many.form.template = .farmMulti
        let followedMany = follow(&many, to: chosen)
        #expect(!followedMany && many.form.parcel.address.isEmpty)
        #expect(LandForm.isCopy("", of: "x") && LandForm.isCopy(" a  b ", of: "a b") && !LandForm.isCopy("a", of: "b"))
    }

    @Test func theHamletFollowsTheParcelAddress() {
        // Người dùng 22/11/2026: "khi đổi địa chỉ thì nhớ cập nhật cho phiên nhé" (địa chỉ thửa đổi thôn mà ô Thôn giữ nguyên).
        let dongMau = LandFormLot.locality.address(hamlet: "Đồng Mẫu")
        let anMau = LandFormLot.locality.address(hamlet: "An Mẫu")
        #expect(LandFormLot.locality.hamlet(at: "  " + anMau + " ") == "An Mẫu")
        #expect(LandFormLot.locality.hamlet(at: "Xóm 3, " + anMau) == nil)
        #expect(LandFormLot.locality.hamlet(at: "") == nil)

        func edit(_ record: inout LandFormRecord, _ change: (inout LandForm) -> Void) -> Bool {
            let old = record.form.siteAddress
            change(&record.form)
            return record.followSiteAddress(from: old)
        }
        var start = LandFormLot.untouched()
        start.hamlet = "Đồng Mẫu"
        start.form.address = dongMau
        start.form.parcel.address = dongMau
        for template in [LandFormTemplate.residential, LandFormTemplate.farmSingle] {
            var record = start
            record.form.template = template
            let moved = edit(&record) { $0.parcel.address = anMau }
            #expect(moved && record.hamlet == "An Mẫu", "\(template)")
            // Gõ tay không khớp thôn nào, hay xóa trống: giữ thôn đang chọn.
            for typed in ["Xóm 3, " + dongMau, "Thôn Đồng Mẫu", ""] {
                let kept = edit(&record) { $0.parcel.address = typed }
                #expect(!kept && record.hamlet == "An Mẫu", "\(template) \(typed)")
            }
            // Địa chỉ của chủ không quyết định thôn.
            let byHolder = edit(&record) { $0.address = dongMau }
            #expect(!byHolder && record.hamlet == "An Mẫu", "\(template)")
        }
        // Thôn tự chọn khác địa chỉ thửa: sửa ô khác không kéo thôn về.
        var picked = start
        picked.hamlet = "An Mẫu"
        let byName = edit(&picked) { $0.fullName = "Nguyễn Văn Mẫu" }
        #expect(!byName && picked.hamlet == "An Mẫu")
        // Mẫu nhiều thửa: dòng thửa đầu có dữ liệu; dòng sau và ô một thửa không tính.
        var many = start
        many.form.template = .farmMulti
        many.form.parcels = [LandParcel(), LandParcel(number: "10", sheet: "7", address: dongMau),
                             LandParcel(number: "11", sheet: "7", address: dongMau)]
        let bySecond = edit(&many) { $0.parcels[2].address = anMau }
        let bySingle = edit(&many) { $0.parcel.address = anMau }
        #expect(!bySecond && !bySingle && many.hamlet == "Đồng Mẫu")
        var first = many
        let byFirst = edit(&first) { $0.parcels[1].address = anMau }
        #expect(byFirst && first.hamlet == "An Mẫu")
        let byRemoval = edit(&many) { $0.parcels.remove(at: 1) }          // dòng kế thành dòng đầu
        #expect(byRemoval && many.hamlet == "An Mẫu")
        // Chưa có địa bàn: không có thôn nào để so.
        var noLocality = start
        noLocality.locality = nil
        let without = edit(&noLocality) { $0.parcel.address = anMau }
        #expect(!without && noLocality.hamlet == "Đồng Mẫu")
    }

    @Test func aFormCaseIsBlankOnlyWithoutPages() async throws {
        let (store, _, batch) = try await lot()
        let (_, c) = try await store.addFormCase(batchID: batch.id, form: LandFormLot.untouched())
        #expect(try await store.batch(batch.id).cases.first?.isBlankForm == true)
        // Quét thẻ trước khi gõ gì: hồ sơ đã có nội dung.
        let withCard = try await store.commit(pages: [LandFormLot.page()], to: .gt(batchID: batch.id, caseID: c))
        #expect(withCard.batch.cases.first?.isBlankForm == false)
        // Hồ sơ quét không bao giờ là "đơn trống".
        #expect(!CaseRecord().isBlankForm)
    }
}
