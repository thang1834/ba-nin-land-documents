import CoreGraphics
import Foundation

public struct DocumentInfo: Hashable, Sendable {
    public let url: URL
    public let parsed: ParsedFileName
    public let pageCount: Int
    public let allA4: Bool
    /// MP của ảnh chính nhỏ nhất trong file; 0 nếu không đọc được.
    public let minMegapixels: Double
}

public enum BatchIssue: Hashable, Sendable {
    case missing(DocumentKind)
    case duplicate(DocumentKind)
    case nonCanonicalName(DocumentKind)
    case invalidSerial
    case unusualPageCount(DocumentKind, Int)
    case notA4(DocumentKind)
    case lowResolution(DocumentKind, Double)
    case unreadable(String)
    case serialMismatch(read: String)
    case serialUnverified

    /// Lỗi chặn so với cảnh báo.
    public var isError: Bool {
        switch self {
        case .missing, .duplicate, .invalidSerial, .unreadable: return true
        default: return false
        }
    }

    public var message: String {
        switch self {
        case .missing(let k): return "Thiếu file \(k.rawValue)"
        case .duplicate(let k): return "Trùng file \(k.rawValue)"
        case .nonCanonicalName(let k): return "Tên \(k.rawValue) chưa đúng mẫu"
        case .invalidSerial: return "Số seri không đúng dạng"
        case .unusualPageCount(let k, let n): return "\(k.rawValue) có \(n) trang"
        case .notA4(let k): return "\(k.rawValue) không phải A4"
        case .lowResolution(let k, let mp): return String(format: "Ảnh %@ thấp (%.1f MP)", k.rawValue, mp)
        case .unreadable(let f): return "Không đọc được \(f)"
        case .serialMismatch(let r): return "Trên GCN đọc được \(r), khác tên file"
        case .serialUnverified: return "Không đọc lại được số seri"
        }
    }
}

public struct CaseReport: Identifiable, Hashable, Sendable {
    public var id: String { key }
    public let key: String
    public var serial: Serial?
    public var gcn: DocumentInfo?
    public var gt: DocumentInfo?
    public var issues: [BatchIssue]
    /// Tên các PDF cùng hồ sơ, cùng loại, bị file đọc sau thay chỗ ở `gcn`/`gt`.
    public var duplicateFiles: [String] = []

    /// Mã của đơn khi các file mang tên `CHUACOGIAY_…` thay cho số seri (`CHUACOGIAY_09876_7_10 - GCN.pdf`): hồ sơ của một
    /// Đơn đăng ký đất đai, không có số seri để kiểm hay sửa.
    public var formCode: String? { serial == nil && LandForm.isCaseCode(key) ? key : nil }

    public var hasError: Bool { issues.contains(where: \.isError) }
    public var hasWarning: Bool { !issues.isEmpty && !hasError }
    public var displayName: String { serial?.description ?? key }
}

public struct BatchReport: Sendable {
    public let name: String
    public let folder: URL
    public var cases: [CaseReport]
    /// PDF không phải GCN/GT; không tính vào hồ sơ.
    public var otherFiles: [String]

    public var okCount: Int { cases.filter { $0.issues.isEmpty }.count }
    public var errorCount: Int { cases.filter(\.hasError).count }
    public var warningCount: Int { cases.filter(\.hasWarning).count }
}

/// Kiểm tra một lô trên ổ đĩa. Chỉ đọc, không bao giờ sửa file nguồn.
public enum BatchValidator {
    /// Dưới các mức này là rõ ràng kém; thấp hơn nhiều so với p10 đang có (6,9 và 1,7 MP).
    public static let lowMegapixels: [DocumentKind: Double] = [.gcn: 2.0, .gt: 0.5]

    private static func close(_ a: CGFloat, _ b: CGFloat) -> Bool { abs(a - b) < 6 }

    private static func isA4(_ box: CGRect) -> Bool {
        let short = min(box.width, box.height), long = max(box.width, box.height)
        return close(short, PDFComposer.a4Short) && close(long, PDFComposer.a4Long)
    }

    /// Kích thước ảnh lớn nhất trên trang, đọc trực tiếp từ XObject.
    static func largestImage(_ page: CGPDFPage) -> Double {
        guard let pageDict = page.dictionary else { return 0 }
        var resources: CGPDFDictionaryRef?
        guard CGPDFDictionaryGetDictionary(pageDict, "Resources", &resources), let res = resources else { return 0 }
        var xobjects: CGPDFDictionaryRef?
        guard CGPDFDictionaryGetDictionary(res, "XObject", &xobjects), let xo = xobjects else { return 0 }
        final class Box { var value = 0.0 }
        let box = Box()
        CGPDFDictionaryApplyBlock(xo, { _, object, info in
            var stream: CGPDFStreamRef?
            guard CGPDFObjectGetValue(object, .stream, &stream), let stream,
                  let dict = CGPDFStreamGetDictionary(stream) else { return true }
            var w: CGPDFInteger = 0, h: CGPDFInteger = 0
            if CGPDFDictionaryGetInteger(dict, "Width", &w), CGPDFDictionaryGetInteger(dict, "Height", &h) {
                let result = Unmanaged<Box>.fromOpaque(info!).takeUnretainedValue()
                result.value = max(result.value, Double(w * h) / 1_000_000)
            }
            return true
        }, Unmanaged.passUnretained(box).toOpaque())
        return box.value
    }

