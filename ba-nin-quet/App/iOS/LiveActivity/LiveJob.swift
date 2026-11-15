import ActivityKit
import Foundation
import UIKit

/// Một việc chạy lâu hiện trên Dynamic Island và màn khóa (Live Activity): đồng bộ với Mac, AI đọc phiếu, tải lên Drive,
/// xuất lô, gửi lệnh in. Phần mở rộng `SmartDocLiveActivity` vẽ; ở đây chỉ gửi trạng thái, không qua máy chủ đẩy (team
/// miễn phí không có quyền đẩy), nên app phải còn chạy mới cập nhật được.
///
/// Chỉ bắt đầu được lúc app đang ở trước (luật của iOS); không được thì `start` trả nil và việc vẫn chạy như cũ. Việc nào
/// cũng phải gọi `end`: xong thì hiện dấu xong trên đảo vài giây rồi tắt, hỏng thì giữ trên màn khóa một lúc. App bị iOS
/// dừng khi chạy nền thì trạng thái quá hạn sau `staleAfter`, thẻ tự nói "Đang chờ Bá Nin Quét"; lần mở app sau dọn hết thẻ cũ.
@MainActor
final class LiveJob {
    typealias Attributes = JobActivityAttributes
    typealias State = Attributes.ContentState

    enum Ending: Equatable {
        /// Xong, không còn gì phải làm.
        case done(String, detail: String? = nil)
        /// Xong, còn việc trong app (đưa dòng vào đơn, chia sẻ bản xuất): giữ trên màn khóa một lúc.
        case ready(String, detail: String? = nil)
        /// Hỏng: giữ trên màn khóa một lúc để người dùng biết phải làm gì.
        case failed(String, detail: String? = nil)
        /// Người dùng dừng, hay app đang hỏi điều gì trên màn hình: tắt ngay, không báo.
        case stopped
    }

    /// Trạng thái còn đúng bao lâu sau lần gửi cuối. App còn chạy thì cứ mỗi `heartbeat` gửi lại để gia hạn.
    private static var staleAfter: TimeInterval {
        #if DEBUG
        // Thử trạng thái "Đang chờ Bá Nin Quét" trên Simulator: `-liveActivityStaleAfter 20`.
        let override = UserDefaults.standard.double(forKey: "liveActivityStaleAfter")
        if override > 0 { return override }
        #endif
        return 150
    }
    private static let heartbeat: Duration = .seconds(60)
    /// Gom các lần đổi tiến độ liền nhau: iOS giới hạn số lần cập nhật, đảo cũng không cần mượt hơn thế.
    private static let minimumGap: Duration = .milliseconds(800)
    /// Đảo hiện dấu xong/hỏng bao lâu trước khi tắt (Dynamic Island bỏ thẻ ngay khi kết thúc).
    private static let lingerDone: Duration = .seconds(3)
    private static let lingerFailed: Duration = .seconds(5)
    /// Thẻ còn việc phải làm (hay hỏng) nằm lại trên màn khóa bao lâu.
    private static let keepOnLockScreen: TimeInterval = 60

    private let activity: Activity<Attributes>
    private var state: State
    private var chain: Task<Void, Never>?
    private var scheduled: Task<Void, Never>?
    private var beat: Task<Void, Never>?
    private var lastSent = ContinuousClock.now - .seconds(60)
    /// Đầu bước đang chạy (dựng PDF rồi tải lên là hai bước, tiến độ về 0): đồng hồ còn lại ước theo nhịp của bước này.
    private var phaseStart = Date()
    private(set) var isEnded = false

    /// Bắt đầu một thẻ mới; nil khi người dùng tắt Hoạt động trực tiếp của app hay app không ở trước.
    static func start(_ kind: Attributes.Kind, subject: String, status: String, detail: String? = nil,
                      progress: Double? = nil, counter: String? = nil) -> LiveJob? {
        guard ActivityAuthorizationInfo().areActivitiesEnabled,
              UIApplication.shared.applicationState != .background else { return nil }
        let attributes = Attributes(kind: kind, subject: subject, startedAt: Date())
        let state = State(stage: .running, status: status, detail: detail, progress: progress, counter: counter)
        let content = ActivityContent(state: state, staleDate: Date().addingTimeInterval(staleAfter))
        guard let activity = try? Activity.request(attributes: attributes, content: content, pushType: nil) else { return nil }
        return LiveJob(activity: activity, state: state)
    }

