import Foundation

// Chữ tiếng Việt trên bản đồ địa chính cũ. Bản đồ làm bằng Famis/gCadas trên MicroStation lưu chữ 8 bit theo bảng mã
// TCVN3 (ABC, phông .VnTime/.VnArial...): mỗi byte cao là một nguyên âm có dấu, chữ hoa có dấu thì dùng phông chữ hoa
// (.VnTimeH) với chính mã chữ thường. Đo trên 36 tờ V7 thật của Cẩm Lý, Đan Hội, Vũ Xá:
// - 26 358 dòng chữ 8 bit, tất cả giải sạch bằng TCVN3; không gặp VNI.
// - 1 278 dòng file lưu UTF-16 (đánh dấu FF FD) nhưng mỗi ký tự thực ra là một byte TCVN3: có dòng chép thẳng
//   byte thành U+00XX, có dòng đã qua bảng mã Windows-1258 (byte F2 thành dấu nặng U+0323, DE thành dấu ngã U+0303,
//   DD thành Ư...) và có ký tự BOM U+FEFF ở đầu; phông MicroStation còn đổi byte D8 thành ký hiệu đường kính ∅.
// Vì thế chữ Unicode cũng phải được soát: nếu đổi ngược về byte rồi giải TCVN3 ra tiếng Việt hợp lẽ hơn thì dùng kết
// quả ấy. VNI vẫn được nhận ra (so độ hợp lẽ của hai cách giải) để dùng cho file nơi khác.

public enum VietnameseLegacyText {
    /// Giải chữ 8 bit của bản đồ sang Unicode NFC. ASCII giữ nguyên; byte cao giải theo TCVN3, hoặc VNI khi cách giải ấy
    /// ra tiếng Việt hợp lẽ hơn; chữ bắt đầu bằng FF FD là UTF-16 của MicroStation; chữ là UTF-8 hợp lệ thì đọc như
    /// Unicode rồi soát như `repair`.
    public static func decode(_ bytes: [UInt8]) -> String {
        if bytes.count >= 2, bytes[0] == 0xFF, bytes[1] == 0xFD {
            var units: [UInt16] = []
            var index = 2
            while index + 1 < bytes.count {
                units.append(UInt16(bytes[index]) | UInt16(bytes[index + 1]) << 8)
                index += 2
            }
            return repair(String(decoding: units, as: UTF16.self))
        }
        var bytes = bytes
        bytes.removeAll { $0 == 0 }
        if bytes.allSatisfy({ $0 < 0x80 }) {
            return String(decoding: bytes, as: UTF8.self)
        }
        var candidates: [String] = []
        if let utf8 = String(bytes: bytes, encoding: .utf8) {
            candidates.append(repair(utf8))
        }
        candidates.append(decodeTCVN3(bytes))
        candidates.append(decodeVNI(bytes))
        return mostPlausible(candidates)
    }

    /// Soát chữ đã là Unicode (V8 lưu UTF-16, hoặc bộ đọc đã giải 8 bit theo một bảng mã Windows): nếu thực ra là byte
    /// TCVN3/VNI bị đọc nhầm bảng mã thì đổi ngược về byte rồi giải lại. Bỏ BOM, trả NFC.
    /// `preferLegacyOnTie`: hai cách đọc hợp lẽ như nhau ("Méc"/"Mộc", "xã"/"xó") thì lấy cách đọc TCVN3. Đúng với chữ
    /// 16 bit của V7 (FF FD, đo được là byte TCVN3 chép thẳng); sai với chữ Unicode thật của V8 ("Thôn … Sơn" bị đổi
    /// thành "Thơn … Sõn" trên tờ Cẩm Lý DC 100), nên `text(of:)` tắt nó.
    public static func repair(_ string: String, preferLegacyOnTie: Bool = true) -> String {
        var cleaned = String.UnicodeScalarView()
        for scalar in string.unicodeScalars where scalar.value != 0xFEFF && scalar.value != 0 {
            cleaned.append(scalar)
        }
        let raw = String(cleaned)
        if raw.unicodeScalars.allSatisfy({ $0.isASCII }) { return raw }
        let asIs = raw.precomposedStringWithCanonicalMapping
        guard let bytes = legacyBytes(raw) else { return asIs }
        let legacy = mostPlausible([decodeTCVN3(bytes), decodeVNI(bytes)])
        let asIsOddity = oddity(asIs), legacyOddity = oddity(legacy)
        if legacyOddity != asIsOddity { return legacyOddity < asIsOddity ? legacy : asIs }
        // Hoà: chữ có ký tự Latin-1 cao (à, Ô, Ý...) gần như chắc là byte TCVN3 chép thẳng — bản đồ ở đây đều gốc TCVN3.
        let hasLatin1 = raw.unicodeScalars.contains { (0x80...0xFF).contains($0.value) }
        return hasLatin1 && preferLegacyOnTie ? legacy : asIs
    }

