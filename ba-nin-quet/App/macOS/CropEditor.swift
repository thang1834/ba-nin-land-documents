import SmartDocCore
import SwiftUI

/// Chỉnh vùng cắt trên ảnh toàn khung của một trang đã lưu. Không cần chụp lại.
struct CropEditor: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let target: CropTarget

    @State private var draft: CropDraft?
    @State private var failed = false
    @State private var quad = CropQuad.inset(0.08)
    @State private var saving = false

    private var hasOriginal: Bool { target.page.originalFile != nil }

    private var guidance: String {
        guard let analysis = draft?.analysis else { return "" }
        if analysis.quad != nil { return "App đã nhận được mép. Kéo bốn góc nếu cần chỉnh." }
        return (analysis.reason?.message ?? "") + " Kéo bốn góc vào đúng mép giấy."
    }

    var body: some View {
        VStack(spacing: 10) {
            Group {
                if let draft {
                    CropCanvas(image: draft.image, quad: $quad)
                } else if failed {
                    ContentUnavailableView("Không mở được ảnh của trang này", systemImage: "photo")
                } else {
                    ProgressView("Đang mở ảnh")
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            Text(guidance).font(.callout).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading)
            HStack {
                if hasOriginal {
                    Button("Về ảnh gốc") { run { await model.restoreOriginal(target) } }
                        .help("Bỏ phần đã cắt, trang trở lại toàn bộ khung hình.")
                }
                Button("Tự nhận lại") {
                    if let analysis = draft?.analysis { quad = analysis.quad ?? analysis.suggestion ?? .inset(0.08) }
                }
                Spacer()
                Button("Hủy", role: .cancel) { dismiss() }
                    .keyboardShortcut(.cancelAction)
                Button("Áp dụng") { run { await model.recrop(target, quad: quad) } }
                    .keyboardShortcut(.defaultAction)
                    .disabled(draft == nil || !quad.isUsable)
            }
            .disabled(saving)
        }
        .padding(14)
        .frame(minWidth: 760, minHeight: 620)
        .task {
            guard draft == nil else { return }
            guard let loaded = await model.cropDraft(for: target) else {
                failed = true
                return
            }
            draft = loaded
            quad = loaded.analysis.quad ?? loaded.analysis.suggestion ?? .inset(0.08)
        }
    }

    private func run(_ action: @escaping () async -> Bool) {
        saving = true
        Task {
            let done = await action()
            saving = false
            if done { dismiss() }
        }
    }
}

private struct CropCanvas: View {
    let image: CGImage
    @Binding var quad: CropQuad

    private enum Corner: CaseIterable { case topLeft, topRight, bottomRight, bottomLeft }

    private func value(_ corner: Corner) -> CGPoint {
        switch corner {
        case .topLeft: return quad.topLeft
        case .topRight: return quad.topRight
        case .bottomRight: return quad.bottomRight
        case .bottomLeft: return quad.bottomLeft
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

    private func fitted(in size: CGSize) -> CGRect {
        let scale = min(size.width / CGFloat(image.width), size.height / CGFloat(image.height))
        let width = CGFloat(image.width) * scale, height = CGFloat(image.height) * scale
        return CGRect(x: (size.width - width) / 2, y: (size.height - height) / 2, width: width, height: height)
    }

    var body: some View {
        GeometryReader { geometry in
            let rect = fitted(in: geometry.size)
            let place = { (p: CGPoint) in CGPoint(x: rect.minX + p.x * rect.width, y: rect.maxY - p.y * rect.height) }
            ZStack {
                Image(decorative: image, scale: 1).resizable().frame(width: rect.width, height: rect.height).position(x: rect.midX, y: rect.midY)
                Path { path in
                    path.addRect(rect)
                    path.addLines(quad.corners.map(place))
                    path.closeSubpath()
                }
                .fill(Color.black.opacity(0.45), style: FillStyle(eoFill: true))
                Path { path in
                    path.addLines(quad.corners.map(place))
                    path.closeSubpath()
                }
                .stroke(quad.isUsable ? Color.accentColor : Color.red, lineWidth: 2)
                ForEach(Array(Corner.allCases.enumerated()), id: \.offset) { _, corner in
                    Circle()
                        .fill(.white)
                        .overlay(Circle().stroke(Color.accentColor, lineWidth: 2))
                        .frame(width: 18, height: 18)
                        .contentShape(Circle().inset(by: -10))
                        .position(place(value(corner)))
                        .gesture(DragGesture().onChanged { drag in
                            set(corner, CGPoint(x: min(max((drag.location.x - rect.minX) / rect.width, 0), 1),
                                                y: min(max((rect.maxY - drag.location.y) / rect.height, 0), 1)))
                        })
                }
            }
        }
    }
}
