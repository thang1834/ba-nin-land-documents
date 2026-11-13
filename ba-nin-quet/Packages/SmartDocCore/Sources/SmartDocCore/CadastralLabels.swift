import Foundation

/// Nhãn thửa tìm trong chữ của bản vẽ: số thửa ghép với diện tích và mã loại đất đặt sát nó (trong 5 lần cỡ chữ), cỡ
/// chữ gần nhau, ưu tiên cùng level. Ghép theo khoảng cách tăng dần, mỗi chữ diện tích/mã chỉ thuộc một số thửa.
struct CadastralLabels {
    struct Label {
        var number: Int
        var level: Int
        /// Tâm chữ số thửa, toạ độ cục bộ.
        var center: MapPoint
        /// Tâm chữ diện tích đi kèm (nếu có): nhãn chữ to ở thửa nhỏ có khi số thửa tràn sang thửa bên, còn vạch phân
        /// số hay chữ diện tích vẫn ở trong thửa.
        var areaCenter: MapPoint?
        var height: Double
        var area: Double?
        var code: String?
        var primary: Bool
        /// Số nằm thẳng hàng với ít nhất bốn số thửa khác cùng level (hàng hoặc cột của một bảng, hay nhãn của dãy thửa
        /// đều nhau do máy đặt).
        var aligned = false
        /// Dòng của bảng kê thửa: thẳng hàng, và số ấy còn có nhãn không thẳng hàng trên bản đồ.
        var table = false
    }

    /// Level nhãn, level chính đứng đầu.
    private(set) var labelLevels: [Int] = []
    private(set) var parcelLabels: [Label] = []
    /// Cỡ chữ số thửa thường gặp ở level chính.
    private(set) var typicalHeight: Double = 1
    /// Mã loại đất chưa ghép được với số thửa nào, ở level có mã đã ghép với số thửa của level nhãn.
    private(set) var looseCodes: [(center: MapPoint, code: String, height: Double)] = []

    /// Bán kính tìm diện tích/mã quanh số thửa (tâm cách tâm), tính theo cỡ chữ số thửa.
    static let reach = 5.0
    /// Khoảng hở tối đa giữa khung số thửa và khung chữ mã loại đất, tính theo cỡ chữ số thửa.
    static let gapReach = 4.0

    @inline(__always) static func combo(_ numberLevel: Int, _ partnerLevel: Int) -> Int64 {
        Int64(numberLevel) << 32 | Int64(UInt32(truncatingIfNeeded: partnerLevel))
    }

