import Foundation
import SmartDocCore
import UIKit

/// Lấy bản đồ của giao diện Bá Nin từ Mac đã ghép (`MapShare` của lõi, qua cổng đồng bộ): mỗi bộ bản đồ thành một thư mục xã
/// trong kho bản đồ của app, kèm sổ cấp giấy cùng tên nếu Mac có.
///
/// - Tự lấy khi khu Bản đồ hiện ra và khi app về trước (cách nhau ít nhất 10 phút): chỉ tải tờ mới hay tờ đổi trên Mac,
///   xóa tờ Mac thôi đưa; không thấy Mac thì im lặng. Tờ người dùng xóa tay không tự quay lại.
/// - Bấm "Lấy bản đồ từ Mac": như trên, tải lại cả tờ đã xóa tay, và nói kết quả.
/// - Xóa mọi bản đồ: thôi tự lấy cho tới lần bấm lấy sau.
///
/// Sổ các file đã lấy (`MapFromMac.json`, cạnh kho bản đồ) cho biết file nào của Mac: file chép từ app Tệp không có trong sổ
/// nên không bao giờ bị xóa theo Mac.
@MainActor
final class MapMacFetch: ObservableObject {
    static let shared = MapMacFetch()

    /// Tiến độ tải: `total` 0 là đang hỏi Mac; nil khi không chạy.
    @Published private(set) var progress: MapProgress?

    private var task: Task<Void, Never>?
    private var lastCheck: Date?
    /// Người dùng bấm lấy trong lúc lượt tự lấy đang chạy: lượt ấy nói kết quả khi xong.
    private var wantsReport = false
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid

    private init() {}

    var isRunning: Bool { task != nil }
    var macName: String? { PhoneSync.shared.peer?.name }

    /// Khu Bản đồ hiện ra, app về trước: hỏi Mac nếu đã ghép, lâu rồi chưa hỏi và người dùng chưa xóa hết bản đồ.
    func checkQuietly() {
        guard PhoneSync.shared.peer != nil, task == nil, !Ledger.load().paused else { return }
        if let lastCheck, Date().timeIntervalSince(lastCheck) < 600 { return }
        start(manual: false)
    }

    /// Người dùng bấm lấy.
    func fetchNow() {
        if task != nil {
            wantsReport = true
            if progress == nil { progress = MapProgress(done: 0, total: 0) }
            return
        }
        guard PhoneSync.shared.peer != nil else {
            PhoneModel.shared.say("Chưa ghép Mac. Quét mã QR ở Cài đặt › Đồng bộ trên Mac để ghép.", tone: .problem)
            return
        }
        start(manual: true)
    }

    /// Xóa mọi bản đồ: dừng lượt đang chạy, bỏ sổ, thôi tự lấy.
    func forgetAll() {
        task?.cancel()
        task = nil
        progress = nil
        wantsReport = false
        endBackgroundTime()
        Ledger(files: [:], paused: true).save()
    }

    private func start(manual: Bool) {
        guard let peer = PhoneSync.shared.peer else { return }
        lastCheck = Date()
        wantsReport = manual
        if manual { progress = MapProgress(done: 0, total: 0) }
        task = Task { [weak self] in
            await self?.run(peer: peer, manual: manual)
            guard let self else { return }
            self.task = nil
            self.progress = nil
            self.wantsReport = false
            self.endBackgroundTime()
        }
    }

