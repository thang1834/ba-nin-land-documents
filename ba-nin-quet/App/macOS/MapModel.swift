import AppKit
import Foundation
import SmartDocCore

/// Trạng thái của khu Bản đồ: thư mục bản đồ, danh mục tờ, chỉ mục tra cứu (dựng ở nền, nhớ qua lần mở sau), tờ đang xem
/// và thửa đang chọn. Không ghi gì vào thư mục bản đồ: file .dgn và sổ Excel chỉ được đọc.
///
/// Cách xem tờ 2 cấp (`MapMergedCatalog`, như web): danh sách là tờ sau sáp nhập, tờ có bản vẽ ở bộ khác thì vẽ chồng bộ ấy
/// để so (`overlay`, "So với bộ" của web; mặc định bộ khác đầu tiên, chọn "Không so sánh" thì nhớ cho các tờ sau).
@MainActor
final class MapModel: ObservableObject {
    static let shared = MapModel()

    /// Thư mục gốc chứa các thư mục xã (mỗi xã một thư mục .dgn) và sổ cấp giấy `<xã>.xlsx`.
    @Published private(set) var root: URL?
    @Published private(set) var files: [MapSheetFile] = [] {
        didSet {
            guard files != oldValue else { return }
            merged = MapMergedCatalog(files: files)
            updateCompare()
        }
    }
    /// Tờ 2 cấp của các thư mục bộ trong thư mục bản đồ; nil khi không thư mục nào thuộc bảng quy đổi.
    @Published private(set) var merged: MapMergedCatalog?
    /// Lớp bộ so sánh đang vẽ chồng lên tờ đang xem.
    @Published private(set) var overlay: MapOverlay?
    /// Bản vẽ người dùng chọn để so cho tờ đang xem; nil là bộ khác đầu tiên.
    @Published private(set) var compareChoice: String?
    /// Người dùng chọn "Không so sánh": nhớ cho các tờ sau, như web.
    @Published private(set) var compareOff = UserDefaults.standard.bool(forKey: "mapCompareOff")
    @Published private(set) var index: MapSearchIndex?
    /// Tiến độ dựng chỉ mục lần đầu hay khi có tờ đổi; nil khi xong.
    @Published private(set) var indexing: (done: Int, total: Int)?
    /// Tờ đang xem; nhớ qua lần mở app sau (`reopenLastSheet`).
    @Published private(set) var selectedFile: MapSheetFile? {
        didSet { if let id = selectedFile?.id, id != oldValue?.id { UserDefaults.standard.set(id, forKey: Self.lastSheetKey) } }
    }
    @Published private(set) var scene: MapScene?
    @Published private(set) var sheet: CadastralSheetIndex?
    @Published private(set) var loading = false
    @Published private(set) var loadError: String?
    @Published private(set) var selectedParcel: CadastralParcel?
    /// Dòng sổ được chọn từ kết quả tìm mà chưa thấy thửa trên bản đồ.
    @Published private(set) var selectedRegister: ParcelRegisterEntry?
    @Published private(set) var focus: MapFocus?
    @Published var searchText = "" { didSet { if searchText != oldValue { scheduleSearch() } } }
    @Published private(set) var results: [MapSearchHit] = []
    @Published var darkBackground = UserDefaults.standard.bool(forKey: "mapDarkBackground") {
        didSet { UserDefaults.standard.set(darkBackground, forKey: "mapDarkBackground") }
    }
    /// Ảnh nền dưới bản đồ (Apple hay Google), lưu chung khoá `mapBasemap` với bản iPhone.
    @Published var basemap = MapBasemap.saved {
        didSet { MapBasemap.saved = basemap }
    }
    /// Nét vẽ màu sáng: nền tối như MicroStation, hay ảnh vệ tinh. Có ảnh nền thì nền tối không dùng.
    var drawsDark: Bool { basemap == .none ? darkBackground : basemap.isImagery }
    @Published var showsInspector = UserDefaults.standard.object(forKey: "mapShowsInspector") as? Bool ?? true {
        didSet { UserDefaults.standard.set(showsInspector, forKey: "mapShowsInspector") }
    }
    /// Level đang tắt của tờ đang xem. Mở tờ thì lấy theo file; người dùng bật tắt trong bảng Level.
    @Published var hiddenLevels: Set<Int> = []

