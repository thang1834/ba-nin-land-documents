import CoreGraphics
import Foundation

/// Khổ trang sau khi nắn phối cảnh, theo tỷ lệ thật của tờ giấy thay vì chiều dài cạnh đo trên ảnh.
///
/// `CIPerspectiveCorrection` tự chọn khổ bằng cách nhân mỗi chiều với độ chụm của cặp cạnh kia, nên ảnh chụp chếch ra
/// trang bị kéo dài hay bè ra vài phần trăm tùy góc máy. Ở đây tỷ lệ rộng/cao thật được giải từ bốn góc theo
/// Zhang & He, "Whiteboard scanning and image enhancement" (2007): máy ảnh lỗ kim, điểm ảnh vuông, tâm quang học đã biết;
/// tiêu cự suy từ việc hai hướng cạnh của hình chữ nhật vuông góc nhau trong không gian.
///
/// Tiêu cự chỉ giải được khi cả hai cặp cạnh đều chụm rõ. Nhìn gần thẳng góc, hoặc máy chỉ nghiêng quanh một trục song song
/// với cạnh giấy, thì nó không xác định; khi đó cùng công thức ấy được tính với tiêu cự điển hình của máy ảnh điện thoại
/// (`typicalFocal`), và chỉ được sửa tỷ lệ đo (trung bình hai cạnh đối) trong một khoảng hẹp. Nhìn thẳng thì kết quả trùng
/// tỷ lệ đo, nghiêng một trục thì vẫn bù được phần lớn độ co. Đo trên ảnh thật 10/11/2026 (28 thẻ căn cước chụp bằng
/// iPhone, tỷ lệ thật 1,586): dùng thẳng tỷ lệ đo khi không giải được thì 11/28 ảnh trong ±1 %; dùng tiêu cự điển hình thì 28/28.
enum RectifiedSize {
    /// Mỗi cặp cạnh đối phải chụm ít nhất chừng này (độ lệch của hệ số chiếu k so với 1) mới coi là có điểm tụ thật.
    static let smallestConvergence = 0.02
    /// Tiêu cự ngắn hơn chừng này lần cạnh dài của ảnh là nhiễu, ống kính siêu rộng của điện thoại cũng dài hơn.
    static let shortestFocal = 0.25
    /// Dời từng góc chừng này phần cạnh dài nhất của tứ giác (sai số dò mép) mà tỷ lệ đổi quá `steadiness` thì không tin.
    static let cornerNoise = 0.0012
    static let steadiness = 0.02
    /// Tiêu cự điển hình theo phần cạnh dài của khung máy đầy đủ: camera chính 26 mm quy đổi trên khung 4:3 là 0,75.
    static let typicalFocal: CGFloat = 0.75
    /// Tiêu cự điển hình chỉ được sửa tỷ lệ đo nhiều nhất chừng này lần. Ống kính siêu rộng có tiêu cự thật bằng nửa mức
    /// điển hình, và khi đó công thức sửa quá tay (tới 15 % ở góc nghiêng 20°); ảnh iPhone thật cần sửa nhiều nhất 6 %.
    static let widestCorrection: CGFloat = 1.08

    /// Hệ số chiếu và hai véc-tơ cạnh trong không gian (chưa nhân tiêu cự) của Zhang & He, từ bốn góc đã trừ tâm quang học.
    /// `m1...m4` là ảnh của các góc (0,0), (w,0), (0,h), (w,h) của hình chữ nhật.
    private struct Edges {
        let k2: Double, k3: Double
        let across: (x: Double, y: Double, z: Double), down: (x: Double, y: Double, z: Double)

