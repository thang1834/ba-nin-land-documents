import Foundation

// Dựng thửa đất (nhãn + ranh) từ bản vẽ địa chính. Luật dựa trên đặc điểm đo trên 36 tờ V7 thật của ba xã, không dựa
// vào số level cố định, vì mỗi tờ một kiểu: nhãn thửa có tờ ở level 13, có tờ 12, 14, 17, 18, 21, 22, 26; ranh có tờ ở
// level 10 (Cẩm Lý, Vũ Xá), có tờ ở level 20 (Đan Hội); có tờ ghi hai bộ nhãn cỡ chữ khác nhau cho cùng các thửa.
//
// Giả định:
// - Nhãn thửa là các chữ cỡ gần nhau đặt sát nhau: số thửa (số nguyên), diện tích (số có phần thập phân, dấu chấm hoặc
//   phẩy), mã loại đất (chữ hoa, có thể ghép "ONT+CLN"); thường cùng level, có tờ để ba phần ở ba level. Level nhãn là
//   level có nhiều cặp số thửa + diện tích; số thửa chỉ lấy ở level nhãn, nên số hiệu điểm, số toạ độ lưới, số tờ ở
//   khung bị loại. Bảng kê thửa (số xếp thẳng hàng, trùng số với nhãn trên bản đồ) chỉ dùng để bù diện tích/mã; hình
//   vẽ phóng thửa nhỏ và nhãn lặp không thành thửa thứ hai khi số ấy đã có thửa nhận ranh.
// - Ranh thửa là đường/đường gấp khúc/vùng kín ở các level được chọn bằng cách thử: level (hay tổ hợp level) nào cho
//   nhiều thửa có mặt kín khớp diện tích ghi trên nhãn nhất thì là ranh. Khung tờ, lưới toạ độ, ký hiệu, nhà... tự bị
//   loại vì thêm vào làm số thửa khớp giảm hoặc không tăng. Phần tử thuộc cell (ký hiệu) và elip không dùng làm ranh.
// - Tên chủ là chữ dạng tên người/tổ chức (hai từ trở lên, viết hoa chữ đầu, không có số) ở level có nhiều tên khác
//   nhau nằm trong các thửa; level chỉ lặp vài giá trị (tên thôn, tên xã ghi cho từng thửa) bị loại.

/// Kết quả dựng thửa kèm các level đã nhận ra, để kiểm tra và hiển thị.
public struct CadastralAnalysis: Sendable {
    public var index: CadastralSheetIndex
    /// Level chứa nhãn thửa, level chính (nhiều nhãn đủ số + diện tích nhất) đứng đầu.
    public var labelLevels: [Int]
    /// Level dùng dựng ranh thửa.
    public var boundaryLevels: [Int]
    /// Level chứa tên chủ, nil khi tờ không ghi.
    public var ownerLevel: Int?
    /// Đếm nhãn không nhận được ranh theo lý do, và số nhãn của bảng kê đã bỏ; để soát chất lượng.
    public var notes: [String: Int] = [:]

    public init(index: CadastralSheetIndex, labelLevels: [Int], boundaryLevels: [Int], ownerLevel: Int?) {
        self.index = index
        self.labelLevels = labelLevels
        self.boundaryLevels = boundaryLevels
        self.ownerLevel = ownerLevel
    }
}

public enum CadastralIndex {
    /// Dung sai gộp đầu mút và bắt chữ T, mét.
    static let tolerance = 0.01

    public static func build(_ drawing: DgnDrawing) -> CadastralSheetIndex {
        analyze(drawing).index
    }

