import PDFKit
import SmartDocCore
import SwiftUI

// KHUNG TẠM: chữ ký đã chốt giữa hai gói giao diện; phần thân do gói "nhập đơn" viết thay.

/// Cột nhập thông tin của hồ sơ đơn đang chọn, đặt cạnh khung xem tài liệu trong cột chi tiết. Gõ tới đâu lưu tới đó.
struct LandFormEditorPanel: View {
    let batchID: UUID
    let record: CaseRecord

    var body: some View {
        Text(record.displayName).frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// Bản dựng của tờ đơn, cho tab Đơn (khi hồ sơ chưa có trang quét) và cho lệnh in.
@MainActor
enum LandFormDocuments {
    /// PDF tờ đơn dựng từ `record.form` kèm chữ ký; `withCards` thì thêm trang thẻ dựng từ hai trang GT đầu của hồ sơ.
    /// nil khi hồ sơ không phải hồ sơ đơn hoặc chưa dựng được.
    static func document(batchID: UUID, record: CaseRecord, withCards: Bool) async -> PDFDocument? { nil }
}

extension AppModel {
    /// Hồ sơ đơn mới trong lô đang chọn của khu Đăng ký đất đai, rồi chọn nó.
    func newFormCase() {}

    /// Nhập các file PDF đơn có sẵn thành hồ sơ đơn trong lô đang chọn; báo số đã nhập và file bị bỏ qua.
    func importForms(from urls: [URL]) async {}
}
