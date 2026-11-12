import SwiftUI

/// Một nút trong lưới việc hay làm ở Trang chủ. `action` nil: việc chưa có trong bản này, nút mờ đi và không bấm được.
struct QuickActionItem: Identifiable {
    let title: String
    let icon: String
    let color: Color
    let action: (@MainActor () -> Void)?

    var id: String { title }
}

/// Lưới nút tròn có nhãn, bốn cột, như hàng việc nhanh của CamScanner.
struct QuickActionGrid: View {
    let items: [QuickActionItem]

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6, alignment: .top), count: 4), spacing: 14) {
            ForEach(items) { QuickActionButton(item: $0) }
        }
    }
}

private struct QuickActionButton: View {
    let item: QuickActionItem
    @ScaledMetric(relativeTo: .title2) private var side: CGFloat = 54
    @Environment(\.colorScheme) private var colorScheme

    var body: some View {
        let enabled = item.action != nil
        Button { item.action?() } label: {
            VStack(spacing: 6) {
                Image(systemName: item.icon)
                    .font(.system(size: min(side, 72) * 0.44, weight: .semibold))
                    .foregroundStyle(item.color)
                    .frame(width: min(side, 72), height: min(side, 72))
                    .background(item.color.opacity(colorScheme == .dark ? 0.22 : 0.13), in: Circle())
                Text(item.title)
                    .font(.caption)
                    .foregroundStyle(.primary)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
                    .minimumScaleFactor(0.85)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity)
            .contentShape(Rectangle())
        }
        .buttonStyle(PressableStyle())
        .disabled(!enabled)
        .opacity(enabled ? 1 : 0.4)
        .accessibilityLabel(item.title)
    }
}

/// Nhún nhẹ khi bấm, cho nút tự vẽ nền (lưới việc, thẻ đầu khu Đơn, nút dưới hồ sơ mới nhất).
struct PressableStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.75 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}
