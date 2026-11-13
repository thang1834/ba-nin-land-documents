import SwiftUI
import UIKit

/// Hướng màn hình app cho phép lúc này. Mặc định như Info.plist (dọc và hai hướng ngang, theo cách cầm máy); khung ký khóa
/// ngang trong lúc mở để có chỗ ký rộng như tờ giấy đặt ngang.
@MainActor
enum OrientationLock {
    private(set) static var mask: UIInterfaceOrientationMask = .allButUpsideDown

    /// Đổi các hướng cho phép; có `rotateTo` thì xoay ngay sang đó, không chờ người dùng xoay máy.
    static func allow(_ newMask: UIInterfaceOrientationMask, rotateTo preferred: UIInterfaceOrientationMask? = nil) {
        mask = newMask
        for scene in UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }) {
            // Màn đang phủ (khung ký là màn phủ toàn màn hình) cũng phải hỏi lại hướng, không chỉ màn gốc.
            for window in scene.windows {
                var controller = window.rootViewController
                while let current = controller {
                    current.setNeedsUpdateOfSupportedInterfaceOrientations()
                    controller = current.presentedViewController
                }
            }
            if let preferred { scene.requestGeometryUpdate(.iOS(interfaceOrientations: preferred)) }
        }
    }

    /// Giao diện đang dọc (theo màn hình đang vẽ, không theo cảm biến).
    static var isPortrait: Bool {
        let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
        return scene?.effectiveGeometry.interfaceOrientation.isPortrait ?? true
    }
}

/// Chỉ để iOS hỏi hướng màn hình cho phép theo `OrientationLock`.
final class PhoneAppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication,
                     supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        OrientationLock.mask
    }
}