    private func run(peer: FormSyncPeer, manual: Bool) async {
        func say(_ text: String, _ tone: Banner.Tone) { if wantsReport { PhoneModel.shared.say(text, tone: tone) } }
        let transport: FormSyncHTTPTransport
        let list: MapShareList
        do {
            transport = try await FormSyncConnector.connect(to: peer, deviceName: UIDevice.current.name)
            guard let got = try await MapShare.list(transport: transport) else {
                say("Bá Nin Quét trên \(peer.name) là bản cũ, chưa đưa được bản đồ. Cập nhật app Mac rồi thử lại.", .problem)
                return
            }
            list = got
        } catch {
            say((error as? LocalizedError)?.errorDescription ?? "Không lấy được bản đồ từ \(peer.name).", .problem)
            return
        }
        guard !Task.isCancelled else { return }

        var ledger = Ledger.load()
        if manual { ledger.paused = false }
        let root = MapImport.root
        let held = ledger.files
        let plan = await Task.detached(priority: .userInitiated) { () -> MapSharePlan in
            MapImport.prepareRoot()
            return MapShare.plan(remote: list.files, held: held, refetchMissing: manual) { path in
                let attributes = try? FileManager.default.attributesOfItem(atPath: root.appendingPathComponent(path).path)
                return (attributes?[.size] as? NSNumber)?.int64Value
            }
        }.value
        guard !plan.isEmpty else {
            ledger.save()
            if list.files.isEmpty {
                say(list.note ?? "\(peer.name) chưa có bản đồ nào.", .info)
            } else {
                say("Bản đồ trong máy đã khớp với \(peer.name).", .done)
            }
            return
        }

        beginBackgroundTime()
        progress = MapProgress(done: 0, total: plan.download.count)
        var got = 0
        var failed = 0
        var firstError: String?
        for (done, file) in plan.download.enumerated() {
            if Task.isCancelled { break }
            do {
                let data = try await MapShare.download(file.path, transport: transport)
                if Task.isCancelled { break }
                try await Task.detached(priority: .userInitiated) { try MapShare.write(data, root: root, path: file.path) }.value
                ledger.files[file.path] = file
                got += 1
            } catch {
                failed += 1
                if firstError == nil { firstError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription }
                // Mất Mac giữa chừng: dừng, tờ đã tải vẫn ghi sổ; lần sau tải tiếp phần còn lại.
                if (error as? FormSyncError) == .unreachable { break }
            }
            progress = MapProgress(done: done + 1, total: plan.download.count)
            if (done + 1) % 20 == 0 { ledger.save() }
        }
        var removed = 0
        if !Task.isCancelled {
            for path in plan.remove {
                await Task.detached { MapImport.remove(relativePath: path) }.value
                ledger.files[path] = nil
                removed += 1
            }
        }
        // Xóa mọi bản đồ giữa lúc tải thì sổ đã bỏ: không ghi đè.
        if !Task.isCancelled { ledger.save() }
        if got > 0 || removed > 0 { MapLibrary.shared.mapsChanged() }

        let sheets = plan.download.prefix(got).filter { $0.path.lowercased().hasSuffix(".dgn") }.count
        if failed > 0 {
            PhoneModel.shared.say("Lấy được \(got)/\(plan.download.count) tệp bản đồ từ \(peer.name). \(firstError ?? "")", tone: .problem)
        } else if sheets > 0 {
            PhoneModel.shared.say("Đã lấy \(sheets) tờ bản đồ từ \(peer.name).", tone: .done)
        } else if removed > 0 || got > 0 {
            say("Bản đồ trong máy đã khớp với \(peer.name).", .done)
        }
    }

    // MARK: Chạy nền

    /// Đang tải mà chuyển nền: xin thêm ít thời gian; hết giờ thì dừng, tờ đã tải vẫn ghi sổ.
    private func beginBackgroundTime() {
        guard backgroundTask == .invalid else { return }
        backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "MapFromMac") { [weak self] in
            Task { @MainActor in
                self?.task?.cancel()
                self?.endBackgroundTime()
            }
        }
    }

    private func endBackgroundTime() {
        guard backgroundTask != .invalid else { return }
        UIApplication.shared.endBackgroundTask(backgroundTask)
        backgroundTask = .invalid
    }

    // MARK: Sổ

    struct Ledger: Codable {
        var files: [String: MapShareFile]
        /// Người dùng đã xóa mọi bản đồ: thôi tự lấy cho tới lần bấm lấy sau.
        var paused = false

        static let url: URL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("SmartDoc/MapFromMac.json")

        static func load() -> Ledger {
            guard let data = try? Data(contentsOf: url), let ledger = try? JSONDecoder().decode(Ledger.self, from: data) else {
                return Ledger(files: [:])
            }
            return ledger
        }

        func save() {
            try? FileManager.default.createDirectory(at: Self.url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? JSONEncoder().encode(self).write(to: Self.url, options: .atomic)
        }
    }
}
