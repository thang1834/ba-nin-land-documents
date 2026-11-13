import AppKit
import Foundation
import SmartDocCore

/// Trạng thái của khu Bản đồ: thư mục bản đồ, danh mục tờ, chỉ mục tra cứu (dựng ở nền, nhớ qua lần mở sau), tờ đang xem
/// và thửa đang chọn. Không ghi gì vào thư mục bản đồ: file .dgn và sổ Excel chỉ được đọc.
@MainActor
final class MapModel: ObservableObject {
    static let shared = MapModel()

    /// Thư mục gốc chứa các thư mục xã (mỗi xã một thư mục .dgn) và sổ cấp giấy `<xã>.xlsx`.
    @Published private(set) var root: URL?
    @Published private(set) var files: [MapSheetFile] = []
    @Published private(set) var index: MapSearchIndex?
    /// Tiến độ dựng chỉ mục lần đầu hay khi có tờ đổi; nil khi xong.
    @Published private(set) var indexing: (done: Int, total: Int)?
    @Published private(set) var selectedFile: MapSheetFile?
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
    @Published var showsInspector = true
    /// Level đang tắt của tờ đang xem. Mở tờ thì lấy theo file; người dùng bật tắt trong bảng Level.
    @Published var hiddenLevels: Set<Int> = []

    let canvas = MapCanvasController()
    let searchFocus = MapSearchFocus()

    private var indexer: MapIndexer?
    private var indexTask: Task<Void, Never>?
    private var loadTask: Task<Void, Never>?
    private var searchTask: Task<Void, Never>?
    /// Vài tờ vừa xem, để quay lại không phải đọc lại file.
    private var recent: [(id: String, scene: MapScene, sheet: CadastralSheetIndex)] = []

    static let folderKey = "mapFolder"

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
            CadastralIndex.build(try DgnReader.read(url: url))
        }
        self.indexer = indexer
        if files.isEmpty {
            // Danh mục có ngay để xem tờ trong lúc chỉ mục còn dựng.
            Task.detached(priority: .userInitiated) {
                let scanned = (try? MapCatalog.scan(root: root)) ?? []
                await MainActor.run { if self.root == root, self.files.isEmpty { self.files = scanned } }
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
        panel.message = "Chọn thư mục chứa các thư mục xã có file bản đồ .dgn"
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
        selectedFile = file
        selectedParcel = nil
        selectedRegister = nil
        loadError = nil
        if let cached = recent.first(where: { $0.id == file.id }) {
            scene = cached.scene
            hiddenLevels = cached.scene.hiddenLevels
            sheet = cached.sheet
            if let select, let parcel = select(cached.sheet) { choose(parcel) }
            return
        }
        scene = nil
        sheet = nil
        loading = true
        let url = root.appendingPathComponent(file.relativePath)
        let stored = index?.sheets[file.id]
        loadTask = Task { [weak self] in
            let result = await Task.detached(priority: .userInitiated) { () -> Result<(MapScene, CadastralSheetIndex), Error> in
                do {
                    let drawing = try DgnReader.read(url: url)
                    let scene = MapScene(drawing: drawing)
                    return .success((scene, stored ?? CadastralIndex.build(drawing)))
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
                if let select, let parcel = select(sheet) { self.choose(parcel) }
            case .failure(let error):
                self.loadError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            }
        }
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
        searchTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(120))
            guard !Task.isCancelled else { return }
            let hits = await Task.detached(priority: .userInitiated) { index.search(query, commune: commune) }.value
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
