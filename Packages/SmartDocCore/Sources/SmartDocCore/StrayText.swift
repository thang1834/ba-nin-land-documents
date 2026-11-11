import CoreGraphics
import Foundation
import Vision

/// Chữ nằm ngoài tờ giấy mà không phải nội dung của trang nào đang được chụp.
///
/// Cổng chữ của `DocumentCrop` giữ cả khung khi còn chữ ngoài tứ giác, vì đó thường là trang lớn hơn hay tờ giấy thứ hai.
/// Trên ảnh thật (tờ A4 trên khăn tối, 09/11/2026) có hai loại chữ ngoài không phải vậy, và chỉ hai loại này được bỏ qua:
///
/// - Chữ in trên một vật đặc, nhỏ, thò vào từ mép khung và nằm tách khỏi tờ giấy: tên hãng trên cục sạc ở mép khung.
///   Vật đã bị khung cắt thì không thể là thứ đang được chụp.
/// - "Chữ" mà bộ dò vùng chữ thấy trên vân của mặt bàn: trong vùng đó chỉ có màu nền, và bộ đọc chữ không đọc ra gì.
///
/// Mọi ca khác vẫn chặn như trước: chữ viết lên mặt bàn, chữ trên vật nằm trọn trong khung (có thể là tấm thẻ đặt cạnh),
/// chữ trên vật dính liền tờ giấy, chữ của chính trang giấy lớn hơn tứ giác.
///
/// Màu nền lấy ở vành ngay ngoài bốn cạnh tờ giấy. Nền quá loang lổ để gọi tên màu thì không bỏ qua gì cả.
struct StrayText {
    /// Khoảng màu còn coi là cùng một nền, như `EdgeRefiner.deskTolerance`.
    static let deskTolerance = 0.1
    /// Hai mẫu vành cách nhau dưới mức này là cùng một màu nền.
    static let clusterRadius = 0.06
    /// Màu chiếm ít hơn chừng này phần vành là vật nằm sát giấy hay bóng, không phải nền.
    static let smallestCluster = 0.1
    /// Các màu nền đã nhận phải giải thích được chừng này phần vành.
    static let knownDesk = 0.6
    /// Vật mang chữ phải đặc: chừng này phần của khung chữ đã nới ra một chiều cao chữ không phải màu nền.
    /// Dòng chữ của trang giấy chỉ có nét mực giữa khoảng trắng nên không đạt, kể cả khi bị khung cắt.
    static let solidShare = 0.75
    /// Vùng chỉ có nền: nhiều nhất chừng này phần khung chữ khác màu nền.
    static let bareShare = 0.02
    /// Số pixel của vật nằm trên mép khung, tối thiểu để tính là bị khung cắt, theo phần cạnh ngắn của ảnh làm việc.
    static let smallestContact = 0.005
    /// Dải nền phải thấy giữa chữ và tờ giấy trên đường thẳng nối hai bên, theo phần cạnh ngắn của ảnh làm việc.
    static let smallestGap = 0.004

    private let image: CGImage
    private let map: ColorMap
    private let sheet: CropQuad
    private let desk: [(Double, Double, Double)]
    private let largest: Int

    /// Nil khi không gọi tên được màu nền quanh tờ giấy. `dominance`: vật phải nhỏ hơn tờ giấy chừng đó lần.
    init?(around sheet: CropQuad, in image: CGImage, dominance: CGFloat) {
        guard let map = ColorMap(image, maxEdge: EdgeRefiner.workingEdge) else { return nil }
        let centre = map.point(sheet.center)
        let band = 0.012 * CGFloat(min(map.width, map.height))
        var ring: [(Double, Double, Double)] = []
        for i in 0..<4 {
            let start = map.point(sheet.corners[i]), end = map.point(sheet.corners[(i + 1) % 4])
            let length = hypot(end.x - start.x, end.y - start.y)
            guard length > 0 else { continue }
            var normal = CGPoint(x: -(end.y - start.y) / length, y: (end.x - start.x) / length)
            let middle = CGPoint(x: (start.x + end.x) / 2, y: (start.y + end.y) / 2)
            if normal.x * (centre.x - middle.x) + normal.y * (centre.y - middle.y) > 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            for step in 0..<40 {
                let t = 0.05 + 0.9 * CGFloat(step) / 39
                let p = CGPoint(x: start.x + (end.x - start.x) * t, y: start.y + (end.y - start.y) * t)
                for reach in [band, band * 2.5] {
                    if let colour = map.value(CGPoint(x: p.x + normal.x * reach, y: p.y + normal.y * reach)) { ring.append(colour) }
                }
            }
        }
        guard ring.count >= 40 else { return nil }
        var clusters: [(colour: (Double, Double, Double), count: Int)] = []
        for colour in ring {
            if let index = clusters.firstIndex(where: { ColorMap.distance($0.colour, colour) <= Self.clusterRadius }) {
                clusters[index].count += 1
            } else {
                clusters.append((colour, 1))
            }
        }
        let kept = clusters.filter { Double($0.count) >= Self.smallestCluster * Double(ring.count) }
        guard Double(kept.map(\.count).reduce(0, +)) >= Self.knownDesk * Double(ring.count) else { return nil }
        self.image = image
        self.map = map
        self.sheet = sheet
        desk = kept.map(\.colour)
        largest = Int(Double(sheet.area / dominance) * Double(map.width * map.height))
    }

