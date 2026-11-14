import AppKit
import Combine
import Network
import SmartDocCore
import SwiftUI
import SystemConfiguration

// Đồng bộ lô Đơn đăng ký đất đai và lô quét 7 ngày gần nhất với iPhone (`FormSyncHub` của lõi, cổng 8790, Bonjour
// `_smartdoc-sync._tcp`). Mac là máy chủ: cổng mở suốt lúc app chạy, ở mọi khu, để iPhone đã ghép tự đồng bộ mỗi khi mở app
// trong cùng mạng Wi-Fi. Mọi việc gộp
// do iPhone làm; Mac chỉ ghi nốt đơn đang gõ trước khi trả lời (`prepare`) và đọc lại lô iPhone vừa ghi hay xóa (`changed`),
// không hiện thông báo nào. Ghép một lần bằng mã QR ở Cài đặt › Đồng bộ. Mã máy và mã ghép giữ qua các lần mở app; Đổi mã
// ghép cắt mọi iPhone đã ghép.
//
// iPhone đã ghép cũng lấy bản đồ ở đây (`MapShare`): các bộ bản đồ .dgn của giao diện Bá Nin trong thư mục Bá Nin
// (`baNinFolder`, chọn ở Cài đặt › Đồng bộ; chưa chọn thì đoán), kèm sổ cấp giấy cùng tên trong thư mục bản đồ của app Mac.

@MainActor
final class LandFormSync: ObservableObject {
    static let shared = LandFormSync()

    /// iPhone vừa đồng bộ với Mac (tên do iPhone gửi), giữ qua các lần mở app.
    struct Visit: Equatable {
        let name: String
        let at: Date
    }

    @Published private(set) var hub: FormSyncHub?
    @Published private(set) var isStarting = false
    /// Lý do chưa mở được cổng, hiện ở Cài đặt › Đồng bộ. Mạng đổi, máy thức dậy hay mở lại phần Cài đặt là thử lại.
    @Published private(set) var problem: String?
    /// Mã QR ghép. Dựng lại khi mạng đổi và mỗi lần mở phần Cài đặt, vì nó mang địa chỉ hiện tại của Mac.
    @Published private(set) var pairingQR: CGImage?
    /// Mac không có địa chỉ IPv4 nào trong mạng nội bộ (chưa vào Wi-Fi hay mạng dây): iPhone không tới được.
    @Published private(set) var offline = false
    @Published private(set) var lastVisit: Visit?
    /// Thư mục Bá Nin iPhone lấy bản đồ (có `data/`); nil là chưa tìm thấy.
    @Published private(set) var baNinFolder: URL?
    /// Số tờ .dgn iPhone sẽ nhận, đếm mỗi lần mở Cài đặt › Đồng bộ; nil khi đang đếm.
    @Published private(set) var sharedSheets: Int?

    /// Test thay bằng `UserDefaults` riêng.
    static var defaults: UserDefaults = .standard

    enum Keys {
        static let device = "formSyncDevice"
        static let token = "formSyncToken"
        static let visitName = "formSyncVisitName"
        static let visitAt = "formSyncVisitAt"
        static let baNinFolder = "baNinFolder"
    }

    /// Bản chạy với dữ liệu thử (`SMARTDOC_ROOT`) có cùng mã gói với bản cài, nên chung `UserDefaults`, tức chung mã máy và
    /// mã ghép: mở cổng thì iPhone đã ghép với Mac thật nhận kho thử là Mac của mình, gộp theo nó và xóa theo các lô kho thử
    /// không có. Vì vậy bản thử không mở cổng; test cần cổng thì đặt `SMARTDOC_SYNC=1`, khi đó mã máy và mã ghép là của riêng
    /// bản thử.
    private static let usesTestData = ProcessInfo.processInfo.environment["SMARTDOC_ROOT"] != nil
    let isEnabled = !LandFormSync.usesTestData || ProcessInfo.processInfo.environment["SMARTDOC_SYNC"] == "1"

    private var launched = false
    /// Đường dẫn ghép đang in trên `pairingQR`.
    private var pairedLink: String?
    private var visitWatcher: AnyCancellable?
    private var pathMonitor: NWPathMonitor?
    private var wakeObserver: NSObjectProtocol?

    private init() {
        if let name = Self.defaults.string(forKey: key(Keys.visitName)),
           let at = Self.defaults.object(forKey: key(Keys.visitAt)) as? Date {
            lastVisit = Visit(name: name, at: at)
        }
        baNinFolder = Self.savedBaNinFolder()
    }

