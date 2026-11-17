import Combine
import Foundation
import SmartDocCore
import SwiftUI
import UIKit

/// Đồng bộ lô đơn đất đai và lô quét 7 ngày gần nhất với Bá Nin Quét trên Mac (`FormSync` của lõi; Mac là máy chủ, iPhone là
/// máy khách). Đang mở camera thì hoãn, đóng camera là đồng bộ ngay: lô hôm nay có thể được gộp sang mã lô của Mac, mà
/// camera đang lưu vào mã cũ.
///
/// Giữ Mac đã ghép (một Mac), chạy đồng bộ khi app mở ra, mỗi 30 giây lúc app đang mở, vài giây sau khi lô đơn trên máy
/// đổi, và khi người dùng bấm Đồng bộ ngay. Mỗi lúc chỉ một lượt; được gọi trong lúc đang chạy thì chạy thêm một lượt ngay
/// sau. Không thấy Mac (ra khỏi văn phòng) là chuyện thường: chỉ màn Đồng bộ nói, không báo. Chỉ báo khi người dùng phải
/// làm gì (quét lại mã, cập nhật app).
@MainActor
final class PhoneSync: ObservableObject {
    static let shared = PhoneSync()

    /// Mac đã ghép; nil là chưa ghép.
    @Published private(set) var peer: FormSyncPeer?

    /// Lời trong hộp hỏi xóa lô / hồ sơ quét. Lô quét: Mac là kho chính, xóa trên iPhone không xóa trên Mac (lô đơn thì có),
    /// nên đã ghép Mac thì nói rõ điều đó thay cho `alone`. `created`: ngày tạo các lô bị đụng; toàn lô hôm nay
    /// (`FormSync.mirrorsMac`) thì những gì Mac đã có sẽ về lại iPhone ở lần đồng bộ sau.
    static func scanDeleteMessage(_ alone: String, created: [Date]) -> String {
        guard let name = shared.peer?.name else { return alone }
        if !created.isEmpty, created.allSatisfy({ FormSync.mirrorsMac(createdAt: $0) }) {
            return "Chỉ xóa trên iPhone. Những gì đã có trên \(name) sẽ về lại ở lần đồng bộ sau."
        }
        return "Chỉ xóa trên iPhone. \(name) vẫn giữ những gì đã đồng bộ."
    }
    @Published private(set) var syncing = false
    /// Lần đồng bộ xong gần nhất với Mac đang ghép.
    @Published private(set) var lastSynced: Date?
    /// Lần gần nhất có đơn về hay đi.
    @Published private(set) var lastExchange: Exchange?
    /// Lỗi của lượt gần nhất; nil khi lượt ấy xong.
    @Published private(set) var problem: Problem?

    struct Exchange: Codable, Equatable {
        var received: Int
        var sent: Int
        var at: Date
    }

    enum Problem: Equatable {
        case sync(FormSyncError)
        case other(String)

        var text: String {
            switch self {
            case .sync(let error): error.errorDescription ?? "Chưa đồng bộ được."
            case .other(let message): "Chưa đồng bộ được. \(message)"
            }
        }

        /// Người dùng phải làm gì thì mới đồng bộ lại được; nhãn ngắn cho dấu cảnh báo.
        var action: String? {
            switch self {
            case .sync(.forbidden), .sync(.otherMac): "Cần quét lại mã QR trên Mac"
            case .sync(.versionMismatch): "Cần cập nhật Bá Nin Quét"
            default: nil
            }
        }

        var isUnreachable: Bool { self == .sync(.unreachable) }
    }

    /// `background`: iOS đánh thức app ở nền (`PhoneSyncBackground`): lượt im lặng, không giữ app, không kéo thêm lượt.
    enum Reason { case open, tick, change, manual, background }

    static let tickInterval: Duration = .seconds(30)
    /// Gom các lần sửa liền nhau (gõ đơn ghi mỗi nhịp ngừng gõ) thành một lượt.
    static let changeDelay: Duration = .milliseconds(2500)
    static let ledgerDirectory = PhoneModel.supportRoot.appendingPathComponent("FormSync", isDirectory: true)

