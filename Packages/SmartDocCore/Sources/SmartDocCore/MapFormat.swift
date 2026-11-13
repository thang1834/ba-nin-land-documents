import Foundation

// Cách ghi số của khu Bản đồ (toạ độ, diện tích, cạnh) và đỉnh thửa để đọc toạ độ, dùng chung cho bản Mac và iPhone.

public enum MapFormat {
    /// Toạ độ kiểu "2 345 678,12": cách nhóm nghìn bằng dấu cách, phẩy thập phân.
    public static func coordinate(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.groupingSeparator = " "
        formatter.decimalSeparator = ","
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = 2
        return formatter.string(from: NSNumber(value: value)) ?? String(value)
    }

    /// Diện tích kiểu "245,6 m²".
    public static func area(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.groupingSeparator = "."
        formatter.decimalSeparator = ","
        formatter.minimumFractionDigits = 0
        formatter.maximumFractionDigits = 1
        return (formatter.string(from: NSNumber(value: value)) ?? String(value)) + " m²"
    }

    public static func length(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.decimalSeparator = ","
        formatter.groupingSeparator = "."
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = 2
        return formatter.string(from: NSNumber(value: value)) ?? String(value)
    }
}

/// Đỉnh thửa để đọc toạ độ như bản trích đo: bỏ đỉnh thẳng hàng (chỗ ranh bị tách ở chữ T), đi theo chiều kim đồng hồ,
/// bắt đầu từ đỉnh phía Tây Bắc.
public struct ParcelCorners: Sendable {
    public let points: [MapPoint]
    /// Cạnh từ đỉnh i tới đỉnh kế tiếp (đỉnh cuối nối về đỉnh đầu).
    public let edges: [Double]

    public init(ring: [MapPoint]) {
        var points = ring
        if let first = points.first, let last = points.last, first.distance(to: last) < 0.001 { points.removeLast() }
        // Bỏ đỉnh nằm trên đường nối hai đỉnh kề, lệch dưới 1 cm.
        var changed = true
        while changed, points.count > 3 {
            changed = false
            for i in points.indices {
                let a = points[(i + points.count - 1) % points.count], b = points[i], c = points[(i + 1) % points.count]
                let length = a.distance(to: c)
                let offset = length > 0 ? abs((c.x - a.x) * (b.y - a.y) - (c.y - a.y) * (b.x - a.x)) / length : 0
                if offset < 0.01 || a.distance(to: b) < 0.005 {
                    points.remove(at: i)
                    changed = true
                    break
                }
            }
        }
        guard points.count >= 3 else {
            self.points = []
            edges = []
            return
        }
        var signed = 0.0
        for i in points.indices {
            let a = points[i], b = points[(i + 1) % points.count]
            signed += a.x * b.y - b.x * a.y
        }
        if signed > 0 { points.reverse() }
        if let start = points.indices.min(by: { points[$0].x - points[$0].y < points[$1].x - points[$1].y }) {
            points = Array(points[start...] + points[..<start])
        }
        self.points = points
        edges = points.indices.map { points[$0].distance(to: points[($0 + 1) % points.count]) }
    }

    /// Bảng chép ra Excel: cột cách bằng tab, số thập phân dấu phẩy.
    public var table: String {
        var lines = ["Điểm\tX (m)\tY (m)\tCạnh (m)"]
        for i in points.indices {
            let x = String(format: "%.2f", points[i].y).replacingOccurrences(of: ".", with: ",")
            let y = String(format: "%.2f", points[i].x).replacingOccurrences(of: ".", with: ",")
            let edge = String(format: "%.2f", edges[i]).replacingOccurrences(of: ".", with: ",")
            lines.append("\(i + 1)\t\(x)\t\(y)\t\(edge)")
        }
        return lines.joined(separator: "\n")
    }
}
