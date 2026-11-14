import SwiftUI
import UIKit

/// Hướng màn hình app cho phép, đổi được lúc chạy. Bình thường như Info.plist (dọc và ngang); khung ký khóa ngang và xoay
/// ngay khi mở, kể cả lúc máy đang cầm dọc hay bật khóa xoay màn hình, đóng thì trả lại và về dọc. Xoay bằng
/// `requestGeometryUpdate` của iOS, hướng cho phép do `PhoneAppDelegate` trả cho hệ thống.
@MainActor
enum OrientationLock {
    nonisolated(unsafe) private(set) static var mask: UIInterfaceOrientationMask = .allButUpsideDown

    /// Khóa ngang, xoay sang ngang (đỉnh máy sang trái, như khi xoay máy ngược chiều kim đồng hồ để ký).
    static func landscape() { set(.landscape, rotateTo: .landscapeRight) }

    /// Trả lại hướng thường, về dọc.
    static func release() { set(.allButUpsideDown, rotateTo: .portrait) }

    private static func set(_ new: UIInterfaceOrientationMask, rotateTo target: UIInterfaceOrientationMask) {
        mask = new
        for case let scene as UIWindowScene in UIApplication.shared.connectedScenes {
            for window in scene.windows {
                var controller = window.rootViewController
                while let current = controller {
                    current.setNeedsUpdateOfSupportedInterfaceOrientations()
                    controller = current.presentedViewController
                }
            }
            scene.requestGeometryUpdate(.iOS(interfaceOrientations: target)) { _ in }
        }
    }
}

/// Báo cho iOS hướng màn hình app đang cho phép (`OrientationLock`).
final class PhoneAppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        OrientationLock.mask
    }
}