    /// Dựng thửa và cho biết level nhãn, level ranh, level tên chủ đã nhận ra. `boundaryLevels` khác nil thì dùng đúng
    /// các level ấy làm ranh thay vì tự chọn (để người dùng sửa khi tờ vẽ khác lệ).
    public static func analyze(_ drawing: DgnDrawing, boundaryLevels forcedLevels: Set<Int>? = nil)
        -> CadastralAnalysis {
        let origin = localOrigin(drawing)
        let words = collectWords(drawing, origin: origin)
        let labels = CadastralLabels(words: words)
        let sheetBounds = drawing.bounds.isEmpty ? MapRect(points: words.map { $0.center + origin }) : drawing.bounds
        guard !labels.parcelLabels.isEmpty else {
            return CadastralAnalysis(index: CadastralSheetIndex(parcels: [], bounds: sheetBounds), labelLevels: [],
                                     boundaryLevels: [], ownerLevel: nil)
        }

        // Đồ thị chung của mọi level có nét; mỗi level một bit.
        var lengthByLevel: [Int: Double] = [:]
        for element in drawing.elements where element.cell == nil && element.type != 15 {
            switch element.geometry {
            case .polyline(let points): lengthByLevel[element.level, default: 0] += pathLength(points, closed: false)
            case .polygon(let points): lengthByLevel[element.level, default: 0] += pathLength(points, closed: true)
            default: break
            }
        }
        let candidateLevels = lengthByLevel.filter { $0.value > 0 }
            .sorted { $0.value > $1.value || ($0.value == $1.value && $0.key < $1.key) }
            .prefix(63).map(\.key)
        var bitOfLevel: [Int: UInt64] = [:]
        for (index, level) in candidateLevels.enumerated() { bitOfLevel[level] = 1 << UInt64(index) }
        var segments: [CadastralPlanarGraph.Segment] = []
        for element in drawing.elements where element.cell == nil && element.type != 15 {
            guard let bit = bitOfLevel[element.level] else { continue }
            switch element.geometry {
            case .polyline(let points):
                for k in points.indices.dropLast() where isFinite(points[k]) && isFinite(points[k + 1]) {
                    segments.append(.init(a: points[k], b: points[k + 1], mask: bit))
                }
            case .polygon(let points) where points.count >= 2:
                for k in points.indices {
                    let next = points[(k + 1) % points.count]
                    if isFinite(points[k]) && isFinite(next) {
                        segments.append(.init(a: points[k], b: next, mask: bit))
                    }
                }
            default: break
            }
        }
        let graph = CadastralPlanarGraph(segments: segments, origin: origin, tolerance: tolerance)

        // Chọn level ranh: thử từng level, rồi thêm dần level làm tăng số thửa khớp.
        var chosenMask: UInt64 = 0
        var chosenScore = 0.0
        if let forcedLevels {
            for level in forcedLevels { chosenMask |= bitOfLevel[level] ?? 0 }
        } else if !candidateLevels.isEmpty {
            var singles: [(level: Int, score: Double)] = []
            for level in candidateLevels {
                singles.append((level, labels.score(graph.faces(mask: bitOfLevel[level]!))))
            }
            singles.sort { $0.score > $1.score }
            if singles[0].score > 0 {
                chosenMask = bitOfLevel[singles[0].level]!
                chosenScore = singles[0].score
                for _ in 0..<2 {
                    var changed = false
                    for candidate in singles.dropFirst() where chosenMask & bitOfLevel[candidate.level]! == 0 {
                        let trial = chosenMask | bitOfLevel[candidate.level]!
                        let score = labels.score(graph.faces(mask: trial))
                        if score >= chosenScore + 0.5 {
                            chosenMask = trial
                            chosenScore = score
                            changed = true
                        }
                    }
                    if !changed { break }
                }
            }
        }
        let faces = graph.faces(mask: chosenMask)
        let boundaryLevels = candidateLevels.filter { chosenMask & bitOfLevel[$0]! != 0 }.sorted()

        var (parcels, parcelFaces, notes) = labels.parcels(faces: faces, origin: origin)
        let ownerLevel = assignOwners(&parcels, parcelFaces: parcelFaces, words: words, labels: labels, faces: faces,
                                      origin: origin)
        parcels.sort { ($0.number, $0.label.y, $0.label.x) < ($1.number, $1.label.y, $1.label.x) }
        var analysis = CadastralAnalysis(index: CadastralSheetIndex(parcels: parcels, bounds: sheetBounds),
                                         labelLevels: labels.labelLevels, boundaryLevels: boundaryLevels,
                                         ownerLevel: ownerLevel)
        analysis.notes = notes
        return analysis
    }

