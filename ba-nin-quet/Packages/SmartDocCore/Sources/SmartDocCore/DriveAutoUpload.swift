import Foundation

/// Tự tải lên Google Drive sau giờ chốt (18:00) cho bản Mac và iPhone. Lõi chỉ tính: mốc nào tới lượt, lô nào được gửi,
/// kết quả mỗi lô có phải thử lại không, và câu báo. App quyết định lúc gọi (Mac: launchd lúc 18:00 và đồng hồ trong app;
/// iPhone: `BGProcessingTask` và lúc mở app) và cách gửi (`DriveManager` / `PhoneDrive`, cùng `DriveUploader` với nút
/// Tải lên Drive: không ghi đè, không xóa, đi tiếp từ chỗ dừng).
///
/// - **Mốc:** 18:00 mỗi ngày theo giờ máy. Mốc gần nhất đã qua mà chưa chạy xong thì tới lượt. Lỡ mốc vì máy ngủ hay app
///   tắt thì lần gọi sau (máy thức, mở app) chạy bù đúng mốc đó.
/// - **Lô:** lô của ngày mốc và ngày trước đó (`window`), chưa có trên Drive ở revision hiện tại, có hồ sơ, chưa xử lý ở đúng
///   revision này. Lô của ngày sau mốc (chạy bù sáng hôm sau, khi lô hôm nay đang làm) không bị gửi.
/// - **Thử lại:** lỗi tạm (mạng, Drive bận, lô đổi giữa chừng) thì mốc chưa xong, thử lại sau `retryInterval`. Việc phải có
///   người xử lý (thiếu thôn, lô bị chặn, trùng tên khác nội dung) thì nhớ theo revision, không thử lại tới khi lô đổi.
public enum DriveAutoUpload {
    /// Giờ chốt mỗi ngày.
    public static let hour = 18
    public static let retryInterval: TimeInterval = 15 * 60
    /// Số ngày lô được gửi trong một lượt, tính cả ngày của mốc.
    public static let window = 2

    /// Cùng lịch với tên lô (`Naming.batchDate`), theo múi giờ của máy.
    public static var calendar: Calendar { Calendar(identifier: .gregorian) }

    /// 18:00 của ngày chứa `date`.
    public static func slot(onDayOf date: Date, calendar: Calendar = calendar) -> Date {
        calendar.date(bySettingHour: hour, minute: 0, second: 0, of: date) ?? date
    }

    /// Mốc 18:00 gần nhất không sau `now`.
    public static func latestSlot(atOrBefore now: Date, calendar: Calendar = calendar) -> Date {
        let today = slot(onDayOf: now, calendar: calendar)
        if today <= now { return today }
        return slot(onDayOf: calendar.date(byAdding: .day, value: -1, to: today) ?? today, calendar: calendar)
    }

    /// Mốc 18:00 kế tiếp sau `now`.
    public static func nextSlot(after now: Date, calendar: Calendar = calendar) -> Date {
        let today = slot(onDayOf: now, calendar: calendar)
        if today > now { return today }
        return slot(onDayOf: calendar.date(byAdding: .day, value: 1, to: today) ?? today, calendar: calendar)
    }

