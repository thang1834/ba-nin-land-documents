import SwiftUI
import UIKit

/// Chủ đề màu của app, chọn ở Cài đặt › Ứng dụng › Chủ đề. Giáng sinh (mặc định): màu nhấn đỏ Noel đi cùng logo xanh lá,
/// tuyết rơi nhẹ ở đầu khu Scan, icon Giáng sinh (mũ ông già Noel) trên màn hình chính. Tết: màu nhấn đỏ son, hoa và cánh
/// đào rơi ở đầu khu Scan, icon Tết (nền đỏ, khung vàng, cành đào). Mặc định: màu nhấn xanh của iOS, logo thường. Chỉ đổi
/// màu nhấn của hệ thống (`tint`), nút, tab, liên kết, hộp hỏi đều theo; không vẽ lại thứ gì riêng.
enum AppTheme: String, CaseIterable, Identifiable {
    case christmas, tet, standard

    static let key = "theme"

    var id: Self { self }

    var title: String {
        switch self {
        case .christmas: "Giáng sinh"
        case .tet: "Tết"
        case .standard: "Mặc định"
        }
    }

    /// Biểu tượng dòng Chủ đề trong Cài đặt.
    var symbol: String {
        switch self {
        case .christmas: "tree.fill"
        case .tet: "fireworks"
        case .standard: "paintpalette.fill"
        }
    }

    /// Màu ô biểu tượng dòng Chủ đề trong Cài đặt.
    var settingsTint: Color {
        switch self {
        case .christmas: .green
        case .tet: .red
        case .standard: .blue
        }
    }

    /// Đỏ Noel / đỏ son ngả cam của Tết, nền tối sáng hơn một chút cho đủ tương phản; chủ đề thường là xanh của iOS.
    var uiAccent: UIColor {
        switch self {
        case .christmas:
            UIColor { traits in
                traits.userInterfaceStyle == .dark
                    ? UIColor(red: 0.96, green: 0.30, blue: 0.33, alpha: 1)
                    : UIColor(red: 0.80, green: 0.10, blue: 0.17, alpha: 1)
            }
        case .tet:
            UIColor { traits in
                traits.userInterfaceStyle == .dark
                    ? UIColor(red: 1.00, green: 0.40, blue: 0.30, alpha: 1)
                    : UIColor(red: 0.85, green: 0.19, blue: 0.07, alpha: 1)
            }
        case .standard: .systemBlue
        }
    }

    var accent: Color { Color(uiColor: uiAccent) }

    /// Thứ rơi nhẹ ở đầu khu Scan: tuyết (Giáng sinh), hoa đào (Tết); nil là không có gì.
    var fall: FallKind? {
        switch self {
        case .christmas: .snow
        case .tet: .blossoms
        case .standard: nil
        }
    }

