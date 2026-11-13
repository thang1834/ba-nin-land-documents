import Foundation
import Testing
@testable import SmartDocCore

/// Chữ mẫu tự viết (tên giả), mã hoá tay theo bảng TCVN3/VNI; tờ thật chỉ đo khi có SMARTDOC_MAP_GEOJSON.
@Suite struct VietnameseLegacyTextTests {
    private func bytes(_ parts: Any...) -> [UInt8] {
        var result: [UInt8] = []
        for part in parts {
            if let text = part as? String { result += Array(text.utf8) } else if let byte = part as? Int { result.append(UInt8(byte)) }
        }
        return result
    }

    @Test func asciiStaysAsIs() {
        #expect(VietnameseLegacyText.decode(Array("ONT+CLN 125.4".utf8)) == "ONT+CLN 125.4")
        #expect(VietnameseLegacyText.decode([]) == "")
    }

    @Test func tcvn3Letters() {
        #expect(VietnameseLegacyText.decode(bytes("Nguy", 0xD4, "n V", 0xA8, "n An")) == "Nguyễn Văn An")
        #expect(VietnameseLegacyText.decode(bytes("Tr", 0xC7, "n Th", 0xDE, " B", 0xD7, "nh")) == "Trần Thị Bình")
        #expect(VietnameseLegacyText.decode(bytes(0xA7, 0xAD, 0xEA, "ng")) == "Đường")
        #expect(VietnameseLegacyText.decode(bytes("Th", 0xF6, "a ", 0xAE, 0xCA, "t")) == "Thửa đất")
        #expect(VietnameseLegacyText.decode(bytes("Th", 0xAB, "n H", 0xB5)) == "Thôn Hà")
        // Mỗi hàng của bảng: ă, â, ê, ô, ơ, ư với đủ năm dấu.
        func spaced(_ codes: [UInt8]) -> [UInt8] { Array(codes.map { [$0, 0x20] }.joined().dropLast()) }
        #expect(VietnameseLegacyText.decode(spaced([0xB8, 0xB5, 0xB6, 0xB7, 0xB9])) == "á à ả ã ạ")
        #expect(VietnameseLegacyText.decode(spaced([0xBE, 0xBB, 0xBC, 0xBD, 0xC6])) == "ắ ằ ẳ ẵ ặ")
        #expect(VietnameseLegacyText.decode(spaced([0xCA, 0xC7, 0xC8, 0xC9, 0xCB])) == "ấ ầ ẩ ẫ ậ")
        #expect(VietnameseLegacyText.decode(spaced([0xD0, 0xCC, 0xCE, 0xCF, 0xD1])) == "é è ẻ ẽ ẹ")
        #expect(VietnameseLegacyText.decode(spaced([0xD5, 0xD2, 0xD3, 0xD4, 0xD6])) == "ế ề ể ễ ệ")
        #expect(VietnameseLegacyText.decode(spaced([0xDD, 0xD7, 0xD8, 0xDC, 0xDE])) == "í ì ỉ ĩ ị")
        #expect(VietnameseLegacyText.decode(spaced([0xE3, 0xDF, 0xE1, 0xE2, 0xE4])) == "ó ò ỏ õ ọ")
        #expect(VietnameseLegacyText.decode(spaced([0xE8, 0xE5, 0xE6, 0xE7, 0xE9])) == "ố ồ ổ ỗ ộ")
        #expect(VietnameseLegacyText.decode(spaced([0xED, 0xEA, 0xEB, 0xEC, 0xEE])) == "ớ ờ ở ỡ ợ")
        #expect(VietnameseLegacyText.decode(spaced([0xF3, 0xEF, 0xF1, 0xF2, 0xF4])) == "ú ù ủ ũ ụ")
        #expect(VietnameseLegacyText.decode(spaced([0xF8, 0xF5, 0xF6, 0xF7, 0xF9])) == "ứ ừ ử ữ ự")
        #expect(VietnameseLegacyText.decode(spaced([0xFD, 0xFA, 0xFB, 0xFC, 0xFE])) == "ý ỳ ỷ ỹ ỵ")
        #expect(VietnameseLegacyText.decode(spaced([0xA8, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE])) == "ă â ê ô ơ ư đ")
        #expect(VietnameseLegacyText.decode(spaced([0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7])) == "Ă Â Ê Ô Ơ Ư Đ")
        let decoded = VietnameseLegacyText.decode(bytes("Nguy", 0xD4, "n"))
        #expect(decoded == decoded.precomposedStringWithCanonicalMapping)
    }

