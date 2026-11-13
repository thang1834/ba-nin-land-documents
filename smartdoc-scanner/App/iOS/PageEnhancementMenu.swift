import SmartDocCore
import SwiftUI

/// Kiểu làm rõ của một trang, như hai công tắc Làm rõ và Trắng nền của bản Mac gộp lại: làm rõ giữ màu (công thức chuẩn
/// của loại giấy), trắng nền, hay không làm rõ. Trang đang dùng công thức giữ màu đời trước vẫn tính là làm rõ giữ màu.
enum PageEnhancementStyle: CaseIterable, Hashable {
    case standard, white, off

    init(_ enhancement: PageEnhancement?) {
        switch enhancement {
        case nil: self = .off
        case .white1: self = .white
        default: self = .standard
        }
    }

    func enhancement(for kind: DocumentKind) -> PageEnhancement? {
        switch self {
        case .standard: PageEnhancement.standard(for: kind)
        case .white: .white1
        case .off: nil
        }
    }

    var title: String {
        switch self {
        case .standard: "Làm rõ giữ màu"
        case .white: "Trắng nền"
        case .off: "Không làm rõ"
        }
    }

    var symbol: String {
        switch self {
        case .standard: "wand.and.stars"
        case .white: "eraser.line.dashed"
        case .off: "circle.slash"
        }
    }
}

/// Ba kiểu làm rõ có dấu chọn ở kiểu đang dùng. Đặt trong `Menu` (nút trên bản xem lớn, menu giữ lâu của ô trang).
struct PageEnhancementPicker: View {
    let kind: DocumentKind
    let enhancement: PageEnhancement?
    let choose: (PageEnhancement?) -> Void

    var body: some View {
        Picker(selection: Binding(get: { PageEnhancementStyle(enhancement) },
                                  set: { choose($0.enhancement(for: kind)) })) {
            ForEach(PageEnhancementStyle.allCases, id: \.self) { style in
                Label(style.title, systemImage: style.symbol).tag(style)
            }
        } label: {
            EmptyView()
        }
        .pickerStyle(.inline)
    }
}

/// Mục "Làm rõ" trong menu giữ lâu của ô trang: mở ra ba kiểu.
struct PageEnhancementMenu: View {
    let batchID: UUID
    let caseID: UUID
    let kind: DocumentKind
    let page: PageRecord

    @EnvironmentObject private var model: PhoneModel

    var body: some View {
        Menu {
            PageEnhancementPicker(kind: kind, enhancement: page.enhancement) { value in
                model.setEnhancement(value, batchID: batchID, caseID: caseID, kind: kind, pageIDs: [page.id])
            }
        } label: {
            Label("Làm rõ", systemImage: "wand.and.stars")
        }
    }
}
