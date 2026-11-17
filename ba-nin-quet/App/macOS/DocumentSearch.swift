import Foundation
import SmartDocCore

/// Một PDF tìm được theo tên file.
struct DocumentSearchResult: Identifiable, Hashable {
    /// Nơi chứa file, dùng cho `AppModel.selection`.
    let source: SidebarItem
    let sourceName: String
    /// Tên đúng như đang lưu, phân biệt được các file trùng loại trong một hồ sơ.
    /// Lô đang làm chưa có PDF: đây là tên `BatchExporter` sẽ đặt; hồ sơ chưa chốt tên thì là tên trong danh sách kèm loại.
    let filename: String
    /// Hồ sơ trong lô đang làm, dùng cho `selectedCase`.
    let caseID: UUID?
    /// Lô đã mở và dữ liệu đã nhập, dùng cho `selectedReportCase`.
    let reportID: String?
    /// Nil với PDF rời.
    let kind: DocumentKind?
    /// Tên người đọc được trên giấy tờ của cả hồ sơ, hiện cạnh tên file.
    var names: [String] = []
    /// Giấy tờ của một hồ sơ đơn: ô GCN của nó là tờ đơn.
    var isForm = false

    /// Đổi tên lô chỉ làm đổi nhãn hiển thị. Giữ nguyên danh tính file và vùng chọn.
    struct ID: Hashable {
        let source: SidebarItem
        let filename: String
        let caseID: UUID?
        let reportID: String?
        let kind: DocumentKind?
    }

    var id: ID { ID(source: source, filename: filename, caseID: caseID, reportID: reportID, kind: kind) }
}

/// Không phân biệt hoa thường, dấu, khoảng trắng và dấu ngăn: `ab123456`, `AB 123456-GCN.pdf`
/// và `AB 123456 - GCN` tìm được cùng một file, `dat` tìm được `đất`. Tên người trên giấy tờ khớp theo đầu chữ
/// (`PersonNameKey`): `vu tri hoi`, `Hội` tìm được hồ sơ của Vũ Trí Hội.
struct DocumentSearchQuery {
    /// 0: khớp liền từ đầu tên. 1: khớp liền ở giữa tên. 2: đủ các từ, không liền nhau.
    /// `B 123456` vì vậy đứng trước `AB 123456` và `BC 123456`: tiền tố lệch một chữ là hồ sơ khác.
    static let rankCount = 3

    private let terms: [String]
    private let joined: String

    /// Nil nếu không có chữ hay số nào để tìm.
    init?(_ text: String) {
        terms = text.split(whereSeparator: \.isWhitespace).map { Self.key(String($0)) }.filter { !$0.isEmpty }
        guard !terms.isEmpty else { return nil }
        joined = terms.joined()
    }

    func rank(keys: [String]) -> Int? {
        keys.compactMap(rank(key:)).min()
    }

    func rank(key: String) -> Int? {
        guard terms.allSatisfy(key.contains) else { return nil }
        if key.hasPrefix(joined) { return 0 }
        return key.contains(joined) ? 1 : 2
    }

    /// Hạng tốt nhất giữa tên file và tên người của hồ sơ. Một phần khớp tên file, phần còn lại khớp tên người
    /// (`hội gt`: GT của hồ sơ có người tên Hội) là hạng cuối.
    func rank(keys: [String], persons: [PersonNameKey]) -> Int? {
        if let best = ([rank(keys: keys)] + persons.map { $0.rank(terms: terms) }).compactMap({ $0 }).min() { return best }
        guard !persons.isEmpty, terms.allSatisfy({ term in
            keys.contains { $0.contains(term) } || persons.contains { $0.matches(term: term) }
        }) else { return nil }
        return 2
    }

    /// Tên người khớp từ khóa lên trước, để hàng hẹp cắt bớt tên khác chứ không cắt mất tên đang tìm.
    func ordered(_ names: [String]) -> [String] {
        let found = names.filter { name in
            let key = PersonNameKey(name)
            return terms.contains(where: key.matches(term:))
        }
        return found + names.filter { !found.contains($0) }
    }

