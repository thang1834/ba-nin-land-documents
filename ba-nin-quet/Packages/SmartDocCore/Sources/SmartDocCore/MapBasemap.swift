import CoreGraphics
import Foundation
import ImageIO
#if canImport(MapKit)
import MapKit
#endif
#if canImport(UIKit)
import UIKit
#elseif canImport(AppKit)
import AppKit
#endif

/// Ảnh nền dưới bản đồ địa chính: bản đồ Apple (MapKit) hay Google Maps.
public enum MapBasemap: String, CaseIterable, Identifiable, Sendable {
    case none
    case standard, satellite, hybrid
    case googleRoad, googleSatellite, googleHybrid

    public enum Source: Sendable { case apple, google }

    public var id: String { rawValue }

    public var source: Source? {
        switch self {
        case .none: nil
        case .standard, .satellite, .hybrid: .apple
        case .googleRoad, .googleSatellite, .googleHybrid: .google
        }
    }

    public static let apple: [MapBasemap] = [.standard, .satellite, .hybrid]
    public static let google: [MapBasemap] = [.googleRoad, .googleSatellite, .googleHybrid]

    /// Tên trong nhóm nguồn (mục chọn chia nhóm Apple / Google).
    public var title: String {
        switch self {
        case .none: "Không nền"
        case .standard, .googleRoad: "Bản đồ"
        case .satellite, .googleSatellite: "Vệ tinh"
        case .hybrid, .googleHybrid: "Vệ tinh có nhãn"
        }
    }

    /// Tên đủ cả nguồn, cho chỗ không có tên nhóm.
    public var fullTitle: String {
        switch source {
        case .apple: "Apple · \(title)"
        case .google: "Google · \(title)"
        case nil: title
        }
    }

    public var systemImage: String {
        switch self {
        case .none: "square.dashed"
        case .standard, .googleRoad: "map"
        case .satellite, .googleSatellite: "globe.asia.australia"
        case .hybrid, .googleHybrid: "globe.asia.australia.fill"
        }
    }

    /// Ảnh chụp thật (tối, nhiều màu): nét bản đồ vẽ màu sáng như trên nền tối.
    public var isImagery: Bool { [.satellite, .hybrid, .googleSatellite, .googleHybrid].contains(self) }

    /// Cạnh một ô trên màn hình, điểm: Apple chụp từng ô nên ô to cho ít lượt chụp; Google trả ô 256 điểm (512 điểm ảnh).
    public var tilePoints: Double { source == .google ? 256 : MapBasemapPlan.tilePoints }
    public var maxZoom: Int { source == .google ? 20 : MapBasemapPlan.maxZoom }

    /// Lựa chọn đã lưu (khoá `mapBasemap`, chung cho Mac và iPhone).
    public static var saved: MapBasemap {
        get { UserDefaults.standard.string(forKey: "mapBasemap").flatMap(MapBasemap.init(rawValue:)) ?? .none }
        set { UserDefaults.standard.set(newValue.rawValue, forKey: "mapBasemap") }
    }

    /// Địa chỉ ô Google (`lyrs`: m bản đồ, s vệ tinh, y vệ tinh có nhãn), ảnh 512 điểm ảnh; chia đều bốn máy mt0…mt3.
    func googleURL(_ tile: MapTileKey) -> URL? {
        let layer: String
        switch self {
        case .googleRoad: layer = "m"
        case .googleSatellite: layer = "s"
        case .googleHybrid: layer = "y"
        default: return nil
        }
        let server = (tile.x + tile.y) & 3
        return URL(string: "https://mt\(server).google.com/vt/lyrs=\(layer)&hl=vi&x=\(tile.x)&y=\(tile.y)&z=\(tile.z)&scale=2")
    }
}

#if canImport(MapKit)

