// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "ScanQualityReview",
    platforms: [.macOS(.v15)],
    dependencies: [.package(path: "../../Packages/SmartDocCore")],
    targets: [
        .executableTarget(name: "Legibility", dependencies: [.product(name: "SmartDocCore", package: "SmartDocCore")]),
        .executableTarget(name: "Margin", dependencies: [.product(name: "SmartDocCore", package: "SmartDocCore")]),
        .testTarget(name: "SerialRegionTests", dependencies: [.product(name: "SmartDocCore", package: "SmartDocCore")])
    ],
    swiftLanguageModes: [.v5]
)
