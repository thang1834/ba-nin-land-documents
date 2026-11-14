import CoreGraphics
import Foundation
import ImageIO
import Vision

// MARK: Chuẩn hóa để tìm

/// Chữ để so khi tìm: không phân biệt hoa thường, dấu, khổ chữ; `đ` thành `d`; chỉ giữ chữ và số.
/// `Vũ Trí Hội`, `VU TRI HOI` và `vu-tri-hoi` cùng thành `vutrihoi`.
public enum SearchText {
    public static func fold(_ text: String) -> String {
        // `đ` không phải chữ `d` có dấu nên `.diacriticInsensitive` không bỏ.
        let folded = text.lowercased()
            .folding(options: [.diacriticInsensitive, .widthInsensitive], locale: nil)
            .replacingOccurrences(of: "đ", with: "d")
        return String(String.UnicodeScalarView(folded.unicodeScalars.filter(CharacterSet.alphanumerics.contains)))
    }
}

/// Một tên người đã chuẩn hóa để tìm. Mỗi từ gõ vào phải khớp từ đầu một chữ của tên: `hoi` tìm được `Vũ Trí Hội`,
/// `an` tìm được `An`, `Anh` nhưng không lấy mọi tên có `an` ở giữa như `Hoàng`, `Văn`, `Thanh`.
public struct PersonNameKey: Hashable, Sendable {
    /// Tên để hiện.
    public let name: String
    /// Các chữ của tên đã chuẩn hóa, viết liền: `vutrihoi`. Hai cách viết của cùng một tên có cùng khóa này.
    public let key: String
    private let scalars: [Unicode.Scalar]
    /// Vị trí bắt đầu của từng chữ trong `scalars`.
    private let starts: [Int]

    public init(_ name: String) {
        self.name = name
        var scalars: [Unicode.Scalar] = [], starts: [Int] = []
        for word in name.split(whereSeparator: { !$0.isLetter && !$0.isNumber }) {
            let folded = SearchText.fold(String(word))
            guard !folded.isEmpty else { continue }
            starts.append(scalars.count)
            scalars.append(contentsOf: folded.unicodeScalars)
        }
        self.scalars = scalars
        self.starts = starts
        key = String(String.UnicodeScalarView(scalars))
    }

    private func occurs(_ term: [Unicode.Scalar], at start: Int) -> Bool {
        start + term.count <= scalars.count && scalars[start..<(start + term.count)].elementsEqual(term)
    }

    /// `term` đã qua `SearchText.fold`. Khớp khi nó bắt đầu đúng ở đầu một chữ, kể cả viết liền qua nhiều chữ (`trihoi`).
    public func matches(term: String) -> Bool {
        let term = Array(term.unicodeScalars)
        return !term.isEmpty && starts.contains { occurs(term, at: $0) }
    }

    /// Cùng thang với tìm theo tên file. 0: tên bắt đầu bằng cụm đã gõ (`vu tri`). 1: cụm đã gõ liền nhau từ đầu một chữ
    /// (`tri hoi`, `hoi`). 2: đủ các từ, mỗi từ ở đầu một chữ, không liền nhau (`vu hoi`). Nil: không khớp.
    public func rank(terms: [String]) -> Int? {
        guard !terms.isEmpty, terms.allSatisfy(matches(term:)) else { return nil }
        let joined = Array(terms.joined().unicodeScalars)
        if occurs(joined, at: 0) { return 0 }
        return starts.contains { occurs(joined, at: $0) } ? 1 : 2
    }

    /// Gộp tên của nhiều giấy tờ trong một hồ sơ: mỗi người một lần, giữ thứ tự gặp đầu, ưu tiên cách viết có dấu.
    public static func merged(_ lists: [[PersonNameKey]]) -> [PersonNameKey] {
        var result: [PersonNameKey] = []
        for item in lists.joined() where !item.key.isEmpty {
            if let at = result.firstIndex(where: { $0.key == item.key }) {
                if !HolderNameParser.hasMarks(result[at].name) && HolderNameParser.hasMarks(item.name) { result[at] = item }
            } else {
                result.append(item)
            }
        }
        return result
    }
}

// MARK: Lấy tên từ các dòng chữ

/// Một dòng chữ đọc được, hộp 0...1 gốc dưới trái, theo chiều đọc của trang.
public struct NameLine: Equatable, Sendable {
    public let text: String
    public let box: CGRect

    public init(text: String, box: CGRect) {
        self.text = text
        self.box = box
    }
}

