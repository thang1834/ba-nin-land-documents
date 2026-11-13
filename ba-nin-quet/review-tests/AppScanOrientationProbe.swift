import AppKit
import CoreText
import PDFKit
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Same pasteboard entry point as Continuity Camera, with a synthetic two-page scan.
@main @MainActor struct AppScanOrientationProbe {
    struct Failure: Error { let reason: String }

    static func check(_ ok: Bool, _ reason: String) throws {
        if !ok { throw Failure(reason: reason) }
    }

    static func wait(_ stage: String, _ ready: () -> Bool) async throws {
        for _ in 0..<400 {
            if ready() { return }
            try await Task.sleep(for: .milliseconds(25))
        }
        throw Failure(reason: "Timeout: " + stage)
    }

    static func spread() -> CGImage {
        let ctx = CGContext(data: nil, width: 1400, height: 980, bitsPerComponent: 8, bytesPerRow: 0,
                            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: 1400, height: 980))
        ctx.setFillColor(red: 0.9, green: 0.12, blue: 0.12, alpha: 1)
        ctx.fill(CGRect(x: 700, y: 0, width: 700, height: 980))
        let font = CTFontCreateWithName("Helvetica-Bold" as CFString, 40, nil)
        for (i, title) in ["GIẤY CHỨNG NHẬN", "QUYỀN SỬ DỤNG ĐẤT", "HỒ SƠ KIỂM THỬ"].enumerated() {
            let line = NSAttributedString(string: title, attributes: [.font: font, .foregroundColor: NSColor.white])
            ctx.textPosition = CGPoint(x: 760, y: 750 - 80*i)
            CTLineDraw(CTLineCreateWithAttributedString(line), ctx)
        }
        return ctx.makeImage()!
    }

    /// Check the visible pixels independently of the OCR that made the rotation decision.
    static func checkSpread(_ page: PDFPage) throws {
        guard let cg = page.pageRef, let image = ImageTools.render(page: cg, maxEdge: 240) else {
            throw Failure(reason: "Cannot render preview/export")
        }
        try check(image.width > image.height, "GCN spread must be landscape")
        let width = image.width, height = image.height
        var pixels = [UInt8](repeating: 0, count: 4 * width * height)
        pixels.withUnsafeMutableBytes { buffer in
            let ctx = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 4*width,
                                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo.byteOrder32Big.rawValue | CGImageAlphaInfo.noneSkipLast.rawValue)!
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        var red = [0, 0]
        for y in 0..<height {
            for x in 0..<width {
                let i = (y * width + x) * 4
                if Int(pixels[i]) > Int(pixels[i+1]) + 50 && Int(pixels[i]) > Int(pixels[i+2]) + 40 {
                    red[x < width/2 ? 0 : 1] += 1
                }
            }
        }
        try check(red[1] > width * height / 8 && red[1] > 3 * red[0], "Red cover must be on the right")
    }

    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        Task {
            do { try await run(); print("PASS phone scan, persisted rotation, preview and export"); exit(0) }
            catch { print("FAIL", error); exit(1) }
        }
        app.run()
    }

    static func run() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-orientation-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("export").path], forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await wait("loading the initial batch") { model.currentBatch != nil }
        let id = model.currentBatch!.id
        let upright = spread()
        let sideways = ImageTools.rotated(upright, degrees: 270)!
        let incoming = PDFDocument()
        for image in [sideways, upright] {
            incoming.insert(PDFPage(image: NSImage(cgImage: image, size: .zero))!, at: incoming.pageCount)
        }
        let bytes = incoming.dataRepresentation()!
        let seed = try ScanImport.payloads(fromPDF: bytes)[1]
        let created = try await model.store.commit(pages: [seed], to: .newCaseFromGT(batchID: id))
        let caseID = created.caseID
        let serial = Serial("AB 123456")!
        _ = try await model.store.setSerial(batchID: id, caseID: caseID, serial: serial, status: .confirmed)
        await model.reload()
        model.selectedCase = caseID
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        board.setData(bytes, forType: .pdf)
        for kind in [DocumentKind.gcn, .gt] {
            model.autoEnhance = kind == .gt
            model.step = kind == .gt ? .gt(batchID: id, caseID: caseID) : .gcn(batchID: id, caseID: caseID)
            model.noteScanRequested()
            try check(model.receive(pasteboard: board), "PDF accepted from phone")
            await model.finishReceiving()
            try check(!model.isReceiving, "All accepted scans have finished saving")
            let record = model.currentCase!
            try check(record.pages(kind).suffix(2).map(\.rotation) == [90, 0], "Each page stores its own correction")
            guard let view = await model.previewDocument(for: record, kind: kind) else { throw Failure(reason: "Missing preview") }
            for index in (view.pageCount - 2)..<view.pageCount { try checkSpread(view.page(at: index)!) }
        }
        let saved = try await model.store.batch(id)
        let result = try await BatchExporter.export(batch: saved, store: model.store, destination: root.appendingPathComponent("export"))
        for kind in [DocumentKind.gcn, .gt] {
            let url = result.folder.appendingPathComponent(Naming.fileName(serial: serial, kind: kind))
            let exported = PDFDocument(url: url)!
            for index in (exported.pageCount - 2)..<exported.pageCount { try checkSpread(exported.page(at: index)!) }
        }
    }
}
