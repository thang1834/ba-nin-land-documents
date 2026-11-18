import Foundation
import SmartDocCore
import UIKit

/// Lấy bản đồ từ máy chủ trung tâm Bá Nin (`CentralServer`, địa bàn đang chọn) như bản Android: tờ theo cách xem mặc định của máy
/// chủ (tờ 2 cấp khi địa bàn có bảng xã cũ, không thì bộ chính), thửa đã ghép chủ Bước 1 + quy chủ. Mỗi tờ thành một file
/// `<tờ>.bnto` trong thư mục xã "<xã> · máy chủ" của kho bản đồ (`ServerMapSheet`), xem và tìm như tờ .dgn.
///
/// - Tự lấy khi khu Bản đồ hiện ra và khi app về trước (cách nhau ít nhất 10 phút): chỉ tải tờ có `phien_ban` mới (bản vẽ đổi,
///   Bước 1 / quy chủ đổi) hay mất file, xóa tờ máy chủ thôi có. Chưa đăng nhập / chưa chọn địa bàn thì im lặng.
/// - Bấm "Lấy bản đồ từ máy chủ": như trên, báo kết quả.
/// - Xóa mọi bản đồ: thôi tự lấy cho tới lần bấm lấy sau. Đổi địa bàn: bỏ thư mục của địa bàn cũ.
@MainActor
final class MapServerFetch: ObservableObject {
    static let shared = MapServerFetch()

    /// Tiến độ tải: `total` 0 là đang hỏi máy chủ; nil khi không chạy.
    @Published private(set) var progress: MapProgress?

    /// Số tờ mỗi lần xin (máy chủ nhận tối đa 40).
    static let batch = 20

    private var task: Task<Void, Never>?
    private var lastCheck: Date?
    private var wantsReport = false
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid

    private init() {}

    /// Đã đăng nhập và chọn địa bàn.
    var canFetch: Bool { CentralServer.shared.account?.area != nil }

    /// Khu Bản đồ hiện ra, app về trước: hỏi máy chủ nếu lâu rồi chưa hỏi và người dùng chưa xóa hết bản đồ.
    func checkQuietly() {
        guard canFetch, task == nil, !Ledger.load().paused else { return }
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
        guard canFetch else {
            PhoneModel.shared.say("Chưa đăng nhập máy chủ Bá Nin hay chưa chọn địa bàn (Cài đặt › Máy chủ Bá Nin).", tone: .problem)
            return
        }
        start(manual: true)
    }

    /// Xóa mọi bản đồ: dừng lượt đang chạy, bỏ sổ, thôi tự lấy.
    func forgetAll() {
        stop()
        Ledger(paused: true).save()
    }

    /// Đổi / bỏ địa bàn, đăng xuất: lượt sau lấy lại từ đầu cho địa bàn mới (thư mục địa bàn cũ bị bỏ lúc đó).
    func areaChanged() {
        stop()
        lastCheck = nil
        checkQuietly()
    }

    private func stop() {
        task?.cancel()
        task = nil
        progress = nil
        wantsReport = false
        endBackgroundTime()
    }

    private func start(manual: Bool) {
        guard let area = CentralServer.shared.account?.area else { return }
        lastCheck = Date()
        wantsReport = manual
        if manual { progress = MapProgress(done: 0, total: 0) }
        task = Task { [weak self] in
            await self?.run(area: area, manual: manual)
            guard let self, !Task.isCancelled else { return }
            self.task = nil
            self.progress = nil
            self.wantsReport = false
            self.endBackgroundTime()
        }
    }