    /// Thư mục Bá Nin đã chọn; chưa chọn thì đoán từ nguồn cập nhật dựng sẵn (app dựng từ `<Bá Nin>/ba-nin-quet`) hay
    /// `~/Documents/jobs/ba-nin-land-documents`.
    private static func savedBaNinFolder() -> URL? {
        if let path = defaults.string(forKey: Keys.baNinFolder), !path.isEmpty { return URL(fileURLWithPath: path, isDirectory: true) }
        return MapShare.guessBaNinFolder(updateFeed: Bundle.main.object(forInfoDictionaryKey: "SDUpdateFeedURL") as? String,
                                         home: FileManager.default.homeDirectoryForCurrentUser)
    }

    /// Chọn thư mục Bá Nin (thư mục có `data/`) cho iPhone lấy bản đồ.
    func chooseBaNinFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.prompt = "Chọn"
        panel.message = "Chọn thư mục Bá Nin (thư mục có data/) để iPhone lấy bản đồ."
        if let baNinFolder { panel.directoryURL = baNinFolder }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        Self.defaults.set(url.path, forKey: Keys.baNinFolder)
        baNinFolder = url
        countSharedSheets()
    }

    /// Nơi iPhone lấy bản đồ: thư mục Bá Nin và thư mục bản đồ của app Mac (sổ cấp giấy).
    var mapSource: MapShareSource { MapShareSource(baNin: baNinFolder, registers: MapModel.shared.root) }

    private func countSharedSheets() {
        sharedSheets = nil
        let source = mapSource
        Task {
            let count = await Task.detached(priority: .utility) { MapShare.catalog(source).sheetCount }.value
            if source == self.mapSource { self.sharedSheets = count }
        }
    }

    private func key(_ name: String) -> String { Self.usesTestData ? name + ".test" : name }

    /// Mã máy của Mac: tạo một lần, iPhone dùng nó để nhận đúng Mac đã ghép khi tìm lại qua Bonjour.
    private var device: UUID {
        if let text = Self.defaults.string(forKey: key(Keys.device)), let id = UUID(uuidString: text) { return id }
        let id = UUID()
        Self.defaults.set(id.uuidString, forKey: key(Keys.device))
        return id
    }

    /// Tên máy trong Cài đặt hệ thống ("MacBook của An"), như `Host.current().localizedName` nhưng đọc thẳng từ cấu hình hệ
    /// thống: `Host.current()` hỏi tên mạng của mọi địa chỉ và có lúc chặn luồng chính vài giây.
    private static var macName: String {
        let name = (SCDynamicStoreCopyComputerName(nil, nil) as String?)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return name.isEmpty ? "Mac" : name
    }

    // MARK: Mở và đóng cổng

    /// Gọi một lần lúc app mở: mở cổng và theo dõi mạng, máy thức dậy để mở lại khi lần trước chưa mở được.
    func launch() {
        guard !launched, isEnabled else { return }
        launched = true
        let monitor = NWPathMonitor()
        monitor.pathUpdateHandler = { [weak self] path in
            let up = path.status == .satisfied
            Task { @MainActor in self?.networkChanged(up: up) }
        }
        monitor.start(queue: .main)
        pathMonitor = monitor
        wakeObserver = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil,
                                                                         queue: .main) { [weak self] _ in
            Task { @MainActor in self?.networkChanged(up: true) }
        }
        Task { await start() }
    }

    /// Mạng vừa đổi: cổng chưa mở thì thử lại; đang mở thì dựng lại mã QR theo địa chỉ mới.
    private func networkChanged(up: Bool) {
        if hub == nil {
            if up, launched { Task { await start() } }
        } else {
            refreshQR()
        }
    }

    /// Mở cổng với mã ghép đã lưu (chưa có thì mã mới) và lưu lại mã cổng đang dùng.
    func start() async {
        guard isEnabled, hub == nil, !isStarting else { return }
        isStarting = true
        defer { isStarting = false }
        let backend = FormSyncHub.Backend(
            prepare: { await LandFormDrafts.flush() },
            changed: { ids in await AppModel.shared.adoptSynced(ids) },
            // iPhone đã ghép dùng luôn kết nối Google của Mac để đăng nhập Drive, không phải dán Client ID.
            googleClient: { DriveManager.shared.googleClientForPhone },
            maps: { LandFormSync.shared.mapSource })
        do {
            let started = try await FormSyncHub.start(store: AppModel.shared.store, device: device, name: Self.macName,
                                                      token: Self.defaults.string(forKey: key(Keys.token)), backend: backend)
            hub = started
            problem = nil
            Self.defaults.set(started.token, forKey: key(Keys.token))
            visitWatcher = started.$lastVisitor.compactMap { $0 }.sink { [weak self] visitor in
                self?.remember(Visit(name: visitor.name, at: visitor.at))
            }
            refreshQR()
        } catch {
            // Lõi đã nói rõ ("Không mở được cổng nhận từ iPhone."); nút thử lại đứng ngay cạnh.
            problem = error.localizedDescription
            pairingQR = nil
        }
    }

    /// Đổi mã ghép: đóng cổng, bỏ mã cũ, mở lại với mã mới. iPhone đã ghép bị từ chối tới khi quét mã mới.
    func resetPairing() async {
        guard isEnabled, !isStarting else { return }
        hub?.stop()
        hub = nil
        visitWatcher = nil
        pairingQR = nil
        Self.defaults.removeObject(forKey: key(Keys.token))
        // iPhone vừa bị cắt ghép: dòng "đồng bộ lúc …" của nó không còn đúng.
        lastVisit = nil
        Self.defaults.removeObject(forKey: key(Keys.visitName))
        Self.defaults.removeObject(forKey: key(Keys.visitAt))
        await start()
    }

    /// Phần Cài đặt vừa mở: cổng chưa mở thì thử lại, mã QR lấy địa chỉ lúc này.
    func settingsAppeared() {
        guard isEnabled else { return }
        if hub == nil { Task { await start() } } else { refreshQR() }
        countSharedSheets()
    }

    private func refreshQR() {
        guard let hub else { return }
        let peer = hub.peer()
        if offline != peer.hosts.isEmpty { offline = peer.hosts.isEmpty }
        let link = peer.pairURL.absoluteString
        // Cùng đường dẫn thì giữ ảnh cũ, để phần Cài đặt không vẽ lại vô cớ.
        guard link != pairedLink || pairingQR == nil else { return }
        pairedLink = link
        pairingQR = QRCode.image(link, side: 512)
    }

    private func remember(_ visit: Visit) {
        lastVisit = visit
        Self.defaults.set(visit.name, forKey: key(Keys.visitName))
        Self.defaults.set(visit.at, forKey: key(Keys.visitAt))
    }

    // MARK: Lối vào

    /// Mở Cài đặt › Đồng bộ.
    static func openSettings(with open: OpenSettingsAction) {
        UserDefaults.standard.set(SettingsTab.sync.rawValue, forKey: SettingsTab.key)
        open()
    }
}