    init(words: [CadastralWord]) {
        let numbers = words.indices.filter { words[$0].number != nil }
        guard !numbers.isEmpty else { return }
        let partners = words.indices.filter {
            switch words[$0].kind {
            case .area, .code: return true
            default: return false
            }
        }
        let heights = numbers.map { words[$0].height }.sorted()
        let cell = max(heights[heights.count / 2] * Self.reach, 1)
        let grid = CadastralPointGrid(points: partners.map { words[$0].center }, cell: cell)

        // Cặp (số thửa, chữ đi kèm) trong tầm, cỡ chữ gần nhau. Diện tích: tâm cách tâm không quá 5 lần cỡ chữ, xếp theo
        // khoảng cách tâm (diện tích nằm ngay dưới số). Mã loại đất: thêm cả mã có khung cách khung số không quá 4 lần cỡ
        // chữ, xếp theo khoảng hở giữa hai khung — nhãn phân số V8 đặt mã căn phải sát trái vạch phân số, tâm chữ mã cách
        // tâm số thửa quá 5 lần cỡ chữ dù hai chữ gần nhau. (Ghép mã hai lượt — gần theo tâm trước, xa theo khung sau —
        // đã thử: kém hơn trên V8 Đan Hội 76,5% → 69,1%.)
        typealias Pair = (number: Int, partner: Int, distance: Double)
        var areaPairs: [Pair] = []
        var codePairs: [Pair] = []
        for number in numbers {
            let word = words[number]
            let radius = word.height * Self.reach
            grid.forEach(near: word.center, radius: word.height * 14) { slot in
                let partner = partners[slot]
                let other = words[partner]
                let ratio = other.height / word.height
                guard ratio >= 0.5, ratio <= 2 else { return }
                let distance = other.center.distance(to: word.center)
                if case .area = other.kind {
                    if distance <= radius { areaPairs.append((number, partner, distance)) }
                } else {
                    let gap = word.gap(to: other)
                    guard distance <= radius || gap <= word.height * Self.gapReach else { return }
                    codePairs.append((number, partner, gap + distance * 0.01))
                }
            }
        }
        // Mẫu bố cục mã loại đất của từng level số thửa: độ dời (theo hệ trục chữ số, tính bằng cỡ chữ) từ tâm số tới tâm
        // mã, lấy trung vị trên các cặp không thể lẫn (số chỉ có một mã trong tầm, mã chỉ trong tầm của một số). Khi
        // có mẫu, cặp xếp theo khoảng cách từ mã tới chỗ mẫu dự đoán: nhãn xếp sát nhau thành dãy thì mã của nhãn
        // bên phải nằm ngay cạnh số của nhãn bên trái, xếp theo khoảng hở sẽ ghép lệch cả dãy.
        var codesOfNumber: [Int: [Int]] = [:]
        var numbersOfCode: [Int: Int] = [:]
        for pair in codePairs {
            codesOfNumber[pair.number, default: []].append(pair.partner)
            numbersOfCode[pair.partner, default: 0] += 1
        }
        func local(_ number: Int, _ point: MapPoint) -> (Double, Double) {
            let word = words[number]
            let dx = point.x - word.center.x, dy = point.y - word.center.y
            let c = cos(word.rotation), s = sin(word.rotation)
            return ((dx * c + dy * s) / word.height, (-dx * s + dy * c) / word.height)
        }
        var samples: [Int: [(Double, Double)]] = [:]
        for (number, codes) in codesOfNumber where codes.count == 1 && numbersOfCode[codes[0]] == 1 {
            samples[words[number].level, default: []].append(local(number, words[codes[0]].center))
        }
        var layout: [Int: (Double, Double)] = [:]
        for (level, offsets) in samples where offsets.count >= 5 {
            let along = offsets.map(\.0).sorted(), across = offsets.map(\.1).sorted()
            let center = (along[along.count / 2], across[across.count / 2])
            let spread = offsets.map { hypot($0.0 - center.0, $0.1 - center.1) }.sorted()
            // Level mà mã đặt mỗi nhãn một kiểu thì không có mẫu.
            if spread[spread.count / 2] <= 1 { layout[level] = center }
        }
        // Cặp đúng mẫu (lệch không quá một cỡ chữ) xếp trước theo độ lệch; cặp trái mẫu (nhãn đặt mã kiểu khác) xếp sau,
        // theo khoảng hở như khi không có mẫu.
        if !layout.isEmpty {
            codePairs = codePairs.map { pair in
                guard let model = layout[words[pair.number].level] else { return pair }
                let height = words[pair.number].height
                let offset = local(pair.number, words[pair.partner].center)
                let miss = hypot(offset.0 - model.0, offset.1 - model.1)
                let key = miss <= 1 ? miss * height : pair.distance + height
                return (pair.number, pair.partner, key)
            }
        }
        areaPairs.sort { $0.distance < $1.distance }
        codePairs.sort { $0.distance < $1.distance }
        /// Ghép tham lam theo khoảng cách, mỗi chữ đi kèm thuộc một số thửa. Trước hết chỉ ghép cùng level; số thửa còn
        /// thiếu mới ghép với chữ khác level còn trống (có tờ để số thửa, diện tích, mã loại đất ở ba level), và chỉ
        /// theo cặp level (số → chữ) chiếm ít nhất một phần tư số cặp thử của level số thửa ấy.
        func match(_ pairs: [Pair]) -> [Int: Int] {
            var byNumber: [Int: Int] = [:]
            var used = Set<Int>()
            for pair in pairs where words[pair.number].level == words[pair.partner].level
                && byNumber[pair.number] == nil && !used.contains(pair.partner) {
                byNumber[pair.number] = pair.partner
                used.insert(pair.partner)
            }
            var trial: [Int: Int] = [:]
            var trialUsed = used
            for pair in pairs where words[pair.number].level != words[pair.partner].level
                && byNumber[pair.number] == nil && trial[pair.number] == nil && !trialUsed.contains(pair.partner) {
                trial[pair.number] = pair.partner
                trialUsed.insert(pair.partner)
            }
            var total: [Int: Int] = [:]
            var counts: [Int64: Int] = [:]
            for (number, partner) in trial {
                total[words[number].level, default: 0] += 1
                counts[Self.combo(words[number].level, words[partner].level), default: 0] += 1
            }
            let allowed = Set(counts.filter { combo, count in
                count >= max(5, (total[Int(combo >> 32)] ?? 0) / 4)
            }.keys)
            for pair in pairs where words[pair.number].level != words[pair.partner].level
                && byNumber[pair.number] == nil && !used.contains(pair.partner)
                && allowed.contains(Self.combo(words[pair.number].level, words[pair.partner].level)) {
                byNumber[pair.number] = pair.partner
                used.insert(pair.partner)
            }
            return byNumber
        }
        func isTail(_ pair: Pair) -> Bool {
            if case .code(let code) = words[pair.partner].kind { return code.hasPrefix("+") }
            return false
        }
        let areaOf = match(areaPairs)
        // Mã ghép tách hai dòng ("ONT" và "+CLN"): phần "+..." ghép vào mã chính của số thửa gần nhất.
        let codeOf = match(codePairs.filter { !isTail($0) })
        var codeSuffix: [Int: String] = [:]
        var usedCodes = Set(codeOf.values)
        for (number, partner) in match(codePairs.filter { isTail($0) && codeOf[$0.number] != nil }) {
            if case .code(let code) = words[partner].kind { codeSuffix[number] = code }
            usedCodes.insert(partner)
        }

        // Level nhãn: level có nhiều số thửa đi kèm diện tích. Diện tích ở level khác chỉ tính khi số thửa còn có mã loại
        // đất (số hiệu điểm đo ở level này đi với độ cao ở level kia thì không có mã); tờ không ghi diện tích thì xét mã.
        var strongByLevel: [Int: [Double]] = [:]
        for rule in 0..<2 where strongByLevel.values.map(\.count).max() ?? 0 < 3 {
            strongByLevel = [:]
            for number in numbers {
                let strong: Bool
                if rule == 0 {
                    guard let area = areaOf[number] else { continue }
                    strong = words[area].level == words[number].level || codeOf[number] != nil
                } else {
                    strong = codeOf[number] != nil
                }
                if strong { strongByLevel[words[number].level, default: []].append(words[number].height) }
            }
        }
        let best = strongByLevel.values.map(\.count).max() ?? 0
        guard best >= 3 else { return }
        var numbersByLevel: [Int: [Double]] = [:]
        for number in numbers { numbersByLevel[words[number].level, default: []].append(words[number].height) }
        // Level nhãn phải có nhiều cặp, và ít nhất một phần năm số trên level ấy (cỡ chữ gần cỡ nhãn) có cặp.
        let levels = strongByLevel.filter { level, heights in
            guard heights.count >= max(3, best / 5) else { return false }
            let sorted = heights.sorted()
            let median = sorted[sorted.count / 2]
            let sameSize = numbersByLevel[level, default: []].filter { $0 >= median * 0.5 && $0 <= median * 2 }.count
            return heights.count * 5 >= sameSize
        }
            .sorted { $0.value.count > $1.value.count || ($0.value.count == $1.value.count && $0.key < $1.key) }
        guard !levels.isEmpty else { return }
        labelLevels = levels.map(\.key)
        var band: [Int: ClosedRange<Double>] = [:]
        for (level, levelHeights) in levels {
            let sorted = levelHeights.sorted()
            let median = sorted[sorted.count / 2]
            band[level] = (median * 0.5)...(median * 2)
            if level == labelLevels[0] { typicalHeight = median }
        }

        var origins: [MapPoint] = []
        for number in numbers {
            let word = words[number]
            guard let range = band[word.level], range.contains(word.height), let value = word.number else { continue }
            var area: Double?
            var areaCenter: MapPoint?
            if let partner = areaOf[number], case .area(let value) = words[partner].kind {
                area = value
                areaCenter = words[partner].center
            }
            var code: String?
            if let partner = codeOf[number], case .code(let value) = words[partner].kind {
                code = value + (codeSuffix[number] ?? "")
            }
            parcelLabels.append(Label(number: value, level: word.level, center: word.center, areaCenter: areaCenter,
                                      height: word.height, area: area, code: code,
                                      primary: word.level == labelLevels[0]))
            origins.append(word.origin)
        }
        markAligned(origins: origins)
        var codeLevels = Set<Int>()
        for number in numbers where band[words[number].level] != nil {
            if let partner = codeOf[number] { codeLevels.insert(words[partner].level) }
        }
        for index in partners where !usedCodes.contains(index) && codeLevels.contains(words[index].level) {
            if case .code(let code) = words[index].kind, !code.hasPrefix("+") {
                looseCodes.append((words[index].center, code, words[index].height))
            }
        }
        let mapNumbers = Set(parcelLabels.filter { !$0.aligned }.map(\.number))
        for index in parcelLabels.indices where parcelLabels[index].aligned {
            parcelLabels[index].table = mapNumbers.contains(parcelLabels[index].number)
        }
    }

