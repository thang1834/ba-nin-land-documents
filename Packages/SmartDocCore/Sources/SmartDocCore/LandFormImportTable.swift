import CoreGraphics
import Foundation
import PDFKit

/// Đọc bảng "Danh sách các thửa đất" của mẫu nhiều thửa theo vị trí chữ trên trang.
///
/// Thứ tự chữ PDFKit trả về không dùng được cho bảng: ô địa chỉ và ô nguồn gốc xuống nhiều dòng, chữ của các cột lẫn vào
/// nhau. Ở đây mỗi từ được xếp vào cột theo hoành độ và vào hàng theo tung độ:
/// - Cột: hàng đánh số "(1) … (8)" có mỗi số nằm giữa một cột. Biết tâm tám cột thì chỉ còn một ẩn là mép trái bảng (mép
///   kế = 2 × tâm − mép trước); chọn mép trái sao cho không từ nào của bảng bị một đường kẻ cột cắt ngang. Bản in nào
///   không canh giữa hàng đánh số thì tìm mép cột theo khe trắng giữa các cột (`columnEdges(between:words:)`).
/// - Hàng: mỗi thửa có số thứ tự ở cột đầu. Bản in của Chrome và bản app này dựng căn ô lên trên (số thứ tự nằm trên
///   dòng đầu của hàng). File Word của đơn mở bằng bộ đọc Word của macOS (TextEdit) rồi in thì ô căn giữa theo chiều dọc
///   (số thứ tự nằm giữa hàng). Kiểu căn nhận ra từ hàng tiêu đề.
enum LandFormImportTable {
    struct Word {
        let text: String
        let box: CGRect
        var midX: CGFloat { box.midX }
        var midY: CGFloat { box.midY }
    }

    /// Các từ của trang kèm khung, toạ độ của trang (y hướng lên).
    static func words(on page: PDFPage) -> [Word] {
        let string = (page.string ?? "") as NSString
        var words: [Word] = []
        var start: Int?
        func close(at end: Int) {
            guard let from = start else { return }
            start = nil
            let range = NSRange(location: from, length: end - from)
            guard let box = page.selection(for: range)?.bounds(for: page), !box.isNull, box.width > 0, box.height > 0 else {
                return
            }
            words.append(Word(text: string.substring(with: range).precomposedStringWithCanonicalMapping, box: box))
        }
        for index in 0..<string.length {
            let unit = string.character(at: index)
            let space = Unicode.Scalar(unit).map {
                $0.properties.isWhitespace || $0.properties.generalCategory == .control
            } ?? false
            if space {
                close(at: index)
            } else if start == nil {
                start = index
            }
        }
        close(at: string.length)
        return words
    }

    private struct Line {
        var words: [Word]
        var midY: CGFloat
        var top: CGFloat { words.map(\.box.maxY).max() ?? midY }
        var text: String { words.sorted { $0.box.minX < $1.box.minX }.map(\.text).joined(separator: " ") }
    }

    /// Gom từ thành dòng theo tung độ, từ trên xuống.
    private static func lines(_ words: [Word]) -> [Line] {
        var lines: [Line] = []
        for word in words.sorted(by: { $0.midY > $1.midY }) {
            if let last = lines.indices.last, abs(lines[last].midY - word.midY) < 2.5 {
                lines[last].words.append(word)
            } else {
                lines.append(Line(words: [word], midY: word.midY))
            }
        }
        return lines
    }

    /// Hàng đánh số cột: tám từ "(1)" … "(8)" trên cùng một dòng, từ trái sang.
    private static func numberRow(_ words: [Word]) -> [Word]? {
        for first in words where first.text == "(1)" {
            var row = [first]
            for number in 2...8 {
                guard let last = row.last, let next = words.first(where: {
                    $0.text == "(\(number))" && abs($0.midY - first.midY) < 3 && $0.box.minX > last.box.maxX
                }) else { break }
                row.append(next)
            }
            if row.count == 8 { return row }
        }
        return nil
    }

