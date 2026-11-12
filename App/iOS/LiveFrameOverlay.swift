import AVFoundation
import SmartDocCore
import SwiftUI
import UIKit

/// Khung giấy vẽ trên khung xem: xanh là sẽ cắt theo giấy, vàng là sẽ cắt nhưng trang nhỏ, cam là sẽ giữ toàn ảnh, trắng
/// khi bộ cắt chưa trả lời. Đổi vị trí thì trôi êm tới chỗ mới thay vì nhảy; mất giấy thì mờ dần.
final class LiveFrameLayer: CAShapeLayer {
    override init() {
        super.init()
        lineWidth = 3
        lineJoin = .round
        fillColor = nil
        strokeColor = nil
        opacity = 0
    }

    override init(layer: Any) { super.init(layer: layer) }

    required init?(coder: NSCoder) { fatalError("init(coder:) không dùng") }

    /// `points` là bốn góc trên lớp này; nil là ẩn. `animated` false khi chỉ đổi cỡ khung xem.
    func show(_ points: [CGPoint]?, color: UIColor?, animated: Bool) {
        guard let points, points.count == 4, let color else {
            guard opacity != 0 else { return }
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.2)
            opacity = 0
            CATransaction.commit()
            return
        }
        let path = CGMutablePath()
        path.addLines(between: Self.clockwise(points))
        path.closeSubpath()
        let appearing = opacity == 0
        CATransaction.begin()
        if appearing || !animated {
            CATransaction.setDisableActions(true)
        } else {
            // Trôi tới chỗ mới trong đúng một nhịp nhận, nên khung đi liền một mạch giữa các lần đo.
            CATransaction.setAnimationDuration(LiveFrameWatcher.interval)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(name: .linear))
        }
        self.path = path
        strokeColor = color.cgColor
        fillColor = color.withAlphaComponent(0.12).cgColor
        CATransaction.commit()
        if appearing {
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.15)
            opacity = 1
            CATransaction.commit()
        }
    }

    /// Bốn góc theo chiều kim đồng hồ trên màn hình, bắt đầu từ góc gần trên trái nhất: hai bộ nhận hay hai lần đo gọi góc
    /// khác nhau thì đường vẽ vẫn trôi góc nào về góc nấy, không xoắn lại giữa chừng.
    static func clockwise(_ points: [CGPoint]) -> [CGPoint] {
        let cx = points.map(\.x).reduce(0, +) / CGFloat(points.count)
        let cy = points.map(\.y).reduce(0, +) / CGFloat(points.count)
        let sorted = points.sorted { atan2($0.y - cy, $0.x - cx) < atan2($1.y - cy, $1.x - cx) }
        guard let first = sorted.indices.min(by: { sorted[$0].x + sorted[$0].y < sorted[$1].x + sorted[$1].y }) else { return sorted }
        return Array(sorted[first...] + sorted[..<first])
    }
}

/// Khung xem trực tiếp, kèm khung giấy. Chạm để lấy nét và đo sáng tại chỗ chạm. Camera giả (Simulator) hiện ảnh sẽ được
/// "chụp" kế tiếp thay cho hình camera.
struct CameraPreview: UIViewRepresentable {
    let camera: PhoneCamera
    @ObservedObject var live: LiveFrameModel
    /// Trang sẽ cắt mà nhỏ hơn chừng này (MP) thì khung vàng, nhắc đưa máy gần hơn.
    let minimumMegapixels: Double

    final class PreviewView: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
        var preview: AVCaptureVideoPreviewLayer { layer as! AVCaptureVideoPreviewLayer }
        var onTap: ((CGPoint) -> Void)?
        private let stillLayer = CALayer()
        private let outline = LiveFrameLayer()
        private var shown: (frame: LiveFrame?, look: LiveFrame.Look?)?
        private var still: CGImage?

        override init(frame: CGRect) {
            super.init(frame: frame)
            stillLayer.contentsGravity = .resizeAspect
            preview.addSublayer(stillLayer)
            preview.addSublayer(outline)
        }

        required init?(coder: NSCoder) { fatalError("init(coder:) không dùng") }

        @objc func tapped(_ gesture: UITapGestureRecognizer) {
            let point = gesture.location(in: self)
            onTap?(preview.captureDevicePointConverted(fromLayerPoint: point))
        }

        func show(_ frame: LiveFrame?, look: LiveFrame.Look?, still image: CGImage?) {
            if image !== still {
                still = image
                CATransaction.begin()
                CATransaction.setDisableActions(true)
                stillLayer.contents = image
                CATransaction.commit()
            }
            shown = (frame, look)
            outline.show(frame.flatMap(points), color: look?.color, animated: true)
        }

        override func layoutSubviews() {
            super.layoutSubviews()
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            stillLayer.frame = bounds
            outline.frame = bounds
            CATransaction.commit()
            if let shown { outline.show(shown.frame.flatMap(points), color: shown.look?.color, animated: false) }
        }

        /// Bốn góc trên lớp. Camera thật: qua chính lớp xem (vừa khít, căn giữa, xoay theo góc của bộ điều phối chiều).
        /// Ảnh mẫu: vừa khít, căn giữa như `stillLayer`.
        private func points(_ frame: LiveFrame) -> [CGPoint]? {
            if let still {
                let rect = AVMakeRect(aspectRatio: CGSize(width: still.width, height: still.height), insideRect: bounds)
                return frame.corners.map { CGPoint(x: rect.minX + $0.x * rect.width, y: rect.minY + $0.y * rect.height) }
            }
            guard preview.connection != nil, bounds.width > 0, bounds.height > 0 else { return nil }
            return frame.devicePoints.map { preview.layerPointConverted(fromCaptureDevicePoint: $0) }
        }
    }

    func makeUIView(context: Context) -> PreviewView {
        let view = PreviewView()
        view.backgroundColor = .black
        view.preview.videoGravity = .resizeAspect
        if !camera.isFake {
            view.preview.session = camera.session
            view.onTap = { [camera] point in camera.focus(at: point) }
            view.addGestureRecognizer(UITapGestureRecognizer(target: view, action: #selector(PreviewView.tapped(_:))))
            camera.attach(preview: view.preview)
        }
        return view
    }

    func updateUIView(_ view: PreviewView, context: Context) {
        view.show(live.frame, look: live.frame?.look(minimumMegapixels: minimumMegapixels), still: live.still)
    }
}

/// Lời ngắn khi khung giấy không xanh: vì sao sẽ giữ toàn ảnh, hay nên đưa máy gần hơn. Khung xanh thì không nói gì.
struct LiveFrameHint: View {
    @ObservedObject var live: LiveFrameModel
    let minimumMegapixels: Double

    var body: some View {
        let look = live.frame?.look(minimumMegapixels: minimumMegapixels)
        let hint = look?.hint
        ZStack {
            if let look, let hint {
                Label {
                    Text(hint).foregroundStyle(.white)
                } icon: {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Color(look.color))
                }
                .font(.footnote.weight(.semibold))
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(.black.opacity(0.6), in: Capsule())
                .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.2), value: hint)
        .allowsHitTesting(false)
    }
}