    /// Phông chữ hoa TCVN3 (.VnTimeH) dùng mã chữ thường cho nguyên âm có dấu.
    @Test func capitalFontUppercasesTonedVowels() {
        #expect(VietnameseLegacyText.decode(bytes("HUY", 0xD6, "N ", 0xA7, 0xE5, "NG XA")) == "HUYỆN ĐỒNG XA")
        #expect(VietnameseLegacyText.decode(bytes("X", 0xB7, " M", 0xED, "I")) == "XÃ MỚI")
        #expect(VietnameseLegacyText.decode(bytes("UBND x", 0xB7)) == "UBND xã")
        #expect(VietnameseLegacyText.decode(bytes("X", 0xB7)) == "Xã")
    }

    @Test func vniIsRecognised() {
        #expect(VietnameseLegacyText.decode(bytes("Nguye", 0xE3, "n Va", 0xEA, "n An")) == "Nguyễn Văn An")
        #expect(VietnameseLegacyText.decode(bytes(0xD1, 0xF6, 0xF4, 0xF8, "ng")) == "Đường")
        #expect(VietnameseLegacyText.decode(bytes("Tho", 0xE2, "n Ha", 0xF8)) == "Thôn Hà")
        #expect(VietnameseLegacyText.decode(bytes("HUYE", 0xC4, "N")) == "HUYỆN")
    }

    /// MicroStation lưu UTF-16 sau FF FD; có file mà mỗi đơn vị UTF-16 lại là một byte TCVN3.
    @Test func microStationUnicodeText() {
        func utf16(_ text: String) -> [UInt8] {
            [0xFF, 0xFD] + text.utf16.flatMap { [UInt8($0 & 0xFF), UInt8($0 >> 8)] }
        }
        #expect(VietnameseLegacyText.decode(utf16("Nguyễn Văn An")) == "Nguyễn Văn An")
        #expect(VietnameseLegacyText.decode(utf16("\u{FEFF}Nguy\u{D4}n V\u{A8}n An")) == "Nguyễn Văn An")
    }

    @Test func repairsLegacyBytesReadAsUnicode() {
        // Byte TCVN3 chép thẳng thành U+00XX.
        #expect(VietnameseLegacyText.repair("Th\u{AB}n H\u{B5}") == "Thôn Hà")
        #expect(VietnameseLegacyText.repair("T\u{F3} H\u{E9}i") == "Tú Hội")
        #expect(VietnameseLegacyText.repair("M\u{E9}c") == "Mộc")
        // Byte TCVN3 đã qua Windows-1258: F2 thành dấu nặng tổ hợp, DE thành dấu ngã, DD thành Ư, có BOM.
        #expect(VietnameseLegacyText.repair("\u{FEFF}L\u{323} V\u{A8}n Hai") == "Lũ Văn Hai")
        #expect(VietnameseLegacyText.repair("\u{FEFF}Nguy\u{D4}n Th\u{303} Hoa") == "Nguyễn Thị Hoa")
        #expect(VietnameseLegacyText.repair("Th\u{1AF}ch") == "Thích")
        // Phông MicroStation đổi byte D8 thành ký hiệu đường kính.
        #expect(VietnameseLegacyText.repair("t\u{2205}nh") == "tỉnh")
        // Unicode thật giữ nguyên, kể cả dạng dựng sẵn hay tổ hợp.
        #expect(VietnameseLegacyText.repair("Nguyễn Văn Đông") == "Nguyễn Văn Đông")
        #expect(VietnameseLegacyText.repair("Đông") == "Đông")
        #expect(VietnameseLegacyText.repair("Nguye\u{302}\u{303}n") == "Nguyễn")
    }

    @Test func textTrimsAndPrefersUnicode() {
        func text(_ bytes: [UInt8], unicode: String? = nil) -> DgnText {
            DgnText(origin: MapPoint(0, 0), height: 1, width: 1, rotation: 0, justification: 2, font: 0, bytes: bytes,
                    unicode: unicode)
        }
        #expect(VietnameseLegacyText.text(of: text(bytes("  25 ", 0, 0))) == "25")
        #expect(VietnameseLegacyText.text(of: text(bytes("\u{1}LUC\r\n"))) == "LUC")
        #expect(VietnameseLegacyText.text(of: text([], unicode: " \u{FEFF}Th\u{AB}n ")) == "Thôn")
    }