// MARK: Nhận lô iPhone vừa ghi

extension AppModel {
    /// iPhone vừa ghi hay xóa các lô này trên Mac (`FormSyncHub.Backend.changed`): đọc lại từ kho để danh sách, đơn đang mở
    /// và bản xem theo kịp. Thay nội dung tại chỗ: thứ tự lô, lô và hồ sơ đang chọn giữ nguyên, trừ khi chính chúng bị xóa.
    /// Đơn đang mở mà người dùng còn gõ dở thì nháp giữ chữ đang gõ (`LandFormDraft.sync`); đơn đang khóa hiện ngay bản mới.
    func adoptSynced(_ ids: Set<UUID>) async {
        var touched = false
        var unread: [(batch: UUID, case: UUID)] = []
        for id in ids {
            let fresh: Batch
            do {
                fresh = try await store.batch(id)
            } catch SmartDocError.batchNotFound {
                if forgetSyncedBatch(id) { touched = true }
                continue
            } catch {
                // Manifest không đọc được: để lần Làm mới báo như mọi lô hỏng, không bỏ bản đang có.
                continue
            }
            if let index = batches.firstIndex(where: { $0.id == id }) {
                let old = batches[index]
                // Bản trong app mới hơn (Mac vừa ghi tiếp sau lần đồng bộ): bản đó đã gồm thay đổi của iPhone.
                guard fresh.revision >= old.revision, fresh != old else { continue }
                followSyncedCases(from: old, to: fresh)
                batches[index] = fresh
                unread += Self.unreadCovers(in: fresh, before: old)
            } else {
                // Lô iPhone tạo: đứng theo ngày tạo như lúc mở app, lô mới trước.
                let index = batches.firstIndex { $0.createdAt <= fresh.createdAt } ?? batches.count
                batches.insert(fresh, at: index)
                unread += Self.unreadCovers(in: fresh, before: nil)
            }
            touched = true
        }
        if touched { previewVersion += 1 }
        // Bìa GCN iPhone chụp mà chưa kịp đọc số seri (app iPhone xuống nền giữa chừng): Mac đọc luôn. iPhone đọc xong trước thì
        // kết quả nào về sau cũng bị bỏ theo `gcnVersion`/`serialVersion`, không đè.
        for item in unread { startReading(batchID: item.batch, caseID: item.case) }
    }

