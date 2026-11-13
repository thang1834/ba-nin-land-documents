import SmartDocCore
import SwiftUI

/// Lý do ngắn một hồ sơ hay một đơn "cần xem lại", theo đúng thứ tự luật của `BatchExporter.check` và
/// `LandFormExport.check`. Chỉ gọi cho hồ sơ đã nằm trong `casesToReview`; lý do còn lại cuối cùng là trùng tên.
enum ReviewReason {
    /// Hồ sơ quét: bìa, seri.
    static func scan(_ record: CaseRecord) -> String {
        if record.gcnPages.isEmpty { return "Thiếu bìa GCN" }
        switch record.serialStatus {
        case .missing: return "Chưa có seri"
        case .suggested: return "Xác nhận seri"
        default: break
        }
        if record.serialStatus.isNamed && record.serial == nil { return "Nhập lại seri" }
        return "Seri bị trùng"
    }

    /// Đơn: mã (địa bàn, tờ, thửa), thôn.
    static func form(_ record: CaseRecord) -> String {
        guard let form = record.form else { return "Cần sửa" }
        if form.code == nil {
            if form.locality == nil { return "Chưa chọn địa bàn" }
            return "Thiếu tờ, thửa"
        }
        if form.tidyHamlet.isEmpty { return "Chưa chọn thôn" }
        return "Cần sửa"
    }
}

/// Dòng lý do màu cam dưới tên hồ sơ trong danh sách: thay dấu chấm than không lời, nói luôn việc cần làm.
struct ReviewNote: View {
    let text: String
    var font: Font = .subheadline

    var body: some View {
        Label(text, systemImage: "exclamationmark.circle.fill")
            .labelStyle(ReviewNoteStyle())
            .font(font.weight(.medium))
            .foregroundStyle(.orange)
            .lineLimit(1)
            .accessibilityLabel("Cần xem lại: \(text)")
    }
}

private struct ReviewNoteStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 4) {
            configuration.icon.imageScale(.small)
            configuration.title
        }
    }
}

/// Tên người trên giấy tờ của hồ sơ quét (đọc ở nền, `PhoneHolderNames`), cho dòng phụ của danh sách. Rỗng khi chưa đọc.
@MainActor
func holderName(_ record: CaseRecord) -> String? {
    PhoneHolderNames.shared.persons(for: record).first?.name
}
