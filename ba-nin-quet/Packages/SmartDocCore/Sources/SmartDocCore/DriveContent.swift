import CryptoKit
import Foundation

/// Dấu nội dung của PDF lô quét trên Drive, để Mac và iPhone nhận ra file máy kia đã tải.
///
/// Hai máy dựng PDF riêng từ cùng các trang (đồng bộ chép nguyên file trang, giữ tên), nhưng PDF mang thời điểm tạo và
/// mã ngẫu nhiên nên MD5 khác nhau: chỉ so MD5 thì máy tải sau thấy "cùng tên khác nội dung". Dấu ở đây tính từ chính
/// những thứ quyết định nội dung PDF: từng trang theo thứ tự (tên file trang — chụp lại, cắt lại là file mới —, cỡ file,
/// độ xoay, kiểu làm rõ, canh theo hình giấy), loại giấy và khổ trang (`PaperFit.layoutVersion`). App ghi dấu vào
/// `properties` của file mới tải; máy kia thấy file cùng tên mang đúng dấu thì coi là đã có (`UploadOutcome.alreadyThere`).
///
/// File tải từ bản trước (chưa có dấu) vẫn chỉ so MD5 như cũ. Lô đơn không dùng dấu: file đơn dựng từ chữ người dùng gõ.
public enum DriveContent {
    /// Tên thuộc tính trên Drive. `properties` là thuộc tính công khai: chỉ chứa dấu băm, không có dữ liệu hồ sơ.
    /// Drive giới hạn tên + giá trị 124 byte; tên này cộng 64 ký tự băm là 80.
    public static let propertyKey = "baNinQuetContent"
    /// Đổi khi đổi cách tính dấu, để dấu cũ không bao giờ trùng dấu mới.
    static let version = 1

    /// Một trang như PDF dùng nó, kèm cỡ file trang (-1 khi không đọc được).
    public struct PageInput: Sendable {
        public let page: PageRecord
        public let fileSize: Int64

        public init(page: PageRecord, fileSize: Int64) {
            self.page = page
            self.fileSize = fileSize
        }
    }

    /// Dấu của một PDF: các trang của một loại giấy trong một hồ sơ, theo đúng thứ tự trong PDF.
    public static func key(kind: DocumentKind, pages: [PageInput], layout: Int = PaperFit.layoutVersion) -> String {
        var lines = ["banin-quet-content", String(version), kind.rawValue, "layout=\(layout)", "pages=\(pages.count)"]
        for input in pages {
            let page = input.page
            lines.append([(page.file as NSString).lastPathComponent, String(input.fileSize), String(page.rotation),
                          page.enhancement?.rawValue ?? "-", page.fitsPaper(in: kind) ? "fit" : "full"].joined(separator: "|"))
        }
        return SHA256.hash(data: Data(lines.joined(separator: "\n").utf8)).map { String(format: "%02x", $0) }.joined()
    }

    /// Dấu của từng PDF lô quét, theo tên file (`AB 123456-GCN.pdf`). Hồ sơ chưa có seri không có file nên không có dấu.
    public static func keys(batch: Batch, store: BatchStore) async -> [String: String] {
        guard !batch.isLandForm else { return [:] }
        var out: [String: String] = [:]
        for record in batch.cases {
            guard let serial = record.serial else { continue }
            for kind in DocumentKind.allCases {
                let pages = record.pages(kind)
                guard !pages.isEmpty else { continue }
                var inputs: [PageInput] = []
                for page in pages {
                    let url = await store.pageURL(batchID: batch.id, page: page)
                    let size = ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? NSNumber)?.int64Value ?? -1
                    inputs.append(PageInput(page: page, fileSize: size))
                }
                out[Naming.fileName(serial: serial, kind: kind).precomposedStringWithCanonicalMapping] = key(kind: kind, pages: inputs)
            }
        }
        return out
    }

    /// Cây tải lên của lô quét: mọi file vào `folders` (`<ngày>/<thôn>`), mỗi file mang dấu nội dung của nó và MD5 các bản
    /// đã gửi trước đó (`sent`, theo tên file; `BatchExporter.sentUploadChecksums`).
    public static func tree(_ files: [URL], folders: [String], batch: Batch, store: BatchStore,
                            sent: [String: Set<String>] = [:]) async -> [DriveTreeFile] {
        let keys = await keys(batch: batch, store: store)
        return files.map { file in
            DriveTreeFile(folders: folders, file: file, contentKey: keys[file.lastPathComponent.precomposedStringWithCanonicalMapping],
                          sent: sent[file.lastPathComponent] ?? [])
        }
    }
}