/// Kho ảnh nền theo ô Web Mercator, giữ trong bộ nhớ. Apple: mỗi ô chụp một lần bằng `MKMapSnapshotter` (ô 512 điểm, ảnh
/// gấp đôi điểm ảnh; MapKit không cho lưu ảnh bản đồ ra đĩa), tối đa ba ô một lúc. Google: tải ô 256 điểm qua
/// `URLSession`, bộ đệm đĩa theo hạn Google ghi trong ô (hàng tháng), tối đa sáu ô một lúc. Ô xin sau lấy trước (kéo bản đồ
/// đi thì chỗ đang nhìn hiện trước). Dùng được từ mọi luồng: khung vẽ iPhone xin ảnh từ luồng vẽ ô của `CATiledLayer`.
public final class MapBasemapStore: @unchecked Sendable {
    public static let shared = MapBasemapStore()
    /// Báo một ô vừa có ảnh, ở luồng chính.
    public typealias Notify = @Sendable (MapBasemap, MapTileKey) -> Void

    private struct Key: Hashable {
        let style: MapBasemap
        let tile: MapTileKey
    }

    private static let maxQueued = 128
    /// Ô hỏng (mất mạng, MapKit báo bận) thì chờ ngần này giây mới xin lại.
    private static let retryAfter: TimeInterval = 15
    /// Mép mỗi ô vẽ chồng lên ô bên cạnh chừng một điểm ảnh, để khỏi hở đường tóc giữa hai ô.
    private static let overlap: CGFloat = 0.001
    /// Ảnh Apple chụp rộng thêm ngần này cạnh ô mỗi phía rồi cắt bỏ: MapKit in logo "Bản đồ" và chữ pháp lý ở góc mỗi
    /// ảnh chụp, và nhãn sát mép bị cắt cụt.
    private static let snapshotMargin = 0.125

    private let images = NSCache<NSString, CGImage>()
    private let lock = NSLock()
    private var waiting: [Key: [ObjectIdentifier: Notify]] = [:]
    private var queue: [Key] = []
    private var running: [MapBasemap.Source: Int] = [:]
    private var failed: [Key: Date] = [:]
    private var geometry: [MapTileKey: MapBasemapTile] = [:]

    private let session: URLSession = {
        let configuration = URLSessionConfiguration.default
        // Mac không chạy trong sandbox: Caches là thư mục chung của người dùng, nên đặt dưới mã gói.
        let folder = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appendingPathComponent(Bundle.main.bundleIdentifier ?? "SmartDocCore", isDirectory: true)
            .appendingPathComponent("MapTiles", isDirectory: true)
        configuration.urlCache = URLCache(memoryCapacity: 0, diskCapacity: 512 << 20, directory: folder)
        configuration.requestCachePolicy = .returnCacheDataElseLoad
        configuration.httpMaximumConnectionsPerHost = 2
        configuration.timeoutIntervalForRequest = 20
        return URLSession(configuration: configuration)
    }()

    init() {
        images.totalCostLimit = 192 << 20
    }

    public func image(_ tile: MapTileKey, style: MapBasemap) -> CGImage? {
        images.object(forKey: Self.name(style, tile) as NSString)
    }

    /// Vị trí ô trên lưới VN-2000, tính một lần mỗi ô.
    public func tile(_ key: MapTileKey) -> MapBasemapTile {
        if let known = lock.withLock({ geometry[key] }) { return known }
        let tile = MapBasemapTile(key: key)
        lock.withLock {
            if geometry.count > 4000 { geometry.removeAll(keepingCapacity: true) }
            geometry[key] = tile
        }
        return tile
    }

