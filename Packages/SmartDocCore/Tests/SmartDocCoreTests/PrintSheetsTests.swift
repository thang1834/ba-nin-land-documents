import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Dàn tờ in: thẻ đúng cỡ thật, hai mặt chung một tờ; trang khác mỗi trang một tờ vừa khít lề.
@Suite struct PrintLayoutTests {
    private let card = CGSize(width: 856, height: 540)
    private let page = CGSize(width: 2100, height: 2970)
    private let tolerance: CGFloat = 0.01

    private func close(_ a: CGFloat, _ b: CGFloat) -> Bool { abs(a - b) < tolerance }

    @Test func twoCardSidesShareOneSheetAtRealSize() {
        let sheets = PrintLayout.sheets(for: [card, card], kind: .gt)
        #expect(sheets.count == 1)
        let sheet = sheets[0]
        #expect(sheet.size == PrintLayout.a4)
        #expect(sheet.placements.map(\.item) == [0, 1])
        let front = sheet.placements[0].frame, back = sheet.placements[1].frame
        // Cạnh dài 85,6 mm; cạnh ngắn theo tỷ lệ của ảnh quét (856 × 540 → 54,0 mm), không kéo méo.
        #expect(close(front.width, 242.645))
        #expect(close(front.height, 242.645 * 540 / 856))
        #expect(front.size == back.size)
        // Mặt trước ở trên, cách mặt sau 15 mm, cả cặp ở giữa tờ.
        #expect(front.minY > back.maxY)
        #expect(close(front.minY - back.maxY, PrintLayout.points(mm: 15)))
        #expect(close(front.midX, PrintLayout.a4.width / 2) && close(back.midX, PrintLayout.a4.width / 2))
        #expect(close((front.maxY + back.minY) / 2, PrintLayout.a4.height / 2))
    }

    @Test func eachPairOfSidesGetsItsOwnSheet() {
        let sheets = PrintLayout.sheets(for: [card, card, card, card], kind: .gt)
        #expect(sheets.map { $0.placements.map(\.item) } == [[0, 1], [2, 3]])
    }

    @Test func aLoneSideIsCentred() {
        let sheets = PrintLayout.sheets(for: [card, card, card], kind: .gt)
        #expect(sheets.map { $0.placements.map(\.item) } == [[0, 1], [2]])
        let alone = sheets[1].placements[0].frame
        #expect(close(alone.midX, PrintLayout.a4.width / 2) && close(alone.midY, PrintLayout.a4.height / 2))
        #expect(close(alone.width, PrintLayout.card.width))
    }

    /// Mặt sau của người này không ghép với mặt trước của người kia qua một tờ giấy khác dáng.
    @Test func cardsDoNotPairAcrossAnotherPage() {
        let sheets = PrintLayout.sheets(for: [card, page, card, card], kind: .gt)
        #expect(sheets.map { $0.placements.map(\.item) } == [[0], [1], [2, 3]])
    }

    @Test func portraitCardKeepsItsOrientation() {
        let upright = CGSize(width: 540, height: 856)
        let frame = PrintLayout.sheets(for: [upright], kind: .gt)[0].placements[0].frame
        #expect(close(frame.height, PrintLayout.card.width) && close(frame.width, PrintLayout.card.width * 540 / 856))
    }

    /// Ảnh cắt hơi lệch tỷ lệ (1,53 hay 1,65) vẫn là thẻ, in đúng cạnh dài và giữ tỷ lệ của ảnh.
    @Test func cardScansAreNotStretched() {
        for size in [CGSize(width: 1530, height: 1000), CGSize(width: 1650, height: 1000)] {
            let frame = PrintLayout.sheets(for: [size], kind: .gt)[0].placements[0].frame
            #expect(close(frame.width, PrintLayout.card.width))
            #expect(abs(frame.width / frame.height - size.width / size.height) < 0.0001)
        }
    }

    @Test func squarePageGetsALandscapeSheetLikeTheExport() {
        let sheet = PrintLayout.sheets(for: [CGSize(width: 1000, height: 1000)], kind: .gcn)[0]
        #expect(sheet.size == PDFComposer.layout(contentSize: CGSize(width: 1000, height: 1000)).page)
    }

    /// GCN không bao giờ in cỡ thẻ, kể cả trang có tỷ lệ gần thẻ.
    @Test func gcnPagesAlwaysFillASheet() {
        let sheets = PrintLayout.sheets(for: [page, card], kind: .gcn)
        #expect(sheets.count == 2)
        #expect(sheets[1].size == CGSize(width: PrintLayout.a4.height, height: PrintLayout.a4.width))
        let frame = sheets[1].placements[0].frame
        #expect(close(frame.width, PrintLayout.a4.height - 2 * PrintLayout.margin))
    }

