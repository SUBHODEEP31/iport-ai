// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "iOSBasicApp",
    platforms: [.iOS(.v17)],
    products: [.library(name: "iOSBasicApp", targets: ["iOSBasicApp"])],
    targets: [.target(name: "iOSBasicApp")]
)

