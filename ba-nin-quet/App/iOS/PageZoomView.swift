import SwiftUI
import UIKit

/// Một trang phóng to được: chụm hai ngón, chạm hai lần để phóng tới chỗ chạm hay thu về vừa màn hình. Chạm một lần báo
/// ra ngoài (ẩn, hiện thanh nút). Ở cỡ vừa màn hình trang không giữ cử chỉ vuốt ngang, nên lật trang vẫn vuốt được.
struct PageZoomView: UIViewRepresentable {
    let image: UIImage?
    var onSingleTap: () -> Void = {}

    func makeUIView(context: Context) -> PageZoomScrollView {
        PageZoomScrollView()
    }

    func updateUIView(_ view: PageZoomScrollView, context: Context) {
        view.onSingleTap = onSingleTap
        view.show(image)
    }
}

final class PageZoomScrollView: UIScrollView, UIScrollViewDelegate {
    private let imageView = UIImageView()
    var onSingleTap: (() -> Void)?
    private var fittedForSize: CGSize = .zero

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

    func scrollViewDidZoom(_ scrollView: UIScrollView) { centerContent() }

    @objc private func singleTapped() { onSingleTap?() }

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
