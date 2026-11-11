import AppKit
import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Bước quét hiện tại. Đích được chốt ngay lúc bắt đầu, không theo lô đang chọn.
enum ScanStep: Equatable {
    case idle
    case gt(batchID: UUID, caseID: UUID)
    /// Đã có GT, chờ quét GCN.
    case gcn(batchID: UUID, caseID: UUID)
    /// `page` là trang lúc người dùng chọn quét lại, đi theo bản quét tới tận lúc thay trang.
    case recapture(batchID: UUID, caseID: UUID, kind: DocumentKind, page: PageRecord)
}

/// Bản quét đã nhận nhưng chưa lưu được; giữ lại để thử lại.
struct FailedScan: Identifiable {
    let id = UUID()
    let pages: [PagePayload]
    let target: ScanTarget
    let sources: [URL]
    /// Bản đã đọc của từng file nguồn, để lưu xong chỉ xóa đúng bản đó.
    var versions: [URL: FileVersion] = [:]
}

enum SidebarItem: Hashable {
    case batch(UUID)
    case report(URL)
    case imported(UUID)
}

/// Trang phần xem phải mở khi hiện lại một hồ sơ, dùng một lần rồi bỏ.
enum PageFocus: Equatable {
    case last(caseID: UUID, kind: DocumentKind)
    /// Đúng trang này, ví dụ trang vừa chụp lại trên bàn.
    case page(caseID: UUID, kind: DocumentKind, pageID: UUID)
}

struct OpenedLot: Identifiable {
    var id: URL { folder }
    let folder: URL
    var name: String
    var report: BatchReport
    /// Thư mục giải nén tạm từ ZIP; nil nếu mở trực tiếp thư mục của người dùng.
    var temporary: Bool
    var verified = 0
    var verifying = false
    /// Nằm trong thư viện dữ liệu cũ: giữ lâu dài, xem được cả PDF rời.
    var isImported = false

    /// Mã của PDF rời trong danh sách. Mã hồ sơ viết hoa, không trùng được tiền tố này.
    static func looseID(_ name: String) -> String { "pdf-roi:" + name }

    /// File ứng với mã đang chọn, nếu đó là PDF rời trong báo cáo.
    func looseFile(_ id: String?) -> URL? {
        guard let id, report.otherFiles.contains(where: { Self.looseID($0) == id }) else { return nil }
        return folder.appendingPathComponent(String(id.dropFirst(Self.looseID("").count)))
    }
}

struct GTCaseID: Identifiable, Hashable, Sendable {
    let batchID: UUID
    let caseID: UUID
    var id: Self { self }
}

/// Hồ sơ có GT dùng lại được.
struct GTSource: Identifiable, Hashable, Sendable {
    var id: GTCaseID { GTCaseID(batchID: batchID, caseID: caseID) }
    let batchID: UUID
    let caseID: UUID
    let name: String
    let pageCount: Int
    /// Tên lô, chỉ có khi nguồn ở lô khác.
    let otherBatch: String?
    /// GT lúc liệt kê, để hàng cũ không bằng hàng mới sau khi chụp lại và `copyGT` từ chối bản đã đổi.
    /// Nil khi không chốt nguồn.
    var pages: [PageRecord]? = nil

    var title: String {
        let base = "\(name) (GT \(pageCount) trang)"
        return otherBatch.map { "\(base), lô \(DayGroup.label(for: $0))" } ?? base
    }
}

/// Trang đang mở trong Cắt lại.
struct CropTarget: Identifiable {
    var id: UUID { page.id }
    let batchID: UUID
    let caseID: UUID
    let kind: DocumentKind
    let page: PageRecord
}

struct CropDraft {
    let image: CGImage
    let analysis: CropAnalysis
}

struct AppAlert: Identifiable {
    let id = UUID()
    let title: String
    let message: String
    var exportCase: (batchID: UUID, caseID: UUID)?
    /// Trang không đọc được khi dựng PDF. Giữ bản ghi trang để mở đúng trang đó, không theo vị trí.
    var exportPage: (kind: DocumentKind, number: Int, page: PageRecord)?
    /// File trong thư mục nhận đã gây ra lỗi này. Bản thay thế đọc được thì lỗi không còn đúng nữa.
    var inboxSource: URL?
}

/// Giọng của thông báo nổi: việc đã xong (dấu tích), hay lời nhắn cần đọc như đang làm, chưa làm được, cần kiểm tra lại.
enum NoticeTone {
    case done, info
}

struct ExportPrompt: Identifiable {
    let id = UUID()
    let title: String
    let message: String
    let confirm: String
    let action: () -> Void
}

/// Hai khu làm việc tách hẳn nhau trong cùng một giao diện: quét hồ sơ GCN như trước nay, và Đăng ký đất đai (đơn của
/// người chưa có GCN). Mỗi khu có lô theo ngày riêng (`Batch.kind`), danh sách riêng, xuất riêng.
enum WorkMode: String, CaseIterable, Identifiable {
    case scan
    case landForm

    var id: String { rawValue }
    var title: String { self == .scan ? "Quét hồ sơ" : "Đăng ký đất đai" }
    /// Loại lô của khu này trong kho.
    var batchKind: BatchKind? { self == .scan ? nil : .landForm }
}

@MainActor
final class AppModel: ObservableObject {
    static let shared = AppModel()