    /// Đánh dấu số thửa xếp thẳng hàng (cùng hoành độ hoặc cùng tung độ gốc chữ, lệch không quá 2% cỡ chữ) với ít nhất
    /// bốn số khác cùng level: dấu hiệu của bảng kê do máy xếp.
    private mutating func markAligned(origins: [MapPoint]) {
        for axis in 0..<2 {
            var groups: [Int: [Int]] = [:]
            for index in parcelLabels.indices { groups[parcelLabels[index].level, default: []].append(index) }
            for (_, members) in groups {
                let sorted = members.sorted { axis == 0 ? origins[$0].x < origins[$1].x : origins[$0].y < origins[$1].y }
                var start = 0
                while start < sorted.count {
                    var end = start + 1
                    let base = sorted[start]
                    let reach = parcelLabels[base].height * 0.02
                    while end < sorted.count {
                        let a = origins[sorted[end - 1]], b = origins[sorted[end]]
                        if (axis == 0 ? b.x - a.x : b.y - a.y) > reach { break }
                        end += 1
                    }
                    if end - start >= 5 {
                        for k in start..<end { parcelLabels[sorted[k]].aligned = true }
                    }
                    start = end
                }
            }
        }
    }

    /// Điểm của một tổ hợp level ranh: số nhãn có mặt kín khớp diện tích ghi (lệch ≤ 10% được 1, ≤ 50% được 0,1),
    /// cộng chút cho nhãn nằm một mình trong một mặt (để tờ không ghi diện tích vẫn chọn được).
    func score(_ faces: CadastralFaces) -> Double {
        var score = 0.0
        var labelsInFace: [Int: Int] = [:]
        for label in parcelLabels where !label.table {
            guard let face = Self.face(of: label, in: faces) else { continue }
            labelsInFace[face, default: 0] += 1
            guard let area = label.area else { continue }
            let deviation = abs(faces.areas[face] / area - 1)
            if deviation <= 0.1 {
                score += 1
            } else if deviation <= 0.5 {
                score += 0.1
            }
        }
        score += Double(labelsInFace.values.filter { $0 == 1 }.count) * 0.01
        return score
    }

