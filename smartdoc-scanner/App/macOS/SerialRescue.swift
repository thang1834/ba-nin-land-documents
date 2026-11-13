import Foundation
import SmartDocCore

/// Đường đọc seri dự phòng bằng một tiến trình mới, do `Launcher` gắn lúc app khởi động.
/// Trong test không ai gắn, nên không tiến trình nào được mở.
enum SerialRescue {
    nonisolated(unsafe) static var run: (@Sendable (URL, Int) -> SerialReading?)?
}
