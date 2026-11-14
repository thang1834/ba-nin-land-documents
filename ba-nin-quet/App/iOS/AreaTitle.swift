import SwiftUI

extension View {
    /// Màn gốc của mỗi khu (và danh sách lô quét): không hiện chữ tiêu đề, thanh dưới đã ghi tên khu (như Facebook,
    /// Instagram), nên ô tìm và danh sách lên sát trên. Tên vẫn đặt cho trình đọc màn hình và menu giữ lâu nút quay lại.
    func areaTitle(_ title: String) -> some View {
        navigationTitle(title)
            .toolbarTitleDisplayMode(.inline)
            .toolbar(removing: .title)
    }
}