    public static func inspect(url: URL, parsed: ParsedFileName) -> DocumentInfo? {
        guard let doc = CGPDFDocument(url as CFURL), doc.numberOfPages > 0 else { return nil }
        var allA4 = true
        var minMP = Double.greatestFiniteMagnitude
        for i in 1...doc.numberOfPages {
            guard let page = doc.page(at: i) else { continue }
            allA4 = allA4 && isA4(page.getBoxRect(.mediaBox))
            minMP = min(minMP, largestImage(page))
        }
        return DocumentInfo(url: url, parsed: parsed, pageCount: doc.numberOfPages, allA4: allA4,
                            minMegapixels: minMP == .greatestFiniteMagnitude ? 0 : minMP)
    }

    public static func validate(folder: URL) throws -> BatchReport {
        let entries = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension.lowercased() == "pdf" }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
        var grouped: [String: CaseReport] = [:]
        var others: [String] = []
        for url in entries {
            guard let parsed = Naming.parse(fileName: url.lastPathComponent) else {
                others.append(url.lastPathComponent)
                continue
            }
            let key = parsed.serial?.compact ?? parsed.rawKey
            var report = grouped[key] ?? CaseReport(key: key, serial: parsed.serial, gcn: nil, gt: nil, issues: [])
            guard let info = inspect(url: url, parsed: parsed) else {
                report.issues.append(.unreadable(url.lastPathComponent))
                grouped[key] = report
                continue
            }
            let existing = parsed.kind == .gcn ? report.gcn : report.gt
            if let existing {
                report.issues.append(.duplicate(parsed.kind))
                report.duplicateFiles.append(existing.url.lastPathComponent)
            }
            if parsed.kind == .gcn { report.gcn = info } else { report.gt = info }
            grouped[key] = report
        }
        var cases = Array(grouped.values)
        for i in cases.indices { cases[i].issues.append(contentsOf: issues(for: cases[i])) }
        cases.sort { $0.key < $1.key }
        return BatchReport(name: folder.lastPathComponent, folder: folder, cases: cases, otherFiles: others)
    }

    private static func issues(for report: CaseReport) -> [BatchIssue] {
        var out: [BatchIssue] = []
        // Hồ sơ đơn mang mã thay cho số seri, và tên `<mã> - GCN.pdf` của nó là tên đúng: không có gì để sửa tên.
        let isForm = report.formCode != nil
        if report.serial == nil, !isForm { out.append(.invalidSerial) }
        let unreadable = report.issues.contains { if case .unreadable = $0 { return true } else { return false } }
        if !unreadable {
            if report.gcn == nil { out.append(.missing(.gcn)) }
            if report.gt == nil { out.append(.missing(.gt)) }
        }
        for (kind, doc) in [(DocumentKind.gcn, report.gcn), (.gt, report.gt)] {
            guard let doc else { continue }
            if !isForm, !doc.parsed.isCanonical { out.append(.nonCanonicalName(kind)) }
            if !doc.allA4 { out.append(.notA4(kind)) }
            if isForm, kind == .gcn {
                // Tờ đơn một trang hay kèm trang danh sách thửa đều đúng; đơn app dựng là chữ, ảnh duy nhất trên đó là
                // chữ ký nhỏ, không phải ảnh quét kém.
                continue
            }
            // GT của đơn lưu từ bản 1.0.71 là một trang in cả hai mặt thẻ.
            let usual = kind == .gcn ? doc.pageCount == 2
                : (doc.pageCount == 2 || doc.pageCount == 4 || (isForm && doc.pageCount == 1))
            if !usual { out.append(.unusualPageCount(kind, doc.pageCount)) }
            if doc.minMegapixels > 0, doc.minMegapixels < (lowMegapixels[kind] ?? 0) {
                out.append(.lowResolution(kind, doc.minMegapixels))
            }
        }
        return out
    }

    /// Đọc lại seri trên GCN để so với tên file. Chỉ tạo cảnh báo, không tự sửa tên.
    public static func verifySerial(_ report: CaseReport, reader: SerialReader) -> BatchIssue? {
        guard let gcn = report.gcn, let serial = report.serial,
              let doc = CGPDFDocument(gcn.url as CFURL) else { return nil }
        guard let cover = doc.page(at: 1), let image = ImageTools.render(page: cover, maxEdge: 3400) else { return .serialUnverified }
        let reading = reader.read(image: image)
        if reading.candidates.contains(where: { $0.serial == serial }) { return nil }
        guard let top = reading.candidates.first else { return .serialUnverified }
        return .serialMismatch(read: top.serial.description)
    }
}