    /// Khu đang làm. `batches` vẫn chứa mọi lô của kho (thao tác nền theo mã lô chạy đúng dù đang ở khu nào); nơi nào
    /// liệt kê lô cho người dùng thì lọc theo khu qua `modeBatches`.
    @Published var mode: WorkMode = WorkMode(rawValue: UserDefaults.standard.string(forKey: "workMode") ?? "") ?? .scan
    @Published var batches: [Batch] = []
    /// Các lô của khu đang làm.
    var modeBatches: [Batch] { batches.filter { $0.kind == mode.batchKind } }
    @Published var damagedCount = 0
    @Published var lots: [OpenedLot] = []
    @Published var multipleRows: Set<DocumentRow> = []
    @Published var rowToReveal: DocumentRow?
    @Published var selection: SidebarItem? {
        didSet {
            guard selection != oldValue else { return }
            rowToReveal = nil
            multipleRows = []
            originalPreviewPage = nil
            selectedCase = nil
            selectedReportCase = nil
            searchDocument = nil
            if case .imported(let id) = selection { prepareImportedLot(id) }
        }
    }
    @Published var selectedCase: UUID? {
        didSet {
            guard selectedCase != oldValue else { return }
            originalPreviewPage = nil
            if selectedCase != nil && !multipleRows.isEmpty { multipleRows = [] }
            viewedKind = currentCase?.preferredKind ?? .gcn
        }
    }
    /// Nằm ở đây vì trang chi tiết chưa tồn tại khi bản quét đầu tiên của lô về tới.
    @Published var viewedKind: DocumentKind = .gcn {
        didSet { if viewedKind != oldValue { originalPreviewPage = nil } }
    }
    /// Trang đang tạm xem bản trước khi căn mép. Chỉ đổi phần xem: không lưu, file xuất vẫn theo bản đã căn.
    @Published var originalPreviewPage: UUID?
    /// Trang đang xem có bị căn mép khi xuất. Khác với `keepsFullPage`, lựa chọn lưu trong lô.
    @Published private(set) var autoFittedPage: UUID?
    @Published var selectedReportCase: String? {
        didSet {
            guard selectedReportCase != oldValue else { return }
            if selectedReportCase != nil && !multipleRows.isEmpty { multipleRows = [] }
            searchDocument = nil
            if let item = currentLot?.report.cases.first(where: { $0.id == selectedReportCase }) {
                if item.gt == nil { reportKind = .gcn }
                else if item.gcn == nil { reportKind = .gt }
            }
        }
    }
    @Published var reportKind: DocumentKind = .gcn
    @Published var searchText = "" {
        didSet {
            guard oldValue != searchText else { return }
            multipleRows = []
            if isSearching { searchDocument = nil }
        }
    }
    @Published var searchDocument: DocumentSearchResult?
    var isSearching: Bool { !searchText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    @Published var step: ScanStep = .idle
    @Published var notice: String?
    /// Đi cùng `notice`, để lời nhắn về việc chưa xong không mang dấu tích.
    @Published private(set) var noticeTone = NoticeTone.done
    @Published var alert: AppAlert?
    @Published var prompt: ExportPrompt?
    @Published var isExporting = false
    @Published var importedLots: [ImportedLot] = [] { didSet { importedSearchIndex.update(to: importedLots) } }
    let importedSearchIndex = ImportedSearchIndex()
    @Published var damagedImportCount = 0
    /// Lý do chưa dùng được thư viện. Lần nhập sau tự thử lại.
    @Published var libraryProblem: String?
    @Published var isImporting = false
    @Published var importProgress = 0.0
    /// Báo cáo của lô đã nhập, dựng khi mở lần đầu vì phải đọc từng PDF.
    @Published private(set) var importedReports: [UUID: OpenedLot] = [:]
    private var loadingImports: [UUID: ImportedLot] = [:]
    @Published private(set) var importErrors: [UUID: String] = [:]
    @Published var exportProgress = 0.0
    @Published var isReceiving = false
    /// Bản quét chưa lưu được, theo thứ tự về. Chỉ bị bỏ khi thử lại thành công hoặc người dùng bỏ.
    @Published var failedScans: [FailedScan] = []
    /// Đang cài cập nhật: không mở lượt quét mới và tạm giữ file trong thư mục nhận.
    @Published var updateInProgress = false
    /// Đang tải lên Drive: không thay app giữa chừng.
    @Published var uploadInProgress = false
    @Published var previewVersion = 0
    /// Chỉ áp dụng cho lượt quét mới. Trang đã lưu không tự đổi.
    @Published var autoEnhance = UserDefaults.standard.bool(forKey: "autoEnhance") {
        didSet { UserDefaults.standard.set(autoEnhance, forKey: "autoEnhance") }
    }
    /// Đợt chụp trên bàn đang mở.
    @Published private(set) var desk: DeskSession?
    /// Nhận ảnh từ nhiều iPhone qua Wi-Fi nội bộ; nil khi chưa bật.
    @Published private(set) var phoneLink: PhoneLinkHub?
    /// Hồ sơ mà lượt đọc gần nhất hỏng vì bộ đọc chữ của macOS, không phải vì bìa: lời nhắc phải nói đúng lý do.
    /// Chỉ trong bộ nhớ; mở lại app là hết, vì lúc đó bộ đọc chữ cũng đã chạy lại.
    @Published private(set) var engineFailedCases: Set<UUID> = []
    /// Lần gần nhất nhắc khởi động lại vì bộ đọc chữ trong app hỏng, để không nhắc ở mọi hồ sơ.
    private var engineNoticeAt: Date?
    /// Trang của đợt chụp đang xem lớn, phủ lên cả cửa sổ để bấm ra ngoài là đóng (sheet không cho vậy).
    @Published var deskPreview: UUID?
    /// Trang của đợt chụp đang cắt lại. Ở model để cả bảng hồ sơ lẫn bản xem lớn mở cùng một bảng cắt.
    @Published var deskCrop: CropTarget?
    /// Trang cần mở khi phần xem hiện lại, ví dụ trang cuối vừa chụp trên bàn. Dùng một lần.
    @Published var pageFocus: PageFocus?
    /// Chỗ đang xem lúc mở camera, để Kết thúc mà chưa chụp gì thì trả về đúng chỗ đó.
    private var deskReturn: (selection: SidebarItem?, caseID: UUID?, kind: DocumentKind)?
    /// Trang cuối đã lưu trong đợt chụp này, để Kết thúc mở đúng hồ sơ và trang đó.
    /// `pageID` khi ảnh cuối là chụp lại một trang: về đúng trang ấy thay vì trang cuối.
    private var deskLastSaved: (batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID?)?
    /// Camera mở từ nút Quét lại trang ở cửa sổ chính: chụp xong trang ấy là tự đóng, đóng mà chưa chụp là thôi quét lại.
    private var deskOpenedForRetake: UUID?
    /// False khi kiểm thử truyền nguồn ảnh giả: không mở camera, không hỏi quyền.
    private(set) var deskUsesCamera = true

    let store: BatchStore
    let library: ImportLibrary
    /// Tên người đọc được trên giấy tờ, để tìm hồ sơ theo tên.
    let holderNames: HolderNameCatalog
    lazy var deskCamera = DeskCameraController()
    private let openedRoot: URL
    private let ocrQueue = OperationQueue()
    private var noticeTask: Task<Void, Never>?
    private var receiveChain: Task<Void, Never>?
    private var pendingReceives = 0 { didSet { isReceiving = pendingReceives > 0 } }
    /// Bản lỗi đã vào hàng đợi, để bấm Thử lại nhiều lần không lưu một bản thành nhiều hồ sơ.
    private var queuedFailedScans: Set<UUID> = []
    /// Bản lỗi đang ghi xuống đĩa. Lúc này không bỏ được vì có thể đã lưu xong.
    @Published private(set) var savingFailedScan: UUID?
    /// Bản từ thư mục nhận đang trong hàng đợi. Đổi thư mục rồi quay lại vẫn nhận ra, không nhận lần nữa.
    private var inboxInFlight: Set<InboxFile> = []
    /// Bản đã lưu nhưng còn nằm lại vì thư mục nhận chỉ đọc. Nằm ở đây để sống qua các lần đổi watcher.
    private var savedInboxFiles: Set<InboxFile> = []
    private var inbox: InboxWatcher?
    private var scanRequestedAt: Date?
    /// Lựa chọn làm rõ chốt lúc mở camera, cùng lúc với đích quét.
    private var armedEnhance: Bool?
    /// Đích kế tiếp của từng lô khi màn hình đã rời lô đó, để các bản còn trong hàng đợi vẫn ghép đúng hồ sơ.
    private var laneTargets: [UUID: ScanTarget] = [:]
    /// Đích chốt lúc mở camera. Đổi lô hay đổi bước sau đó không chuyển hướng bản quét đang về.
    @Published private(set) var armed: ScanTarget?

    /// Đang quét, xuất lô, hoặc còn bản quét chưa lưu được: không được thay app lúc này.
    var isBusy: Bool {
        isExporting || isImporting || isReceiving || uploadInProgress || step != .idle || !failedScans.isEmpty || cameraMayBeOpen || desk != nil
    }

    var failedScan: FailedScan? { failedScans.first }

    /// App không biết khi nào người dùng hủy trên iPhone, nên sau khi mở menu quét thì coi camera
    /// có thể đang mở trong 10 phút, hoặc đến khi bản quét về.
    private var cameraMayBeOpen: Bool {
        scanRequestedAt.map { Date().timeIntervalSince($0) < 600 } ?? false
    }

    /// Đang chờ bản quét từ iPhone. App không biết khi nào người dùng hủy trên iPhone, nên có nút Hủy chờ.
    var awaitingScan: Bool { armed != nil && cameraMayBeOpen }

    /// Gọi lúc mở camera. `first` là loại giấy quét trước của hồ sơ mới.
    func noteScanRequested(first kind: DocumentKind = .gcn) {
        scanRequestedAt = Date()
        UserDefaults.standard.set(false, forKey: Self.lastCaptureDeskKey)
        armedEnhance = autoEnhance
        switch step {
        case .idle:
            armed = currentBatch.map { kind == .gt ? .newCaseFromGT(batchID: $0.id) : .newCase(batchID: $0.id) }
        case .gt(let batchID, let caseID):
            armed = .gt(batchID: batchID, caseID: caseID)
        case .gcn(let batchID, let caseID):
            armed = .gcn(batchID: batchID, caseID: caseID)
        case .recapture:
            armed = stepTarget
        }
    }

    func cancelWaiting() {
        armed = nil
        armedEnhance = nil
        scanRequestedAt = nil
    }

    static var supportRoot: URL {
        if let custom = ProcessInfo.processInfo.environment["SMARTDOC_ROOT"] {
            return URL(fileURLWithPath: custom)
        }
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("SmartDocScanner")
    }

    private init() {
        let root = Self.supportRoot
        openedRoot = root.appendingPathComponent("Opened")
        store = try! BatchStore(root: root.appendingPathComponent("Batches"))
        library = ImportLibrary(root: root.appendingPathComponent("Imported"))
        holderNames = HolderNameCatalog(index: HolderNameIndex(url: root.appendingPathComponent("Names.json")), store: store, library: library)
        ocrQueue.maxConcurrentOperationCount = 2
        ocrQueue.qualityOfService = .userInitiated
        // Bản giải nén tạm của ZIP không giữ qua lần mở sau.
        try? FileManager.default.removeItem(at: openedRoot)
        try? FileManager.default.createDirectory(at: openedRoot, withIntermediateDirectories: true)
        var url = openedRoot
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? url.setResourceValues(values)
        Task { await self.reload(selectCurrent: true) }
        Task { await self.reloadLibrary() }
        followInbox()
        holderNames.follow(self)
    }

    // MARK: Lô

    var exportFolder: URL {
        get {
            if let path = UserDefaults.standard.string(forKey: "exportFolder") { return URL(fileURLWithPath: path) }
            return FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("SmartDoc")
        }
        set {
            UserDefaults.standard.set(newValue.path, forKey: "exportFolder")
            followInbox()
            objectWillChange.send()
        }
    }

    /// Thư mục dự phòng: quét bằng menu Finder vào đây, file tự vào app.
    var inboxFolder: URL { exportFolder.appendingPathComponent("Nhận từ iPhone") }

    /// Thư mục nhận đi theo thư mục xuất. File còn ở thư mục cũ giữ nguyên, không nhận nữa.
    private func followInbox() {
        let folder = inboxFolder
        guard inbox?.folder.standardizedFileURL != folder.standardizedFileURL else { return }
        inbox?.stop()
        inbox = InboxWatcher(folder: folder) { [weak self] url, version in self?.receiveFromInbox(url, version) ?? .busy }
    }

    var currentBatch: Batch? {
        guard case .batch(let id) = selection else { return nil }
        return batches.first { $0.id == id }
    }

    var currentLotIndex: Int? {
        guard case .report(let url) = selection else { return nil }
        return lots.firstIndex { $0.folder == url }
    }

    /// Lô đang xem, mở tạm hoặc đã nhập.
    var currentLot: OpenedLot? {
        if let index = currentLotIndex { return lots[index] }
        if case .imported(let id) = selection { return importedReports[id] }
        return nil
    }

    var currentCase: CaseRecord? {
        currentBatch?.cases.first { $0.id == selectedCase }
    }

    func reload(selectCurrent: Bool = false) async {
        let result = await store.loadAll()
        batches = result.batches
        damagedCount = result.damaged.count
        if selectCurrent {
            let now = Date()
            if let today = defaultBatch(for: now) {
                selection = .batch(today.id)
            } else {
                await createBatch(name: Naming.batchName(for: now))
            }
            resumePendingReadings()
        }
    }

    private func createBatch(name: String) async {
        do {
            let batch = try await store.createBatch(name: name, kind: mode.batchKind)
            batches.insert(batch, at: 0)
            searchText = ""
            selection = .batch(batch.id)
        } catch { show(error) }
    }

    func newBatch() {
        Task {
            // So theo ngày: lô cũ `4.11.26` đã chiếm tên `04.11.26`, và `4.11.26-2` đã chiếm số 2.
            var name = Naming.batchName(for: Date())
            let day = Naming.batchDate(from: name)
            let sameDay = batches.map(\.name).filter { Naming.batchDate(from: $0) == day }
            if !sameDay.isEmpty {
                var n = 2
                while sameDay.contains(where: { $0.hasSuffix("-\(n)") }) { n += 1 }
                name = "\(name)-\(n)"
            }
            await createBatch(name: name)
        }
    }

    /// Nhận bản mới của một lô sau khi kho đã ghi.
    func replace(_ batch: Batch) {
        if let i = batches.firstIndex(where: { $0.id == batch.id }) { batches[i] = batch }
        previewVersion += 1
    }

    /// Đổi khu làm việc. KHUNG TỐI THIỂU: phần giao diện hoàn thiện (nhớ lựa chọn, chọn lô hôm nay của khu mới hoặc tạo
    /// mới, khu đi theo lô đang chọn, lọc danh sách ngày theo khu).
    func setMode(_ wanted: WorkMode) {
        guard wanted != mode else { return }
        mode = wanted
        UserDefaults.standard.set(wanted.rawValue, forKey: "workMode")
    }

    func rename(batch: Batch, to name: String) {
        Task {
            do { replace(try await store.renameBatch(batch.id, name: name)) } catch { show(error) }
        }
    }

    func delete(batch: Batch) {
        Task {
            do {
                try await store.deleteBatch(batch.id)
                batches.removeAll { $0.id == batch.id }
                if case .batch(batch.id) = selection { selection = batches.first.map { .batch($0.id) } }
                switch step {
                case .gt(batch.id, _), .gcn(batch.id, _), .recapture(batch.id, _, _, _): step = .idle
                default: break
                }
            } catch { show(error) }
        }
    }

    // MARK: Nhận bản quét

    func cancelStep() {
        step = .idle
        cancelWaiting()
    }

    /// Nhận từ Continuity Camera. Pasteboard phải đọc ngay trong lời gọi.
    func receive(pasteboard: NSPasteboard) -> Bool {
        do {
            receive(pages: try ScanImport.payloads(from: pasteboard), autoOrient: true)
            return true
        } catch {
            show(error)
            return false
        }
    }

    func receive(files: [URL]) {
        do {
            receive(pages: try files.flatMap { try ScanImport.payloads(fromFile: $0) }, autoOrient: false)
        } catch { show(error) }
    }

    /// Nhập thủ công luôn dùng đích của nút đã bấm. Camera và thư mục nhận có thể đang chờ hồ sơ khác.
    func addDocumentFiles(_ files: [URL], batchID: UUID, caseID: UUID?, kind: DocumentKind) {
        guard !files.isEmpty, !updateInProgress else { return }
        let previous = receiveChain
        let enhance = autoEnhance
        let originalSelection = selectedCase
        say("Đang đọc \(files.count) file \(kind.rawValue)…", tone: .info)
        pendingReceives += 1
        receiveChain = Task {
            defer {
                pendingReceives -= 1
                if pendingReceives == 0 { laneTargets.removeAll() }
            }
            await previous?.value
            do {
                let pages = try await Task.detached(priority: .userInitiated) {
                    try files.flatMap { url in
                        do { return try ScanImport.payloads(fromFile: url) }
                        catch { throw FileReadError(name: url.lastPathComponent, reason: error.localizedDescription) }
                    }
                }.value
                let (prepared, blocked) = await preparePages(pages, autoOrient: false, enhance: enhance)
                // addPages chốt mọi trang một lần. GT dùng lại có thể bổ sung vào bản sao của riêng hồ sơ này.
                let (batch, id) = try await store.addPages(batchID: batchID, caseID: caseID, kind: kind, images: prepared.map { $0.suited(to: kind) })
                replace(batch)
                let saved = batch.cases.first { $0.id == id }
                let target: ScanTarget = kind == .gcn ? .gcn(batchID: batchID, caseID: id) : .gt(batchID: batchID, caseID: id)
                // Đã có giấy đang chờ. Camera mở trước đó vẫn giữ đích riêng trong armed.
                if stepTarget == target { step = .idle }
                if laneTargets[batchID] == target { laneTargets[batchID] = nil }
                if caseID == nil, selection == .batch(batchID), selectedCase == originalSelection, !isSearching {
                    selectedCase = id
                    viewedKind = kind
                    if step == .idle, !awaitingScan {
                        step = kind == .gcn ? .gt(batchID: batchID, caseID: id) : .gcn(batchID: batchID, caseID: id)
                    }
                }
                if kind == .gcn, saved?.serialStatus == .pending { startReading(batchID: batchID, caseID: id) }
                var message = "Đã thêm \(pages.count) trang \(kind.rawValue) vào hồ sơ \(saved?.displayName ?? ""), lô \(batch.name)."
                if let reason = blocked.first { message += " " + reason.message }
                say(message, tone: blocked.isEmpty ? .done : .info)
            } catch {
                notice = nil
                alert = AppAlert(title: "Chưa thêm được file", message: error.localizedDescription)
            }
        }
    }

    private struct FileReadError: LocalizedError {
        let name: String
        let reason: String
        var errorDescription: String? { "Không đọc được \(name). \(reason)" }
    }

    /// Lô đang chọn, không thì lô của hôm nay (tạo mới khi chưa có). Mở cho phần Đăng ký đất đai gọi khi tạo đơn mới.
    func ensureBatch() async -> Batch? {
        if let batch = currentBatch { return batch }
        let now = Date()
        if let today = defaultBatch(for: now) {
            selection = .batch(today.id)
            return today
        }
        await createBatch(name: Naming.batchName(for: now))
        return currentBatch
    }

    /// Đích của bản đã nhận khi chưa chốt được lúc nhận, vì nó phụ thuộc bản đứng trước trong cùng lô.
    private func destination(origin: UUID?) async -> ScanTarget? {
        if let origin, let next = laneTargets.removeValue(forKey: origin) { return next }
        if let current = stepTarget, origin == nil || current.batchID == origin { return current }
        if let origin { return .newCase(batchID: origin) }
        return await ensureBatch().map { .newCase(batchID: $0.id) }
    }

    private func receive(pages: [PagePayload], autoOrient: Bool, sources: [URL] = [], versions: [URL: FileVersion] = [:]) {
        guard !pages.isEmpty else { return }
        // Bản quét thuộc về yêu cầu camera đã mở nó. Chốt và trả yêu cầu ngay tại đây, trước mọi bước chờ:
        // đổi lô, Hủy chờ hay mở camera cho người tiếp theo sau lúc này không được chuyển hướng bản quét.
        var pinned = cameraMayBeOpen ? armed : nil
        let enhance = (cameraMayBeOpen ? armedEnhance : nil) ?? autoEnhance
        cancelWaiting()
        // Không có yêu cầu camera: nơi nhận vẫn là lô đang làm lúc này. Khi hàng đợi rỗng thì biết ngay đích;
        // còn bản đang chờ phía trước thì chỉ chốt lô, đích tính đúng lượt để GCN rồi GT vào cùng một hồ sơ.
        if pinned == nil, pendingReceives == 0 { pinned = stepTarget }
        // Quét lại đã chỉ rõ trang, nên chốt ngay cả khi còn bản đang chờ phía trước.
        if pinned == nil, case .recapture = step { pinned = stepTarget }
        let origin = pinned?.batchID ?? stepTarget?.batchID ?? currentBatch?.id
        let previous = receiveChain
        pendingReceives += 1
        receiveChain = Task {
            await previous?.value
            let (prepared, blocked) = await preparePages(pages, autoOrient: autoOrient, enhance: enhance)
            var chosen = pinned
            if chosen == nil { chosen = await destination(origin: origin) }
            if let chosen { await commit(prepared, to: chosen, sources: sources, versions: versions, blocked: blocked) }
            for (url, version) in versions { inboxInFlight.remove(InboxFile(url: url, version: version)) }
            pendingReceives -= 1
            if pendingReceives == 0 { laneTargets.removeAll() }
        }
    }

    /// Khi thoát app, chờ cả lượt đã nhận nhưng còn đang xét chiều chữ hoặc lưu xuống đĩa.
    func finishReceiving() async {
        while isReceiving, let work = receiveChain { await work.value }
    }

    /// Xét từng trang ngoài luồng chính. Trang không phù hợp giữ nguyên và được báo lại.
    private func preparePages(_ pages: [PagePayload], autoOrient: Bool, enhance: Bool) async -> ([PagePayload], [EnhanceBlock]) {
        guard autoOrient || enhance else { return (pages, []) }
        return await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                let results = pages.map { page in
                    autoreleasepool {
                        let oriented = autoOrient ? page.autoOriented() : page
                        return enhance ? oriented.enhanced() : (page: oriented, blocked: nil)
                    }
                }
                continuation.resume(returning: (results.map(\.page), results.compactMap(\.blocked)))
            }
        }
    }

    /// `retrying` là bản lỗi đang thử lại. Lần lưu khác thành công không được đụng tới các bản lỗi.
    private func commit(_ pages: [PagePayload], to target: ScanTarget, sources: [URL], versions: [URL: FileVersion] = [:],
                        retrying: UUID? = nil, blocked: [EnhanceBlock] = []) async {
        do {
            // Trang vào GT làm rõ bằng công thức cho thẻ, không san phẳng nền.
            let result = try await store.commit(pages: pages.map { $0.suited(to: target.kind) }, to: target)
            replace(result.batch)
            for url in sources {
                if let version = versions[url] {
                    let file = InboxFile(url: url, version: version)
                    if !file.removeIfUnchanged() { savedInboxFiles.insert(file) }
                } else {
                    try? FileManager.default.removeItem(at: url)
                }
            }
            if !sources.isEmpty { inbox?.schedule() }
            if let retrying { failedScans.removeAll { $0.id == retrying } }
            // Người dùng đã sang việc khác: lưu đúng chỗ nhưng không kéo màn hình hay bước đang làm về lô cũ.
            let looksElsewhere = selection != nil && selection != .batch(target.batchID)
            let stepElsewhere = stepTarget.map { $0.batchID != target.batchID } ?? false
            if looksElsewhere || stepElsewhere {
                if stepTarget == target { step = .idle }
                if retrying == nil, let next = continuation(of: target, caseID: result.caseID) {
                    laneTargets[target.batchID] = next
                }
                say("Đã lưu vào lô \(result.batch.name).")
            } else {
                selection = .batch(target.batchID)
                selectedCase = result.caseID
                viewedKind = target.kind
                advanceStep(after: target, caseID: result.caseID, pageCount: pages.count, retrying: retrying != nil)
            }
            // Lỡ quét mặt sau trước: thứ tự trang khác thứ tự vừa quét, nên nói ra.
            if result.frontsMovedUp > 0 {
                say(((notice ?? "") + " " + CardSide.frontMovedNote).trimmingCharacters(in: .whitespaces))
            }
            let enhanced = pages.filter { $0.enhancement != nil }.count
            if enhanced + blocked.count > 0 {
                let note = blocked.first.map { "Làm rõ \(enhanced)/\(enhanced + blocked.count) trang. \($0.message)" }
                    ?? "Đã bật Làm rõ cho \(enhanced) trang."
                say(((notice ?? "") + " " + note).trimmingCharacters(in: .whitespaces), tone: blocked.isEmpty ? .done : .info)
            }
            if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        } catch {
            if retrying == nil { failedScans.append(FailedScan(pages: pages, target: target, sources: sources, versions: versions)) }
            if case SmartDocError.recaptureChanged? = error as? SmartDocError {
                // Bước đang dựa trên trang đã cũ thì trả về, để chọn lại được ngay trên trang hiện tại.
                // Thử lại một bản cũ không được hủy yêu cầu mới, nên chỉ so đúng đích này.
                if stepTarget == target { step = .idle }
                if let fresh = try? await store.batch(target.batchID) { replace(fresh) }
            }
            show(error)
        }
    }

    /// Giấy còn lại của hồ sơ vừa tạo.
    private func continuation(of target: ScanTarget, caseID: UUID) -> ScanTarget? {
        switch target {
        case .newCase(let batchID): return .gt(batchID: batchID, caseID: caseID)
        case .newCaseFromGT(let batchID): return .gcn(batchID: batchID, caseID: caseID)
        default: return nil
        }
    }

    private func advanceStep(after target: ScanTarget, caseID: UUID, pageCount: Int, retrying: Bool) {
        // Thử lại một bản cũ không được làm lệch bước đang làm dở.
        if retrying, step != .idle {
            say("Đã lưu bản quét.")
            return
        }
        switch target {
        case .newCase:
            step = .gt(batchID: target.batchID, caseID: caseID)
        case .newCaseFromGT:
            step = .gcn(batchID: target.batchID, caseID: caseID)
            say("Đã lưu GT \(pageCount) trang. Quét GCN của hồ sơ này để có tên.")
        case .gt:
            step = .idle
            say("Đã lưu GT \(pageCount) trang. Quét hồ sơ tiếp theo khi sẵn sàng.")
        case .gcn:
            step = .idle
            say("Đã lưu GCN \(pageCount) trang. Đang đọc số seri trên bìa.")
        case .recapture:
            step = .idle
            say(pageCount > 1 ? "Đã thay trang bằng trang đầu của lượt quét." : "Đã thay trang.")
        }
    }

    /// Mỗi bản lỗi chỉ có một việc trong hàng đợi. Khi thoát app, `finishReceiving` chờ việc này xong.
    private func queueHeld(_ item: FailedScan, operation: @escaping @MainActor () async -> Void) {
        guard queuedFailedScans.insert(item.id).inserted else { return }
        pendingReceives += 1
        let previous = receiveChain
        receiveChain = Task {
            defer {
                queuedFailedScans.remove(item.id)
                pendingReceives -= 1
            }
            await previous?.value
            // Người dùng có thể đã bỏ bản này trong lúc chờ tới lượt.
            guard failedScans.contains(where: { $0.id == item.id }) else { return }
            savingFailedScan = item.id
            defer { savingFailedScan = nil }
            await operation()
        }
    }

    func retryFailedScan() {
        for item in failedScans {
            queueHeld(item) { [self] in
                await commit(item.pages, to: item.target, sources: item.sources, versions: item.versions, retrying: item.id)
            }
        }
    }

    /// Hộp chọn nơi lưu bản sao. Trả nil khi người dùng hủy.
    var chooseHeldPDF: (String) -> URL? = { name in
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.pdf]
        panel.canCreateDirectories = true
        panel.nameFieldStringValue = name
        return panel.runModal() == .OK ? panel.url : nil
    }

    /// Lưu riêng bản quét lại đang bị giữ. Bản quét vẫn nằm trong danh sách tới khi người dùng tự bỏ.
    func saveHeldPDF(_ id: UUID) {
        guard let item = failedScan, item.id == id, case .recapture = item.target, !queuedFailedScans.contains(id),
              let destination = chooseHeldPDF("Quét lại-\(item.target.kind.rawValue).pdf") else { return }
        // Thư mục nhận tự lưu file vào lô rồi xóa, nên bản sao không được nằm ở đó.
        let folders = [Self.supportRoot, inboxFolder, inbox?.folder].compactMap { $0 }, files = failedScans.flatMap(\.sources)
        queueHeld(item) { [self] in
            do {
                try await Task.detached { try HeldScanPDF.write(item, to: destination, avoiding: folders, files: files) }.value
                say("Đã lưu bản sao \(destination.lastPathComponent). Bản quét vẫn ở danh sách chờ.")
            } catch { show(error) }
        }
    }

    func discardFailedScan() {
        guard let first = failedScans.first, first.id != savingFailedScan else { return }
        failedScans.removeFirst()
    }

    /// File chưa đọc được thì để nguyên trong thư mục nhận và chờ nó đổi, không lưu phần đã có.
    private func receiveFromInbox(_ url: URL, _ version: FileVersion) -> InboxWatcher.Intake {
        guard !updateInProgress else { return .busy }
        // Quay lại thư mục cũ sẽ thấy lại đúng bản đang lưu hoặc đang giữ: không nhận lần nữa.
        let file = InboxFile(url: url, version: version)
        if savedInboxFiles.contains(file) || inboxInFlight.contains(file)
            || failedScans.contains(where: { $0.versions[url] == version }) { return .accepted }
        do {
            let pages = try ScanImport.payloads(fromFile: url, waitingForFinderCopy: true)
            // File đổi trong lúc đọc thì bỏ lần đọc này, đợi bản mới ghi xong.
            guard FileVersion(url) == version else { return .busy }
            if alert?.inboxSource == url { alert = nil }
            // Bản mới cùng tên đã thay bản cũ, nên ghi nhận của bản cũ không còn dùng tới.
            savedInboxFiles = savedInboxFiles.filter { $0.url != url }
            inboxInFlight.insert(file)
            receive(pages: pages, autoOrient: true, sources: [url], versions: [url: version])
        } catch SmartDocError.incompleteJPEG, SmartDocError.incompletePNG, SmartDocError.incompletePDF {
            say("File đang ghi dở trong thư mục nhận. App sẽ nhập khi ghi xong.", tone: .info)
            return .waitForChange
        } catch {
            alert = AppAlert(title: "Có lỗi", message: error.localizedDescription, inboxSource: url)
            return .waitForChange
        }
        return .accepted
    }

    /// Thư mục chứa các bản đã xuất (thư mục theo ngày và ZIP). Chưa xuất lần nào thì tạo sẵn để Finder có chỗ mở.
    func showExportFolderInFinder() {
        try? FileManager.default.createDirectory(at: exportFolder, withIntermediateDirectories: true)
        NSWorkspace.shared.open(exportFolder)
    }

    func showInboxInFinder() {
        try? FileManager.default.createDirectory(at: inboxFolder, withIntermediateDirectories: true)
        NSWorkspace.shared.open(inboxFolder)
        alert = AppAlert(title: "Quét bằng Finder",
                         message: "Trong cửa sổ Finder vừa mở, bấm chuột phải vào vùng trống → Insert from iPhone → Scan Documents. Khi bạn nhấn Lưu trên iPhone, file sẽ tự vào app.")
    }

    // MARK: Camera trên bàn

    private func deskPlan(first kind: DocumentKind) async -> DeskPlan? {
        switch step {
        case .idle:
            return await ensureBatch().map { DeskPlan(batchID: $0.id, first: kind) }
        case .gt(let batchID, let caseID):
            return DeskPlan(batchID: batchID, caseID: caseID, kind: .gt)
        case .gcn(let batchID, let caseID):
            return DeskPlan(batchID: batchID, caseID: caseID, kind: .gcn)
        case .recapture(let batchID, let caseID, let kind, let page):
            return DeskPlan(batchID: batchID, caseID: caseID, kind: kind, retake: page)
        }
    }

    /// Mở đợt chụp. Đích theo bước đang làm, hoặc hồ sơ mới của lô đang chọn. `capture` và `process` thay được khi kiểm thử.
    @discardableResult
    func openDesk(first kind: DocumentKind = .gcn, capture: DeskSession.Capture? = nil,
                  process: DeskSession.Process? = nil) async -> DeskSession? {
        if let desk { return desk }
        guard !updateInProgress, !awaitingScan, let plan = await deskPlan(first: kind) else { return nil }
        let camera = deskCamera
        deskUsesCamera = capture == nil
        if capture == nil { UserDefaults.standard.set(true, forKey: Self.lastCaptureDeskKey) }
        deskReturn = (selection, selectedCase, viewedKind)
        deskLastSaved = nil
        deskOpenedForRetake = plan.retake?.pageID
        let session = DeskSession(
            plan: plan,
            capture: capture ?? { try await camera.capturePhoto() },
            prepare: { [unowned self] in
                // Chốt lúc bấm chụp, như xoay và cắt.
                desk?.usesDeskView = camera.selectedDevice?.isDeskView == true
                let chosen = process ?? camera.processor
                guard autoEnhance else { return chosen }
                return { data in try await chosen(data).enhanced().page }
            },
            save: { [unowned self] page, target in try await saveDeskPage(page, to: target) },
            abandon: { [unowned self] shot in
                failedScans.append(FailedScan(pages: [shot.page], target: shot.target, sources: []))
            })
        session.autoSort = UserDefaults.standard.object(forKey: "deskAutoSort") as? Bool ?? true
        desk = session
        return session
    }

    /// Đợi ảnh đang đi. Ảnh chưa lưu được chuyển sang danh sách bản quét chưa lưu, không bị mất.
    /// Cửa sổ cũ đóng muộn truyền đợt của nó, để không đóng nhầm đợt vừa mở.
    func closeDesk(_ session: DeskSession? = nil) async {
        guard let current = session ?? desk, desk === current else { return }
        await current.finish()
        guard desk === current else { return }
        deskCamera.stop()
        desk = nil
        // Mở chỉ để chụp lại một trang: đóng là xong việc ấy, dù đã chụp hay thôi.
        if deskOpenedForRetake != nil, case .recapture = step { step = .idle }
        deskOpenedForRetake = nil
        returnFromDesk()
    }

    /// Phần xem hiện lại sau camera: có chụp thì mở hồ sơ và trang cuối vừa lưu, không thì về đúng chỗ đang xem lúc mở.
    private func returnFromDesk() {
        defer {
            deskReturn = nil
            deskLastSaved = nil
        }
        if let saved = deskLastSaved, let batch = batches.first(where: { $0.id == saved.batchID }),
           batch.cases.contains(where: { $0.id == saved.caseID }) {
            if isSearching { searchText = "" }
            selection = .batch(saved.batchID)
            selectedCase = saved.caseID
            viewedKind = saved.kind
            pageFocus = saved.pageID.map { .page(caseID: saved.caseID, kind: saved.kind, pageID: $0) }
                ?? .last(caseID: saved.caseID, kind: saved.kind)
            return
        }
        guard let back = deskReturn else { return }
        if case .batch(let id) = back.selection, let batch = batches.first(where: { $0.id == id }) {
            selection = back.selection
            if let caseID = back.caseID, batch.cases.contains(where: { $0.id == caseID }) {
                selectedCase = caseID
                viewedKind = back.kind
            }
        }
    }

    var deskRecord: CaseRecord? {
        guard let plan = desk?.plan, let caseID = plan.caseID else { return nil }
        return batches.first { $0.id == plan.batchID }?.cases.first { $0.id == caseID }
    }

    /// Đi cùng hàng đợi lưu của mọi bản quét. Lỗi được trả về để đợt chụp giữ ảnh.
    private func saveDeskPage(_ page: PagePayload, to target: ScanTarget) async throws -> ScanCommit {
        let store = store
        let previous = receiveChain
        pendingReceives += 1
        let work = Task { () throws -> ScanCommit in
            defer { pendingReceives -= 1 }
            await previous?.value
            return try await store.commit(pages: [page], to: target)
        }
        receiveChain = Task { _ = await work.result }
        let result = try await work.value
        replace(result.batch)
        var retaken: UUID?
        if case .recapture(_, _, _, let pageID, _) = target { retaken = pageID }
        // Mặt trước vừa được đưa lên trước mặt sau: về cửa sổ chính thì mở đúng trang vừa chụp, không phải trang cuối.
        let flipped = result.frontsMovedUp > 0 ? result.pageIDs.last : nil
        deskLastSaved = (target.batchID, result.caseID, target.kind, retaken ?? flipped)
        // Camera mở từ Quét lại trang: thay xong là về trang ấy ở cửa sổ chính, như Retake của CamScanner.
        if let retaken, retaken == deskOpenedForRetake, let current = desk { Task { await closeDesk(current) } }
        // Người dùng đang xem nơi khác thì không kéo màn hình đi.
        if case .batch(target.batchID) = selection {
            selectedCase = result.caseID
            viewedKind = target.kind
        }
        if stepTarget == target { step = .idle }
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        return result
    }

    // MARK: Nhận từ nhiều iPhone

    /// Mở máy chủ trong Wi-Fi nội bộ và mã QR. Ảnh từ mỗi iPhone vào hồ sơ riêng của máy ấy, trong lô đang chọn.
    /// `process` thay được khi kiểm thử, như `openDesk`.
    func startPhoneLink(process: PhoneLinkHub.Process? = nil) async {
        guard phoneLink == nil, !updateInProgress else { return }
        do {
            let hub = try await PhoneLinkHub.start(backend: PhoneLinkHub.Backend(
                process: process ?? { [weak self] data in
                    // Chốt lựa chọn làm rõ lúc ảnh tới, như Camera trên bàn chốt lúc bấm chụp.
                    let enhance = await MainActor.run { self?.autoEnhance ?? false }
                    return try await Task.detached(priority: .userInitiated) {
                        let page = try ScanImport.payload(fromImage: data).autoOriented()
                        return enhance ? page.enhanced().page : page
                    }.value
                },
                save: { [unowned self] page, target, lane in try await savePhonePage(page, to: target, from: lane) },
                delete: { [unowned self] batchID, caseID, kind, pageID in
                    try await deletePhonePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
                },
                pageFile: { [unowned self] batchID, page in await store.pageURL(batchID: batchID, page: page) },
                batch: { [unowned self] in updateInProgress ? nil : await ensureBatch()?.id },
                lookup: { [unowned self] batchID, caseID in
                    batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }
                },
                cases: { [unowned self] batchID in batches.first { $0.id == batchID }?.cases ?? [] },
                focus: { [unowned self] batchID, caseID, lane in showPhoneSupplement(batchID: batchID, caseID: caseID, lane: lane) }))
            hub.autoSort = UserDefaults.standard.object(forKey: "deskAutoSort") as? Bool ?? true
            phoneLink = hub
        } catch { show(error) }
    }

    func stopPhoneLink() {
        phoneLink?.stop()
        phoneLink = nil
    }

    /// Một iPhone vừa chuyển sang bổ sung hồ sơ có sẵn (chọn trên điện thoại hay bấm trên Mac): mở đúng hồ sơ ấy để
    /// người ở Mac thấy trang về, nếu họ đang xem lô đó và không bận việc khác.
    private func showPhoneSupplement(batchID: UUID, caseID: UUID, lane: PhoneLane) {
        let record = batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }
        if case .batch(batchID) = selection, step == .idle, desk == nil { selectedCase = caseID }
        say("\(lane.name) chụp bổ sung vào \(record?.serial?.description ?? "hồ sơ chưa có tên").", tone: .info)
    }

    /// Ảnh sắp chụp của iPhone này vào hồ sơ đang xem, để bổ sung mặt GCN hay GT còn thiếu; tắt là máy ấy sang hồ sơ mới.
    func setPhoneSupplement(_ on: Bool, lane: PhoneLane, batchID: UUID, record: CaseRecord) {
        guard let hub = phoneLink else { return }
        guard on else {
            hub.release(lane: lane.id)
            say("\(lane.name) thôi bổ sung. Ảnh sau vào hồ sơ mới.", tone: .info)
            return
        }
        Task {
            if await !hub.attach(lane: lane.id, batchID: batchID, caseID: record.id) {
                say("Chưa chuyển được \(lane.name) sang hồ sơ này.", tone: .info)
            }
        }
    }

    /// Đi cùng hàng đợi lưu của mọi bản quét. Chỉ theo trang mới khi người ở Mac đang xem đúng lô và không bận việc khác.
    private func savePhonePage(_ page: PagePayload, to target: ScanTarget, from lane: PhoneLane) async throws -> ScanCommit {
        let store = store
        let previous = receiveChain
        pendingReceives += 1
        let work = Task { () throws -> ScanCommit in
            defer { pendingReceives -= 1 }
            await previous?.value
            return try await store.commit(pages: [page], to: target)
        }
        receiveChain = Task { _ = await work.result }
        let result = try await work.value
        replace(result.batch)
        let count = result.batch.cases.first { $0.id == result.caseID }?.pages(target.kind).count ?? 0
        let flipped = result.frontsMovedUp > 0 ? " " + CardSide.frontMovedNote : ""
        if case .batch(target.batchID) = selection, step == .idle, desk == nil {
            selectedCase = result.caseID
            viewedKind = target.kind
            say("\(lane.name): trang \(count) của \(target.kind.rawValue).\(flipped)")
        } else {
            say("\(lane.name): trang \(count) của \(target.kind.rawValue), lô \(result.batch.name).\(flipped)")
        }
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        return result
    }

    /// Người chụp bỏ trang vừa gửi từ điện thoại. Như nút Xóa trang trên Mac: bìa GCN đổi thì đọc lại seri.
    private func deletePhonePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID) async throws -> Batch {
        let updated = try await store.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
        replace(updated)
        if kind == .gcn, updated.cases.first(where: { $0.id == caseID })?.serialStatus == .pending {
            startReading(batchID: batchID, caseID: caseID)
        }
        return updated
    }

    private var stepTarget: ScanTarget? {
        switch step {
        case .gt(let batchID, let caseID): return .gt(batchID: batchID, caseID: caseID)
        case .gcn(let batchID, let caseID): return .gcn(batchID: batchID, caseID: caseID)
        case .recapture(let batchID, let caseID, let kind, let page):
            return .recapture(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id, expectedPage: page)
        case .idle: return nil
        }
    }

    // MARK: Làm rõ

    /// Bật hoặc tắt trên các trang đã chọn. Không đụng vào file trang, ảnh gốc, độ xoay, vùng cắt hay tên.
    func setEnhancement(_ value: PageEnhancement?, record: CaseRecord, kind: DocumentKind, pages: [PageRecord]) {
        guard let batch = currentBatch else { return }
        setEnhancement(value, inBatch: batch.id, record: record, kind: kind, pages: pages)
    }

    /// Cửa sổ camera có thể đang ghi vào lô khác lô đang chọn.
    func setEnhancement(_ value: PageEnhancement?, inBatch batchID: UUID, record: CaseRecord, kind: DocumentKind, pages: [PageRecord]) {
        Task {
            do {
                let change = try await store.setEnhancement(value, batchID: batchID, caseID: record.id, kind: kind, pageIDs: pages.map(\.id))
                replace(change.batch)
                if let reason = change.blocked.first {
                    say("Làm rõ \(change.changed)/\(change.changed + change.blocked.count) trang. \(reason.message)", tone: .info)
                }
            } catch { show(error) }
        }
    }

    /// Làm rõ lại cả lô theo công thức hiện tại (trang đang dùng công thức đời trước). Người dùng tự gọi từ thanh bên:
    /// công thức mới không tự áp lên trang đã lưu, vì lô đã xuất hay đã tải lên sẽ ra PDF khác bản cũ.
    func refreshEnhancement(batch: Batch) {
        guard !updateInProgress, !isExporting, !uploadInProgress else { return }
        Task {
            do {
                let change = try await store.refreshEnhancement(batchID: batch.id)
                replace(change.batch)
                guard change.changed > 0 else { return }
                let again = batch.exportedAt != nil || batch.isUploaded ? " Lô đã xuất hay đã tải lên thì làm lại để có bản mới." : ""
                say("Đã làm rõ lại \(change.changed) trang của lô \(batch.name) theo công thức mới.\(again)")
            } catch { show(error) }
        }
    }

    /// Giữ khổ trang gốc, hoặc quay lại canh theo hình giấy. Không đụng tới file, độ xoay, làm rõ hay tên.
    func setKeepsFullPage(_ keep: Bool, record: CaseRecord, kind: DocumentKind, pages: [PageRecord]) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                replace(try await store.setKeepsFullPage(keep, batchID: batch.id, caseID: record.id, kind: kind, pageIDs: pages.map(\.id)))
                say(keep ? "Đã giữ khổ trang gốc. Cần xuất lại lô." : "Đã canh lại theo hình giấy. Cần xuất lại lô.")
            } catch { show(error) }
        }
    }

    // MARK: Cắt lại

    /// Ảnh toàn khung xoay đúng như đang hiển thị, kèm gợi ý vùng cắt.
    func cropDraft(for target: CropTarget) async -> CropDraft? {
        let url = await store.baseURL(batchID: target.batchID, page: target.page)
        let turn = target.page.rotation
        return await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                guard let image = ImageTools.loadImage(url: url, maxEdge: 8192), let shown = ImageTools.rotated(image, degrees: turn) else {
                    return continuation.resume(returning: nil)
                }
                continuation.resume(returning: CropDraft(image: shown, analysis: DocumentCrop.analyze(shown)))
            }
        }
    }

    /// `quad` tính trên ảnh đang hiển thị. Ảnh cắt được lưu theo chiều gốc, độ xoay của trang giữ nguyên.
    func recrop(_ target: CropTarget, quad: CropQuad) async -> Bool {
        let url = await store.baseURL(batchID: target.batchID, page: target.page)
        let base = quad.rotated(clockwise: 360 - target.page.rotation)
        do {
            let image: PagePayload = try await withCheckedThrowingContinuation { continuation in
                DispatchQueue.global(qos: .userInitiated).async {
                    continuation.resume(with: Result { try ScanImport.recropped(base: url, quad: base) })
                }
            }
            let result = try await store.recropPage(batchID: target.batchID, caseID: target.caseID, kind: target.kind,
                                                    pageID: target.page.id, basedOn: target.page.file, image: image)
            finishCropChange(result, target)
            say("Đã cắt lại trang.")
            return true
        } catch {
            show(error)
            return false
        }
    }

    func restoreOriginal(_ target: CropTarget) async -> Bool {
        do {
            let result = try await store.restoreOriginal(batchID: target.batchID, caseID: target.caseID,
                                                         kind: target.kind, pageID: target.page.id)
            finishCropChange(result, target)
            say("Đã về ảnh gốc.")
            return true
        } catch {
            show(error)
            return false
        }
    }

    private func finishCropChange(_ result: ScanCommit, _ target: CropTarget) {
        replace(result.batch)
        if result.needsReading { startReading(batchID: target.batchID, caseID: target.caseID) }
    }

    // MARK: Dùng lại GT

    /// Menu chỉ cần 30 nguồn gần nhất, ưu tiên lô đích.
    func gtSources(for caseID: UUID, in batchID: UUID) -> [GTSource] {
        var recent: [GTSource] = []
        GTSource.visit(in: batches, for: GTCaseID(batchID: batchID, caseID: caseID)) { source, _ in
            recent.append(source)
            return recent.count < 30
        }
        return recent
    }

    func gtSourceName(_ caseID: UUID) -> String? {
        for batch in batches {
            if let record = batch.cases.first(where: { $0.id == caseID }) {
                return batch.id == currentBatch?.id ? record.displayName : "\(record.displayName) (lô \(batch.name))"
            }
        }
        return nil
    }

    /// Đi cùng hàng đợi nhận bản quét để không chen vào giữa một lượt quét đang lưu.
    func reuseGT(from source: GTSource, for caseID: UUID, in batchID: UUID) {
        let previous = receiveChain
        pendingReceives += 1
        receiveChain = Task {
            defer { pendingReceives -= 1 }
            await previous?.value
            do {
                let updated = try await store.copyGT(fromBatch: source.batchID, fromCase: source.caseID,
                                                     toBatch: batchID, toCase: caseID, expectedPages: source.pages)
                replace(updated)
                selection = .batch(batchID)
                selectedCase = caseID
                // Không xóa đích đã chốt: nếu camera còn mở, bản quét về sau vẫn đi đúng hồ sơ này.
                if step == .gt(batchID: batchID, caseID: caseID) { step = .idle }
                viewedKind = .gt
                say("Đã dùng GT của \(gtSourceName(source.caseID) ?? source.name). Hãy kiểm tra đúng người.")
            } catch SmartDocError.gtSourceChanged {
                // Danh sách đang hiện đã cũ: làm mới lô nguồn để chọn lại được ngay.
                if let fresh = try? await store.batch(source.batchID) { replace(fresh) }
                show(SmartDocError.gtSourceChanged)
            } catch { show(error) }
        }
    }

    // MARK: Chuyển trang

    private func apply(_ move: PageMove, batchID: UUID, caseID: UUID) {
        replace(move.batch)
        if move.needsReading { startReading(batchID: batchID, caseID: caseID) }
        guard let record = move.batch.cases.first(where: { $0.id == caseID }) else { return }
        // Đang chờ một loại giấy mà hồ sơ đã đổi thì bước phải đổi theo.
        let waitingHere = step == .gt(batchID: batchID, caseID: caseID) || step == .gcn(batchID: batchID, caseID: caseID)
        guard waitingHere else { return }
        if !record.gcnPages.isEmpty, !record.gtPages.isEmpty {
            step = .idle
        } else if record.gcnPages.isEmpty, !record.gtPages.isEmpty {
            step = .gcn(batchID: batchID, caseID: caseID)
        } else if !record.gcnPages.isEmpty {
            step = .gt(batchID: batchID, caseID: caseID)
        }
    }

    /// Chuyển trang xếp nhầm sang loại kia. File, độ xoay và thứ tự giữ nguyên.
    func move(_ record: CaseRecord, kind: DocumentKind, pages: [PageRecord]) {
        guard let batch = currentBatch else { return }
        move(record, inBatch: batch.id, kind: kind, pages: pages)
    }

    /// Cửa sổ camera có thể đang ghi vào lô khác lô đang chọn.
    func move(_ record: CaseRecord, inBatch batchID: UUID, kind: DocumentKind, pages: [PageRecord]) {
        Task {
            do {
                let result = try await store.movePages(batchID: batchID, caseID: record.id, pageIDs: pages.map(\.id), from: kind)
                apply(result, batchID: batchID, caseID: record.id)
                say("Đã chuyển \(pages.count) trang sang \(kind == .gcn ? "GT" : "GCN").")
            } catch { show(error) }
        }
    }

    func swapDocuments(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                let result = try await store.swapDocuments(batchID: batch.id, caseID: record.id)
                apply(result, batchID: batch.id, caseID: record.id)
                say("Đã đổi chỗ GCN và GT.")
            } catch { show(error) }
        }
    }

    func clearGT(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        Task {
            do { replace(try await store.clearGT(batchID: batch.id, caseID: record.id)) } catch { show(error) }
        }
    }

    // MARK: Đọc seri

    private func resumePendingReadings() {
        for batch in batches {
            for record in batch.cases where record.serialStatus == .pending { startReading(batchID: batch.id, caseID: record.id) }
        }
    }

    private func startReading(batchID: UUID, caseID: UUID) {
        let store = store
        Task {
            guard let batch = try? await store.batch(batchID), let record = batch.cases.first(where: { $0.id == caseID }) else { return }
            // Chỉ trang đầu cấp tên.
            let files: [URL]
            let rotation = record.gcnPages.first?.rotation ?? 0
            if let cover = record.gcnPages.first { files = [await store.pageURL(batchID: batchID, page: cover)] }
            else { files = [] }
            let gcnVersion = record.gcnVersion, serialVersion = record.serialVersion
            // Bộ đọc chữ của macOS có lúc hỏng hẳn trong app đang chạy; khi đó đọc lại bìa bằng một tiến trình mới.
            let rescue = SerialRescue.run
            let outcome: SerialHelper.Outcome = await withCheckedContinuation { continuation in
                ocrQueue.addOperation {
                    continuation.resume(returning: SerialHelper.read(files: files, rotation: rotation, rescue: rescue))
                }
            }
            let reading = outcome.reading
            noteEngine(outcome, caseID: caseID)
            do {
                guard let updated = try await store.applyReading(batchID: batchID, caseID: caseID, gcnVersion: gcnVersion,
                                                                 serialVersion: serialVersion, status: reading.status,
                                                                 serial: reading.serial, suggestion: reading.suggestion) else { return }
                replace(updated)
                if let saved = updated.cases.first(where: { $0.id == caseID }), saved.serialStatus == .auto, let serial = saved.serial {
                    say("Đã tự đặt tên \(serial.description).")
                }
            } catch { show(error) }
        }
    }

    /// Ghi lại hồ sơ nào chưa có tên vì bộ đọc chữ hỏng, và nhắc khởi động lại: tự xoay và cắt theo chữ cũng dùng bộ đọc ấy.
    private func noteEngine(_ outcome: SerialHelper.Outcome, caseID: UUID) {
        if outcome.reading.engineFailed { engineFailedCases.insert(caseID) } else { engineFailedCases.remove(caseID) }
        guard outcome.localEngineFailed else { return }
        if let last = engineNoticeAt, Date().timeIntervalSince(last) < 600 { return }
        engineNoticeAt = Date()
        // Ổ đĩa gần đầy là lý do đã đo được: macOS dọn bộ nhớ đệm và xóa luôn mô hình đọc chữ. Nói thẳng việc cần làm.
        let free = LowDisk.freeBytes()
        if let free, LowDisk.isLow(free) {
            let left = LowDisk.describe(free)
            say(outcome.reading.engineFailed
                ? "Ổ đĩa gần đầy (còn \(left)) nên bộ đọc chữ của macOS ngừng chạy. Dọn bớt ổ đĩa, khởi động lại app rồi bấm Đọc lại."
                : "Ổ đĩa gần đầy (còn \(left)) nên macOS xóa bộ nhớ đệm của bộ đọc chữ. Tên vẫn đọc được; dọn bớt ổ đĩa rồi khởi động lại app.",
                tone: .info)
            return
        }
        say(outcome.reading.engineFailed
            ? "Bộ đọc chữ của macOS đang lỗi nên chưa đọc được số seri. Khởi động lại app rồi bấm Đọc lại."
            : "Bộ đọc chữ của macOS trong app đang lỗi. Tên vẫn đọc được; khởi động lại app để tự xoay trang chạy lại.",
            tone: .info)
    }

    /// Đọc lại số seri từ bìa đang có, ví dụ sau lúc bộ đọc chữ lỗi. Tên đã chốt thì không đụng tới.
    func rereadSerial(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                guard let updated = try await store.requestReading(batchID: batch.id, caseID: record.id) else { return }
                replace(updated)
                startReading(batchID: batch.id, caseID: record.id)
            } catch { show(error) }
        }
    }

    // MARK: Sửa

    func setSerial(_ text: String, for record: CaseRecord) {
        guard let batch = currentBatch else { return }
        guard let serial = Serial(text) else {
            alert = AppAlert(title: "Số seri chưa đúng dạng", message: "Cần 1–2 chữ cái và 6–8 chữ số, ví dụ AB 123456.")
            return
        }
        Task {
            do {
                replace(try await store.setSerial(batchID: batch.id, caseID: record.id, serial: serial, status: .confirmed))
                say("Đã đặt tên \(serial.description).")
            } catch { show(error) }
        }
    }

    func rotate(_ record: CaseRecord, kind: DocumentKind, page: PageRecord) {
        guard let batch = currentBatch else { return }
        rotate(record, inBatch: batch.id, kind: kind, page: page, degrees: 90)
    }

    /// Cửa sổ camera có thể đang ghi vào lô khác lô đang chọn; `degrees` âm là xoay trái.
    func rotate(_ record: CaseRecord, inBatch batchID: UUID, kind: DocumentKind, page: PageRecord, degrees: Int) {
        Task {
            do {
                replace(try await store.rotatePage(batchID: batchID, caseID: record.id, kind: kind, pageID: page.id, degrees: degrees))
            } catch { show(error) }
        }
    }

    func delete(_ record: CaseRecord, kind: DocumentKind, page: PageRecord) {
        guard let batch = currentBatch else { return }
        delete(record, inBatch: batch.id, kind: kind, page: page)
    }

    /// Cửa sổ camera có thể đang ghi vào lô khác lô đang chọn.
    func delete(_ record: CaseRecord, inBatch batchID: UUID, kind: DocumentKind, page: PageRecord) {
        Task {
            do {
                let updated = try await store.deletePage(batchID: batchID, caseID: record.id, kind: kind, pageID: page.id)
                replace(updated)
                // Trang GCN đổi làm kết quả đọc dở bị bỏ, nên còn chờ đọc thì phải đọc lại.
                if kind == .gcn, updated.cases.first(where: { $0.id == record.id })?.serialStatus == .pending {
                    startReading(batchID: batchID, caseID: record.id)
                }
            } catch { show(error) }
        }
    }

    /// Đưa trang tới vị trí mới trong cùng loại giấy, ví dụ mặt trước chụp sau nhưng phải là trang 1.
    /// Cửa sổ camera có thể đang ghi vào lô khác lô đang chọn. Bìa GCN đổi thì đọc lại số seri như khi chuyển trang.
    /// `done` chạy khi kho đã trả lời (dời xong hay lỗi), để nơi gọi khóa nút trong lúc chờ.
    func movePage(_ record: CaseRecord, inBatch batchID: UUID, kind: DocumentKind, page: PageRecord, to index: Int,
                  done: @escaping () -> Void = {}) {
        Task {
            defer { done() }
            do {
                let result = try await store.reorderPage(batchID: batchID, caseID: record.id, kind: kind, pageID: page.id, to: index)
                apply(result, batchID: batchID, caseID: record.id)
            } catch {
                // Trang không dời thì phần xem không còn gì để đi theo; để lại sẽ nhảy tới trang ấy ở lần mở sau.
                if pageFocus == .page(caseID: record.id, kind: kind, pageID: page.id) { pageFocus = nil }
                show(error)
            }
        }
    }

    func delete(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                replace(try await store.deleteCase(batchID: batch.id, caseID: record.id))
                if selectedCase == record.id { selectedCase = nil }
                if step == .gt(batchID: batch.id, caseID: record.id) || step == .gcn(batchID: batch.id, caseID: record.id) { step = .idle }
            } catch { show(error) }
        }
    }

    /// Xóa cả vùng chọn của lô đang chọn.
    func delete(records: [CaseRecord]) {
        guard let batch = currentBatch, !records.isEmpty else { return }
        delete(rows: Set(records.map { .record(batch: batch.id, caseID: $0.id) }))
    }

    /// Hồ sơ đang làm ứng với các dòng đã chọn, gom theo lô và giữ thứ tự trong lô. Dòng PDF đã nhập hay đã mở
    /// không có ở đây.
    func workingRecords(in rows: Set<DocumentRow>) -> [(batch: Batch, records: [CaseRecord])] {
        batches.compactMap { batch in
            let records = batch.cases.filter { rows.contains(.record(batch: batch.id, caseID: $0.id)) }
            return records.isEmpty ? nil : (batch, records)
        }
    }

    /// Xóa các hồ sơ đang làm trong vùng chọn, mỗi lô một lần ghi: danh sách cả ngày chọn được hồ sơ của nhiều lô.
    /// Bước đang chờ quét cho một hồ sơ bị xóa thì về rảnh. Danh sách tự bỏ những dòng đã mất khỏi vùng chọn.
    func delete(rows: Set<DocumentRow>) {
        let groups = workingRecords(in: rows)
        guard !groups.isEmpty else { return }
        Task {
            var deleted: [CaseRecord] = []
            do {
                for group in groups {
                    let ids = Set(group.records.map(\.id))
                    replace(try await store.deleteCases(batchID: group.batch.id, caseIDs: ids))
                    deleted += group.records
                    if let selectedCase, ids.contains(selectedCase) { self.selectedCase = nil }
                    switch step {
                    case .gt(let b, let c), .gcn(let b, let c):
                        if b == group.batch.id, ids.contains(c) { step = .idle }
                    case .recapture(let b, let c, _, _):
                        if b == group.batch.id, ids.contains(c) { step = .idle }
                    case .idle: break
                    }
                }
            } catch { show(error) }
            // Lỗi ở lô sau không xóa lời báo về các lô đã xong.
            if !deleted.isEmpty {
                say(deleted.count == 1 ? "Đã xóa hồ sơ \(deleted[0].displayName)." : "Đã xóa \(deleted.count) hồ sơ.")
            }
        }
    }

    func beginGT(for record: CaseRecord) {
        guard let batch = currentBatch else { return }
        step = .gt(batchID: batch.id, caseID: record.id)
    }

    func beginGCN(for record: CaseRecord) {
        guard let batch = currentBatch else { return }
        step = .gcn(batchID: batch.id, caseID: record.id)
    }

    func beginRecapture(_ record: CaseRecord, kind: DocumentKind, page: PageRecord) {
        guard let batch = currentBatch else { return }
        step = .recapture(batchID: batch.id, caseID: record.id, kind: kind, page: page)
    }

    private static let lastCaptureDeskKey = "lastCaptureDesk"

    /// Cách chụp dùng lần cuối, để Quét lại trang mở đúng cách ấy; chưa dùng gì thì camera trên bàn.
    var prefersDeskCapture: Bool { UserDefaults.standard.object(forKey: Self.lastCaptureDeskKey) as? Bool ?? true }

    /// Chụp lại ngay trên bàn: camera mở nhắm sẵn vào trang, ảnh đầu thay trang ấy rồi về lại trang này.
    /// Đang chờ bản quét từ iPhone thì camera không mở, bước Quét lại vẫn còn để dùng cách kia.
    func recaptureOnDesk(_ record: CaseRecord, kind: DocumentKind, page: PageRecord) {
        beginRecapture(record, kind: kind, page: page)
        Task { await openDesk(first: kind) }
    }

    /// Chỉ kiểm trang đang xem, ngoài luồng chính, để nơi gọi biết có gì để so.
    func checkAutoFit(of page: PageRecord?, kind: DocumentKind) async {
        guard let batch = currentBatch, let page, !page.canRecrop, page.fitsPaper(in: kind) else {
            autoFittedPage = nil
            return
        }
        // Kết quả của trang trước không nói gì về trang này.
        if autoFittedPage != page.id { autoFittedPage = nil }
        let url = await store.pageURL(batchID: batch.id, page: page)
        let fitted = await Task.detached(priority: .userInitiated) { PaperFit.changesPage(at: url) }.value
        guard !Task.isCancelled else { return }
        autoFittedPage = fitted ? page.id : nil
    }

    /// Dựng PDF xem trước đúng như lúc xuất, không để lại file.
    /// `enhanced` false để so sánh trước khi làm rõ, không đổi lựa chọn đã lưu.
    /// `original`: trang tạm dựng theo cả trang. Độ xoay và làm rõ của nó giữ nguyên.
    func previewDocument(for record: CaseRecord, kind: DocumentKind, enhanced: Bool = true, original: UUID? = nil) async -> PDFDocument? {
        if case .ready(let document) = await casePreview(for: record, kind: kind, enhanced: enhanced, original: original) { return document }
        return nil
    }

    /// `unreadable` chỉ rõ trang đầu tiên không đọc được, số trang tính từ 1, để quét lại đúng trang đó.
    enum CasePreview {
        case ready(PDFDocument)
        case unreadable(PageRecord, Int)
        case unavailable
    }

    private struct UnreadablePreviewPage: Error { let number: Int }

    func casePreview(for record: CaseRecord, kind: DocumentKind, enhanced: Bool, original: UUID?) async -> CasePreview {
        guard let batch = currentBatch else { return .unavailable }
        let pages = record.pages(kind)
        guard !pages.isEmpty else { return .unavailable }
        var sources: [PDFComposer.Source] = []
        for page in pages {
            sources.append(.page(url: await store.pageURL(batchID: batch.id, page: page), rotation: page.rotation,
                                 enhancement: enhanced ? page.enhancement : nil, fit: page.fitsPaper(in: kind) && page.id != original))
        }
        let list = sources
        return await Task.detached {
            let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).pdf")
            defer { try? FileManager.default.removeItem(at: tmp) }
            do {
                try PDFComposer.write(list, to: tmp) { UnreadablePreviewPage(number: $0) }
                guard let document = PDFDocument(data: try Data(contentsOf: tmp)) else { return CasePreview.unavailable }
                return .ready(document)
            } catch let problem as UnreadablePreviewPage {
                return .unreadable(pages[problem.number - 1], problem.number)
            } catch { return .unavailable }
        }.value
    }

    /// Xem GT nguồn đúng theo các trang đã chốt khi liệt kê, ở lô của nguồn thay vì lô đang mở.
    func previewGT(of source: GTSource) async -> PDFDocument? {
        guard let pages = source.pages, !pages.isEmpty else { return nil }
        var sources: [PDFComposer.Source] = []
        for page in pages {
            sources.append(.page(url: await store.pageURL(batchID: source.batchID, page: page), rotation: page.rotation,
                                 enhancement: page.enhancement, fit: page.fitsPaper(in: .gt)))
        }
        return await composedDocument(sources)
    }

    private func composedDocument(_ sources: [PDFComposer.Source]) async -> PDFDocument? {
        let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).pdf")
        defer { try? FileManager.default.removeItem(at: tmp) }
        let list = sources
        return await Task.detached {
            guard (try? PDFComposer.write(list, to: tmp)) != nil, let data = try? Data(contentsOf: tmp) else { return nil }
            return PDFDocument(data: data)
        }.value
    }

    // MARK: Xuất lô

    /// `revision` là bản đã tải lên, không phải bản hiện tại.
    func noteUploaded(_ id: UUID, revision: Int) {
        Task {
            do { replace(try await store.markUploaded(id, revision: revision, layout: PaperFit.layoutVersion)) } catch { show(error) }
        }
    }

    /// Ngày chứa lô đang chọn. Lô không có ngày vẫn xuất riêng.
    var selectedDay: DayGroup? {
        dayGroups.first { $0.isDated && $0.sources.contains { $0.id == selection } }
    }

    func exportCurrent() {
        // Đang nhập hoặc sửa tên thì danh sách file của ngày chưa chốt.
        guard !isImporting else { return }
        // Xuất lại sẽ thay file đang được đọc để tải lên.
        guard !uploadInProgress else {
            alert = AppAlert(title: "Đang tải lên Drive", message: "Hãy chờ tải xong rồi xuất lại.")
            return
        }
        if let day = selectedDay {
            exportDay(day)
            return
        }
        guard let batch = currentBatch else { return }
        exportBatch(batch)
    }

    /// Lô đang làm có hồ sơ trong ngày đang chọn, khi ngày ấy gom từ hai nguồn trở lên: nút Xuất cho xuất riêng từng lô
    /// thay vì cả ngày. Ngày chỉ có một nguồn thì rỗng, vì xuất ngày đã chính là xuất lô đó.
    var exportableLots: [Batch] {
        guard let day = selectedDay, day.sources.count > 1 else { return [] }
        return day.sources.compactMap { source in
            guard case .batch(let id) = source.id else { return nil }
            return batches.first { $0.id == id && !$0.cases.isEmpty }
        }
    }

    /// Xuất riêng một lô của ngày đang chọn: thư mục và ZIP mang tên lô, các bước kiểm như xuất lô thường.
    func exportLot(_ id: UUID) {
        guard !isImporting, !isExporting, let batch = batches.first(where: { $0.id == id }) else { return }
        guard !uploadInProgress else {
            alert = AppAlert(title: "Đang tải lên Drive", message: "Hãy chờ tải xong rồi xuất lại.")
            return
        }
        exportBatch(batch)
    }

    private func exportBatch(_ batch: Batch) {
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            showBlockedBatch(batch, check: check, title: "Chưa xuất được lô \(batch.name)")
            return
        }
        if check.warnings.isEmpty {
            export(batch, conflict: .refuse)
        } else {
            prompt = ExportPrompt(title: "Xuất lô \(batch.name)?", message: check.warnings.joined(separator: "\n"), confirm: "Vẫn xuất") { [weak self] in
                self?.export(batch, conflict: .refuse)
            }
        }
    }

    /// Đúng phần người dùng đã yêu cầu lúc bấm. Hộp hỏi có thể mở lâu: lô hay file thêm sau đó thuộc lần xuất sau.
    private struct DayExportPlan {
        let date: Date
        let title: String
        let lots: [Batch]
        let imported: [ImportedLot]
        let opened: [ExportArchive]
        let destination: URL
    }

    private func exportPlan(for day: DayGroup) -> DayExportPlan? {
        guard case .date(let date) = day.id else { return nil }
        var working: [Batch] = [], imported: [ImportedLot] = [], opened: [ExportArchive] = []
        for source in day.sources {
            switch source.id {
            case .batch(let id):
                working += batches.filter { $0.id == id && !$0.cases.isEmpty }
            case .imported(let id):
                imported += importedLots.filter { $0.id == id }
            case .report(let url):
                for lot in lots where lot.id == url {
                    let names = Set(lot.report.cases.flatMap(\.fileNames) + lot.report.otherFiles)
                    opened.append(ExportArchive(id: "2\(lot.name)\(url.path)", files: names.sorted().map { lot.folder.appendingPathComponent($0) }))
                }
            }
        }
        return DayExportPlan(date: date, title: day.title, lots: working, imported: imported, opened: opened, destination: exportFolder)
    }

    private func exportDay(_ day: DayGroup) {
        guard let plan = exportPlan(for: day) else { return }
        guard !plan.lots.isEmpty || plan.imported.contains(where: { !$0.files.isEmpty }) || plan.opened.contains(where: { !$0.files.isEmpty }) else {
            show(SmartDocError.emptyBatch)
            return
        }
        for lot in plan.lots {
            let check = BatchExporter.check(lot)
            guard check.canExport else {
                showBlockedBatch(lot, check: check, title: "Chưa xuất được ngày \(plan.title)")
                return
            }
        }
        let warnings = plan.lots.flatMap { BatchExporter.check($0).warnings }
        if warnings.isEmpty {
            publishDay(plan, conflict: .refuse)
        } else {
            prompt = ExportPrompt(title: "Xuất ngày \(plan.title)?", message: warnings.joined(separator: "\n"), confirm: "Vẫn xuất") { [weak self] in
                self?.publishDay(plan, conflict: .refuse)
            }
        }
    }

    private func publishDay(_ plan: DayExportPlan, conflict: ExportConflict) {
        isExporting = true
        exportProgress = 0
        let library = library
        Task {
            defer { isExporting = false }
            do {
                var archives = plan.opened
                for lot in plan.imported {
                    let folder = await library.filesFolder(lotID: lot.id)
                    archives.append(ExportArchive(id: "1\(lot.name)\(lot.id.uuidString)", files: lot.files.map { folder.appendingPathComponent($0.name) }))
                }
                let result = try await BatchExporter.exportDay(name: Naming.batchName(for: plan.date), batches: plan.lots, archives: archives, store: store,
                                                               destination: plan.destination, conflict: conflict, progress: { value in
                    Task { @MainActor in AppModel.shared.exportProgress = value }
                })
                // Chốt theo bản đã đem đi xuất: hồ sơ sửa trong lúc xuất vẫn được báo là đã đổi.
                for lot in plan.lots { replace(try await store.markExported(lot.id, revision: lot.revision)) }
                say("Đã xuất \(result.fileCount) file của ngày \(plan.title) vào \(plan.destination.lastPathComponent).")
                if let backup = result.keptBackup {
                    alert = AppAlert(title: "Bản xuất cũ chưa vào được Thùng rác", message: "Bản cũ vẫn được giữ tại:\n\(backup.path)")
                }
                NSWorkspace.shared.activateFileViewerSelecting([result.zip])
            } catch SmartDocError.destinationExists {
                prompt = ExportPrompt(title: "Đã có ngày \(plan.title) ở thư mục xuất",
                                      message: "Thay bằng bản mới? Bản cũ sẽ được chuyển vào Thùng rác.",
                                      confirm: "Thay thế") { [weak self] in self?.publishDay(plan, conflict: .replace) }
            } catch let page as UnreadableDayPage {
                if let lot = plan.lots.first(where: { $0.id == page.batchID }) {
                    showUnreadableExport(lot, filename: page.filename, number: page.number, title: "Chưa xuất được ngày \(plan.title)")
                } else { show(page) }
            } catch { show(error) }
        }
    }

    /// Thông báo của xuất ngày có thể chỉ tới lô khác trong cùng ngày.
    private func canOpenExportTarget(_ batchID: UUID) -> Bool {
        currentBatch?.id == batchID || selectedDay?.sources.contains { $0.id == .batch(batchID) } == true
    }

    /// Xuất lô và Tải lên Drive cùng mở hồ sơ cần sửa trước khi tạo hoặc gửi file.
    func showBlockedBatch(_ batch: Batch, check: ExportCheck, title: String) {
        // Giữ hồ sơ đang xem nếu nó có lỗi, rồi mới tìm theo thứ tự hiển thị trong danh sách.
        let caseID = selectedCase.flatMap { check.casesToReview.contains($0) ? $0 : nil }
            ?? batch.cases.last(where: { check.casesToReview.contains($0.id) })?.id
        alert = AppAlert(title: title, message: check.blockers.joined(separator: "\n"),
                         exportCase: caseID.map { (batch.id, $0) })
    }

    func openExportCase(batchID: UUID, caseID: UUID) {
        guard canOpenExportTarget(batchID), let batch = batches.first(where: { $0.id == batchID }) else { return }
        guard BatchExporter.check(batch).casesToReview.contains(caseID) else {
            say("Hồ sơ này đã được xử lý. Hãy kiểm tra lại lô.", tone: .info)
            return
        }
        searchText = ""
        searchDocument = nil
        let row = DocumentRow.record(batch: batchID, caseID: caseID)
        selectDocumentRows([row])
        viewedKind = .gcn
        rowToReveal = row
    }

    /// Thông báo lỗi trang kèm đích mở. Tên file trong một lô là duy nhất vì lô trùng seri không qua được bước xuất.
    func showUnreadableExport(_ batch: Batch, filename: String, number: Int, title: String? = nil) {
        let error = SmartDocError.unreadableExportPage(filename, number)
        var item = AppAlert(title: title ?? "Chưa xuất được lô \(batch.name)", message: error.localizedDescription)
        for record in batch.cases {
            guard let serial = record.serial else { continue }
            for kind in DocumentKind.allCases where Naming.fileName(serial: serial, kind: kind) == filename {
                let pages = record.pages(kind)
                guard number > 0, number <= pages.count else { continue }
                item.exportCase = (batch.id, record.id)
                item.exportPage = (kind, number, pages[number - 1])
            }
        }
        alert = item
    }

    /// Đọc lại từ kho: trang đã đổi thì không mở theo vị trí cũ. Người dùng đã sang lô khác thì ở nguyên đó.
    /// `stillWanted` xem người dùng có đổi gì sau lúc bấm không, vì chờ kho có thể lâu: tìm kiếm hay nháp mới không được bị xóa.
    func openExportAlert(_ item: AppAlert, stillWanted: () -> Bool = { true }) async {
        guard stillWanted(), let target = item.exportCase else { return }
        guard let page = item.exportPage else {
            openExportCase(batchID: target.batchID, caseID: target.caseID)
            return
        }
        guard canOpenExportTarget(target.batchID), let batch = try? await store.batch(target.batchID),
              canOpenExportTarget(batch.id), stillWanted() else { return }
        guard let pages = batch.cases.first(where: { $0.id == target.caseID })?.pages(page.kind),
              pages.indices.contains(page.number - 1), pages[page.number - 1] == page.page else {
            say("Trang đã thay đổi. Hãy kiểm tra lại lô.", tone: .info)
            return
        }
        replace(batch)
        searchText = ""
        searchDocument = nil
        let row = DocumentRow.record(batch: batch.id, caseID: target.caseID)
        selectDocumentRows([row])
        viewedKind = page.kind
        rowToReveal = row
    }

    private func export(_ batch: Batch, conflict: ExportConflict) {
        isExporting = true
        exportProgress = 0
        let destination = exportFolder
        Task {
            defer { isExporting = false }
            do {
                let result = try await BatchExporter.export(batch: batch, store: store, destination: destination, conflict: conflict, progress: { value in
                    Task { @MainActor in AppModel.shared.exportProgress = value }
                })
                // Chốt theo bản đã đem đi xuất: hồ sơ sửa trong lúc xuất vẫn được báo là đã đổi.
                replace(try await store.markExported(batch.id, revision: batch.revision))
                say("Đã xuất \(result.fileCount) file vào \(destination.lastPathComponent).")
                if let kept = result.keptBackup {
                    alert = AppAlert(title: "Bản xuất cũ chưa vào được Thùng rác", message: "Bản cũ vẫn được giữ tại:\n\(kept.path)")
                }
                NSWorkspace.shared.activateFileViewerSelecting([result.zip])
            } catch SmartDocError.destinationExists {
                prompt = ExportPrompt(title: "Đã có lô \(batch.name) ở thư mục xuất",
                                      message: "Thay bằng bản mới? Bản cũ sẽ được chuyển vào Thùng rác.",
                                      confirm: "Thay thế") { [weak self] in self?.export(batch, conflict: .replace) }
            } catch SmartDocError.unreadableExportPage(let filename, let number) {
                showUnreadableExport(batch, filename: filename, number: number)
            } catch { show(error) }
        }
    }

    // MARK: Mở lô để kiểm tra

    func open(_ urls: [URL]) {
        var scans: [URL] = []
        var ignored: [String] = []
        for url in urls {
            var isDir: ObjCBool = false
            FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir)
            if isDir.boolValue || url.pathExtension.lowercased() == "zip" {
                openLot(url)
            } else if ["pdf", "jpg", "jpeg", "png", "heic", "tif", "tiff"].contains(url.pathExtension.lowercased()) {
                scans.append(url)
            } else {
                ignored.append(url.lastPathComponent)
            }
        }
        if !scans.isEmpty {
            if currentBatch == nil, let batch = batches.first { selection = .batch(batch.id) }
            receive(files: scans)
        }
        // File loại khác không vào đâu cả: nói tên và loại nhận được, thay vì bỏ qua im lặng.
        if let first = ignored.first {
            let rest = ignored.count > 1 ? " và \(ignored.count - 1) file khác" : ""
            say("Không mở được \(first)\(rest): chỉ nhận PDF, ảnh, ZIP hoặc thư mục.", tone: .info)
        }
    }

    func showOpenPanel() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = [.zip, .folder]
        panel.prompt = "Mở"
        if panel.runModal() == .OK { panel.urls.forEach(openLot) }
    }

    var chooseScanFiles: (String) -> [URL] = { message in
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = [.pdf, .jpeg, .png, .heic, .tiff]
        panel.message = message
        panel.prompt = "Thêm"
        return panel.runModal() == .OK ? panel.urls : []
    }

    func showAddScanPanel() {
        let files = chooseScanFiles("Chọn PDF hoặc ảnh cho lượt quét hiện tại.")
        if !files.isEmpty { receive(files: files) }
    }

    func showDocumentFilePanel(batchID: UUID, caseID: UUID?, kind: DocumentKind) {
        guard !updateInProgress, let batch = batches.first(where: { $0.id == batchID }) else { return }
        let message: String
        if let caseID {
            guard let record = batch.cases.first(where: { $0.id == caseID }) else { return }
            message = "Thêm PDF hoặc ảnh vào cuối phần \(kind.rawValue) của hồ sơ \(record.displayName) trong lô \(batch.name)."
        } else {
            message = "Chọn PDF hoặc ảnh \(kind.rawValue) để tạo một hồ sơ mới trong lô \(batch.name)."
        }
        let files = chooseScanFiles(message)
        addDocumentFiles(files, batchID: batchID, caseID: caseID, kind: kind)
    }

    private func openLot(_ url: URL) {
        let isZip = url.pathExtension.lowercased() == "zip"
        let openedRoot = openedRoot
        Task {
            do {
                let (folder, name): (URL, String) = try await Task.detached {
                    if isZip {
                        let result = try ZipReader.extractPDFs(zip: url, into: openedRoot)
                        return (result.folder, url.deletingPathExtension().lastPathComponent)
                    }
                    return (url, url.lastPathComponent)
                }.value
                let report = try await Task.detached { try BatchValidator.validate(folder: folder) }.value
                guard !report.cases.isEmpty || !report.otherFiles.isEmpty else {
                    alert = AppAlert(title: "Không có hồ sơ", message: "Trong \(name) không có file PDF.")
                    return
                }
                lots.removeAll { $0.folder == folder }
                lots.insert(OpenedLot(folder: folder, name: name, report: report, temporary: isZip), at: 0)
                searchText = ""
                selection = .report(folder)
                selectedReportCase = nil
                verifySerials(folder: folder, report: report)
            } catch { show(error) }
        }
    }

    /// Đọc lại seri trên GCN để so với tên file. Chỉ thêm cảnh báo, không sửa gì.
    private func verifySerials(folder: URL, report: BatchReport) {
        guard let index = lots.firstIndex(where: { $0.folder == folder }) else { return }
        lots[index].verifying = true
        Task {
            for item in report.cases where item.gcn != nil && item.serial != nil {
                let issue: BatchIssue? = await withCheckedContinuation { continuation in
                    ocrQueue.addOperation {
                        continuation.resume(returning: BatchValidator.verifySerial(item, reader: SerialReader()))
                    }
                }
                guard let i = lots.firstIndex(where: { $0.folder == folder }) else { return }
                lots[i].verified += 1
                if let issue, let c = lots[i].report.cases.firstIndex(where: { $0.key == item.key }) {
                    lots[i].report.cases[c].issues.append(issue)
                }
            }
            if let i = lots.firstIndex(where: { $0.folder == folder }) { lots[i].verifying = false }
        }
    }

    func close(lot: OpenedLot) {
        lots.removeAll { $0.folder == lot.folder }
        if lot.temporary { try? FileManager.default.removeItem(at: lot.folder) }
        if case .report(lot.folder) = selection { selection = batches.first.map { .batch($0.id) } }
    }

    // MARK: Dữ liệu cũ

    /// PDF mở lại dưới tên mới vẫn là tài liệu đang đọc, nên giữ trang. Chỉ dùng một lần, cho đúng file trong đúng lô:
    /// lô khác có thể có PDF khác nội dung mà trùng tên.
    private var pageAfterRepair: (file: URL, page: Int)?

    func takePageAfterRepair(for url: URL) -> Int {
        defer { pageAfterRepair = nil }
        guard let pageAfterRepair, pageAfterRepair.file.resolvingSymlinksInPath().path == url.resolvingSymlinksInPath().path else { return 0 }
        return pageAfterRepair.page
    }

    /// Lô đã nhập đổi tên ngay trong thư viện. Lô mở từ ngoài được lưu một bản vào thư viện rồi mới đổi tên,
    /// nên nơi mở không bị đụng tới, và lô đang mở được đóng để cùng một hồ sơ không hiện hai lần trong ngày.
    /// `page` là trang đang xem của loại giấy tờ đang chọn.
    func repairFileNames(of item: CaseReport, serial: Serial, page: Int = 0) async -> Bool {
        guard !isBusy, !updateInProgress, let lot = currentLot, let source = selection else { return false }
        let renames = item.fileRenames(serial: serial)
        guard !renames.isEmpty else { return true }
        // Cùng cờ với nhập dữ liệu: cập nhật app và nhập lô khác phải chờ tới khi đổi tên xong.
        isImporting = true
        importProgress = 0
        defer { isImporting = false }
        let saved: ImportedLot
        do {
            if case .imported(let id) = source {
                saved = try await library.renameFiles(lotID: id, renames: renames)
            } else {
                saved = try await library.saveOpenedLot(folder: lot.folder, name: lot.name, renames: renames)
            }
        } catch {
            await reloadLibrary()
            show(error)
            return false
        }
        await reloadLibrary()
        let folder = await library.filesFolder(lotID: saved.id)
        pageAfterRepair = (folder.appendingPathComponent(Naming.fileName(serial: serial, kind: reportKind)), page)
        importedReports[saved.id] = nil
        if !lot.isImported { close(lot: lot) }
        searchText = ""
        selection = .imported(saved.id)
        selectedReportCase = serial.compact
        prepareImportedLot(saved.id)
        say(lot.isImported ? "Đã sửa tên \(renames.count) file." : "Đã lưu bản sửa vào Dữ liệu đã nhập. Bản gốc giữ nguyên.")
        return true
    }

    func reloadLibrary() async {
        let result = await library.loadAll()
        importedLots = result.lots
        damagedImportCount = result.damaged.count
        libraryProblem = result.problem
    }

    func showImportPanel() {
        guard !isImporting else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.prompt = "Nhập"
        panel.message = "Chọn một thư mục lô, hoặc thư mục chứa nhiều lô. App chép PDF vào thư viện riêng, thư mục gốc không đổi."
        if panel.runModal() == .OK, let url = panel.url {
            Task { await importOldData(from: url) }
        }
    }

    /// Trả nil nếu không chạy được; lỗi đã báo cho người dùng.
    @discardableResult
    func importOldData(from folder: URL) async -> ImportReport? {
        guard !isImporting, !updateInProgress else { return nil }
        isImporting = true
        importProgress = 0
        defer { isImporting = false }
        let report: ImportReport
        do {
            report = try await library.importFolder(folder) { value in
                Task { @MainActor in AppModel.shared.importProgress = value }
            }
        } catch {
            show(error)
            await reloadLibrary()
            return nil
        }
        await reloadLibrary()
        report.lotIDs.forEach { importedReports[$0] = nil }
        if let first = report.lotIDs.first {
            searchText = ""
            selection = .imported(first)
            prepareImportedLot(first)
        }
        alert = AppAlert(title: Self.importTitle(report), message: Self.importSummary(report))
        return report
    }

    static func importTitle(_ report: ImportReport) -> String {
        if report.failure != nil { return "Nhập dữ liệu dừng giữa chừng" }
        return report.filesAdded > 0 ? "Đã nhập dữ liệu cũ" : "Không có dữ liệu mới"
    }

    static func importSummary(_ report: ImportReport) -> String {
        var lines = ["Nhập mới \(report.filesAdded) PDF vào \(report.lotsAdded + report.lotsUpdated) lô."]
        if report.duplicates > 0 { lines.append("\(report.duplicates) PDF đã có, không chép lại.") }
        if report.renamed > 0 { lines.append("\(report.renamed) PDF trùng tên nhưng khác nội dung, giữ cả hai và đặt tên mới.") }
        if report.unreadable > 0 { lines.append("\(report.unreadable) PDF không mở được, đã bỏ qua.") }
        if report.skippedZips > 0 { lines.append("\(report.skippedZips) ZIP không dùng được, đã bỏ qua.") }
        if report.skippedFiles > 0 { lines.append("\(report.skippedFiles) file không phải PDF, đã bỏ qua.") }
        if report.skippedFolders > 0 { lines.append("\(report.skippedFolders) thư mục không có PDF, đã bỏ qua.") }
        if report.stoppedByStorage {
            lines.append("Đã dừng vì Mac không đủ dung lượng. Phần đã nhập vẫn giữ nguyên. Hãy giải phóng dung lượng rồi nhập lại, app sẽ tiếp tục phần còn thiếu.")
        } else if let failure = report.failure {
            lines.append("Đã dừng vì lỗi: \(failure) Phần đã nhập vẫn giữ nguyên, nhập lại để tiếp tục.")
        }
        return lines.joined(separator: "\n")
    }

    func prepareImportedLot(_ id: UUID) {
        guard importedReports[id] == nil, let lot = importedLots.first(where: { $0.id == id }),
              loadingImports[id] != lot else { return }
        loadingImports[id] = lot
        importErrors[id] = nil
        let library = library
        Task {
            defer { if loadingImports[id] == lot { loadingImports[id] = nil } }
            let folder = await library.filesFolder(lotID: id)
            do {
                let report = try await Task.detached { try BatchValidator.validate(folder: folder) }.value
                // Lô có thể vừa nhận thêm file trong lúc đọc.
                guard importedLots.first(where: { $0.id == id }) == lot else { return }
                importedReports[id] = OpenedLot(folder: folder, name: lot.name, report: report, temporary: false, isImported: true)
            } catch {
                guard importedLots.first(where: { $0.id == id }) == lot else { return }
                importErrors[id] = error.localizedDescription
            }
        }
    }

    func selectSearchResult(_ result: DocumentSearchResult) {
        selection = result.source
        selectedCase = result.caseID
        selectedReportCase = result.reportID
        if let kind = result.kind {
            if result.caseID != nil { viewedKind = kind } else { reportKind = kind }
        }
        searchDocument = result
    }

    // MARK: Thông báo

    /// Câu dài ở lại lâu hơn để kịp đọc: khoảng 14 ký tự mỗi giây, từ 4 tới 10 giây.
    func say(_ text: String, tone: NoticeTone = .done) {
        notice = text
        noticeTone = tone
        noticeTask?.cancel()
        let seconds = min(10, max(4, Double(text.count) / 14))
        noticeTask = Task {
            try? await Task.sleep(for: .seconds(seconds))
            if !Task.isCancelled { notice = nil }
        }
    }

    func show(_ error: Error) {
        alert = AppAlert(title: "Có lỗi", message: error.localizedDescription)
    }
}