/// Tìm tên người trong các dòng chữ của một trang. Thuần túy để test được không cần Vision.
///
/// - Thẻ căn cước, CMND: tên đứng sau nhãn "Họ và tên / Full name" (căn cước 2024: "Họ, chữ đệm và tên khai sinh"), cùng
///   dòng hoặc ngay dòng dưới. Mặt sau có dòng mã `VU<<TRI<HOI<<<…`, không dấu, dùng khi không đọc được mặt trước.
/// - GCN: tên chủ sử dụng đứng sau "Ông", "Bà" ở mục người sử dụng đất của trang đầu (sổ cũ: trang kế bìa):
///   "Ông: NGUYỄN VĂN A, năm sinh…", "Hộ ông Nguyễn Văn A và bà Trần Thị B".
public enum HolderNameParser {
    struct Token {
        let text: String
        let folded: String
        let isWord: Bool
    }

    static func tokens(_ text: String) -> [Token] {
        var result: [Token] = []
        var word = ""
        func flush() {
            guard !word.isEmpty else { return }
            result.append(Token(text: word, folded: SearchText.fold(word), isWord: true))
            word = ""
        }
        for character in text.precomposedStringWithCanonicalMapping {
            if character.isLetter || character.isNumber {
                word.append(character)
            } else {
                flush()
                if !character.isWhitespace { result.append(Token(text: String(character), folded: "", isWord: false)) }
            }
        }
        flush()
        return result
    }

    /// Nhãn tên trên giấy tờ tùy thân, đã bỏ dấu.
    static let labels: [[String]] = [["ho", "va", "ten"], ["ho", "ten"], ["chu", "dem", "va", "ten"], ["full", "name"]]
    /// Nhãn tên của người khác: "Họ tên cha", "Họ và tên mẹ".
    static let otherPerson: Set<String> = ["cha", "me", "vo", "chong", "chu", "nguoi", "father", "mother", "spouse"]
    /// Phần còn lại của nhãn, bỏ qua trước khi lấy tên: "… và tên khai sinh / Full name:".
    static let labelTail: Set<String> = ["khai", "sinh", "full", "name", "surname", "given", "names", "middle", "and"]
    /// "Ông", "Bà" đứng trước tên chủ sử dụng.
    static let titles: Set<String> = ["ong", "ba"]
    /// Chữ thường đứng ngay trước "ông", "bà" mà vẫn là danh xưng: "Hộ ông", "và bà", "vợ là bà", "hộ gia đình ông".
    static let titleLeads: Set<String> = ["ho", "va", "la", "vo", "chong", "cho", "dinh"]
    /// Hai chữ liền nhau không bao giờ thuộc tên, dù viết hoa: "Năm sinh", "Địa chỉ"… Từng chữ một vẫn có thể là tên
    /// ("Năm", "Sinh", "Hồ"), nên chặn theo cặp.
    static let stopPairs: Set<[String]> = [["nam", "sinh"], ["sinh", "nam"], ["ngay", "sinh"], ["ho", "chieu"], ["dia", "chi"],
                                           ["thuong", "tru"], ["quoc", "tich"], ["can", "cuoc"], ["cong", "dan"],
                                           ["dan", "toc"], ["gioi", "tinh"], ["que", "quan"], ["noi", "cu"], ["noi", "o"],
                                           ["cong", "ty"]]
    /// Chữ không bao giờ là một phần của tên người.
    static let stopWords: Set<String> = ["cmnd", "cccd", "cmt", "so", "tnhh"]
    /// Cụm của nhãn và tiêu đề: dòng có cụm này không phải tên người.
    static let notNames = ["cong hoa", "chu nghia", "can cuoc", "cong dan", "giay chung nhan", "su dung", "so huu",
                           "ngay sinh", "gioi tinh", "quoc tich", "que quan", "thuong tru", "cu tru", "co gia tri",
                           "full name", "date of", "place of", "thua dat", "dia chi", "ho va ten"]
    /// Âm tiết tiếng Việt dài nhất là 7 chữ cái ("nghiêng").
    static let longestWord = 7
    static let mostWords = 6

    private static func isCaps(_ token: Token) -> Bool { token.text == token.text.uppercased() }

    private static func isNameWord(_ token: Token) -> Bool {
        token.isWord && token.text.allSatisfy(\.isLetter) && token.text.count <= longestWord
            && token.text.first?.isUppercase == true && !stopWords.contains(token.folded)
    }

