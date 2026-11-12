import Foundation
import SmartDocCore

/// Từ khóa tìm hồ sơ, cùng cách so với ô tìm của bản Mac (`DocumentSearchQuery`): không phân biệt hoa thường, dấu,
/// khoảng trắng và dấu ngăn, nên `ab123456`, `AB 123456-GCN.pdf` và `AB 123456 - GCN` cùng ra một hồ sơ. Tên người trên
/// giấy tờ khớp theo đầu chữ (`PersonNameKey`): `vu tri hoi`, `Hội` tìm được hồ sơ của Vũ Trí Hội.
struct CaseSearchQuery {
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

    func rank(key: String) -> Int? {
        guard terms.allSatisfy(key.contains) else { return nil }
        if key.hasPrefix(joined) { return 0 }
        return key.contains(joined) ? 1 : 2
    }

    func rank(keys: [String]) -> Int? {
        keys.compactMap(rank(key:)).min()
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

    /// Tên người khớp từ khóa lên trước, để dòng hẹp cắt bớt tên khác chứ không cắt mất tên đang tìm.
    func ordered(_ names: [PersonNameKey]) -> [String] {
        let found = names.filter { name in terms.contains(where: name.matches(term:)) }
        return (found + names.filter { !found.contains($0) }).map(\.name)
    }

    /// Cùng cách chuẩn hóa với tên người (`SearchText.fold`).
    static func key(_ text: String) -> String { SearchText.fold(text) }
}

/// Một lô trong bảng tìm.
struct CaseSearchLot {
    let batchID: UUID
    let name: String
    let isFormLot: Bool
    /// Theo thứ tự hồ sơ trong lô.
    let entries: [CaseSearchEntry]
}

/// Một hồ sơ trong bảng tìm: tên đã chuẩn hóa sẵn, để mỗi lần gõ chỉ còn việc so.
struct CaseSearchEntry {
    let record: CaseRecord
    /// Seri và tên file khi xuất, đã chuẩn hóa.
    let keys: [String]
    /// Tên người đọc được trên giấy tờ của hồ sơ (và họ tên đã gõ trên đơn).
    let persons: [PersonNameKey]

    /// Tên để so: tên file khi xuất của từng loại giấy có trang (`AB 123456-GCN.pdf`, có cả seri); seri gợi ý khi chưa
    /// chốt; tên của đơn. "Chờ GCN", "Chưa có tên" không phải tên nên không đem so.
    static func keys(of record: CaseRecord) -> [String] {
        var names: [String] = []
        if record.isForm {
            names.append(record.displayName)
        } else if let serial = record.serial, record.serialStatus.isNamed {
            names = DocumentKind.allCases.filter { !record.pages($0).isEmpty }.map { Naming.fileName(serial: serial, kind: $0) }
            if names.isEmpty { names.append(serial.description) }
        } else if let suggestion = record.suggestion {
            names.append(suggestion.description)
        }
        return names.map(CaseSearchQuery.key)
    }
}

/// Một hồ sơ tìm được trong khu Quét.
struct CaseSearchHit: Identifiable, Hashable {
    let batchID: UUID
    let caseID: UUID
    let lotName: String
    /// Tên người trên giấy tờ, tên khớp từ khóa lên trước.
    let names: [String]

    var id: UUID { caseID }
}

/// Hồ sơ nhận GT dùng lại.
struct GTReuseTarget: Identifiable, Hashable {
    let batchID: UUID
    let caseID: UUID

    var id: UUID { caseID }
}

/// Hồ sơ có GT dùng lại được.
struct GTReuseSource: Identifiable, Hashable {
    let batchID: UUID
    let caseID: UUID
    let name: String
    /// Tên lô; nil khi nguồn cùng lô với hồ sơ nhận.
    let otherLot: String?
    /// GT lúc liệt kê: `copyGT` từ chối nếu nguồn đã đổi (chụp lại, xoay, xóa trang) trước khi chép.
    let pages: [PageRecord]
    /// Tên người trên giấy tờ của nguồn, tên khớp từ khóa lên trước.
    let names: [String]

    var id: UUID { caseID }

    /// "Lô này · 2 trang GT" hay "Lô 12.11.26 · 2 trang GT".
    var detail: String {
        "\(otherLot.map { "Lô \($0)" } ?? "Lô này") · \(pages.count) trang GT"
    }

    /// Dòng phụ ngắn trong menu (một dòng): tên người, lô khi khác lô; không có gì thì số trang.
    var menuDetail: String {
        let parts = [names.first, otherLot.map { "Lô \($0)" }].compactMap { $0 }
        return parts.isEmpty ? "\(pages.count) trang GT" : parts.joined(separator: " · ")
    }
}

extension PhoneModel {
    // MARK: Tìm hồ sơ

