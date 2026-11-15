import PencilKit
import SmartDocCore
import SwiftUI
import UIKit

/// Khung ký toàn màn hình, mở ra là xoay ngang luôn (`OrientationLock`, kể cả khi máy đang cầm dọc hay khóa xoay màn hình),
/// đóng thì về dọc. Người ký cầm máy lệch hướng thì chữ ký nằm nghiêng trong khung, lúc lưu quay về đúng chiều giấy theo hướng
/// viết (`SignatureOrientation`). Ký bằng ngón tay hay
/// bút; mực bút máy nên nét đậm nhạt theo hướng và tốc độ đưa tay như ký bằng bút thật (Apple Pencil thì theo cả lực nhấn).
/// Dòng ký có dấu × và họ tên người kê khai bên dưới để người ký biết ký cho ai, ký ở đâu; dòng và tên chỉ là nền, không vào
/// ảnh chữ ký. Lưu thì nét được chuẩn hóa và cắt sát như chữ ký từ điện thoại.
struct FormSignaturePad: View {
    let route: FormRoute
    /// Họ tên trên đơn, hiện dưới dòng ký. Trống thì không hiện.
    let name: String
    @Environment(\.dismiss) private var dismiss
    @State private var canvas = PKCanvasView()
    @State private var strokes = 0
    /// Nét vừa bị Xóa hết, để Hoàn tác lấy lại được.
    @State private var cleared: PKDrawing?
    @State private var saving = false
    @State private var confirmsClose = false
    @State private var failure: String?
    /// Đang về dọc trước khi đóng: nền, dòng ký và nút ẩn đi, chỉ còn tờ trắng xoay.
    @State private var closing = false

    private var hasInk: Bool { strokes > 0 }

    var body: some View {
        ZStack {
            Color.white.ignoresSafeArea()
            Group {
                SignatureGuides(name: name).allowsHitTesting(false)
                // Cả màn hình là chỗ ký: nét kéo ra sát mép vẫn ăn.
                FormSignatureCanvas(canvas: canvas, strokes: $strokes).ignoresSafeArea()
            }
            .opacity(closing ? 0 : 1)
        }
        .overlay(alignment: .top) { controls.opacity(closing ? 0 : 1) }
        .allowsHitTesting(!closing)
        .environment(\.colorScheme, .light)
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        // Nét ký bắt đầu từ mép dưới không bị iOS hiểu là vuốt về màn hình chính.
        .defersSystemGestures(on: .all)
        .onAppear { OrientationLock.landscape() }
        .onDisappear { OrientationLock.release() }
        .confirmationDialog("Bỏ chữ ký chưa lưu?", isPresented: $confirmsClose, titleVisibility: .visible) {
            Button("Bỏ chữ ký", role: .destructive) { finish() }
        }
        .alert("Chưa lưu được chữ ký", isPresented: Binding(get: { failure != nil }, set: { if !$0 { failure = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(failure ?? "")
        }
    }

    // MARK: Nút

    private var controls: some View {
        HStack(spacing: 12) {
            Button(action: close) { Image(systemName: "xmark") }
                .accessibilityLabel("Đóng")
            Spacer()
            Button(action: undo) { Image(systemName: "arrow.uturn.backward") }
                .accessibilityLabel("Hoàn tác nét vừa ký")
                .disabled(!hasInk && cleared == nil)
            Button(action: clear) { Image(systemName: "trash") }
                .accessibilityLabel("Xóa hết, ký lại")
                .disabled(!hasInk)
            if saving {
                ProgressView().frame(width: 44, height: 44)
            } else {
                Button(action: save) { Image(systemName: "checkmark") }
                    .buttonStyle(PadButtonStyle(prominent: true))
                    .accessibilityLabel("Lưu chữ ký")
                    .disabled(!hasInk)
            }
        }
        .buttonStyle(PadButtonStyle(prominent: false))
        .disabled(saving)
        .padding(.horizontal, 16)
        .padding(.top, 10)
    }

    private func close() {
        if hasInk { confirmsClose = true } else { finish() }
    }

    /// Về dọc ngay trên tờ trắng rồi mới trượt xuống: màn đơn phía sau hiện ra đã đúng chiều, không thấy nó nằm ngang một
    /// lúc rồi mới xoay.
    private func finish() {
        guard !closing else { return }
        withAnimation(.easeOut(duration: 0.15)) { closing = true }
        OrientationLock.release()
        Task {
            for _ in 0..<50 where !Self.portrait { try? await Task.sleep(for: .milliseconds(20)) }
            // Chờ hết hiệu ứng xoay của iOS.
            try? await Task.sleep(for: .milliseconds(380))
            dismiss()
        }
    }

    private static var portrait: Bool {
        UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            .contains { $0.activationState == .foregroundActive && $0.interfaceOrientation.isPortrait }
    }

    /// Bỏ nét cuối; khung trống sau Xóa hết thì lấy lại cả chữ ký vừa xóa.
    private func undo() {
        var drawing = canvas.drawing
        if drawing.strokes.isEmpty {
            guard let cleared else { return }
            drawing = cleared
            self.cleared = nil
        } else {
            drawing.strokes.removeLast()
        }
        canvas.drawing = drawing
        strokes = drawing.strokes.count
    }

    private func clear() {
        cleared = canvas.drawing
        canvas.drawing = PKDrawing()
        strokes = 0
    }

    private func save() {
        guard !canvas.drawing.bounds.isEmpty else { return }
        let drawing = Self.upright(canvas.drawing)
        let bounds = drawing.bounds.insetBy(dx: -12, dy: -12)
        // Đủ điểm ảnh cho bản chuẩn hóa (rộng tới 1200 px) mà không dựng ảnh quá lớn từ khung ngang rộng.
        let scale = min(3, max(2, 1400 / max(bounds.width, 1)))
        var image = UIImage()
        // Nét đen kể cả khi máy đang ở chế độ tối (PencilKit đổi màu nét theo giao diện).
        UITraitCollection(userInterfaceStyle: .light).performAsCurrent {
            image = drawing.image(from: bounds, scale: scale)
        }
        guard let png = image.pngData() else { return }
        saving = true
        Task {
            let problem = await FormModel.shared.setSignature(png, route: route)
            saving = false
            if let problem {
                failure = problem
            } else {
                UINotificationFeedbackGenerator().notificationOccurred(.success)
                finish()
            }
        }
    }
}

extension FormSignaturePad {
    /// Nét quay về đúng chiều giấy theo hướng viết; viết thẳng theo khung thì giữ nguyên.
    static func upright(_ drawing: PKDrawing) -> PKDrawing {
        let strokes = drawing.strokes.map { stroke in
            stroke.path.interpolatedPoints(by: .distance(2)).map { $0.location.applying(stroke.transform) }
        }
        let turns = SignatureOrientation.quarterTurns(strokes: strokes)
        guard turns != 0 else { return drawing }
        return drawing.transformed(using: CGAffineTransform(rotationAngle: CGFloat(turns) * .pi / 2))
    }
}

/// Nền của khung ký: dòng ký có dấu × ở đầu như mẫu giấy, họ tên người ký nhỏ ở dưới dòng.
private struct SignatureGuides: View {
    let name: String

    var body: some View {
        GeometryReader { proxy in
            let lineY = proxy.size.height * 0.68
            let inset: CGFloat = 40
            ZStack(alignment: .topLeading) {
                Rectangle()
                    .fill(Color(white: 0.78))
                    .frame(width: max(0, proxy.size.width - inset * 2), height: 1.5)
                    .offset(x: inset, y: lineY)
                Image(systemName: "xmark")
                    .font(.system(size: 18, weight: .light))
                    .foregroundStyle(Color(white: 0.65))
                    .offset(x: inset + 4, y: lineY - 28)
                if !name.isEmpty {
                    Text(name)
                        .font(.callout)
                        .foregroundStyle(Color(white: 0.5))
                        .lineLimit(1)
                        .frame(width: proxy.size.width)
                        .offset(y: lineY + 12)
                }
            }
        }
        .accessibilityHidden(true)
    }
}

/// Nút tròn của khung ký: nền xám nhạt trên giấy trắng; nút Lưu nền màu nhấn.
private struct PadButtonStyle: ButtonStyle {
    let prominent: Bool
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 17, weight: .semibold))
            .foregroundStyle(prominent ? Color.white : Color.black.opacity(isEnabled ? 0.75 : 0.25))
            .frame(width: 44, height: 44)
            .background(Circle().fill(prominent
                    ? (isEnabled ? Color.accentColor : Color.black.opacity(0.12))
                    : Color.black.opacity(0.06)))
            .opacity(configuration.isPressed ? 0.6 : 1)
            .contentShape(Circle())
    }
}