    @Test func fullPageFitsInsideTheMarginsAndIsCentred() {
        let sheets = PrintLayout.sheets(for: [page], kind: .gt)
        #expect(sheets.count == 1)
        let sheet = sheets[0]
        #expect(sheet.size == PrintLayout.a4)
        let frame = sheet.placements[0].frame
        let box = CGRect(origin: .zero, size: sheet.size).insetBy(dx: PrintLayout.margin, dy: PrintLayout.margin)
        #expect(box.insetBy(dx: -tolerance, dy: -tolerance).contains(frame))
        #expect(close(frame.height, box.height) || close(frame.width, box.width))
        #expect(close(frame.midX, box.midX) && close(frame.midY, box.midY))
        #expect(close(frame.width / frame.height, page.width / page.height))
    }

    @Test func landscapePageGetsALandscapeSheet() {
        let wide = CGSize(width: 2970, height: 2100)
        let sheet = PrintLayout.sheets(for: [wide], kind: .gcn)[0]
        #expect(sheet.size.width > sheet.size.height)
    }

    @Test func cardShapeFollowsTheKindGuessTolerance() {
        #expect(PrintLayout.isCard(CGSize(width: 1000, height: 640)))   // 1,5625
        #expect(!PrintLayout.isCard(CGSize(width: 1000, height: 750)))  // 4:3, ảnh giữ cả khung
        #expect(!PrintLayout.isCard(CGSize(width: 2100, height: 2970))) // A4
        #expect(!PrintLayout.isCard(.zero))
    }
}

