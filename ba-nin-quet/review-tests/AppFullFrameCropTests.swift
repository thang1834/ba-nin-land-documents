import AppKit
import CoreText
import ImageIO
import Testing
import UniformTypeIdentifiers
import Vision
@testable import SmartDocCore

/// Run in AppModelReview, one suite per process. Ảnh giả, không iPhone.
///
/// Trang kín khung không có nền bàn để so, nên ô màu hay ảnh chân dung bên trong từng bị coi là tờ giấy:
/// app cắt vào ô đó và mất hết chữ bên ngoài mà không báo. Ảnh chụp từ pasteboard, Camera trên bàn và
/// file thêm bằng tay dùng chung `DocumentCrop.analyze`.
private let width = 3000, height = 1900
private let frame = CGRect(x: 0, y: 0, width: width, height: height)

private func canvas(_ gray: CGFloat) -> CGContext {
    let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.setFillColor(gray: gray, alpha: 1)
    c.fill(frame)
    return c
}

private func write(_ text: String, at point: CGPoint, size: CGFloat = 86, ink: CGFloat = 0.08, in c: CGContext) {
    let attrs = [kCTFontAttributeName: CTFontCreateWithName("Helvetica-Bold" as CFString, size, nil),
                 kCTForegroundColorAttributeName: CGColor(gray: ink, alpha: 1)] as CFDictionary
    c.textPosition = point
    CTLineDraw(CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, text as CFString, attrs)!), c)
}

private func lineWidth(_ text: String, size: CGFloat = 86) -> CGFloat {
    let attrs = [kCTFontAttributeName: CTFontCreateWithName("Helvetica-Bold" as CFString, size, nil)] as CFDictionary
    return CTLineGetBoundsWithOptions(CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, text as CFString, attrs)!), []).width
}