    // MARK: - Chữ

    /// Gốc toạ độ cục bộ: tâm khung bản vẽ làm tròn tới mét.
    private static func localOrigin(_ drawing: DgnDrawing) -> MapPoint {
        var bounds = isFinite(drawing.bounds) ? drawing.bounds : .empty
        if bounds.isEmpty {
            for element in drawing.elements {
                switch element.geometry {
                case .polyline(let points), .polygon(let points):
                    for point in points where isFinite(point) { bounds.include(point) }
                case .text(let text): if isFinite(text.origin) { bounds.include(text.origin) }
                case .point(let point): if isFinite(point) { bounds.include(point) }
                }
            }
        }
        guard !bounds.isEmpty else { return MapPoint(0, 0) }
        return MapPoint(bounds.center.x.rounded(), bounds.center.y.rounded())
    }

    /// Toạ độ dùng được: hữu hạn và không xa quá 10 000 km (phần tử hỏng không làm tràn lưới).
    @inline(__always) static func isFinite(_ point: MapPoint) -> Bool {
        point.x.isFinite && point.y.isFinite && abs(point.x) < 1e7 && abs(point.y) < 1e7
    }

    private static func isFinite(_ rect: MapRect) -> Bool {
        !rect.isEmpty && isFinite(MapPoint(rect.minX, rect.minY)) && isFinite(MapPoint(rect.maxX, rect.maxY))
    }

    static func collectWords(_ drawing: DgnDrawing, origin: MapPoint) -> [CadastralWord] {
        var words: [CadastralWord] = []
        for element in drawing.elements {
            guard case .text(let text) = element.geometry, isFinite(text.origin), text.rotation.isFinite else { continue }
            let value = VietnameseLegacyText.text(of: text)
            guard !value.isEmpty else { continue }
            let height = text.height > 0 && text.height < 1e4 ? text.height : 1
            let center = textCenter(text, count: value.count, height: height, version: drawing.version) - origin
            let charWidth = text.width > 0 && text.width < 1e4 ? text.width : height
            words.append(CadastralWord(level: element.level, text: value, origin: text.origin - origin, center: center,
                                       halfLength: Double(value.count) * charWidth / 2, height: height,
                                       rotation: text.rotation, kind: CadastralWord.classify(value)))
        }
        return words
    }

    /// Tâm dòng chữ: V7 lưu góc dưới trái bất kể căn lề; V8 lưu điểm căn lề theo mã justification.
    static func textCenter(_ text: DgnText, count: Int, height: Double, version: Int) -> MapPoint {
        let charWidth = text.width > 0 && text.width < 1e4 ? text.width : height
        let length = Double(count) * charWidth
        var horizontal = 0.0, vertical = 0.0
        if version >= 8 {
            switch text.justification / 6 {
            case 1: horizontal = 0.5
            case 2: horizontal = 1
            default: horizontal = 0
            }
            switch text.justification % 6 {
            case 0: vertical = 1
            case 1: vertical = 0.5
            default: vertical = 0
            }
        }
        let dx = (0.5 - horizontal) * length, dy = (0.5 - vertical) * height
        let c = cos(text.rotation), s = sin(text.rotation)
        return MapPoint(text.origin.x + dx * c - dy * s, text.origin.y + dx * s + dy * c)
    }

    private static func pathLength(_ points: [MapPoint], closed: Bool) -> Double {
        guard points.count >= 2 else { return 0 }
        var total = 0.0
        for k in points.indices.dropFirst() { total += points[k - 1].distance(to: points[k]) }
        if closed { total += points[points.count - 1].distance(to: points[0]) }
        return total
    }

