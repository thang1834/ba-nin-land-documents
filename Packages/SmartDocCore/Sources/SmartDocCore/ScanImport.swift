#if canImport(AppKit)
import AppKit
#endif
import Foundation
import ImageIO
import PDFKit
import UniformTypeIdentifiers

/// Đổi dữ liệu nhận từ iPhone thành các trang.
///
/// Scan Documents trả PDF nhiều trang. PDF phải được đọc trực tiếp: đi qua `NSImage` chỉ còn một trang.
public enum ScanImport {
    private static let jpegQuality: CGFloat = 0.88
    /// Trang nhỏ (thẻ qua Desk View chỉ còn 0,2 MP) lưu nét hơn: mỗi điểm ảnh đều quý, file vẫn nhỏ.
    /// CamScanner cho Mac lưu khung chụp ở mức 1,0; với trang lớn 0,88 đã đủ và giữ file gọn.
    static let smallPageJpegQuality: CGFloat = 0.95
    static let smallPagePixels = 1_000_000

    static func jpegQuality(for image: CGImage) -> CGFloat {
        image.width * image.height < smallPagePixels ? smallPageJpegQuality : jpegQuality
    }

    // Thumbnail decoding can silently fill missing JPEG scanlines with grey.
    static func checkJPEG(_ source: CGImageSource, bytes: Data) throws {
        guard CGImageSourceGetType(source) as String? == UTType.jpeg.identifier else { return }
        switch ImageEndMarker.jpeg(bytes) {
        case .incomplete: throw SmartDocError.incompleteJPEG
        case .malformed: throw SmartDocError.invalidImage
        case .complete: break
        }
        let options = [kCGImageSourceSubsampleFactor: 8, kCGImageSourceShouldCacheImmediately: true] as CFDictionary
        let sample = CGImageSourceCreateImageAtIndex(source, 0, options)
        let status = CGImageSourceGetStatusAtIndex(source, 0)
        if status == .statusUnexpectedEOF || status == .statusIncomplete || status == .statusReadingHeader {
            throw SmartDocError.incompleteJPEG
        }
        guard sample != nil, status == .statusComplete else { throw SmartDocError.invalidImage }
    }

    private static func imageSource(_ data: Data) throws -> CGImageSource {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0 else {
            if !data.isEmpty && (data.starts(with: ImageEndMarker.pngHeader) || ImageEndMarker.pngHeader.starts(with: data)) { throw SmartDocError.incompletePNG }
            if data == Data([0xff]) || data.starts(with: [0xff, 0xd8]) { throw SmartDocError.incompleteJPEG }
            throw SmartDocError.invalidImage
        }
        try checkJPEG(source, bytes: data)
        if CGImageSourceGetType(source) as String? == UTType.png.identifier {
            switch ImageEndMarker.png(data) {
            case .complete: break
            case .incomplete: throw SmartDocError.incompletePNG
            case .malformed: throw SmartDocError.invalidImage
            }
        }
        return source
    }

    /// Tách PDF thành từng trang, giữ nguyên dữ liệu ảnh, đúng thứ tự.
    public static func payloads(fromPDF data: Data) throws -> [PagePayload] {
        guard let document = PDFDocument(data: data) else { throw SmartDocError.noScanData }
        guard !document.isLocked else { throw SmartDocError.lockedPDF }
        guard document.pageCount > 0 else { throw SmartDocError.noScanData }
        var result: [PagePayload] = []
        for index in 0..<document.pageCount {
            guard let page = document.page(at: index), let copy = page.copy() as? PDFPage else {
                throw SmartDocError.noScanData
            }
            let single = PDFDocument()
            single.insert(copy, at: 0)
            guard let bytes = single.dataRepresentation() else { throw SmartDocError.noScanData }
            let box = page.bounds(for: .mediaBox)
            var width = Int(box.width), height = Int(box.height)
            if let cg = page.pageRef {
                let mp = BatchValidator.largestImage(cg)
                if mp > 0 {
                    // Lưu số pixel thật theo tỷ lệ trang để cảnh báo chất lượng đúng.
                    let ratio = box.width / max(box.height, 1)
                    let h = (mp * 1_000_000 / Double(ratio)).squareRoot()
                    height = Int(h)
                    width = Int(h * Double(ratio))
                }
            }
            result.append(PagePayload(data: bytes, fileExtension: "pdf", width: max(width, 1), height: max(height, 1)))
        }
        return result
    }

