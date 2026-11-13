import CoreGraphics
import Foundation
@testable import ReviewedAppModel
import ImageIO
import SmartDocCore
import Testing
import UniformTypeIdentifiers

@MainActor @Suite(.serialized) struct AppIncompleteFinderImageTests {
    private func sample() throws -> Data {
        let w = 360, h = 480
        var pixels = [UInt8](repeating: 0, count: w * h * 4)
        for y in 0..<h {
            for x in 0..<w {
                let i = (y * w + x) * 4
                let val = UInt8((x * 57 + y * 23 + (x ^ y) * 3) % 32)
                pixels[i] = 210 + val
                pixels[i + 1] = val
                pixels[i + 2] = val
                pixels[i + 3] = 255
            }
        }
        let provider = try #require(CGDataProvider(data: Data(pixels) as CFData))
        let image = try #require(CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
                                         space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                                         provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent))
        let result = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(result, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.88] as CFDictionary)
        try #require(CGImageDestinationFinalize(out))
        return result as Data
    }

    private func coverage(_ image: CGImage) throws -> Int {
        let n = 64
        var pixels = [UInt8](repeating: 0, count: n * n * 4)
        let cg = try #require(CGContext(data: &pixels, width: n, height: n, bitsPerComponent: 8, bytesPerRow: n * 4,
                                        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        cg.draw(image, in: CGRect(x: 0, y: 0, width: n, height: n))
        return stride(from: 0, to: pixels.count, by: 4).filter { Int(pixels[$0]) - Int(pixels[$0+1]) > 100 }.count
    }

    // Một file có tên và kích thước ổn định vẫn có thể đang chờ người gửi ghi nốt.
    enum Pause: Int, CaseIterable { case middle, header, anotherArrives }
    @Test(.serialized, arguments: Pause.allCases)
    func aSlowCopyIsOnlyReadOnceTheJPEGIsComplete(_ pause: Pause) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        var settings = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/FakeExport"
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil || !FileManager.default.fileExists(atPath: model.inboxFolder.path) {
            try await Task.sleep(for: .milliseconds(10))
        }
        model.cancelStep()
        model.alert = nil
        let batch = try await model.store.createBatch(name: "\(24 + pause.rawValue).12.41am")
        await model.reload()
        model.selection = .batch(batch.id)
        model.noteScanRequested(first: .gt)
        let url = model.inboxFolder.appendingPathComponent("Scanner.jpg")
        let full = try sample()
        let split = pause == .header ? 8 : full.count * 55 / 100
        try Data(full.prefix(split)).write(to: url)
        let file = try FileHandle(forWritingTo: url)
        defer { try? file.close() }
        try file.seekToEnd()
        try await Task.sleep(for: .seconds(3))
        let halfway = try await model.store.batch(batch.id)
        let visible = FileManager.default.fileExists(atPath: url.path)
        #expect(halfway.cases.isEmpty && visible)
        #expect(model.alert == nil)
        if pause == .anotherArrives {
            let other = model.inboxFolder.appendingPathComponent("Other.jpg")
            try full.write(to: other, options: .atomic)
            let limit = ContinuousClock.now + .seconds(5)
            while ContinuousClock.now < limit && FileManager.default.fileExists(atPath: other.path) {
                try await Task.sleep(for: .milliseconds(40))
            }
            #expect(try await model.store.batch(batch.id).cases.flatMap { $0.gtPages + $0.gcnPages }.count == 1)
            #expect(FileManager.default.fileExists(atPath: url.path))
        }
        try file.write(contentsOf: full.dropFirst(split))
        try file.synchronize()
        let deadline = ContinuousClock.now + .seconds(6)
        while ContinuousClock.now < deadline {
            if !(try await model.store.batch(batch.id)).cases.isEmpty, !FileManager.default.fileExists(atPath: url.path) { break }
            try await Task.sleep(for: .milliseconds(50))
        }
        await model.finishReceiving()
        let final = try await model.store.batch(batch.id)
        let pages = final.cases.flatMap { $0.gtPages + $0.gcnPages }
        try #require(pages.count == (pause == .anotherArrives ? 2 : 1))
        let last = try #require(pages.last)
        let saved = await model.store.pageURL(batchID: batch.id, page: last)
        let src = try #require(CGImageSourceCreateWithURL(saved as CFURL, nil))
        let image = try #require(CGImageSourceCreateImageAtIndex(src, 0, nil))
        let red = try coverage(image)
        #expect(red > 4000)
        #expect(!FileManager.default.fileExists(atPath: url.path))
    }
}