    private init(activity: Activity<Attributes>, state: State) {
        self.activity = activity
        self.state = state
        beat = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: LiveJob.heartbeat)
                guard !Task.isCancelled, let self, !self.isEnded else { return }
                self.send()
            }
        }
    }

    /// Đổi trạng thái đang chạy. Tiến độ đổi dưới 1% thì chỉ ghi lại, lần gửi sau mang theo.
    func update(_ change: (inout State) -> Void) {
        guard !isEnded else { return }
        var next = state
        change(&next)
        next.stage = .running
        guard next != state else { return }
        if let progress = next.progress, state.progress.map({ progress + 0.02 < $0 }) ?? true {
            phaseStart = Date()
        }
        let onlyNudged = next.status == state.status && next.detail == state.detail && next.counter == state.counter
            && (next.progress == nil) == (state.progress == nil)
            && abs((next.progress ?? 0) - (state.progress ?? 0)) < 0.01
        state = next
        if !onlyNudged { schedule() }
    }

    func end(_ ending: Ending) {
        guard !isEnded else { return }
        isEnded = true
        beat?.cancel()
        scheduled?.cancel()
        var final = state
        var linger: Duration = .zero
        var keep: TimeInterval = 0
        switch ending {
        case .done(let status, let detail):
            final = State(stage: .done, status: Self.line(status), detail: detail.map(Self.line))
            linger = Self.lingerDone
        case .ready(let status, let detail):
            final = State(stage: .done, status: Self.line(status), detail: detail.map(Self.line))
            linger = Self.lingerDone
            keep = Self.keepOnLockScreen
        case .failed(let status, let detail):
            final = State(stage: .failed, status: Self.line(status), detail: detail.map(Self.line))
            linger = Self.lingerFailed
            keep = Self.keepOnLockScreen
        case .stopped:
            break
        }
        let content = ActivityContent(state: final, staleDate: nil)
        // Còn việc phải làm hay hỏng: đảo tự bung ra (máy không có đảo thì hiện banner) kèm tiếng báo, như hẹn giờ đổ chuông.
        // Xong hẳn thì chỉ đổi dấu trên đảo, không làm phiền.
        let alert: AlertConfiguration? = switch ending {
        case .ready, .failed:
            AlertConfiguration(title: LocalizedStringResource(stringLiteral: activity.attributes.kind.title),
                               body: LocalizedStringResource(stringLiteral: final.status), sound: .default)
        case .done, .stopped:
            nil
        }
        let app = UIApplication.shared
        // Người dùng đang ở trong app thì đã thấy kết quả ngay trên màn hình (đảo không hiện thẻ của app đang mở): tắt luôn,
        // không để lại trên màn khóa.
        if app.applicationState == .active {
            linger = .zero
            keep = 0
        }
        // Sắp hết giờ chạy nền thì tắt ngay: chờ mà bị dừng giữa chừng là thẻ treo lại trên đảo.
        let lingers = linger > .zero && (app.applicationState != .background || app.backgroundTimeRemaining > 10)
        let hold = lingers ? BackgroundHold("Hoạt động trực tiếp") : nil
        let policy: ActivityUIDismissalPolicy = keep > 0 ? .after(Date().addingTimeInterval(keep)) : .immediate
        let previous = chain, activity = activity
        chain = Task {
            await previous?.value
            if lingers {
                await activity.update(content, alertConfiguration: alert)
                try? await Task.sleep(for: linger)
            }
            await activity.end(content, dismissalPolicy: policy)
            hold?.end()
        }
    }

    /// Lúc dự kiến xong theo nhịp từ đầu tới giờ; chưa đủ 5% hay chạy chưa được 3 giây thì chưa đoán.
    private static func estimate(progress: Double?, startedAt: Date) -> Date? {
        guard let progress, progress >= 0.05, progress < 1 else { return nil }
        let elapsed = Date().timeIntervalSince(startedAt)
        guard elapsed >= 3 else { return nil }
        return startedAt.addingTimeInterval(elapsed / progress)
    }

    /// Dòng báo của app là câu ("Đã tải 12 file lên Drive."); trên đảo là nhãn, bỏ dấu chấm cuối.
    private static func line(_ text: String) -> String {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.hasSuffix(".") && !trimmed.hasSuffix("..") ? String(trimmed.dropLast()) : trimmed
    }

    private func schedule() {
        guard scheduled == nil else { return }
        let wait = lastSent + Self.minimumGap - ContinuousClock.now
        scheduled = Task { [weak self] in
            if wait > .zero { try? await Task.sleep(for: wait) }
            guard !Task.isCancelled, let self else { return }
            self.scheduled = nil
            self.send()
        }
    }

    private func send() {
        guard !isEnded else { return }
        lastSent = .now
        state.eta = Self.estimate(progress: state.progress, startedAt: phaseStart)
        let content = ActivityContent(state: state, staleDate: Date().addingTimeInterval(Self.staleAfter))
        let previous = chain, activity = activity
        chain = Task {
            await previous?.value
            await activity.update(content)
        }
    }

    /// Thẻ của lần chạy trước (app bị tắt giữa chừng): không ai cập nhật nữa, bỏ hết lúc app mở.
    static func endLeftovers() {
        for activity in Activity<Attributes>.activities {
            Task { await activity.end(nil, dismissalPolicy: .immediate) }
        }
    }
}

