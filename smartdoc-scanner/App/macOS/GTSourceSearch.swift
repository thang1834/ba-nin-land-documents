import Foundation
import SmartDocCore

extension GTSource {
    /// Cùng thứ tự cho nút chép nhanh và cửa sổ tìm. Trả false để dừng ngay khi đủ nguồn.
    static func visit(in batches: [Batch], for target: GTCaseID, _ visit: (GTSource, Serial?) throws -> Bool) rethrows {
        guard let own = batches.first(where: { $0.id == target.batchID }) else { return }
        for batch in [own] + batches.filter({ $0.id != own.id }) {
            for record in batch.cases.reversed() where record.id != target.caseID && !record.gtPages.isEmpty {
                let source = GTSource(batchID: batch.id, caseID: record.id, name: record.displayName,
                                      pageCount: record.gtPages.count, otherBatch: batch.id == own.id ? nil : batch.name,
                                      pages: record.gtPages)
                if try !visit(source, record.serialStatus.isNamed ? record.serial : nil) { return }
            }
        }
    }
}

/// Thuộc riêng một cửa sổ tìm. Chuẩn hóa tên một lần khi lô thay đổi, lọc ngoài luồng giao diện.
actor GTSourceSearch {
    struct Request: Equatable {
        let batches: [Batch]
        let target: GTCaseID
        let text: String
    }

    private struct Entry {
        let source: GTSource
        let serial: Serial?
        let nameKey: String
    }

    private var batches: [Batch] = []
    private var target: GTCaseID?
    private var entries: [Entry] = []
    /// Tên lô và ngày đang hiện trên hàng, để tìm được đúng chữ người dùng thấy.
    private var lotKeys: [UUID: [String]] = [:]

    func results(for request: Request) throws -> [GTSource] {
        try Task.checkCancellation()
        if batches != request.batches || target != request.target {
            var updated: [Entry] = []
            try GTSource.visit(in: request.batches, for: request.target) { source, serial in
                try Task.checkCancellation()
                let name = serial.map { Naming.fileName(serial: $0, kind: .gt) } ?? source.name
                updated.append(Entry(source: source, serial: serial, nameKey: DocumentSearchQuery.key(name)))
                return true
            }
            entries = updated
            lotKeys = Dictionary(uniqueKeysWithValues: request.batches.map { batch in
                (batch.id, [batch.name, DayGroup.label(for: batch.name)].map(DocumentSearchQuery.key))
            })
            batches = request.batches
            target = request.target
        }
        let text = request.text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return entries.map(\.source) }
        guard let query = DocumentSearchQuery(text) else { return [] }
        let exact = Serial(text)
        let lotRanks = lotKeys.compactMapValues { query.rank(keys: $0) }
        var ranked = [[GTSource]](repeating: [], count: DocumentSearchQuery.rankCount + 1)
        for entry in entries {
            try Task.checkCancellation()
            if let exact, entry.serial == exact {
                ranked[0].append(entry.source)
            } else {
                let rank = min(query.rank(key: entry.nameKey) ?? .max, lotRanks[entry.source.batchID] ?? .max)
                if rank != .max { ranked[rank + 1].append(entry.source) }
            }
        }
        return ranked.flatMap { $0 }
    }
}
