import Foundation
@testable import SmartDocCore

/// Đọc GeoJSON do GDAL xuất từ DGN V7 thành `DgnDrawing`, chỉ để đo bộ dựng thửa trên tờ thật khi chưa có bộ đọc DGN:
///
///     ogr2ogr -f GeoJSON tờ.geojson tờ.dgn -sql "select *, OGR_STYLE from elements"
///
/// GDAL ghi chữ 8 bit thô (không phải UTF-8) vào GeoJSON, nên file được đọc như Latin-1 để giữ nguyên từng byte. Chữ file
/// lưu UTF-16 thì GDAL đã đổi sang UTF-8: những chữ ấy được trả về như bộ đọc V7 sẽ làm (`unicode`, byte gốc FF FD +
/// UTF-16LE). Cỡ chữ, góc xoay, phông lấy từ OGR_STYLE; GDAL không cho chiều rộng chữ và mã căn lề nên coi rộng bằng
/// cao, căn trái dưới (đúng với V7).
enum CadastralGeoJSON {
    struct Failure: Error, CustomStringConvertible {
        var description: String
    }

    static func drawing(contentsOf url: URL) throws -> DgnDrawing {
        let data = try Data(contentsOf: url)
        guard let latin1 = String(data: data, encoding: .isoLatin1) else { throw Failure(description: "không đọc được") }
        let object = try JSONSerialization.jsonObject(with: Data(latin1.utf8))
        guard let root = object as? [String: Any], let features = root["features"] as? [[String: Any]] else {
            throw Failure(description: "không phải FeatureCollection")
        }
        var elements: [DgnElement] = []
        var bounds = MapRect.empty
        for feature in features {
            let properties = feature["properties"] as? [String: Any] ?? [:]
            func integer(_ key: String) -> Int { (properties[key] as? NSNumber)?.intValue ?? 0 }
            let type = integer("Type"), level = integer("Level"), color = integer("ColorIndex")
            let weight = integer("Weight"), style = integer("Style"), group = integer("GraphicGroup")
            guard let geometry = feature["geometry"] as? [String: Any], let kind = geometry["type"] as? String else {
                continue
            }
            func add(_ shape: DgnGeometry) {
                elements.append(DgnElement(type: type, level: level, color: color, weight: weight, style: style,
                                           geometry: shape, group: group))
            }
            func line(_ value: Any?) -> [MapPoint] {
                guard let coordinates = value as? [[Any]] else { return [] }
                return coordinates.compactMap { pair in
                    guard pair.count >= 2, let x = pair[0] as? NSNumber, let y = pair[1] as? NSNumber else { return nil }
                    let point = MapPoint(x.doubleValue, y.doubleValue)
                    bounds.include(point)
                    return point
                }
            }
            func addLine(_ points: [MapPoint]) {
                guard !points.isEmpty else { return }
                let closed = points.count >= 4 && points.first == points.last
                if closed && (type == 6 || type == 14 || type == 15) {
                    add(.polygon(Array(points.dropLast())))
                } else if points.count == 1 || (points.count == 2 && points[0] == points[1]) {
                    add(.point(points[0]))
                } else {
                    add(.polyline(points))
                }
            }
            switch kind {
            case "Point":
                guard let pair = geometry["coordinates"] as? [Any], pair.count >= 2,
                      let x = pair[0] as? NSNumber, let y = pair[1] as? NSNumber else { continue }
                let point = MapPoint(x.doubleValue, y.doubleValue)
                bounds.include(point)
                if let raw = properties["Text"] as? String {
                    add(.text(text(raw, style: properties["OGR_STYLE"] as? String ?? "", origin: point)))
                } else {
                    add(.point(point))
                }
            case "LineString":
                addLine(line(geometry["coordinates"]))
            case "MultiLineString":
                for part in geometry["coordinates"] as? [Any] ?? [] { addLine(line(part)) }
            case "Polygon":
                if let rings = geometry["coordinates"] as? [Any], let outer = rings.first {
                    let points = line(outer)
                    if points.count >= 4 { add(.polygon(Array(points.dropLast()))) }
                }
            case "MultiPolygon":
                for polygon in geometry["coordinates"] as? [Any] ?? [] {
                    if let rings = polygon as? [Any], let outer = rings.first {
                        let points = line(outer)
                        if points.count >= 4 { add(.polygon(Array(points.dropLast()))) }
                    }
                }
            default:
                continue
            }
        }
        return DgnDrawing(version: 7, elements: elements, bounds: bounds)
    }

    private static func text(_ raw: String, style: String, origin: MapPoint) -> DgnText {
        // Mỗi ký tự của chuỗi Latin-1 là một byte của file.
        var bytes: [UInt8] = []
        for scalar in raw.unicodeScalars {
            if scalar.value < 0x100 {
                bytes.append(UInt8(scalar.value))
            } else {
                bytes.append(contentsOf: Array(String(scalar).utf8))
            }
        }
        var unicode: String?
        if bytes.contains(where: { $0 >= 0x80 }), let utf8 = String(bytes: bytes, encoding: .utf8) {
            unicode = utf8
            bytes = [0xFF, 0xFD] + utf8.utf16.flatMap { [UInt8($0 & 0xFF), UInt8($0 >> 8)] }
        }
        let height = number(in: style, key: "s") ?? 1
        let angle = number(in: style, key: "a") ?? 0
        return DgnText(origin: origin, height: height, width: height, rotation: angle * .pi / 180, justification: 2,
                       font: font(in: style), bytes: bytes, unicode: unicode)
    }

    private static func number(in style: String, key: String) -> Double? {
        guard let range = style.range(of: ",\(key):") ?? style.range(of: "(\(key):") else { return nil }
        let rest = style[range.upperBound...]
        let digits = rest.prefix { "0123456789.-".contains($0) }
        return Double(digits)
    }

    private static let fontNames = ["STANDARD": 0, "WORKING": 1, "FANCY": 2, "ENGINEERING": 3, "NEWZERO": 4,
                                    "STENCEL": 5, "USTN_FANCY": 6, "COMPRESSED": 7, "STENCEQ": 8]

    private static func font(in style: String) -> Int {
        guard let range = style.range(of: ",f:") else { return 0 }
        let name = String(style[range.upperBound...].prefix { $0 != "," && $0 != ")" })
        if name.hasPrefix("MstnFont"), let value = Int(name.dropFirst(8)) { return value }
        return fontNames[name] ?? 0
    }
}