    /// Xin ảnh cho các ô chưa có. Mỗi `observer` chỉ được báo một lần cho mỗi ô dù xin nhiều lượt; ô gần giữa danh sách
    /// lấy trước.
    public func load(_ tiles: [MapTileKey], style: MapBasemap, observer: AnyObject, notify: @escaping Notify) {
        guard style != .none, !tiles.isEmpty else { return }
        let id = ObjectIdentifier(observer)
        let center = CGPoint(x: Double(tiles.map(\.x).reduce(0, +)) / Double(tiles.count),
                             y: Double(tiles.map(\.y).reduce(0, +)) / Double(tiles.count))
        // Xa giữa vào hàng trước: hàng lấy từ cuối.
        let ordered = tiles.sorted { hypot(Double($0.x) - center.x, Double($0.y) - center.y)
            > hypot(Double($1.x) - center.x, Double($1.y) - center.y) }
        let now = Date()
        lock.withLock {
            for tile in ordered where image(tile, style: style) == nil {
                let key = Key(style: style, tile: tile)
                if let at = failed[key], now.timeIntervalSince(at) < Self.retryAfter { continue }
                failed[key] = nil
                if waiting[key] == nil {
                    waiting[key] = [id: notify]
                    queue.append(key)
                } else {
                    waiting[key]![id] = notify
                    // Còn trong hàng thì đưa lên đầu: vừa được xin lại.
                    if let index = queue.firstIndex(of: key) {
                        queue.remove(at: index)
                        queue.append(key)
                    }
                }
            }
            while queue.count > Self.maxQueued {
                waiting[queue.removeFirst()] = nil
            }
        }
        pump()
    }

    /// Vẽ nền vào `context` đang ở toạ độ cảnh (mét, y hướng Bắc, gốc `origin` của cảnh). `visible` là phần cần vẽ (toạ độ
    /// cảnh), `metersPerPoint` là số mét cho một điểm màn hình. Ô chưa có ảnh thì vẽ tạm ảnh của ô cha đã có và xin ảnh;
    /// ảnh về thì `notify` báo để vẽ lại.
    public func draw(in context: CGContext, origin: MapPoint, visible: CGRect, metersPerPoint: Double, style: MapBasemap,
                     observer: AnyObject, notify: @escaping Notify) {
        guard style != .none, !visible.isNull, !visible.isEmpty else { return }
        let world = MapRect(minX: visible.minX + origin.x, minY: visible.minY + origin.y,
                            maxX: visible.maxX + origin.x, maxY: visible.maxY + origin.y)
        let keys = MapBasemapPlan.tiles(covering: world, metersPerPoint: metersPerPoint, tilePoints: style.tilePoints,
                                        maxZoom: style.maxZoom)
        guard !keys.isEmpty else { return }
        var ready: [(MapTileKey, CGImage)] = []
        var stand: [MapTileKey: CGImage] = [:]
        var missing: [MapTileKey] = []
        for key in keys {
            if let image = image(key, style: style) {
                ready.append((key, image))
                continue
            }
            missing.append(key)
            var up = key.parent
            while let parent = up, key.z - parent.z <= 5 {
                if let image = stand[parent] ?? image(parent, style: style) {
                    stand[parent] = image
                    break
                }
                up = parent.parent
            }
        }
        if !missing.isEmpty { load(missing, style: style, observer: observer, notify: notify) }

        context.saveGState()
        context.interpolationQuality = .high
        let rect = CGRect(x: -Self.overlap, y: -Self.overlap, width: 1 + 2 * Self.overlap, height: 1 + 2 * Self.overlap)
        for (key, image) in stand.sorted(by: { $0.key.z < $1.key.z }) + ready {
            context.saveGState()
            context.concatenate(tile(key).transform(origin: origin))
            context.draw(image, in: rect)
            context.restoreGState()
        }
        context.restoreGState()
    }

    // MARK: Lấy ảnh

    private static func name(_ style: MapBasemap, _ tile: MapTileKey) -> String { "\(style.rawValue)/\(tile)" }

    private static func capacity(_ source: MapBasemap.Source) -> Int { source == .google ? 6 : 3 }