    /// Tên bắt đầu ở `start`: các chữ viết hoa liền nhau, dừng ở dấu câu, chữ thường hay số. Tên in hoa toàn bộ thì dừng ở
    /// chữ đầu tiên không in hoa ("NGUYỄN VĂN A Năm sinh"). Nil nếu không giống tên người.
    static func name(in tokens: [Token], from start: Int) -> String? {
        var words: [Token] = []
        var index = start
        while index < tokens.count, words.count < mostWords {
            let token = tokens[index]
            guard isNameWord(token) else { break }
            if let first = words.first, isCaps(first), first.text.count > 1, !isCaps(token) { break }
            if index + 1 < tokens.count, tokens[index + 1].isWord, stopPairs.contains([token.folded, tokens[index + 1].folded]) { break }
            words.append(token)
            index += 1
        }
        guard words.count >= 2, words.contains(where: { $0.text.count > 1 }),
              words.reduce(0, { $0 + $1.text.count }) >= 4 else { return nil }
        // So cả chữ: "Công Hoan" không phải "cộng hòa".
        let plain = " " + words.map(\.folded).joined(separator: " ") + " "
        guard !notNames.contains(where: { plain.contains(" \($0) ") }) else { return nil }
        return words.map(\.text).joined(separator: " ").capitalized(with: Locale(identifier: "vi_VN"))
    }

    /// Chữ đầu tiên sau `start`, bỏ qua dấu câu, dấu chấm dẫn và phần còn lại của nhãn.
    private static func firstWord(in tokens: [Token], after start: Int, skipping tail: Set<String> = []) -> Int? {
        var index = start
        while index < tokens.count {
            let token = tokens[index]
            if !token.isWord || tail.contains(token.folded) {
                index += 1
                continue
            }
            return index
        }
        return nil
    }

    /// Dòng nằm cùng hàng, bên phải `line`: Vision tách "Ông:" và tên in cách xa thành hai dòng.
    private static func rightNeighbor(of line: NameLine, in lines: [NameLine]) -> NameLine? {
        lines.filter { other in
            let shared = min(line.box.maxY, other.box.maxY) - max(line.box.minY, other.box.minY)
            return other != line && shared >= 0.5 * min(line.box.height, other.box.height)
                && other.box.minX >= line.box.maxX - 0.01 && other.box.minX - line.box.maxX < 0.5
        }.min { $0.box.minX < $1.box.minX }
    }

    /// Dòng gần nhất ngay dưới nhãn, cùng cột: tên trên căn cước in ở dòng riêng dưới "Họ và tên / Full name".
    private static func lineBelow(_ line: NameLine, in lines: [NameLine]) -> NameLine? {
        let height = max(line.box.height, 0.005)
        return lines.filter { other in
            other != line && other.box.maxY <= line.box.midY && line.box.minY - other.box.maxY <= 3 * height
                && other.box.minX < line.box.maxX + line.box.width * 0.5 && other.box.maxX > line.box.minX - line.box.width * 0.5
        }.min { line.box.minY - $0.box.maxY < line.box.minY - $1.box.maxY }
    }

    private static func nameStarting(_ line: NameLine?) -> String? {
        guard let line else { return nil }
        let words = tokens(line.text)
        return firstWord(in: words, after: 0).flatMap { name(in: words, from: $0) }
    }

    /// Tên sau nhãn "Họ và tên".
    static func labelledNames(_ lines: [NameLine]) -> [String] {
        lines.compactMap { line in
            let all = tokens(line.text)
            let words = all.indices.filter { all[$0].isWord }
            var end: Int?
            for label in labels {
                for at in words.indices where at + label.count <= words.count {
                    guard label.indices.allSatisfy({ all[words[at + $0]].folded == label[$0] }) else { continue }
                    let last = words[at + label.count - 1]
                    if let next = words.first(where: { $0 > last }), otherPerson.contains(all[next].folded) { continue }
                    end = max(end ?? last, last)
                }
            }
            guard let end else { return nil }
            if let start = firstWord(in: all, after: end + 1, skipping: labelTail), let found = name(in: all, from: start) {
                return found
            }
            return nameStarting(rightNeighbor(of: line, in: lines)) ?? nameStarting(lineBelow(line, in: lines))
        }
    }

