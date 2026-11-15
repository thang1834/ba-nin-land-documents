import CoreGraphics
import Foundation

// Đổi toạ độ lưới VN-2000 của bản đồ địa chính sang kinh độ / vĩ độ WGS84 và ngược lại, để đặt ảnh nền (vệ tinh, bản đồ
// đường) dưới các thửa. Cùng phép đổi với giao diện web (`scripts/ban_do/toa_do.py`, pyproj): múi chiếu ngang Mercator
// k = 0,9999, dời 500 km về phía Đông, elipxoit WGS84, bảy tham số VN-2000 → WGS84 theo Quyết định 05/2007/QĐ-BTNMT.
// Lệch so với pyproj dưới một centimet trong cả múi (test `MapGeodesyTests`).

public struct GeoCoordinate: Hashable, Sendable {
    public var latitude: Double
    public var longitude: Double

    public init(latitude: Double, longitude: Double) {
        self.latitude = latitude
        self.longitude = longitude
    }
}

public enum VN2000 {
    /// Kinh tuyến trục của bản đồ: Bắc Giang 107°00' (cùng `VN2000_KINH_TUYEN_TRUC` của `scripts/config.py`). Các tờ của
    /// Việt Yên (Bắc Giang cũ) đều vẽ theo kinh tuyến này.
    public static let defaultCentralMeridian = 107.0

    /// Lưới VN-2000 (x hướng Đông, y hướng Bắc, mét) → WGS84.
    public static func wgs84(_ point: MapPoint, centralMeridian: Double = defaultCentralMeridian) -> GeoCoordinate {
        let local = TransverseMercator.inverse(easting: point.x, northing: point.y, centralMeridian: centralMeridian)
        let shifted = Helmert.toWGS84.apply(Ellipsoid.cartesian(latitude: local.latitude, longitude: local.longitude))
        return Ellipsoid.geodetic(shifted)
    }

    /// WGS84 → lưới VN-2000 (x hướng Đông, y hướng Bắc, mét).
    public static func grid(_ coordinate: GeoCoordinate, centralMeridian: Double = defaultCentralMeridian) -> MapPoint {
        let shifted = Helmert.toWGS84.inverse.apply(Ellipsoid.cartesian(latitude: coordinate.latitude,
                                                                        longitude: coordinate.longitude))
        let local = Ellipsoid.geodetic(shifted)
        return TransverseMercator.forward(local, centralMeridian: centralMeridian)
    }
}

// MARK: - Elipxoit WGS84 (VN-2000 dùng cùng elipxoit, chỉ khác gốc và hướng)

enum Ellipsoid {
    static let a = 6_378_137.0
    static let f = 1 / 298.257223563
    static let e2 = f * (2 - f)

    static func cartesian(latitude: Double, longitude: Double) -> SIMD3<Double> {
        let phi = latitude * .pi / 180, lambda = longitude * .pi / 180
        let n = a / (1 - e2 * sin(phi) * sin(phi)).squareRoot()
        return SIMD3(n * cos(phi) * cos(lambda), n * cos(phi) * sin(lambda), n * (1 - e2) * sin(phi))
    }

    /// Bỏ độ cao: ảnh nền chỉ cần vị trí trên mặt.
    static func geodetic(_ p: SIMD3<Double>) -> GeoCoordinate {
        let lambda = atan2(p.y, p.x)
        let r = (p.x * p.x + p.y * p.y).squareRoot()
        var phi = atan2(p.z, r * (1 - e2))
        for _ in 0..<5 {
            let n = a / (1 - e2 * sin(phi) * sin(phi)).squareRoot()
            let h = r / cos(phi) - n
            phi = atan2(p.z, r * (1 - e2 * n / (n + h)))
        }
        return GeoCoordinate(latitude: phi * 180 / .pi, longitude: lambda * 180 / .pi)
    }
}

// MARK: - Bảy tham số (quy ước vectơ vị trí, như `+towgs84` của PROJ)

struct Helmert {
    var t: SIMD3<Double>
    /// Góc xoay, radian.
    var r: SIMD3<Double>
    /// Hệ số tỉ lệ, một phần triệu.
    var ppm: Double

    static let toWGS84: Helmert = {
        let arcSecond = Double.pi / (180 * 3600)
        return Helmert(t: SIMD3(-191.90441429, -39.30318279, -111.45032835),
                       r: SIMD3(-0.00928836, 0.01975479, -0.00427372) * arcSecond, ppm: 0.252906278)
    }()

    /// Chiều ngược: góc xoay và tỉ lệ cỡ 10⁻⁷ nên đổi dấu cả bảy tham số chỉ lệch phần trăm milimét.
    var inverse: Helmert { Helmert(t: -t, r: -r, ppm: -ppm) }