extension JobActivityAttributes.Kind {
    /// Khu mở ra khi chạm vào thẻ của việc (`link`).
    var area: AppTab {
        switch self {
        case .sync: .settings
        case .slip: .forms
        case .drive, .export, .print: .scan
        }
    }
}

#if DEBUG
/// Thử trên Simulator bằng dữ liệu hư cấu, không cần Mac, khóa AI hay Google:
/// `xcrun simctl launch <máy> com.stephhoang.smartdoc.phone -liveActivityDemo drive` (hay `sync,slip,export,print`, `all`),
/// thêm `-liveActivityDemoSeconds 60` cho lâu hơn, `-liveActivityDemoEnd failed` để thử đường hỏng. Chạy qua đúng `LiveJob`.
@MainActor
enum LiveJobDemo {
    static func runIfAsked() {
        let defaults = UserDefaults.standard
        guard let raw = defaults.string(forKey: "liveActivityDemo") else { return }
        let seconds = max(defaults.double(forKey: "liveActivityDemoSeconds"), 12)
        let fails = defaults.string(forKey: "liveActivityDemoEnd") == "failed"
        let kinds = raw == "all"
            ? JobActivityAttributes.Kind.allCases
            : raw.split(separator: ",").compactMap { JobActivityAttributes.Kind(rawValue: String($0)) }
        Task { @MainActor in
            // Chờ cửa sổ ra trước: chỉ app đang ở trước mới bắt đầu được Live Activity.
            try? await Task.sleep(for: .seconds(1.5))
            for kind in kinds { Task { await run(kind, seconds: seconds, fails: fails) } }
        }
    }

    private static func run(_ kind: JobActivityAttributes.Kind, seconds: Double, fails: Bool) async {
        let hold = BackgroundHold("Thử Hoạt động trực tiếp")
        defer { hold.end() }
        func pause(_ part: Double) async { try? await Task.sleep(for: .seconds(seconds * part)) }
        switch kind {
        case .sync:
            guard let job = LiveJob.start(.sync, subject: "Mac Mẫu", status: "Đang đồng bộ…") else { return }
            await pause(1)
            job.end(fails ? .failed("Không thấy Mac Mẫu", detail: "Mac phải mở Bá Nin Quét và cùng Wi-Fi.")
                          : .done("Nhận 2 đơn, gửi 1 đơn"))
        case .slip:
            guard let job = LiveJob.start(.slip, subject: "Nguyễn Văn Mẫu", status: "AI đang đọc phiếu…",
                                          detail: "Gemini") else { return }
            await pause(0.5)
            job.update { $0.detail = "Gemini · qua 4G" }
            await pause(0.5)
            job.end(fails ? .failed("Hết giờ chờ AI trả lời", detail: "Thử lại khi mạng ổn hơn.")
                          : .ready("Đọc được 5 dòng"))
        case .drive:
            let place = "Hồ Sơ Mẫu/13/11/Thôn Mẫu"
            guard let job = LiveJob.start(.drive, subject: "13.11.26", status: "Đang kiểm tra Drive…") else { return }
            await pause(0.1)
            for step in 0...10 {
                job.update {
                    $0.status = "Đang dựng PDF…"
                    $0.detail = place
                    $0.progress = Double(step) / 10
                }
                await pause(0.03)
            }
            for file in 1...12 {
                job.update {
                    $0.status = "Đang tải lên"
                    $0.progress = Double(file - 1) / 12
                    $0.counter = "\(file)/12"
                }
                await pause(0.05)
            }
            job.end(fails ? .failed("Phiên Google đã hết", detail: "Mở Bá Nin Quét để đăng nhập lại.")
                          : .done("Đã tải 12 file lên Drive", detail: place))
        case .export:
            guard let job = LiveJob.start(.export, subject: "13.11.26", status: "Đang dựng PDF…", progress: 0) else { return }
            for step in 1...20 {
                job.update { $0.progress = Double(step) / 20 }
                await pause(0.05)
            }
            job.end(fails ? .failed("Trang 2 của XZ 00123456 không đọc được", detail: "Chụp lại trang đó.")
                          : .ready("Đã xuất 13.11.26.zip"))
        case .print:
            guard let job = LiveJob.start(.print, subject: "Máy in mẫu", status: "Đang gửi 4 trang…") else { return }
            await pause(1)
            job.end(fails ? .failed("Không tới được Máy in mẫu", detail: "Máy in phải bật và cùng Wi-Fi với iPhone.")
                          : .done("Đã gửi 4 trang tới Máy in mẫu"))
        }
    }
}
#endif