    private enum Keys {
        static let peer = "formSyncPeer"
        static let last = "formSyncLast"
        static let exchange = "formSyncExchange"
    }

    private let phone = PhoneModel.shared
    private lazy var client = FormSyncClient(store: phone.store, ledgerDirectory: Self.ledgerDirectory)
    private var running: Task<Void, Never>?
    /// Bỏ ghép: xóa ghi nhớ của Mac cũ sau khi lượt đang chạy xong; lượt sau chờ việc này.
    private var forgetting: Task<Void, Never>?
    private var again = false
    private var active = false
    private var ticker: Task<Void, Never>?
    private var pendingChange: Task<Void, Never>?
    /// Vừa ghép: lần nối đầu iOS hỏi quyền Mạng cục bộ nên lượt ấy hay hụt; thử lại vài lần, không chờ tới nhịp 30 giây.
    private var quickRetries = 0
    private var watcher: AnyCancellable?
    private var cameraWatcher: AnyCancellable?
    /// Có lượt bị hoãn vì camera đang mở.
    private var waitingForCamera = false
    private var hamletWatcher: AnyCancellable?
    /// Có lượt bị hoãn vì còn hồ sơ quét chưa đọc thôn hay chưa sang lô thôn (`PhoneModel.hamletReadsPending`).
    private var waitingForHamlets = false
    /// Revision từng lô đơn trong danh sách lần trước, để biết lô nào vừa đổi.
    private var known: [UUID: Int] = [:]
    private var primed = false
    /// Revision trên đĩa của các lô đơn trong lúc đọc lại bản đồng bộ vừa ghi: đổi ấy là của đồng bộ, không gửi lại.
    private var ours: [UUID: Int]?
    /// Thẻ Dynamic Island của lượt đang chạy. Chỉ hiện khi người dùng bấm (Đồng bộ ngay, ghép), khi lượt chạy lâu, hay khi
    /// người dùng rời app lúc đang đồng bộ; nhịp 30 giây chạy nhanh thì không hiện gì.
    private var live: LiveJob?
    /// Lượt đang chạy (hay sắp chạy ngay sau) do người dùng bấm: không thấy Mac thì nói trên thẻ, không tắt lặng lẽ.
    private var manualTurn = false
    /// Kết quả lượt vừa xong, để thẻ nói khi không còn lượt nào chạy tiếp.
    private var liveEnding: LiveJob.Ending = .stopped
    static let liveAfter: Duration = .seconds(2)

    private init() {
        let defaults = UserDefaults.standard
        peer = defaults.data(forKey: Keys.peer).flatMap { try? JSONDecoder().decode(FormSyncPeer.self, from: $0) }
        if peer != nil {
            lastSynced = defaults.object(forKey: Keys.last) as? Date
            lastExchange = defaults.data(forKey: Keys.exchange).flatMap { try? JSONDecoder().decode(Exchange.self, from: $0) }
        }
        // `PhoneModel` ghi lô trên luồng chính: mọi lần ghi lô (gõ đơn, chụp thẻ, ký, quét, xóa) đi qua đây.
        watcher = phone.$batches.sink { [weak self] batches in
            MainActor.assumeIsolated { self?.batchesChanged(batches) }
        }
        cameraWatcher = phone.$desk.map { $0 == nil }.removeDuplicates().sink { [weak self] closed in
            MainActor.assumeIsolated {
                guard closed, let self, self.waitingForCamera else { return }
                self.waitingForCamera = false
                self.request(.change)
            }
        }
        // `@Published` báo trước khi giá trị đổi: xin lượt ở nhịp sau, lúc cờ đã về false.
        hamletWatcher = phone.$hamletReadsPending.removeDuplicates().sink { [weak self] pending in
            MainActor.assumeIsolated {
                guard !pending, let self, self.waitingForHamlets else { return }
                self.waitingForHamlets = false
                Task { @MainActor [weak self] in self?.request(.change) }
            }
        }
        let store = phone.store
        Task { await store.purgeSyncLeftovers() }
    }

    // MARK: Cài đặt

