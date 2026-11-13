import SwiftUI

/// Nút chụp tròn nhỏ ở góc dưới màn một lô: hồ sơ mới (lô đơn: chụp căn cước, đơn mới) vào đúng lô đang xem (nút camera
/// giữa thanh dưới luôn vào lô hôm nay). Đặt bằng `safeAreaInset` để dòng cuối cuộn lên được khỏi nút.
struct LotCameraButton: View {
    var symbol = "camera.fill"
    var label = "Chụp hồ sơ mới vào lô này"
    let action: () -> Void
    @ScaledMetric(relativeTo: .title3) private var size: CGFloat = 50

    var body: some View {
        Button(action: action) {
            CameraGlyph(symbol: symbol, size: 18)
                .frame(width: min(size, 66), height: min(size, 66))
                .contentShape(Circle())
        }
        .buttonStyle(FloatingCircleStyle())
        .accessibilityLabel(label)
        .padding(.trailing, 20)
        .padding(.bottom, 10)
    }
}

/// Nút tròn nổi dùng chung cho các khu: nút chính to, nền màu nhấn; nút phụ nhỏ hơn, nền kính mờ, đứng trên nút chính.
struct FloatingActionButton: View {
    let systemImage: String
    let label: String
    var prominent = true
    let action: () -> Void
    @ScaledMetric(relativeTo: .title2) private var size: CGFloat = 64
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        let side = prominent ? min(size, 84) : min(size * 0.75, 64)
        Button(action: action) {
            Image(systemName: systemImage)
                .font(prominent ? .title2.weight(.semibold) : .title3.weight(.semibold))
                .foregroundStyle(prominent ? AnyShapeStyle(.white) : AnyShapeStyle(.tint))
                .frame(width: side, height: side)
                .contentShape(Circle())
        }
        .buttonStyle(FloatingCircleStyle(prominent: prominent))
        .opacity(enabled ? 1 : 0.5)
        .accessibilityLabel(label)
    }
}

/// Nền tròn có bóng để nổi trên danh sách, nhún nhẹ khi bấm. Nút chính màu nhấn, nút phụ kính mờ.
private struct FloatingCircleStyle: ButtonStyle {
    var prominent = true

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .background {
                if prominent { Circle().fill(.tint) } else { Circle().fill(.regularMaterial) }
            }
            .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.85 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}