        init?(_ m1: CGPoint, _ m2: CGPoint, _ m3: CGPoint, _ m4: CGPoint) {
            typealias Vector = (x: Double, y: Double, z: Double)
            func vector(_ p: CGPoint) -> Vector { (Double(p.x), Double(p.y), 1) }
            func cross(_ a: Vector, _ b: Vector) -> Vector { (a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x) }
            func dot(_ a: Vector, _ b: Vector) -> Double { a.x * b.x + a.y * b.y + a.z * b.z }
            let a = vector(m1), b = vector(m2), c = vector(m3), d = vector(m4)
            let below2 = dot(cross(b, d), c), below3 = dot(cross(c, d), b)
            guard below2 != 0, below3 != 0 else { return nil }
            k2 = dot(cross(a, d), c) / below2
            k3 = dot(cross(a, d), b) / below3
            across = (k2 * b.x - a.x, k2 * b.y - a.y, k2 - 1)
            down = (k3 * c.x - a.x, k3 * c.y - a.y, k3 - 1)
        }

        /// Bình phương tiêu cự để hai cạnh vuông góc nhau. Nil khi không có nghiệm dương.
        var focalSquared: Double? {
            let below = across.z * down.z
            guard below != 0 else { return nil }
            let value = -(across.x * down.x + across.y * down.y) / below
            return value.isFinite && value > 0 ? value : nil
        }

        /// Tỷ lệ rộng/cao thật với tiêu cự đã cho.
        func aspect(focalSquared f: Double) -> Double? {
            let width = across.x * across.x + across.y * across.y + f * across.z * across.z
            let height = down.x * down.x + down.y * down.y + f * down.z * down.z
            guard width > 0, height > 0 else { return nil }
            let ratio = (width / height).squareRoot()
            return ratio.isFinite ? ratio : nil
        }
    }

    /// Thứ tự của Zhang & He: dưới trái, dưới phải, trên trái, trên phải. `corners` theo thứ tự trên trái, trên phải,
    /// dưới phải, dưới trái.
    private static func edges(_ corners: [CGPoint], principal: CGPoint) -> Edges? {
        let p = corners.map { CGPoint(x: $0.x - principal.x, y: $0.y - principal.y) }
        return Edges(p[3], p[2], p[0], p[1])
    }

    /// Tỷ lệ rộng/cao thật và tiêu cự (pixel) từ bốn góc đã trừ tâm quang học. Nil khi không giải được.
    static func solve(_ m1: CGPoint, _ m2: CGPoint, _ m3: CGPoint, _ m4: CGPoint) -> (aspect: Double, focal: Double, k2: Double, k3: Double)? {
        guard let edges = Edges(m1, m2, m3, m4), let focal = edges.focalSquared, let aspect = edges.aspect(focalSquared: focal) else { return nil }
        return (aspect, focal.squareRoot(), edges.k2, edges.k3)
    }

    /// Tỷ lệ rộng/cao thật của tờ giấy, tiêu cự tự giải. `corners` theo thứ tự trên trái, trên phải, dưới phải, dưới trái,
    /// tính bằng pixel vuông trên cùng hệ trục với `principal` (tâm quang học: tâm của khung máy đầy đủ, không phải của vùng
    /// zoom). `longEdge` là cạnh dài của ảnh, để chặn tiêu cự vô lý. Nil khi lời giải không chắc.
    static func aspect(corners: [CGPoint], principal: CGPoint, longEdge: CGFloat) -> CGFloat? {
        guard corners.count == 4 else { return nil }
        func solved(_ points: [CGPoint]) -> (aspect: Double, focal: Double, k2: Double, k3: Double)? {
            guard let edges = edges(points, principal: principal), let focal = edges.focalSquared,
                  let aspect = edges.aspect(focalSquared: focal) else { return nil }
            return (aspect, focal.squareRoot(), edges.k2, edges.k3)
        }
        guard let found = solved(corners), found.focal >= Double(shortestFocal * longEdge),
              min(abs(found.k2 - 1), abs(found.k3 - 1)) >= smallestConvergence else { return nil }
        var longest: CGFloat = 0
        for i in 0..<4 { longest = max(longest, hypot(corners[i].x - corners[(i + 1) % 4].x, corners[i].y - corners[(i + 1) % 4].y)) }
        let nudge = max(cornerNoise * longest, 0.5)
        for i in 0..<4 {
            for (dx, dy) in [(nudge, 0), (-nudge, 0), (0, nudge), (0, -nudge)] {
                var moved = corners
                moved[i] = CGPoint(x: corners[i].x + dx, y: corners[i].y + dy)
                guard let other = solved(moved), abs(other.aspect / found.aspect - 1) <= steadiness else { return nil }
            }
        }
        return CGFloat(found.aspect)
    }

