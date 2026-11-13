import Darwin
import Foundation

/// Hồ sơ đơn đăng ký của thửa chưa có GCN, lưu thành `<gốc>/<thôn>/<mã>/` với `<mã>_GCN.pdf` (đơn đã ký) và
/// `<mã>_GT.pdf` (trang thẻ căn cước): đúng dạng thư mục mà bước đọc đơn đã ký về sau nhận.
public enum LandFormCase {
    public enum Failure: LocalizedError, Equatable {
        /// Hồ sơ đã có; giá trị kèm là "<thôn>/<mã>".
        case exists(String)
        /// Tên thôn hay mã hồ sơ không dùng làm tên thư mục được; giá trị kèm là tên đó.
        case invalidName(String)
        /// Không ghi được; giá trị kèm là mã hồ sơ.
        case notWritten(String)

        public var errorDescription: String? {
            switch self {
            case .exists(let path):
                let parts = path.split(separator: "/", maxSplits: 1).map(String.init)
                guard parts.count == 2 else { return "Hồ sơ \(path) đã có — không ghi đè." }
                return "Hồ sơ \(parts[1]) đã có trong thôn \(parts[0]) — không ghi đè."
            case .invalidName(let name):
                return "Tên \"\(name)\" không dùng làm tên thư mục được: không để trống, không có \"/\" hay \":\", "
                    + "không bắt đầu bằng dấu chấm — sửa lại rồi lưu."
            case .notWritten(let code):
                return "Chưa ghi được hồ sơ \(code). Chưa có gì được lưu. "
                    + "Hãy kiểm tra chỗ trống và quyền ghi của thư mục rồi lưu lại."
            }
        }
    }

    /// Ghi hồ sơ rồi trả về thư mục của nó. Dựng trọn trong thư mục tạm `.<mã>.dang_luu` cạnh đích rồi đổi tên một lần,
    /// nên nơi khác đang đọc thư mục thôn không bao giờ thấy hồ sơ dở; thất bại thì không để lại gì. Đích đã có thì từ
    /// chối, không đè.
    @discardableResult
    public static func save(formPDF: Data, cardPDF: Data?, code: String, hamlet: String, root: URL) throws -> URL {
        try save(formPDF: formPDF, cardPDF: cardPDF, code: code, hamlet: hamlet, root: root) { try $0.write(to: $1) }
    }

    /// `write` ghi một file; tách riêng để test làm hỏng việc ghi giữa chừng.
    static func save(formPDF: Data, cardPDF: Data?, code: String, hamlet: String, root: URL,
                     write: (Data, URL) throws -> Void) throws -> URL {
        let hamlet = try folderName(hamlet), code = try folderName(code)
        guard !formPDF.isEmpty else { throw Failure.notWritten(code) }
        let files = FileManager.default
        // Thư mục thôn đã có dưới cách viết khác (dấu tách rời, hoa thường) thì dùng lại, không mở thư mục thứ hai.
        let folder = entry(named: hamlet, in: root) ?? root.appendingPathComponent(hamlet, isDirectory: true)
        let target = folder.appendingPathComponent(code, isDirectory: true)
        let taken = Failure.exists("\(hamlet)/\(code)")
        guard entry(named: code, in: folder) == nil else { throw taken }

        let newRoot = !files.fileExists(atPath: root.path), newFolder = !files.fileExists(atPath: folder.path)
        let staging = folder.appendingPathComponent(".\(code).dang_luu", isDirectory: true)
        do {
            try files.createDirectory(at: folder, withIntermediateDirectories: true)
            // Thư mục tạm sót lại từ lần lưu bị ngắt giữa chừng.
            try? files.removeItem(at: staging)
            try files.createDirectory(at: staging, withIntermediateDirectories: false)
            try write(formPDF, staging.appendingPathComponent(fileName(code: code, kind: .gcn)))
            if let cardPDF, !cardPDF.isEmpty {
                try write(cardPDF, staging.appendingPathComponent(fileName(code: code, kind: .gt)))
            }
            try rename(staging, to: target, taken: taken)
        } catch {
            try? files.removeItem(at: staging)
            // `rmdir` chỉ gỡ thư mục trống: thư mục thôn và thư mục gốc vừa tạo cho lần lưu này, không đụng thứ có sẵn.
            if newFolder { _ = rmdir(folder.path) }
            if newRoot { _ = rmdir(root.path) }
            throw (error as? Failure) ?? Failure.notWritten(code)
        }
        return target
    }

    /// Tên file của một hồ sơ đơn: "<mã>_GCN.pdf" là tờ đơn, "<mã>_GT.pdf" là thẻ căn cước, tức
    /// `CHUACOGIAY_<mã xã>_<tờ>_<thửa>_GCN.pdf` (dạng nơi nhận hồ sơ đơn yêu cầu; bản 1.0.71 viết "<mã>_GCN.pdf", bộ kiểm
    /// lô vẫn đọc được tên đó). Một chỗ đặt tên cho cả lúc lưu, lúc xuất lô đơn và lúc tìm theo tên file.
    public static func fileName(code: String, kind: DocumentKind) -> String { "\(code)_\(kind.rawValue).pdf" }

    /// Tên thư mục dạng NFC, bỏ khoảng trắng hai đầu. Từ chối tên trống, có dấu phân cách đường dẫn, hay bắt đầu bằng
    /// dấu chấm (thư mục ẩn, và ".." trỏ ra ngoài thư mục gốc). Luật chung cho thư mục thôn và thư mục mã, cả khi lưu
    /// một hồ sơ lẫn khi xuất cả lô đơn.
    public static func folderName(_ raw: String) throws -> String {
        let name = raw.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, !name.hasPrefix("."), !name.contains("/"), !name.contains(":"),
              !name.unicodeScalars.contains(where: { $0.properties.generalCategory == .control }) else {
            throw Failure.invalidName(raw)
        }
        return name
    }

    /// Mục trong thư mục có cùng tên, không phân biệt hoa thường và cách ghi dấu. Ổ mạng và ổ định dạng khác có thể coi
    /// "An Đức" ghi hai kiểu Unicode là hai thư mục; với người dùng đó là một.
    private static func entry(named name: String, in folder: URL) -> URL? {
        let direct = folder.appendingPathComponent(name)
        if FileManager.default.fileExists(atPath: direct.path) { return direct }
        let key = name.lowercased()
        guard let names = try? FileManager.default.contentsOfDirectory(atPath: folder.path) else { return nil }
        return names.first { $0.precomposedStringWithCanonicalMapping.lowercased() == key }
            .map { folder.appendingPathComponent($0) }
    }

    /// Đổi tên một bước và không bao giờ đè: hồ sơ cùng mã vừa xuất hiện ở đích (lưu từ cửa sổ khác) thì báo đã có.
    private static func rename(_ source: URL, to target: URL, taken: Failure) throws {
        if renamex_np(source.path, target.path, UInt32(RENAME_EXCL)) == 0 { return }
        let code = errno
        switch code {
        case EEXIST, ENOTEMPTY:
            throw taken
        case ENOTSUP, EINVAL:
            // Ổ không hỗ trợ đổi tên loại trừ (ổ mạng, exFAT). `moveItem` cũng không đè lên đích đã có.
            guard !FileManager.default.fileExists(atPath: target.path) else { throw taken }
            try FileManager.default.moveItem(at: source, to: target)
        default:
            throw POSIXError(POSIXErrorCode(rawValue: code) ?? .EIO)
        }
    }
}