    /// Thứ tự tự nhiên của tên file: `2` đứng trước `10`.
    static func isOrdered(_ first: String, _ second: String) -> Bool {
        first.localizedStandardCompare(second) == .orderedAscending
    }

    /// Cùng cách chuẩn hóa với tên người (`SearchText.fold`).
    static func key(_ text: String) -> String { SearchText.fold(text) }
}

private struct SearchableFile {
    let result: DocumentSearchResult
    /// Tên dùng để so khớp.
    let names: [String]
    /// Tên người trên giấy tờ của hồ sơ chứa file.
    var persons: [PersonNameKey] = []
}

/// Một lô đã nhập với tên đã chuẩn hóa, để mỗi lần gõ không phải làm lại việc này.
struct ImportedSearchLot: Sendable {
    struct Entry: Sendable {
        let filename: String
        /// Khóa của tên trong thư viện, và của tên gốc nếu khác.
        let keys: [String]
        /// Gom hồ sơ giống `BatchValidator.validate`.
        let reportID: String
        let kind: DocumentKind?
        /// Khóa tên người đã đọc trên file này (`HolderNameIndex.key(sha256:)`).
        let nameKey: String

        init(_ file: ImportedFile) {
            let parsed = Naming.parse(fileName: file.name)
            let key = DocumentSearchQuery.key(file.name)
            let alias = file.originalName == file.name ? key : DocumentSearchQuery.key(file.originalName)
            filename = file.name
            keys = alias == key ? [key] : [key, alias]
            reportID = parsed.map { $0.serial?.compact ?? $0.rawKey } ?? OpenedLot.looseID(file.name)
            kind = parsed?.kind
            nameKey = HolderNameIndex.key(sha256: file.sha256)
        }
    }

    /// Chính danh sách đã dùng để dựng: khác danh sách hiện tại nghĩa là bản này đã cũ.
    let files: [ImportedFile]
    private let entries: [Entry]
    private let isSorted: Bool

    /// Xếp cả lô tốn thời gian nên chỉ làm ngoài luồng chính. Không xếp thì `matches` xếp phần tìm được.
    init(files: [ImportedFile], sorted: Bool) {
        let entries = files.map(Entry.init)
        self.files = files
        self.entries = sorted ? entries.sorted { DocumentSearchQuery.isOrdered($0.filename, $1.filename) } : entries
        isSorted = sorted
    }

    /// Cùng nội dung, chỉ đổi sang mảng `files` mới để lần so sau khỏi phải so từng file.
    init(files: [ImportedFile], reusing other: ImportedSearchLot) {
        self.files = files
        entries = other.entries
        isSorted = other.isSorted
    }

    /// `persons` trả tên người đã đọc trên một file theo khóa nội dung của nó. Tên thuộc cả hồ sơ: GCN tìm được theo tên
    /// đọc trên GT và ngược lại.
    func matches(_ query: DocumentSearchQuery, in lot: ImportedLot,
                 persons: (String) -> [PersonNameKey] = { _ in [] }) -> [(result: DocumentSearchResult, rank: Int)] {
        var people: [String: [PersonNameKey]] = [:]
        for entry in entries {
            let found = persons(entry.nameKey)
            if !found.isEmpty { people[entry.reportID] = PersonNameKey.merged([people[entry.reportID] ?? [], found]) }
        }
        let found = entries.compactMap { entry in
            let names = people[entry.reportID] ?? []
            return query.rank(keys: entry.keys, persons: names).map { rank in
                (result: DocumentSearchResult(source: .imported(lot.id), sourceName: lot.name, filename: entry.filename,
                                              caseID: nil, reportID: entry.reportID, kind: entry.kind, names: names.map(\.name)), rank: rank)
            }
        }
        return isSorted ? found : found.sorted { DocumentSearchQuery.isOrdered($0.result.filename, $1.result.filename) }
    }
}