    let canvas = MapCanvasController()
    let searchFocus = MapSearchFocus()

    private var indexer: MapIndexer?
    private var indexTask: Task<Void, Never>?
    private var loadTask: Task<Void, Never>?
    private var searchTask: Task<Void, Never>?
    private var overlayTask: Task<Void, Never>?
    /// Bản vẽ của lớp so sánh đang có (hay đang dựng) và cảnh nó dựng theo.
    private var overlayKey: (file: String, scene: ObjectIdentifier)?
    /// Vài tờ vừa xem, để quay lại không phải đọc lại file.
    private var recent: [(id: String, scene: MapScene, sheet: CadastralSheetIndex)] = []
    /// Lần đầu có danh mục tờ sau khi mở app: mở lại tờ xem lần trước.
    private var reopenPending = true

    static let folderKey = "mapFolder"
    private static let lastSheetKey = "mapLastSheet"

    private init() {
        root = Self.savedRoot()
    }

    /// Thư mục đã chọn; chưa chọn thì thử thư mục bản đồ quen của máy này (`~/Documents/jobs/cds_bn/Bản đồ`).
    private static func savedRoot() -> URL? {
        if let path = UserDefaults.standard.string(forKey: folderKey), !path.isEmpty {
            return URL(fileURLWithPath: path, isDirectory: true)
        }
        let guess = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Documents/jobs/cds_bn/Bản đồ", isDirectory: true)
        var isFolder: ObjCBool = false
        return FileManager.default.fileExists(atPath: guess.path, isDirectory: &isFolder) && isFolder.boolValue ? guess : nil
    }

    var isStarted: Bool { indexer != nil }

    /// Gọi khi khu Bản đồ hiện ra: đọc danh mục và chỉ mục đã nhớ, rồi cập nhật các tờ đổi ở nền.
    func start() {
        guard indexer == nil, let root else { return }
        let cache = AppModel.supportRoot.appendingPathComponent("MapIndex", isDirectory: true)
        let indexer = MapIndexer(root: root, cacheFolder: cache, readerVersion: DgnReader.version) { url in
            try MapSheetReader.index(url: url)
        }
        self.indexer = indexer
        if files.isEmpty {
            // Danh mục có ngay để xem tờ trong lúc chỉ mục còn dựng.
            Task.detached(priority: .userInitiated) {
                let scanned = (try? MapCatalog.scan(root: root)) ?? []
                await MainActor.run {
                    if self.root == root, self.files.isEmpty { self.files = scanned }
                    self.reopenLastSheet()
                }
            }
        }
        refreshIndex()
    }

    func refreshIndex() {
        guard let indexer, indexTask == nil else { return }
        let root = self.root
        indexTask = Task { [weak self] in
            let result = await indexer.refresh { done, total in
                Task { @MainActor in MapModel.shared.report(done: done, total: total, root: root) }
            }
            guard let self, self.root == root else { return }
            self.index = result
            self.files = result.files
            self.indexing = nil
            self.indexTask = nil
            if let file = self.selectedFile, let fresh = result.files.first(where: { $0.id == file.id }) {
                self.selectedFile = fresh
                if self.sheet == nil || self.sheet?.parcels.isEmpty == true, let stored = result.sheets[fresh.id] { self.sheet = stored }
            }
            #if DEBUG
            // Chạy thử không cần chạm: `SMARTDOC_MAP_SHEET=<tên tờ>` mở thẳng tờ đó (như `SMARTDOC_TOUR=map` của iPhone).
            if self.selectedFile == nil, let name = ProcessInfo.processInfo.environment["SMARTDOC_MAP_SHEET"],
               let file = result.files.first(where: { $0.title == name }) {
                self.open(file)
            }
            #endif
            self.reopenLastSheet()
            self.scheduleSearch()
        }
    }