    /// Chữ của một phần tử text: `unicode` (đã soát, chỉ đổi khi cách đọc TCVN3 hợp lẽ hơn hẳn) nếu có, không thì giải
    /// `bytes`; bỏ khoảng trắng và ký tự điều khiển thừa hai đầu.
    public static func text(of text: DgnText) -> String {
        let value = text.unicode.map { repair($0, preferLegacyOnTie: false) } ?? decode(text.bytes)
        return value.trimmingCharacters(in: CharacterSet.whitespacesAndNewlines.union(.controlCharacters))
    }

    // MARK: - TCVN3

    /// Byte cao TCVN3 (ABC) → chữ. Byte không có trong bảng giữ nguyên ký tự Latin-1 của nó.
    private static let tcvn3Table: [UInt8: Character] = {
        let pairs: [(UInt8, Character)] = [
            (0xA1, "Ă"), (0xA2, "Â"), (0xA3, "Ê"), (0xA4, "Ô"), (0xA5, "Ơ"), (0xA6, "Ư"), (0xA7, "Đ"),
            (0xA8, "ă"), (0xA9, "â"), (0xAA, "ê"), (0xAB, "ô"), (0xAC, "ơ"), (0xAD, "ư"), (0xAE, "đ"),
            (0xB5, "à"), (0xB6, "ả"), (0xB7, "ã"), (0xB8, "á"), (0xB9, "ạ"),
            (0xBB, "ằ"), (0xBC, "ẳ"), (0xBD, "ẵ"), (0xBE, "ắ"), (0xC6, "ặ"),
            (0xC7, "ầ"), (0xC8, "ẩ"), (0xC9, "ẫ"), (0xCA, "ấ"), (0xCB, "ậ"),
            (0xCC, "è"), (0xCE, "ẻ"), (0xCF, "ẽ"), (0xD0, "é"), (0xD1, "ẹ"),
            (0xD2, "ề"), (0xD3, "ể"), (0xD4, "ễ"), (0xD5, "ế"), (0xD6, "ệ"),
            (0xD7, "ì"), (0xD8, "ỉ"), (0xDC, "ĩ"), (0xDD, "í"), (0xDE, "ị"),
            (0xDF, "ò"), (0xE1, "ỏ"), (0xE2, "õ"), (0xE3, "ó"), (0xE4, "ọ"),
            (0xE5, "ồ"), (0xE6, "ổ"), (0xE7, "ỗ"), (0xE8, "ố"), (0xE9, "ộ"),
            (0xEA, "ờ"), (0xEB, "ở"), (0xEC, "ỡ"), (0xED, "ớ"), (0xEE, "ợ"),
            (0xEF, "ù"), (0xF1, "ủ"), (0xF2, "ũ"), (0xF3, "ú"), (0xF4, "ụ"),
            (0xF5, "ừ"), (0xF6, "ử"), (0xF7, "ữ"), (0xF8, "ứ"), (0xF9, "ự"),
            (0xFA, "ỳ"), (0xFB, "ỷ"), (0xFC, "ỹ"), (0xFD, "ý"), (0xFE, "ỵ"),
        ]
        return Dictionary(uniqueKeysWithValues: pairs)
    }()

    static func decodeTCVN3(_ bytes: [UInt8]) -> String {
        var result = ""
        result.reserveCapacity(bytes.count)
        for byte in bytes where byte != 0 {
            if byte < 0x80 {
                result.unicodeScalars.append(Unicode.Scalar(byte))
            } else if let letter = tcvn3Table[byte] {
                result.append(letter)
            } else {
                result.unicodeScalars.append(Unicode.Scalar(byte))
            }
        }
        return uppercasedForCapitalFont(result)
    }

