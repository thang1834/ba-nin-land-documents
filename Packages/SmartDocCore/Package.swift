// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "SmartDocCore",
    platforms: [.macOS(.v15), .iOS(.v18)],
    products: [
        .library(name: "SmartDocCore", targets: ["SmartDocCore"]),
        .executable(name: "serial-eval", targets: ["serial-eval"]),
        .executable(name: "batch-check", targets: ["batch-check"]),
        .executable(name: "update-check", targets: ["update-check"]),
    ],
    targets: [
        .target(name: "ObjCGuard"),
        // Mẫu Word của Đơn đăng ký đất đai và bảng mã loại đất đi kèm gói: `Bundle.module`, thư mục con `LandForms`.
        .target(name: "SmartDocCore", dependencies: ["ObjCGuard"], resources: [.copy("Resources/LandForms")]),
        .executableTarget(name: "serial-eval", dependencies: ["SmartDocCore"]),
        .executableTarget(name: "batch-check", dependencies: ["SmartDocCore"]),
        .executableTarget(name: "update-check", dependencies: ["SmartDocCore"]),
        .testTarget(name: "SmartDocCoreTests", dependencies: ["SmartDocCore"], exclude: ["Fixtures"]),
    ],
    swiftLanguageModes: [.v5]
)