    /// Giá trị bên phải dòng Cài đặt: "Chưa ghép", tên Mac, hay tên Mac kèm giờ đồng bộ gần nhất.
    var summary: String {
        guard let peer else { return "Chưa ghép" }
        guard let lastSynced else { return peer.name }
        return "\(peer.name) · \(Self.time(lastSynced))"
    }

    /// "10:32" trong ngày, "12/11 10:32" ngày khác.
    static func time(_ date: Date, now: Date = Date()) -> String {
        let format = DateFormatter()
        format.locale = Locale(identifier: "vi_VN")
        format.dateFormat = Calendar.current.isDate(date, inSameDayAs: now) ? "HH:mm" : "dd/MM HH:mm"
        return format.string(from: date)
    }

    // MARK: Ghép

    /// Ghép với Mac trong mã QR (quét trong app hay mở từ app Camera), rồi đồng bộ ngay. Ghép lại đúng Mac cũ (Mac đổi mã)
    /// thì giữ ghi nhớ, không coi như lần đầu.
    func pair(_ new: FormSyncPeer, announce: Bool = true) {
        if let old = peer, old.device != new.device {
            forget(old.device)
            lastSynced = nil
            lastExchange = nil
            UserDefaults.standard.removeObject(forKey: Keys.last)
            UserDefaults.standard.removeObject(forKey: Keys.exchange)
        }
        peer = new
        savePeer()
        problem = nil
        quickRetries = 3
        if announce { phone.say("Đã ghép với \(new.name).", tone: .done) }
        request(.manual)
    }

    /// Bỏ ghép: đơn trên iPhone giữ nguyên; ghép lại thì hai máy gộp đơn như lần đầu, không xóa gì.
    func unpair() {
        guard let old = peer else { return }
        peer = nil
        problem = nil
        lastSynced = nil
        lastExchange = nil
        quickRetries = 0
        pendingChange?.cancel()
        pendingChange = nil
        again = false
        for key in [Keys.peer, Keys.last, Keys.exchange] { UserDefaults.standard.removeObject(forKey: key) }
        forget(old.device)
    }

    /// Hồ sơ quét sắp xóa ở đây mà Mac đang ghép phải xóa theo (nút giữ một bản của hồ sơ trùng seri). Chưa ghép Mac thì
    /// không có gì để nhớ.
    func removeOnMac(batchID: UUID, caseIDs: Set<UUID>) async throws {
        guard peer != nil else { return }
        try await client.removeOnMac(batchID: batchID, caseIDs: caseIDs)
    }

    func cancelMacRemoval(batchID: UUID, caseIDs: Set<UUID>) async {
        await client.cancelMacRemoval(batchID: batchID, caseIDs: caseIDs)
    }

    private func forget(_ device: UUID) {
        let previous = forgetting, current = running, client = client
        forgetting = Task {
            await previous?.value
            // Lượt đang chạy ghi ghi nhớ khi xong: xóa sau nó, không thì ghi nhớ sống lại.
            await current?.value
            await client.forget(peer: device)
        }
    }

    private func savePeer() {
        guard let peer, let data = try? JSONEncoder().encode(peer) else { return }
        UserDefaults.standard.set(data, forKey: Keys.peer)
    }

    /// Địa chỉ vừa nối được lên đầu (đổi mạng thì Bonjour tìm ra địa chỉ mới), để lần sau thử nó trước.
    private func remember(host: String, port: UInt16, of device: UUID) {
        guard var current = peer, current.device == device, current.hosts.first != host || current.port != port else { return }
        current.hosts.removeAll { $0 == host }
        current.hosts.insert(host, at: 0)
        current.hosts = Array(current.hosts.prefix(6))
        current.port = port
        peer = current
        savePeer()
    }

    // MARK: Lúc chạy

