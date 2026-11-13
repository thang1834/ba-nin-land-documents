import Foundation
import SmartDocCore

/// Lưu riêng một bản quét đang bị giữ để người dùng xem. Không đụng tới lô nào, trang hay cache xuất của lô.
enum HeldScanPDF {
    struct UnsafeDestination: LocalizedError {
        var errorDescription: String? {
            "Hãy chọn nơi lưu khác: không nằm trong thư viện Bá Nin Quét hay thư mục nhận từ iPhone, và khác file quét nguồn."
        }
    }

    /// `folders` là nơi app tự quản lý hoặc tự nhận file. `files` là file quét nguồn còn đang giữ.
    static func write(_ item: FailedScan, to destination: URL, avoiding folders: [URL], files: [URL]) throws {
        try check(destination, folders: folders, files: files)
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("HeldScan-\(UUID())")
        try FileManager.default.createDirectory(at: temp, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        defer { try? FileManager.default.removeItem(at: temp) }
        let pages = try item.pages.enumerated().map { index, page -> PDFComposer.Source in
            guard ["pdf", "jpg"].contains(page.fileExtension) else { throw SmartDocError.invalidImage }
            let local = temp.appendingPathComponent("\(index).\(page.fileExtension)")
            try page.data.write(to: local)
            return .page(url: local, rotation: page.rotation, enhancement: page.enhancement, fit: item.target.kind == .gcn)
        }
        let merged = temp.appendingPathComponent("copy.pdf")
        try PDFComposer.write(pages, to: merged)
        // Chỉ thay file người dùng đã chọn sau khi đủ mọi trang. Dựng lỗi thì file cũ còn nguyên.
        try Data(contentsOf: merged, options: .mappedIfSafe).write(to: destination, options: .atomic)
    }

    /// So theo thư mục cha cho tên file mới và theo đích thật cho file có sẵn, nên liên kết không lọt được.
    private static func check(_ destination: URL, folders: [URL], files: [URL]) throws {
        let fm = FileManager.default
        let parent = destination.deletingLastPathComponent().standardizedFileURL.resolvingSymlinksInPath()
        let file = parent.appendingPathComponent(destination.lastPathComponent).resolvingSymlinksInPath()
        let exists = fm.fileExists(atPath: file.path)
        for folder in folders where fm.fileExists(atPath: folder.path) {
            let root = folder.standardizedFileURL.resolvingSymlinksInPath()
            for item in exists ? [parent, file] : [parent] {
                var relation = FileManager.URLRelationship.other
                try fm.getRelationship(&relation, ofDirectoryAt: root, toItemAt: item)
                guard relation == .other else { throw UnsafeDestination() }
            }
        }
        guard exists else { return }
        let key = try file.resourceValues(forKeys: [.fileResourceIdentifierKey]).fileResourceIdentifier as? NSObject
        for source in files where fm.fileExists(atPath: source.path) {
            let sourceKey = try source.resourceValues(forKeys: [.fileResourceIdentifierKey]).fileResourceIdentifier as? NSObject
            if key != nil && key == sourceKey { throw UnsafeDestination() }
        }
    }
}