    // MARK: - Tên chủ

    /// Gắn tên chủ cho thửa; trả level tên chủ chính.
    ///
    /// Chữ dạng tên ứng viên: không phải địa danh ("Thôn ...", "Xóm ...", "Xã ..."), là tên người (họ người Việt, kể
    /// cả họ viết tắt), tổ chức (UBND, HTX...), hoặc chữ khác ở level mà tên người chiếm đa số và không lặp y hệt ở quá
    /// nhiều chỗ (tên xứ đồng, tên thôn ghi cho từng thửa). Tên người lặp nhiều vẫn giữ: một hộ có thể đứng tên hàng
    /// chục thửa. Mỗi chữ thuộc thửa gần nhất trong cùng mặt (thửa không ranh: trong 6
    /// lần cỡ chữ nhãn). Level tên chủ: level có ứng viên phủ nhiều thửa, ưu tiên level không phải level nhãn (bộ nhãn
    /// nhỏ ba dòng có kèm tên thôn). Mỗi thửa lấy ứng viên ở level ưu tiên nhất, gần nhãn nhất; tên người đứng ngay
    /// dòng trên/dưới nó (vợ chồng) được nối vào bằng ", " theo thứ tự từ trên xuống.
    private static func assignOwners(_ parcels: inout [CadastralParcel], parcelFaces: [Int?], words: [CadastralWord],
                                     labels: CadastralLabels, faces: CadastralFaces, origin: MapPoint) -> Int? {
        guard !parcels.isEmpty else { return nil }
        var nameLike = words.indices.filter {
            words[$0].isNameLike && (words[$0].isOrganization || !words[$0].isPlaceName)
        }
        guard !nameLike.isEmpty else { return nil }
        var personShare: [Int: (persons: Int, total: Int)] = [:]
        var repeats: [String: Int] = [:]
        for index in nameLike {
            let word = words[index]
            personShare[word.level, default: (0, 0)].total += 1
            if word.isPersonName { personShare[word.level, default: (0, 0)].persons += 1 }
            repeats[word.text, default: 0] += 1
        }
        let repeatLimit = max(10, labels.parcelLabels.count / 50)
        nameLike = nameLike.filter { index in
            let word = words[index]
            if word.isOrganization || word.isPersonName { return true }
            guard repeats[word.text, default: 0] <= repeatLimit else { return false }
            let share = personShare[word.level] ?? (0, 1)
            return share.persons * 2 >= share.total
        }
        guard !nameLike.isEmpty else { return nil }

        let anchors = parcels.map { $0.label - origin }
        var parcelsInFace: [Int: [Int]] = [:]
        for (index, face) in parcelFaces.enumerated() {
            if let face { parcelsInFace[face, default: []].append(index) }
        }
        let grid = CadastralPointGrid(points: anchors, cell: max(labels.typicalHeight * 8, 2))
        let reach = labels.typicalHeight * 6
        func owner(of word: CadastralWord) -> (parcel: Int, face: Int?)? {
            if let face = faces.smallestFace(containing: word.center), let inFace = parcelsInFace[face] {
                let parcel = inFace.min { anchors[$0].distance(to: word.center) < anchors[$1].distance(to: word.center) }!
                return (parcel, face)
            }
            var best: Int?
            var bestDistance = reach
            grid.forEach(near: word.center, radius: reach) { index in
                guard parcelFaces[index] == nil else { return }
                let distance = anchors[index].distance(to: word.center)
                if distance < bestDistance {
                    bestDistance = distance
                    best = index
                }
            }
            return best.map { ($0, nil) }
        }

        var candidates: [Int: [Int]] = [:]
        var byLevel: [Int: [(word: Int, parcel: Int)]] = [:]
        for index in nameLike {
            guard let hit = owner(of: words[index]) else { continue }
            candidates[hit.parcel, default: []].append(index)
            byLevel[words[index].level, default: []].append((index, hit.parcel))
        }
        let labelLevels = Set(labels.labelLevels)
        var ranked: [(level: Int, coverage: Int)] = []
        for (level, hits) in byLevel {
            let distinctNames = Set(hits.map { words[$0.word].text }).count
            let coverage = Set(hits.map(\.parcel)).count
            guard distinctNames >= max(2, hits.count / 20), coverage >= max(2, parcels.count / 20) else { continue }
            ranked.append((level, coverage))
        }
        ranked.sort { a, b in
            let aLabel = labelLevels.contains(a.level), bLabel = labelLevels.contains(b.level)
            if aLabel != bLabel { return !aLabel }
            return a.coverage > b.coverage || (a.coverage == b.coverage && a.level < b.level)
        }
        guard !ranked.isEmpty else { return nil }
        let rank = Dictionary(uniqueKeysWithValues: ranked.enumerated().map { ($0.element.level, $0.offset) })

        for (parcel, list) in candidates {
            let usable = list.filter { rank[words[$0].level] != nil }
            guard let chosen = usable.min(by: { a, b in
                let rankA = rank[words[a].level]!, rankB = rank[words[b].level]!
                if rankA != rankB { return rankA < rankB }
                return anchors[parcel].distance(to: words[a].center) < anchors[parcel].distance(to: words[b].center)
            }) else { continue }
            // Khối tên: tên người ở dòng liền trên/dưới (cách không quá 3 lần cỡ chữ, thẳng cột), nối theo thứ tự trên
            // xuống.
            let head = words[chosen]
            var block = [chosen]
            var frontier = [chosen]
            while let current = frontier.popLast(), block.count < 3 {
                for other in list where !block.contains(other) && words[other].isPersonName {
                    let word = words[other], base = words[current]
                    let c = cos(base.rotation), s = sin(base.rotation)
                    let dx = word.center.x - base.center.x, dy = word.center.y - base.center.y
                    let along = dx * c + dy * s, across = -dx * s + dy * c
                    let size = max(word.height, base.height)
                    if abs(across) <= size * 3, abs(across) >= size * 0.5, abs(along) <= size * 2,
                       word.text != head.text, block.count < 3 {
                        block.append(other)
                        frontier.append(other)
                    }
                }
            }
            let c = cos(head.rotation), s = sin(head.rotation)
            block.sort { a, b in
                let ya = -words[a].center.x * s + words[a].center.y * c
                let yb = -words[b].center.x * s + words[b].center.y * c
                return ya > yb
            }
            parcels[parcel].owner = block.map { words[$0].text }.joined(separator: ", ")
        }
        return ranked[0].level
    }
}