    /// Tên sau "Ông", "Bà". Danh xưng phải mở đầu một vế (đầu dòng, sau dấu câu, sau "Hộ", "và", "là"…), để tên đường
    /// như "số 10 Bà Huyện Thanh Quan" không bị lấy.
    static func titledNames(_ lines: [NameLine]) -> [String] {
        var found: [String] = []
        for line in lines {
            let all = tokens(line.text)
            var index = 0
            while index < all.count {
                defer { index += 1 }
                let token = all[index]
                guard token.isWord, titles.contains(token.folded) else { continue }
                let previous = index > 0 ? all[index - 1] : nil
                let opens = previous.map { !$0.isWord } ?? true
                let led = previous.map { $0.isWord && titleLeads.contains($0.folded) } ?? false
                guard (token.text.first?.isUppercase == true && opens) || led else { continue }
                var start = index + 1
                // "Ông (Bà):" trên mẫu chưa điền.
                if start < all.count, all[start].text == "(", let close = all[start...].firstIndex(where: { $0.text == ")" }) {
                    start = close + 1
                }
                if let first = firstWord(in: all, after: start) {
                    // Chỉ bỏ qua dấu câu ngay sau danh xưng; chữ đầu tiên phải là tên.
                    guard all[start..<first].allSatisfy({ [":", "-", "."].contains($0.text) }) else { continue }
                    if let name = name(in: all, from: first) {
                        found.append(name)
                        index = first + name.split(separator: " ").count - 1
                    }
                } else if let name = nameStarting(rightNeighbor(of: line, in: lines)) {
                    found.append(name)
                }
            }
        }
        return found
    }

    /// Dòng tên của vùng mã máy đọc mặt sau thẻ: `VU<<TRI<HOI<<<<<<<`, họ trước `<<`, các chữ sau ngăn bằng `<`.
    static func codeLineNames(_ lines: [NameLine]) -> [String] {
        lines.compactMap { line in
            let code = line.text.replacingOccurrences(of: " ", with: "").replacingOccurrences(of: "«", with: "<<")
                .replacingOccurrences(of: "‹", with: "<").uppercased()
            guard code.count >= 20, code.contains("<<"), code.allSatisfy({ $0 == "<" || ("A"..."Z").contains($0) }),
                  !code.hasPrefix("ID"), !code.hasPrefix("I<") else { return nil }
            let parts = code.split(separator: "<", omittingEmptySubsequences: true).map(String.init)
            guard (2...mostWords).contains(parts.count), parts.allSatisfy({ $0.count <= longestWord }) else { return nil }
            return parts.joined(separator: " ").capitalized(with: Locale(identifier: "vi_VN"))
        }
    }

    /// Tên trong các dòng của một trang, mỗi người một lần, theo thứ tự: nhãn tên, danh xưng, dòng mã.
    public static func names(in lines: [NameLine]) -> [String] {
        merge([], labelledNames(lines) + titledNames(lines) + codeLineNames(lines))
    }

    /// Có dấu tiếng Việt: tên đọc từ chữ in, không phải từ dòng mã.
    public static func hasMarks(_ name: String) -> Bool {
        name.folding(options: .diacriticInsensitive, locale: nil) != name || name.contains("đ") || name.contains("Đ")
    }

    /// Thêm tên mới vào danh sách, mỗi người một lần; cách viết có dấu thay cách viết không dấu của cùng tên.
    public static func merge(_ names: [String], _ more: [String]) -> [String] {
        PersonNameKey.merged([names.map(PersonNameKey.init), more.map(PersonNameKey.init)]).map(\.name)
    }
}

// MARK: Đọc bằng Vision

/// Một trang ảnh đã lưu (JPEG, PNG hoặc PDF một trang) và độ xoay của nó.
public struct NamePage: Hashable, Sendable {
    public let url: URL
    public let rotation: Int

    public init(url: URL, rotation: Int) {
        self.url = url
        self.rotation = rotation
    }
}

/// Đọc tên người trên giấy tờ bằng Vision, chạy hoàn toàn trên máy.
public enum HolderNameReader {
    /// Đủ nét cho chữ cỡ 10 trên bìa A4, nhẹ hơn nhiều so với cỡ đọc số seri.
    public static let maxEdge: CGFloat = 2400

    /// Số trang đầu được đọc của một loại giấy. GT có thể có hai thẻ (vợ chồng), mỗi thẻ hai mặt; GCN có tên ở trang đầu,
    /// sổ cũ ở trang kế bìa.
    public static func pageLimit(for kind: DocumentKind?) -> Int { kind == .gt ? 4 : 2 }

