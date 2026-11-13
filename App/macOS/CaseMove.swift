import AppKit
import SmartDocCore
import SwiftUI

// Chuyển hồ sơ sang lô khác: đơn làm nhầm vào lô hôm qua (đang đứng ở lô cũ lúc bấm Đơn mới), hồ sơ quét vào nhầm ngày.
// Lệnh ở menu chuột phải của danh sách; kho làm phần chép file và ghi hai lô (`BatchStore.moveCases`).

extension AppModel {
    /// Phím Làm rõ trang: ⌘E ở khu quét; ở khu Đăng ký ⌘E là Sửa đơn nên Làm rõ trang là ⌥⌘E.
    static func enhanceShortcutModifiers(landForm: Bool) -> EventModifiers { landForm ? [.command, .option] : .command }
    static func enhanceShortcutName(landForm: Bool) -> String { landForm ? "⌥⌘E" : "⌘E" }

    /// Số lô đích hiện trong menu: các lô gần nhất cùng loại.
    static let moveTargetLimit = 10

    /// Lô nhận được các hồ sơ đang chọn: cùng loại (lô đơn với lô đơn, lô quét với lô quét), mới nhất trước, trừ lô đang
    /// chứa tất cả chúng. Rỗng khi vùng chọn không có hồ sơ đang làm hay trải hai loại lô.
    func moveTargets(for rows: Set<DocumentRow>) -> [Batch] {
        let groups = workingRecords(in: rows)
        guard let kind = groups.first?.batch.kind, groups.allSatisfy({ $0.batch.kind == kind }) else { return [] }
        let only = groups.count == 1 ? groups[0].batch.id : nil
        return Array(batches.filter { $0.kind == kind && $0.id != only }
            .sorted { $0.createdAt > $1.createdAt }
            .prefix(Self.moveTargetLimit))
    }

    /// Chuyển các hồ sơ đang làm trong vùng chọn sang lô `targetID`, mỗi lô nguồn một lần ghi. Đơn đang sửa được lưu và
    /// khóa như bấm Lưu, nháp được ghi rồi bỏ (nháp gắn với lô cũ). Xong thì mở lô đích; chuyển một hồ sơ thì chọn luôn nó.
    func move(rows: Set<DocumentRow>, to targetID: UUID) {
        let groups = workingRecords(in: rows).filter { $0.batch.id != targetID }
        guard !groups.isEmpty, !blocksCaseDeletion, let target = batches.first(where: { $0.id == targetID }) else { return }
        Task {
            let ids = groups.flatMap(\.records).map(\.id)
            let lock = LandFormEditLock.shared
            for id in ids where lock.isEditing(id) { await lock.save(id) }
            await LandFormDrafts.flush()
            var moved: [CaseRecord] = []
            do {
                for group in groups {
                    let chosen = Set(group.records.map(\.id))
                    let (source, updated) = try await store.moveCases(fromBatch: group.batch.id, caseIDs: chosen, toBatch: targetID)
                    replace(source)
                    replace(updated)
                    for id in chosen { LandFormDrafts.shared.discard(id) }
                    moved += group.records
                    switch step {
                    case .gt(let b, let c), .gcn(let b, let c), .recapture(let b, let c, _, _):
                        if b == group.batch.id, chosen.contains(c) { step = .idle }
                    case .idle: break
                    }
                }
            } catch { show(error) }
            guard !moved.isEmpty else { return }
            if isSearching { searchText = "" }
            selection = .batch(targetID)
            if moved.count == 1 { selectedCase = moved[0].id }
            let what = moved.allSatisfy(\.isForm) ? "đơn" : "hồ sơ"
            say(moved.count == 1 ? "Đã chuyển \(what) \(moved[0].displayName) sang lô \(target.name)."
                : "Đã chuyển \(moved.count) \(what) sang lô \(target.name).")
        }
    }
}

/// Mục "Chuyển sang lô" trong menu chuột phải của danh sách: các lô gần nhất cùng loại, kèm số hồ sơ để phân biệt hai lô
/// cùng ngày.
@MainActor @ViewBuilder
func caseMoveMenu(model: AppModel, rows: Set<DocumentRow>) -> some View {
    let records = model.workingRecords(in: rows).flatMap(\.records)
    let targets = model.moveTargets(for: rows)
    if !records.isEmpty, !targets.isEmpty {
        let what = records.allSatisfy(\.isForm) ? "đơn" : "hồ sơ"
        Menu(records.count == 1 ? "Chuyển \(what) sang lô" : "Chuyển \(records.count) \(what) sang lô") {
            ForEach(targets) { lot in
                Button("\(lot.name) · \(lot.cases.count) \(lot.isLandForm ? "đơn" : "hồ sơ")") { model.move(rows: rows, to: lot.id) }
            }
        }
        .disabled(model.blocksCaseDeletion)
    }
}