    func apply(_ p: SIMD3<Double>) -> SIMD3<Double> {
        let m = 1 + ppm * 1e-6
        return t + m * SIMD3(p.x - r.z * p.y + r.y * p.z,
                             r.z * p.x + p.y - r.x * p.z,
                             -r.y * p.x + r.x * p.y + p.z)
    }
}

// MARK: - Mercator ngang (chuỗi Krüger bậc 3, sai số dưới milimét trong múi 3°)

enum TransverseMercator {
    static let k0 = 0.9999
    static let falseEasting = 500_000.0
    private static let n = Ellipsoid.f / (2 - Ellipsoid.f)
    private static let bigA = Ellipsoid.a / (1 + n) * (1 + n * n / 4 + n * n * n * n / 64)
    private static let alpha = [n / 2 - 2 * n * n / 3 + 5 * n * n * n / 16, 13 * n * n / 48 - 3 * n * n * n / 5, 61 * n * n * n / 240]
    private static let beta = [n / 2 - 2 * n * n / 3 + 37 * n * n * n / 96, n * n / 48 + n * n * n / 15, 17 * n * n * n / 480]
    private static let delta = [2 * n - 2 * n * n / 3 - 2 * n * n * n, 7 * n * n / 3 - 8 * n * n * n / 5, 56 * n * n * n / 15]

    static func forward(_ c: GeoCoordinate, centralMeridian: Double) -> MapPoint {
        let phi = c.latitude * .pi / 180
        let dLambda = (c.longitude - centralMeridian) * .pi / 180
        let k = 2 * n.squareRoot() / (1 + n)
        let t = sinh(atanh(sin(phi)) - k * atanh(k * sin(phi)))
        let xi = atan(t / cos(dLambda))
        let eta = atanh(sin(dLambda) / (1 + t * t).squareRoot())
        var e = eta, nn = xi
        for j in 1...3 {
            let j2 = 2 * Double(j)
            e += alpha[j - 1] * cos(j2 * xi) * sinh(j2 * eta)
            nn += alpha[j - 1] * sin(j2 * xi) * cosh(j2 * eta)
        }
        return MapPoint(falseEasting + k0 * bigA * e, k0 * bigA * nn)
    }

    static func inverse(easting: Double, northing: Double, centralMeridian: Double) -> GeoCoordinate {
        let xi = northing / (k0 * bigA)
        let eta = (easting - falseEasting) / (k0 * bigA)
        var xi1 = xi, eta1 = eta
        for j in 1...3 {
            let j2 = 2 * Double(j)
            xi1 -= beta[j - 1] * sin(j2 * xi) * cosh(j2 * eta)
            eta1 -= beta[j - 1] * cos(j2 * xi) * sinh(j2 * eta)
        }
        let chi = asin(sin(xi1) / cosh(eta1))
        var phi = chi
        for j in 1...3 { phi += delta[j - 1] * sin(2 * Double(j) * chi) }
        let lambda = atan2(sinh(eta1), cos(xi1))
        return GeoCoordinate(latitude: phi * 180 / .pi, longitude: centralMeridian + lambda * 180 / .pi)
    }
}

// MARK: - Ô ảnh nền theo lưới Web Mercator

/// Một ô của lưới Web Mercator (như ô của Apple Maps / Google Maps): mức `z` chia thế giới thành 2^z × 2^z ô, `y` đếm từ
/// phía Bắc xuống.
public struct MapTileKey: Hashable, Sendable, CustomStringConvertible {
    public let z: Int
    public let x: Int
    public let y: Int

    public init(z: Int, x: Int, y: Int) {
        self.z = z
        self.x = x
        self.y = y
    }

    public var parent: MapTileKey? { z > 0 ? MapTileKey(z: z - 1, x: x >> 1, y: y >> 1) : nil }
    public var description: String { "\(z)/\(x)/\(y)" }
}

public enum WebMercator {
    private static let maxLatitude = 85.05112878

    /// Toạ độ chuẩn hoá của thế giới: x 0…1 từ kinh tuyến 180° Tây sang Đông, y 0…1 từ Bắc xuống Nam.
    public static func unit(_ c: GeoCoordinate) -> CGPoint {
        let phi = min(max(c.latitude, -maxLatitude), maxLatitude) * .pi / 180
        return CGPoint(x: (c.longitude + 180) / 360, y: (1 - log(tan(phi) + 1 / cos(phi)) / .pi) / 2)
    }

    public static func coordinate(unit: CGPoint) -> GeoCoordinate {
        let lat = atan(sinh(.pi * (1 - 2 * unit.y))) * 180 / .pi
        return GeoCoordinate(latitude: lat, longitude: unit.x * 360 - 180)
    }
}

/// Một ô ảnh nền đã đặt vào lưới VN-2000: ba góc theo toạ độ lưới (mét). Trong một ô, phép đổi Web Mercator → VN-2000
/// gần như một phép affine (độ hội tụ kinh tuyến ở Việt Yên chừng 0,3°), nên ô vẽ thành hình bình hành qua ba góc.
public struct MapBasemapTile: Sendable {
    public let key: MapTileKey
    public let topLeft: MapPoint
    public let topRight: MapPoint
    public let bottomLeft: MapPoint

