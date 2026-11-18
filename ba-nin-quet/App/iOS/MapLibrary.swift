import SmartDocCore
import SwiftUI
import UIKit

/// Khu Bản đồ trên iPhone: các tờ bản đồ đã chép vào app (mỗi xã một thư mục .dgn, sổ cấp giấy `<xã>.xlsx` ở gốc, như thư
/// mục bản đồ của bản Mac), chỉ mục tra cứu dựng ở nền và nhớ qua lần mở sau, tờ đang xem và thửa đang chọn.
///
/// Bản đồ nằm trong Application Support của app (không sao lưu lên iCloud: đó là bản chép của file người dùng đã có), chỉ
/// mục nằm cạnh. Đọc tờ, dựng cảnh, tìm đều chạy ở luồng nền; mở app không đọc tờ nào cho tới khi khu Bản đồ hiện ra.
///
/// Cách xem tờ 2 cấp (`MapMergedCatalog`, như web và bản Mac): danh sách là tờ sau sáp nhập, tờ có bản vẽ ở bộ khác thì vẽ
/// chồng bộ ấy để so (`overlay`; mặc định bộ khác đầu tiên, chọn "Không so sánh" thì nhớ cho các tờ sau).
@MainActor
final class MapLibrary: ObservableObject {
    static let shared = MapLibrary()

    @Published private(set) var files: [MapSheetFile] = [] {
        didSet {
            guard files != oldValue else { return }
            merged = MapMergedCatalog(files: files)
            updateCompare()
        }
    }
    /// Tờ 2 cấp của các bộ trong kho; nil khi không bộ nào thuộc bảng quy đổi.
    @Published private(set) var merged: MapMergedCatalog?
    /// Lớp bộ so sánh đang vẽ chồng lên tờ đang xem.
    @Published private(set) var overlay: MapOverlay?
    /// Bản vẽ người dùng chọn để so cho tờ đang xem; nil là bộ khác đầu tiên.
    @Published private(set) var compareChoice: String?
    /// Người dùng chọn "Không so sánh": nhớ cho các tờ sau, như web.
    @Published private(set) var compareOff = UserDefaults.standard.bool(forKey: "mapCompareOff")
    /// Danh mục đã quét xong ít nhất một lần (để không hiện "Chưa có bản đồ" trong lúc đang quét).
    @Published private(set) var scanned = false
    @Published private(set) var index: MapSearchIndex?
    /// Tăng mỗi lần có chỉ mục mới, để ô tìm tìm lại.
    @Published private(set) var indexRevision = 0
    /// Tiến độ dựng chỉ mục khi có tờ mới hay tờ đổi; nil khi xong.
    @Published private(set) var indexing: MapProgress?
    /// Tiến độ chép file từ app Tệp; nil khi không chép.
    @Published private(set) var importing: MapProgress?
    @Published private(set) var selectedFile: MapSheetFile?
    @Published private(set) var scene: MapScene?
    @Published private(set) var sheet: CadastralSheetIndex?
    @Published private(set) var loading = false
    @Published private(set) var loadError: String?
    @Published var selectedParcel: CadastralParcel?
    /// Dòng sổ được chọn từ kết quả tìm mà chưa thấy thửa trên bản đồ.
    @Published var selectedRegister: ParcelRegisterEntry?
    @Published private(set) var focus: MapFocus?
    /// Level đang tắt của tờ đang xem: mở tờ thì lấy theo file.
    @Published var hiddenLevels: Set<Int> = []
    @Published var darkBackground = UserDefaults.standard.bool(forKey: "mapDarkBackground") {
        didSet { UserDefaults.standard.set(darkBackground, forKey: "mapDarkBackground") }
    }
    /// Ảnh nền dưới bản đồ (Apple hay Google), lưu chung khoá `mapBasemap` với bản Mac.
    @Published var basemap = MapBasemap.saved {
        didSet { MapBasemap.saved = basemap }
    }
    /// Nét vẽ màu sáng: nền tối như MicroStation, hay ảnh vệ tinh. Có ảnh nền thì nền tối không dùng.
    var drawsDark: Bool { basemap == .none ? darkBackground : basemap.isImagery }

    let canvas = MapCanvasController()

