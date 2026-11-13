import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
import SmartDocCore

@MainActor @Suite(.serialized) struct AppPausedImageCopyTests {
    enum Format: String, CaseIterable { case progressive = "text-progressive.jpg", png = "text.png" }

    private func page(_ format: Format) throws -> Data {
        let width = 360, height = 480
        let context = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                             space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.setFillColor(gray: 0.03, alpha: 1)
        // Các nét mảnh làm lộ bản xem sớm giữ được khung trang nhưng mất chi tiết.
        for row in 0..<24 {
            for column in 0..<50 {
                let x = 20 + column * 6, y = 18 + row * 18
                context.fill(CGRect(x: x, y: y, width: 1, height: 5 + (column * 3 + row) % 8))
                context.fill(CGRect(x: x, y: y + 4, width: 2 + (column + row) % 3, height: 1))
            }
        }
        let bytes = NSMutableData()
        let type = format == .png ? UTType.png : .jpeg
        let dest = try #require(CGImageDestinationCreateWithData(bytes, type.identifier as CFString, 1, nil))
        let props: [CFString: Any] = [kCGImagePropertyJFIFDictionary: [kCGImagePropertyJFIFIsProgressive: true],
                                      kCGImageDestinationLossyCompressionQuality: 0.92]
        let image = try #require(context.makeImage())
        CGImageDestinationAddImage(dest, image, format == .progressive ? props as CFDictionary : nil)
        try #require(CGImageDestinationFinalize(dest))
        let data = bytes as Data
        if format == .progressive { try #require(data.range(of: Data([0xff, 0xc2])) != nil) }
        return data
    }

    private func waitImported(_ file: URL, model: AppModel, batch: UUID) async throws -> PageRecord {
        let deadline = ContinuousClock.now + .seconds(7)
        while FileManager.default.fileExists(atPath: file.path) && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(50))
        }
        await model.finishReceiving()
        try #require(!FileManager.default.fileExists(atPath: file.path))
        let pages = try await model.store.batch(batch).cases.flatMap { $0.gtPages + $0.gcnPages }
        try #require(pages.count == 1)
        return pages[0]
    }

    @Test(arguments: Format.allCases)
    func markerBytesInsideACommentCannotEndACopy(_ format: Format) throws {
        let bytes = try page(format)
        let prefix: Data
        let complete: Data
        switch format {
        case .progressive:
            // Các lượt nén đã có đủ dữ liệu để ImageIO trả một ảnh xem trước.
            let sos = Data([0xff, 0xda])
            let first = try #require(bytes.range(of: sos))
            let second = try #require(bytes.range(of: sos, in: first.upperBound..<bytes.endIndex))
            // Đoạn chú thích có hai byte giống dấu kết thúc ảnh.
            prefix = bytes[..<second.lowerBound] + Data([0xff, 0xfe, 0, 4, 0xff, 0xd9])
            complete = prefix + bytes[second.lowerBound...] + Data("trailing data".utf8)
        case .png:
            let endChunk = Data([0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130])
            try #require(bytes.suffix(endChunk.count) == endChunk)
            // Sau pixel, chèn chunk phụ rpAg chứa cả một IEND giả trong dữ liệu của nó.
            let ancillary = Data([0, 0, 0, 12]) + Data("rpAg".utf8) + endChunk
            prefix = bytes.dropLast(endChunk.count) + ancillary
            let ancillaryCRC = Data([29, 54, 101, 188])
            complete = prefix + ancillaryCRC + endChunk + Data([0, 1, 2])
        }
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("CodexFormat-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: temp, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: temp) }
        let file = temp.appendingPathComponent(format.rawValue)
        try prefix.write(to: file)
        #expect(throws: format == .png ? SmartDocError.incompletePNG : SmartDocError.incompleteJPEG) {
            try ScanImport.payloads(fromFile: file)
        }
        try complete.write(to: file)
        #expect(try ScanImport.payloads(fromFile: file).count == 1)
    }

    @Test(.serialized, arguments: Format.allCases)
    func aPausedWriterMustKeepItsNameAndTheFullResolutionPage(_ format: Format) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let original = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(original, forName: UserDefaults.argumentDomain) }
        var settings = original
        settings["exportFolder"] = root + "/Export"
        settings["autoEnhance"] = false
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        for _ in 0..<400 where model.selection == nil || !FileManager.default.fileExists(atPath: model.inboxFolder.path) {
            try await Task.sleep(for: .milliseconds(10))
        }
        let full = try page(format)
        let day = format == .png ? 17 : 15
        func select(_ index: Int) async throws -> UUID {
            model.cancelStep()
            model.alert = nil
            let lot = try await model.store.createBatch(name: "\(index).12.41am")
            await model.reload()
            model.selection = .batch(lot.id)
            model.noteScanRequested(first: .gt)
            return lot.id
        }
        let healthyLot = try await select(day)
        let healthy = model.inboxFolder.appendingPathComponent("complete-" + format.rawValue)
        try full.write(to: healthy, options: .atomic)
        let reference = try await waitImported(healthy, model: model, batch: healthyLot)
        let referenceURL = await model.store.pageURL(batchID: healthyLot, page: reference)
        let expected = try Data(contentsOf: referenceURL)
        let slowLot = try await select(day + 1)
        let slow = model.inboxFolder.appendingPathComponent("slow-" + format.rawValue)
        let split = full.count * (format == .png ? 55 : 10) / 100
        try Data(full.prefix(split)).write(to: slow)
        let writer = try FileHandle(forWritingTo: slow)
        defer { try? writer.close() }
        try writer.seekToEnd()
        try await Task.sleep(for: .seconds(3))
        let halfway = try await model.store.batch(slowLot)
        let visible = FileManager.default.fileExists(atPath: slow.path)
        #expect(halfway.cases.isEmpty && visible)
        #expect(model.alert == nil)
        try writer.write(contentsOf: full.dropFirst(split))
        try writer.synchronize()
        let saved = try await waitImported(slow, model: model, batch: slowLot)
        let savedURL = await model.store.pageURL(batchID: slowLot, page: saved)
        let actual = try Data(contentsOf: savedURL)
        #expect(actual == expected)
        try await Task.sleep(for: .milliseconds(1000))
        let final = try await model.store.batch(slowLot)
        #expect(final.cases.flatMap { $0.gtPages + $0.gcnPages }.map(\.id) == [saved.id])
    }
}