    public init(key: MapTileKey, centralMeridian: Double = VN2000.defaultCentralMeridian) {
        self.key = key
        let count = Double(1 << key.z)
        func corner(_ dx: Int, _ dy: Int) -> MapPoint {
            let unit = CGPoint(x: (Double(key.x + dx)) / count, y: (Double(key.y + dy)) / count)
            return VN2000.grid(WebMercator.coordinate(unit: unit), centralMeridian: centralMeridian)
        }
        topLeft = corner(0, 0)
        topRight = corner(1, 0)
        bottomLeft = corner(0, 1)
    }

    public var bottomRight: MapPoint { bottomLeft + (topRight - topLeft) }

    /// Khung bao của ô, toạ độ lưới.
    public var box: MapRect { MapRect(points: [topLeft, topRight, bottomLeft, bottomRight]) }

    /// Phép đặt ảnh của ô vào toạ độ cảnh (y hướng Bắc, gốc `origin`): vẽ ảnh vào khung `0…1 × 0…1` sau phép này thì
    /// ảnh nằm đúng chỗ (góc dưới trái của ảnh ở `bottomLeft`).
    public func transform(origin: MapPoint) -> CGAffineTransform {
        let ex = topRight - topLeft, ey = topLeft - bottomLeft
        return CGAffineTransform(a: ex.x, b: ex.y, c: ey.x, d: ey.y, tx: bottomLeft.x - origin.x, ty: bottomLeft.y - origin.y)
    }
}

public enum MapBasemapPlan {
    /// Cạnh một ô trên màn hình mặc định, điểm (ô của Apple: to thì ít lượt chụp nền hơn).
    public static let tilePoints = 512.0
    /// Mức chi tiết cao nhất mặc định (ô 512 điểm ở mức 19 ≈ 0,14 m một điểm); phóng hơn thì phóng ảnh mức này lên.
    public static let maxZoom = 19
    public static let minZoom = 3
    /// Chu vi xích đạo Web Mercator, mét.
    private static let circumference = 2 * Double.pi * 6_378_137

    /// Mức ô hợp với `metersPerPoint` (mét lưới cho một điểm màn hình) ở vĩ độ `latitude`, ô `tilePoints` điểm.
    public static func zoom(metersPerPoint: Double, latitude: Double, tilePoints: Double = tilePoints,
                            maxZoom: Int = maxZoom) -> Int {
        guard metersPerPoint.isFinite, metersPerPoint > 0 else { return maxZoom }
        let level = log2(circumference * cos(latitude * .pi / 180) / (tilePoints * metersPerPoint))
        return min(max(Int(level.rounded()), minZoom), maxZoom)
    }

    /// Các ô phủ khung `rect` (toạ độ lưới VN-2000) ở mức hợp với `metersPerPoint`; nhiều hơn `limit` ô thì lùi mức.
    public static func tiles(covering rect: MapRect, metersPerPoint: Double, tilePoints: Double = tilePoints,
                             maxZoom: Int = maxZoom, centralMeridian: Double = VN2000.defaultCentralMeridian,
                             limit: Int = 48) -> [MapTileKey] {
        guard !rect.isEmpty, rect.width.isFinite, rect.height.isFinite else { return [] }
        let corners = [MapPoint(rect.minX, rect.minY), MapPoint(rect.maxX, rect.minY), MapPoint(rect.minX, rect.maxY),
                       MapPoint(rect.maxX, rect.maxY)]
        let geo = corners.map { VN2000.wgs84($0, centralMeridian: centralMeridian) }
        // Khung không nằm trong vùng Việt Nam (tờ chưa có gốc toạ độ, file lạ): không có nền.
        guard geo.allSatisfy({ (8...24.5).contains($0.latitude) && (102...110.5).contains($0.longitude) }) else { return [] }
        let units = geo.map(WebMercator.unit)
        let minU = units.map(\.x).min()!, maxU = units.map(\.x).max()!
        let minV = units.map(\.y).min()!, maxV = units.map(\.y).max()!
        var z = zoom(metersPerPoint: metersPerPoint, latitude: geo[0].latitude, tilePoints: tilePoints, maxZoom: maxZoom)
        while true {
            let count = Double(1 << z)
            let x0 = Int(floor(minU * count)), x1 = Int(floor(min(maxU * count, count - 1)))
            let y0 = Int(floor(minV * count)), y1 = Int(floor(min(maxV * count, count - 1)))
            if (x1 - x0 + 1) * (y1 - y0 + 1) <= limit || z <= minZoom {
                return (y0...y1).flatMap { y in (x0...x1).map { MapTileKey(z: z, x: $0, y: y) } }
            }
            z -= 1
        }
    }
}
