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
    /// `analysis`: kết quả dò mép đã có trên chính `decoded` (khi `rotation` là 0), để khỏi dò lại.
    private static func payload(from decoded: CGImage, crop: Bool, rotation: Int, optical: CGPoint = CGPoint(x: 0.5, y: 0.5),
                                pixelAspect: CGFloat = 1, frameLongEdge: CGFloat? = nil,
                                analysis known: CropAnalysis? = nil) throws -> PagePayload {
        guard let turned = ImageTools.rotated(decoded, degrees: rotation) else { throw SmartDocError.invalidImage }
        guard crop else { return try whole(turned, reason: .off) }
        let analysis = rotation == 0 ? known ?? DocumentCrop.analyze(turned) : DocumentCrop.analyze(turned)
        let seen = DeskZoom.rotated(optical, clockwise: rotation)
        // Xoay một phần tư vòng thì chiều giãn của điểm ảnh đổi từ ngang sang dọc.
        let sideways = ((rotation % 180) + 180) % 180 == 90
        let principal = CGPoint(x: seen.x, y: 1 - seen.y)
        let aspect = sideways && pixelAspect > 0 ? 1 / pixelAspect : pixelAspect
        guard let quad = analysis.quad else {
            // Không đủ chắc để tự cắt mà có gợi ý dùng được: cắt theo gợi ý, đúng như ấn Cắt rồi nhận bốn góc gợi ý (nắn
            // bốn góc), ảnh gốc đi kèm để Cắt lại / Về ảnh gốc. Mọi đường nhận ảnh khung camera đều qua đây: chụp trên
            // iPhone, mặt thẻ của Đơn, ảnh iPhone gửi sang Mac, Camera trên bàn, ảnh nhập trên Mac.
            if let guess = DocumentCrop.trustedSuggestion(analysis, in: turned),
               let cut = DocumentCrop.apply(guess, to: turned, contour: nil, principal: principal, pixelAspect: aspect,
                                            frameLongEdge: frameLongEdge),
               let jpeg = jpegData(cut), let original = jpegData(turned) {
                return PagePayload(jpeg: jpeg, width: cut.width, height: cut.height, original: original, crop: .cropped)
            }
            return try whole(turned, reason: analysis.reason ?? .noEdges)
        }
        // Giấy không phải một tứ giác (mép rách, hai trang lệch nhau, góc thẻ bo tròn): tô trắng phần nền còn sót trong tứ
        // giác và thu tứ giác sát giấy. Ảnh gốc lưu kèm vẫn là ảnh chưa tô, để Cắt lại và Về ảnh gốc làm việc như cũ.
        let paper = analysis.contour == nil ? PaperMatte.prepared(turned, quad: quad) : (image: turned, quad: quad)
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

    // MARK: Ảnh chụp bằng camera của app iPhone

    /// Cạnh dài khi dựng ảnh chụp của app iPhone để cắt: ảnh 48 MP (8064 × 6048) về chừng 27 MP, vẫn dư điểm ảnh cho tờ
    /// giấy mà bước dò mép, nắn không chậm gấp đôi.
    public static let phoneDecodeEdge: CGFloat = 6000

    /// Ảnh chụp bằng camera của app iPhone. Tờ giấy đi đúng đường của `payload(fromImage:)` (tô nền còn sót, nắn theo mép
    /// giấy). Tấm thẻ — tứ giác nắn ra đúng tỷ lệ thẻ — chỉ nắn theo bốn góc rồi bo góc như thẻ ID-1 thật: thẻ nhựa phẳng,
    /// mép thẳng, nên tô nền và nắn theo mép không thêm gì, mà trên nền sáng (khăn trắng, giấy) còn ăn vào viền thẻ thành
    /// răng cưa trắng và chậm tới vài chục giây (ảnh thẻ chụp bằng iPhone 15 Pro Max, 12/11/2026). Ảnh gốc đi kèm như
    /// đường cũ để Cắt lại và Về ảnh gốc vẫn làm được. Không đủ chắc để tự cắt mà có gợi ý dùng được
    /// (`DocumentCrop.trustedSuggestion`) thì vẫn cắt theo gợi ý, đúng như ấn Cắt rồi nhận bốn góc gợi ý: nắn bốn góc (bo
    /// góc nếu là thẻ; tờ giấy qua `payload(from:)`), ảnh gốc đi kèm. Đồng bộ và nặng: gọi ở hàng đợi nền.
    public static func phonePayload(fromImage data: Data) throws -> PagePayload {
        let source = try imageSource(data)
        guard let decoded = ImageTools.decode(source, index: 0, maxEdge: phoneDecodeEdge) else { throw SmartDocError.invalidImage }
        let analysis = DocumentCrop.analyze(decoded)
        if let card = cardPayload(decoded, analysis: analysis) { return card }
        if let guess = DocumentCrop.trustedSuggestion(analysis, in: decoded),
           let card = cardPayload(decoded, analysis: CropAnalysis(quad: guess, reason: nil, suggestion: guess)) { return card }
        return try payload(from: decoded, crop: true, rotation: 0, analysis: analysis)
    }

    /// Ảnh chụp bằng camera của app thành một trang đứng sẵn, cho nơi chỉ nhận ảnh chứ không lưu vào lô (đọc phiếu kê thửa
    /// bằng AI): cắt, nắn như `phonePayload`, rồi xoay theo chiều chữ và làm rõ (`enhancement`, nil là không) thẳng vào
    /// điểm ảnh, vì nơi nhận không biết góc xoay hay công thức làm rõ đi kèm trang. Không chắc mép giấy thì giữ cả ảnh như
    /// trang quét. Đồng bộ và nặng: gọi ở hàng đợi nền.
    public static func phonePage(fromImage data: Data, enhancement: PageEnhancement?) throws -> Data {
        let page = try phonePayload(fromImage: data).autoOriented()
        guard let decoded = ImageTools.decode(page.data, maxEdge: 8192),
              let turned = ImageTools.rotated(decoded, degrees: page.rotation) else { throw SmartDocError.invalidImage }
        let shown = enhancement.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
        guard let jpeg = jpegData(shown) else { throw SmartDocError.invalidImage }
        return jpeg
    }

    /// Tấm thẻ đã tìm thấy mép: nắn bốn góc, bo góc. Nil khi không phải thẻ (để đi đường tờ giấy).
    static func cardPayload(_ image: CGImage, analysis: CropAnalysis) -> PagePayload? {
        guard let quad = analysis.quad, analysis.contour == nil else { return nil }
        let size = RectifiedSize.size(of: quad, width: CGFloat(image.width), height: CGFloat(image.height))
        let short = min(size.width, size.height)
        guard short > 0, DocumentKindGuess.cardAspect.contains(Double(max(size.width, size.height) / short)),
              let cut = DocumentCrop.apply(quad, to: image), let card = roundedCard(trimmedCard(cut)),
              let jpeg = jpegData(card), let original = jpegData(image) else { return nil }
        return PagePayload(jpeg: jpeg, width: card.width, height: card.height, original: original, crop: .cropped)
    }

    /// Tứ giác dò được ôm ra ngoài mép thẻ chừng một điểm ảnh của ảnh dò mép: trên ảnh thẻ đã nắn là 4–5 điểm ảnh nền bàn
    /// ở cả bốn cạnh (thẻ thử 1892 × 1196). Đường tờ giấy có `PaperMatte` thu sát; thẻ thì lùi vào một phần nhỏ của cạnh
    /// ngắn, chừng 0,4 mm trên thẻ thật, vẫn trong lề in của thẻ.
    static let cardTrimRatio: CGFloat = 0.008

    static func trimmedCard(_ image: CGImage) -> CGImage {
        let inset = (CGFloat(min(image.width, image.height)) * cardTrimRatio).rounded(.up)
        let rect = CGRect(x: 0, y: 0, width: image.width, height: image.height).insetBy(dx: inset, dy: inset)
        guard rect.width > 0, rect.height > 0 else { return image }
        return image.cropping(to: rect) ?? image
    }

    /// Bán kính góc thẻ ID-1 (ISO/IEC 7810: 3,18 mm trên cạnh dài 85,60 mm), tính theo cạnh dài của ảnh thẻ.
    static let cardCornerRatio: CGFloat = 3.18 / 85.6

    /// Phần ngoài góc bo tô trắng như nền trang: tứ giác vuông góc ôm thẻ còn dính bốn góc nền bàn.
    static func roundedCard(_ image: CGImage) -> CGImage? {
        let width = image.width, height = image.height
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        let frame = CGRect(x: 0, y: 0, width: width, height: height)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(frame)
        let radius = CGFloat(max(width, height)) * cardCornerRatio
        context.addPath(CGPath(roundedRect: frame, cornerWidth: radius, cornerHeight: radius, transform: nil))
        context.clip()
        context.interpolationQuality = .none
        context.draw(image, in: frame)
        return context.makeImage()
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