    /// Phông TCVN3 chữ hoa (.VnTimeH...) dùng mã chữ thường cho nguyên âm có dấu: dòng chữ mà mọi chữ cái ASCII đều
    /// viết hoa (ít nhất hai chữ) thì nguyên âm có dấu cũng là chữ hoa. "HUYệN" → "HUYỆN"; "UBND xã" giữ nguyên.
    private static func uppercasedForCapitalFont(_ text: String) -> String {
        var upper = 0
        var lowerASCII = false
        var lowerVietnamese = false
        for scalar in text.unicodeScalars {
            switch scalar.value {
            case 0x41...0x5A: upper += 1
            case 0x61...0x7A: lowerASCII = true
            case 0x80...: if scalar.properties.isLowercase { lowerVietnamese = true }
            default: break
            }
        }
        return upper >= 2 && !lowerASCII && lowerVietnamese ? text.uppercased() : text
    }

    // MARK: - VNI

    /// VNI Windows: nguyên âm là chữ ASCII cộng một hoặc hai byte dấu ghép sau; i, ơ, ư, đ, ỵ có mã riêng.
    private struct VNITable {
        var pairs: [UInt16: Character] = [:]
        var singles: [UInt8: Character] = [:]
    }

    private static let vniTable: VNITable = {
        var table = VNITable()
        func compose(_ base: String, _ marks: [Unicode.Scalar]) -> Character {
            var text = base
            for mark in marks { text.unicodeScalars.append(mark) }
            return Character(text.precomposedStringWithCanonicalMapping)
        }
        let acute: Unicode.Scalar = "\u{301}", grave: Unicode.Scalar = "\u{300}", hook: Unicode.Scalar = "\u{309}"
        let tilde: Unicode.Scalar = "\u{303}", dot: Unicode.Scalar = "\u{323}"
        let circumflex: Unicode.Scalar = "\u{302}", breve: Unicode.Scalar = "\u{306}", horn: Unicode.Scalar = "\u{31B}"
        // Byte dấu chữ thường; chữ hoa dùng byte trừ 0x20.
        let tones: [(UInt8, Unicode.Scalar)] = [(0xF9, acute), (0xF8, grave), (0xFB, hook), (0xF5, tilde), (0xEF, dot)]
        let circumflexes: [(UInt8, [Unicode.Scalar])] = [
            (0xE2, [circumflex]), (0xE1, [circumflex, acute]), (0xE0, [circumflex, grave]),
            (0xE5, [circumflex, hook]), (0xE3, [circumflex, tilde]), (0xE4, [circumflex, dot]),
        ]
        let breves: [(UInt8, [Unicode.Scalar])] = [
            (0xEA, [breve]), (0xE9, [breve, acute]), (0xE8, [breve, grave]),
            (0xFA, [breve, hook]), (0xFC, [breve, tilde]), (0xEB, [breve, dot]),
        ]
        for upper in [false, true] {
            let shift: UInt8 = upper ? 0x20 : 0
            func add(_ baseByte: UInt8, _ base: String, _ modifier: UInt8, _ marks: [Unicode.Scalar]) {
                let letter = compose(upper ? base.uppercased() : base, marks)
                table.pairs[UInt16(baseByte) << 8 | UInt16(modifier - shift)] = letter
            }
            for vowel in ["a", "e", "o", "u", "y"] {
                let byte = vowel.utf8.first! - (upper ? 0x20 : 0)
                for (modifier, mark) in tones where !(vowel == "y" && mark == dot) {
                    add(byte, vowel, modifier, [mark])
                }
                if vowel == "a" || vowel == "e" || vowel == "o" {
                    for (modifier, marks) in circumflexes { add(byte, vowel, modifier, marks) }
                }
                if vowel == "a" {
                    for (modifier, marks) in breves { add(byte, vowel, modifier, marks) }
                }
            }
            // ơ (F4) và ư (F6) là chữ riêng, nhận thêm dấu thanh.
            for (baseByte, vowel) in [(UInt8(0xF4), "o"), (UInt8(0xF6), "u")] {
                for (modifier, mark) in tones { add(baseByte - shift, vowel, modifier, [horn, mark]) }
                table.singles[baseByte - shift] = compose(upper ? vowel.uppercased() : vowel, [horn])
            }
            let singles: [(UInt8, String, [Unicode.Scalar])] = [
                (0xED, "i", [acute]), (0xEC, "i", [grave]), (0xE6, "i", [hook]), (0xF3, "i", [tilde]),
                (0xF2, "i", [dot]), (0xEE, "y", [dot]),
            ]
            for (byte, base, marks) in singles {
                table.singles[byte - shift] = compose(upper ? base.uppercased() : base, marks)
            }
            table.singles[0xF1 - shift] = upper ? "Đ" : "đ"
        }
        return table
    }()