    /// Thư mục xã của tờ máy chủ trong kho bản đồ.
    static func folderName(_ area: CentralServer.Area) -> String {
        let name = area.commune.trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: "\\", with: "-")
        return "\(name.isEmpty || name.hasPrefix(".") ? "Địa bàn \(area.id)" : name) · máy chủ"
    }

    private func run(area: CentralServer.Area, manual: Bool) async {
        func say(_ text: String, _ tone: Banner.Tone) { if wantsReport { PhoneModel.shared.say(text, tone: tone) } }
        let server = CentralServer.shared
        let root = MapImport.root
        let folder = Self.folderName(area)
        var ledger = Ledger.load()
        if manual { ledger.paused = false }

        // Đổi địa bàn: bỏ tờ máy chủ của địa bàn cũ.
        var removed = 0
        if ledger.areaId != area.id || ledger.folder != folder {
            if let old = ledger.folder {
                let paths = ledger.versions.keys.compactMap { ServerMapSheet.fileName(forSheet: $0).map { "\(old)/\($0)" } }
                await Task.detached { for path in paths { MapImport.remove(relativePath: path) } }.value
                removed += paths.count
            }
            ledger = Ledger(areaId: area.id, folder: folder, versions: [:], paused: false)
            ledger.save()
        }

        let list: ServerMapList
        do {
            let data = try await server.request("/api/v1/dia-ban/\(area.id)/ban-do/dien-thoai")
            list = try ServerMapList.read(data)
        } catch {
            say((error as? LocalizedError)?.errorDescription ?? "Không lấy được danh sách tờ từ máy chủ.", .problem)
            if removed > 0 { MapLibrary.shared.mapsChanged() }
            return
        }
        guard !Task.isCancelled else { return }

        let held = ledger.versions
        let plan = await Task.detached(priority: .userInitiated) { () -> ServerMapPlan in
            MapImport.prepareRoot()
            return ServerMapPlan.make(list: list, held: held) { sheet in
                guard let name = ServerMapSheet.fileName(forSheet: sheet) else { return false }
                return FileManager.default.fileExists(atPath: root.appendingPathComponent("\(folder)/\(name)").path)
            }
        }.value
        let versions = Dictionary(list.sheets.map { ($0.sheet, $0.version) }, uniquingKeysWith: { a, _ in a })

        if !plan.isEmpty { beginBackgroundTime() }
        if !plan.download.isEmpty { progress = MapProgress(done: 0, total: plan.download.count) }
        var got = 0, failed = 0, done = 0
        var firstError: String?
        var next = 0
        while next < plan.download.count, !Task.isCancelled {
            let chunk = Array(plan.download[next..<min(next + Self.batch, plan.download.count)])
            next += chunk.count
            do {
                let data = try await server.request("/api/v1/dia-ban/\(area.id)/ban-do/dien-thoai/to",
                                                    query: [URLQueryItem(name: "so_to", value: chunk.joined(separator: ","))],
                                                    timeout: 120)
                if Task.isCancelled { break }
                let written = try await Task.detached(priority: .userInitiated) { () -> [String] in
                    let parts = try ServerMapList.splitSheets(data)
                    var written: [String] = []
                    for sheet in chunk {
                        guard let part = parts[sheet], let name = ServerMapSheet.fileName(forSheet: sheet) else { continue }
                        try MapShare.write(part, root: root, path: "\(folder)/\(name)")
                        written.append(sheet)
                    }
                    return written
                }.value
                for sheet in written { ledger.versions[sheet] = versions[sheet] }
                got += written.count
                failed += chunk.count - written.count
            } catch {
                failed += chunk.count
                if firstError == nil { firstError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription }
                // Mất mạng / hết phiên: dừng, tờ đã tải vẫn ghi sổ; lần sau tải tiếp phần còn lại.
                if let failure = error as? CentralServer.Failure, failure.status == 0 || failure.status == 401 { break }
            }
            done += chunk.count
            progress = MapProgress(done: done, total: plan.download.count)
            ledger.save()
        }
        if !Task.isCancelled {
            let paths = plan.remove.compactMap { sheet in ServerMapSheet.fileName(forSheet: sheet).map { "\(folder)/\($0)" } }
            await Task.detached { for path in paths { MapImport.remove(relativePath: path) } }.value
            for sheet in plan.remove { ledger.versions[sheet] = nil }
            removed += paths.count
            ledger.save()
        }
        if got > 0 || removed > 0 { MapLibrary.shared.mapsChanged() }

        let skipped = plan.skipped.isEmpty ? "" : " Bỏ qua \(plan.skipped.count) tờ có số lạ."
        if failed > 0 || firstError != nil {
            PhoneModel.shared.say("Lấy được \(got)/\(plan.download.count) tờ từ máy chủ. \(firstError ?? "")", tone: .problem)
        } else if list.sheets.isEmpty {
            say("Máy chủ chưa có bản đồ cho \(area.commune).", .info)
        } else if got > 0 || removed > 0 {
            let view = list.viewName.isEmpty ? "" : list.viewName + ", "
            say("Đã lấy \(got) tờ từ máy chủ (\(view)\(list.sheets.count) tờ).\(skipped)", .done)
        } else {
            say("Bản đồ trên máy đã khớp máy chủ (\(list.sheets.count) tờ).\(skipped)", .info)
        }
    }

    // MARK: Chạy nền

    /// Đang tải mà chuyển nền: xin thêm ít thời gian; hết giờ thì dừng, tờ đã tải vẫn ghi sổ.
    private func beginBackgroundTime() {
        guard backgroundTask == .invalid else { return }
        backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "MapFromServer") { [weak self] in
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

    /// Sổ tờ đã lấy: địa bàn, thư mục, phiên bản từng tờ.
    struct Ledger: Codable {
        var areaId: Int?
        var folder: String?
        var versions: [String: String] = [:]
        /// Người dùng đã xóa mọi bản đồ: thôi tự lấy cho tới lần bấm lấy sau.
        var paused = false

        static let url: URL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("SmartDoc/MapFromServer.json")

        static func load() -> Ledger {
            guard let data = try? Data(contentsOf: url), let ledger = try? JSONDecoder().decode(Ledger.self, from: data) else {
                return Ledger()
            }
            return ledger
        }

        func save() {
            try? FileManager.default.createDirectory(at: Self.url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? JSONEncoder().encode(self).write(to: Self.url, options: .atomic)
        }
    }
}