    /// Thửa dựng từ nhãn và mặt kín; kèm mặt của từng thửa (nil khi không nhận ranh).
    func parcels(faces: CadastralFaces, origin: MapPoint)
        -> (parcels: [CadastralParcel], faces: [Int?], notes: [String: Int]) {
        var notes: [String: Int] = [:]
        let face = parcelLabels.map { Self.face(of: $0, in: faces) }
        // Bảng kê thửa (ngoài khung hoặc ở góc tờ) không phải thửa trên bản đồ, nhưng cho diện tích/mã loại đất của thửa
        // mà nhãn trên bản đồ chỉ ghi số.
        let isTable = parcelLabels.map(\.table)
        var tableRows: [Int: [Int]] = [:]
        for index in parcelLabels.indices where isTable[index] {
            tableRows[parcelLabels[index].number, default: []].append(index)
        }
        var tableInfo: [Int: (area: Double?, code: String?)] = [:]
        for (number, rows) in tableRows where rows.count == 1 {
            tableInfo[number] = (parcelLabels[rows[0]].area, parcelLabels[rows[0]].code)
        }
        // Level nhãn phụ (bộ nhãn cỡ khác cho cùng các thửa) chỉ bù số mà level chính không có.
        var primaryNumbers = Set<Int>()
        for index in parcelLabels.indices where parcelLabels[index].primary && !isTable[index] {
            primaryNumbers.insert(parcelLabels[index].number)
        }

        // Nhãn trùng số trong cùng mặt, hoặc ngoài mọi mặt mà sát nhau, gộp làm một.
        var merged: [Label] = []
        var mergedFace: [Int?] = []
        var slot: [Int64: Int] = [:]
        var outsideByNumber: [Int: [Int]] = [:]
        let ordered = parcelLabels.indices.sorted { parcelLabels[$0].primary && !parcelLabels[$1].primary }
        var echoes: [Int] = []
        for index in ordered where !isTable[index] {
            var label = parcelLabels[index]
            if !label.primary && primaryNumbers.contains(label.number) {
                echoes.append(index)
                continue
            }
            if let info = tableInfo[label.number] {
                if label.area == nil { label.area = info.area }
                if label.code == nil { label.code = info.code }
            }
            var existing: Int?
            if let face = face[index] {
                let key = Int64(face) << 32 | Int64(label.number)
                existing = slot[key]
                if existing == nil { slot[key] = merged.count }
            } else {
                existing = outsideByNumber[label.number]?.first { k in
                    merged[k].center.distance(to: label.center) <= max(merged[k].height, label.height) * 6
                }
                if existing == nil { outsideByNumber[label.number, default: []].append(merged.count) }
            }
            if let existing {
                if merged[existing].area == nil { merged[existing].area = label.area }
                if merged[existing].code == nil { merged[existing].code = label.code }
                continue
            }
            merged.append(label)
            mergedFace.append(face[index])
        }
        // Nhãn phụ trùng số với nhãn chính trong cùng mặt (bộ nhãn nhỏ ba dòng "số / diện tích / mã" đặt cạnh nhãn phân
        // số lớn) bù diện tích/mã cho nhãn chính.
        for index in echoes {
            guard let face = face[index], let existing = slot[Int64(face) << 32 | Int64(parcelLabels[index].number)] else {
                continue
            }
            if merged[existing].area == nil { merged[existing].area = parcelLabels[index].area }
            if merged[existing].code == nil { merged[existing].code = parcelLabels[index].code }
        }

        // Nhận ranh: diện tích mặt khớp diện tích nhãn; nhãn không ghi diện tích thì mặt phải chỉ có một số thửa và không
        // quá lớn so với thửa thường gặp. Một mặt chỉ thuộc một số thửa: số khớp nhất.
        var matchedAreas: [Double] = []
        var numbersInFace: [Int: Set<Int>] = [:]
        for (label, face) in zip(merged, mergedFace) {
            guard let face else { continue }
            numbersInFace[face, default: []].insert(label.number)
            if let area = label.area, abs(faces.areas[face] / area - 1) <= 0.1 { matchedAreas.append(faces.areas[face]) }
        }
        matchedAreas.sort()
        let largestBare = matchedAreas.isEmpty ? Double.infinity : matchedAreas[matchedAreas.count / 2] * 20
        var claim: [Int: (number: Int, deviation: Double)] = [:]
        var candidate = [Int?](repeating: nil, count: merged.count)
        for (index, (label, face)) in zip(merged, mergedFace).enumerated() {
            guard let face else { continue }
            let ringArea = faces.areas[face]
            var value: Double
            if let area = label.area {
                value = abs(ringArea / area - 1)
                guard value <= Self.acceptedDeviation else { continue }
            } else {
                guard numbersInFace[face]?.count == 1, ringArea <= largestBare else { continue }
                value = Self.acceptedDeviation
            }
            candidate[index] = face
            if let current = claim[face], current.deviation <= value { continue }
            claim[face] = (label.number, value)
        }

        var accepted = [Int?](repeating: nil, count: merged.count)
        for index in merged.indices {
            if let face = candidate[index], claim[face]?.number == merged[index].number { accepted[index] = face }
        }
        // Số trùng: số đã có thửa nhận ranh thì nhãn không ranh cùng số (bảng kê lẫn trong khung, hình vẽ phóng thửa
        // nhỏ, nhãn lặp) không thành thửa, nhưng bù diện tích/mã cho thửa có ranh còn thiếu. Số chưa thửa nào nhận ranh
        // thì giữ một nhãn, nhãn đủ thông tin nhất.
        var keep = [Bool](repeating: true, count: merged.count)
        var occurrences: [Int: [Int]] = [:]
        for index in merged.indices { occurrences[merged[index].number, default: []].append(index) }
        for (_, list) in occurrences where list.count > 1 {
            let ringed = list.filter { accepted[$0] != nil }
            let ringless = list.filter { accepted[$0] == nil }
            if ringed.isEmpty {
                func information(_ index: Int) -> Int {
                    (merged[index].area != nil ? 2 : 0) + (merged[index].code != nil ? 1 : 0)
                        + (merged[index].primary ? 4 : 0)
                }
                let best = ringless.max { information($0) < information($1) }
                for index in ringless where index != best { keep[index] = false }
            } else {
                // Thửa nhận ranh nhờ diện tích khớp thì bản lặp chỉ ghi số (nhận ranh vì nằm một mình trong mặt) bị bỏ.
                if ringed.contains(where: { merged[$0].area != nil }) {
                    for index in ringed where merged[index].area == nil { keep[index] = false }
                }
                for index in ringless {
                    keep[index] = false
                    if ringed.count == 1 {
                        if merged[ringed[0]].area == nil { merged[ringed[0]].area = merged[index].area }
                        if merged[ringed[0]].code == nil { merged[ringed[0]].code = merged[index].code }
                    }
                }
            }
            for index in list where !keep[index] { notes["nhãn lặp", default: 0] += 1 }
        }

        // Mã loại đất nằm trong thửa mà xa số thửa (dải ruộng dài, nhãn đặt rải): thửa có ranh còn thiếu mã lấy mã rời
        // gần nhãn nhất nằm trong chính thửa ấy.
        if !looseCodes.isEmpty {
            let grid = CadastralPointGrid(points: looseCodes.map(\.center), cell: max(typicalHeight * 10, 1))
            var taken = Set<Int>()
            for index in merged.indices where keep[index] && merged[index].code == nil {
                guard let face = accepted[index] else { continue }
                let box = faces.box(face)
                let label = merged[index]
                var best: Int?
                var bestDistance = Double.infinity
                grid.forEach(near: box.center, radius: hypot(box.width, box.height) / 2) { slot in
                    let loose = looseCodes[slot]
                    let ratio = loose.height / label.height
                    guard !taken.contains(slot), ratio >= 0.5, ratio <= 2, box.contains(loose.center),
                          faces.contains(face, loose.center) else { return }
                    let distance = loose.center.distance(to: label.center)
                    if distance < bestDistance {
                        best = slot
                        bestDistance = distance
                    }
                }
                if let best {
                    merged[index].code = looseCodes[best].code
                    taken.insert(best)
                }
            }
        }

        var parcels: [CadastralParcel] = []
        var parcelFaces: [Int?] = []
        for (index, label) in merged.enumerated() where keep[index] {
            let accepted = accepted[index]
            if accepted == nil {
                let reason: String
                if let face = mergedFace[index] {
                    if candidate[index] != nil {
                        reason = "mặt đã thuộc số khác"
                    } else if let area = label.area {
                        let ratio = faces.areas[face] / area
                        reason = ratio > 1 ? "mặt lớn hơn nhãn" : "mặt nhỏ hơn nhãn"
                    } else {
                        reason = "không diện tích, mặt chung/lớn"
                    }
                } else {
                    reason = label.area == nil ? "ngoài mọi mặt, không diện tích" : "ngoài mọi mặt"
                }
                notes[reason, default: 0] += 1
            }
            let anchor = label.center + origin
            if let face = accepted {
                let local = Self.simplified(faces.ring(face))
                let ring = local.map { $0 + origin }
                parcels.append(CadastralParcel(number: label.number, area: label.area, landUse: label.code, owner: nil,
                                               label: anchor, ring: ring, ringArea: Self.area(of: local),
                                               bounds: MapRect(points: ring)))
            } else {
                let half = max(label.height * 2, 1)
                parcels.append(CadastralParcel(number: label.number, area: label.area, landUse: label.code, owner: nil,
                                               label: anchor, ring: [], ringArea: nil,
                                               bounds: MapRect(minX: anchor.x - half, minY: anchor.y - half,
                                                               maxX: anchor.x + half, maxY: anchor.y + half)))
            }
            parcelFaces.append(accepted)
        }
        notes["bảng kê", default: 0] += isTable.filter { $0 }.count
        return (parcels, parcelFaces, notes)
    }