    private var indexer: MapIndexer?
    private var indexTask: Task<Void, Never>?
    private var loadTask: Task<Void, Never>?
    private var overlayTask: Task<Void, Never>?
    /// Bản vẽ của lớp so sánh đang có (hay đang dựng) và cảnh nó dựng theo.
    private var overlayKey: (file: String, scene: ObjectIdentifier)?
    /// Giữ app chạy thêm khi chuyển nền giữa lúc dựng chỉ mục; hết giờ thì dừng, tờ đã đọc vẫn vào bộ nhớ đệm.
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid
    /// Lượt dựng chỉ mục bị dừng khi app ở nền: về lại thì dựng tiếp.
    private var interrupted = false
    /// Hai tờ vừa xem, để quay lại không phải đọc lại file. Ít hơn bản Mac: tờ lớn giữ vài chục MB.
    private var recent: [(id: String, scene: MapScene, sheet: CadastralSheetIndex)] = []

    private init() {}

    var isStarted: Bool { indexer != nil }

    /// Gọi khi khu Bản đồ hiện ra: đọc danh mục và chỉ mục đã nhớ, rồi cập nhật các tờ đổi ở nền.
    func start() {
        guard indexer == nil else { return }
        let root = MapImport.root
        // Khoá đệm cố định: đường dẫn kho đổi sau mỗi lần cập nhật app mà các tờ vẫn y nguyên.
        indexer = MapIndexer(root: root, cacheFolder: MapImport.cacheFolder, readerVersion: DgnReader.version,
                             cacheKey: "SmartDoc/Maps") { url in
            try MapSheetReader.index(url: url)
        }
        rescan()
        refreshIndex()
    }

    /// Đọc lại danh mục ngay (danh sách có tờ để xem trong lúc chỉ mục còn dựng).
    private func rescan() {
        Task {
            let scanned = await Task.detached(priority: .userInitiated) { () -> [MapSheetFile] in
                MapImport.prepareRoot()
                return (try? MapCatalog.scan(root: MapImport.root)) ?? []
            }.value
            self.files = scanned
            self.scanned = true
        }
    }

    func refreshIndex() {
        guard let indexer, indexTask == nil else { return }
        indexTask = Task { [weak self] in
            let result = await indexer.refresh { done, total in
                Task { @MainActor in MapLibrary.shared.report(done: done, total: total) }
            }
            // Lượt của kho cũ (vừa xoá hết bản đồ): bỏ.
            guard let self, self.indexer === indexer else { return }
            self.indexTask = nil
            self.indexing = nil
            self.index = result
            self.indexRevision += 1
            self.files = result.files
            self.scanned = true
            if let file = self.selectedFile {
                if let fresh = result.files.first(where: { $0.id == file.id }) {
                    self.selectedFile = fresh
                    if self.sheet?.parcels.isEmpty ?? true, let stored = result.sheets[fresh.id] { self.sheet = stored }
                } else {
                    self.close()
                }
            }
            self.endBackgroundTime()
            if self.interrupted, UIApplication.shared.applicationState == .active {
                self.interrupted = false
                self.refreshIndex()
            }
        }
    }

    private func report(done: Int, total: Int) {
        guard indexTask != nil else { return }
        indexing = total - done > 0 ? MapProgress(done: done, total: total) : nil
    }

