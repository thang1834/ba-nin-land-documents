import SmartDocCore
import SwiftUI
import UIKit

/// Cắt lại một trang đã lưu trên ảnh toàn khung, không cần chụp lại: kéo bốn góc (kính lúp hiện khi kéo), Tự nhận lại,
/// Về ảnh gốc. Như `CropEditor` của bản Mac. Ảnh hiện ngay; góc nhảy tới mép giấy khi app dò xong, trừ khi người dùng đã
/// kéo góc. Phủ toàn màn hình.
struct PageCropEditor: View {
    let batchID: UUID
    let caseID: UUID
    let kind: DocumentKind
    /// Trang lúc mở. Trang đổi trong lúc cắt (chụp lại ở nơi khác) thì kho từ chối ghi và báo.
    let page: PageRecord

    @EnvironmentObject private var model: PhoneModel
    @Environment(\.dismiss) private var dismiss
    @State private var frame: PageCropFrame?
    @State private var failed = false
    @State private var detection: PageCropDetection?
    @State private var quad = CropQuad.inset(0)
    /// Người dùng đã kéo góc: kết quả dò về muộn không được đè lên.
    @State private var touched = false
    @State private var saving = false
    @State private var closing = false

    private var pageGone: Bool {
        model.record(batchID, caseID)?.pages(kind).contains { $0.id == page.id } != true
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            ZStack {
                if let frame {
                    CropCanvas(image: frame.image, quad: $quad) { touched = true }
                        .disabled(saving)
                } else if failed {
                    ContentUnavailableView("Không mở được ảnh của trang này", systemImage: "photo")
                } else {
                    ProgressView().tint(.white)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            bottomBar
        }
        .background(Color.black.ignoresSafeArea())
        .environment(\.colorScheme, .dark)
        .statusBarHidden()
        // Lỗi khi ghi (trang đã đổi, hết chỗ) hiện ngay trên khung cắt: dòng báo của app nằm dưới màn phủ này.
        .overlay(alignment: .top) { BannerView().padding(.top, 52) }
        .task { await load() }
        .onChange(of: pageGone) { if pageGone { close() } }
    }

    // MARK: Thanh nút

    private var topBar: some View {
        ZStack {
            Text("Cắt lại").font(.headline)
            HStack {
                Button { close() } label: {
                    Image(systemName: "xmark")
                        .font(.title3)
                        .frame(width: 44, height: 44)
                        .contentShape(Rectangle())
                        .dimmedWhenDisabled()
                }
                .accessibilityLabel("Hủy")
                Spacer()
                Group {
                    if saving {
                        ProgressView().tint(.white).frame(width: 44, height: 44)
                    } else {
                        Button(action: apply) {
                            Image(systemName: "checkmark")
                                .font(.title3.weight(.semibold))
                                .frame(width: 30, height: 30)
                        }
                        .buttonStyle(.borderedProminent)
                        .buttonBorderShape(.circle)
                        .disabled(frame == nil || !quad.isUsable)
                        .accessibilityLabel("Áp dụng")
                    }
                }
            }
        }
        .foregroundStyle(.white)
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .disabled(closing)
    }

    private var bottomBar: some View {
        VStack(spacing: 10) {
            // Chỉ nhắc khi app không nhận được mép: người dùng phải tự kéo góc.
            if let detection, detection.quad == nil, !touched {
                Text("Kéo bốn góc vào đúng mép giấy.")
                    .font(.footnote)
                    .foregroundStyle(.white.opacity(0.85))
            }
            HStack {
                barButton("Tự nhận lại", "viewfinder") {
                    guard let detection else { return }
                    withAnimation(.easeInOut(duration: 0.2)) { quad = detection.start }
                }
                .disabled(detection == nil)
                if page.originalFile != nil {
                    Spacer()
                    barButton("Về ảnh gốc", "arrow.uturn.backward") { restore() }
                }
            }
            .frame(maxWidth: page.originalFile != nil ? 200 : nil)
        }
        .foregroundStyle(.white)
        .padding(.horizontal, 24)
        .padding(.vertical, 8)
        .disabled(frame == nil || saving || closing)
    }

    private func barButton(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.title3)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(Rectangle())
                .dimmedWhenDisabled()
        }
        .accessibilityLabel(title)
    }

    // MARK: Việc

    private func load() async {
        guard frame == nil else { return }
        guard let loaded = await model.cropFrame(batchID: batchID, page: page) else {
            failed = true
            return
        }
        frame = loaded
        guard let found = await model.detectCrop(batchID: batchID, page: page) else { return }
        detection = found
        if !touched { withAnimation(.easeInOut(duration: 0.25)) { quad = found.start } }
    }

    private func apply() {
        guard frame != nil, quad.isUsable else { return }
        let quad = quad
        run { [model, batchID, caseID, kind, page] in
            await model.recrop(batchID: batchID, caseID: caseID, kind: kind, page: page, quad: quad)
        }
    }

    private func restore() {
        run { [model, batchID, caseID, kind, page] in
            await model.restoreOriginal(batchID: batchID, caseID: caseID, kind: kind, page: page)
        }
    }

    private func run(_ action: @escaping @MainActor () async -> Bool) {
        guard !saving, !closing else { return }
        saving = true
        Task {
            let done = await action()
            saving = false
            if done { close() }
        }
    }

    private func close() {
        guard !closing else { return }
        closing = true
        dismiss()
    }
}