// MARK: - Chữ đã phân loại

struct CadastralWord {
    enum Kind: Equatable {
        case number(Int)
        case area(Double)
        case code(String)
        case other
    }

    var level: Int
    var text: String
    /// Điểm gốc như file lưu, toạ độ cục bộ (để nhận ra chữ xếp thẳng hàng của bảng).
    var origin: MapPoint
    /// Tâm dòng chữ, toạ độ cục bộ.
    var center: MapPoint
    /// Nửa chiều dài dòng chữ (số ký tự × rộng ký tự / 2), mét.
    var halfLength: Double
    var height: Double
    var rotation: Double
    var kind: Kind

    /// Khoảng hở giữa khung dòng chữ này và khung dòng chữ kia, đo trong hệ trục của dòng này (chữ cùng một nhãn thường
    /// cùng góc xoay; khác góc thì coi khung kia là hình vuông bao). Không phụ thuộc căn lề: V8 hay đặt mã loại đất căn
    /// phải sát vạch phân số, tâm chữ mã cách tâm số thửa xa dù hai chữ gần nhau.
    func gap(to other: CadastralWord) -> Double {
        let dx = other.center.x - center.x, dy = other.center.y - center.y
        let c = cos(rotation), s = sin(rotation)
        let along = dx * c + dy * s, across = -dx * s + dy * c
        var turn = (other.rotation - rotation).truncatingRemainder(dividingBy: .pi)
        if turn < 0 { turn += .pi }
        let aligned = turn < 0.2 || turn > .pi - 0.2
        let otherAlong = aligned ? other.halfLength : max(other.halfLength, other.height / 2)
        let otherAcross = aligned ? other.height / 2 : max(other.halfLength, other.height / 2)
        let gapAlong = max(0, abs(along) - halfLength - otherAlong)
        let gapAcross = max(0, abs(across) - height / 2 - otherAcross)
        return hypot(gapAlong, gapAcross)
    }

