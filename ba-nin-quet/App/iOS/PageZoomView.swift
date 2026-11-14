import SwiftUI
import UIKit

/// Một trang phóng to được: chụm hai ngón, chạm hai lần để phóng tới chỗ chạm hay thu về vừa màn hình. Chạm một lần báo
/// ra ngoài (ẩn, hiện thanh nút). Ở cỡ vừa màn hình trang không giữ cử chỉ vuốt ngang, nên lật trang vẫn vuốt được.
///
/// Có `onDismiss` thì đóng được như app Ảnh: ở cỡ vừa màn hình kéo trang xuống (trang chạy theo ngón tay, nhỏ dần, nền đen
/// mờ đi lộ màn phía sau), thả đủ xa hay đủ nhanh là đóng, không thì trang bật về chỗ; hay chụm nhỏ hơn cỡ vừa màn hình rồi
/// thả. Đang phóng to thì kéo là xem chỗ khác của trang như cũ. Nền đen nằm trong khung này (không ở SwiftUI) để mờ đi theo
/// ngón tay mà không vẽ lại SwiftUI mỗi khung hình.
struct PageZoomView: UIViewRepresentable {
    let image: UIImage?
    /// Trang đang hiện trong bản xem; lật đi thì về cỡ vừa màn hình, lật lại thấy cả trang như app Ảnh.
    var isCurrent = true
    var onSingleTap: () -> Void = {}
    /// Bắt đầu kéo để đóng (true), hay thả mà trang bật về chỗ (false).
    var onDismissDrag: (Bool) -> Void = { _ in }
    /// Kéo xuống hay chụm nhỏ đủ để đóng, trang đã bay khỏi màn hình: nơi mở bản xem đóng nó, không cần hiệu ứng nữa.
    var onDismiss: (() -> Void)? = nil

    func makeUIView(context: Context) -> PageZoomContainer {
        PageZoomContainer()
    }

    func updateUIView(_ view: PageZoomContainer, context: Context) {
        view.scrollView.onSingleTap = onSingleTap
        view.onDismissDrag = onDismissDrag
        view.onDismiss = onDismiss
        view.scrollView.show(image)
        if !isCurrent { view.scrollView.resetZoom() }
    }
}

/// Khung ngoài của một trang: nền đen và cử chỉ kéo để đóng. Kéo thì dịch cả khung cuộn bên trong (biến đổi, không đổi
/// `frame`) nên chỗ phóng của trang không đổi.
final class PageZoomContainer: UIView, UIGestureRecognizerDelegate {
    let scrollView = PageZoomScrollView()
    var onDismissDrag: ((Bool) -> Void)?
    var onDismiss: (() -> Void)? {
        didSet {
            let enabled = onDismiss != nil
            if dismissPan.isEnabled != enabled { dismissPan.isEnabled = enabled }
        }
    }

    private let dismissPan = UIPanGestureRecognizer()
    private var dismissing = false

    /// Kéo được chừng này phần chiều cao màn hình thì nền trong hẳn.
    private static let fadeDistance: CGFloat = 0.4
    /// Kéo xuống quá chừng này điểm (hay vuốt nhanh hơn `flingSpeed`) rồi thả là đóng.
    private static let closeDistance: CGFloat = 110
    private static let flingSpeed: CGFloat = 700

