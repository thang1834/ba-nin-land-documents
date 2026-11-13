import Foundation
import SmartDocCore

extension PhoneModel {
    /// Cả lô đem in, theo thứ tự hồ sơ đang hiện trong lô.
    func printItems(lot batchID: UUID) -> [PrintItem] {
        batch(batchID)?.cases.map { PrintItem(batchID: batchID, caseID: $0.id) } ?? []
    }

    /// Bản mới nhất của các hồ sơ đem in, theo thứ tự đưa vào; hồ sơ đã xóa thì bỏ, hồ sơ trùng chỉ in một lần.
    func printRecords(_ items: [PrintItem]) -> [(item: PrintItem, record: CaseRecord)] {
        var seen = Set<PrintItem>()
        return items.compactMap { item in
            guard seen.insert(item).inserted, let record = record(item.batchID, item.caseID) else { return nil }
            return (item, record)
        }
    }

    func hasPrintablePages(_ items: [PrintItem], scope: PrintScope) -> Bool {
        printRecords(items).contains { !scope.kinds(of: $0.record).isEmpty }
    }
}
