import Foundation
import SmartDocCore

struct DaySource: Identifiable {
    let id: SidebarItem
    let name: String
    let count: Int
    let icon: String
    let status: String?

    init(id: SidebarItem, name: String, count: Int, icon: String, status: String? = nil) {
        self.id = id
        self.name = name
        self.count = count
        self.icon = icon
        self.status = status
    }

    var typeName: String { id.typeName }

    var summary: String {
        let base = "\(typeName) · \(name) (\(count))"
        return status.map { base + " · " + $0 } ?? base
    }

    var isBatch: Bool {
        if case .batch = id { return true }
        return false
    }
}

struct DayGroup: Identifiable {
    enum ID: Hashable {
        case date(Date)
        case undated(SidebarItem)
    }

    let id: ID
    let sources: [DaySource]
    let title: String

    var isDated: Bool {
        if case .date = id { return true }
        return false
    }

    /// Mọi hàng ngày dùng chung một icon. Lô không có ngày mới giữ icon riêng.
    var icon: String { isDated ? "calendar" : sources[0].icon }

    private static let formatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.dateFormat = "dd.MM.yy"
        return formatter
    }()

    /// Ngày của lô để hiển thị: lô cũ đuôi sáng/chiều cùng ngày trông như nhau. Lô không có ngày giữ nguyên tên.
    /// Việc tìm đúng lô dựa vào mã lô, nên nhãn này không dùng để phân biệt.
    static func label(for name: String) -> String {
        Naming.batchDate(from: name).map(formatter.string) ?? name
    }

    static func group(_ sources: [DaySource]) -> [DayGroup] {
        let groups = Dictionary(grouping: sources) { source in
            Naming.batchDate(from: source.name).map(ID.date) ?? .undated(source.id)
        }
        return groups.map { id, members in
            let sorted = members.sorted {
                if $0.isBatch != $1.isBatch { return $0.isBatch }
                let order = $0.name.localizedStandardCompare($1.name)
                if order != .orderedSame { return order == .orderedDescending }
                return $0.id.sortKey < $1.id.sortKey
            }
            let title: String
            switch id {
            case .date(let date): title = formatter.string(from: date)
            case .undated: title = sorted[0].name
            }
            return DayGroup(id: id, sources: sorted, title: title)
        }.sorted {
            switch ($0.id, $1.id) {
            case (.date(let lhs), .date(let rhs)): return lhs > rhs
            case (.date, .undated): return true
            case (.undated, .date): return false
            case (.undated(let lhs), .undated(let rhs)):
                let order = $0.title.localizedStandardCompare($1.title)
                return order == .orderedSame ? lhs.sortKey < rhs.sortKey : order == .orderedAscending
            }
        }
    }
}

extension SidebarItem {
    var typeName: String {
        switch self {
        case .batch: return "Lô đang làm"
        case .imported: return "Dữ liệu đã nhập"
        case .report: return "Đã mở để kiểm tra"
        }
    }

    fileprivate var sortKey: String {
        switch self {
        case .batch(let id): return "0" + id.uuidString
        case .imported(let id): return "1" + id.uuidString
        case .report(let url): return "2" + url.path
        }
    }
}

extension AppModel {
    /// Các ngày của khu đang làm. Khu Đăng ký chỉ có lô đơn: dữ liệu đã nhập và lô mở để kiểm tra thuộc khu quét.
    var dayGroups: [DayGroup] {
        let working = modeBatches.map { batch in
            let state: (icon: String, text: String) = batch.isUploaded ? ("checkmark.icloud", "Đã tải lên Drive")
                : batch.exportedAt == nil ? ("tray.full", "Chưa xuất")
                : batch.changedSinceExport ? ("arrow.clockwise.circle", "Có thay đổi sau khi xuất")
                : ("checkmark.circle", "Đã xuất")
            return DaySource(id: .batch(batch.id), name: batch.name, count: batch.cases.count,
                             icon: state.icon, status: state.text)
        }
        let imported = importedLots.map {
            DaySource(id: .imported($0.id), name: $0.name, count: $0.files.count, icon: "archivebox")
        }
        let opened = lots.map { lot in
            let pdfCount = lot.report.cases.reduce(lot.report.otherFiles.count) { $0 + $1.fileNames.count }
            return DaySource(id: .report(lot.folder), name: lot.name, count: pdfCount, icon: "doc.text.magnifyingglass")
        }
        return DayGroup.group(mode == .landForm ? working : working + imported + opened)
    }

    /// Lô của ngày đó trong khu đang làm. Lô quét và lô đơn cùng ngày trùng tên, nên phải lọc theo khu trước.
    func defaultBatch(for date: Date) -> Batch? {
        let name = Naming.batchName(for: date)
        let batches = modeBatches
        if let exact = batches.first(where: { $0.name == name }) { return exact }
        // Mở lại lô cũ cùng ngày, kể cả khi buổi quét đã đổi hay tên viết `4.11.26`. Lô chỉ có ngày đứng trước,
        // vì trước khi đổi định dạng đó là lô khớp đúng tên.
        guard let day = Naming.batchDate(from: name) else { return nil }
        // Lô thôn do iPhone xếp (`06.11.26_TamKieu`) không làm lô mặc định của ngày: bản quét trên Mac không đọc thôn, vào
        // lô của ngày như trước.
        let sameDay = batches.filter { Naming.batchDate(from: $0.name) == day && Naming.batchHamletTag(from: $0.name) == nil }
        return sameDay.first { Naming.batchSession(from: $0.name) == nil && !$0.name.contains("-") } ?? sameDay.first
    }
}
