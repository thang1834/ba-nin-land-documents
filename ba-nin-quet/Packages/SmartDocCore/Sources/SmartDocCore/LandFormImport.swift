import CoreGraphics
import Foundation
import PDFKit

/// Một file PDF đơn có sẵn đã tách thành hồ sơ đơn: thông tin đọc từ chữ của PDF, các trang giữ nguyên làm trang quét.
public struct LandFormImportResult: Sendable {
    public var record: LandFormRecord
    /// Các trang đơn (và trang danh sách thửa), mỗi trang là PDF một trang giữ nguyên dữ liệu gốc: vào ô Đơn của hồ sơ.
    public var formPages: [PagePayload]
    /// Trang căn cước (nếu file có): vào GT của hồ sơ.
    public var cardPages: [PagePayload]

    public init(record: LandFormRecord, formPages: [PagePayload], cardPages: [PagePayload]) {
        self.record = record
        self.formPages = formPages
        self.cardPages = cardPages
    }
}

/// Đọc file PDF Đơn đăng ký đất đai có sẵn (trang Nhập đơn của ba-nin in bằng Chrome, hoặc chính app này dựng) thành một
/// hồ sơ đơn. Chỉ đọc lớp chữ thật của PDF, không nhận dạng chữ: file quét không có lớp chữ thì không phải việc của chỗ này.
public enum LandFormImport {
    public enum Failure: LocalizedError, Equatable {
        /// File không phải Đơn đăng ký đất đai (không có tiêu đề đơn trong lớp chữ).
        case notAForm(String)
        case unreadable(String)

        public var errorDescription: String? {
            switch self {
            case .notAForm(let name): return "\(name) không phải file Đơn đăng ký đất đai."
            case .unreadable(let name): return "Không đọc được \(name)."
            }
        }
    }

    /// Tiêu đề in trên cả ba mẫu.
    static let title = "ĐƠN ĐĂNG KÝ ĐẤT ĐAI"

    /// File PDF có phải Đơn đăng ký đất đai không (xem lớp chữ của trang đầu).
    public static func looksLikeForm(pdf url: URL) -> Bool {
        guard let document = PDFDocument(url: url) else { return false }
        return hasTitle(document)
    }

    /// Như `looksLikeForm(pdf:)` cho dữ liệu đã nằm trong bộ nhớ (file kéo thả, file tải về).
    public static func looksLikeForm(pdfData data: Data) -> Bool {
        guard let document = PDFDocument(data: data) else { return false }
        return hasTitle(document)
    }

    /// Trang đầu có tiêu đề đơn, dòng "Kính gửi" và ô họ tên. Chỉ có tiêu đề thì chưa đủ: bản in "Danh sách người đã làm"
    /// của trang Nhập đơn cũng nhắc tới "ĐƠN ĐĂNG KÝ ĐẤT ĐAI" mà không phải là đơn.
    private static func hasTitle(_ document: PDFDocument) -> Bool {
        guard !document.isLocked, let first = document.page(at: 0) else { return false }
        return LandFormImportFields.isForm(LandForm.tidy(first.string ?? ""))
    }

    /// Đọc một file PDF đơn (do trang Nhập đơn của ba-nin in ra, hoặc do app này xuất).
    public static func read(pdf url: URL) throws -> LandFormImportResult {
        guard let data = try? Data(contentsOf: url) else { throw Failure.unreadable(url.lastPathComponent) }
        return try read(pdfData: data, name: url.lastPathComponent)
    }

    /// Đọc đơn từ dữ liệu PDF; `name` là tên file để báo lỗi.
    public static func read(pdfData data: Data, name: String) throws -> LandFormImportResult {
        guard let document = PDFDocument(data: data), !document.isLocked, document.pageCount > 0,
              let provider = CGDataProvider(data: data as CFData), let raw = CGPDFDocument(provider),
              raw.numberOfPages == document.pageCount else { throw Failure.unreadable(name) }
        guard hasTitle(document) else { throw Failure.notAForm(name) }

        // Trang có chữ là trang đơn hay trang danh sách thửa; trang không chữ mà có hình là trang căn cước; trang trắng
        // (trình duyệt đôi khi in thừa một trang) thì bỏ.
        var formIndexes: [Int] = [], cardIndexes: [Int] = []
        for index in 0..<document.pageCount {
            guard let page = document.page(at: index), let rawPage = raw.page(at: index + 1) else {
                throw Failure.unreadable(name)
            }
            if index == 0 || !LandForm.tidy(page.string ?? "").isEmpty {
                formIndexes.append(index)
            } else if !LandFormImportPages.isBlank(rawPage) {
                cardIndexes.append(index)
            }
        }

        let formPDFPages = formIndexes.compactMap { document.page(at: $0) }
        var read = LandFormImportFields.read(LandForm.tidy(formPDFPages.first?.string ?? ""))
        if read.form.template.hasParcelTable { read.form.parcels = LandFormImportTable.parcels(on: formPDFPages) }
        let parcelAddresses = (read.form.template.hasParcelTable ? read.form.filledParcels : [read.form.parcel])
            .map(\.address).filter { !$0.isEmpty }
        let locality = LandFormImportFields.locality(recipient: read.recipient, parcelAddresses: parcelAddresses,
                                                     holderAddress: read.form.address)
        let hamlet = LandFormImportFields.hamlet(parcelAddresses: parcelAddresses, holderAddress: read.form.address,
                                                 locality: locality)

        // File một trang thì trang chính là file gốc, không phải ghi lại gì.
        let whole = document.pageCount == 1 ? data : nil
        func payloads(_ indexes: [Int], scanned: Bool) throws -> [PagePayload] {
            try indexes.map { index in
                guard let page = raw.page(at: index + 1),
                      let payload = LandFormImportPages.payload(page, whole: whole, scanned: scanned) else {
                    throw Failure.unreadable(name)
                }
                return payload
            }
        }
        return LandFormImportResult(record: LandFormRecord(form: read.form, locality: locality, hamlet: hamlet),
                                    formPages: try payloads(formIndexes, scanned: false),
                                    cardPages: try payloads(cardIndexes, scanned: true))
    }
}
