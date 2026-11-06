// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "SmartDocCore",
    platforms: [.macOS(.v15)],
    products: [
        .library(name: "SmartDocCore", targets: ["SmartDocCore"]),
        .executable(name: "serial-eval", targets: ["serial-eval"]),
        .executable(name: "batch-check", targets: ["batch-check"]),
        .executable(name: "update-check", targets: ["update-check"]),
    ],
    targets: [
        .target(name: "ObjCGuard"),
        .target(name: "SmartDocCore", dependencies: ["ObjCGuard"]),
        .executableTarget(name: "serial-eval", dependencies: ["SmartDocCore"]),
        .executableTarget(name: "batch-check", dependencies: ["SmartDocCore"]),
        .executableTarget(name: "update-check", dependencies: ["SmartDocCore"]),
        .testTarget(name: "SmartDocCoreTests", dependencies: ["SmartDocCore"], exclude: ["Fixtures"]),
    ],
    swiftLanguageModes: [.v5]
)
