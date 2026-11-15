import CoreGraphics
import Foundation
import Vision

/// Tấm thẻ căn cước mà bộ cắt chưa đủ chắc, tìm lại theo cách khác (ảnh thật 14/11/2026, người dùng 15/11/2026: "fix hết cả
/// những ca khó nhất đi"):
///
/// - Thẻ đặt trên trang GCN hồng có chữ đỏ lớn (`onSheet`): bộ dò hình và bộ nhận tài liệu không thấy tấm thẻ, còn mặt nạ
///   vật nổi thấy đúng nó (một vật, chiếm 17–20 % khung) mà mép mặt nạ không khớp được thành tứ giác. Hộp nhỏ nhất bao mặt
///   nạ trùng khít tấm thẻ, kể cả thẻ đặt xiên.
/// - Thẻ hiện trên màn hình điện thoại (`inside`): mặt nạ vật nổi là cả chiếc máy, bộ dò chỉ thấy cả màn hình. Dò hình chữ
///   nhật riêng trong phần chiếc máy thì thấy tấm thẻ.
///
/// Chỉ dùng khi bộ cắt chưa đủ chắc, trên ảnh khung camera; chỉ nhận tứ giác có khổ thẻ, nằm trọn trong khung, mà đọc ra chữ
/// riêng của thẻ căn cước (`isCitizenCard`), nên không bao giờ cắt một ô bảng hay khung ảnh trên trang giấy.
enum CardRescue {
    /// Tỉ lệ cạnh sau khi nắn (`RectifiedSize`) của tấm thẻ ID-1 (1,586) trên ảnh thật: hộp bao mặt nạ đo 1,69–1,72 (góc bo,
    /// phối cảnh), thẻ trên màn hình 1,54–1,64. Trang A4, GCN (1,41) và màn hình điện thoại (≥ 2) nằm ngoài.
    static let aspect: ClosedRange<CGFloat> = 1.5...1.8
    /// Phần hộp mà mặt nạ phủ: thẻ đặc trên ảnh thật 0,92–0,95; vật có tay cầm, hai vật dính nhau thấp hơn hẳn.
    static let fill = 0.9
    /// Phần khung tấm thẻ trên trang giấy chiếm.
    static let share: ClosedRange<Double> = 0.03...0.5
    /// Gợi ý khác của bộ cắt phải trùng tấm thẻ chừng này mới nhường: trang giấy chạm mép khung có thẻ nằm trên thì gợi ý
    /// là trang giấy, và người dùng đang chụp trang giấy.
    static let agreement = 0.8
    /// Phần vùng vật nổi (hộp bao trên ảnh) mà tấm thẻ bên trong chiếm: thẻ trên màn hình điện thoại 0,22–0,53.
    static let innerShare: ClosedRange<CGFloat> = 0.12...0.75
    /// Số tứ giác khổ thẻ trong vật nổi được đọc thử, lớn trước.
    static let innerTries = 3
    /// Cạnh dài của ảnh thẻ đã nắn khi đọc chữ.
    static let readingEdge: CGFloat = 1400
    /// Chữ riêng của thẻ căn cước (mặt trước, mặt sau, mẫu cũ và mẫu 2024), đã bỏ dấu, viết hoa, bỏ khoảng trắng. Trang GCN
    /// không có chữ nào trong số này ("Cộng hòa xã hội…" có trên cả hai nên không tính).
    static let markers = ["CANCUOC", "IDVNM", "IDENTITY", "CITIZEN", "BOCONGAN", "PUBLICSECURITY", "NGONTRO", "DACDIEMNHANDANG",
                          "QUEQUAN", "NOITHUONGTRU", "PLACEOFORIGIN", "DATEOFEXPIRY"]

    /// Tấm thẻ trong `image` khi `found` (kết quả của bộ cắt) chưa đủ chắc; nil khi không thấy hay không chắc là thẻ căn cước.
    /// `mask`, `silhouette`: mặt nạ vật nổi của `image` và bóng của nó.
    static func card(in image: CGImage, after found: CropAnalysis, mask: ForegroundMask, silhouette: ForegroundMask.Silhouette) -> CropQuad? {
        guard found.quad == nil, !found.rivals, DocumentCrop.hasCameraFrame(image) else { return nil }
        let size = CGSize(width: image.width, height: image.height)
        if let box = onSheet(silhouette, mask: mask, found: found, image: image, size: size), isCitizenCard(box, in: image) { return box }
        return inside(silhouette, image: image, size: size).first { isCitizenCard($0, in: image) }
    }

    /// Phần hộp bao mà bóng cả nhóm giấy tờ phải phủ: hai tờ đặt sát nhau 0,90 (ảnh thật); vật rời nhau, có khe nền rộng thấp
    /// hơn hẳn.
    static let groupFill = 0.85
    /// Gợi ý (một tờ) chiếm chừng này hộp bao của cả nhóm: không quá cận trên thì nhóm mới có tờ thứ hai đáng kể; không dưới
    /// cận dưới, vì tấm thẻ nhỏ trong cái khay (khay là vật nổi, gợi ý là tấm thẻ) không phải nhóm giấy tờ. Bản đồ cạnh GCN: 0,47.
    static let groupShare: ClosedRange<CGFloat> = 0.35...0.75