    private func isDesk(_ x: Int, _ y: Int) -> Bool {
        guard let colour = map.value(CGPoint(x: x, y: y)) else { return true }
        return desk.contains { ColorMap.distance($0, colour) <= Self.deskTolerance }
    }

    private func onSheet(_ x: Int, _ y: Int) -> Bool {
        sheet.contains(CGPoint(x: (CGFloat(x) + 0.5) / CGFloat(map.width), y: 1 - (CGFloat(y) + 0.5) / CGFloat(map.height)))
    }

    /// Khung pixel bao vùng chữ, nới thêm `grow` lần chiều ngắn của nó, cắt vào trong ảnh. Nil khi vùng nằm ngoài ảnh.
    private func box(_ region: [CGPoint], grow: CGFloat = 0) -> (x: ClosedRange<Int>, y: ClosedRange<Int>)? {
        guard region.count >= 3 else { return nil }
        let points = region.map(map.point)
        guard let left = points.map(\.x).min(), let right = points.map(\.x).max(),
              let top = points.map(\.y).min(), let bottom = points.map(\.y).max() else { return nil }
        let margin = grow * min(right - left, bottom - top)
        let x0 = max(Int((left - margin).rounded(.down)), 0), x1 = min(Int((right + margin).rounded(.up)), map.width - 1)
        let y0 = max(Int((top - margin).rounded(.down)), 0), y1 = min(Int((bottom + margin).rounded(.up)), map.height - 1)
        return x1 >= x0 && y1 >= y0 ? (x0...x1, y0...y1) : nil
    }

    /// Phần pixel trong khung không phải màu nền.
    private func foreignShare(_ box: (x: ClosedRange<Int>, y: ClosedRange<Int>)) -> Double {
        var foreign = 0
        for y in box.y { for x in box.x where !isDesk(x, y) { foreign += 1 } }
        return Double(foreign) / Double(box.x.count * box.y.count)
    }

    /// Vùng chữ (bốn góc, tọa độ 0...1 gốc dưới trái) được bỏ qua khi xét chữ ngoài tờ giấy.
    /// `detectedOnly`: vùng đến từ bộ dò vùng chữ, chưa qua bộ đọc, nên có thể chỉ là vân mặt bàn.
    func isHarmless(_ region: [CGPoint], detectedOnly: Bool) -> Bool {
        isOnCutOffObject(region) || (detectedOnly && isBareDesk(region) && !isLegible(region))
    }