    static func decodeVNI(_ bytes: [UInt8]) -> String {
        let table = vniTable
        var result = ""
        var index = 0
        while index < bytes.count {
            let byte = bytes[index]
            if index + 1 < bytes.count, let letter = table.pairs[UInt16(byte) << 8 | UInt16(bytes[index + 1])] {
                result.append(letter)
                index += 2
                continue
            }
            if byte >= 0x80, let letter = table.singles[byte] {
                result.append(letter)
            } else if byte != 0 {
                result.unicodeScalars.append(Unicode.Scalar(byte))
            }
            index += 1
        }
        return result
    }

    // MARK: - Đổi ngược Unicode về byte

    /// Ký tự ngoài Latin-1 mà một byte cao có thể đã thành: Windows-1258 (dấu tổ hợp, Ă Đ Ơ Ư...), Windows-1252 (dải
    /// 80–9F) và ký hiệu đường kính của phông MicroStation (byte D8).
    private static let reverseScalars: [UInt32: UInt8] = {
        var map: [UInt32: UInt8] = [
            0x0102: 0xC3, 0x0103: 0xE3, 0x0110: 0xD0, 0x0111: 0xF0, 0x01A0: 0xD5, 0x01A1: 0xF5,
            0x01AF: 0xDD, 0x01B0: 0xFD, 0x0300: 0xCC, 0x0301: 0xEC, 0x0303: 0xDE, 0x0309: 0xD2,
            0x0323: 0xF2, 0x20AB: 0xFE, 0x2205: 0xD8, 0x2300: 0xD8,
        ]
        let cp1252: [(UInt32, UInt8)] = [
            (0x20AC, 0x80), (0x201A, 0x82), (0x0192, 0x83), (0x201E, 0x84), (0x2026, 0x85), (0x2020, 0x86),
            (0x2021, 0x87), (0x02C6, 0x88), (0x2030, 0x89), (0x0160, 0x8A), (0x2039, 0x8B), (0x0152, 0x8C),
            (0x017D, 0x8E), (0x2018, 0x91), (0x2019, 0x92), (0x201C, 0x93), (0x201D, 0x94), (0x2022, 0x95),
            (0x2013, 0x96), (0x2014, 0x97), (0x02DC, 0x98), (0x2122, 0x99), (0x0161, 0x9A), (0x203A, 0x9B),
            (0x0153, 0x9C), (0x017E, 0x9E), (0x0178, 0x9F),
        ]
        for (scalar, byte) in cp1252 { map[scalar] = byte }
        return map
    }()

    /// Byte gốc của chữ Unicode nếu mọi ký tự đều là một byte đã bị đọc theo Latin-1/Windows-1258/1252; nil nếu có ký tự
    /// không đổi ngược được (chữ Unicode thật như "ễ").
    private static func legacyBytes(_ text: String) -> [UInt8]? {
        var bytes: [UInt8] = []
        bytes.reserveCapacity(text.unicodeScalars.count)
        for scalar in text.unicodeScalars {
            if scalar.value < 0x100 {
                bytes.append(UInt8(scalar.value))
            } else if let byte = reverseScalars[scalar.value] {
                bytes.append(byte)
            } else {
                return nil
            }
        }
        return bytes
    }

    // MARK: - Độ hợp lẽ tiếng Việt

    /// Chữ cái tiếng Việt (NFC, hoa và thường): chữ gốc viết thường bỏ dấu thanh, và có dấu thanh hay không.
    private static let vietnameseLetters: [Character: (base: Character, toned: Bool)] = {
        var letters: [Character: (base: Character, toned: Bool)] = ["đ": ("đ", false), "Đ": ("đ", false)]
        let bases = ["a", "ă", "â", "e", "ê", "i", "o", "ô", "ơ", "u", "ư", "y"]
        let tones: [String] = ["", "\u{300}", "\u{301}", "\u{303}", "\u{309}", "\u{323}"]
        for base in bases {
            for (index, tone) in tones.enumerated() {
                let lower = (base + tone).precomposedStringWithCanonicalMapping
                letters[Character(lower)] = (Character(base), index > 0)
                letters[Character(lower.uppercased())] = (Character(base), index > 0)
            }
        }
        return letters
    }()