/// Tên đã chuẩn hóa của dữ liệu đã nhập, giữ trong bộ nhớ. Kho lớn dựng mất vài trăm ms nên làm ngoài luồng chính,
/// xong lô nào thì lần tìm sau dùng được lô đó ngay. `ready` tự so với danh sách hiện tại, nên không trả bản cũ.
final class ImportedSearchIndex: @unchecked Sendable {
    private let lock = NSLock()
    private var lots: [UUID: ImportedSearchLot] = [:]
    /// Lượt dựng đã bị thay không được ghi đè kết quả của lượt mới.
    private var generation = 0
    private var task: Task<Void, Never>?

    func update(to current: [ImportedLot]) {
        task?.cancel()
        let kept = Set(current.map(\.id))
        let round = lock.withLock {
            generation += 1
            lots = lots.filter { kept.contains($0.key) }
            return generation
        }
        task = Task.detached(priority: .utility) { [weak self] in
            for lot in current {
                guard !Task.isCancelled, let self else { return }
                self.refresh(lot, round: round)
            }
        }
    }

    func ready(_ lot: ImportedLot) -> ImportedSearchLot? {
        let stored = lock.withLock { lots[lot.id] }
        return stored?.files == lot.files ? stored : nil
    }

    /// Lô không đổi thì giữ phần đã dựng, nên tải lại thư viện chỉ tốn công cho lô mới.
    private func refresh(_ lot: ImportedLot, round: Int) {
        let stored = lock.withLock { lots[lot.id] }
        let next = stored.flatMap { $0.files == lot.files ? ImportedSearchLot(files: lot.files, reusing: $0) : nil }
            ?? ImportedSearchLot(files: lot.files, sorted: true)
        lock.withLock { if round == generation { lots[lot.id] = next } }
    }
}

extension CaseReport {
    /// Mọi PDF của hồ sơ, kể cả file trùng loại và file đọc không được.
    var fileNames: [String] {
        var names = [gcn, gt].compactMap { $0?.url.lastPathComponent } + duplicateFiles
        for case .unreadable(let name) in issues { names.append(name) }
        return names
    }
}

extension AppModel {
    /// Tìm PDF theo tên file hoặc tên người trên giấy tờ trong mọi lô của khu đang làm, theo thứ tự của thanh bên. Hai khu
    /// tách hẳn nhau: tìm ở khu quét không ra đơn và ngược lại, để bấm một kết quả không bất ngờ đổi cả cửa sổ sang khu kia.
    /// Chỉ đọc dữ liệu đã có trong bộ nhớ; tên người là phần đã đọc xong (`HolderNameCatalog`).
    func documentSearchResults(for query: String) -> [DocumentSearchResult] {
        guard let query = DocumentSearchQuery(query) else { return [] }
        let files = Dictionary(grouping: workingFiles + openedFiles) { $0.result.source }
        let imported = Dictionary(importedLots.map { ($0.id, $0) }) { first, _ in first }
        var ranked = [[DocumentSearchResult]](repeating: [], count: DocumentSearchQuery.rankCount)
        for source in dayGroups.flatMap(\.sources) {
            let matches: [(result: DocumentSearchResult, rank: Int)]
            if case .imported(let id) = source.id, let lot = imported[id] {
                // Chưa dựng xong thì đọc từ danh sách hiện tại: chậm hơn nhưng luôn đúng.
                let names = importedSearchIndex.ready(lot) ?? ImportedSearchLot(files: lot.files, sorted: false)
                matches = names.matches(query, in: lot, persons: holderNames.persons(key:))
            } else {
                matches = (files[source.id] ?? [])
                    .compactMap { file in
                        query.rank(keys: file.names.map(DocumentSearchQuery.key), persons: file.persons).map { (result: file.result, rank: $0) }
                    }
                    .sorted { DocumentSearchQuery.isOrdered($0.result.filename, $1.result.filename) }
            }
            for match in matches { ranked[match.rank].append(match.result) }
        }
        return ranked.flatMap { $0 }.map { hit in
            guard hit.names.count > 1 else { return hit }
            var hit = hit
            hit.names = query.ordered(hit.names)
            return hit
        }
    }