    private static func jpegData(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: jpegQuality(for: image)] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? data as Data : nil
    }

    /// Ảnh đơn (Take Photo, kéo thả, Camera trên bàn). Ảnh chụp có nền được cắt và nắn; không chắc thì giữ toàn ảnh.
    /// `rotation` tính theo chiều kim đồng hồ, áp dụng trước khi cắt để đọc seri thấy đúng chiều.
    /// Khi đã cắt, ảnh toàn khung đi kèm để hoàn tác được.
    /// `zoom` > 1 chỉ giữ vùng giữa khung theo `DeskZoom.region`, đúng vùng người dùng thấy trên preview;
    /// ảnh gốc giữ lại để cắt lại cũng là vùng đó.
    /// `pixelAspect` là độ giãn ngang của điểm ảnh trên ảnh nguồn trước khi xoay (rộng/cao của một điểm ảnh, 1 là vuông),
    /// cho nguồn đã biết là méo đều; chỉ dùng để tính khổ trang sau khi nắn. App chưa truyền giá trị nào khác 1, xem ghi
    /// chú ở `payload(from:crop:rotation:optical:pixelAspect:frameLongEdge:)`.
    public static func payload(fromImage data: Data, crop: Bool = true, rotation: Int = 0, zoom: CGFloat = 1,
                               center: CGPoint = CGPoint(x: 0.5, y: 0.5), pixelAspect: CGFloat = 1) throws -> PagePayload {
        let source = try imageSource(data)
        guard let decoded = ImageTools.decode(source, index: 0, maxEdge: 8192) else { throw SmartDocError.invalidImage }
        let region = DeskZoom.region(width: decoded.width, height: decoded.height, zoom: zoom, center: center)
        let whole = Int(region.width) >= decoded.width && Int(region.height) >= decoded.height
        guard let framed = whole ? decoded : decoded.cropping(to: region) else { throw SmartDocError.invalidImage }
        // Tâm quang học là tâm khung máy đầy đủ; trên vùng zoom lệch tâm nó nằm lệch, có khi ở ngoài vùng.
        let optical = whole ? CGPoint(x: 0.5, y: 0.5)
            : CGPoint(x: (CGFloat(decoded.width) / 2 - region.minX) / region.width, y: (CGFloat(decoded.height) / 2 - region.minY) / region.height)
        return try payload(from: framed, crop: crop, rotation: rotation, optical: optical, pixelAspect: pixelAspect,
                           frameLongEdge: CGFloat(max(decoded.width, decoded.height)))
    }

    // Ghi chú 10/11/2026 về `pixelAspect`: trên 62 khung 1920×1440 (hai tờ A4 và 60 trang sổ, iPhone16,2 trên giá), tờ giấy
    // đặt ngang vẫn rộng hơn thật 3,5–4,8 % sau khi nắn phối cảnh, kể cả khi bốn cạnh gần như không chụm. Các khung đó đến
    // từ camera chính của iPhone qua Continuity, không phải Desk View (nhật ký ghi "tu camera thuong" cho mọi ảnh
    // 09–10/11), và số đo trên thẻ đặt đứng với thẻ đặt nằm không khớp một hệ số chung. Chưa rõ nguyên nhân nên app chưa
    // truyền hệ số nào; tham số có sẵn để nối khi đã hiệu chuẩn được theo từng camera.

    /// `optical` là tâm quang học trên `decoded`, tọa độ 0...1 gốc trên trái, trước khi xoay. `frameLongEdge` là cạnh dài
    /// của khung máy đầy đủ khi `decoded` chỉ là một vùng zoom của nó.
    private static func payload(from decoded: CGImage, crop: Bool, rotation: Int, optical: CGPoint = CGPoint(x: 0.5, y: 0.5),
                                pixelAspect: CGFloat = 1, frameLongEdge: CGFloat? = nil) throws -> PagePayload {
        guard let turned = ImageTools.rotated(decoded, degrees: rotation) else { throw SmartDocError.invalidImage }
        guard crop else { return try whole(turned, reason: .off) }
        let analysis = DocumentCrop.analyze(turned)
        guard let quad = analysis.quad else { return try whole(turned, reason: analysis.reason ?? .noEdges) }
        // Giấy không phải một tứ giác (mép rách, hai trang lệch nhau, góc thẻ bo tròn): tô trắng phần nền còn sót trong tứ
        // giác và thu tứ giác sát giấy. Ảnh gốc lưu kèm vẫn là ảnh chưa tô, để Cắt lại và Về ảnh gốc làm việc như cũ.
        let paper = analysis.contour == nil ? PaperMatte.prepared(turned, quad: quad) : (image: turned, quad: quad)
        let seen = DeskZoom.rotated(optical, clockwise: rotation)
        // Xoay một phần tư vòng thì chiều giãn của điểm ảnh đổi từ ngang sang dọc.
        let sideways = ((rotation % 180) + 180) % 180 == 90
        let principal = CGPoint(x: seen.x, y: 1 - seen.y)
        let aspect = sideways && pixelAspect > 0 ? 1 / pixelAspect : pixelAspect
        // Nắn theo mép giấy thật thay vì theo bốn góc, để dải nền dọc mép thẳng hay cong nhẹ bị bỏ hẳn chứ không chỉ tô trắng:
        // mép dò trên ảnh chưa tô (nơi giấy gặp nền thật), điểm ảnh lấy từ ảnh đã tô, khổ trang như nhánh nắn bốn góc.
        // Thiếu bằng chứng ở mép thì nắn bốn góc như trước. Đường viền của bản quét gần kín khung đã có cách che riêng.
        // Khổ trang tính theo tứ giác đã thu sát giấy: `paper.image` cùng số pixel với `turned`.
        let flat = analysis.contour == nil
            ? PaperFlattener.flatten(turned, quad: paper.quad,
                                     pageSize: RectifiedSize.size(of: paper.quad, width: CGFloat(turned.width), height: CGFloat(turned.height),
                                                                  principal: principal, pixelAspect: aspect, frameLongEdge: frameLongEdge),
                                     pixels: paper.image)
            : nil
        guard let cut = flat ?? DocumentCrop.apply(paper.quad, to: paper.image, contour: analysis.contour,
                                                   principal: principal, pixelAspect: aspect, frameLongEdge: frameLongEdge),
              let jpeg = jpegData(cut), let original = jpegData(turned) else { return try whole(turned, reason: .noEdges) }
        return PagePayload(jpeg: jpeg, width: cut.width, height: cut.height, original: original, crop: .cropped)
    }

    /// Cạnh dài khi dựng trang PDF của Scan Documents ra ảnh để cắt thẻ: theo số điểm ảnh của ảnh nhúng, trong khoảng này.
    static let cardRenderEdge: ClosedRange<CGFloat> = 1000...4096

    /// Trang PDF của Scan Documents (iPhone qua Continuity hay thư mục nhận) đi vào ô mặt thẻ của hồ sơ đơn: thành ảnh thẻ
    /// như ảnh chụp gửi qua mã QR. Scan Documents không nhận ra tấm thẻ nhỏ thì trả cả khung máy, thẻ nằm lọt giữa nền bàn;
    /// trang đó được dựng ra ảnh ở độ phân giải của ảnh nhúng rồi cắt, nắn như `payload(fromImage:)`, ảnh toàn khung đi kèm
    /// để Cắt lại. Trang đã đúng tỷ lệ thẻ (Scan Documents đã cắt sát thẻ) chỉ đổi sang ảnh, không cắt lần nữa: dò mép trong
    /// một tấm thẻ dễ bắt nhầm khung ảnh chân dung. Trang không phải PDF, PDF có chữ thật, nét vẽ hay ghi chú, tờ in cả hai
    /// mặt thẻ của ba-nin (cắt là mất một mặt), hay khung không tìm được thẻ thì giữ nguyên trang. Đồng bộ và nặng (dò mép
    /// bằng Vision): gọi ở hàng đợi nền.
    public static func cardPhoto(from page: PagePayload) -> PagePayload {
        guard page.fileExtension == "pdf", case .allowed = PDFContentInspector.inspect(data: page.data),
              let provider = CGDataProvider(data: page.data as CFData),
              let pdf = CGPDFDocument(provider)?.page(at: 1),
              (LandFormImportCards.placedCards(on: pdf)?.count ?? 0) < 2 else { return page }
        let edge = min(max(CGFloat(max(page.width, page.height)), cardRenderEdge.lowerBound), cardRenderEdge.upperBound)
        guard let image = ImageTools.render(page: pdf, maxEdge: edge), image.width > 0, image.height > 0 else { return page }
        let aspect = Double(max(image.width, image.height)) / Double(min(image.width, image.height))
        if DocumentKindGuess.cardAspect.contains(aspect) {
            guard let jpeg = jpegData(image) else { return page }
            // Đã là tấm thẻ: lưu kèm chính nó làm ảnh gốc để tính là đã cắt, và Cắt lại vẫn có ảnh để làm.
            return PagePayload(jpeg: jpeg, width: image.width, height: image.height, original: jpeg, crop: .cropped)
        }
        guard let cut = try? payload(from: image, crop: true, rotation: 0), cut.crop == .cropped else { return page }
        return cut
    }

    private static func whole(_ image: CGImage, reason: CropKeepReason) throws -> PagePayload {
        guard let jpeg = jpegData(image) else { throw SmartDocError.invalidImage }
        return PagePayload(jpeg: jpeg, width: image.width, height: image.height, crop: .keptWhole(reason))
    }

    /// Cắt lại một trang đã lưu. `base` là ảnh toàn khung của trang, không tính độ xoay hiển thị.
    public static func recropped(base url: URL, quad: CropQuad) throws -> PagePayload {
        guard let data = try? Data(contentsOf: url), let image = ImageTools.decode(data, maxEdge: 8192),
              let cut = DocumentCrop.apply(quad, to: image), let jpeg = jpegData(cut)
        else { throw SmartDocError.invalidImage }
        return PagePayload(jpeg: jpeg, width: cut.width, height: cut.height, crop: .cropped)
    }

    /// `waitingForFinderCopy` dành cho thư mục nhận, nơi file có thể chưa ghi xong. Người dùng chọn file thì giữ lỗi như cũ.
    public static func payloads(fromFile url: URL, waitingForFinderCopy: Bool = false) throws -> [PagePayload] {
        let data = try Data(contentsOf: url)
        if url.pathExtension.lowercased() == "pdf" {
            do {
                let pages = try payloads(fromPDF: data)
                if waitingForFinderCopy && endsInsideNewRevision(data) { throw SmartDocError.incompletePDF }
                return pages
            } catch SmartDocError.noScanData where waitingForFinderCopy && appearsToBeAnIncompletePDF(data) {
                throw SmartDocError.incompletePDF
            }
        }
        let source = try imageSource(data)
        // TIFF có thể chứa cả bộ trang quét. Các định dạng ảnh khác vẫn dùng ảnh đầu như khi chụp.
        let count = CGImageSourceGetType(source) as String? == UTType.tiff.identifier ? CGImageSourceGetCount(source) : 1
        return try (0..<count).map { index in
            guard let image = ImageTools.decode(source, index: index, maxEdge: 8192) else { throw SmartDocError.invalidImage }
            return try payload(from: image, crop: true, rotation: 0)
        }
    }

    /// File đang ghi chưa tới `%%EOF`, hoặc sau `%%EOF` còn dữ liệu của phần ghi tiếp theo.
    /// PDFKit vẫn mở được file thiếu vài byte cuối, nên không thay được cho việc đọc thử.
    static func appearsToBeAnIncompletePDF(_ bytes: Data) -> Bool {
        let header = Data("%PDF-".utf8)
        guard bytes.starts(with: header) || header.starts(with: bytes) else { return false }
        guard let end = bytes.range(of: pdfEnd, options: .backwards) else { return true }
        return !bytes[end.upperBound...].allSatisfy(pdfBlank.contains)
    }

    /// PDF ghi nối tiếp còn dở vẫn đọc được bản trước, thiếu các trang của bản sau, nên đọc được chưa có nghĩa là đã xong.
    /// Sau `%%EOF` cuối, bản sửa mới mở đầu bằng `số số obj` hoặc `xref`, kể cả khi mới ghi được một phần các từ đó.
    /// Dòng chú thích `%` có thể nằm xen giữa như khoảng trống nên được bỏ qua.
    /// Dữ liệu lạ khác sau `%%EOF`, hay chỉ có chú thích, không phải bản sửa nên vẫn được nhận như trước.
    private static func endsInsideNewRevision(_ bytes: Data) -> Bool {
        guard let end = bytes.range(of: pdfEnd, options: .backwards) else { return false }
        var rest = bytes[end.upperBound...]
        var words: [String] = []
        while words.count < 3 {
            rest = rest.drop(while: pdfBlank.contains)
            guard let next = rest.first else { break }
            if next == UInt8(ascii: "%") {
                rest = rest.drop { $0 != 10 && $0 != 13 }
            } else {
                let word = rest.prefix(32).prefix { !pdfBlank.contains($0) && $0 != UInt8(ascii: "%") }
                words.append(String(decoding: word, as: Unicode.ASCII.self))
                rest = rest[word.endIndex...]
            }
        }
        guard let first = words.first else { return false }
        if first.hasPrefix("xref") || "xref".hasPrefix(first) { return true }
        let number: (String) -> Bool = { $0.allSatisfy(\.isNumber) }
        let object: (String) -> Bool = { $0.hasPrefix("obj") || "obj".hasPrefix($0) }
        return zip(words, [number, number, object]).allSatisfy { word, matches in matches(word) }
    }

    private static let pdfEnd = Data("%%EOF".utf8)
    private static let pdfBlank: Set<UInt8> = [0, 9, 10, 12, 13, 32]

    #if canImport(AppKit)
    /// Kiểu app nhận qua Continuity Camera, PDF đứng đầu để giữ đủ trang.
    public static let pasteboardTypes: [NSPasteboard.PasteboardType] = [
        .pdf, NSPasteboard.PasteboardType(UTType.jpeg.identifier), .png,
        NSPasteboard.PasteboardType(UTType.heic.identifier), .tiff,
    ]

    /// Đọc từng item trên pasteboard, giữ thứ tự. Mỗi item ưu tiên PDF.
    public static func payloads(from pasteboard: NSPasteboard) throws -> [PagePayload] {
        var result: [PagePayload] = []
        for item in pasteboard.pasteboardItems ?? [] {
            if let pdf = item.data(forType: .pdf) {
                result += try payloads(fromPDF: pdf)
                continue
            }
            if let type = pasteboardTypes.dropFirst().first(where: { item.types.contains($0) }),
               let data = item.data(forType: type) {
                result.append(try payload(fromImage: data))
            }
        }
        guard !result.isEmpty else { throw SmartDocError.noScanData }
        return result
    }
    #endif
}
