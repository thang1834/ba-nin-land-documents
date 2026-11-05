import Foundation
import SmartDocCore

// Kiểm tra các lô đã có trên ổ đĩa. Chỉ đọc; chỉ in thống kê, không in tên hồ sơ.
// Dùng: batch-check <thư mục chứa các lô>

guard CommandLine.arguments.count > 1 else {
    print("Dùng: batch-check <thư mục chứa các lô>")
    exit(2)
}
let root = URL(fileURLWithPath: CommandLine.arguments[1])
var total = 0
var tally: [String: Int] = [:]
for dir in ((try? FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: [.isDirectoryKey])) ?? [])
    .sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
    guard (try? dir.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true, !dir.lastPathComponent.hasPrefix("Bản đồ") else { continue }
    guard let report = try? BatchValidator.validate(folder: dir), !report.cases.isEmpty else { continue }
    total += report.cases.count
    print(report.name, "| hồ sơ", report.cases.count, "| đạt", report.okCount, "| cảnh báo", report.warningCount, "| lỗi", report.errorCount)
    for c in report.cases {
        for issue in c.issues {
            let label: String
            switch issue {
            case .missing(let k): label = "thiếu \(k.rawValue)"
            case .duplicate(let k): label = "trùng \(k.rawValue)"
            case .nonCanonicalName(let k): label = "tên kiểu cũ \(k.rawValue)"
            case .invalidSerial: label = "seri sai dạng"
            case .unusualPageCount(let k, let n): label = "\(k.rawValue) \(n) trang"
            case .notA4(let k): label = "\(k.rawValue) không A4"
            case .lowResolution(let k, _): label = "ảnh thấp \(k.rawValue)"
            case .unreadable: label = "không đọc được"
            case .serialMismatch: label = "seri khác tên"
            case .serialUnverified: label = "không đọc lại được"
            }
            tally[label, default: 0] += 1
        }
    }
}
print("tổng hồ sơ:", total)
for (k, v) in tally.sorted(by: { $0.key < $1.key }) { print(" ", k, v) }

// Thử mở mọi ZIP bằng ZipReader; giải nén vào thư mục tạm rồi xóa, chỉ in số lượng.
let scratch = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-zipcheck-\(UUID().uuidString)")
defer { try? FileManager.default.removeItem(at: scratch) }
var opened = 0, failed = 0, pdfs = 0
var reasons: [String: Int] = [:]
for zip in ((try? FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)) ?? []) where zip.pathExtension.lowercased() == "zip" {
    do {
        let out = try ZipReader.extractPDFs(zip: zip, into: scratch)
        opened += 1
        pdfs += out.pdfFiles.count
        try? FileManager.default.removeItem(at: out.folder)
    } catch {
        failed += 1
        reasons[error.localizedDescription, default: 0] += 1
    }
}
print("ZIP mở được:", opened, "| lỗi:", failed, "| PDF:", pdfs, reasons)