    /// Giấy tờ của một hồ sơ đơn: tìm theo hai tên file khi xuất (có mã của đơn trong đó), theo họ tên và số giấy tờ đã gõ.
    /// Đơn chưa đủ mã chưa có tên file nhưng vẫn phải tìm được theo tên người (đơn đang gõ dở), nên hiện bằng tên trong
    /// danh sách; tên ấy không dùng để so khớp, kẻo chữ "Đơn" làm mọi đơn dở khớp với mọi từ khóa có "do". Đơn chưa có
    /// mã, chưa có tên người và số giấy tờ thì không có gì để so, nên không bao giờ hiện trong kết quả.
    private func formFiles(of record: CaseRecord, form: LandFormRecord, in batch: Batch) -> [SearchableFile] {
        let persons = holderNames.persons(for: record)
        let number = LandForm.tidy(form.form.idNumber)
        return DocumentKind.allCases.filter(record.hasDocument).map { kind in
            let exported = record.exportFileName(kind)
            let filename = exported ?? (kind == .gcn ? form.title : "\(form.title) - GT")
            var result = DocumentSearchResult(source: .batch(batch.id), sourceName: batch.name, filename: filename,
                                              caseID: record.id, reportID: nil, kind: kind, names: persons.map(\.name))
            result.isForm = true
            return SearchableFile(result: result, names: [exported, number.isEmpty ? nil : number].compactMap { $0 }, persons: persons)
        }
    }

    /// Hồ sơ đã chốt tên mang tên file `BatchExporter` sẽ đặt. Hồ sơ chưa chốt tên chưa có file nào, nhưng vẫn tìm được như
    /// bản iPhone (`CaseSearchEntry`): theo số gợi ý khi đang chờ xác nhận, và theo tên người trên giấy tờ. Hàng của nó
    /// mang tên như trong danh sách (`S 086190? · GCN`, `Chưa có tên · GT`), nên bản chụp lặp bị hạ xuống gợi ý vẫn hiện
    /// cạnh bản đã có tên khi tìm số seri.
    private var workingFiles: [SearchableFile] {
        batches.flatMap { batch in
            batch.cases.flatMap { record -> [SearchableFile] in
                if let form = record.form { return formFiles(of: record, form: form, in: batch) }
                let persons = holderNames.persons(for: record)
                let named = record.serialStatus.isNamed ? record.serial : nil
                let number = named ?? (record.serialStatus == .suggested ? record.suggestion : nil)
                return DocumentKind.allCases.filter { !record.pages($0).isEmpty }.map { kind in
                    let filename = named.map { Naming.fileName(serial: $0, kind: kind) } ?? "\(record.displayName) · \(kind.rawValue)"
                    return SearchableFile(result: DocumentSearchResult(source: .batch(batch.id), sourceName: batch.name, filename: filename,
                                                                       caseID: record.id, reportID: nil, kind: kind,
                                                                       names: persons.map(\.name)),
                                          names: number.map { [Naming.fileName(serial: $0, kind: kind)] } ?? [], persons: persons)
                }
            }
        }
    }

    private var openedFiles: [SearchableFile] {
        lots.flatMap { lot -> [SearchableFile] in
            func file(_ name: String, reportID: String, kind: DocumentKind?, persons: [PersonNameKey]) -> SearchableFile {
                SearchableFile(result: DocumentSearchResult(source: .report(lot.folder), sourceName: lot.name, filename: name,
                                                            caseID: nil, reportID: reportID, kind: kind, names: persons.map(\.name)),
                               names: [name], persons: persons)
            }
            return lot.report.cases.flatMap { item in
                let people = persons(in: lot, files: item.fileNames)
                return item.fileNames.map { file($0, reportID: item.id, kind: Naming.parse(fileName: $0)?.kind, persons: people) }
            } + lot.report.otherFiles.map { file($0, reportID: OpenedLot.looseID($0), kind: nil, persons: persons(in: lot, files: [$0])) }
        }
    }

    /// Tên người của một hồ sơ trong lô đã mở: gộp tên đọc được trên từng file của nó.
    private func persons(in lot: OpenedLot, files: [String]) -> [PersonNameKey] {
        PersonNameKey.merged(files.map { holderNames.persons(openedFile: lot.folder.appendingPathComponent($0)) })
    }
}