    /// Tỷ lệ rộng/cao thật với tiêu cự đã biết (pixel), cùng quy ước như trên. Luôn có nghiệm trừ khi tứ giác suy biến;
    /// không có độ chụm thì bằng đúng tỷ lệ cạnh đo.
    static func aspect(corners: [CGPoint], principal: CGPoint, focal: CGFloat) -> CGFloat? {
        guard corners.count == 4, focal > 0, let edges = edges(corners, principal: principal) else { return nil }
        return edges.aspect(focalSquared: Double(focal * focal)).map { CGFloat($0) }
    }

    /// Khổ trang cho tứ giác `quad` trên ảnh `width` × `height` pixel. `principal` theo tọa độ 0...1 của ảnh như `CropQuad`,
    /// có thể nằm ngoài ảnh khi ảnh là một vùng zoom lệch tâm. `pixelAspect` là độ giãn ngang của điểm ảnh (rộng/cao của
    /// một điểm ảnh; 1 là vuông): chiều dài đo và phép giải đều tính trên điểm ảnh đã đưa về vuông. `frameLongEdge` là cạnh
    /// dài của khung máy đầy đủ, pixel; nil khi ảnh chính là cả khung.
    ///
    /// Chiều lớn hơn giữ nguyên số pixel của cạnh dài hơn trong cặp cạnh tương ứng, nên không chiều nào bị phóng quá
    /// cạnh dài nhất đo được; chiều kia suy ra từ tỷ lệ.
    static func size(of quad: CropQuad, width: CGFloat, height: CGFloat, principal: CGPoint = CGPoint(x: 0.5, y: 0.5),
                     pixelAspect: CGFloat = 1, frameLongEdge: CGFloat? = nil) -> CGSize {
        let stretch = pixelAspect.isFinite && pixelAspect > 0 ? pixelAspect : 1
        func square(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x * width / stretch, y: p.y * height) }
        func raw(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot((a.x - b.x) * width, (a.y - b.y) * height) }
        func length(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot(square(a).x - square(b).x, square(a).y - square(b).y) }
        let top = length(quad.topLeft, quad.topRight), bottom = length(quad.bottomLeft, quad.bottomRight)
        let left = length(quad.topLeft, quad.bottomLeft), right = length(quad.topRight, quad.bottomRight)
        let across = max(raw(quad.topLeft, quad.topRight), raw(quad.bottomLeft, quad.bottomRight))
        let down = max(raw(quad.topLeft, quad.bottomLeft), raw(quad.topRight, quad.bottomRight))
        guard top + bottom > 0, left + right > 0 else { return CGSize(width: across, height: down) }
        let measured = (top + bottom) / (left + right)
        let corners = quad.corners.map(square), centre = square(principal)
        let long = max(width / stretch, height)
        var ratio = aspect(corners: corners, principal: centre, longEdge: long)
        if ratio == nil, let typical = aspect(corners: corners, principal: centre, focal: typicalFocal * max(frameLongEdge ?? 0, long)) {
            ratio = min(max(typical, measured / widestCorrection), measured * widestCorrection)
        }
        let chosen = ratio ?? measured
        return chosen >= 1 ? CGSize(width: across, height: across / chosen) : CGSize(width: down * chosen, height: down)
    }
}