struct FormSignatureCanvas: UIViewRepresentable {
    let canvas: PKCanvasView
    @Binding var strokes: Int

    /// Mực bút máy. Chữ ký cao chừng 150 pt trên khung in ra cao 15 mm, nên nét 5 pt thành khoảng 0,5 mm như bút bi (đo
    /// trên máy ảo: bề rộng 6 pt in ra nét trung bình 0,64 mm, chỗ đậm 1,2 mm, hơi đậm).
    static var ink: PKInkingTool {
        let type = PKInkingTool.InkType.fountainPen
        let range = type.validWidthRange
        return PKInkingTool(type, color: .black, width: min(max(5, range.lowerBound), range.upperBound))
    }

    func makeCoordinator() -> Coordinator { Coordinator(strokes: $strokes) }

    func makeUIView(context: Context) -> PKCanvasView {
        canvas.drawingPolicy = .anyInput
        canvas.tool = Self.ink
        // Trong suốt để thấy dòng ký bên dưới; ảnh chữ ký chỉ lấy nét nên dòng không vào ảnh.
        canvas.backgroundColor = .clear
        canvas.isOpaque = false
        canvas.overrideUserInterfaceStyle = .light
        canvas.isScrollEnabled = false
        canvas.contentInsetAdjustmentBehavior = .never
        canvas.delegate = context.coordinator
        return canvas
    }

    func updateUIView(_ view: PKCanvasView, context: Context) {}

    final class Coordinator: NSObject, PKCanvasViewDelegate {
        var strokes: Binding<Int>

        init(strokes: Binding<Int>) { self.strokes = strokes }

        func canvasViewDrawingDidChange(_ canvasView: PKCanvasView) {
            strokes.wrappedValue = canvasView.drawing.strokes.count
        }
    }
}