    /// Mặt của nhãn: mặt chứa tâm số thửa; nếu mặt ấy lệch diện tích quá 10% thì thử mặt chứa điểm giữa số và diện
    /// tích, rồi mặt chứa chữ diện tích, lấy mặt khớp nhất.
    static func face(of label: Label, in faces: CadastralFaces) -> Int? {
        let first = faces.smallestFace(containing: label.center)
        guard let area = label.area, area > 0, let areaCenter = label.areaCenter else { return first }
        func deviation(_ face: Int?) -> Double {
            guard let face else { return .infinity }
            return abs(faces.areas[face] / area - 1)
        }
        var best = first
        var bestDeviation = deviation(first)
        guard bestDeviation > 0.1 else { return best }
        let middle = MapPoint((label.center.x + areaCenter.x) / 2, (label.center.y + areaCenter.y) / 2)
        for point in [middle, areaCenter] {
            let face = faces.smallestFace(containing: point)
            let value = deviation(face)
            if value < bestDeviation {
                best = face
                bestDeviation = value
            }
        }
        return best
    }

    /// Lệch tối đa giữa diện tích mặt kín và diện tích ghi trên nhãn để nhận mặt làm ranh thửa.
    static let acceptedDeviation = 0.5

    /// Bỏ đỉnh gần như thẳng hàng (cách đường nối hai đỉnh kề không quá `tolerance`): chỗ tách do giao với level không
    /// dùng làm ranh, hay do bắt chữ T lệch vài mm, để lại.
    static func simplified(_ ring: [MapPoint], tolerance: Double = 0.005) -> [MapPoint] {
        guard ring.count > 3 else { return ring }
        func removable(_ a: MapPoint, _ b: MapPoint, _ c: MapPoint) -> Bool {
            let dx = c.x - a.x, dy = c.y - a.y
            let length2 = dx * dx + dy * dy
            guard length2 > 0 else { return false }
            let t = ((b.x - a.x) * dx + (b.y - a.y) * dy) / length2
            guard t > 0, t < 1 else { return false }
            let cross = (b.x - a.x) * dy - (b.y - a.y) * dx
            return cross * cross <= tolerance * tolerance * length2
        }
        var result: [MapPoint] = []
        result.reserveCapacity(ring.count)
        for point in ring + [ring[0]] {
            while result.count >= 2 && removable(result[result.count - 2], result[result.count - 1], point) {
                result.removeLast()
            }
            result.append(point)
        }
        result.removeLast()
        // Chỗ nối cuối–đầu vòng.
        while result.count > 3 && removable(result[result.count - 1], result[0], result[1]) { result.removeFirst() }
        while result.count > 3 && removable(result[result.count - 2], result[result.count - 1], result[0]) {
            result.removeLast()
        }
        return result.count >= 3 ? result : ring
    }

    /// Diện tích vòng (công thức Shoelace, toạ độ cục bộ).
    static func area(of ring: [MapPoint]) -> Double {
        var twice = 0.0
        for index in ring.indices {
            let a = ring[index], b = ring[(index + 1) % ring.count]
            twice += a.x * b.y - b.x * a.y
        }
        return abs(twice) / 2
    }
}
