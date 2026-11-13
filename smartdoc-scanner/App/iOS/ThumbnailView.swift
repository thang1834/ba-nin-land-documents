import SmartDocCore
import SwiftUI

/// Ảnh nhỏ của một trang, đúng chiều và đúng làm rõ như bản in. Vừa khít khung nơi dùng (giữ tỷ lệ trang), nên đặt trong
/// ô lưới hay dòng danh sách đều được; trong lúc dựng là một ô nhạt cùng hình trang.
struct ThumbnailView: View {
    let batchID: UUID
    let page: PageRecord
    var maxPixel: CGFloat = 300

    @State private var loaded: UIImage?
    @State private var failed = false
    @Environment(\.displayScale) private var displayScale

    private var key: String { PageImageLoader.key(batchID: batchID, page: page, maxPixel: maxPixel) }

    var body: some View {
        // Bản đã có trong bộ nhớ đệm hiện ngay; trang vừa xoay hay đổi làm rõ thì giữ ảnh cũ tới khi bản mới xong.
        let image = PageImageLoader.shared.cached(batchID: batchID, page: page, maxPixel: maxPixel) ?? loaded
        let aspect = image.map { $0.size.width / max($0.size.height, 1) } ?? page.displayAspect
        let shape = RoundedRectangle(cornerRadius: 4, style: .continuous)
        ZStack {
            if let image {
                Image(uiImage: image)
                    .resizable()
                    .interpolation(.medium)
                    .antialiased(true)
            } else {
                Rectangle().fill(.quaternary)
                if failed {
                    Image(systemName: "photo")
                        .imageScale(.large)
                        .foregroundStyle(.tertiary)
                }
            }
        }
        .aspectRatio(aspect, contentMode: .fit)
        .clipShape(shape)
        .overlay(shape.strokeBorder(Color(uiColor: .separator), lineWidth: 1 / max(displayScale, 1)))
        .accessibilityHidden(true)
        .task(id: key) {
            failed = false
            guard let image = await PageImageLoader.shared.image(batchID: batchID, page: page, maxPixel: maxPixel) else {
                if !Task.isCancelled { failed = true }
                return
            }
            loaded = image
        }
    }
}
