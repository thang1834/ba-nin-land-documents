import Foundation

/// Hồ sơ quét cùng số seri trong một lô: chặn xuất và tải Drive (`BatchExporter.check`) vì hai file PDF sẽ cùng tên.
/// Thường là một GCN chụp hai lần (hai máy cùng chụp, hay chụp lại quên xóa bản cũ); đôi khi là bộ đọc đọc nhầm seri của
/// một GCN khác. App đặt hai bìa cạnh nhau và chọn sẵn bản nên giữ (`keeper`); đọc nhầm thì người dùng sửa seri.
///
/// Bản chụp sau của một GCN thường không mang tên: đọc ra số đã có trong lô thì kho hạ nó xuống gợi ý chờ xác nhận
/// (`BatchStore.applyReading`). Nên số gợi ý cũng được so (`serial(of:)`), không thì nhóm chỉ còn một bản và người dùng
/// chỉ thấy "Chưa chắc chắn", bấm Xác nhận thì bị từ chối vì trùng mà không biết trùng với hồ sơ nào.
public enum SerialDuplicates {
    /// Số đem so trùng: seri của hồ sơ, hoặc số gợi ý khi hồ sơ còn chờ xác nhận tên. Nil khi chưa có số nào.
    public static func serial(of record: CaseRecord) -> Serial? {
        record.serial ?? (record.serialStatus == .suggested ? record.suggestion : nil)
    }

    /// Các nhóm hồ sơ cùng seri (mỗi nhóm từ hai hồ sơ), theo thứ tự lô của hồ sơ đầu nhóm; trong nhóm theo thứ tự lô.
    public static func groups(in batch: Batch) -> [[CaseRecord]] {
        guard !batch.isLandForm else { return [] }
        var order: [Serial] = []
        var members: [Serial: [CaseRecord]] = [:]
        for record in batch.cases {
            guard let serial = serial(of: record) else { continue }
            if members[serial] == nil { order.append(serial) }
            members[serial, default: []].append(record)
        }
        return order.compactMap { members[$0] }.filter { $0.count > 1 }
    }

    /// Nhóm có `caseID` (gồm cả nó); nil khi hồ sơ không trùng seri với hồ sơ nào trong lô.
    public static func group(of caseID: UUID, in batch: Batch) -> [CaseRecord]? {
        groups(in: batch).first { group in group.contains { $0.id == caseID } }
    }

    /// Bản nên giữ của một nhóm: có GT chụp thật hơn GT dùng lại của hồ sơ khác, nhiều trang GT hơn, tên đã xác nhận hơn
    /// tên tự đọc, tên tự đọc hơn số gợi ý chưa xác nhận, GCN đủ hai trang, rồi bản chụp trước. Nhóm rỗng thì nil.
    public static func keeper(of group: [CaseRecord]) -> CaseRecord? {
        group.enumerated().min { a, b in
            let x = rank(a.element), y = rank(b.element)
            return x != y ? x.lexicographicallyPrecedes(y) : a.offset < b.offset
        }?.element
    }

    /// Số nhỏ hơn là nên giữ hơn.
    private static func rank(_ record: CaseRecord) -> [Double] {
        let ownGT = !record.gtPages.isEmpty && record.gtCopiedFrom == nil
        return [
            ownGT ? 0 : 1,
            -Double(record.gtPages.count),
            record.serialStatus == .confirmed ? 0 : record.serialStatus == .auto ? 1 : 2,
            record.gcnPages.count == 2 ? 0 : 1,
            record.createdAt.timeIntervalSinceReferenceDate,
        ]
    }
}