    /// App chuyển nền: chỉ mục đang dựng thì xin thêm ít thời gian, hết giờ thì dừng (tờ đã đọc vẫn được nhớ); về lại thì
    /// dựng tiếp phần còn lại.
    func scenePhaseChanged(_ phase: ScenePhase) {
        switch phase {
        case .background:
            guard indexTask != nil, backgroundTask == .invalid else { return }
            backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "MapIndex") { [weak self] in
                Task { @MainActor in
                    guard let self else { return }
                    if let task = self.indexTask {
                        self.interrupted = true
                        task.cancel()
                    }
                    self.endBackgroundTime()
                }
            }
        case .active:
            endBackgroundTime()
            if interrupted, indexTask == nil {
                interrupted = false
                refreshIndex()
            }
        default:
            break
        }
    }

    private func endBackgroundTime() {
        guard backgroundTask != .invalid else { return }
        UIApplication.shared.endBackgroundTask(backgroundTask)
        backgroundTask = .invalid
    }

    // MARK: Thêm, xoá bản đồ

    /// Chép file và thư mục chọn trong app Tệp vào kho bản đồ của app, rồi dựng chỉ mục cho các tờ mới.
    func importItems(_ urls: [URL]) {
        guard importing == nil, !urls.isEmpty else { return }
        importing = MapProgress(done: 0, total: 0)
        Task {
            let outcome = await Task.detached(priority: .userInitiated) {
                MapImport.copy(urls) { done, total in
                    Task { @MainActor in
                        if MapLibrary.shared.importing != nil { MapLibrary.shared.importing = MapProgress(done: done, total: total) }
                    }
                }
            }.value
            importing = nil
            if outcome.copied == 0 {
                PhoneModel.shared.say(outcome.failed > 0 ? "Không chép được bản đồ: \(outcome.firstError ?? "lỗi đọc tệp")."
                                                          : "Không thấy tệp .dgn nào trong mục đã chọn.", tone: .problem)
            } else if outcome.failed > 0 {
                PhoneModel.shared.say("\(outcome.failed) tệp không chép được: \(outcome.firstError ?? "lỗi đọc tệp").", tone: .problem)
            }
            mapsChanged()
        }
    }

    /// Xoá một tờ khỏi app (không đụng tới bản gốc trong app Tệp).
    func delete(_ file: MapSheetFile) {
        if selectedFile?.id == file.id { close() }
        recent.removeAll { $0.id == file.id }
        files.removeAll { $0.id == file.id }
        Task.detached { MapImport.remove(relativePath: file.relativePath) }
        mapsChanged()
    }

    /// Xoá mọi bản đồ và chỉ mục của app.
    func deleteAll() {
        indexTask?.cancel()
        indexTask = nil
        close()
        recent = []
        files = []
        index = nil
        indexing = nil
        indexer = nil
        Task {
            await Task.detached { MapImport.removeAll() }.value
            start()
        }
    }

    /// Kho bản đồ vừa đổi (chép từ app Tệp, xóa, lấy từ Mac): quét lại danh mục và dựng chỉ mục các tờ đổi (chờ lượt đang
    /// chạy xong).
    func mapsChanged() {
        rescan()
        if let running = indexTask {
            Task {
                await running.value
                refreshIndex()
            }
        } else {
            refreshIndex()
        }
    }

    // MARK: Xem tờ

    func open(_ file: MapSheetFile, then select: (@Sendable (CadastralSheetIndex) -> CadastralParcel?)? = nil) {
        if selectedFile?.id == file.id, loading, select == nil { return }
        if selectedFile?.id == file.id, scene != nil, let sheet {
            if let select { choose(select(sheet)) }
            return
        }
        loadTask?.cancel()
        // Sang tờ 2 cấp khác: bỏ bản vẽ so sánh đã chọn cho tờ trước.
        if merged?.sheet(for: file)?.number != selectedFile.flatMap({ merged?.sheet(for: $0)?.number }) { compareChoice = nil }
        selectedFile = file
        selectedParcel = nil
        selectedRegister = nil
        loadError = nil
        if let cached = recent.first(where: { $0.id == file.id }) {
            scene = cached.scene
            hiddenLevels = cached.scene.hiddenLevels
            sheet = cached.sheet
            updateCompare()
            if let select { choose(select(cached.sheet)) }
            return
        }
        scene = nil
        sheet = nil
        updateCompare()
        loading = true
        let url = MapImport.root.appendingPathComponent(file.relativePath)
        let stored = index?.sheets[file.id]
        loadTask = Task { [weak self] in
            let result = await Task.detached(priority: .userInitiated) { () -> Result<(MapScene, CadastralSheetIndex), Error> in
                do {
                    let read = try MapSheetReader.read(url: url, index: stored == nil)
                    return .success((MapScene(drawing: read.drawing), stored ?? read.index ?? CadastralSheetIndex(parcels: [], bounds: read.drawing.bounds)))
                } catch {
                    return .failure(error)
                }
            }.value
            guard let self, !Task.isCancelled, self.selectedFile?.id == file.id else { return }
            self.loading = false
            switch result {
            case .success(let (scene, sheet)):
                self.scene = scene
                self.hiddenLevels = scene.hiddenLevels
                self.sheet = sheet
                self.recent.removeAll { $0.id == file.id }
                self.recent.insert((file.id, scene, sheet), at: 0)
                if self.recent.count > 2 { self.recent.removeLast() }
                self.updateCompare()
                if let select { self.choose(select(sheet)) }
            case .failure(let error):
                self.loadError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            }
        }
    }

    /// Rời màn bản đồ: thôi tải tờ đang tải; tờ đã mở vẫn nằm trong `recent`.
    func close() {
        loadTask?.cancel()
        loadTask = nil
        loading = false
        selectedFile = nil
        scene = nil
        sheet = nil
        selectedParcel = nil
        selectedRegister = nil
        loadError = nil
        updateCompare()
    }

    func choose(_ parcel: CadastralParcel?) {
        selectedParcel = parcel
        selectedRegister = nil
        if let parcel { focus = MapFocus(rect: parcel.bounds, minimum: 30) }
    }

    /// Chạm lên bản đồ: thửa có ranh chứa điểm chạm (thửa nhỏ nhất nếu lồng nhau), không có thì nhãn gần nhất trong
    /// `reach` mét (ngón tay to hơn con trỏ: bản Mac dùng 6 m).
    func pick(at point: MapPoint, reach: Double) {
        guard let sheet else { return }
        let inside = sheet.parcels.filter { !$0.ring.isEmpty && $0.bounds.contains(point) && Self.ring($0.ring, contains: point) }
        if let best = inside.min(by: { ($0.ringArea ?? .infinity) < ($1.ringArea ?? .infinity) }) {
            selectedParcel = selectedParcel == best ? nil : best
        } else {
            let near = sheet.parcels.min { $0.label.distance(to: point) < $1.label.distance(to: point) }
            selectedParcel = near.flatMap { $0.label.distance(to: point) < max(6, reach) ? $0 : nil }
        }
        selectedRegister = nil
    }

    static func ring(_ ring: [MapPoint], contains point: MapPoint) -> Bool {
        var inside = false
        var j = ring.count - 1
        for i in ring.indices {
            let a = ring[i], b = ring[j]
            if (a.y > point.y) != (b.y > point.y), point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x {
                inside.toggle()
            }
            j = i
        }
        return inside
    }

    // MARK: Tra cứu

    /// Tìm ở luồng nền; nil khi chỉ mục chưa có (lần đầu đang dựng).
    func search(_ query: String, commune: String?) async -> [MapSearchHit]? {
        guard let index else { return nil }
        let text = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return [] }
        let merged = isMerged ? self.merged : nil
        return await Task.detached(priority: .userInitiated) { index.search(text, commune: commune, limit: 120, merged: merged) }.value
    }

    func open(_ hit: MapSearchHit) {
        if let file = hit.file, let parcel = hit.parcel {
            open(file) { sheet in
                sheet.parcels.first { $0.number == parcel.number && $0.label == parcel.label }
                    ?? sheet.parcels.first { $0.number == parcel.number }
            }
        } else if let file = hit.file, hit.register == nil {
            // Kết quả là cả tờ ("Tờ 59"): mở tờ, xem cả tờ.
            open(file)
            selectedParcel = nil
            canvas.fitSheet()
        } else if let register = hit.register {
            selectedParcel = nil
            selectedRegister = register
        }
    }

    /// Các dòng sổ cấp giấy của thửa đang chọn (cùng xã, tờ, thửa).
    func registerEntries(for parcel: CadastralParcel) -> [ParcelRegisterEntry] {
        guard let file = selectedFile, let sheetNumber = file.sheet, let index else { return [] }
        let commune = file.commune.precomposedStringWithCanonicalMapping.lowercased()
        return index.registers.filter {
            $0.sheet == sheetNumber && $0.parcels.contains(parcel.number)
                && $0.commune.precomposedStringWithCanonicalMapping.lowercased() == commune
        }
    }

    // MARK: Tờ 2 cấp, so với bộ

    /// Đang xem theo tờ 2 cấp (kho có bộ thuộc bảng quy đổi).
    var isMerged: Bool { merged != nil }

    /// Tờ 2 cấp của tờ đang xem (file nằm thẳng trong thư mục bộ).
    var selectedMerged: MapMergedSheet? {
        guard isMerged, let file = selectedFile else { return nil }
        return merged?.sheet(for: file)
    }

    /// Các bản vẽ khác của tờ 2 cấp đang xem, đem ra so được.
    var compareOptions: [MapMergedSource] {
        guard let sheet = selectedMerged, let file = selectedFile else { return [] }
        return sheet.others(than: file)
    }

    /// Bản vẽ đang so: bản người dùng chọn, không thì bản đầu tiên ở bộ khác; nil khi "Không so sánh".
    var compareSource: MapMergedSource? {
        guard let sheet = selectedMerged, let file = selectedFile else { return nil }
        if let choice = compareChoice { return sheet.others(than: file).first { $0.file.id == choice } }
        return compareOff ? nil : sheet.defaultCompare(for: file)
    }

    /// Chọn bản vẽ để so (nil là "Không so sánh").
    func setCompare(_ id: String?) {
        compareChoice = id
        compareOff = id == nil
        UserDefaults.standard.set(compareOff, forKey: "mapCompareOff")
        updateCompare()
    }

    /// Dựng lại lớp so sánh theo tờ đang xem và bản vẽ đang so (ở nền: tờ chưa có trong chỉ mục thì đọc file).
    private func updateCompare() {
        guard let scene, let source = compareSource else {
            overlayTask?.cancel()
            overlayKey = nil
            overlay = nil
            return
        }
        let key = (file: source.file.id, scene: ObjectIdentifier(scene))
        if let overlayKey, overlayKey.file == key.file, overlayKey.scene == key.scene { return }
        overlayTask?.cancel()
        overlayKey = key
        overlay = nil
        let stored = index?.sheets[source.file.id]
        let url = MapImport.root.appendingPathComponent(source.file.relativePath)
        overlayTask = Task { [weak self] in
            let built = await Task.detached(priority: .userInitiated) { () -> MapOverlay? in
                guard let sheet = try? stored ?? MapSheetReader.index(url: url) else { return nil }
                return MapOverlay(sheet: sheet, scene: scene, name: source.layer, color: source.color)
            }.value
            guard let self, !Task.isCancelled, let current = self.overlayKey, current.file == key.file, current.scene == key.scene
            else { return }
            self.overlay = built
        }
    }

    /// Số tờ của file theo cách xem đang chọn: "Tờ 236" (tờ 2 cấp) hay "Tờ 60"; nil khi file không ra số tờ.
    func sheetTitle(_ file: MapSheetFile?) -> String? {
        guard let file, let sheet = file.sheet else { return nil }
        return "Tờ \(isMerged ? merged?.place(of: file)?.number ?? sheet : sheet)"
    }

    /// Dòng tờ đủ: tờ 2 cấp kèm nguồn ("Tờ 236 · Đan Hội 60 · Đan Hội-Ở"), không thì tờ cũ và xã.
    func sheetCaption(_ file: MapSheetFile?) -> String? {
        guard let file else { return nil }
        if isMerged, let place = merged?.place(of: file) {
            return ["Tờ \(place.number)", place.origin, place.layerNote ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
        }
        let text = [file.sheet.map { "Tờ \($0)" } ?? file.title, file.commune].filter { !$0.isEmpty }.joined(separator: " · ")
        return text.isEmpty ? nil : text
    }

    /// Số tờ của dòng sổ theo cách xem đang chọn.
    func registerSheet(_ entry: ParcelRegisterEntry) -> String {
        guard let sheet = entry.sheet else { return "?" }
        return String(isMerged ? merged?.number(commune: entry.commune, sheet: sheet) ?? sheet : sheet)
    }

    // MARK: Danh sách tờ

    struct Commune: Identifiable {
        var id: String { key }
        /// Tên thư mục xã như trên đĩa ("" là các tờ nằm thẳng ở gốc).
        let key: String
        let name: String
        /// Tờ nằm thẳng trong thư mục xã.
        let sheets: [MapSheetFile]
        /// Tờ trong thư mục con, theo thư mục.
        let folders: [(name: String, files: [MapSheetFile])]
    }

    var communes: [Commune] {
        let grouped = Dictionary(grouping: files, by: \.commune)
        let names = grouped.keys.sorted {
            $0.isEmpty != $1.isEmpty ? !$0.isEmpty : $0.localizedStandardCompare($1) == .orderedAscending
        }
        return names.map { name in
            let all = grouped[name] ?? []
            let main = all.filter { $0.folder.isEmpty }
            let nested = Dictionary(grouping: all.filter { !$0.folder.isEmpty }, by: \.folder)
            let folders = nested.keys.sorted { $0.localizedStandardCompare($1) == .orderedAscending }.map { ($0, nested[$0] ?? []) }
            return Commune(key: name, name: name.isEmpty ? "Ngoài thư mục xã" : name, sheets: main, folders: folders)
        }
    }
}

struct MapProgress: Equatable {
    var done: Int
    var total: Int
}

/// Yêu cầu đưa một khung (toạ độ file) vào giữa màn hình; mỗi yêu cầu một mã để chỉ áp một lần.
struct MapFocus: Equatable {
    let id = UUID()
    let rect: MapRect
    var minimum: Double = 30
}