    private static let datePrefix = try! NSRegularExpression(pattern: #"^\s*([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{4}|[0-9]{2})(?![0-9])"#)

    /// Ngày làm của lô (đầu ngày): theo ngày đầu tên lô (`12.11.26`, `06.11.26_TamKieu`, `5.11.26pm-2`), không thì ngày tạo.
    public static func workDay(of batch: Batch, calendar: Calendar = calendar) -> Date {
        let text = batch.name as NSString
        if let m = datePrefix.firstMatch(in: batch.name, range: NSRange(location: 0, length: text.length)),
           let day = Int(text.substring(with: m.range(at: 1))), let month = Int(text.substring(with: m.range(at: 2))),
           let year = Int(text.substring(with: m.range(at: 3))) {
            let parts = DateComponents(year: m.range(at: 3).length == 2 ? 2000 + year : year, month: month, day: day)
            if parts.isValidDate(in: calendar), let date = calendar.date(from: parts) { return date }
        }
        return calendar.startOfDay(for: batch.createdAt)
    }

    /// Lô tới lượt gửi ở mốc `slot`, ngày cũ trước.
    public static func lots(_ batches: [Batch], for slot: Date, state: State, calendar: Calendar = calendar) -> [Batch] {
        let last = calendar.startOfDay(for: slot)
        let first = calendar.date(byAdding: .day, value: -(window - 1), to: last) ?? last
        return batches
            .filter { batch in
                let day = workDay(of: batch, calendar: calendar)
                return day >= first && day <= last && !batch.cases.isEmpty && !batch.isUploaded
                    && state.handled[batch.id.uuidString] != batch.revision
            }
            .sorted { lhs, rhs in
                let (l, r) = (workDay(of: lhs, calendar: calendar), workDay(of: rhs, calendar: calendar))
                return l != r ? l < r : lhs.createdAt < rhs.createdAt
            }
    }

    /// Kết quả một lô theo báo cáo của `DriveUploader`.
    public static func outcome(of report: UploadReport) -> Outcome {
        if report.failed > 0 { return .retry("\(report.failed) file chưa tải được") }
        if report.conflicts > 0 { return .conflicts(report.conflicts) }
        return .done(uploaded: report.uploaded, alreadyThere: report.alreadyThere)
    }
}

extension DriveAutoUpload {
    public enum Outcome: Equatable, Sendable {
        /// Mọi file đã có trên Drive đúng nội dung.
        case done(uploaded: Int, alreadyThere: Int)
        /// Có file trùng tên khác nội dung trên Drive (thường do máy khác đã tải bản của nó). Không ghi đè.
        case conflicts(Int)
        /// Lô quét chưa biết thuộc thôn nào.
        case needsHamlet
        /// Người dùng phải sửa lô trước (lỗi chặn, trang không đọc được).
        case blocked(String)
        /// Lỗi tạm: mạng, Drive, lô đổi trong lúc gửi. Thử lại lượt sau.
        case retry(String)

        /// Xong ở revision này: không thử lại tới khi lô đổi.
        public var isFinal: Bool {
            if case .retry = self { return false }
            return true
        }
    }

    public struct LotResult: Equatable, Sendable {
        public let id: UUID
        public let name: String
        public let revision: Int
        public let outcome: Outcome

        public init(id: UUID, name: String, revision: Int, outcome: Outcome) {
            self.id = id
            self.name = name
            self.revision = revision
            self.outcome = outcome
        }

        public init(_ batch: Batch, _ outcome: Outcome) {
            self.init(id: batch.id, name: batch.name, revision: batch.revision, outcome: outcome)
        }
    }

    /// Cả lượt dừng trước khi gửi hết. `isFinal`: phải có người xử lý (đăng nhập, chọn thư mục): báo một lần cho mốc này,
    /// không thử lại tới mốc sau. Không thì là lỗi tạm (mạng), thử lại sau `retryInterval`.
    public struct Stop: Equatable, Sendable {
        public let message: String
        public let isFinal: Bool

        public init(_ message: String, isFinal: Bool) {
            self.message = message
            self.isFinal = isFinal
        }

        /// Người dùng bấm Dừng (hay Đăng xuất): thôi cho tới mốc sau, và không báo gì thêm về việc dừng.
        public static let cancelled = Stop("đã dừng", isFinal: true)
    }

    /// Một lượt tự tải.
    public struct Run: Equatable, Sendable {
        public var results: [LotResult] = []
        public var stop: Stop?

        public init(results: [LotResult] = [], stop: Stop? = nil) {
            self.results = results
            self.stop = stop
        }

        /// Mốc đã chạy xong: không còn lô phải thử lại, không dừng vì lỗi tạm.
        public var finishesSlot: Bool {
            (stop?.isFinal ?? true) && results.allSatisfy(\.outcome.isFinal)
        }

