import CoreGraphics
import Darwin
import Foundation
import SmartDocCore

/// Executable riêng, chỉ tạo file giả trong thư mục tạm. Giới hạn ghi chỉ áp dụng cho tiến trình này.
@main struct PDFOutputLimitProbe {
    private enum Failure: Error { case failed(String) }

    private static func paper() throws -> PagePayload {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 200, height: 280)
        guard let sink = CGDataConsumer(data: data), let ctx = CGContext(consumer: sink, mediaBox: &box, nil) else {
            throw Failure.failed("Không tạo được ảnh thử")
        }
        ctx.beginPDFPage(nil)
        for n in 0..<200 {
            ctx.setFillColor(gray: CGFloat(n % 7) / 6, alpha: 1)
            ctx.fill(CGRect(x: n * 7 % 190, y: n * 11 % 270, width: 8, height: 9))
        }
        ctx.endPDFPage()
        ctx.closePDF()
        return PagePayload(data: data as Data, fileExtension: "pdf", width: 200, height: 280)
    }

    private static func expectRejected(at bytes: Int, reporting filename: String? = nil, _ work: () async throws -> Void) async throws {
        var original = rlimit()
        guard getrlimit(RLIMIT_FSIZE, &original) == 0 else { throw Failure.failed("Không đọc được giới hạn thử") }
        let signalHandler = signal(SIGXFSZ, SIG_IGN)
        defer {
            _ = setrlimit(RLIMIT_FSIZE, &original)
            _ = signal(SIGXFSZ, signalHandler)
        }
        var limited = original
        limited.rlim_cur = rlim_t(bytes)
        guard setrlimit(RLIMIT_FSIZE, &limited) == 0 else { throw Failure.failed("Không đặt được giới hạn thử") }
        do { try await work() }
        catch {
            if let filename {
                guard error.localizedDescription.contains(filename) else {
                    throw Failure.failed("Thông báo chưa chỉ đúng file \(filename): \(error.localizedDescription)")
                }
                return
            }
            switch error {
            case SmartDocError.outputNotWritten, SmartDocError.storageFull: return
            default: throw error
            }
        }
        throw Failure.failed("Đã báo thành công khi hệ thống từ chối ghi tiếp")
    }

    static func main() async {
        do {
            try await run()
            print("Đã giữ bản xuất cũ khi ghi PDF hoặc ZIP thất bại. Thử lại tạo đủ hai PDF cho ZIP và Drive.")
        } catch {
            print("Kiểm PDF thất bại:", error)
            exit(1)
        }
    }

    private static func run() async throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("CodexPDFOutput-" + UUID().uuidString)
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        let page = try paper()
        let input = root.appendingPathComponent("input.pdf")
        try page.data.write(to: input)
        let pages = Array(repeating: PDFComposer.Source.pdf(url: input, rotation: 0), count: 4)
        let destination = root.appendingPathComponent("previous.pdf")
        try PDFComposer.write(pages, to: destination)
        let prior = try Data(contentsOf: destination)
        for limit in [prior.count / 2, prior.count - 3, prior.count - 1] {
            try await expectRejected(at: limit) { try PDFComposer.write(pages, to: destination) }
            guard try Data(contentsOf: destination) == prior else { throw Failure.failed("Đã thay bản PDF trước") }
        }

        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: "17.12.45am")
        let id = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: id))
        let ready = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 120003"), status: .confirmed)
        try await expectRejected(at: 1400) { _ = try await BatchExporter.uploadFiles(batch: ready, store: store) }
        let files = try await BatchExporter.uploadFiles(batch: ready, store: store)
        guard files.count == 2 && files.allSatisfy({ CGPDFDocument($0 as CFURL)?.numberOfPages == 2 }) else {
            throw Failure.failed("Có PDF thiếu trang sau khi hết lỗi ghi")
        }

        let folder = root.appendingPathComponent("export")
        let first = try await BatchExporter.export(batch: ready, store: store, destination: folder)
        let pdfs = try fm.contentsOfDirectory(at: first.folder, includingPropertiesForKeys: nil)
        let previous = try Dictionary(uniqueKeysWithValues: (pdfs + [first.zip]).map { ($0, try Data(contentsOf: $0)) })
        guard pdfs.count == 2, let largest = pdfs.compactMap({ previous[$0]?.count }).max(),
              let archive = previous[first.zip], archive.count > largest + 200 else {
            throw Failure.failed("Thiếu PDF hoặc ZIP để thử ghi dở")
        }
        try await expectRejected(at: (largest + archive.count) / 2, reporting: first.zip.lastPathComponent) {
            _ = try await BatchExporter.export(batch: ready, store: store, destination: folder, conflict: .replace)
        }
        for (url, bytes) in previous {
            guard try Data(contentsOf: url) == bytes else { throw Failure.failed("Đã thay \(url.lastPathComponent)") }
        }
        let next = try await BatchExporter.export(batch: ready, store: store, destination: root.appendingPathComponent("retry"))
        let checked = try ZipReader.extractPDFs(zip: next.zip, into: root.appendingPathComponent("unpacked"))
        guard checked.pdfFiles.count == 2 else { throw Failure.failed("ZIP thiếu file sau khi thử lại") }
        for pdf in checked.pdfFiles {
            let expected = next.folder.appendingPathComponent(pdf.lastPathComponent)
            guard try Data(contentsOf: pdf) == Data(contentsOf: expected) else {
                throw Failure.failed("Nội dung \(pdf.lastPathComponent) trong ZIP khác bản xuất")
            }
        }
    }
}
