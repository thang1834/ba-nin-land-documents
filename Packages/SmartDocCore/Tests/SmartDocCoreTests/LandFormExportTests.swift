import CoreGraphics
import Foundation
import PDFKit
import Testing
@testable import SmartDocCore

/// Xuất lô Đơn đăng ký đất đai: cây `<thôn>/<mã>/…`, ZIP có đường dẫn con, và các luật chặn riêng của đơn. Dữ liệu hư cấu.
@Suite struct LandFormExportTests {
    private struct Lot {
        let store: BatchStore
        let root: URL
        let id: UUID
        /// Thư mục app truyền làm đích: `<thư mục xuất>/Đơn đăng ký`.
        let destination: URL

        func batch() async throws -> Batch { try await store.batch(id) }

        /// Thêm một đơn kèm số trang quét ở ô Đơn và ô GT.
        @discardableResult
        func add(_ record: LandFormRecord, scanned: Int = 0, cards: Int = 0, signed: Bool = false) async throws -> UUID {
            let (_, caseID) = try await store.addFormCase(batchID: id, form: record)
            if scanned > 0 {
                let pages = (0..<scanned).map { _ in LandFormLot.page(width: 600, height: 800, gray: 0.9) }
                _ = try await store.addPages(batchID: id, caseID: caseID, kind: .gcn, images: pages)
            }
            if cards > 0 {
                let pages = (0..<cards).map { _ in LandFormLot.page(width: 506, height: 319, gray: 0.8) }
                _ = try await store.addPages(batchID: id, caseID: caseID, kind: .gt, images: pages)
            }
            if signed { _ = try await store.setSignature(batchID: id, caseID: caseID, png: LandFormLot.signature()) }
            return caseID
        }

        func export(conflict: ExportConflict = .refuse, fault: (@Sendable () throws -> Void)? = nil) async throws -> ExportResult {
            try await BatchExporter.export(batch: try await batch(), store: store, destination: destination,
                                           conflict: conflict, publishFault: fault)
        }
    }