    var number: Int? { if case .number(let value) = kind { return value } else { return nil } }

    static func classify(_ text: String) -> Kind {
        let scalars = Array(text.unicodeScalars)
        guard !scalars.isEmpty, scalars.count <= 16 else { return .other }
        let isDigit: (Unicode.Scalar) -> Bool = { $0.value >= 0x30 && $0.value <= 0x39 }
        if scalars.count <= 5, scalars.allSatisfy(isDigit), let value = Int(text), value > 0 {
            return .number(value)
        }
        if let separator = scalars.firstIndex(where: { $0 == "." || $0 == "," }), separator > 0,
           separator <= 7, scalars.count - separator - 1 >= 1, scalars.count - separator - 1 <= 3,
           scalars[..<separator].allSatisfy(isDigit), scalars[(separator + 1)...].allSatisfy(isDigit),
           let value = Double(text.replacingOccurrences(of: ",", with: ".")), value > 0 {
            return .area(value)
        }
        if isLandUseCode(text) { return .code(text) }
        return .other
    }

    /// Mã loại đất: 2–4 chữ hoa, có thể ghép bằng "+" ("ONT+CLN"), có thể là phần sau của mã ghép ("+CLN").
    static func isLandUseCode(_ text: String) -> Bool {
        guard text != "UBND", text != "NULL" else { return false }
        var parts = text.split(separator: "+", omittingEmptySubsequences: false)
        if parts.first == "" { parts.removeFirst() }
        guard !parts.isEmpty else { return false }
        return parts.allSatisfy { part in
            (2...4).contains(part.count) && part.unicodeScalars.allSatisfy { $0.value >= 0x41 && $0.value <= 0x5A }
        }
    }

    /// Chữ dạng tên người/tổ chức: hai từ trở lên, chữ đầu viết hoa, có chữ thường, không có chữ số.
    var isNameLike: Bool {
        guard text.count >= 4, text.count <= 80, let first = text.first, first.isUppercase, first.isLetter else {
            return false
        }
        var words = 0
        var inWord = false
        var hasLower = false
        for character in text {
            if character.isNumber { return false }
            if character.isLetter {
                if character.isLowercase { hasLower = true }
                if !inWord { words += 1 }
                inWord = true
            } else if character == " " || "+-.,()&/".contains(character) {
                inWord = false
            } else {
                return false
            }
        }
        return words >= 2 && hasLower
    }

    /// Từ đầu viết thường, bỏ dấu câu.
    var firstWord: String {
        String(text.prefix { $0.isLetter }).lowercased()
    }

    /// Tên địa danh, không phải tên chủ: "Thôn ...", "Xóm ...", "Xã ...", "Khu ...", "Đội ...", "Xứ đồng ..."...
    var isPlaceName: Bool { Self.placeWords.contains(firstWord) }

    /// Tổ chức đứng tên thửa: UBND xã, hợp tác xã, công ty...
    var isOrganization: Bool {
        let lower = text.lowercased()
        return Self.organizationPrefixes.contains { lower.hasPrefix($0) }
    }