        /// Câu báo khi mốc xong. Nil khi không có gì để báo (không có lô nào tới lượt).
        public var summary: String? {
            if let stop, stop.isFinal, stop != .cancelled { return "Chưa tự tải lên Drive được: \(stop.message)" }
            guard !results.isEmpty else { return nil }
            var done = 0, files = 0
            var problems: [String] = []
            for result in results {
                switch result.outcome {
                case .done(let uploaded, _):
                    done += 1
                    files += uploaded
                case .conflicts(let count): problems.append("\(result.name): \(count) file trùng tên khác nội dung trên Drive")
                case .needsHamlet: problems.append("\(result.name): chưa chọn thôn")
                case .blocked(let reason): problems.append("\(result.name): \(reason)")
                case .retry(let reason): problems.append("\(result.name): \(reason)")
                }
            }
            var parts: [String] = []
            if done > 0 {
                parts.append(files > 0 ? "Đã tự tải \(done) lô lên Drive (\(files) file mới)." : "\(done) lô đã có đủ trên Drive.")
            }
            if !problems.isEmpty { parts.append("Chưa tải: " + problems.joined(separator: "; ") + ".") }
            return parts.joined(separator: " ")
        }
    }

    /// Trạng thái tự tải của một máy. Lưu trong cài đặt của app (`data`), không đi theo đồng bộ.
    public struct State: Codable, Equatable, Sendable {
        /// Mốc gần nhất đã chạy xong.
        public var doneSlot: Date?
        /// Lần chạy gần nhất, xong hay chưa: lỗi tạm thì chờ `retryInterval` mới thử lại.
        public var lastAttempt: Date?
        /// Revision đã xử lý xong của từng lô (kể cả lô phải có người xử lý), theo ID lô.
        public var handled: [String: Int] = [:]

        public init(doneSlot: Date? = nil, lastAttempt: Date? = nil, handled: [String: Int] = [:]) {
            self.doneSlot = doneSlot
            self.lastAttempt = lastAttempt
            self.handled = handled
        }

        /// Vừa bật tự tải: mốc hôm qua coi như xong. Bật trước 18:00 thì chờ 18:00 hôm nay, bật sau 18:00 thì chạy mốc hôm
        /// nay luôn. Không gửi bù lô của những ngày trước khi bật.
        public static func enabled(at now: Date, calendar: Calendar = DriveAutoUpload.calendar) -> State {
            let today = DriveAutoUpload.slot(onDayOf: now, calendar: calendar)
            return State(doneSlot: calendar.date(byAdding: .day, value: -1, to: today))
        }

        /// Mốc đang chờ chạy; nil là chưa tới lượt.
        public func due(at now: Date, calendar: Calendar = DriveAutoUpload.calendar) -> Date? {
            let latest = DriveAutoUpload.latestSlot(atOrBefore: now, calendar: calendar)
            if let doneSlot, doneSlot >= latest { return nil }
            if let lastAttempt, lastAttempt >= latest, lastAttempt <= now,
               now.timeIntervalSince(lastAttempt) < DriveAutoUpload.retryInterval { return nil }
            return latest
        }

        /// Ghi kết quả một lượt của mốc `slot`. `present`: ID các lô còn trong kho, để bỏ dấu của lô đã xóa.
        public mutating func record(_ run: Run, slot: Date, at now: Date, present: Set<UUID>? = nil) {
            lastAttempt = now
            for result in run.results where result.outcome.isFinal { handled[result.id.uuidString] = result.revision }
            if let present {
                let keep = Set(present.map(\.uuidString))
                handled = handled.filter { keep.contains($0.key) }
            }
            if run.finishesSlot, (doneSlot ?? .distantPast) < slot { doneSlot = slot }
        }

        public var data: Data? { try? JSONEncoder().encode(self) }

        public init?(data: Data?) {
            guard let data, let state = try? JSONDecoder().decode(State.self, from: data) else { return nil }
            self = state
        }
    }
}