    /// Nhiều giấy tờ chụp chung một khung, đặt sát nhau thành một vật nổi (bản đồ cạnh trang GCN, ảnh thật 14/11/2026): bộ
    /// cắt chỉ gợi ý một tờ, cắt theo đó là mất tờ kia khỏi trang. Gợi ý thay bằng hộp bao cả nhóm khi bóng vật nổi đặc, nằm
    /// trọn trong khung, mép rõ, chứa trọn gợi ý cũ và lớn hơn hẳn nó. Nil khi không phải cảnh đó.
    static func group(in image: CGImage, after found: CropAnalysis, silhouette: ForegroundMask.Silhouette) -> CropQuad? {
        let box = silhouette.box
        guard found.quad == nil, found.reason == .ambiguous, let suggestion = found.suggestion, DocumentCrop.hasCameraFrame(image),
              silhouette.fill >= groupFill, DocumentCrop.isSafe(corners: box.corners), box.covers(suggestion) >= 0.95,
              groupShare.contains(suggestion.area / box.area), DocumentCrop.edgesAreClear(box, in: image) else { return nil }
        return box
    }

    /// Tứ giác có khổ thẻ, lồi, nằm trọn trong khung.
    static func isCard(_ quad: CropQuad, size: CGSize) -> Bool {
        guard DocumentCrop.isSafe(corners: quad.corners) else { return false }
        let s = RectifiedSize.size(of: quad, width: size.width, height: size.height)
        let short = min(s.width, s.height)
        return short > 0 && aspect.contains(max(s.width, s.height) / short)
    }

    /// Phần ảnh trong `quad` đã nắn đọc ra ít nhất một chữ riêng của thẻ căn cước (`markers`), ở chiều nào cũng được.
    static func isCitizenCard(_ quad: CropQuad, in image: CGImage) -> Bool {
        guard let flat = DocumentCrop.apply(quad, to: image) else { return false }
        let scale = min(readingEdge / CGFloat(max(flat.width, flat.height)), 1)
        let card = scale < 1 ? resized(flat, scale: scale) ?? flat : flat
        for degrees in [0, 90, 180, 270] {
            guard let turned = degrees == 0 ? card : ImageTools.rotated(card, degrees: degrees),
                  let lines = CropVision.recognize(turned) else { continue }
            let text = lines.compactMap { $0.topCandidates(1).first?.string }.joined()
            if containsMarker(text) { return true }
            // Chữ ngang đọc được mà không có dấu hiệu nào: không phải thẻ căn cước, không cần xoay thêm.
            if lines.filter(CropVision.isLegible).count >= 4 { return false }
        }
        return false
    }

    private static func resized(_ image: CGImage, scale: CGFloat) -> CGImage? {
        let w = max(Int((CGFloat(image.width) * scale).rounded()), 1), h = max(Int((CGFloat(image.height) * scale).rounded()), 1)
        guard let context = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        context.interpolationQuality = .high
        context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        return context.makeImage()
    }

    /// `text` (chữ đọc được) có chữ riêng của thẻ căn cước.
    static func containsMarker(_ text: String) -> Bool {
        let folded = text.replacingOccurrences(of: "Đ", with: "D").replacingOccurrences(of: "đ", with: "d")
            .folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "vi_VN")).uppercased()
            .filter { $0.isLetter || $0.isNumber }
        return markers.contains { folded.contains($0) }
    }

    /// Vật nổi duy nhất là tấm thẻ: mặt nạ đặc, hộp bao có khổ thẻ, mép hộp tách rõ khỏi nền, gợi ý khác (nếu có) trùng nó.
    private static func onSheet(_ silhouette: ForegroundMask.Silhouette, mask: ForegroundMask, found: CropAnalysis,
                                image: CGImage, size: CGSize) -> CropQuad? {
        let box = silhouette.box
        guard silhouette.fill >= fill, share.contains(mask.share), isCard(box, size: size),
              DocumentCrop.edgesAreClear(box, in: image) else { return nil }
        if let suggestion = found.suggestion, Double(box.covers(suggestion)) < agreement { return nil }
        return box
    }

    /// Các tứ giác khổ thẻ bên trong vật nổi (chiếc điện thoại đang hiện thẻ), lớn trước.
    private static func inside(_ silhouette: ForegroundMask.Silhouette, image: CGImage, size: CGSize) -> [CropQuad] {
        let xs = silhouette.box.corners.map { min(max($0.x, 0), 1) }, ys = silhouette.box.corners.map { min(max(1 - $0.y, 0), 1) }
        let region = CGRect(x: xs.min()! * size.width, y: ys.min()! * size.height,
                            width: (xs.max()! - xs.min()!) * size.width, height: (ys.max()! - ys.min()!) * size.height).integral
            .intersection(CGRect(origin: .zero, size: size))
        guard region.width >= 32, region.height >= 32, let object = image.cropping(to: region) else { return [] }
        let request = VNDetectRectanglesRequest()
        request.minimumAspectRatio = 0.5
        request.maximumAspectRatio = 0.8
        request.minimumSize = 0.2
        request.quadratureTolerance = 25
        // Tấm thẻ trên màn hình chỉ có trong kết quả khi để Vision trả cả hình chưa chắc (đo trên ảnh thật); khổ thẻ, cỡ và
        // chữ căn cước lọc lại sau.
        request.minimumConfidence = 0
        request.maximumObservations = 10
        guard (try? CropVision.perform(request, on: VNImageRequestHandler(cgImage: object, options: [:]))) != nil else { return [] }
        return Array((request.results ?? [])
            .map(CropQuad.init)
            .filter { innerShare.contains($0.area) }
            .map { DeviceScreen.framed($0, from: region, size: size) }
            .filter { isCard($0, size: size) }
            .sorted { $0.area > $1.area }
            .prefix(innerTries))
    }
}
