import SwiftUI

/// Thanh của chế độ chọn nhiều, như app Tệp và Mail: trên là Chọn tất cả (trái) và Xong (phải); dưới, thay chỗ thanh tab,
/// là số đã chọn ở giữa và nút Xóa ở cuối. Tiêu đề màn giữ nguyên, khỏi nháy chữ lớn khi đổi qua lại.
///
/// Màn dùng thanh này tự ẩn thanh dưới khi đang chọn: `.tabBarHidden(selecting)` (`FloatingTabBar.swift`).
struct SelectionToolbar: ToolbarContent {
    let count: Int
    let total: Int
    /// Tên thứ đang chọn: "hồ sơ", "đơn", "lô".
    let noun: String
    let toggleAll: () -> Void
    let done: () -> Void
    let delete: () -> Void
    /// Có thứ đang xuất hay tải lên trong vùng chọn thì chưa xóa được.
    var canDelete = true
    /// Nút thêm ở đầu thanh dưới (chuyển đơn sang lô khác…).
    var extra: AnyView?

    var body: some ToolbarContent {
        let all = total > 0 && count == total
        ToolbarItem(placement: .topBarLeading) {
            Button(action: toggleAll) {
                Label(all ? "Bỏ chọn tất cả" : "Chọn tất cả", systemImage: all ? "checklist.unchecked" : "checklist.checked")
            }
        }
        ToolbarItem(placement: .confirmationAction) {
            Button("Xong", systemImage: "checkmark", action: done)
        }
        // Một nhóm ở thanh dưới: [nút thêm] … số đã chọn … [Xóa], như thanh chọn của app Tệp.
        ToolbarItemGroup(placement: .bottomBar) {
            if let extra { extra }
            Spacer()
            Text(count == 0 ? "Chọn \(noun)" : "Đã chọn \(count) \(noun)")
                .font(.subheadline)
                .monospacedDigit()
                .fixedSize()
            Spacer()
            Button(role: .destructive, action: delete) {
                Label(count == 0 ? "Xóa \(noun) đã chọn" : "Xóa \(count) \(noun)", systemImage: "trash")
            }
            .tint(.red)
            .disabled(count == 0 || !canDelete)
        }
    }
}

/// Dòng tóm tắt ở đầu danh sách của một lô ("12 hồ sơ · 48 trang · 2 cần xem lại"), thay dòng phụ dưới tên lô.
struct LotSummaryHeader: View {
    let text: String?

    var body: some View {
        if let text {
            Text(text)
                .font(.footnote)
                .monospacedDigit()
                .textCase(nil)
        }
    }
}