    init() {
        super.init(frame: .zero)
        backgroundColor = .black
        addSubview(scrollView)
        scrollView.onPinchedSmall = { [weak self] in
            guard let self, self.onDismiss != nil else { return }
            self.finishDismiss(velocity: .zero)
        }
        scrollView.onZoomBelowFit = { [weak self] scale in
            guard let self, self.onDismiss != nil, !self.dismissing else { return }
            // Chụm nhỏ hơn cỡ vừa màn hình: nền mờ theo, báo trước là thả ra sẽ đóng.
            self.backgroundColor = UIColor.black.withAlphaComponent(min(max(1 - (1 - scale) * 2.5, 0), 1))
        }

        dismissPan.addTarget(self, action: #selector(panned(_:)))
        dismissPan.delegate = self
        dismissPan.maximumNumberOfTouches = 1
        dismissPan.isEnabled = false
        addGestureRecognizer(dismissPan)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func layoutSubviews() {
        super.layoutSubviews()
        // `bounds` + `center` thay cho `frame` vì khung cuộn có thể đang mang biến đổi của lượt kéo. Gốc `bounds` của khung
        // cuộn là chỗ đang cuộn tới, giữ nguyên.
        if scrollView.bounds.size != bounds.size { scrollView.bounds.size = bounds.size }
        let middle = CGPoint(x: bounds.midX, y: bounds.midY)
        if scrollView.center != middle { scrollView.center = middle }
    }

    // MARK: Kéo để đóng

    override func gestureRecognizerShouldBegin(_ gesture: UIGestureRecognizer) -> Bool {
        guard gesture === dismissPan else { return super.gestureRecognizerShouldBegin(gesture) }
        guard !dismissing, onDismiss != nil, scrollView.isAtFit, !scrollView.isZooming else { return false }
        // Chỉ khi kéo xuống là chính; kéo ngang để khung lật trang nhận. Xét theo quãng ngón tay đã đi (ổn hơn vận tốc tức
        // thời, ở máy thật lượt dịch đầu có khi chỉ một mẫu chạm, vận tốc lệch hay bằng 0); chưa đi thì theo vận tốc.
        var move = dismissPan.translation(in: self)
        if move == .zero { move = dismissPan.velocity(in: self) }
        return move.y > 0 && move.y > abs(move.x)
    }

    /// Cử chỉ kéo của khung bao ngoài (khung lật trang, dù hệ thống dựng nó bằng lớp gì) chờ cử chỉ này hỏng rồi mới
    /// nhận, để kéo xuống không làm lệch trang. Hỏng ngay khi thấy kéo ngang hay đang phóng to, nên lật trang không chậm đi.
    /// Vuốt từ mép màn hình của hệ thống không phải chờ.
    func gestureRecognizer(_ gesture: UIGestureRecognizer,
                           shouldBeRequiredToFailBy other: UIGestureRecognizer) -> Bool {
        guard gesture === dismissPan, other is UIPanGestureRecognizer, !(other is UIScreenEdgePanGestureRecognizer),
              let outer = other.view, outer !== self else { return false }
        return isDescendant(of: outer)
    }

    /// Cử chỉ cuộn của trang (ở cỡ vừa màn hình không cuộn được) nhận cùng lúc được, để nó không giành mất lượt kéo xuống.
    /// Đang phóng to thì cử chỉ kéo để đóng không bắt đầu, khung cuộn nhận một mình như cũ.
    func gestureRecognizer(_ gesture: UIGestureRecognizer,
                           shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer) -> Bool {
        gesture === dismissPan && other === scrollView.panGestureRecognizer
    }

    @objc private func panned(_ pan: UIPanGestureRecognizer) {
        let translation = pan.translation(in: self)
        switch pan.state {
        case .began:
            onDismissDrag?(true)
            follow(translation)
        case .changed:
            follow(translation)
        case .ended:
            let velocity = pan.velocity(in: self)
            let far = translation.y > Self.closeDistance && velocity.y > -150
            if far || velocity.y > Self.flingSpeed {
                finishDismiss(velocity: velocity)
            } else {
                restore(velocity: velocity)
            }
        case .cancelled, .failed:
            restore(velocity: .zero)
        default:
            break
        }
    }

    private func progress(_ translation: CGPoint) -> CGFloat {
        let distance = max(bounds.height * Self.fadeDistance, 1)
        return min(max(translation.y, 0) / distance, 1)
    }

    /// Trang theo ngón tay, nhỏ dần khi kéo xuống; kéo ngược lên thì chỉ nhích chậm.
    private func follow(_ translation: CGPoint) {
        let progress = progress(translation)
        let scale = 1 - 0.3 * progress
        let y = translation.y > 0 ? translation.y : translation.y / 4
        scrollView.transform = CGAffineTransform(translationX: translation.x, y: y).scaledBy(x: scale, y: scale)
        backgroundColor = UIColor.black.withAlphaComponent(1 - progress)
    }

    private func restore(velocity: CGPoint) {
        let speed = abs(velocity.y) / max(bounds.height, 1)
        UIView.animate(withDuration: 0.35, delay: 0, usingSpringWithDamping: 0.85, initialSpringVelocity: speed,
                       options: [.beginFromCurrentState, .allowUserInteraction]) {
            self.scrollView.transform = .identity
            self.backgroundColor = .black
        }
        onDismissDrag?(false)
    }

    /// Trang bay tiếp theo hướng vuốt, nền trong dần, rồi mới báo đóng.
    private func finishDismiss(velocity: CGPoint) {
        guard !dismissing else { return }
        dismissing = true
        onDismissDrag?(true)
        let current = scrollView.transform
        let drift = CGAffineTransform(translationX: velocity.x * 0.08, y: max(velocity.y * 0.08, 60))
        UIView.animate(withDuration: 0.22, delay: 0, options: [.curveEaseOut, .beginFromCurrentState]) {
            self.scrollView.transform = current.concatenating(drift)
            self.scrollView.alpha = 0
            self.backgroundColor = .clear
        } completion: { _ in
            self.onDismiss?()
        }
    }
}

final class PageZoomScrollView: UIScrollView, UIScrollViewDelegate {
    private let imageView = UIImageView()
    var onSingleTap: (() -> Void)?
    /// Chụm nhỏ hơn cỡ vừa màn hình rồi thả: bản xem đóng.
    var onPinchedSmall: (() -> Void)?
    /// Mức phóng khi đang chụm dưới cỡ vừa màn hình (và 1 khi bật về).
    var onZoomBelowFit: ((CGFloat) -> Void)?
    private var fittedForSize: CGSize = .zero
    /// Mức phóng lúc ngón tay còn chụm: khi thả, khung cuộn đã đặt mức phóng về giới hạn (bật về) trước khi ta đọc.
    private var pinchScale: CGFloat = 1

    /// Ở cỡ vừa màn hình (chưa phóng).
    var isAtFit: Bool { zoomScale <= minimumZoomScale + 0.01 }

    init() {
        super.init(frame: .zero)
        delegate = self
        backgroundColor = .clear
        showsHorizontalScrollIndicator = false
        showsVerticalScrollIndicator = false
        contentInsetAdjustmentBehavior = .never
        decelerationRate = .fast
        bouncesZoom = true
        alwaysBounceHorizontal = false
        alwaysBounceVertical = false
        minimumZoomScale = 1
        maximumZoomScale = 5
        imageView.contentMode = .scaleToFill
        imageView.isAccessibilityElement = true
        imageView.accessibilityTraits = .image
        imageView.accessibilityLabel = "Trang"
        addSubview(imageView)

        let double = UITapGestureRecognizer(target: self, action: #selector(doubleTapped(_:)))
        double.numberOfTapsRequired = 2
        addGestureRecognizer(double)
        let single = UITapGestureRecognizer(target: self, action: #selector(singleTapped))
        single.require(toFail: double)
        addGestureRecognizer(single)
        pinchGestureRecognizer?.addTarget(self, action: #selector(pinched(_:)))
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    /// Ảnh khác hình (trang vừa xoay) thì về vừa màn hình; cùng hình (bản lớn thay bản tạm) thì giữ chỗ đang phóng.
    func show(_ image: UIImage?) {
        guard image !== imageView.image else { return }
        let keepsZoom = sameAspect(imageView.image, image)
        imageView.image = image
        if !keepsZoom {
            fittedForSize = .zero
            setNeedsLayout()
        }
    }

    /// Về cỡ vừa màn hình, không hiệu ứng (trang đã lật khỏi màn hình).
    func resetZoom() {
        guard !isAtFit, !isZooming, !isTracking else { return }
        setZoomScale(minimumZoomScale, animated: false)
    }

    private func sameAspect(_ a: UIImage?, _ b: UIImage?) -> Bool {
        guard let a, let b, a.size.height > 0, b.size.height > 0 else { return false }
        return abs(a.size.width / a.size.height - b.size.width / b.size.height) < 0.01
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        if bounds.size != fittedForSize { fit() }
        centerContent()
    }

    /// Ảnh vừa khung ở mức phóng 1.
    private func fit() {
        fittedForSize = bounds.size
        zoomScale = 1
        guard let size = imageView.image?.size, size.width > 0, size.height > 0,
              bounds.width > 0, bounds.height > 0 else {
            imageView.frame = .zero
            contentSize = .zero
            return
        }
        let scale = min(bounds.width / size.width, bounds.height / size.height)
        let fitted = CGSize(width: (size.width * scale).rounded(), height: (size.height * scale).rounded())
        imageView.frame = CGRect(origin: .zero, size: fitted)
        contentSize = fitted
    }

    private func centerContent() {
        let horizontal = max((bounds.width - contentSize.width) / 2, 0)
        let vertical = max((bounds.height - contentSize.height) / 2, 0)
        let inset = UIEdgeInsets(top: vertical, left: horizontal, bottom: vertical, right: horizontal)
        if contentInset != inset { contentInset = inset }
    }

    func viewForZooming(in scrollView: UIScrollView) -> UIView? { imageView }

    func scrollViewDidZoom(_ scrollView: UIScrollView) {
        centerContent()
        onZoomBelowFit?(min(zoomScale / minimumZoomScale, 1))
    }

    @objc private func singleTapped() { onSingleTap?() }

    /// Chụm xuống dưới cỡ vừa màn hình (khung cuộn cho chụm lố một chút rồi bật về) và thả ở đó: đóng.
    @objc private func pinched(_ pinch: UIPinchGestureRecognizer) {
        switch pinch.state {
        case .began, .changed:
            pinchScale = zoomScale / minimumZoomScale
        case .ended:
            if pinchScale < 0.8 { onPinchedSmall?() }
            pinchScale = 1
        default:
            pinchScale = 1
        }
    }

    @objc private func doubleTapped(_ gesture: UITapGestureRecognizer) {
        guard imageView.image != nil else { return }
        if zoomScale > minimumZoomScale + 0.01 {
            setZoomScale(minimumZoomScale, animated: true)
            return
        }
        let target = min(maximumZoomScale, 2.5)
        let point = gesture.location(in: imageView)
        let size = CGSize(width: bounds.width / target, height: bounds.height / target)
        zoom(to: CGRect(x: point.x - size.width / 2, y: point.y - size.height / 2, width: size.width, height: size.height),
             animated: true)
    }
}