    private func pump() {
        let starts: [Key] = lock.withLock {
            var keys: [Key] = []
            var index = queue.count - 1
            while index >= 0 {
                let key = queue[index]
                if let source = key.style.source, running[source, default: 0] < Self.capacity(source) {
                    running[source, default: 0] += 1
                    keys.append(key)
                    queue.remove(at: index)
                }
                index -= 1
            }
            return keys
        }
        for key in starts {
            if key.style.source == .google { fetch(key) } else { snapshot(key) }
        }
    }

    private func fetch(_ key: Key) {
        guard let url = key.style.googleURL(key.tile) else { return finish(key, image: nil) }
        var request = URLRequest(url: url)
        request.setValue("Mozilla/5.0", forHTTPHeaderField: "User-Agent")
        session.dataTask(with: request) { data, response, _ in
            let ok = (response as? HTTPURLResponse).map { (200..<300).contains($0.statusCode) } ?? false
            let image = ok ? data.flatMap { CGImageSourceCreateWithData($0 as CFData, nil) }
                .flatMap { CGImageSourceCreateImageAtIndex($0, 0, nil) } : nil
            self.finish(key, image: image)
        }.resume()
    }

    private func snapshot(_ key: Key) {
        let options = MKMapSnapshotter.Options()
        let side = MKMapSize.world.width / Double(1 << key.tile.z)
        let margin = Self.snapshotMargin
        options.mapRect = MKMapRect(x: (Double(key.tile.x) - margin) * side, y: (Double(key.tile.y) - margin) * side,
                                    width: side * (1 + 2 * margin), height: side * (1 + 2 * margin))
        let points = key.style.tilePoints * (1 + 2 * margin)
        options.size = CGSize(width: points, height: points)
        options.preferredConfiguration = Self.configuration(key.style)
        #if canImport(UIKit)
        options.traitCollection = UITraitCollection { traits in
            traits.displayScale = 2
            traits.userInterfaceStyle = .light
        }
        #else
        options.appearance = NSAppearance(named: .aqua)
        #endif
        let snapshotter = MKMapSnapshotter(options: options)
        snapshotter.start(with: .global(qos: .userInitiated)) { [snapshotter] snapshot, _ in
            _ = snapshotter
            let image = snapshot.flatMap(Self.cgImage).flatMap { image -> CGImage? in
                let inset = (Double(image.width) * margin / (1 + 2 * margin)).rounded()
                return image.cropping(to: CGRect(x: inset, y: inset, width: Double(image.width) - 2 * inset,
                                                 height: Double(image.height) - 2 * inset))
            }
            self.finish(key, image: image)
        }
    }

    private func finish(_ key: Key, image: CGImage?) {
        let listeners: [Notify] = lock.withLock {
            if let source = key.style.source { running[source, default: 1] -= 1 }
            if let image {
                images.setObject(image, forKey: Self.name(key.style, key.tile) as NSString, cost: image.bytesPerRow * image.height)
            } else {
                failed[key] = Date()
            }
            return waiting.removeValue(forKey: key).map { Array($0.values) } ?? []
        }
        if image != nil, !listeners.isEmpty {
            DispatchQueue.main.async { listeners.forEach { $0(key.style, key.tile) } }
        }
        pump()
    }

    private static func configuration(_ style: MapBasemap) -> MKMapConfiguration {
        switch style {
        case .satellite:
            return MKImageryMapConfiguration(elevationStyle: .flat)
        case .hybrid:
            let configuration = MKHybridMapConfiguration(elevationStyle: .flat)
            configuration.pointOfInterestFilter = .excludingAll
            return configuration
        default:
            // Màu dịu để nét thửa nổi lên trên.
            let configuration = MKStandardMapConfiguration(elevationStyle: .flat, emphasisStyle: .muted)
            configuration.pointOfInterestFilter = .excludingAll
            return configuration
        }
    }

    private static func cgImage(_ snapshot: MKMapSnapshotter.Snapshot) -> CGImage? {
        #if canImport(UIKit)
        snapshot.image.cgImage
        #else
        snapshot.image.cgImage(forProposedRect: nil, context: nil, hints: nil)
        #endif
    }
}

#endif