    private static let signDate = try! NSRegularExpression(
        pattern: #"ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}"#.precomposedStringWithCanonicalMapping)
    private static let signer = "người kê khai".precomposedStringWithCanonicalMapping

    /// Mép trên của khối ký cuối bảng; nil khi trang chưa tới cuối bảng. Khối ký canh phải trong một ô gộp cả tám cột,
    /// nên chỉ xét các dòng không có chữ nào ở ba cột đầu (`left` là tâm cột thứ ba): dòng "…, ngày … tháng … năm …",
    /// hoặc dòng "Người kê khai" (viết thường hay in hoa) cùng dòng ngày ngay trên nó.
    private static func signTop(_ lines: [Line], rightOf left: CGFloat) -> CGFloat? {
        func apart(_ line: Line) -> Bool { (line.words.map(\.box.minX).min() ?? 0) > left }
        for (index, line) in lines.enumerated() where apart(line) {
            let text = line.text.lowercased()
            if signDate.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil { return line.top }
            guard text == signer else { continue }
            // Dòng ngày để trống ("ngày … tháng … năm …") không khớp mẫu số ở trên nhưng vẫn thuộc khối ký.
            if index > 0, apart(lines[index - 1]) {
                let above = lines[index - 1].text.lowercased()
                if ["ngày", "tháng", "năm"].allSatisfy({ above.contains($0.precomposedStringWithCanonicalMapping) }) {
                    return lines[index - 1].top
                }
            }
            return line.top
        }
        return nil
    }

    /// Dò một ẩn: chấm điểm từng giá trị thử (nil là giá trị không hợp lệ), rồi lấy điểm giữa của dải liên tiếp dài nhất
    /// đạt điểm cao nhất. Lấy giữa dải vì ở đó ranh giới cách xa chữ hai bên nhất.
    private static func bestFit(_ candidates: [CGFloat], score: (CGFloat) -> Int?) -> CGFloat? {
        var best: (score: Int, values: [CGFloat])?
        var run: (score: Int, values: [CGFloat])?
        func close() {
            if let ended = run {
                let longer = ended.values.count > best?.values.count ?? 0
                if ended.score > best?.score ?? -1 || (ended.score == best?.score && longer) { best = ended }
            }
            run = nil
        }
        for candidate in candidates {
            guard let score = score(candidate) else {
                close()
                continue
            }
            if run?.score == score {
                run?.values.append(candidate)
            } else {
                close()
                run = (score, [candidate])
            }
        }
        close()
        return best.map { $0.values[$0.values.count / 2] }
    }

    /// Chín mép cột từ tâm tám cột: thử các mép trái, giữ mép mà nhiều từ nằm trọn trong một cột nhất.
    static func columnEdges(centers: [CGFloat], fitting words: [Word]) -> [CGFloat]? {
        guard centers.count == 8, centers == centers.sorted() else { return nil }
        func edges(from left: CGFloat) -> [CGFloat]? {
            var edges = [left]
            for center in centers {
                guard let last = edges.last, center - last >= 2 else { return nil }
                edges.append(2 * center - last)
            }
            return edges
        }
        let lefts = stride(from: 320, through: 8, by: -1).map { centers[0] - CGFloat($0) * 0.25 }
        return bestFit(lefts) { left in
            edges(from: left).map { edges in words.filter { column(of: $0, edges: edges, strict: true) != nil }.count }
        }.flatMap(edges(from:))
    }

    /// Mép cột theo khe trắng: giữa số của hai cột liền nhau, mép cột nằm trong khoảng không có chữ nào của bảng đè lên.
    /// Chỉ nhận khi chỗ nào cũng có đúng một khe (rộng từ 5 pt, khoảng cách giữa hai từ hẹp hơn thế): có hai khe thì không
    /// biết khe nào là mép cột, thà không đọc bảng còn hơn xếp nhầm chữ sang cột bên.
    static func columnEdges(between numbers: [Word], words: [Word]) -> [CGFloat]? {
        guard numbers.count == 8, let first = words.map(\.box.minX).min(), let last = words.map(\.box.maxX).max() else {
            return nil
        }
        var edges = [first - 2]
        for (left, right) in zip(numbers, numbers.dropFirst()) {
            let lower = left.box.maxX, upper = right.box.minX
            let spans = words.map { (from: max($0.box.minX, lower), to: min($0.box.maxX, upper)) }
                .filter { $0.from < $0.to }.sorted { $0.from < $1.from }
            var gaps: [(from: CGFloat, to: CGFloat)] = []
            var cursor = lower
            for span in spans {
                if span.from - cursor >= 5 { gaps.append((cursor, span.from)) }
                cursor = max(cursor, span.to)
            }
            if upper - cursor >= 5 { gaps.append((cursor, upper)) }
            guard gaps.count == 1 else { return nil }
            edges.append((gaps[0].from + gaps[0].to) / 2)
        }
        return edges + [last + 2]
    }

    /// Mép cột của bảng: theo tâm hàng đánh số khi cách đó xếp trọn mọi từ; không thì theo khe trắng; cuối cùng mới lấy
    /// kết quả gần đúng nhất của cách đầu.
    private static func columnEdges(numbers: [Word], fitting words: [Word]) -> [CGFloat]? {
        let centred = columnEdges(centers: numbers.map(\.midX), fitting: words)
        if let centred, words.allSatisfy({ column(of: $0, edges: centred, strict: true) != nil }) { return centred }
        return columnEdges(between: numbers, words: words) ?? centred
    }

    /// Cột chứa từ. `strict`: cả khung chữ phải nằm trong cột (sai số 0,75 pt), dùng lúc dò mép cột.
    private static func column(of word: Word, edges: [CGFloat], strict: Bool = false) -> Int? {
        let columns = 0..<(edges.count - 1)
        guard let index = columns.first(where: { word.midX >= edges[$0] && word.midX < edges[$0 + 1] }) else { return nil }
        if strict, word.box.minX < edges[index] - 0.75 || word.box.maxX > edges[index + 1] + 0.75 { return nil }
        return index
    }

    private static func isNumber(_ text: String) -> Bool {
        !text.isEmpty && text.unicodeScalars.allSatisfy { ("0"..."9").contains($0) }
    }

    /// Chữ của một ô: các từ theo dòng từ trên xuống, trong dòng từ trái sang.
    private static func text(_ words: [Word]) -> String {
        LandForm.tidy(lines(words).map(\.text).joined(separator: " "))
    }

    /// Bảng đang đọc dở, mang từ trang này sang trang sau (trang sau không lặp lại hàng tiêu đề).
    private struct Table {
        var edges: [CGFloat]
        /// Ô căn giữa theo chiều dọc (bản in qua bộ đọc Word của macOS) hay căn trên (bản Chrome in, bản app dựng).
        var centred: Bool
        /// Mỗi hàng: các từ theo cột.
        var rows: [[[Word]]] = []
        var finished = false
    }

    /// Các thửa trong bảng, theo thứ tự trên đơn. `pages` là các trang có chữ của file, kể cả trang đơn.
    static func parcels(on pages: [PDFPage]) -> [LandParcel] {
        var table: Table?
        for page in pages {
            if table?.finished == true { break }
            let words = words(on: page)
            let numbers = numberRow(words)
            guard numbers != nil || table != nil else { continue }
            let below = numbers.map { row in words.filter { $0.midY < (row.map(\.box.minY).min() ?? 0) - 0.5 } } ?? words
            let third = numbers.map { $0[2].midX } ?? table.map { ($0.edges[2] + $0.edges[3]) / 2 } ?? 0
            let signTop = signTop(lines(below), rightOf: third)
            let data = below.filter { word in signTop.map { word.midY > $0 } ?? true }

            if let numbers {
                // Hàng tiêu đề: các dòng liền trên hàng đánh số, dừng ở khoảng trống ngăn bảng với tên bảng.
                let numberTop = numbers.map(\.box.maxY).max() ?? 0
                var header: [Word] = []
                var ceiling = numberTop
                for line in lines(words.filter { $0.midY > numberTop }).reversed() {
                    let bottom = line.words.map(\.box.minY).min() ?? line.midY
                    if bottom - ceiling > 18 { break }
                    header.append(contentsOf: line.words)
                    ceiling = max(ceiling, line.top)
                }
                let fitted = header + numbers + data
                guard let edges = columnEdges(numbers: numbers, fitting: fitted) else { continue }
                let tops = (0..<8).compactMap { column in
                    header.filter { Self.column(of: $0, edges: edges) == column }.map(\.box.maxY).max()
                }
                // Căn trên: dòng đầu của mọi ô tiêu đề ngang nhau.
                let centred = tops.count >= 2 && (tops.max() ?? 0) - (tops.min() ?? 0) > 4
                table = Table(edges: edges, centred: centred)
            }
            guard var current = table else { continue }
            append(data, to: &current, firstPage: numbers != nil)
            current.finished = signTop != nil
            table = current
        }
        return (table?.rows ?? []).map { cells in
            LandParcel(number: text(cells[1]), sheet: text(cells[2]), address: text(cells[3]), area: text(cells[4]),
                       landUse: LandForm.landCode(text(cells[5])), term: text(cells[6]), origin: text(cells[7]))
        }
    }

    /// Xếp các từ của vùng dữ liệu trên một trang vào hàng và cột.
    private static func append(_ data: [Word], to table: inout Table, firstPage: Bool) {
        let placed = data.compactMap { word in column(of: word, edges: table.edges).map { (word: word, column: $0) } }
        let anchors = placed.filter { $0.column == 0 && isNumber($0.word.text) }.map(\.word).sorted { $0.midY > $1.midY }
        guard !anchors.isEmpty else {
            // Trang chỉ còn phần đuôi của hàng cuối trang trước.
            if !table.rows.isEmpty { for item in placed { table.rows[table.rows.count - 1][item.column].append(item.word) } }
            return
        }
        let bands = table.centred ? centredBands(anchors, words: placed.map(\.word)) : nil
        let base = table.rows.count
        table.rows.append(contentsOf: Array(repeating: Array(repeating: [], count: 8), count: anchors.count))
        for item in placed where !(item.column == 0 && isNumber(item.word.text)) {
            var row: Int?
            if let bands {
                row = (0..<anchors.count).first { item.word.midY <= bands[$0] && item.word.midY > bands[$0 + 1] }
            } else {
                // Căn trên: từ thuộc hàng của số thứ tự gần nhất phía trên (hoặc ngang) nó.
                row = (0..<anchors.count).last { anchors[$0].box.maxY + 1.5 >= item.word.midY }
            }
            if let row {
                table.rows[base + row][item.column].append(item.word)
            } else if !firstPage, base > 0, item.word.midY > anchors[0].midY {
                table.rows[base - 1][item.column].append(item.word)
            }
        }
    }

    /// Ranh giới các hàng khi ô căn giữa: số thứ tự nằm giữa hàng nên ranh dưới = 2 × tâm − ranh trên; còn một ẩn là
    /// ranh trên của hàng đầu, dò trong khoảng sát trên dòng chữ cao nhất sao cho không từ nào bị ranh giới cắt ngang.
    private static func centredBands(_ anchors: [Word], words: [Word]) -> [CGFloat]? {
        guard let highest = words.map(\.box.maxY).max() else { return nil }
        func bands(from top: CGFloat) -> [CGFloat]? {
            var bands = [top]
            for anchor in anchors {
                guard let last = bands.last, last - anchor.midY >= 2 else { return nil }
                bands.append(2 * anchor.midY - last)
            }
            return bands
        }
        let tops = (0...56).map { highest - 1 + CGFloat($0) * 0.25 }
        return bestFit(tops) { top in
            bands(from: top).map { bands in
                words.filter { word in
                    (0..<anchors.count).contains { word.box.maxY <= bands[$0] + 1 && word.box.minY >= bands[$0 + 1] - 1 }
                }.count
            }
        }.flatMap(bands(from:))
    }
}
