import CoreGraphics
import Foundation
import SmartDocCore
import Testing

@Suite struct DayZIPTests {
    private func makePDF(at url: URL, pages: Int) throws -> Data {
        var box = CGRect(x: 0, y: 0, width: 240, height: 320)
        let context = try #require(CGContext(url as CFURL, mediaBox: &box, nil))
        for number in 1...pages {
            context.beginPDFPage(nil)
            context.setFillColor(gray: CGFloat(number) / CGFloat(pages + 1), alpha: 1)
            context.fill(box)
            context.endPDFPage()
        }
        context.closePDF()
        return try Data(contentsOf: url)
    }

    @Test func aFlatDayZIPKeepsDifferentFilesAndSurvivesAnUnreadableSource() async throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("CodexDayZIP-" + UUID().uuidString)
        let morning = root.appendingPathComponent("7.11.26am")
        let afternoon = root.appendingPathComponent("7.11.26pm")
        let output = root.appendingPathComponent("output")
        defer { try? fm.removeItem(at: root) }
        for dir in [morning, afternoon] { try fm.createDirectory(at: dir, withIntermediateDirectories: true) }
        let filename = "AB 100001-GT.pdf"
        let first = morning.appendingPathComponent(filename)
        let second = afternoon.appendingPathComponent(filename)
        let firstBytes = try makePDF(at: first, pages: 1)
        let secondBytes = try makePDF(at: second, pages: 3)
        let sources = [ExportArchive(id: "morning", files: [first]), ExportArchive(id: "afternoon", files: [second])]
        let store = try BatchStore(root: root.appendingPathComponent("store"))

        let result = try await BatchExporter.exportDay(name: "7.11.26", batches: [], archives: sources, store: store, destination: output)
        #expect(result.zip.lastPathComponent == "7.11.26.zip")
        let contents = try ZipReader.extractPDFs(zip: result.zip, into: root.appendingPathComponent("read"))
        let saved = try contents.pdfFiles.map { try Data(contentsOf: $0) }
        #expect(saved.count == 2 && saved.contains(firstBytes) && saved.contains(secondBytes))
        #expect(contents.pdfFiles.map(\.lastPathComponent).contains("AB 100001-GT (bản 2).pdf"))

        let previousZIP = try Data(contentsOf: result.zip)
        try Data("PDF giả bị hỏng".utf8).write(to: second)
        do {
            _ = try await BatchExporter.exportDay(name: "7.11.26", batches: [], archives: sources, store: store,
                                                  destination: output, conflict: .replace)
            Issue.record("Đã thay ZIP dù nguồn buổi chiều bị hỏng")
        } catch SmartDocError.exportSourceUnreadable(let name) {
            #expect(name == filename)
        }
        #expect(try Data(contentsOf: result.zip) == previousZIP)
        #expect(try Data(contentsOf: first) == firstBytes)
    }
}