/// Ảnh toàn khung với tứ giác cắt: phần ngoài tứ giác tối đi, bốn góc kéo được. Kéo góc thì kính lúp phóng chỗ góc đang
/// đứng, nằm trên ngón tay (sát mép trên thì nằm dưới), để thấy mép giấy mà ngón tay đang che.
private struct CropCanvas: View {
    let image: UIImage
    @Binding var quad: CropQuad
    /// Người dùng vừa bắt đầu kéo một góc.
    let onEdit: () -> Void

    private enum Corner: CaseIterable {
        case topLeft, topRight, bottomRight, bottomLeft

        var title: String {
            switch self {
            case .topLeft: "Góc trên bên trái"
            case .topRight: "Góc trên bên phải"
            case .bottomRight: "Góc dưới bên phải"
            case .bottomLeft: "Góc dưới bên trái"
            }
        }
    }

    private static let space = "cropCanvas"
    /// Chừa quanh ảnh để góc nằm sát mép ảnh vẫn chạm được, và không đụng cử chỉ ở mép màn hình.
    private static let margin: CGFloat = 28
    private static let loupeSize: CGFloat = 120
    private static let loupeZoom: CGFloat = 2.5

    @State private var dragging: Corner?
    /// Từ ngón tay tới tâm góc lúc bắt đầu kéo: góc đi theo ngón tay mà không nhảy về dưới ngón.
    @State private var grab: CGSize = .zero

    var body: some View {
        GeometryReader { geometry in
            let rect = fitted(in: geometry.size)
            let corners = quad.corners.map { place($0, in: rect) }
            ZStack {
                Image(uiImage: image)
                    .resizable()
                    .interpolation(.medium)
                    .frame(width: rect.width, height: rect.height)
                    .position(x: rect.midX, y: rect.midY)
                    .accessibilityHidden(true)
                Path { path in
                    path.addRect(rect)
                    path.addLines(corners)
                    path.closeSubpath()
                }
                .fill(Color.black.opacity(0.5), style: FillStyle(eoFill: true))
                .allowsHitTesting(false)
                Path { path in
                    path.addLines(corners)
                    path.closeSubpath()
                }
                .stroke(quad.isUsable ? Color.accentColor : Color.red, lineWidth: 2)
                .allowsHitTesting(false)
                ForEach(Corner.allCases, id: \.self) { corner in
                    handle(corner, at: place(value(corner), in: rect), rect: rect)
                }
                if let dragging {
                    loupe(at: place(value(dragging), in: rect), rect: rect, bounds: geometry.size)
                }
            }
            .coordinateSpace(.named(Self.space))
        }
    }

    private func handle(_ corner: Corner, at point: CGPoint, rect: CGRect) -> some View {
        Circle()
            .fill(.white)
            .overlay(Circle().stroke(Color.accentColor, lineWidth: 2))
            .frame(width: dragging == corner ? 14 : 22, height: dragging == corner ? 14 : 22)
            .frame(width: 48, height: 48)
            .contentShape(Rectangle())
            .position(point)
            .gesture(
                DragGesture(minimumDistance: 0, coordinateSpace: .named(Self.space))
                    .onChanged { drag in
                        if dragging != corner {
                            dragging = corner
                            grab = CGSize(width: point.x - drag.startLocation.x, height: point.y - drag.startLocation.y)
                            onEdit()
                            UISelectionFeedbackGenerator().selectionChanged()
                        }
                        let finger = CGPoint(x: drag.location.x + grab.width, y: drag.location.y + grab.height)
                        set(corner, unplace(finger, in: rect))
                    }
                    .onEnded { _ in dragging = nil }
            )
            .accessibilityLabel(corner.title)
    }