    /// Tên trên một ảnh trang. Nil khi Vision lỗi, để lần sau đọc lại chứ không ghi nhận là trang không có tên.
    /// Mã QR của căn cước có họ tên đủ dấu, đúng từng chữ, nên đi trước. Chữ in hoa trên thẻ thì Vision hay đọc sai dấu
    /// ("NGUYÊN" cho "NGUYỄN", "PHAM" cho "PHẠM"), dòng mã mặt sau thì lẫn chữ ("DEUK" cho "ĐỀU"): ảnh thật 14/11/2026, mã
    /// QR của các thẻ đó đều cho đúng tên.
    public static func read(image: CGImage) -> [String]? {
        if let name = qrName(in: image) { return [name] }
        return textNames(in: image)
    }

    /// Tên đọc từ chữ in trên trang. Nil khi Vision lỗi.
    static func textNames(in image: CGImage) -> [String]? {
        guard let upright = recognize(image, orientation: .up) else { return nil }
        // Trang nằm ngang hay lộn ngược: Vision vẫn đọc được chữ, nhưng "dòng dưới nhãn" chỉ đúng theo chiều đọc thật,
        // nên bỏ hẳn lượt này và đọc lại theo chiều ấy.
        guard let turn = upright.turn else { return HolderNameParser.names(in: upright.lines) }
        return recognize(image, orientation: turn).map { HolderNameParser.names(in: $0.lines) }
    }

    /// Họ tên trong mã QR của căn cước trên ảnh (`CitizenCard.readQR`), viết hoa chữ đầu như tên đọc từ chữ in. Nil khi
    /// không có mã của thẻ, hay mã không có đủ họ và tên.
    static func qrName(in image: CGImage) -> String? {
        guard let card = CitizenCard.readQR(images: [image]) else { return nil }
        let words = card.fullName.precomposedStringWithCanonicalMapping.split(whereSeparator: \.isWhitespace)
        guard words.count >= 2 else { return nil }
        return words.joined(separator: " ").capitalized(with: Locale(identifier: "vi_VN"))
    }

    static func recognize(_ image: CGImage, orientation: CGImagePropertyOrientation)
        -> (lines: [NameLine], turn: CGImagePropertyOrientation?)? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["vi-VT", "en-US"]
        let handler = VNImageRequestHandler(cgImage: image, orientation: orientation, options: [:])
        guard (try? handler.perform([request])) != nil else { return nil }
        let sideways = orientation == .left || orientation == .right
        let width = CGFloat(sideways ? image.height : image.width), height = CGFloat(sideways ? image.width : image.height)
        var lines: [NameLine] = []
        var votes = [Double](repeating: 0, count: 4)
        for observation in request.results ?? [] {
            guard let text = observation.topCandidates(1).first else { continue }
            lines.append(NameLine(text: text.string, box: observation.boundingBox))
            let letters = text.string.filter(\.isLetter).count
            guard letters >= 3, text.confidence >= 0.5 else { continue }
            let dx = (observation.topRight.x - observation.topLeft.x) * width
            let dy = (observation.topRight.y - observation.topLeft.y) * height
            guard dx.isFinite, dy.isFinite, hypot(dx, dy) > 1, let quarter = ScanOrientation.quarter(of: atan2(dy, dx)) else { continue }
            votes[quarter] += Double(min(letters, 24)) * Double(text.confidence)
        }
        let total = votes.reduce(0, +)
        var turn: CGImagePropertyOrientation?
        if orientation == .up, let best = votes.indices.max(by: { votes[$0] < votes[$1] }), best != 0,
           votes[best] >= ScanOrientation.minimumVotes, votes[best] / total >= ScanOrientation.minimumShare {
            // Cùng quy ước với `ScanOrientation`: hướng `best` cần xoay trang `best × 90°` theo chiều kim đồng hồ.
            turn = [CGImagePropertyOrientation.up, .right, .down, .left][best]
        }
        return (lines, turn)
    }

    /// Đọc các trang theo cặp (hai mặt một tờ hay một thẻ). Mặt nào của cặp có mã QR căn cước thì tên trong mã là tên của
    /// cả thẻ, không đọc chữ in nữa: căn cước gắn chip in mã ở mặt trước, căn cước mẫu 2024 in ở mặt sau, và chữ in hoa ở
    /// mặt trước hay dòng mã đọc lẫn chữ sẽ thành cách viết sai hay một người khác. Không có mã thì đọc chữ in: mặt đầu có
    /// tên in có dấu thì bỏ mặt kia; chỉ có tên không dấu của dòng mã thì đọc thêm mặt kia để lấy cách viết có dấu. Trang
    /// không mở được thì bỏ qua. Nil khi Vision lỗi hoặc không mở được trang nào: chưa biết gì, lần sau đọc lại.
    static func read(document pages: [() -> CGImage?]) -> [String]? {
        var found: [String] = []
        var opened = false
        for pair in stride(from: 0, to: pages.count, by: 2) {
            let sides = pages[pair..<min(pair + 2, pages.count)].compactMap { $0() }
            opened = opened || !sides.isEmpty
            if let name = sides.lazy.compactMap(qrName(in:)).first {
                found = HolderNameParser.merge(found, [name])
                continue
            }
            for image in sides {
                guard let names = textNames(in: image) else { return nil }
                found = HolderNameParser.merge(found, names)
                if names.contains(where: HolderNameParser.hasMarks) { break }
            }
        }
        return opened ? found : nil
    }

    /// Tên trên các trang đầu của một loại giấy trong lô đang làm, theo độ xoay đã lưu.
    public static func read(pages: [NamePage]) -> [String]? {
        read(document: pages.map { page in
            {
                ImageTools.loadImage(url: page.url, maxEdge: maxEdge).flatMap { ImageTools.rotated($0, degrees: page.rotation) }
            }
        })
    }

    /// Tên trên `limit` trang đầu của một PDF đã xuất hay đã nhập. Nil khi không mở được file (mất, hỏng, cần mật khẩu).
    public static func read(pdf url: URL, limit: Int) -> [String]? {
        guard let document = CGPDFDocument(url as CFURL), !document.isEncrypted || document.unlockWithPassword("") else { return nil }
        let count = min(document.numberOfPages, limit)
        guard count > 0 else { return [] }
        return read(document: (1...count).map { number in
            { document.page(at: number).flatMap { ImageTools.render(page: $0, maxEdge: maxEdge) } }
        })
    }
}