    private func lot(name: String = "11.11.26") async throws -> Lot {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: name, kind: .landForm)
        let out = root.appendingPathComponent("out").appendingPathComponent(LandFormExport.folderName)
        return Lot(store: store, root: root, id: batch.id, destination: out)
    }

    private static func run(_ path: String, _ arguments: [String]) throws -> (Int32, String) {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = arguments
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        try process.run()
        let output = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        return (process.terminationStatus, String(decoding: output, as: UTF8.self))
    }

    /// Đường dẫn tương đối của mọi file thường dưới `folder`, dạng NFC, đã sắp xếp.
    private static func tree(_ folder: URL) throws -> [String] {
        let base = folder.resolvingSymlinksInPath().path
        var found: [String] = []
        let walker = try #require(FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.isRegularFileKey]))
        for case let url as URL in walker where try url.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true {
            let path = url.resolvingSymlinksInPath().path
            found.append(String(path.dropFirst(base.count + 1)).precomposedStringWithCanonicalMapping)
        }
        return found.sorted()
    }

    /// Tên các entry đúng như byte ghi trong thư mục trung tâm của ZIP, theo thứ tự ghi.
    private static func zipNames(_ url: URL) throws -> [Data] {
        let data = [UInt8](try Data(contentsOf: url))
        func u16(_ i: Int) -> Int { Int(data[i]) | Int(data[i + 1]) << 8 }
        func u32(_ i: Int) -> Int { u16(i) | u16(i + 2) << 16 }
        let end = data.count - 22
        try #require(end >= 0 && u32(end) == 0x0605_4B50)
        var offset = u32(end + 16)
        var names: [Data] = []
        for _ in 0..<u16(end + 10) {
            try #require(u32(offset) == 0x0201_4B50)
            let length = u16(offset + 28)
            // Cờ UTF-8 của từng entry phải bật, nếu không Windows đọc tên tiếng Việt thành ký tự lạ.
            #expect(u16(offset + 8) & (1 << 11) != 0)
            names.append(Data(data[(offset + 46)..<(offset + 46 + length)]))
            offset += 46 + length + u16(offset + 30) + u16(offset + 32)
        }
        return names
    }

    private static func text(_ url: URL) throws -> String {
        let document = try #require(PDFDocument(url: url))
        return (document.string ?? "").replacingOccurrences(of: "\n", with: " ")
    }

    private static func hiddenEntries(_ folder: URL) throws -> [String] {
        try FileManager.default.contentsOfDirectory(atPath: folder.path).filter { $0.hasPrefix(".") }
    }

    // MARK: Cây thư mục và ZIP

    @Test func exportsTheHamletTreeAndAZipWithTheSamePaths() async throws {
        let lot = try await lot()
        // Đơn app dựng, đã ký, có thẻ hai mặt.
        try await lot.add(LandFormLot.record(number: "10"), cards: 2, signed: true)
        // Đơn có tờ đã ký quét lại (hai trang), chưa có thẻ; thôn gõ thừa dấu cách và ở dạng dấu tách rời.
        let typed = "  Đồng   Mẫu ".decomposedStringWithCanonicalMapping
        try await lot.add(LandFormLot.record(number: "11", hamlet: typed), scanned: 2)
        // Thôn khác, thửa có chữ cái.
        try await lot.add(LandFormLot.record(number: "12a", hamlet: "An Mẫu"))

        let result = try await lot.export()
        let expected = [
            "An Mẫu/CHUACOGIAY_09876_7_12a/CHUACOGIAY_09876_7_12a_GCN.pdf",
            "Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf",
            "Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GT.pdf",
            "Đồng Mẫu/CHUACOGIAY_09876_7_11/CHUACOGIAY_09876_7_11_GCN.pdf",
        ].map(\.precomposedStringWithCanonicalMapping)
        #expect(result.folder.path == lot.destination.path + "/11.11.26")
        #expect(result.zip.path == lot.destination.path + "/11.11.26.zip")
        #expect(lot.destination.lastPathComponent == "Đơn đăng ký")
        #expect(result.fileCount == 4 && result.keptBackup == nil)
        #expect(try Self.tree(result.folder) == expected)
        #expect(try FileManager.default.contentsOfDirectory(atPath: lot.destination.path).sorted() == ["11.11.26", "11.11.26.zip"])
        // Thư mục thôn mang đúng một tên, dạng NFC, không dấu cách thừa.
        #expect(try FileManager.default.contentsOfDirectory(atPath: result.folder.path).sorted().map(\.precomposedStringWithCanonicalMapping)
            == ["An Mẫu", "Đồng Mẫu"].map(\.precomposedStringWithCanonicalMapping))

        // ZIP chứa đúng cây đó: đường dẫn con, tên UTF-8 dạng NFC, không có thư mục bọc ngoài, không entry thừa.
        let names = try Self.zipNames(result.zip)
        #expect(names == expected.map { Data($0.utf8) })
        let (code, output) = try Self.run("/usr/bin/unzip", ["-t", result.zip.path])
        #expect(code == 0, "\(output)")
        let unpacked = lot.root.appendingPathComponent("unpacked")
        let (dittoCode, dittoOutput) = try Self.run("/usr/bin/ditto", ["-x", "-k", result.zip.path, unpacked.path])
        #expect(dittoCode == 0, "\(dittoOutput)")
        #expect(try Self.tree(unpacked) == expected)
        for path in expected {
            #expect(FileManager.default.contentsEqual(atPath: unpacked.appendingPathComponent(path).path,
                                                      andPath: result.folder.appendingPathComponent(path).path), "\(path)")
        }

        // Tờ đơn app dựng là một trang A4 có chữ; tờ quét lại giữ đủ hai trang quét; GT là hai mặt thẻ.
        func pages(_ path: String) -> Int { CGPDFDocument(result.folder.appendingPathComponent(path) as CFURL)?.numberOfPages ?? 0 }
        #expect(pages(expected[1]) == 1 && pages(expected[2]) == 2 && pages(expected[3]) == 2 && pages(expected[0]) == 1)
        #expect(try Self.text(result.folder.appendingPathComponent(expected[1])).contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(try Self.text(result.folder.appendingPathComponent(expected[3])).trimmingCharacters(in: .whitespaces).isEmpty)
        #expect(try Self.hiddenEntries(lot.destination).isEmpty)
        // Thư mục hồ sơ là đúng dạng bộ kiểm lô nhận: một hồ sơ đơn, không lỗi tên.
        let report = try BatchValidator.validate(folder: result.folder.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10"))
        #expect(report.cases.count == 1 && report.cases[0].formCode == "CHUACOGIAY_09876_7_10")
        #expect(!report.cases[0].hasError && !report.cases[0].hasFileNameIssue)
    }

    /// Một thôn gõ hai kiểu hoa thường là một thư mục trên ổ của Mac; ZIP cũng chỉ có một tên thôn.
    @Test func oneHamletTypedTwoWaysIsOneFolder() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10", hamlet: "Đồng Mẫu"))
        try await lot.add(LandFormLot.record(number: "11", hamlet: "đồng mẫu"))
        let result = try await lot.export()
        let names = try Self.zipNames(result.zip).map { String(decoding: $0, as: UTF8.self) }
        #expect(names == ["Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf",
                          "Đồng Mẫu/CHUACOGIAY_09876_7_11/CHUACOGIAY_09876_7_11_GCN.pdf"])
        #expect(try FileManager.default.contentsOfDirectory(atPath: result.folder.path) == ["Đồng Mẫu"])
        #expect(try Self.tree(result.folder) == names)
    }

    /// Lô quét đi cùng hàm `export` vẫn ra thư mục phẳng và ZIP phẳng theo số seri.
    @Test func aScanLotStillExportsFlat() async throws {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: "11.11.26")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [LandFormLot.page(), LandFormLot.page()])
        _ = try await store.addPages(batchID: batch.id, caseID: id, kind: .gt, images: [LandFormLot.page(), LandFormLot.page()])
        let named = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let out = root.appendingPathComponent("out")
        let result = try await BatchExporter.export(batch: named, store: store, destination: out)
        #expect(try Self.tree(result.folder) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        #expect(try Self.zipNames(result.zip) == [Data("AB 123456-GCN.pdf".utf8), Data("AB 123456-GT.pdf".utf8)])
        #expect(result.fileCount == 2)

        // Lô đơn cùng tên xuất vào thư mục con riêng: hai bản xuất không đụng nhau.
        let forms = try await store.createBatch(name: "11.11.26", kind: .landForm)
        _ = try await store.addFormCase(batchID: forms.id, form: LandFormLot.record())
        let formResult = try await BatchExporter.export(batch: try await store.batch(forms.id), store: store,
                                                        destination: out.appendingPathComponent(LandFormExport.folderName))
        #expect(formResult.folder.path == out.path + "/Đơn đăng ký/11.11.26")
        #expect(try Self.tree(result.folder) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        #expect(try FileManager.default.contentsOfDirectory(atPath: out.path).sorted() == ["11.11.26", "11.11.26.zip", "Đơn đăng ký"])
    }

    // MARK: File đơn

    /// Tờ đơn app dựng được ghi thẳng ra file. Đưa nó qua PDFKit hay PDFComposer làm mất lớp chữ ẩn sửa chữ "Ị" đậm, và
    /// họ tên "THỊ" chép ra từ file xuất thành "THN".
    @Test func aComposedFormKeepsTheNameCopyable() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(name: "Trần Thị Mẫu"))
        let result = try await lot.export()
        let file = result.folder.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf")
        let text = try Self.text(file)
        #expect(text.contains("TRẦN THỊ MẪU"))
        #expect(!text.contains("THN"))
        #expect(text.contains("Kính gửi: Ủy ban nhân dân xã Mẫu Sơn"))
        #expect(text.contains("001099000001") && text.contains("250,5"))
        let page = try #require(CGPDFDocument(file as CFURL)?.page(at: 1))
        let box = page.getBoxRect(.mediaBox)
        #expect(abs(box.width - 595.28) < 0.01 && abs(box.height - 841.89) < 0.01)
        // Chưa ký: không có ảnh nào trên tờ đơn.
        #expect(BatchValidator.largestImage(page) == 0)
        // File trong ZIP là chính file đó.
        let unpacked = lot.root.appendingPathComponent("unpacked")
        _ = try Self.run("/usr/bin/ditto", ["-x", "-k", result.zip.path, unpacked.path])
        let inZip = unpacked.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf")
        #expect(try Self.text(inZip).contains("TRẦN THỊ MẪU"))
    }

    @Test func aMultiParcelFormIsComposedWithItsParcelList() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(name: "Trần Thị Mẫu", template: .farmMulti), signed: true)
        let result = try await lot.export()
        // Mã lấy theo thửa đầu của bảng.
        let file = result.folder.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf")
        let document = try #require(PDFDocument(url: file))
        #expect(document.pageCount == 2)
        let text = try Self.text(file)
        #expect(text.contains("TRẦN THỊ MẪU") && text.contains("DANH SÁCH CÁC THỬA ĐẤT") && text.contains("120,0"))
    }

    @Test func thePhoneSignatureIsOnTheComposedForm() async throws {
        let lot = try await lot()
        let caseID = try await lot.add(LandFormLot.record(), signed: true)
        let result = try await lot.export()
        let file = result.folder.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf")
        let page = try #require(CGPDFDocument(file as CFURL)?.page(at: 1))
        #expect(BatchValidator.largestImage(page) > 0)

        // File chữ ký hỏng hay mất: dừng xuất và nói rõ đơn nào, không âm thầm xuất đơn thiếu chữ ký.
        let record = try #require(try await lot.batch().cases.first { $0.id == caseID })
        let stored = await lot.store.signatureURL(batchID: lot.id, record: record)
        let signature = try #require(stored)
        let old = try Data(contentsOf: result.zip)
        try Data("không phải ảnh".utf8).write(to: signature)
        do {
            _ = try await lot.export(conflict: .replace)
            Issue.record("phải dừng khi chữ ký hỏng")
        } catch SmartDocError.exportBlocked(let reason) {
            #expect(reason.hasPrefix("Đơn CHUACOGIAY_09876_7_10:") && reason.contains("chữ ký"), "\(reason)")
        }
        try FileManager.default.removeItem(at: signature)
        do {
            _ = try await lot.export(conflict: .replace)
            Issue.record("phải dừng khi mất file chữ ký")
        } catch SmartDocError.exportBlocked(let reason) {
            #expect(reason == "Đơn CHUACOGIAY_09876_7_10: không đọc được chữ ký đã lưu. Hãy ký lại rồi xuất lại.")
        }
        // Bản xuất trước còn nguyên.
        #expect(try Data(contentsOf: result.zip) == old)
        #expect(FileManager.default.fileExists(atPath: file.path))
        #expect(try Self.hiddenEntries(lot.destination).isEmpty)
    }

    /// Đã có tờ ký tay quét lại thì file đơn là các trang quét đó, không phải bản app dựng.
    @Test func scannedPagesReplaceTheComposedForm() async throws {
        let lot = try await lot()
        let caseID = try await lot.add(LandFormLot.record(name: "Trần Thị Mẫu"), scanned: 3, cards: 2, signed: true)
        var result = try await lot.export()
        let file = result.folder.appendingPathComponent("Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf")
        var document = try #require(CGPDFDocument(file as CFURL))
        #expect(document.numberOfPages == 3)
        #expect(try Self.text(file).trimmingCharacters(in: .whitespaces).isEmpty)
        #expect(BatchValidator.largestImage(try #require(document.page(at: 1))) > 0.4)

        // Bỏ hết trang quét: lần xuất sau quay về bản app dựng.
        for page in try #require(try await lot.batch().cases.first { $0.id == caseID }).gcnPages {
            _ = try await lot.store.deletePage(batchID: lot.id, caseID: caseID, kind: .gcn, pageID: page.id)
        }
        result = try await lot.export(conflict: .replace)
        document = try #require(CGPDFDocument(file as CFURL))
        #expect(document.numberOfPages == 1)
        #expect(try Self.text(file).contains("TRẦN THỊ MẪU"))
    }

    @Test func anUnreadableScannedPageNamesTheFormFile() async throws {
        let lot = try await lot()
        let caseID = try await lot.add(LandFormLot.record(), scanned: 2)
        let record = try #require(try await lot.batch().cases.first { $0.id == caseID })
        let second = await lot.store.pageURL(batchID: lot.id, page: record.gcnPages[1])
        try Data("hỏng".utf8).write(to: second)
        await #expect(throws: SmartDocError.unreadableExportPage("CHUACOGIAY_09876_7_10_GCN.pdf", 2)) {
            _ = try await lot.export()
        }
        #expect(try FileManager.default.contentsOfDirectory(atPath: lot.destination.path).isEmpty)
        // App mở đúng hồ sơ theo tên file trong lỗi.
        let batch = try await lot.batch()
        #expect(LandFormExport.caseID(forFile: "CHUACOGIAY_09876_7_10_GCN.pdf", in: batch) == caseID)
        #expect(LandFormExport.caseID(forFile: "chuacogiay_09876_7_10_gt.pdf", in: batch) == caseID)
        #expect(LandFormExport.caseID(forFile: "CHUACOGIAY_09876_7_99_GCN.pdf", in: batch) == nil)
        #expect(LandFormExport.caseID(forFile: "AB 123456-GCN.pdf", in: batch) == nil)
    }

    // MARK: Công bố và khôi phục

    @Test func aFailedPublishRestoresThePreviousExport() async throws {
        struct Boom: Error {}
        let lot = try await lot()
        let first = try await lot.add(LandFormLot.record(number: "10"), cards: 2)
        let before = try await lot.export()
        let oldTree = try Self.tree(before.folder)
        let oldZip = try Data(contentsOf: before.zip)
        let oldForm = try Data(contentsOf: before.folder.appendingPathComponent(oldTree[0]))
        let revision = try await lot.batch().revision
        let exported = try await lot.store.markExported(lot.id, revision: revision)
        #expect(!exported.changedSinceExport)

        // Sửa đơn và thêm một đơn: bản đã xuất không còn đúng.
        var edited = try #require(exported.cases.first { $0.id == first }?.form)
        edited.form.phone = "0911111111"
        let changed = try await lot.store.setForm(batchID: lot.id, caseID: first, form: edited)
        #expect(changed.changedSinceExport)
        try await lot.add(LandFormLot.record(number: "11", hamlet: "An Mẫu"))

        // Đã có bản cũ: mặc định từ chối, không đụng gì.
        await #expect(throws: SmartDocError.destinationExists("11.11.26")) { _ = try await lot.export() }
        // Lỗi giữa hai bước công bố: thư mục và ZIP cũ về đúng chỗ, nguyên byte.
        await #expect(throws: Boom.self) { _ = try await lot.export(conflict: .replace, fault: { throw Boom() }) }
        #expect(try Self.tree(before.folder) == oldTree)
        #expect(try Data(contentsOf: before.zip) == oldZip)
        #expect(try Data(contentsOf: before.folder.appendingPathComponent(oldTree[0])) == oldForm)
        #expect(try Self.hiddenEntries(lot.destination).isEmpty)
        #expect(try FileManager.default.contentsOfDirectory(atPath: lot.destination.path).sorted() == ["11.11.26", "11.11.26.zip"])

        // Thay bản cũ khi người dùng đã xác nhận.
        let after = try await lot.export(conflict: .replace)
        #expect(try Self.tree(after.folder).count == 3 && after.fileCount == 3)
        #expect(try Self.tree(after.folder).contains("An Mẫu/CHUACOGIAY_09876_7_11/CHUACOGIAY_09876_7_11_GCN.pdf"))
        #expect(try Self.hiddenEntries(lot.destination).isEmpty)
    }

    @Test func aFailedFirstPublishLeavesNothing() async throws {
        struct Boom: Error {}
        let lot = try await lot()
        try await lot.add(LandFormLot.record())
        await #expect(throws: Boom.self) { _ = try await lot.export(fault: { throw Boom() }) }
        #expect(try FileManager.default.contentsOfDirectory(atPath: lot.destination.path).isEmpty)
    }

    // MARK: Luật chặn và cảnh báo

    @Test func aFormWithoutACodeOrAHamletBlocksAndPointsAtTheCase() async throws {
        let lot = try await lot()
        let ready = try await lot.add(LandFormLot.record(number: "10"), cards: 2, signed: true)
        // Thiếu số thửa.
        let noParcel = try await lot.add(LandFormLot.record(number: ""))
        // Địa bàn chưa có mã xã.
        var uncoded = LandFormLot.record(number: "12")
        uncoded.locality?.communeCode = ""
        let noCommune = try await lot.add(uncoded)
        // Chưa chọn địa bàn và chưa chọn thôn, mới gõ tên.
        var named = LandFormRecord()
        named.form.fullName = "Nguyễn Văn Mẫu"
        let onlyName = try await lot.add(named)
        // Đủ mã nhưng chưa chọn thôn.
        let noHamlet = try await lot.add(LandFormLot.record(number: "13", hamlet: " "))

        let check = BatchExporter.check(try await lot.batch())
        #expect(!check.canExport)
        #expect(check.blockers == ["3 đơn chưa đủ mã: cần mã xã của địa bàn, số tờ, số thửa.", "2 đơn chưa chọn thôn."])
        #expect(check.casesToReview == [noParcel, noCommune, onlyName, noHamlet])
        #expect(!check.casesToReview.contains(ready))
        #expect(check.missingCoverCount == 0 && check.readingSerialCount == 0 && check.nameReviewCount == 4)
        do {
            _ = try await lot.export()
            Issue.record("lô còn đơn chưa đủ mã không được xuất")
        } catch SmartDocError.exportBlocked(let reason) {
            #expect(reason == check.blockers.joined(separator: " "))
        }
        #expect(!FileManager.default.fileExists(atPath: lot.destination.appendingPathComponent("11.11.26").path))
    }

    /// Mã của từng hồ sơ trong lô, theo thứ tự `ids`.
    private static func codes(_ lot: Lot, _ ids: [UUID]) async throws -> [String?] {
        let batch = try await lot.batch()
        return ids.map { id in batch.cases.first { $0.id == id }?.form?.code }
    }

    @Test func formsOnTheSameParcelEachGetTheirOwnCode() async throws {
        let lot = try await lot()
        // Đất chia cho hai người: mỗi người một đơn, cùng thửa đầu. Khác thôn và khác kiểu chữ vẫn là một thửa, vì ổ của
        // Mac không phân biệt hoa thường.
        let a = try await lot.add(LandFormLot.record(name: "Nguyễn Văn Mẫu", number: "12a"))
        let b = try await lot.add(LandFormLot.record(name: "Trần Thị Mẫu", number: "12A", hamlet: "An Mẫu"))
        let c = try await lot.add(LandFormLot.record(number: "13"))
        let first = try await Self.codes(lot, [a, b, c])
        #expect(first == ["CHUACOGIAY_09876_7_12a", "CHUACOGIAY_09876_7_12A (2)", "CHUACOGIAY_09876_7_13"])
        let check = BatchExporter.check(try await lot.batch())
        #expect(check.canExport && check.blockers.isEmpty && check.casesToReview.isEmpty)

        // Mỗi đơn một thư mục và một tên file; bên nhận hồ sơ đọc được mã kèm " (2)".
        let result = try await lot.export()
        let expected = [
            "An Mẫu/CHUACOGIAY_09876_7_12A (2)/CHUACOGIAY_09876_7_12A (2)_GCN.pdf",
            "Đồng Mẫu/CHUACOGIAY_09876_7_12a/CHUACOGIAY_09876_7_12a_GCN.pdf",
            "Đồng Mẫu/CHUACOGIAY_09876_7_13/CHUACOGIAY_09876_7_13_GCN.pdf",
        ].map(\.precomposedStringWithCanonicalMapping)
        #expect(try Self.tree(result.folder) == expected)
        #expect(try Self.text(result.folder.appendingPathComponent(expected[0])).contains("TRẦN THỊ MẪU"))
        let parsed = Naming.parse(fileName: "CHUACOGIAY_09876_7_12A (2)_GCN.pdf")
        #expect(parsed?.rawKey == "CHUACOGIAY_09876_7_12A (2)" && parsed?.kind == .gcn)
        let batch = try await lot.batch()
        #expect(LandFormExport.caseID(forFile: "CHUACOGIAY_09876_7_12A (2)_GCN.pdf", in: batch) == b)
        #expect(LandFormExport.caseID(forFile: "CHUACOGIAY_09876_7_12a_GCN.pdf", in: batch) == a)

        // Người thứ ba cùng thửa lấy số kế tiếp; số đã có giữ nguyên khi đơn khác rời đi.
        let d = try await lot.add(LandFormLot.record(name: "Lê Văn Mẫu", number: "12a"))
        let third = try await Self.codes(lot, [a, b, d])
        #expect(third == ["CHUACOGIAY_09876_7_12a", "CHUACOGIAY_09876_7_12A (2)", "CHUACOGIAY_09876_7_12a (3)"])
        _ = try await lot.store.setForm(batchID: lot.id, caseID: b,
                                        form: LandFormLot.record(name: "Trần Thị Mẫu", number: "14", hamlet: "An Mẫu"))
        let moved = try await Self.codes(lot, [a, b, d])
        #expect(moved == ["CHUACOGIAY_09876_7_12a", "CHUACOGIAY_09876_7_14", "CHUACOGIAY_09876_7_12a (3)"])
        // Còn một mình trên thửa thì về mã gốc.
        _ = try await lot.store.deleteCase(batchID: lot.id, caseID: a)
        let alone = try await Self.codes(lot, [d])
        #expect(alone == ["CHUACOGIAY_09876_7_12a"])
    }

    @Test func aLotSavedBeforeNumberingOpensWithNumberedCodes() async throws {
        let lot = try await lot()
        let a = try await lot.add(LandFormLot.record(name: "Nguyễn Văn Mẫu", number: "12"))
        let b = try await lot.add(LandFormLot.record(name: "Trần Thị Mẫu", number: "12"))
        // Manifest như bản cũ ghi: không có số đơn cùng thửa.
        let manifest = lot.root.appendingPathComponent("store").appendingPathComponent(lot.id.uuidString)
            .appendingPathComponent("manifest.json")
        var json = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: manifest)) as? [String: Any])
        var cases = try #require(json["cases"] as? [[String: Any]])
        for index in cases.indices {
            var form = try #require(cases[index]["form"] as? [String: Any])
            form["sameParcelNumber"] = nil
            cases[index]["form"] = form
        }
        json["cases"] = cases
        try JSONSerialization.data(withJSONObject: json).write(to: manifest)
        let raw = try String(contentsOf: manifest, encoding: .utf8)
        #expect(!raw.contains("sameParcelNumber"))

        let codes = try await Self.codes(lot, [a, b])
        #expect(codes == ["CHUACOGIAY_09876_7_12", "CHUACOGIAY_09876_7_12 (2)"])
        #expect(BatchExporter.check(try await lot.batch()).canExport)

        // Lưới an toàn: lô dựng tay còn hai đơn cùng mã thì vẫn chặn, không ghi đè thư mục của nhau.
        var unnumbered = try await lot.batch()
        for index in unnumbered.cases.indices { unnumbered.cases[index].form?.sameParcelNumber = nil }
        let check = BatchExporter.check(unnumbered)
        #expect(check.blockers == ["Có mã đơn bị trùng: CHUACOGIAY_09876_7_12. Hai đơn không ghi chung một thư mục được."])
        #expect(check.casesToReview == [a, b])
    }

    @Test func aHamletThatCannotBeAFolderBlocks() async throws {
        for name in ["../ngoai", "Đồng/Mẫu", ".an", "a:b"] {
            let lot = try await lot()
            let bad = try await lot.add(LandFormLot.record(hamlet: name))
            let check = BatchExporter.check(try await lot.batch())
            #expect(check.blockers.count == 1 && check.blockers[0].contains("tên thôn không làm tên thư mục được"), "\(name)")
            #expect(check.casesToReview == [bad])
            await #expect(throws: SmartDocError.self) { _ = try await lot.export() }
            // Không có gì được ghi, nhất là ra ngoài thư mục đích.
            #expect(!FileManager.default.fileExists(atPath: lot.destination.path))
            #expect(!FileManager.default.fileExists(atPath: lot.root.appendingPathComponent("out/ngoai").path))
        }
        #expect(throws: LandFormCase.Failure.invalidName("..")) { _ = try LandFormCase.folderName("..") }
        #expect(try LandFormCase.folderName("  An Mẫu ") == "An Mẫu")
    }

    @Test func bracesBlockOnlyAFormTheAppMustCompose() async throws {
        let lot = try await lot()
        var braces = LandFormLot.record(number: "10")
        braces.form.address = "Thôn {{X}}"
        let composed = try await lot.add(braces)
        // Cùng chữ đó ở đơn đã có trang quét: chữ gõ không đi qua mẫu Word, nên không chặn.
        var scanned = LandFormLot.record(number: "11")
        scanned.form.address = "Thôn {{X}}"
        try await lot.add(scanned, scanned: 1)
        let check = BatchExporter.check(try await lot.batch())
        #expect(check.blockers.count == 1 && check.blockers[0].hasPrefix("1 đơn có \"{{\" hoặc \"}}\""))
        #expect(check.casesToReview == [composed])
    }

    @Test func missingCardsAndSignaturesOnlyWarn() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), cards: 2, signed: true)
        try await lot.add(LandFormLot.record(number: "11"), scanned: 1, cards: 3)
        try await lot.add(LandFormLot.record(number: "12"))
        try await lot.add(LandFormLot.record(number: "13"), signed: true)
        let check = BatchExporter.check(try await lot.batch())
        #expect(check.canExport && check.casesToReview.isEmpty)
        #expect(check.warnings == ["2 đơn chưa có GT.", "1 đơn chưa ký và chưa có trang quét.", "1 đơn có GT số trang lẻ."])
        let complete = try await self.lot()
        try await complete.add(LandFormLot.record(), cards: 2, signed: true)
        // Một trang GT là tờ in cả hai mặt thẻ (đơn nhập từ file ba-nin): đúng dạng, không báo số trang lẻ.
        try await complete.add(LandFormLot.record(number: "11"), cards: 1, signed: true)
        #expect(BatchExporter.check(try await complete.batch()).warnings.isEmpty)
    }

    /// Đơn mở ra rồi để đó không chặn cả lô và không ra file nào.
    @Test func untouchedFormsAreSkipped() async throws {
        let lot = try await lot()
        #expect(BatchExporter.check(try await lot.batch()).blockers == ["Lô chưa có hồ sơ."])
        try await lot.add(LandFormLot.untouched())
        try await lot.add(LandFormRecord())
        var check = BatchExporter.check(try await lot.batch())
        #expect(check.blockers == ["Lô chỉ có đơn trống. Hãy điền ít nhất một đơn rồi xuất lại."])
        #expect(check.casesToReview.isEmpty && check.warnings.isEmpty)
        await #expect(throws: SmartDocError.self) { _ = try await lot.export() }

        try await lot.add(LandFormLot.record(), cards: 2, signed: true)
        check = BatchExporter.check(try await lot.batch())
        #expect(check.canExport && check.warnings.isEmpty)
        let result = try await lot.export()
        #expect(result.fileCount == 2)
        #expect(try Self.tree(result.folder) == ["Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GCN.pdf",
                                                 "Đồng Mẫu/CHUACOGIAY_09876_7_10/CHUACOGIAY_09876_7_10_GT.pdf"])

        // Đơn chưa gõ gì nhưng đã quét thẻ thì không còn trống: nó chặn cho tới khi đủ mã.
        try await lot.add(LandFormLot.untouched(), cards: 1)
        #expect(BatchExporter.check(try await lot.batch()).blockers.count == 2)
    }

    // MARK: Không bao giờ ra dạng phẳng

    @Test func flatExportsRefuseAFormLot() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(), cards: 2, signed: true)
        let batch = try await lot.batch()
        let message = "Lô đơn 11.11.26 chỉ xuất riêng ở khu Đăng ký đất đai, theo thôn và mã. "
            + "Không gộp vào bản xuất của ngày; tải lên Drive cũng xếp theo thôn và mã."
        let flat = lot.root.appendingPathComponent("flat")
        await #expect(throws: SmartDocError.exportBlocked(message)) {
            _ = try await BatchExporter.render(batch: batch, store: lot.store, into: flat)
        }
        await #expect(throws: SmartDocError.exportBlocked(message)) {
            _ = try await BatchExporter.uploadFiles(batch: batch, store: lot.store)
        }
        await #expect(throws: SmartDocError.exportBlocked(message)) {
            _ = try await DriveUploadCache.files(batch: batch, store: lot.store, progress: nil)
        }
        // Xuất ngày: một lô đơn lẫn vào danh sách là từ chối cả lần xuất, kể cả khi đi cùng lô quét hợp lệ.
        let scan = try await lot.store.createBatch(name: "11.11.26")
        let (_, id) = try await lot.store.addPages(batchID: scan.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let named = try await lot.store.setSerial(batchID: scan.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let day = lot.root.appendingPathComponent("day")
        await #expect(throws: SmartDocError.exportBlocked(message)) {
            _ = try await BatchExporter.exportDay(name: "11.11.26", batches: [named, batch], archives: [], store: lot.store,
                                                  destination: day)
        }
        // Không lần nào ghi ra file hay thư mục nào.
        #expect(!FileManager.default.fileExists(atPath: flat.path))
        #expect(!FileManager.default.fileExists(atPath: day.path))
        let cache = await lot.store.driveCacheDir(batchID: lot.id)
        #expect(!FileManager.default.fileExists(atPath: cache.path))
        #expect(BatchExporter.fileNames(of: batch).isEmpty)
        // Riêng lô quét thì xuất ngày như trước nay.
        let result = try await BatchExporter.exportDay(name: "11.11.26", batches: [named], archives: [], store: lot.store,
                                                       destination: day)
        #expect(try Self.tree(result.folder) == ["AB 123456-GCN.pdf"])
    }
}