    /// Vùng chữ nằm trên một vật đặc, nhỏ, bị mép khung cắt, và giữa nó với tờ giấy còn thấy nền.
    func isOnCutOffObject(_ region: [CGPoint]) -> Bool {
        guard let tight = box(region), let grown = box(region, grow: 1), foreignShare(grown) >= Self.solidShare,
              isSetApart(tight) else { return false }
        let w = map.width, h = map.height
        var seen = [Bool](repeating: false, count: w * h)
        var pending: [(Int, Int)] = []
        for y in tight.y {
            for x in tight.x where !isDesk(x, y) && !onSheet(x, y) {
                seen[y * w + x] = true
                pending.append((x, y))
            }
        }
        // Loang qua mọi pixel không phải nền. Tờ giấy là bờ chặn: vệt sáng mờ vắt từ vật sang giấy không nối hai bên.
        // Số pixel của vật trên từng mép khung: trái, phải, trên, dưới.
        var filled = 0, contact = [0, 0, 0, 0]
        while let (x, y) = pending.popLast() {
            filled += 1
            guard filled <= largest else { return false }
            if x == 0 { contact[0] += 1 }
            if x == w - 1 { contact[1] += 1 }
            if y == 0 { contact[2] += 1 }
            if y == h - 1 { contact[3] += 1 }
            for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] where nx >= 0 && ny >= 0 && nx < w && ny < h {
                guard !seen[ny * w + nx] else { continue }
                seen[ny * w + nx] = true
                if !isDesk(nx, ny), !onSheet(nx, ny) { pending.append((nx, ny)) }
            }
        }
        // Vật thò vào từ một mép hay một góc khung. Dải chạy suốt từ mép này sang mép đối diện (băng tiêu đề của một trang
        // kín khung) là một phần của trang, không phải vật vụn.
        guard (contact[0] == 0 || contact[1] == 0) && (contact[2] == 0 || contact[3] == 0) else { return false }
        return Double(contact.reduce(0, +)) >= Self.smallestContact * Double(min(w, h))
    }

    /// Trên đường thẳng từ tâm vùng chữ tới tâm tờ giấy, trước khi vào tờ giấy phải đi qua một dải nền liền.
    private func isSetApart(_ tight: (x: ClosedRange<Int>, y: ClosedRange<Int>)) -> Bool {
        let from = CGPoint(x: CGFloat(tight.x.lowerBound + tight.x.upperBound) / 2, y: CGFloat(tight.y.lowerBound + tight.y.upperBound) / 2)
        let to = map.point(sheet.center)
        let length = hypot(to.x - from.x, to.y - from.y)
        guard length >= 1 else { return false }
        let needed = max(Int((Self.smallestGap * Double(min(map.width, map.height))).rounded(.up)), 2)
        var run = 0, longest = 0
        for step in 0...Int(length) {
            let t = CGFloat(step) / length
            let x = Int(from.x + (to.x - from.x) * t), y = Int(from.y + (to.y - from.y) * t)
            if onSheet(x, y) { break }
            run = isDesk(x, y) ? run + 1 : 0
            longest = max(longest, run)
        }
        return longest >= needed
    }

    /// Trong vùng chữ chỉ có màu nền: không có nét nào tách khỏi mặt bàn.
    func isBareDesk(_ region: [CGPoint]) -> Bool {
        guard let tight = box(region) else { return false }
        return foreignShare(tight) <= Self.bareShare
    }

    /// Bộ đọc chữ đọc ra chữ trong vùng (bốn góc, tọa độ 0...1 gốc dưới trái) ở ít nhất một trong bốn chiều xoay: ảnh được
    /// phân tích trước khi app xoay theo chiều chữ, nên chữ thật có thể đang nằm ngang hay lộn ngược. Cùng ngưỡng với
    /// `isLegible`: ít nhất hai chữ hay số, độ tin từ 0,45. Vùng được cắt ra kèm lề bằng chiều ngắn của nó rồi mới đọc.
    /// Đo trên 12 khung hình thật: 148/160 vùng chữ nhỏ của bộ dò đọc được theo cách này; phần còn lại gồm đúng các vết
    /// trên mặt bàn. Không cắt hay không đọc được thì coi là có chữ.
    static func reads(_ region: [CGPoint], in image: CGImage) -> Bool {
        guard let left = region.map(\.x).min(), let right = region.map(\.x).max(),
              let low = region.map(\.y).min(), let high = region.map(\.y).max() else { return true }
        let margin = min(right - left, high - low)
        let area = CGRect(x: left - margin, y: low - margin, width: right - left + 2 * margin, height: high - low + 2 * margin)
            .intersection(CGRect(x: 0, y: 0, width: 1, height: 1))
        let w = CGFloat(image.width), h = CGFloat(image.height)
        let pixels = CGRect(x: area.minX * w, y: (1 - area.maxY) * h, width: area.width * w, height: area.height * h).integral
        guard !area.isNull, pixels.width >= 2, pixels.height >= 2, let cut = image.cropping(to: pixels) else { return true }
        for turn in [0, 90, 180, 270] {
            guard let turned = ImageTools.rotated(cut, degrees: turn) else { return true }
            let request = VNRecognizeTextRequest()
            request.recognitionLevel = .accurate
            request.usesLanguageCorrection = false
            guard (try? VNImageRequestHandler(cgImage: turned, options: [:]).perform([request])) != nil else { return true }
            let found = (request.results ?? []).contains { line in
                guard let candidate = line.topCandidates(1).first else { return false }
                return candidate.confidence >= 0.45 && candidate.string.filter({ $0.isLetter || $0.isNumber }).count >= 2
            }
            if found { return true }
        }
        return false
    }

    /// Bộ đọc chữ đọc ra ít nhất hai chữ hay số trong vùng, cùng ngưỡng với `DocumentCrop.confirmedOutline`.
    /// Không đọc được thì coi là có chữ: bỏ qua chữ thật là mất nội dung.
    func isLegible(_ region: [CGPoint]) -> Bool {
        guard let left = region.map(\.x).min(), let right = region.map(\.x).max(),
              let low = region.map(\.y).min(), let high = region.map(\.y).max() else { return true }
        let margin = min(right - left, high - low)
        let area = CGRect(x: left - margin, y: low - margin, width: right - left + 2 * margin, height: high - low + 2 * margin)
            .intersection(CGRect(x: 0, y: 0, width: 1, height: 1))
        guard !area.isNull, area.width > 0, area.height > 0 else { return true }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.regionOfInterest = area
        guard (try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])) != nil else { return true }
        return (request.results ?? []).contains { line in
            guard let candidate = line.topCandidates(1).first else { return false }
            return candidate.confidence >= 0.45 && candidate.string.filter({ $0.isLetter || $0.isNumber }).count >= 2
        }
    }
}