    /// Tên người: từ đầu là họ người Việt thường gặp (kể cả gõ thiếu dấu từ bốn chữ cái: "Nguyen", "Trinh"), hoặc họ
    /// viết tắt chỉ có phụ âm ("Ng Văn ...", "Hg. Thị ...", "P ...").
    var isPersonName: Bool {
        let first = firstWord
        if Self.surnames.contains(first) { return true }
        let folded = first.folding(options: .diacriticInsensitive, locale: nil)
        if first.count >= 4 && Self.foldedSurnames.contains(folded) { return true }
        return !first.isEmpty && first.count <= 3 && !folded.contains { "aeiouy".contains($0) }
    }

    static let foldedSurnames = Set(surnames.map { $0.folding(options: .diacriticInsensitive, locale: nil) })

    static let placeWords: Set<String> = [
        "thôn", "xóm", "xã", "khu", "đội", "xứ", "làng", "ấp", "phường", "thị", "huyện", "tỉnh", "tổ", "cụm", "bản",
        "đường", "ngõ", "sông", "kênh", "mương", "ao", "cánh", "bãi", "gò", "núi", "chợ", "trạm", "nghĩa", "đất",
        "thửa", "tờ", "lô",
    ]

    static let organizationPrefixes = [
        "ubnd", "uỷ ban", "ủy ban", "htx", "hợp tác xã", "công ty", "cty", "trường", "nhà văn hoá", "nhà văn hóa", "chùa",
        "đình", "nhà thờ", "bưu điện", "trạm y tế", "trạm bơm", "nhà máy", "xí nghiệp", "doanh nghiệp", "ban quản lý",
        "đảng uỷ", "đảng ủy", "công an", "sân",
    ]

    static let surnames: Set<String> = [
        "nguyễn", "trần", "lê", "phạm", "hoàng", "huỳnh", "phan", "vũ", "võ", "đặng", "bùi", "đỗ", "hồ", "ngô",
        "dương", "lý", "đào", "đoàn", "vương", "trịnh", "lưu", "đinh", "mai", "tạ", "lương", "cao", "hà", "chu",
        "lại", "phùng", "thái", "tô", "kiều", "tăng", "lâm", "quách", "hứa", "nghiêm", "triệu", "khúc", "giáp",
        "doãn", "đồng", "kim", "từ", "nông", "ninh", "bạch", "âu", "hán", "mạc", "vi", "diệp", "tống", "trương",
        "thân", "nhữ", "đàm", "lục", "lò", "khổng", "mẫn", "phí", "ông", "cù", "đới", "lã", "hạ", "tiêu", "vưu", "bế",
        "chử", "đổng", "hàn", "hầu", "kha", "lạc", "mạch", "nhâm", "quan", "sầm", "thạch", "thiều", "tôn", "ứng",
        "viên", "lữ", "phó", "trình", "tiết", "ngọ", "đậu", "nhan", "vy", "giang",
    ]
}

// MARK: - Lưới điểm

struct CadastralPointGrid {
    private var cells: [Int64: [Int32]] = [:]
    let cell: Double

    init(points: [MapPoint], cell: Double) {
        self.cell = cell
        for (index, point) in points.enumerated() { cells[key(point), default: []].append(Int32(index)) }
    }

    @inline(__always) private func key(_ point: MapPoint) -> Int64 {
        key(Int64((point.x / cell).rounded(.down)), Int64((point.y / cell).rounded(.down)))
    }

    @inline(__always) private func key(_ x: Int64, _ y: Int64) -> Int64 { x << 32 ^ (y & 0xFFFF_FFFF) }

    func forEach(near point: MapPoint, radius: Double, _ body: (Int) -> Void) {
        let x0 = Int64(((point.x - radius) / cell).rounded(.down)), x1 = Int64(((point.x + radius) / cell).rounded(.down))
        let y0 = Int64(((point.y - radius) / cell).rounded(.down)), y1 = Int64(((point.y + radius) / cell).rounded(.down))
        for x in x0...x1 {
            for y in y0...y1 {
                guard let list = cells[key(x, y)] else { continue }
                for index in list { body(Int(index)) }
            }
        }
    }
}
