import Foundation

/// Đọc một bản vẽ MicroStation, tự chọn bộ đọc theo chữ ký đầu file: V8 là gói OLE (`D0 CF 11 E0`), V7 bắt đầu bằng
/// phần tử TCB (`08 09 FE 02`, bản 3D `C8 09 FE 02`).
public enum DgnReader {
    /// Phiên bản của cách đọc bản đồ thành thửa (bộ đọc V7/V8, giải chữ, `CadastralIndex`): tăng mỗi khi một trong các
    /// phần ấy cho ra kết quả khác, để chỉ mục đã nhớ trên máy người dùng được dựng lại (`MapIndexer.readerVersion`).
    public static let version = 1

    /// Trần một file: tờ địa chính lớn nhất trong thư mục bản đồ chừng 8 MB, bản đồ cả xã vài chục MB.
    public static let maxBytes = 256 * 1024 * 1024

    public static func read(url: URL) throws -> DgnDrawing {
        let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
        guard size <= maxBytes else { throw DgnReadError.unsupported("file lớn quá \(maxBytes / 1024 / 1024) MB") }
        return try read(data: Data(contentsOf: url, options: .mappedIfSafe))
    }

    public static func read(data: Data) throws -> DgnDrawing {
        if DgnV8Reader.isV8(data) { return try DgnV8Reader.read(data: data) }
        if DgnV7Reader.isV7(data) { return try DgnV7Reader.read(data: data) }
        throw DgnReadError.notDgn
    }
}
