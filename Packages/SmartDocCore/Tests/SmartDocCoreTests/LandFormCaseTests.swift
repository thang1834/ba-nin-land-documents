import Foundation
import Testing
@testable import SmartDocCore

/// Lưu hồ sơ đơn ra thư mục: đúng tên, không đè, thất bại không để lại gì.
@Suite struct LandFormCaseTests {
    private let code = "CHUACOGIAY_07519_45_123"
    private let form = Data("%PDF-1.4 đơn".utf8)
    private let card = Data("%PDF-1.4 thẻ".utf8)

    private func root() throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("LandFormCase-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        return root
    }

    /// Mọi file và thư mục dưới gốc, đường dẫn tương đối, kể cả mục ẩn.
    private func tree(_ root: URL) -> [String] {
        (FileManager.default.subpaths(atPath: root.path) ?? []).map { $0.precomposedStringWithCanonicalMapping }.sorted()
    }

    @Test func writesTheSignedFormAndTheCardPageUnderTheHamlet() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        let folder = try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root)
        #expect(folder.standardizedFileURL == root.appendingPathComponent("An Đức/\(code)").standardizedFileURL)
        #expect(tree(root) == ["An Đức", "An Đức/\(code)", "An Đức/\(code)/\(code) - GCN.pdf", "An Đức/\(code)/\(code) - GT.pdf"])
        let savedForm = try Data(contentsOf: folder.appendingPathComponent("\(code) - GCN.pdf"))
        let savedCard = try Data(contentsOf: folder.appendingPathComponent("\(code) - GT.pdf"))
        #expect(savedForm == form)
        #expect(savedCard == card)
    }

    @Test func formWithoutCardsHasNoCardFile() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        try LandFormCase.save(formPDF: form, cardPDF: nil, code: code, hamlet: "An Đức", root: root)
        try LandFormCase.save(formPDF: form, cardPDF: Data(), code: "CHUACOGIAY_07519_45_124", hamlet: "An Đức", root: root)
        #expect(tree(root) == ["An Đức", "An Đức/CHUACOGIAY_07519_45_123", "An Đức/CHUACOGIAY_07519_45_123/CHUACOGIAY_07519_45_123 - GCN.pdf",
                               "An Đức/CHUACOGIAY_07519_45_124", "An Đức/CHUACOGIAY_07519_45_124/CHUACOGIAY_07519_45_124 - GCN.pdf"])
    }

    @Test func createsTheRootWhenItIsMissing() throws {
        let parent = try root()
        defer { try? FileManager.default.removeItem(at: parent) }
        let root = parent.appendingPathComponent("don_da_ky")
        try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root)
        #expect(FileManager.default.fileExists(atPath: root.appendingPathComponent("An Đức/\(code)/\(code) - GCN.pdf").path))
    }

    @Test func anExistingCaseIsNeverOverwritten() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        let folder = try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root)
        let before = tree(root)
        let other = Data("%PDF-1.4 đơn của người khác".utf8)
        #expect(throws: LandFormCase.Failure.exists("An Đức/\(code)")) {
            try LandFormCase.save(formPDF: other, cardPDF: nil, code: code, hamlet: "An Đức", root: root)
        }
        #expect(tree(root) == before)
        let kept = try Data(contentsOf: folder.appendingPathComponent("\(code) - GCN.pdf"))
        #expect(kept == form)
        #expect(FileManager.default.fileExists(atPath: folder.appendingPathComponent("\(code) - GT.pdf").path))
        // Cùng mã ở thôn khác là hồ sơ khác.
        try LandFormCase.save(formPDF: other, cardPDF: nil, code: code, hamlet: "Đồng Tâm", root: root)
        #expect(tree(root).contains("Đồng Tâm/\(code)/\(code) - GCN.pdf"))
        let message = LandFormCase.Failure.exists("An Đức/\(code)").errorDescription
        #expect(message == "Hồ sơ \(code) đã có trong thôn An Đức — không ghi đè.")
    }

    @Test func sameNameInAnotherSpellingCountsAsExisting() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root)
        let before = tree(root)
        // Tên thôn gõ bằng dấu tách rời và mã viết thường vẫn là hồ sơ đó.
        let decomposed = "An Đức".decomposedStringWithCanonicalMapping
        #expect(decomposed.unicodeScalars.count > "An Đức".unicodeScalars.count)
        #expect(throws: LandFormCase.Failure.exists("An Đức/\(code.lowercased())")) {
            try LandFormCase.save(formPDF: form, cardPDF: nil, code: code.lowercased(), hamlet: " \(decomposed) ", root: root)
        }
        #expect(tree(root) == before)
    }

    @Test func namesThatCannotBeFoldersAreRefused() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        for bad in ["", "   ", ".an", "..", "An/Đức", "../ngoai", "An:Đức", "An\u{0}Đức", "An\nĐức"] {
            #expect(throws: LandFormCase.Failure.invalidName(bad), "thôn \(bad.debugDescription)") {
                try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: bad, root: root)
            }
            #expect(throws: LandFormCase.Failure.invalidName(bad), "mã \(bad.debugDescription)") {
                try LandFormCase.save(formPDF: form, cardPDF: card, code: bad, hamlet: "An Đức", root: root)
            }
        }
        #expect(tree(root).isEmpty)
        #expect(!FileManager.default.fileExists(atPath: root.deletingLastPathComponent().appendingPathComponent("ngoai").path))
    }

    @Test func failureLeavesNothingBehind() throws {
        let root = try root()
        defer {
            try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: root.appendingPathComponent("Khóa").path)
            try? FileManager.default.removeItem(at: root)
        }
        // Đơn rỗng không phải là hồ sơ.
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: Data(), cardPDF: card, code: code, hamlet: "An Đức", root: root)
        }
        #expect(tree(root).isEmpty)

        // Thư mục thôn không cho ghi: không tạo được thư mục tạm.
        let locked = root.appendingPathComponent("Khóa")
        try FileManager.default.createDirectory(at: locked, withIntermediateDirectories: true)
        try FileManager.default.setAttributes([.posixPermissions: 0o555], ofItemAtPath: locked.path)
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "Khóa", root: root)
        }
        #expect(tree(root) == ["Khóa"])

        // Gốc là một file: không tạo được gì bên dưới, và file đó còn nguyên.
        let file = root.appendingPathComponent("la-file")
        try Data("x".utf8).write(to: file)
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: file)
        }
        #expect(tree(root) == ["Khóa", "la-file"])

        // Tên thôn trùng một file có sẵn: thư mục thôn không tạo được, file đó còn nguyên.
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "la-file", root: root)
        }
        #expect(tree(root) == ["Khóa", "la-file"])
        let untouched = try Data(contentsOf: file)
        #expect(untouched == Data("x".utf8))

        // Gốc chưa có mà lưu hỏng thì gốc cũng không được tạo ra.
        let missing = locked.appendingPathComponent("goc-moi")
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: missing)
        }
        #expect(tree(root) == ["Khóa", "la-file"])
    }

    @Test func failureHalfwayRemovesTheStagingFolder() throws {
        struct DiskFull: Error {}
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        // Ghi xong đơn thì hỏng ở trang thẻ: thư mục tạm và thư mục thôn vừa tạo đều phải mất.
        var written: [String] = []
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root) { data, url in
                if url.lastPathComponent.hasSuffix("GT.pdf") { throw DiskFull() }
                try data.write(to: url)
                written.append(url.deletingLastPathComponent().lastPathComponent + "/" + url.lastPathComponent)
            }
        }
        #expect(written == [".\(code).dang_luu/\(code) - GCN.pdf"])
        #expect(tree(root).isEmpty)

        // Thư mục thôn có sẵn (đã có hồ sơ khác) thì còn nguyên.
        try LandFormCase.save(formPDF: form, cardPDF: nil, code: "CHUACOGIAY_07519_1_1", hamlet: "An Đức", root: root)
        let before = tree(root)
        #expect(throws: LandFormCase.Failure.notWritten(code)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root) { _, _ in throw DiskFull() }
        }
        #expect(tree(root) == before)

        // Tên dài quá mức hệ thống file cho phép: thư mục thôn vừa tạo cũng được gỡ.
        let long = String(repeating: "9", count: 250)
        #expect(throws: LandFormCase.Failure.notWritten(long)) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: long, hamlet: "Đồng Tâm", root: root)
        }
        #expect(tree(root) == before)
    }

    @Test func caseSavedMeanwhileUnderTheSameCodeIsNotReplaced() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        let target = root.appendingPathComponent("An Đức/\(code)")
        let theirs = Data("%PDF-1.4 đơn lưu từ cửa sổ khác".utf8)
        // Trong lúc đang ghi vào thư mục tạm, cửa sổ khác lưu xong hồ sơ cùng mã.
        #expect(throws: LandFormCase.Failure.exists("An Đức/\(code)")) {
            try LandFormCase.save(formPDF: form, cardPDF: card, code: code, hamlet: "An Đức", root: root) { data, url in
                try data.write(to: url)
                guard !FileManager.default.fileExists(atPath: target.path) else { return }
                try FileManager.default.createDirectory(at: target, withIntermediateDirectories: true)
                try theirs.write(to: target.appendingPathComponent("\(code) - GCN.pdf"))
            }
        }
        #expect(tree(root) == ["An Đức", "An Đức/\(code)", "An Đức/\(code)/\(code) - GCN.pdf"])
        let kept = try Data(contentsOf: target.appendingPathComponent("\(code) - GCN.pdf"))
        #expect(kept == theirs)
    }

    @Test func leftoverStagingFolderFromAnInterruptedSaveIsReplaced() throws {
        let root = try root()
        defer { try? FileManager.default.removeItem(at: root) }
        let stale = root.appendingPathComponent("An Đức/.\(code).dang_luu")
        try FileManager.default.createDirectory(at: stale, withIntermediateDirectories: true)
        try Data("dở".utf8).write(to: stale.appendingPathComponent("\(code) - GT.pdf"))
        try Data("rác".utf8).write(to: stale.appendingPathComponent("rac.tmp"))
        try LandFormCase.save(formPDF: form, cardPDF: nil, code: code, hamlet: "An Đức", root: root)
        #expect(tree(root) == ["An Đức", "An Đức/\(code)", "An Đức/\(code)/\(code) - GCN.pdf"])
    }

    @Test func messagesTellWhatToDo() {
        #expect(LandFormCase.Failure.invalidName("a/b").errorDescription?.contains("\"a/b\"") == true)
        #expect(LandFormCase.Failure.notWritten(code).errorDescription?.contains(code) == true)
        #expect(LandFormCase.Failure.notWritten(code).errorDescription?.contains("quyền ghi") == true)
    }
}