    private func report(done: Int, total: Int, root: URL?) {
        guard self.root == root, indexTask != nil else { return }
        indexing = total - done > 0 ? (done, total) : nil
    }

    func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.prompt = "Chọn"
        panel.message = "Chọn thư mục bản đồ"
        if let root { panel.directoryURL = root }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        setRoot(url)
    }

    func setRoot(_ url: URL) {
        guard url.standardizedFileURL != root?.standardizedFileURL else { return }
        UserDefaults.standard.set(url.path, forKey: Self.folderKey)
        indexTask?.cancel()
        indexTask = nil
        loadTask?.cancel()
        reopenPending = false
        root = url
        indexer = nil
        index = nil
        files = []
        indexing = nil
        selectedFile = nil
        scene = nil
        sheet = nil
        selectedParcel = nil
        selectedRegister = nil
        recent = []
        results = []
        updateCompare()
        start()
    }

    func revealRoot() {
        if let root { NSWorkspace.shared.activateFileViewerSelecting([root]) }
    }

    func revealSelectedFile() {
        guard let root, let file = selectedFile else { return }
        NSWorkspace.shared.activateFileViewerSelecting([root.appendingPathComponent(file.relativePath)])
    }

    // MARK: Xem tờ

    func open(_ file: MapSheetFile, then select: ((CadastralSheetIndex) -> CadastralParcel?)? = nil) {
        guard let root else { return }
        // Danh sách bên trái chọn lại đúng tờ đang tải (khi tờ vừa mở từ kết quả tìm): để lần tải ấy chạy tiếp, đừng tải
        // lại mà mất thửa định chọn.
        if selectedFile?.id == file.id, loading, select == nil { return }
        if selectedFile?.id == file.id, scene != nil, let sheet {
            if let select, let parcel = select(sheet) { choose(parcel) }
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
            if let select, let parcel = select(cached.sheet) { choose(parcel) }
            return
        }
        scene = nil
        sheet = nil
        updateCompare()
        loading = true
        let url = root.appendingPathComponent(file.relativePath)
        let stored = index?.sheets[file.id]
        loadTask = Task { [weak self] in
            let result = await Task.detached(priority: .userInitiated) { () -> Result<(MapScene, CadastralSheetIndex), Error> in
                do {
                    let read = try MapSheetReader.read(url: url, index: stored == nil)
                    let scene = MapScene(drawing: read.drawing)
                    return .success((scene, stored ?? read.index ?? CadastralSheetIndex(parcels: [], bounds: read.drawing.bounds)))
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
                if self.recent.count > 4 { self.recent.removeLast() }
                self.updateCompare()
                if let select, let parcel = select(sheet) { self.choose(parcel) }
            case .failure(let error):
                self.loadError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            }
        }
    }

    /// Mở lại tờ xem lần trước, một lần sau khi mở app, khi người dùng chưa mở tờ nào.
    private func reopenLastSheet() {
        guard reopenPending, !files.isEmpty else { return }
        reopenPending = false
        guard selectedFile == nil, let id = UserDefaults.standard.string(forKey: Self.lastSheetKey),
              let file = files.first(where: { $0.id == id }) else { return }
        open(file)
    }

    func choose(_ parcel: CadastralParcel?) {
        selectedParcel = parcel
        selectedRegister = nil
        if let parcel { focus = MapFocus(rect: parcel.bounds, minimum: 40) }
    }

    /// Bấm lên bản đồ: thửa có ranh chứa điểm bấm (thửa nhỏ nhất nếu lồng nhau), không có thì nhãn gần nhất trong 6 m.
    func pick(at point: MapPoint) {
        guard let sheet else { return }
        let inside = sheet.parcels.filter { !$0.ring.isEmpty && $0.bounds.contains(point) && Self.ring($0.ring, contains: point) }
        if let best = inside.min(by: { ($0.ringArea ?? .infinity) < ($1.ringArea ?? .infinity) }) {
            selectedParcel = best
            selectedRegister = nil
            return
        }
        let near = sheet.parcels.min { $0.label.distance(to: point) < $1.label.distance(to: point) }
        selectedParcel = near.flatMap { $0.label.distance(to: point) < 6 ? $0 : nil }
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

    private func scheduleSearch() {
        searchTask?.cancel()
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty, let index else {
            results = []
            return
        }
        let commune = selectedFile?.commune
        let merged = isMerged ? self.merged : nil
        searchTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(120))
            guard !Task.isCancelled else { return }
            let hits = await Task.detached(priority: .userInitiated) { index.search(query, commune: commune, merged: merged) }.value
            guard let self, !Task.isCancelled, self.searchText.trimmingCharacters(in: .whitespacesAndNewlines) == query else { return }
            self.results = hits
        }
    }

    var isSearching: Bool { !searchText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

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
        let commune = file.commune.precomposedStringWithCanonicalMapping
        return index.registers.filter {
            $0.sheet == sheetNumber && $0.parcels.contains(parcel.number)
                && $0.commune.precomposedStringWithCanonicalMapping == commune
        }
    }

    /// Mở khu Quét hồ sơ với ô tìm là số seri, để xem bản quét GCN của thửa nếu đã quét.
    func findScan(serial: String) {
        let app = AppModel.shared
        app.setMode(.scan)
        app.searchText = serial
    }

    // MARK: Tờ 2 cấp, so với bộ

    /// Danh sách theo tờ 2 cấp: thư mục bản đồ có bộ thuộc bảng quy đổi (không có thì danh sách theo thư mục như cũ).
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

    /// Bản vẽ đang so: bản người dùng chọn, không thì bản đầu tiên ở bộ khác bộ của tờ đang xem (bản cùng bộ chỉ so khi
    /// chọn tay); nil khi "Không so sánh".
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
        guard let root, let scene, let source = compareSource else {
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
        let url = root.appendingPathComponent(source.file.relativePath)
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

    /// Dòng tờ của thửa / tờ đang xem: tờ 2 cấp kèm nguồn ("Tờ 236 · Đan Hội 60 · Đan Hội-Ở"), không thì tờ cũ và xã.
    func sheetCaption(_ file: MapSheetFile?) -> String {
        guard let file else { return "" }
        if isMerged, let place = merged?.place(of: file) {
            return ["Tờ \(place.number)", place.origin, place.layerNote ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
        }
        return [file.sheet.map { "Tờ \($0)" } ?? file.title, file.commune].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Số tờ của dòng sổ theo cách xem đang chọn.
    func registerSheet(_ entry: ParcelRegisterEntry) -> String {
        guard let sheet = entry.sheet else { return "?" }
        return String(isMerged ? merged?.number(commune: entry.commune, sheet: sheet) ?? sheet : sheet)
    }

    // MARK: Danh sách tờ ở thanh bên

    struct Commune: Identifiable {
        var id: String { name }
        let name: String
        /// Tờ nằm thẳng trong thư mục xã.
        let sheets: [MapSheetFile]
        /// Tờ trong thư mục con, theo thư mục.
        let folders: [(name: String, files: [MapSheetFile])]
    }

    var communes: [Commune] {
        let grouped = Dictionary(grouping: files, by: \.commune)
        // File nằm thẳng ở thư mục gốc (bản đồ cả xã) xếp cuối.
        let names = grouped.keys.sorted {
            $0.isEmpty != $1.isEmpty ? !$0.isEmpty : $0.localizedStandardCompare($1) == .orderedAscending
        }
        return names.map { name in
            let all = grouped[name] ?? []
            let main = all.filter { $0.folder.isEmpty }
            let nested = Dictionary(grouping: all.filter { !$0.folder.isEmpty }, by: \.folder)
            let folders = nested.keys.sorted { $0.localizedStandardCompare($1) == .orderedAscending }.map { ($0, nested[$0] ?? []) }
            return Commune(name: name.isEmpty ? "Ngoài thư mục xã" : name, sheets: main, folders: folders)
        }
    }
}
