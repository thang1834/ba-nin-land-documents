import SwiftUI
import UIKit

/// Chủ đề màu của app, chọn ở Cài đặt › Ứng dụng › Chủ đề. Giáng sinh (mặc định): màu nhấn đỏ Noel đi cùng logo xanh lá,
/// tuyết rơi nhẹ ở đầu khu Scan, icon Giáng sinh (mũ ông già Noel) trên màn hình chính. Mặc định: màu nhấn xanh của iOS,
/// logo thường. Chỉ đổi màu nhấn của hệ thống (`tint`), nút, tab, liên kết,
/// hộp hỏi đều theo; không vẽ lại thứ gì riêng.
enum AppTheme: String, CaseIterable, Identifiable {
    case christmas, standard

    static let key = "theme"

    var id: Self { self }

    var title: String {
        switch self {
        case .christmas: "Giáng sinh"
        case .standard: "Mặc định"
        }
    }

    /// Biểu tượng dòng Chủ đề trong Cài đặt.
    var symbol: String {
        switch self {
        case .christmas: "tree.fill"
        case .standard: "paintpalette.fill"
        }
    }

    /// Đỏ Noel, nền tối sáng hơn một chút cho đủ tương phản; chủ đề thường là xanh của iOS.
    var uiAccent: UIColor {
        switch self {
        case .christmas:
            UIColor { traits in
                traits.userInterfaceStyle == .dark
                    ? UIColor(red: 0.96, green: 0.30, blue: 0.33, alpha: 1)
                    : UIColor(red: 0.80, green: 0.10, blue: 0.17, alpha: 1)
            }
        case .standard: .systemBlue
        }
    }

    var accent: Color { Color(uiColor: uiAccent) }

    /// Có tuyết rơi ở khu Scan không.
    var snows: Bool { self == .christmas }

    /// Icon phụ trên màn hình chính (bộ `AppIcon-GiangSinh` trong Assets, vẽ bằng `scripts/make-icon.swift`); nil là icon chính.
    var iconName: String? {
        switch self {
        case .christmas: "AppIcon-GiangSinh"
        case .standard: nil
        }
    }

    /// Màu nhấn cho phần UIKit (hộp hỏi, menu, bảng chia sẻ) trên mọi cửa sổ; phần SwiftUI theo `.tint` ở gốc app.
    @MainActor static func apply(_ theme: AppTheme) {
        for case let scene as UIWindowScene in UIApplication.shared.connectedScenes {
            for window in scene.windows { window.tintColor = theme.uiAccent }
        }
    }

    /// Icon trên màn hình chính theo chủ đề. iOS chỉ nhận khi app đang hoạt động (gọi lúc mở app thì bị bỏ), và báo một dòng
    /// "đã thay đổi biểu tượng" mỗi lần đổi, nên gọi khi cảnh vào `.active` và chỉ đổi khi khác icon đang dùng.
    @MainActor static func applyIcon(_ theme: AppTheme) {
        let app = UIApplication.shared
        guard app.applicationState == .active, app.supportsAlternateIcons, app.alternateIconName != theme.iconName else { return }
        app.setAlternateIconName(theme.iconName) { _ in }
    }
}

/// Tuyết rơi nhẹ, thưa, bông nhỏ: hạt của Core Animation (`CAEmitterLayer`) với bông tuyết SF Symbols. Không nhận chạm, trình
/// đọc màn hình bỏ qua. Bật Giảm chuyển động trong Cài đặt của iOS thì không rơi.
struct Snowfall: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        if !reduceMotion {
            SnowLayer(dark: scheme == .dark)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
    }
}

private struct SnowLayer: UIViewRepresentable {
    let dark: Bool

    func makeUIView(context: Context) -> SnowView { SnowView() }

    func updateUIView(_ view: SnowView, context: Context) { view.dark = dark }

    final class SnowView: UIView {
        private let emitter = CAEmitterLayer()

        var dark = false {
            didSet { if dark != oldValue { emitter.emitterCells = [Self.cell(dark: dark)] } }
        }

        override init(frame: CGRect) {
            super.init(frame: frame)
            isUserInteractionEnabled = false
            emitter.emitterShape = .line
            emitter.emitterCells = [Self.cell(dark: dark)]
            layer.addSublayer(emitter)
        }

        required init?(coder: NSCoder) { nil }

        override func layoutSubviews() {
            super.layoutSubviews()
            emitter.frame = bounds
            emitter.emitterPosition = CGPoint(x: bounds.midX, y: -8)
            emitter.emitterSize = CGSize(width: bounds.width, height: 1)
        }

        /// Nền sáng thì bông màu xanh băng nhạt (trắng tinh không thấy trên nền trắng), nền tối thì trắng.
        private static func cell(dark: Bool) -> CAEmitterCell {
            let tint: UIColor = dark ? .white : UIColor(red: 0.55, green: 0.72, blue: 0.86, alpha: 1)
            let config = UIImage.SymbolConfiguration(pointSize: 18, weight: .semibold)
            let image = UIImage(systemName: "snowflake", withConfiguration: config)?
                .withTintColor(tint, renderingMode: .alwaysOriginal)
            let cell = CAEmitterCell()
            let rendered = image.map { flake in UIGraphicsImageRenderer(size: flake.size).image { _ in flake.draw(at: .zero) } }
            cell.contents = rendered?.cgImage
            // Ảnh vẽ theo độ nét màn hình (@3x): báo đúng tỉ lệ, không thì bông to gấp ba.
            cell.contentsScale = rendered?.scale ?? 1
            cell.birthRate = 2.2
            cell.lifetime = 14
            cell.velocity = 22
            cell.velocityRange = 10
            cell.yAcceleration = 3
            cell.emissionLongitude = .pi
            cell.emissionRange = .pi / 10
            cell.scale = 0.7
            cell.scaleRange = 0.35
            cell.spin = 0.4
            cell.spinRange = 0.8
            cell.alphaRange = 0.3
            cell.alphaSpeed = -0.06
            return cell
        }
    }
}