    /// App ra trước thì đồng bộ ngay và đồng bộ đều mỗi 30 giây; xuống nền thì thôi nhịp, gửi nốt đơn vừa sửa và xin iOS
    /// lượt nền (`PhoneSyncBackground`).
    func scene(_ phase: ScenePhase) {
        switch phase {
        case .active:
            if !active {
                active = true
                request(.open)
                startTicker()
            } else if problem?.isUnreachable == true {
                // Về từ hộp hỏi quyền (Mạng cục bộ) hay Trung tâm điều khiển (vừa bật Wi-Fi): thử lại ngay.
                request(.open)
            }
        case .inactive:
            // Đang rời app giữa lượt đồng bộ: còn kịp bắt đầu thẻ (iOS chỉ cho khi app chưa xuống nền).
            if running != nil { showLive() }
        case .background:
            active = false
            ticker?.cancel()
            ticker = nil
            if let pending = pendingChange {
                pending.cancel()
                pendingChange = nil
                request(.change)
            }
            PhoneSyncBackground.schedule()
        default:
            break
        }
    }

    private func startTicker() {
        ticker?.cancel()
        ticker = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: PhoneSync.tickInterval)
                guard !Task.isCancelled else { return }
                self?.request(.tick)
            }
        }
    }

    /// Lô trên máy vừa đổi (không phải do đồng bộ ghi): đồng bộ sau một nhịp.
    private func batchesChanged(_ batches: [Batch]) {
        var now: [UUID: Int] = [:]
        for batch in batches { now[batch.id] = batch.revision }
        let before = known
        known = now
        // Lần đọc kho đầu tiên không phải là sửa.
        guard primed, phone.loaded else {
            primed = true
            return
        }
        let edited = now.contains { id, revision in before[id] != revision && ours?[id] != revision }
        let removed = ours == nil && before.keys.contains { now[$0] == nil }
        guard edited || removed, peer != nil else { return }
        pendingChange?.cancel()
        pendingChange = Task { [weak self] in
            try? await Task.sleep(for: PhoneSync.changeDelay)
            guard !Task.isCancelled, let self else { return }
            self.pendingChange = nil
            self.request(.change)
        }
    }

    /// Xin một lượt đồng bộ. Đang chạy thì chạy thêm một lượt ngay sau (nhịp 30 giây thì bỏ qua).
    func request(_ reason: Reason) {
        guard peer != nil else { return }
        guard phone.desk == nil else {
            waitingForCamera = true
            return
        }
        // Hồ sơ vừa chụp còn chờ sang lô thôn: gửi lúc này thì Mac nhận nó ở lô của ngày và iPhone thôi chuyển. Cờ tự về
        // false sau tối đa vài phút (`PhoneModel+Hamlet`). Người dùng bấm Đồng bộ ngay thì không chờ.
        guard !phone.hamletReadsPending || reason == .manual else {
            waitingForHamlets = true
            return
        }
        if reason == .manual {
            manualTurn = true
            showLive()
        }
        if running != nil {
            // Lượt nền chỉ chờ lượt đang chạy.
            if reason != .tick, reason != .background { again = true }
            return
        }
        // Lượt nền đã có thời gian iOS cho, không xin giữ app, không hiện thẻ (iOS không cho bắt đầu thẻ khi app ở nền).
        let quiet = reason == .background
        // Xin giữ app ngay lúc xin lượt (có khi vừa xuống nền để gửi nốt đơn vừa sửa); khóa máy giữa chừng thì iOS cho chạy nốt.
        let hold = quiet ? nil : BackgroundHold("Đồng bộ với Mac")
        // Lượt chạy lâu (lần đầu ghép, lô nhiều ảnh) thì hiện thẻ, để người dùng biết vẫn đang gửi khi rời app.
        let slow = quiet ? nil : Task { [weak self] in
            try? await Task.sleep(for: PhoneSync.liveAfter)
            guard !Task.isCancelled else { return }
            self?.showLive()
        }
        running = Task {
            liveEnding = .stopped
            await run()
            slow?.cancel()
            hold?.end()
            running = nil
            // Lượt bị hủy (iOS báo hết giờ nền) thì không kéo thêm lượt.
            if again, !Task.isCancelled {
                again = false
                request(.change)
            } else {
                closeLive()
            }
        }
    }

    /// Kéo danh sách xuống (như Mail): đồng bộ ngay rồi chờ tới khi không còn lượt nào chạy, kể cả lượt chạy tiếp ngay sau.
    /// Không bật thẻ như Đồng bộ ngay: vòng xoay của danh sách đã báo đang chạy. Chưa ghép thì thôi; camera đang mở thì lượt
    /// hoãn tới lúc đóng camera, không chờ.
    func refresh() async {
        guard peer != nil else { return }
        request(.change)
        guard phone.desk == nil else { return }
        while let task = running, !Task.isCancelled { await task.value }
    }

    /// Một lượt khi iOS đánh thức app ở nền (`PhoneSyncBackground`): chờ tới khi không còn lượt nào chạy. Bị hủy (iOS báo
    /// hết giờ) thì hủy lượt đang chạy. False khi chưa ghép, camera còn mở (lượt hoãn tới lúc đóng camera như thường), lượt
    /// hỏng hay bị hủy.
    func backgroundTurn() async -> Bool {
        guard peer != nil else { return false }
        request(.background)
        guard running != nil else { return false }
        await withTaskCancellationHandler {
            while let task = running, !Task.isCancelled { await task.value }
        } onCancel: {
            Task { @MainActor in self.running?.cancel() }
        }
        return !Task.isCancelled && problem == nil
    }

    // MARK: Dynamic Island

    private func showLive() {
        guard live == nil, let peer else { return }
        live = LiveJob.start(.sync, subject: peer.name, status: "Đang đồng bộ…")
    }

    private func closeLive() {
        let ending = liveEnding
        liveEnding = .stopped
        manualTurn = false
        live?.end(ending)
        live = nil
    }

    /// "Nhận 2 đơn, gửi 1 đơn", "Đã khớp với Mac" khi không có đơn nào đi về.
    static func exchangeLine(received: Int, sent: Int) -> String {
        var parts: [String] = []
        if received > 0 { parts.append("nhận \(received) đơn") }
        if sent > 0 { parts.append("gửi \(sent) đơn") }
        guard let first = parts.first else { return "Đã khớp với Mac" }
        return ([first.prefix(1).uppercased() + first.dropFirst()] + parts.dropFirst()).joined(separator: ", ")
    }

    private func run() async {
        await forgetting?.value
        // Lần đọc kho đầu (`PhoneModel.reload`) phải xong trước: nó gộp với danh sách trong bộ nhớ, đọc song song với đồng bộ
        // thì có thể đưa lại lô đồng bộ vừa xóa.
        var waited = 0
        while !phone.loaded, waited < 600 {
            try? await Task.sleep(for: .milliseconds(50))
            waited += 1
        }
        guard peer != nil, phone.loaded else { return }
        syncing = true
        defer { syncing = false }
        var attempt = 0
        while true {
            attempt += 1
            // Chữ đang gõ xuống kho trước, để được gửi đi trong lượt này.
            await FormModel.shared.flushAll()
            pendingChange?.cancel()
            pendingChange = nil
            again = false
            guard let peer else { return }
            var reached = false
            do {
                let transport = try await FormSyncConnector.connect(to: peer, deviceName: UIDevice.current.name)
                reached = true
                remember(host: transport.host, port: transport.port, of: peer.device)
                let report = try await client.sync(peer: peer.device, transport: transport)
                await follow(report)
                finished(report, device: peer.device)
                await takeGoogleClient(transport, from: peer)
                // Mac có bản app iPhone mới thì báo ở Cài đặt (không tự cài).
                await PhoneUpdate.shared.checkIfDue(transport)
                return
            } catch FormSyncError.changedDuringSync where attempt < 4 {
                // Lô vừa đổi trong lúc gộp (đang gõ, đang chụp thẻ): kho không ghi gì đè lên, gộp lại sau một nhịp.
                await follow(nil)
                try? await Task.sleep(for: .milliseconds(1500))
            } catch {
                if reached { await follow(nil) }
                failed(error, device: peer.device)
                return
            }
        }
    }

    // MARK: Kết nối Google

    /// Kết nối Google của Mac đã ghép, cho Drive đăng nhập mà không phải dán Client ID. Nil khi chưa ghép hay Mac chưa kết
    /// nối Google; không thấy Mac thì ném lỗi (`FormSyncError.unreachable`).
    func googleClient() async throws -> FormSyncGoogleClient? {
        guard let peer else { return nil }
        let transport = try await FormSyncConnector.connect(to: peer, deviceName: UIDevice.current.name)
        return try await FormSyncClient.googleClient(transport: transport)
    }

    /// Sau lượt đồng bộ đầu tiên mỗi lần mở app: lấy kết nối Google của Mac (Mac đổi client thì iPhone theo). Lỗi thì để
    /// lượt sau hỏi lại, không báo.
    private func takeGoogleClient(_ transport: FormSyncTransport, from peer: FormSyncPeer) async {
        let drive = PhoneDrive.shared
        guard drive.wantsMacClient, self.peer?.device == peer.device else { return }
        do {
            // Mac chưa kết nối (nil) cũng tính là đã hỏi: lần mở app sau hỏi lại.
            drive.adoptMacClient(try await FormSyncClient.googleClient(transport: transport), macName: peer.name)
        } catch {}
    }

    /// Đồng bộ đã ghi hay xóa lô trên máy này: danh sách, đơn đang mở và bản nháp theo kịp. `report` nil khi lượt hỏng giữa
    /// chừng (có thể đã ghi vài lô): so cả kho với danh sách.
    private func follow(_ report: FormSyncReport?) async {
        if let report, !report.touchedHere { return }
        let disk = await phone.store.syncSummaries()
        ours = Dictionary(disk.map { ($0.id, $0.revision) }, uniquingKeysWith: { first, _ in first })
        await phone.followSync(disk, moved: report?.moved ?? [:])
        ours = nil
        FormModel.shared.followSync(moved: report?.moved ?? [:])
    }

    private func finished(_ report: FormSyncReport, device: UUID) {
        guard peer?.device == device else { return }
        let now = Date()
        lastSynced = now
        UserDefaults.standard.set(now, forKey: Keys.last)
        if report.receivedForms + report.sentForms > 0 {
            let exchange = Exchange(received: report.receivedForms, sent: report.sentForms, at: now)
            lastExchange = exchange
            if let data = try? JSONEncoder().encode(exchange) { UserDefaults.standard.set(data, forKey: Keys.exchange) }
        }
        problem = nil
        quickRetries = 0
        liveEnding = .done(Self.exchangeLine(received: report.receivedForms, sent: report.sentForms))
    }

    private func failed(_ error: Error, device: UUID) {
        liveEnding = .stopped
        guard peer?.device == device, !(error is CancellationError) else { return }
        let next: Problem
        switch error {
        case FormSyncError.changedDuringSync:
            // Vẫn đang có người sửa lô: lần đổi kế tiếp hay nhịp 30 giây sẽ gộp lại.
            return
        case let error as FormSyncError:
            next = .sync(error)
        default:
            next = .other(error.localizedDescription)
        }
        // Báo một lần khi lỗi cần làm gì mới xuất hiện, không báo lại mỗi nhịp.
        if next.action != nil, next != problem { phone.say(next.text, tone: .problem) }
        // Không thấy Mac khi tự đồng bộ là chuyện thường: thẻ tắt lặng lẽ. Người dùng bấm, hay lỗi cần làm gì, thì nói.
        if let action = next.action {
            liveEnding = .failed(action)
        } else if manualTurn {
            liveEnding = .failed("Chưa đồng bộ được", detail: next.text)
        }
        problem = next
        if next.isUnreachable, quickRetries > 0 {
            quickRetries -= 1
            Task { [weak self] in
                try? await Task.sleep(for: .seconds(4))
                self?.request(.open)
            }
        }
    }
}

extension View {
    /// Kéo danh sách xuống để đồng bộ ngay với Mac đã ghép (như Mail kéo để tải thư); chưa ghép thì danh sách không kéo
    /// làm mới được.
    func syncRefreshable() -> some View {
        modifier(SyncRefreshable())
    }
}

private struct SyncRefreshable: ViewModifier {
    @ObservedObject private var sync = PhoneSync.shared

    func body(content: Content) -> some View {
        if sync.peer != nil {
            content.refreshable { await PhoneSync.shared.refresh() }
        } else {
            content
        }
    }
}