    /// Hồ sơ của mọi lô quét khớp seri, tên file hay tên người. Không có hồ sơ đơn: hai khu tách nhau như bản Mac.
    /// Hạng khớp tốt hơn lên trước; cùng hạng thì lô mới trước, trong lô theo thứ tự tự nhiên của tên (`2` trước `10`).
    func searchCases(_ text: String, names: PhoneHolderNames) -> [CaseSearchHit] {
        guard let query = CaseSearchQuery(text) else { return [] }
        var ranked = [[CaseSearchHit]](repeating: [], count: CaseSearchQuery.rankCount)
        for lot in names.searchLots(batches) where !lot.isFormLot {
            var found: [(hit: CaseSearchHit, rank: Int, name: String)] = []
            for entry in lot.entries {
                guard let rank = query.rank(keys: entry.keys, persons: entry.persons) else { continue }
                let hit = CaseSearchHit(batchID: lot.batchID, caseID: entry.record.id, lotName: lot.name,
                                        names: query.ordered(entry.persons))
                found.append((hit, rank, entry.record.displayName))
            }
            found.sort { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
            for item in found { ranked[item.rank].append(item.hit) }
        }
        return ranked.flatMap { $0 }
    }

    // MARK: Dùng lại GT

    /// Hồ sơ có GT dùng lại được cho `target`, theo thứ tự như bản Mac: lô của hồ sơ nhận trước, rồi các lô khác (mới
    /// trước); trong một lô, hồ sơ mới trước. Có từ khóa thì lọc theo seri, tên người, tên lô; seri gõ đúng lên đầu.
    func gtSources(for target: GTReuseTarget, matching text: String = "", limit: Int = .max,
                   names: PhoneHolderNames) -> [GTReuseSource] {
        let lots = names.searchLots(batches)
        let ordered = lots.filter { $0.batchID == target.batchID } + lots.filter { $0.batchID != target.batchID }
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let query = CaseSearchQuery(trimmed)
        if !trimmed.isEmpty, query == nil { return [] }
        let exact = Serial(trimmed)
        var ranked = [[GTReuseSource]](repeating: [], count: CaseSearchQuery.rankCount + 1)
        var count = 0
        for lot in ordered {
            let lotRank = query.flatMap { $0.rank(key: CaseSearchQuery.key(lot.name)) }
            for entry in lot.entries.reversed() where entry.record.id != target.caseID && !entry.record.gtPages.isEmpty {
                let rank: Int
                if let query {
                    if let exact, entry.record.serialStatus.isNamed, entry.record.serial == exact {
                        rank = 0
                    } else if let found = [query.rank(keys: entry.keys, persons: entry.persons), lotRank].compactMap({ $0 }).min() {
                        rank = found + 1
                    } else { continue }
                } else {
                    rank = 0
                }
                ranked[rank].append(GTReuseSource(batchID: lot.batchID, caseID: entry.record.id, name: entry.record.displayName,
                                                  otherLot: lot.batchID == target.batchID ? nil : lot.name,
                                                  pages: entry.record.gtPages,
                                                  names: query?.ordered(entry.persons) ?? entry.persons.map(\.name)))
                count += 1
                // Không từ khóa thì đã đúng thứ tự, dừng sớm được; có từ khóa thì phải xét hết để xếp hạng.
                if query == nil, count >= limit { return ranked.flatMap { $0 } }
            }
        }
        return Array(ranked.flatMap { $0 }.prefix(limit))
    }

    /// Có ít nhất một hồ sơ khác có GT. Dừng ở hồ sơ đầu tiên tìm thấy.
    func hasGTSource(for target: GTReuseTarget) -> Bool {
        batches.contains { batch in batch.cases.contains { $0.id != target.caseID && !$0.gtPages.isEmpty } }
    }

    /// Chép GT của hồ sơ khác (một người có nhiều GCN). Mỗi trang thành file riêng của hồ sơ nhận, nên hồ sơ gốc có xóa
    /// hay chụp lại cũng không ảnh hưởng. Lõi từ chối khi hồ sơ nhận đã có GT hay nguồn vừa đổi.
    func reuseGT(from source: GTReuseSource, to target: GTReuseTarget) {
        Task {
            do {
                let updated = try await store.copyGT(fromBatch: source.batchID, fromCase: source.caseID,
                                                     toBatch: target.batchID, toCase: target.caseID, expectedPages: source.pages)
                replace(updated)
                say("Đã dùng GT của \(source.name). Hãy kiểm tra đúng người.", tone: .done)
            } catch SmartDocError.gtSourceChanged {
                // Danh sách đang hiện đã cũ: làm mới lô nguồn để chọn lại được ngay.
                if let fresh = try? await store.batch(source.batchID) { replace(fresh) }
                show(SmartDocError.gtSourceChanged)
            } catch {
                show(error)
            }
        }
    }

    /// Bỏ toàn bộ GT của hồ sơ, ví dụ khi dùng lại nhầm. GT của hồ sơ nguồn giữ nguyên. `thenScan`: mở camera chụp GT
    /// riêng cho hồ sơ ngay sau đó (GT dùng lại không nhận thêm ảnh chụp).
    func clearGT(batchID: UUID, caseID: UUID, thenScan: Bool = false) {
        Task {
            do {
                replace(try await store.clearGT(batchID: batchID, caseID: caseID))
                if thenScan { continueScanning(batchID: batchID, caseID: caseID, kind: .gt) }
            } catch {
                show(error)
            }
        }
    }

    /// Tên hồ sơ mà GT đang được dùng lại từ đó; nil khi không tìm thấy (hồ sơ gốc đã xóa).
    func gtOriginName(of record: CaseRecord) -> String? {
        guard let origin = record.gtCopiedFrom else { return nil }
        for batch in batches {
            if let source = batch.cases.first(where: { $0.id == origin }) { return source.displayName }
        }
        return nil
    }

    // MARK: Xóa nhiều

    /// Xóa các hồ sơ đã chọn của một lô trong một lần ghi.
    func deleteCases(batchID: UUID, caseIDs: Set<UUID>) {
        guard !caseIDs.isEmpty else { return }
        Task {
            do { replace(try await store.deleteCases(batchID: batchID, caseIDs: caseIDs)) } catch { show(error) }
        }
    }

    func deleteLots(_ ids: Set<UUID>) {
        for id in ids { deleteLot(id) }
    }
}
