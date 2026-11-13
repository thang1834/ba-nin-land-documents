import Foundation
import Testing
@testable import SmartDocCore

@Suite struct DocxArchiveTests {
    private static let fixtures = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/LandForms")

    @Test func readsEveryPartOfAWordFileAndWritesItBack() throws {
        let source = try Data(contentsOf: Self.fixtures.appendingPathComponent("dat_o_ky.docx"))
        let archive = try DocxArchive(data: source)
        #expect(archive.names.first == "[Content_Types].xml")
        let body = try #require(archive.text("word/document.xml"))
        #expect(body.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(archive.names.contains { $0.hasPrefix("word/media/") })

        let written = try archive.data()
        let again = try DocxArchive(data: written)
        #expect(again.names == archive.names)
        for name in archive.names { #expect(again[name] == archive[name]) }
        // Cùng nội dung thì cùng byte.
        let twice = try again.data()
        #expect(twice == written)
        // Phần XML được nén (styles.xml của mẫu 350 KB): file ghi ra không phình thành vài trăm KB.
        #expect(written.count < 80_000)
        // Bộ đọc của hệ thống cũng mở được file vừa ghi.
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("docx-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("thu.docx")
        try written.write(to: file)
        let unzip = Process()
        unzip.executableURL = URL(fileURLWithPath: "/usr/bin/unzip")
        unzip.arguments = ["-tqq", file.path]
        try unzip.run()
        unzip.waitUntilExit()
        #expect(unzip.terminationStatus == 0)
    }

    @Test func partsCanBeReplacedAddedAndRemoved() throws {
        let source = try Data(contentsOf: Self.fixtures.appendingPathComponent("dat_o.docx"))
        var archive = try DocxArchive(data: source)
        archive["word/document.xml"] = Data("<x/>".utf8)
        archive["word/media/moi.png"] = Data([1, 2, 3])
        archive["docProps/custom.xml"] = nil
        let again = try DocxArchive(data: try archive.data())
        #expect(again.text("word/document.xml") == "<x/>")
        #expect(again["word/media/moi.png"] == Data([1, 2, 3]))
        #expect(again["docProps/custom.xml"] == nil)
        #expect(again.names.last == "word/media/moi.png")
    }

    @Test func refusesWhatIsNotAWordFile() {
        #expect(throws: DocxArchive.Failure.notAnArchive) { _ = try DocxArchive(data: Data("không phải zip".utf8)) }
        #expect(throws: DocxArchive.Failure.notAnArchive) { _ = try DocxArchive(data: Data()) }
    }

    @Test func refusesADamagedFile() throws {
        var bytes = try Data(contentsOf: Self.fixtures.appendingPathComponent("dat_o.docx"))
        // Sửa một byte giữa dữ liệu nén: CRC hoặc bước giải nén phải bắt được.
        bytes[bytes.count / 3] ^= 0xFF
        #expect(throws: (any Error).self) { _ = try DocxArchive(data: bytes) }
    }
}