// MARK: Lưu

/// Tên đã đọc, lưu trong một file JSON riêng, không đụng tới manifest của lô hay thư viện đã nhập: xóa file này chỉ làm app
/// đọc lại. Khóa theo nội dung nên giấy tờ đổi thì khóa đổi theo:
/// - `pages:<file>@<xoay>|…`: các trang đầu của một loại giấy trong lô đang làm. Trang chụp lại có file mới.
/// - `sha256:<mã>`: một PDF đã xuất hay đã nhập. Cùng một file mở từ thư mục hay nhập vào thư viện dùng chung kết quả.
public final class HolderNameIndex: @unchecked Sendable {
    /// Tăng khi cách đọc tên đổi: kết quả của cách cũ bị bỏ để đọc lại. 2: tên trên căn cước lấy từ mã QR (14/11/2026).
    public static let readerVersion = 2

    private struct Stored: Codable {
        var version: Int
        var entries: [String: [String]]
    }

    public let url: URL
    private let lock = NSLock()
    private var entries: [String: [String]] = [:]
    private var unsaved = false

    public init(url: URL) {
        self.url = url
        if let data = try? Data(contentsOf: url), let stored = try? JSONDecoder().decode(Stored.self, from: data),
           stored.version == Self.readerVersion {
            entries = stored.entries
        }
    }

    /// Nil khi chưa đọc; mảng rỗng khi đã đọc mà không thấy tên.
    public func names(for key: String) -> [String]? { lock.withLock { entries[key] } }

    public func set(_ names: [String], for key: String) {
        lock.withLock {
            entries[key] = names
            unsaved = true
        }
    }

    public var count: Int { lock.withLock { entries.count } }

    /// Ghi nguyên tử khi có thay đổi. Ghi lỗi thì giữ cờ để lần sau ghi lại; mất file chỉ làm app đọc lại.
    @discardableResult public func save() -> Bool {
        let data: Data? = lock.withLock {
            guard unsaved else { return nil }
            unsaved = false
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys]
            return try? encoder.encode(Stored(version: Self.readerVersion, entries: entries))
        }
        guard let data else { return true }
        do {
            try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try AtomicFile.write(data, to: url)
            return true
        } catch {
            lock.withLock { unsaved = true }
            return false
        }
    }

    /// Khóa của các trang đầu một loại giấy, đúng những trang `HolderNameReader` đọc.
    public static func key(pages: [PageRecord], kind: DocumentKind) -> String {
        "pages:" + pages.prefix(HolderNameReader.pageLimit(for: kind)).map { "\($0.file)@\($0.rotation)" }.joined(separator: "|")
    }

    public static func key(sha256: String) -> String { "sha256:" + sha256.lowercased() }
}