    /// Hồ sơ quét có bìa mới (mới về, hay bìa vừa đổi) mà số seri còn chờ đọc.
    private static func unreadCovers(in fresh: Batch, before old: Batch?) -> [(batch: UUID, case: UUID)] {
        let previous = Dictionary((old?.cases ?? []).map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        return fresh.cases.compactMap { record in
            guard !record.isForm, record.serialStatus == .pending, !record.gcnPages.isEmpty else { return nil }
            if let before = previous[record.id], before.gcnVersion == record.gcnVersion, before.serialStatus == .pending {
                return nil
            }
            return (fresh.id, record.id)
        }
    }

    /// Đơn iPhone đã sửa: nháp đang mở nhận bản mới (gõ dở thì giữ chữ đang gõ), Hủy sửa trả về bản mới thay vì bản lúc bấm
    /// Sửa. Hồ sơ iPhone đã xóa: bỏ nháp, khóa, vùng chọn và bước quét đang chờ nó.
    private func followSyncedCases(from old: Batch, to fresh: Batch) {
        let now = Dictionary(fresh.cases.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        for record in old.cases {
            guard let updated = now[record.id] else {
                forgetSyncedCase(record.id, batchID: old.id)
                continue
            }
            guard updated.form != record.form, let form = updated.form else { continue }
            LandFormEditLock.shared.rebase(record.id, to: form)
            LandFormDrafts.shared.existing(record.id)?.sync(with: form)
        }
    }

    private func forgetSyncedCase(_ caseID: UUID, batchID: UUID) {
        LandFormEditLock.shared.finish(caseID)
        LandFormDrafts.shared.discard(caseID)
        if selectedCase == caseID { selectedCase = nil }
        switch step {
        case .gt(batchID, caseID), .gcn(batchID, caseID), .recapture(batchID, caseID, _, _): step = .idle
        default: break
        }
    }

    /// Lô iPhone đã xóa (kho đã cất vào `.sync-trash`). Lô đang xem thì sang lô hôm nay của khu đang làm, chưa có thì lô gần
    /// nhất của khu; không tạo lô mới, kẻo lô trống đó lại đồng bộ sang iPhone vừa xóa. Đang ở khu Bản đồ thì chỉ bỏ chọn:
    /// về khu cũ app tự chọn lô hôm nay. Trả về có bỏ lô nào không.
    private func forgetSyncedBatch(_ id: UUID) -> Bool {
        guard let old = batches.first(where: { $0.id == id }) else { return false }
        for record in old.cases { forgetSyncedCase(record.id, batchID: id) }
        batches.removeAll { $0.id == id }
        if selection == .batch(id) {
            let next: Batch? = mode == .map ? nil : defaultBatch(for: Date()) ?? modeBatches.first
            selection = next.map { SidebarItem.batch($0.id) }
        }
        return true
    }
}

// MARK: Cài đặt › Đồng bộ

/// Tab Đồng bộ của cửa sổ Cài đặt: mã QR ghép, một câu hướng dẫn, iPhone đồng bộ gần nhất (hay lý do chưa đồng bộ được), và
/// nút đổi mã ghép.
struct LandFormSyncSettings: View {
    @ObservedObject private var sync = LandFormSync.shared
    @State private var confirmsReset = false

    var body: some View {
        Form {
            Section("Đồng bộ với iPhone") {
                HStack(alignment: .top, spacing: 16) {
                    code
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Mở Camera trên iPhone, quét mã để ghép. iPhone tự đồng bộ lô đơn và lô quét hôm nay khi cùng mạng Wi-Fi; xóa lô quét trên iPhone không xóa trên Mac.")
                            .fixedSize(horizontal: false, vertical: true)
                        status
                        Spacer(minLength: 0)
                        Button("Đổi mã ghép…") { confirmsReset = true }
                            .disabled(!sync.isEnabled || sync.isStarting)
                            .help("Tạo mã ghép mới. iPhone đã ghép thôi đồng bộ cho tới khi quét mã mới.")
                    }
                    .frame(maxWidth: .infinity, minHeight: 200, alignment: .topLeading)
                }
                .padding(.vertical, 4)
            }
            Section {
                LabeledContent("Thư mục Bá Nin") {
                    HStack {
                        Text(sync.baNinFolder?.path ?? "Chưa tìm thấy").lineLimit(1).truncationMode(.middle)
                        Button("Chọn…") { sync.chooseBaNinFolder() }
                    }
                }
            } header: {
                Text("Bản đồ cho iPhone")
            } footer: {
                Text(mapNote).foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
        .frame(width: 520)
        .onAppear { sync.settingsAppeared() }
        .confirmationDialog("Đổi mã ghép?", isPresented: $confirmsReset) {
            Button("Đổi mã", role: .destructive) { Task { await sync.resetPairing() } }
        } message: {
            Text("iPhone đã ghép sẽ thôi đồng bộ với Mac này cho tới khi quét mã mới.")
        }
    }

    private var mapNote: String {
        guard sync.baNinFolder != nil else { return "Chọn thư mục Bá Nin (có data/) để iPhone lấy các bộ bản đồ của giao diện Bá Nin." }
        guard let count = sync.sharedSheets else { return "Đang đếm tờ bản đồ…" }
        if count == 0 { return "Giao diện Bá Nin chưa có tờ .dgn nào (data/<địa bàn>/dau_vao/ban_do)." }
        return "iPhone lấy \(count) tờ của các bộ bản đồ giao diện Bá Nin ở khu Bản đồ › … › Lấy bản đồ từ Mac, và tự cập nhật tờ đổi."
    }

    /// Mã QR trên nền trắng (cả ở giao diện tối, để camera bắt được).
    private var code: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 8).fill(Color.white)
            if let image = sync.pairingQR {
                Image(decorative: image, scale: 1)
                    .interpolation(.none)
                    .resizable()
                    .padding(6)
                    .accessibilityLabel("Mã QR ghép iPhone")
            } else if sync.isStarting {
                ProgressView().controlSize(.small)
            } else {
                Image(systemName: "qrcode").font(.system(size: 56)).foregroundStyle(Color.gray.opacity(0.35))
            }
        }
        .frame(width: 200, height: 200)
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color(nsColor: .separatorColor)))
    }

    @ViewBuilder private var status: some View {
        if !sync.isEnabled {
            Text("Đồng bộ tắt khi app chạy với dữ liệu thử.").foregroundStyle(.secondary)
        } else if let problem = sync.problem, !sync.isStarting {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                Text(problem).fixedSize(horizontal: false, vertical: true)
                Button { Task { await sync.start() } } label: { Image(systemName: "arrow.clockwise") }
                    .buttonStyle(.borderless)
                    .help("Thử mở lại cổng đồng bộ")
            }
        } else if sync.offline, sync.hub != nil {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Image(systemName: "wifi.slash").foregroundStyle(.orange)
                Text("Mac chưa nối mạng. Nối cùng mạng Wi-Fi với iPhone để đồng bộ.").fixedSize(horizontal: false, vertical: true)
            }
        } else if let visit = sync.lastVisit {
            Text("\(visit.name) — đồng bộ \(Self.when(visit.at))")
                .foregroundStyle(.secondary)
                .lineLimit(2)
                .help(visit.at.formatted(date: .complete, time: .shortened))
        }
    }

    /// "lúc 10:32", "hôm qua lúc 10:32", "12/11 lúc 10:32".
    static func when(_ date: Date, now: Date = Date()) -> String {
        let calendar = Calendar.current
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "HH:mm"
        let time = "lúc " + formatter.string(from: date)
        if calendar.isDate(date, inSameDayAs: now) { return time }
        if let yesterday = calendar.date(byAdding: .day, value: -1, to: now), calendar.isDate(date, inSameDayAs: yesterday) {
            return "hôm qua " + time
        }
        formatter.dateFormat = calendar.isDate(date, equalTo: now, toGranularity: .year) ? "d/M" : "d/M/yyyy"
        return formatter.string(from: date) + " " + time
    }
}

/// Mục "Đồng bộ với iPhone…" trong menu app, ngay dưới Cài đặt: mở thẳng tới tab Đồng bộ.
struct LandFormSyncCommand: View {
    @Environment(\.openSettings) private var openSettings

    var body: some View {
        Button("Đồng bộ với iPhone…") { LandFormSync.openSettings(with: openSettings) }
    }
}