    private func loupe(at point: CGPoint, rect: CGRect, bounds: CGSize) -> some View {
        let size = Self.loupeSize, zoom = Self.loupeZoom
        let gap: CGFloat = 36 + size / 2
        let above = point.y - gap - size / 2 >= 0
        let center = CGPoint(x: min(max(point.x, size / 2), bounds.width - size / 2),
                             y: above ? point.y - gap : min(point.y + gap, bounds.height - size / 2))
        let corners = quad.corners
        let isUsable = quad.isUsable
        return Canvas { context, canvas in
            let drawn = CGRect(x: canvas.width / 2 - (point.x - rect.minX) * zoom,
                               y: canvas.height / 2 - (point.y - rect.minY) * zoom,
                               width: rect.width * zoom, height: rect.height * zoom)
            context.fill(Path(CGRect(origin: .zero, size: canvas)), with: .color(.black))
            context.draw(Image(uiImage: image), in: drawn)
            var outline = Path()
            outline.addLines(corners.map { CGPoint(x: drawn.minX + $0.x * drawn.width, y: drawn.maxY - $0.y * drawn.height) })
            outline.closeSubpath()
            context.stroke(outline, with: .color(isUsable ? .accentColor : .red), lineWidth: 1.5)
            var cross = Path()
            cross.move(to: CGPoint(x: canvas.width / 2 - 9, y: canvas.height / 2))
            cross.addLine(to: CGPoint(x: canvas.width / 2 + 9, y: canvas.height / 2))
            cross.move(to: CGPoint(x: canvas.width / 2, y: canvas.height / 2 - 9))
            cross.addLine(to: CGPoint(x: canvas.width / 2, y: canvas.height / 2 + 9))
            context.stroke(cross, with: .color(.white), lineWidth: 1)
        }
        .frame(width: size, height: size)
        .clipShape(Circle())
        .overlay(Circle().stroke(.white, lineWidth: 2))
        .shadow(color: .black.opacity(0.5), radius: 6)
        .position(center)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    // MARK: Tọa độ

    /// Ảnh vừa khung, chừa lề cho các góc.
    private func fitted(in size: CGSize) -> CGRect {
        let room = CGSize(width: max(size.width - 2 * Self.margin, 1), height: max(size.height - 2 * Self.margin, 1))
        let scale = min(room.width / max(image.size.width, 1), room.height / max(image.size.height, 1))
        let width = image.size.width * scale, height = image.size.height * scale
        return CGRect(x: (size.width - width) / 2, y: (size.height - height) / 2, width: width, height: height)
    }

    /// Tứ giác dùng tọa độ 0…1 gốc dưới trái như Vision; màn hình gốc trên trái.
    private func place(_ point: CGPoint, in rect: CGRect) -> CGPoint {
        CGPoint(x: rect.minX + point.x * rect.width, y: rect.maxY - point.y * rect.height)
    }

    private func unplace(_ point: CGPoint, in rect: CGRect) -> CGPoint {
        CGPoint(x: min(max((point.x - rect.minX) / rect.width, 0), 1), y: min(max((rect.maxY - point.y) / rect.height, 0), 1))
    }

    private func value(_ corner: Corner) -> CGPoint {
        switch corner {
        case .topLeft: quad.topLeft
        case .topRight: quad.topRight
        case .bottomRight: quad.bottomRight
        case .bottomLeft: quad.bottomLeft
        }
    }

    private func set(_ corner: Corner, _ point: CGPoint) {
        switch corner {
        case .topLeft: quad.topLeft = point
        case .topRight: quad.topRight = point
        case .bottomRight: quad.bottomRight = point
        case .bottomLeft: quad.bottomLeft = point
        }
    }
}

extension View {
    /// Nút biểu tượng trắng trên nền tối mờ đi khi không dùng được: màu trắng đặt sẵn che mất kiểu mờ của hệ thống, nên nút
    /// tắt trông y như nút bật.
    func dimmedWhenDisabled() -> some View { modifier(DimmedWhenDisabled()) }
}

private struct DimmedWhenDisabled: ViewModifier {
    @Environment(\.isEnabled) private var isEnabled

    func body(content: Content) -> some View {
        content.opacity(isEnabled ? 1 : 0.35)
    }
}