    /// Chữ Unicode thật của V8 giữ nguyên khi đọc kiểu nào cũng hợp lẽ; chỉ đổi khi cách đọc TCVN3 hợp lẽ hơn hẳn.
    @Test func genuineUnicodeTextIsKept() {
        func text(_ unicode: String) -> DgnText {
            DgnText(origin: MapPoint(0, 0), height: 1, width: 1, rotation: 0, justification: 0, font: 0,
                    bytes: [0xFF, 0xFE], unicode: unicode)
        }
        let hamlet = VietnameseLegacyText.text(of: text("Thôn Tân Sơn"))
        #expect(hamlet == "Thôn Tân Sơn")
        let commune = VietnameseLegacyText.text(of: text("xã Cẩm Lý"))
        #expect(commune == "xã Cẩm Lý")
        let name = VietnameseLegacyText.text(of: text("Mộc Văn Hùng"))
        #expect(name == "Mộc Văn Hùng")
        let mojibake = VietnameseLegacyText.text(of: text("Th\u{AB}n H\u{B5}"))
        #expect(mojibake == "Thôn Hà")
        // Chữ 16 bit của V7 vẫn theo lối cũ: hoà thì đọc là TCVN3.
        let v7 = VietnameseLegacyText.repair("M\u{E9}c")
        #expect(v7 == "Mộc")
    }

    @Test func plausibilityScoresLegacyMojibakeHigher() {
        #expect(VietnameseLegacyText.oddity("Nguyễn Văn An") == 0)
        #expect(VietnameseLegacyText.oddity("quyền giường khuỷu ngoẹo") == 0)
        #expect(VietnameseLegacyText.oddity("NguyÔn V¨n An") > 0)
        #expect(VietnameseLegacyText.oddity("Nguyeón") > 0)
        #expect(VietnameseLegacyText.oddity("ẹửụứng") > 0)
    }

    // MARK: Tờ thật

    /// Giải mọi dòng chữ của các tờ GeoJSON: đếm bảng mã và số dòng còn trái lẽ tiếng Việt sau khi giải.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_GEOJSON"] != nil))
    func realSheetsDecodeCleanly() throws {
        let folder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["SMARTDOC_MAP_GEOJSON"]!)
        let limit = Int(ProcessInfo.processInfo.environment["SMARTDOC_MAP_GEOJSON_MAX_MB"] ?? "") ?? 40
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.fileSizeKey])
            .filter { $0.pathExtension == "geojson" }
            .filter { ((try? $0.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) <= limit << 20 }
        var counts: [String: Int] = [:]
        for file in files {
            let drawing = try CadastralGeoJSON.drawing(contentsOf: file)
            for element in drawing.elements {
                guard case .text(let text) = element.geometry else { continue }
                let value = VietnameseLegacyText.text(of: text)
                if let unicode = text.unicode {
                    let legacy = VietnameseLegacyText.repair(unicode) != unicode.precomposedStringWithCanonicalMapping
                        .replacingOccurrences(of: "\u{FEFF}", with: "")
                    counts[legacy ? "UTF-16 chứa byte TCVN3" : "UTF-16 Unicode thật", default: 0] += 1
                } else if text.bytes.allSatisfy({ $0 < 0x80 }) {
                    counts["ASCII", default: 0] += 1
                    continue
                } else {
                    let trim = CharacterSet.whitespacesAndNewlines.union(.controlCharacters)
                    let tcvn3 = VietnameseLegacyText.decodeTCVN3(text.bytes).trimmingCharacters(in: trim)
                    let vni = VietnameseLegacyText.decodeVNI(text.bytes).trimmingCharacters(in: trim)
                    counts[value == tcvn3 ? "8 bit TCVN3" : value == vni ? "8 bit VNI" : "8 bit khác", default: 0] += 1
                }
                if VietnameseLegacyText.oddity(value) > 0 { counts["còn trái lẽ", default: 0] += 1 }
            }
        }
        print("VIETNAMESE", counts.sorted { $0.key < $1.key })
        let legacy = (counts["8 bit TCVN3"] ?? 0) + (counts["8 bit VNI"] ?? 0) + (counts["8 bit khác"] ?? 0)
            + (counts["UTF-16 chứa byte TCVN3"] ?? 0) + (counts["UTF-16 Unicode thật"] ?? 0)
        #expect(legacy > 0)
        // Dưới 0,5% dòng chữ có dấu còn trái lẽ (lỗi gõ sẵn trong file).
        #expect(Double(counts["còn trái lẽ"] ?? 0) <= Double(legacy) * 0.005)
    }
}