/// PDF in thật: ảnh nằm đúng chỗ dàn, đúng thứ tự, lỗi trang chỉ đúng tài liệu và trang.
@Suite struct PrintComposerTests {
    private static func jpeg(width: Int, height: Int, gray: CGFloat) throws -> URL {
        let space = CGColorSpace(name: CGColorSpace.sRGB)!
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            throw CocoaError(.fileWriteUnknown)
        }
        ctx.setFillColor(CGColor(srgbRed: gray, green: gray, blue: gray, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        guard let image = ctx.makeImage() else { throw CocoaError(.fileWriteUnknown) }
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("PrintSheets-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = dir.appendingPathComponent("page.jpg")
        guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else {
            throw CocoaError(.fileWriteUnknown)
        }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        guard CGImageDestinationFinalize(dest) else { throw CocoaError(.fileWriteUnknown) }
        return url
    }

    /// Độ sáng trung bình (0–1) của vùng `rect` (toạ độ PDF) khi vẽ trang ở 1 điểm ảnh mỗi point.
    private static func brightness(of page: CGPDFPage, in rect: CGRect) -> Double {
        let box = page.getBoxRect(.mediaBox)
        let width = Int(box.width.rounded()), height = Int(box.height.rounded())
        let gray = CGColorSpaceCreateDeviceGray()
        let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width, space: gray,
                            bitmapInfo: CGImageAlphaInfo.none.rawValue)!
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.drawPDFPage(page)
        let data = ctx.data!.assumingMemoryBound(to: UInt8.self)
        let inner = rect.insetBy(dx: 3, dy: 3)
        var sum = 0.0, count = 0.0
        for y in Int(inner.minY)..<Int(inner.maxY) {
            for x in Int(inner.minX)..<Int(inner.maxX) {
                // Hàng 0 của bộ nhớ là mép trên của trang.
                sum += Double(data[(height - 1 - y) * width + x]); count += 1
            }
        }
        return sum / max(count, 1) / 255
    }

    @Test func gcnThenCardSidesLandWhereTheLayoutSays() throws {
        let cover = try Self.jpeg(width: 1000, height: 1414, gray: 0.5)
        let front = try Self.jpeg(width: 856, height: 540, gray: 0.1)
        let back = try Self.jpeg(width: 856, height: 540, gray: 0.6)
        let data = try PrintComposer.data([
            .init(kind: .gcn, sources: [.page(url: cover, rotation: 0)]),
            .init(kind: .gt, sources: [.page(url: front, rotation: 0), .page(url: back, rotation: 0)]),
        ])
        let pdf = try #require(CGPDFDocument(CGDataProvider(data: data as CFData)!))
        #expect(pdf.numberOfPages == 2)
        let gcn = try #require(pdf.page(at: 1)), gt = try #require(pdf.page(at: 2))
        #expect(gcn.getBoxRect(.mediaBox).size == PrintLayout.a4)
        #expect(gt.getBoxRect(.mediaBox).size == PrintLayout.a4)

        let layout = PrintLayout.sheets(for: [CGSize(width: 856, height: 540), CGSize(width: 856, height: 540)], kind: .gt)[0]
        let top = layout.placements[0].frame, bottom = layout.placements[1].frame
        // Mặt trước (tối) ở trên, mặt sau (sáng hơn) ở dưới, ngoài thẻ là giấy trắng.
        #expect(Self.brightness(of: gt, in: top) < 0.2)
        let lower = Self.brightness(of: gt, in: bottom)
        #expect(lower > 0.5 && lower < 0.7)
        #expect(Self.brightness(of: gt, in: CGRect(x: 40, y: 40, width: 120, height: 120)) > 0.98)
        let between = CGRect(x: top.minX, y: bottom.maxY + 4, width: top.width, height: top.minY - bottom.maxY - 8)
        #expect(Self.brightness(of: gt, in: between) > 0.98)
        // Trang GCN phủ gần hết tờ trong lề.
        let gcnFrame = PrintLayout.sheets(for: [CGSize(width: 1000, height: 1414)], kind: .gcn)[0].placements[0].frame
        let shade = Self.brightness(of: gcn, in: gcnFrame)
        #expect(shade > 0.4 && shade < 0.6)
    }

    /// Xoay 90° trước khi dàn: thẻ chụp dọc rồi xoay lại vẫn in ngang cỡ thật.
    @Test func rotationIsAppliedBeforeLayout() throws {
        let upright = try Self.jpeg(width: 540, height: 856, gray: 0.1)
        let data = try PrintComposer.data([.init(kind: .gt, sources: [.page(url: upright, rotation: 90)])])
        let pdf = try #require(CGPDFDocument(CGDataProvider(data: data as CFData)!))
        let page = try #require(pdf.page(at: 1))
        let frame = PrintLayout.sheets(for: [CGSize(width: 856, height: 540)], kind: .gt)[0].placements[0].frame
        #expect(Self.brightness(of: page, in: frame) < 0.2)
    }

    @Test func unreadablePageNamesItsDocumentAndPage() throws {
        let good = try Self.jpeg(width: 856, height: 540, gray: 0.3)
        let broken = good.deletingLastPathComponent().appendingPathComponent("broken.jpg")
        try Data([0xff, 0xd8, 0xff, 0x00, 0x12]).write(to: broken)
        #expect(throws: PrintComposer.UnreadablePage(document: 1, page: 2)) {
            try PrintComposer.data([
                .init(kind: .gcn, sources: []),
                .init(kind: .gt, sources: [.page(url: good, rotation: 0), .page(url: broken, rotation: 0)]),
            ])
        }
    }

    @Test func nothingToPrintIsAnError() {
        #expect(throws: SmartDocError.self) { try PrintComposer.data([.init(kind: .gt, sources: [])]) }
    }

    /// Trang vừa khít ảnh: đúng tỷ lệ ảnh, cạnh dài bằng A4, ảnh phủ cả trang.
    @Test func tightPagesMatchTheImage() throws {
        let image = try Self.jpeg(width: 900, height: 600, gray: 0.2)
        let url = image.deletingLastPathComponent().appendingPathComponent("tight.pdf")
        try PDFComposer.write([.page(url: image, rotation: 0)], to: url, unreadablePage: { _ in SmartDocError.invalidImage },
                              layout: PDFComposer.tight(contentSize:))
        let page = try #require(CGPDFDocument(url as CFURL)?.page(at: 1))
        let box = page.getBoxRect(.mediaBox)
        #expect(abs(box.width - PDFComposer.a4Long) < 0.01)
        #expect(abs(box.width / box.height - 1.5) < 0.001)
        #expect(Self.brightness(of: page, in: box) < 0.3)
    }

    /// Bản xuất giữ nguyên: A4 có lề 3 mm như trước.
    @Test func exportLayoutIsUnchanged() throws {
        let image = try Self.jpeg(width: 900, height: 600, gray: 0.2)
        let url = image.deletingLastPathComponent().appendingPathComponent("export.pdf")
        try PDFComposer.write([.page(url: image, rotation: 0)], to: url)
        let page = try #require(CGPDFDocument(url as CFURL)?.page(at: 1))
        #expect(page.getBoxRect(.mediaBox).size == CGSize(width: PDFComposer.a4Long, height: PDFComposer.a4Short))
    }
}
