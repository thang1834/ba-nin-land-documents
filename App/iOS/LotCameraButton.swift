import SwiftUI

/// Nút chụp tròn nổi ở góc dưới danh sách. Đặt bằng `safeAreaInset` để dòng cuối cuộn lên được khỏi nút.
struct LotCameraButton: View {
    let action: () -> Void
    @ScaledMetric(relativeTo: .title2) private var size: CGFloat = 64

    var body: some View {
        Button(action: action) {
            Image(systemName: "camera.fill")
                .font(.title2.weight(.semibold))
                .foregroundStyle(.white)
                .frame(width: min(size, 84), height: min(size, 84))
                .contentShape(Circle())
        }
        .buttonStyle(FloatingCircleStyle())
        .accessibilityLabel("Chụp hồ sơ mới")
        .padding(.trailing, 20)
        .padding(.bottom, 12)
    }
}

/// Nền tròn màu nhấn, có bóng để nổi trên danh sách, nhún nhẹ khi bấm.
private struct FloatingCircleStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .background(.tint, in: Circle())
            .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.85 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}
