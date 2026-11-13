import CoreGraphics
import Foundation

/// Chữ ký ký trên điện thoại cầm ngang hay dọc đều được: theo thứ tự các nét mà biết người ký viết theo hướng nào, rồi quay
/// về đúng chiều giấy. Chữ ký (tên người Việt) đi từ trái sang phải theo người ký; khung ký đứng yên (máy khóa xoay màn hình,
/// khung phác thảo của iPhone) mà người ký xoay máy thì hướng ấy thành xuống, lên hay sang trái của khung.
///
/// Hướng viết lấy theo đa số: cắt chữ ký thành từng quãng ngắn (một phần năm chữ ký, dài hơn một con chữ nên các vòng chữ
/// triệt tiêu nhau) và xem mỗi quãng đi về phía nào. Gạch dưới kéo ngược ở cuối, dòng tên viết thêm bên dưới chỉ là thiểu số
/// nên không làm lệch; không lấy trung bình cả chữ ký vì chúng kéo hướng trung bình chéo đi.
///
/// Toạ độ y hướng xuống (như màn hình, PencilKit, canvas). Chỉ quay khi chắc: một hướng chiếm đa số rõ, và chữ ký dài theo
/// đúng hướng ấy; không chắc thì để nguyên (ô chữ ký trên Mac còn nút Xoay).
public enum SignatureOrientation {
    /// Một quãng dài chừng này phần chữ ký.
    static let window = 0.2
    /// Quãng đi ngắn hơn chừng này phần đường chéo hộp bao (vòng chữ khép kín, chấm) thì không tính.
    static let minStep = 0.03
    /// Hướng thắng phải chiếm ít nhất chừng này phần các quãng được tính.
    static let majority = 0.55
    /// Chữ ký nằm ngang (quay xong) phải dài theo hướng viết ít nhất chừng này lần bề kia.
    static let minElongation = 1.2

    /// Số lần quay 90° theo chiều kim đồng hồ (0…3) để chữ ký đứng đúng chiều giấy. `strokes`: các nét theo thứ tự ký, mỗi
    /// nét là các điểm theo thứ tự đi bút.
    public static func quarterTurns(strokes: [[CGPoint]]) -> Int {
        guard let (points, size) = samples(strokes), let axis = writingAxis(points, diagonal: hypot(size.width, size.height)),
              axis != 0 else { return 0 }
        let along = axis % 2 == 1 ? size.height : size.width
        let across = axis % 2 == 1 ? size.width : size.height
        guard along >= minElongation * across else { return 0 }
        // Quay theo chiều kim đồng hồ đưa hướng viết về bên phải: xuống cần ba lần, trái hai, lên một.
        return 4 - axis
    }

    /// Hướng chiếm đa số của các quãng: 0 phải, 1 xuống, 2 trái, 3 lên; nil khi không hướng nào trội.
    static func writingAxis(_ points: [CGPoint], diagonal: CGFloat) -> Int? {
        let span = max(2, Int(Double(points.count) * window))
        guard points.count > span, diagonal > 0 else { return nil }
        var votes = [0, 0, 0, 0]
        for index in 0..<(points.count - span) {
            let dx = points[index + span].x - points[index].x, dy = points[index + span].y - points[index].y
            guard hypot(dx, dy) >= minStep * diagonal else { continue }
            votes[(Int((atan2(dy, dx) * 2 / .pi).rounded()) % 4 + 4) % 4] += 1
        }
        let counted = votes.reduce(0, +)
        guard counted > 0, let best = votes.indices.max(by: { votes[$0] < votes[$1] }),
              Double(votes[best]) >= majority * Double(counted) else { return nil }
        return best
    }

    /// Điểm đặt bút lấy đều theo quãng đường (ngón tay đi nhanh hay chậm không làm một đoạn nặng hơn), cùng hộp bao các nét.
    static func samples(_ strokes: [[CGPoint]]) -> (points: [CGPoint], size: CGSize)? {
        let all = strokes.joined()
        guard let first = all.first else { return nil }
        var box = CGRect(origin: first, size: .zero)
        for point in all { box = box.union(CGRect(origin: point, size: .zero)) }
        let diagonal = hypot(box.width, box.height)
        guard diagonal > 0 else { return nil }
        let step = diagonal / 200
        var samples: [CGPoint] = []
        for stroke in strokes {
            guard var last = stroke.first else { continue }
            samples.append(last)
            var carried: CGFloat = 0
            for point in stroke.dropFirst() {
                let segment = hypot(point.x - last.x, point.y - last.y)
                guard segment > 0 else { continue }
                var travelled = step - carried
                while travelled <= segment {
                    let t = travelled / segment
                    samples.append(CGPoint(x: last.x + (point.x - last.x) * t, y: last.y + (point.y - last.y) * t))
                    travelled += step
                }
                carried = segment - (travelled - step)
                last = point
            }
        }
        guard samples.count >= 10 else { return nil }
        return (samples, box.size)
    }
}