    /// Icon phụ trên màn hình chính (bộ `AppIcon-GiangSinh`, `AppIcon-Tet` trong Assets, vẽ bằng `scripts/make-icon.swift`);
    /// nil là icon chính.
    var iconName: String? {
        switch self {
        case .christmas: "AppIcon-GiangSinh"
        case .tet: "AppIcon-Tet"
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

/// Thứ rơi ở đầu khu Scan theo chủ đề.
enum FallKind {
    /// Bông tuyết SF Symbols.
    case snow
    /// Hoa đào năm cánh và cánh đào lẻ, hồng: Tết miền Bắc.
    case blossoms
}

/// Tuyết hay hoa đào rơi nhẹ, thưa, nhỏ: hạt của Core Animation (`CAEmitterLayer`). Tuyết là bông tuyết SF Symbols; hoa
/// đào vẽ bằng UIKit (không có SF Symbol hoa đào). Không nhận chạm, trình đọc màn hình bỏ qua. Bật Giảm chuyển động trong
/// Cài đặt của iOS thì không rơi.
struct ThemeFall: View {
    let kind: FallKind
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        if !reduceMotion {
            FallLayer(kind: kind, dark: scheme == .dark)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
    }
}

private struct FallLayer: UIViewRepresentable {
    let kind: FallKind
    let dark: Bool

    func makeUIView(context: Context) -> FallView { FallView(kind: kind, dark: dark) }

    func updateUIView(_ view: FallView, context: Context) { view.update(kind: kind, dark: dark) }

    final class FallView: UIView {
        private let emitter = CAEmitterLayer()
        private var kind: FallKind
        private var dark: Bool

        init(kind: FallKind, dark: Bool) {
            self.kind = kind
            self.dark = dark
            super.init(frame: .zero)
            isUserInteractionEnabled = false
            emitter.emitterShape = .line
            emitter.emitterCells = Self.cells(kind, dark: dark)
            layer.addSublayer(emitter)
        }

        required init?(coder: NSCoder) { nil }

        func update(kind: FallKind, dark: Bool) {
            guard kind != self.kind || dark != self.dark else { return }
            self.kind = kind
            self.dark = dark
            emitter.emitterCells = Self.cells(kind, dark: dark)
        }

        override func layoutSubviews() {
            super.layoutSubviews()
            emitter.frame = bounds
            emitter.emitterPosition = CGPoint(x: bounds.midX, y: -8)
            emitter.emitterSize = CGSize(width: bounds.width, height: 1)
        }

        private static func cells(_ kind: FallKind, dark: Bool) -> [CAEmitterCell] {
            switch kind {
            case .snow: [snow(dark: dark)]
            case .blossoms: [blossom(dark: dark), petal(dark: dark)]
            }
        }

        /// Ảnh vẽ theo độ nét màn hình (@3x): báo đúng tỉ lệ, không thì hạt to gấp ba.
        private static func cell(_ image: UIImage?) -> CAEmitterCell {
            let cell = CAEmitterCell()
            cell.contents = image?.cgImage
            cell.contentsScale = image?.scale ?? 1
            cell.emissionLongitude = .pi
            return cell
        }

        /// Nền sáng thì bông màu xanh băng nhạt (trắng tinh không thấy trên nền trắng), nền tối thì trắng.
        private static func snow(dark: Bool) -> CAEmitterCell {
            let tint: UIColor = dark ? .white : UIColor(red: 0.55, green: 0.72, blue: 0.86, alpha: 1)
            let config = UIImage.SymbolConfiguration(pointSize: 18, weight: .semibold)
            let image = UIImage(systemName: "snowflake", withConfiguration: config)?
                .withTintColor(tint, renderingMode: .alwaysOriginal)
            let rendered = image.map { flake in UIGraphicsImageRenderer(size: flake.size).image { _ in flake.draw(at: .zero) } }
            let cell = cell(rendered)
            cell.birthRate = 2.2
            cell.lifetime = 14
            cell.velocity = 22
            cell.velocityRange = 10
            cell.yAcceleration = 3
            cell.emissionRange = .pi / 10
            cell.scale = 0.7
            cell.scaleRange = 0.35
            cell.spin = 0.4
            cell.spinRange = 0.8
            cell.alphaRange = 0.3
            cell.alphaSpeed = -0.06
            return cell
        }

        /// Hồng đào: nền sáng đậm hơn cho thấy trên nền trắng, nền tối nhạt hơn.
        private static func pink(dark: Bool) -> (petal: UIColor, heart: UIColor) {
            dark
                ? (UIColor(red: 1.00, green: 0.72, blue: 0.82, alpha: 1), UIColor(red: 0.93, green: 0.32, blue: 0.52, alpha: 1))
                : (UIColor(red: 0.96, green: 0.55, blue: 0.69, alpha: 1), UIColor(red: 0.78, green: 0.13, blue: 0.36, alpha: 1))
        }

        /// Một bông đào năm cánh nhìn từ trên, nhụy đậm, chấm phấn vàng.
        private static func blossom(dark: Bool) -> CAEmitterCell {
            let side: CGFloat = 18, r = side / 2
            let (petalColor, heartColor) = pink(dark: dark)
            let image = UIGraphicsImageRenderer(size: CGSize(width: side, height: side)).image { context in
                let ctx = context.cgContext
                ctx.translateBy(x: r, y: r)
                petalColor.setFill()
                for i in 0..<5 {
                    ctx.saveGState()
                    ctx.rotate(by: CGFloat(i) * 2 * .pi / 5)
                    UIBezierPath(ovalIn: CGRect(x: -r * 0.38, y: -r, width: r * 0.76, height: r * 0.98)).fill()
                    ctx.restoreGState()
                }
                heartColor.setFill()
                UIBezierPath(ovalIn: CGRect(x: -r * 0.24, y: -r * 0.24, width: r * 0.48, height: r * 0.48)).fill()
                UIColor(red: 1, green: 0.85, blue: 0.35, alpha: 1).setFill()
                UIBezierPath(ovalIn: CGRect(x: -r * 0.09, y: -r * 0.09, width: r * 0.18, height: r * 0.18)).fill()
            }
            let cell = cell(image)
            cell.birthRate = 0.7
            cell.lifetime = 16
            cell.velocity = 18
            cell.velocityRange = 8
            cell.yAcceleration = 2.5
            cell.xAcceleration = 1.5
            cell.emissionRange = .pi / 8
            cell.scale = 0.85
            cell.scaleRange = 0.3
            cell.spin = 0.5
            cell.spinRange = 1.2
            cell.alphaRange = 0.25
            cell.alphaSpeed = -0.05
            return cell
        }

        /// Một cánh đào lẻ: hình giọt nhỏ, xoay nhiều hơn bông khi rơi.
        private static func petal(dark: Bool) -> CAEmitterCell {
            let size = CGSize(width: 7, height: 10)
            let color = pink(dark: dark).petal
            let image = UIGraphicsImageRenderer(size: size).image { _ in
                color.setFill()
                UIBezierPath(ovalIn: CGRect(origin: .zero, size: size)).fill()
            }
            let cell = cell(image)
            cell.birthRate = 1.6
            cell.lifetime = 16
            cell.velocity = 20
            cell.velocityRange = 10
            cell.yAcceleration = 3
            cell.xAcceleration = 2
            cell.emissionRange = .pi / 6
            cell.scale = 0.9
            cell.scaleRange = 0.4
            cell.spin = 1.2
            cell.spinRange = 2.4
            cell.alphaRange = 0.3
            cell.alphaSpeed = -0.05
            return cell
        }
    }
}