    private static let vowels: Set<Character> = ["a", "ă", "â", "e", "ê", "i", "o", "ô", "ơ", "u", "ư", "y"]

    /// Cụm nguyên âm (bỏ dấu thanh) có trong tiếng Việt.
    private static let vowelClusters: Set<String> = [
        "a", "ă", "â", "e", "ê", "i", "o", "ô", "ơ", "u", "ư", "y",
        "ai", "ao", "au", "ay", "âu", "ây", "eo", "êu", "ia", "iê", "iu", "oa", "oă", "oe", "oi", "oo", "ôi", "ơi",
        "ua", "uâ", "uê", "ui", "uô", "uơ", "uy", "ưa", "ưi", "ươ", "ưu", "yê",
        "iêu", "oai", "oao", "oay", "oeo", "uây", "uôi", "uya", "uyê", "uyu", "ươi", "ươu", "yêu",
    ]

    /// Số chỗ trái lẽ tiếng Việt: ký hiệu Latin-1 lạc (« ¨ ¸ µ...), dấu tổ hợp không ghép được, chữ cái ngoài bảng chữ
    /// tiếng Việt, từ có hơn một dấu thanh, chữ hoa có dấu đứng sau chữ thường trong cùng từ ("TrÝ"), cụm nguyên âm
    /// không có trong tiếng Việt ("Nguyeón"), từ có hai cụm nguyên âm.
    static func oddity(_ text: String) -> Int {
        var score = 0
        var word: [Character] = []
        // Ký hiệu không phải chữ cái nằm kẹp giữa hai chữ cái ("t∅nh"): byte chữ bị phông đổi thành ký hiệu.
        var symbolAfterLetter = false
        for character in text {
            let scalar = character.unicodeScalars.first!
            let isMark = vietnameseLetters[character] == nil
                && character.unicodeScalars.contains { (0x300...0x36F).contains($0.value) }
            if (0x80...0xBF).contains(scalar.value) || scalar.value == 0xD7 || scalar.value == 0xF7 || isMark {
                score += 1
            }
            if character.isLetter || isMark {
                if symbolAfterLetter { score += 1 }
                symbolAfterLetter = false
                word.append(character)
            } else {
                symbolAfterLetter = !word.isEmpty && !character.isASCII && !character.isWhitespace
                if !word.isEmpty {
                    score += wordOddity(word)
                    word.removeAll(keepingCapacity: true)
                }
            }
        }
        return score + wordOddity(word)
    }

    private static func wordOddity(_ word: [Character]) -> Int {
        guard !word.isEmpty else { return 0 }
        var score = 0
        var tones = 0
        var previousLower = false
        var bases: [Character] = []
        bases.reserveCapacity(word.count)
        for character in word {
            if character.isASCII {
                bases.append(Character(character.lowercased()))
            } else if let letter = vietnameseLetters[character] {
                if letter.toned { tones += 1 }
                if character.isUppercase && previousLower { score += 1 }
                bases.append(letter.base)
            } else {
                score += 1
                bases.append("?")
            }
            previousLower = character.isLowercase
        }
        if tones > 1 { score += tones - 1 }
        var clusters: [(start: Int, text: String)] = []
        var index = 0
        while index < bases.count {
            guard vowels.contains(bases[index]) else {
                index += 1
                continue
            }
            let start = index
            var cluster = ""
            while index < bases.count && vowels.contains(bases[index]) {
                cluster.append(bases[index])
                index += 1
            }
            clusters.append((start, cluster))
        }
        guard !clusters.isEmpty else { return score }
        if clusters.count > 1 { return score + 1 }
        var cluster = clusters[0].text
        // "qu" và "gi" đứng đầu: u, i thuộc phụ âm khi còn nguyên âm theo sau ("quyên", "giường").
        if clusters[0].start == 1, cluster.count > 1, (bases[0] == "q" && cluster.first == "u")
            || (bases[0] == "g" && cluster.first == "i") {
            cluster.removeFirst()
        }
        return vowelClusters.contains(cluster) ? score : score + 1
    }

    /// Chữ hợp lẽ nhất trong các cách giải; hoà thì lấy cách đứng trước.
    private static func mostPlausible(_ candidates: [String]) -> String {
        var best = candidates[0]
        var bestScore = oddity(best)
        for candidate in candidates.dropFirst() where bestScore > 0 {
            let score = oddity(candidate)
            if score < bestScore {
                best = candidate
                bestScore = score
            }
        }
        return best
    }
}
