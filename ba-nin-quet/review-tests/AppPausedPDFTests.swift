import CoreGraphics
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
import SmartDocCore

@MainActor @Suite(.serialized) struct AppPausedPDFTests {
    private func threePages() throws -> Data {
        let result = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: result))
        var rect = CGRect(x: 0, y: 0, width: 120, height: 160)
        let ctx = try #require(CGContext(consumer: consumer, mediaBox: &rect, nil))
        for gray: CGFloat in [0.1, 0.5, 0.9] {
            ctx.beginPDFPage(nil)
            ctx.setFillColor(gray: gray, alpha: 1)
            ctx.fill(rect)
            ctx.endPDFPage()
        }
        ctx.closePDF()
        return result as Data
    }

    enum Pause: CaseIterable { case header, middle, appendedPage, commentedRevision }

    // PDF có một trang ở bản đầu, hai trang ở bản sau. PDFKit vẫn đọc được bản đầu khi đang ghi bản sau.
    private func appendedPagePDF(withComment: Bool) -> (bytes: Data, pause: Int) {
        var pdf = "%PDF-1.4\n"
        var offsets: [Int: Int] = [:]
        func object(_ number: Int, _ value: String) {
            offsets[number] = pdf.utf8.count
            pdf += "\(number) 0 obj\n\(value)\nendobj\n"
        }
        func references(_ numbers: ClosedRange<Int>) -> String {
            numbers.map { String(format: "%010d 00000 n \n", offsets[$0]!) }.joined()
        }
        func page(_ number: Int, _ shade: String) {
            object(number, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 120 160] /Resources << >> /Contents \(number + 1) 0 R >>")
            let drawing = "\(shade) g 0 0 120 160 re f\n"
            object(number + 1, "<< /Length \(drawing.utf8.count) >>\nstream\n\(drawing)endstream")
        }

        object(1, "<< /Type /Catalog /Pages 2 0 R >>")
        object(2, "<< /Type /Pages /Count 1 /Kids [3 0 R] >>")
        page(3, "0.1")
        let firstXref = pdf.utf8.count
        pdf += "xref\n0 5\n0000000000 65535 f \n" + references(1...4)
        pdf += "trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n\(firstXref)\n%%EOF\n"

        if withComment { pdf += "% scanner revision\n" }
        object(2, "<< /Type /Pages /Count 2 /Kids [3 0 R 5 0 R] >>")
        let pause = pdf.utf8.count
        page(5, "0.9")
        let lastXref = pdf.utf8.count
        pdf += "xref\n2 1\n" + references(2...2) + "5 2\n" + references(5...6)
        pdf += "trailer\n<< /Size 7 /Root 1 0 R /Prev \(firstXref) >>\nstartxref\n\(lastXref)\n%%EOF\n"
        return (Data(pdf.utf8), pause)
    }

    @Test(.serialized, arguments: Pause.allCases)
    func aPartialPDFDoesNotLeaveAStaleErrorAfterItsPagesArrive(_ pause: Pause) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let original = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(original, forName: UserDefaults.argumentDomain) }
        var settings = original
        settings["exportFolder"] = root + "/Export"
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        for _ in 0..<400 where model.selection == nil || !FileManager.default.fileExists(atPath: model.inboxFolder.path) {
            try await Task.sleep(for: .milliseconds(10))
        }
        let lotName: String
        let full: Data
        let split: Int
        let shades: [Double]
        switch pause {
        case .header, .middle:
            full = try threePages()
            split = pause == .header ? 3 : full.count / 2
            lotName = pause == .header ? "24.12.41am" : "23.12.41am"
            shades = [0.1, 0.5, 0.9]
        case .appendedPage, .commentedRevision:
            (full, split) = appendedPagePDF(withComment: pause == .commentedRevision)
            try #require(PDFDocument(data: Data(full.prefix(split)))?.pageCount == 1)
            try #require(PDFDocument(data: full)?.pageCount == 2)
            lotName = pause == .commentedRevision ? "26.12.41am" : "25.12.41am"
            shades = [0.1, 0.9]
        }
        let lot = try await model.store.createBatch(name: lotName)
        await model.reload()
        model.selection = .batch(lot.id)
        model.alert = nil
        model.cancelStep()
        model.noteScanRequested(first: .gt)
        let input = model.inboxFolder.appendingPathComponent("paused-pages.pdf")
        try Data(full.prefix(split)).write(to: input)
        let writer = try FileHandle(forWritingTo: input)
        defer { try? writer.close() }
        try writer.seekToEnd()
        try await Task.sleep(for: .seconds(3))
        #expect((try await model.store.batch(lot.id)).cases.isEmpty)
        #expect(FileManager.default.fileExists(atPath: input.path))
        #expect(model.alert == nil, "Đang chép đúng PDF thì chưa cần hộp báo lỗi.")
        try writer.write(contentsOf: full.dropFirst(split))
        try writer.synchronize()
        let deadline = ContinuousClock.now + .seconds(7)
        while FileManager.default.fileExists(atPath: input.path) && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(40))
        }
        await model.finishReceiving()
        let snapshot = try await model.store.batch(lot.id)
        let pages = snapshot.cases.flatMap { $0.gtPages + $0.gcnPages }
        try #require(pages.count == shades.count)
        #expect(!FileManager.default.fileExists(atPath: input.path))
        for (record, gray) in zip(pages, shades) {
            let stored = await model.store.pageURL(batchID: lot.id, page: record)
            let pdf = try #require(CGPDFDocument(stored as CFURL))
            let page = try #require(pdf.page(at: 1))
            var pixel = [UInt8](repeating: 0, count: 4)
            let ctx = try #require(CGContext(data: &pixel, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                                             space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            ctx.scaleBy(x: 1 / 120.0, y: 1 / 160.0)
            ctx.drawPDFPage(page)
            #expect(abs(Double(pixel[0]) / 255 - gray) < 0.07)
        }
        #expect(model.alert == nil, "Hộp báo lỗi cũ vẫn còn dù đã lưu đủ các trang.")
    }
}
