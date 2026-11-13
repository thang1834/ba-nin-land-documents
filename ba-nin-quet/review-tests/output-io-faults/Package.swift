// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OutputIOReview",
    platforms: [.macOS(.v15)],
    dependencies: [.package(path: "../../Packages/SmartDocCore")],
    targets: [
        .executableTarget(name: "ZIPReadFault", dependencies: [
            .product(name: "SmartDocCore", package: "SmartDocCore")
        ], path: "Probe"),
        .executableTarget(name: "PDFWriteFault", dependencies: [
            .product(name: "SmartDocCore", package: "SmartDocCore")
        ], path: "PDFProbe")
    ]
)