private func jpeg(_ c: CGContext) -> Data {
    let out = NSMutableData()
    let d = CGImageDestinationCreateWithData(out, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(d, c.makeImage()!, [kCGImageDestinationLossyCompressionQuality: 0.95] as CFDictionary)
    CGImageDestinationFinalize(d)
    return out as Data
}

private func panelRect(_ panel: CGFloat) -> CGRect {
    let side = panel.squareRoot()
    return CGRect(x: 150, y: (CGFloat(height) - CGFloat(height) * side) / 2, width: CGFloat(width) * side, height: CGFloat(height) * side)
}

/// Thẻ kín khung: ô `panel` phần diện tích bên trái, bốn dòng chữ bên phải.
private func card(panel: CGFloat, gray: CGFloat) -> Data {
    let c = canvas(0.96)
    c.setFillColor(gray: gray, alpha: 1)
    c.fill(panelRect(panel))
    var y = CGFloat(height) - 240
    for text in ["CAN CUOC CONG DAN", "So 012345678901", "Ho va ten NGUOI KIEM THU", "Ngay sinh 01 01 1990"] {
        write(text, at: CGPoint(x: 1560, y: y), in: c)
        y -= 150
    }
    return jpeg(c)
}

/// Trang kín khung chỉ có một dòng chữ, vắt qua mép phải của ô, tâm dòng nằm trong ô.
private func straddling() -> Data {
    let c = canvas(0.96)
    let panel = panelRect(0.2)
    c.setFillColor(gray: 0.82, alpha: 1)
    c.fill(panel)
    let text = "So phieu 012345 ngay 01 thang 01"
    write(text, at: CGPoint(x: panel.maxX - lineWidth(text) * 0.7, y: panel.midY), in: c)
    return jpeg(c)
}

/// Bốn mép của tờ giấy. Mỗi mép có một dấu màu riêng, nằm sát mép hơn dòng chữ, nên lẹm vào giấy là mất dấu trước.
private enum Edge: CaseIterable {
    case top, bottom, left, right

    static let mark: CGFloat = 44
    private static let reach: CGFloat = 40

    var color: (r: Int, g: Int, b: Int) {
        switch self {
        case .top: return (230, 26, 26)
        case .bottom: return (26, 166, 51)
        case .left: return (26, 51, 217)
        case .right: return (204, 26, 191)
        }
    }

    func center(on sheet: CGRect) -> CGPoint {
        switch self {
        case .top: return CGPoint(x: sheet.midX, y: sheet.maxY - Self.reach)
        case .bottom: return CGPoint(x: sheet.midX, y: sheet.minY + Self.reach)
        case .left: return CGPoint(x: sheet.minX + Self.reach, y: sheet.midY)
        case .right: return CGPoint(x: sheet.maxX - Self.reach, y: sheet.midY)
        }
    }

    /// Điểm `x`, `y` tính theo phần của ảnh, gốc trên trái, có nằm trong dải sát mép này không.
    func holds(x: Double, y: Double, band: Double) -> Bool {
        switch self {
        case .top: return y < band
        case .bottom: return y > 1 - band
        case .left: return x < band
        case .right: return x > 1 - band
        }
    }
}

/// Dấu màu tìm được trên ảnh: số điểm và tâm, tính theo phần của ảnh, gốc trên trái.
private func marks(in data: Data) throws -> [Edge: (count: Int, x: Double, y: Double)] {
    let image = try #require(ImageTools.decode(data, maxEdge: 4000))
    let w = image.width, h = image.height
    var px = [UInt8](repeating: 0, count: w * h * 4)
    let c = try #require(CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                   space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
    c.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
    var sums: [Edge: (count: Int, x: Int, y: Int)] = [:]
    for y in stride(from: 0, to: h, by: 2) {
        for x in stride(from: 0, to: w, by: 2) {
            let i = (y * w + x) * 4
            let r = Int(px[i]), g = Int(px[i + 1]), b = Int(px[i + 2])
            for edge in Edge.allCases where abs(r - edge.color.r) + abs(g - edge.color.g) + abs(b - edge.color.b) < 90 {
                let old = sums[edge] ?? (0, 0, 0)
                sums[edge] = (old.count + 1, old.x + x, old.y + y)
            }
        }
    }
    return sums.mapValues { (count: $0.count * 4, x: Double($0.x) / Double($0.count) / Double(w), y: Double($0.y) / Double($0.count) / Double(h)) }
}

/// Khung các dòng chữ, chỉ xét vị trí, không phụ thuộc Vision đọc ra ký tự nào. Gốc trên trái.
private func textCenters(in data: Data) throws -> [(x: Double, y: Double)] {
    let image = try #require(ImageTools.decode(data, maxEdge: 4000))
    let request = VNDetectTextRectanglesRequest()
    try VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
    return (request.results ?? []).map { (x: Double($0.boundingBox.midX), y: 1 - Double($0.boundingBox.midY)) }
}

/// Tờ giấy trên bàn tối, nghiêng `tilt` độ, chữ và dấu màu sát cả bốn mép. `label` thêm một nhãn chữ trên mặt bàn.
private func desk(tilt: CGFloat, paper: CGSize = CGSize(width: 2300, height: 1500), label: Bool = false) -> Data {
    let c = canvas(0.14)
    if label { write("NHAN DAN BAN", at: CGPoint(x: 90, y: 40), size: 60, ink: 0.9, in: c) }
    c.translateBy(x: CGFloat(width) / 2, y: CGFloat(height) / 2)
    c.rotate(by: tilt * .pi / 180)
    let sheet = CGRect(x: -paper.width / 2, y: -paper.height / 2, width: paper.width, height: paper.height)
    c.setFillColor(gray: 0.96, alpha: 1)
    c.fill(sheet)
    c.setFillColor(gray: 0.3, alpha: 1)
    c.fill(CGRect(x: sheet.minX + sheet.width * 0.08, y: sheet.midY - 180, width: 300, height: 360))
    let inset = paper.height * 0.05, size = paper.height * 0.05
    write("MEPTREN", at: CGPoint(x: sheet.midX - 200, y: sheet.maxY - inset - size), size: size, in: c)
    write("MEPDUOI", at: CGPoint(x: sheet.midX - 200, y: sheet.minY + inset), size: size, in: c)
    write("MEPTRAI", at: CGPoint(x: sheet.minX + inset, y: sheet.maxY - inset * 3 - size), size: size, in: c)
    let right = "MEPPHAI"
    write(right, at: CGPoint(x: sheet.maxX - inset - lineWidth(right, size: size), y: sheet.minY + inset * 3), size: size, in: c)
    for edge in Edge.allCases {
        let point = edge.center(on: sheet), half = Edge.mark / 2
        c.setFillColor(red: CGFloat(edge.color.r) / 255, green: CGFloat(edge.color.g) / 255, blue: CGFloat(edge.color.b) / 255, alpha: 1)
        c.fill(CGRect(x: point.x - half, y: point.y - half, width: Edge.mark, height: Edge.mark))
    }
    return jpeg(c)
}

private func share(_ page: PagePayload) -> Double { Double(page.width * page.height) / Double(width * height) }

private func paste(_ data: Data) throws -> PagePayload {
    let board = NSPasteboard(name: NSPasteboard.Name("crop-\(UUID().uuidString)"))
    defer { board.releaseGlobally() }
    board.clearContents()
    let item = NSPasteboardItem()
    item.setData(data, forType: NSPasteboard.PasteboardType(UTType.jpeg.identifier))
    board.writeObjects([item])
    return try #require(try ScanImport.payloads(from: board).first)
}

@Suite(.serialized) struct AppFullFrameCropTests {
    private static let square = CropQuad(topLeft: CGPoint(x: 0.2, y: 0.8), topRight: CGPoint(x: 0.8, y: 0.8),
                                         bottomRight: CGPoint(x: 0.8, y: 0.2), bottomLeft: CGPoint(x: 0.2, y: 0.2))

    private static func line(from left: CGFloat, to right: CGFloat, y: CGFloat = 0.5) -> [CGPoint] {
        [CGPoint(x: left, y: y + 0.01), CGPoint(x: right, y: y + 0.01), CGPoint(x: right, y: y - 0.01), CGPoint(x: left, y: y - 0.01)]
    }

    @Test(arguments: [(CGFloat(0.12), CGFloat(0.25)), (0.2, 0.25), (0.2, 0.82), (0.45, 0.82)])
    func aPageFillingTheFrameIsNotCutToAPanelInsideIt(panel: CGFloat, gray: CGFloat) throws {
        let page = try paste(card(panel: panel, gray: gray))
        #expect(share(page) > 0.95, "Ô \(panel) nền \(gray): chỉ còn \(share(page)) khung")
        guard case .keptWhole = page.crop else {
            Issue.record("Ô \(panel) nền \(gray): vẫn bị cắt")
            return
        }
    }

    @Test func theSameHoldsForFilesAddedByHand() throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".jpg")
        try card(panel: 0.2, gray: 0.25).write(to: url)
        defer { try? FileManager.default.removeItem(at: url) }
        let page = try #require(try ScanImport.payloads(fromFile: url).first)
        #expect(share(page) > 0.95)
    }

    @Test func aLineStraddlingThePanelEdgeKeepsTheWholePage() throws {
        let page = try paste(straddling())
        #expect(share(page) > 0.95, "Dòng vắt qua mép mà vẫn cắt, còn \(share(page)) khung")
    }

    @Test func aLineCrossingTheEdgeBlocksTheCropEvenWithItsCenterInside() {
        #expect(DocumentCrop.textLeaves(Self.square) { [Self.line(from: 0.5, to: 0.9)] })
        #expect(DocumentCrop.textLeaves(Self.square) { [Self.line(from: 0.1, to: 0.7)] }, "Tâm dòng 0,4 nằm trong tứ giác")
    }

    @Test func linesFullyInsideAllowTheCrop() {
        #expect(!DocumentCrop.textLeaves(Self.square) { [Self.line(from: 0.3, to: 0.7), Self.line(from: 0.25, to: 0.75, y: 0.3)] })
        #expect(!DocumentCrop.textLeaves(Self.square) { [] }, "Trang không có chữ thì không có gì để mất")
    }

    @Test func aFailedTextCheckKeepsTheWholePage() {
        struct Failed: Error {}
        #expect(DocumentCrop.textLeaves(Self.square) { throw Failed() })
    }

    /// Dải bàn mỏng đi nhánh `ScanPaperEdges`, dải bàn dày hoặc nghiêng nhiều đi nhánh Vision, nơi có phần kiểm chữ.
    /// Ghi rõ nhánh để phần kiểm chữ chắc chắn được chạy, không chỉ nhánh kia.
    @Test(arguments: [(CGFloat(0), CGFloat(2300), true), (2, 2300, true), (-3, 2300, true), (6, 2300, false),
                      (0, 1800, false), (2, 1800, false), (-3, 1800, false), (6, 1800, false)])
    func paperOnADeskIsStillCutAndKeepsAllFourEdges(tilt: CGFloat, paperWidth: CGFloat, thinBand: Bool) throws {
        let note = "Nghiêng \(tilt), giấy \(paperWidth)"
        let paper = CGSize(width: paperWidth, height: (paperWidth * 0.652).rounded())
        let data = desk(tilt: tilt, paper: paper)
        let image = try #require(ImageTools.decode(data, maxEdge: 8192))
        #expect((ScanPaperEdges.outline(in: image) != nil) == thinBand, "\(note): đi sai nhánh")
        let page = try paste(data)
        #expect(page.crop == .cropped, "\(note)")
        let expected = Double(paper.width * paper.height) / Double(width * height)
        #expect(abs(share(page) - expected) < 0.08, "\(note): còn \(share(page)), giấy chiếm \(expected)")
        let found = try marks(in: page.data)
        let lines = try textCenters(in: page.data)
        let whole = Int(Edge.mark * Edge.mark)
        for edge in Edge.allCases {
            let mark = try #require(found[edge], "\(note): mất dấu mép \(edge)")
            #expect(mark.count > whole * 7 / 10, "\(note): dấu mép \(edge) còn \(mark.count)/\(whole) điểm")
            #expect(edge.holds(x: mark.x, y: mark.y, band: 0.1), "\(note): dấu mép \(edge) nằm ở \(mark.x), \(mark.y)")
            #expect(lines.contains { edge.holds(x: $0.x, y: $0.y, band: 0.3) }, "\(note): không còn dòng chữ phía \(edge)")
        }
    }

    @Test func aSmallCardOnADeskIsStillCut() throws {
        let page = try paste(desk(tilt: 2, paper: CGSize(width: 1200, height: 760)))
        #expect(page.crop == .cropped)
        #expect(share(page) < 0.3)
    }

    /// Chữ trên mặt bàn nằm ngoài giấy: giữ cả khung, và Cắt lại vẫn bắt đầu từ đúng tờ giấy.
    @Test func textOutsideThePaperKeepsTheFrameAndSuggestsThePaper() throws {
        let image = try #require(ImageTools.decode(desk(tilt: 0, label: true), maxEdge: 8192))
        let analysis = DocumentCrop.analyze(image)
        #expect(analysis.quad == nil)
        #expect(analysis.reason == .ambiguous)
        let suggestion = try #require(analysis.suggestion)
        #expect(abs(suggestion.area - Double(2300 * 1500) / Double(width * height)) < 0.08)
    }
}
