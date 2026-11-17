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

/// Các khu làm việc trong cùng một cửa sổ: quét hồ sơ GCN như trước nay, Đăng ký đất đai (đơn của người chưa có GCN),
/// và Bản đồ (xem, tra cứu bản đồ địa chính MicroStation). Hai khu đầu có lô theo ngày riêng (`Batch.kind`), danh sách
/// riêng, xuất riêng; khu Bản đồ không có lô, chỉ đọc thư mục bản đồ (`MapModel`).
enum WorkMode: String, CaseIterable, Identifiable {
    case scan
    case landForm
    case map

    var id: String { rawValue }
    var title: String {
        switch self {
        case .scan: return "Quét hồ sơ"
        case .landForm: return "Đăng ký đất đai"
        case .map: return "Bản đồ"
        }
    }
    var symbol: String {
        switch self {
        case .scan: return "doc.viewfinder"
        case .landForm: return "doc.text"
        case .map: return "map"
        }
    }
    /// Phím tắt của lệnh sang khu này (menu Xem), ghi trong tooltip của mục ở thanh dưới (`MainTabBar`).
    var shortcutHint: String {
        switch self {
        case .scan: return "⇧⌘H"
        case .landForm: return "⇧⌘D"
        case .map: return "⇧⌘K"
        }
    }
    /// Loại lô của khu này trong kho. Khu Bản đồ không có lô của riêng nó: việc nền cần một lô (ngày mới, bản quét về)
    /// đi theo khu quét.
    var batchKind: BatchKind? { self == .landForm ? .landForm : nil }
}

@MainActor
final class AppModel: ObservableObject {
    static let shared = AppModel()

    /// Khu đang làm. `batches` vẫn chứa mọi lô của kho (thao tác nền theo mã lô chạy đúng dù đang ở khu nào); nơi nào
    /// liệt kê lô cho người dùng thì lọc theo khu qua `modeBatches`.
    /// Đổi bằng `setMode`, hoặc tự đi theo lô vừa được chọn (`selection`). App nhớ khu qua `UserDefaults "workMode"`; việc ghi
    /// nằm ở cửa sổ chính (`ContentView`), để kiểm thử chỉ dùng model không để lại khu Đăng ký cho tiến trình test sau.
    @Published var mode: WorkMode = WorkMode(rawValue: UserDefaults.standard.string(forKey: "workMode") ?? "") ?? .scan {
        didSet {
            guard mode != oldValue else { return }
            // Bước quét đang dở thuộc về một hồ sơ của khu cũ. Để nguyên thì khung quét của khu mới chốt nhầm đích đó;
            // cất lại, về khu cũ thì trả nếu hồ sơ ấy vẫn còn và giấy đang chờ chưa về. Đích đã chốt lúc mở camera
            // (`armed`) không đụng tới: bản quét đang về vẫn vào đúng lô của nó.
            parkedSteps[oldValue] = step
            step = parkedSteps.removeValue(forKey: mode).flatMap { stillWaits($0) ? $0 : nil } ?? .idle
            syncPhoneLinkTitle()
        }
    }
    private var parkedSteps: [WorkMode: ScanStep] = [:]
    @Published var batches: [Batch] = [] { didSet { batchesRevision &+= 1 } }
    /// Tăng mỗi lần `batches` đổi, để lần đọc lại từ đĩa biết danh sách đã đổi trong lúc chờ kho.
    private var batchesRevision = 0
    /// Các lô của khu đang làm.
    var modeBatches: [Batch] { batches.filter { $0.kind == mode.batchKind } }
    @Published var damagedCount = 0
    @Published var lots: [OpenedLot] = []
    @Published var multipleRows: Set<DocumentRow> = []
    @Published var rowToReveal: DocumentRow?
    @Published var selection: SidebarItem? {
        didSet {
            guard selection != oldValue else { return }
            followSelectionMode()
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
            // Đơn chưa đủ mã thì việc kế tiếp là gõ: mở sẵn đoạn Thông tin. Đơn đã đủ thì mở tờ đơn để xem.
            showFormInfo(currentCase?.form.map { !$0.isReady } ?? false)
        }
    }
    /// Cột chi tiết của hồ sơ đơn đang mở đoạn "Thông tin" (các ô của đơn) thay cho trang giấy. Cửa sổ rộng hiện cả hai
    /// cạnh nhau nên không dùng tới. Với hồ sơ quét luôn là false.
    @Published var showsFormInfo = false

    /// Chỉ gán khi khác: hồ sơ quét đi qua các chỗ này liên tục, không được phát thay đổi thừa cho giao diện.
    private func showFormInfo(_ on: Bool) {
        if showsFormInfo != on { showsFormInfo = on }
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
    /// Tấm Chụp ảnh vừa về và hồ sơ còn thiếu: nút chính của bước kế tiếp tự mở lại camera iPhone một lần (`claimPhotoReopen`).
    /// Gắn với đúng bước đó: bước đổi theo cách khác (bấm Hủy, Quét GT ở hồ sơ khác…) thì không tự mở nữa.
    @Published private var reopenStep: ScanStep?
    var reopensPhoto: Bool { reopenStep != nil && reopenStep == step }
    /// Sheet Đọc phiếu nhường chỗ cho người kế tiếp (Chụp đơn mới, AI đọc tiếp ở nền): nút Chụp ảnh của khung Hồ sơ mới tự
    /// mở camera iPhone một lần, mặt trước căn cước chụp về là thành đơn mới. Hẹn có hạn: nút không kịp nhận thì thôi, camera
    /// không bật lên vào lúc khác.
    @Published private var newFormCameraAt: Date?
    var opensNewFormCamera: Bool { newFormCameraAt != nil }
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
    /// Cửa sổ chính đang hiện trang Cài đặt (mục Cài đặt của thanh dưới, ⌘,) thay cho khu đang làm.
    @Published var showsSettings = false

    /// Mở trang Cài đặt trong cửa sổ chính, tới đúng mục `tab` nếu có (ô Địa bàn của đơn, Đồng bộ với iPhone…).
    func openSettingsPage(_ tab: SettingsTab? = nil) {
        if let tab { UserDefaults.standard.set(tab.rawValue, forKey: SettingsTab.key) }
        showsSettings = true
        NSApp.windows.first { $0.identifier?.rawValue == "main" }?.makeKeyAndOrderFront(nil)
    }
    /// Lượt quét, chụp, nhập mới luôn được làm rõ theo loại giấy; trang đã lưu không tự đổi, tắt hay đổi riêng từng trang ở
    /// nút Làm rõ. Không còn công tắc: người dùng 15/11/2026 "auto tối ưu tốt nhất cho ảnh chụp scan".
    let autoEnhance = true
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
    /// Bản xem PDF đã dựng của vài hồ sơ gần đây (`casePreview`).
    let previewCache = CasePreviewCache()
    private var prefetchTask: Task<Void, Never>?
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

    /// Nút iPhone nhận lượt tự mở lại camera; true đúng một lần cho mỗi tấm.
    func claimPhotoReopen() -> Bool {
        guard reopensPhoto else { return false }
        reopenStep = nil
        return desk == nil && !updateInProgress
    }

    /// Hẹn nút chụp giữa thanh dưới tự mở camera iPhone cho đơn mới (xem `newFormCameraAt`).
    func requestNewFormCamera() { newFormCameraAt = Date() }

    /// Nút chụp giữa thanh dưới nhận lượt mở camera cho đơn mới; true đúng một lần, trong vài giây sau lúc hẹn, khi
    /// không có bước chụp nào đang dở.
    func claimNewFormCamera() -> Bool {
        guard let at = newFormCameraAt else { return false }
        newFormCameraAt = nil
        return Date().timeIntervalSince(at) < 10 && step == .idle && desk == nil && !updateInProgress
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
        dayWatcher = DayChangeWatcher(model: self)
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

    private var trimmedUploadFiles = false

    /// Một lần mỗi lần mở app, ở nền: bỏ PDF dành cho Drive của bản cũ và của lô đã có đủ trên Drive.
    private func trimUploadFilesOnce(_ batches: [Batch]) {
        guard !trimmedUploadFiles else { return }
        trimmedUploadFiles = true
        let store = store
        Task.detached(priority: .utility) { await BatchExporter.trimUploadFiles(batches, store: store) }
    }

    func reload(selectCurrent: Bool = false) async {
        let result = await store.loadAll()
        batches = result.batches
        damagedCount = result.damaged.count
        listsLoaded = true
        trimUploadFilesOnce(result.batches)
        if selectCurrent {
            let now = Date()
            // Mở lại ở khu Bản đồ: chọn lô là kéo cửa sổ về khu quét (`followSelectionMode`), nên chỉ tạo lô hôm nay nếu
            // chưa có; về khu quét thì `setMode` chọn nó.
            if mode == .map {
                if defaultBatch(for: now) == nil { await createToday(on: now, select: false) }
            } else if let today = defaultBatch(for: now) {
                selection = .batch(today.id)
            } else {
                await createToday()
            }
            resumePendingReadings()
            #if DEBUG
            // Chạy thử không cần chạm: `SMARTDOC_CASE=<số seri>` mở thẳng hồ sơ quét mới nhất mang số đó (như
            // `SMARTDOC_MAP_SHEET` của khu Bản đồ).
            if let wanted = ProcessInfo.processInfo.environment["SMARTDOC_CASE"].flatMap(Serial.init),
               let batch = batches.first(where: { $0.cases.contains { $0.serial == wanted } }),
               let record = batch.cases.last(where: { $0.serial == wanted }) {
                open(caseID: record.id, in: batch.id)
            }
            #endif
        }
    }

    /// Lô mới của một khu, rồi chọn nó (`select`). Người dùng đã sang khu khác trong lúc kho ghi thì lô vẫn có, nhưng không
    /// kéo họ về.
    private func createBatch(name: String, kind: BatchKind?, select: Bool = true) async {
        do {
            let batch = try await store.createBatch(name: name, kind: kind)
            batches.insert(batch, at: 0)
            guard select, kind == mode.batchKind else { return }
            searchText = ""
            selection = .batch(batch.id)
        } catch { show(error) }
    }

    /// Lô hôm nay đang được tạo, theo khu.
    private var creatingToday: [WorkMode: Task<Void, Never>] = [:]

    /// Tạo lô hôm nay (`date`) của khu đang làm, rồi chọn nó khi `select`. Hai nơi cùng cần một lúc (vừa đổi khu đã bấm
    /// Đơn mới, thả file đơn, hay đồng hồ vừa qua ngày) thì nơi sau chờ nơi trước, không tạo thêm một lô trùng tên.
    private func createToday(on date: Date = Date(), select: Bool = true) async {
        let wanted = mode
        if let running = creatingToday[wanted] {
            await running.value
            // Nơi trước có thể là lần xét qua ngày, vốn không chọn lô: nơi cần lô để làm thì tự chọn.
            if select, mode == wanted, currentBatch == nil, let made = defaultBatch(for: date) { selection = .batch(made.id) }
            return
        }
        let task = Task { await createBatch(name: Naming.batchName(for: date), kind: wanted.batchKind, select: select) }
        creatingToday[wanted] = task
        await task.value
        creatingToday[wanted] = nil
    }

    // MARK: Qua ngày

    /// Người dùng không bấm, gõ hay cuộn trong app chừng này thì coi như đã rời app: qua ngày là đưa họ sang lô hôm nay.
    static let awayBeforeDaySwitch: TimeInterval = 10 * 60

    /// Ngày mà lô "hôm nay" của app đang ứng với (đầu ngày). App mở qua nửa đêm thì ngày thật đi trước, `refreshDay` đưa nó
    /// theo kịp. Kiểm thử lùi nó lại để giả app đã mở từ hôm trước.
    var currentDay = AppModel.dayStart(Date())
    /// Lần cuối người dùng bấm, gõ hay cuộn trong app, do `DayChangeWatcher` ghi.
    var lastInteraction = Date()
    /// Lô của ngày cũ người dùng còn đứng lúc qua ngày mà chưa đưa sang lô mới được (đang làm dở hay app đang bận).
    /// Lần xét sau đưa sang khi đã được; tự bỏ khi người dùng tự đi chỗ khác.
    private var dayLeftBehind: UUID?
    private var dayRefresh: Task<Void, Never>?
    private var dayWatcher: DayChangeWatcher?
    /// Danh sách lô đã đọc xong lần đầu. Trước đó chưa biết lô hôm nay đã có chưa, nên chưa xét ngày (kẻo tạo trùng).
    private(set) var listsLoaded = false

    /// Cùng lịch với tên lô (`Naming.batchDate`), để so được ngày của lô với ngày app đang ứng với.
    nonisolated static func dayStart(_ date: Date) -> Date { Calendar(identifier: .gregorian).startOfDay(for: date) }

    /// Xét lại ngày khi app vẫn mở: qua nửa đêm, máy thức dậy, app quay lại trước, mỗi phút một lần, hay lệnh Làm mới.
    /// Sang ngày mới thì ngày mới hiện ở thanh bên như lúc mở app: lô hôm nay của khu đang làm được tạo khi chưa có.
    /// Người dùng đang đứng ở lô của ngày cũ thì được đưa sang lô hôm nay khi lô cũ còn trống hoặc họ đã rời app
    /// `awayBeforeDaySwitch`; đang làm dở lúc qua ngày thì ở lại, lần xét sau mới đưa sang. Đang quét, xuất, nhận bản quét
    /// thì chưa đưa. Đang xem lô khác (ngày cũ hơn, dữ liệu đã nhập, lô mở để kiểm tra) thì không đụng.
    /// `manual`: người dùng chọn Làm mới: đọc lại danh sách từ đĩa và đưa sang lô hôm nay ngay, không chờ họ rời app.
    func refreshDay(now: Date = Date(), manual: Bool = false) async {
        // Các lần xét đi lần lượt: thức dậy thường báo cùng lúc qua ngày, máy thức và app quay lại trước.
        let previous = dayRefresh
        let work = Task {
            await previous?.value
            await checkDay(now: now, manual: manual)
        }
        dayRefresh = work
        await work.value
    }

    private func checkDay(now: Date, manual: Bool) async {
        guard listsLoaded else { return }
        let day = Self.dayStart(now)
        if day != currentDay {
            let leftDay = currentDay
            currentDay = day
            // Lô "hôm nay" cũ mà người dùng còn đứng: lô của khu đang làm mang đúng ngày app đã ứng với.
            dayLeftBehind = currentBatch.flatMap { batch in
                batch.kind == mode.batchKind && Naming.batchDate(from: batch.name) == leftDay ? batch.id : nil
            }
        } else if !manual, dayLeftBehind == nil {
            return
        }
        if manual { await rereadLists() }
        if defaultBatch(for: now) == nil { await createToday(on: now, select: false) }
        guard let today = defaultBatch(for: now) else { return }
        guard let left = dayLeftBehind else {
            if selection == nil, !isBusy, mode != .map { selection = .batch(today.id) }
            return
        }
        guard selection == .batch(left), let leftBatch = batches.first(where: { $0.id == left }) else {
            dayLeftBehind = nil
            return
        }
        // Đang xem bản đồ: chọn lô hôm nay sẽ kéo cửa sổ về khu quét. Để lần xét sau, khi đã về khu quét.
        guard !isBusy, mode != .map else { return }
        let away = now.timeIntervalSince(lastInteraction) >= Self.awayBeforeDaySwitch
        guard manual || away || leftBatch.cases.isEmpty else { return }
        dayLeftBehind = nil
        searchText = ""
        selection = .batch(today.id)
    }

    /// Đọc lại danh sách lô và dữ liệu đã nhập từ đĩa. Danh sách đổi trong lúc chờ kho (bản quét vừa lưu, lô vừa tạo)
    /// thì bỏ bản vừa đọc vì bản trong app mới hơn. Đang nhận, xuất hay nhập thì không đọc lại.
    private func rereadLists() async {
        guard !isBusy else { return }
        await LandFormDrafts.flush()
        let revision = batchesRevision
        let result = await store.loadAll()
        if revision == batchesRevision, !isBusy {
            if result.batches != batches {
                batches = result.batches
                previewVersion += 1
            }
            damagedCount = result.damaged.count
        }
        if !isImporting { await reloadLibrary() }
    }

    func newBatch() {
        // Loại lô chốt lúc bấm: đổi khu trong lúc chờ không biến lô quét thành lô đơn.
        let kind = mode.batchKind
        Task {
            // So theo ngày: lô cũ `4.11.26` đã chiếm tên `04.11.26`, và `4.11.26-2` đã chiếm số 2. Chỉ so trong cùng khu:
            // lô quét và lô đơn cùng ngày được trùng tên.
            var name = Naming.batchName(for: Date())
            let day = Naming.batchDate(from: name)
            // Lô thôn (`04.11.26_TamKieu`) không chiếm tên của ngày.
            let sameDay = batches.filter { $0.kind == kind }.map(\.name)
                .filter { Naming.batchDate(from: $0) == day && Naming.batchHamletTag(from: $0) == nil }
            if !sameDay.isEmpty {
                var n = 2
                while sameDay.contains(where: { $0.hasSuffix("-\(n)") }) { n += 1 }
                name = "\(name)-\(n)"
            }
            await createBatch(name: name, kind: kind)
        }
    }

    /// Nhận bản mới của một lô sau khi kho đã ghi.
    func replace(_ batch: Batch) {
        if let i = batches.firstIndex(where: { $0.id == batch.id }) { batches[i] = batch }
        previewVersion += 1
    }

    /// Đổi khu làm việc: bỏ tìm kiếm và vùng chọn của khu cũ, mở lô hôm nay của khu mới (chưa có thì tạo). Không chặn khi
    /// app đang bận: bản quét đang về, đợt chụp, xuất hay tải lên đều theo mã lô nên vẫn về đúng lô của chúng.
    func setMode(_ wanted: WorkMode) {
        // Đang ở trang Cài đặt mà chọn một khu (thanh dưới, menu Xem): rời Cài đặt, kể cả khi đó vẫn là khu đang làm.
        showsSettings = false
        guard wanted != mode else { return }
        let previous = mode
        mode = wanted
        // Khu Bản đồ không có lô: giữ nguyên lô đang chọn, về lại khu cũ thì thấy đúng chỗ đang làm.
        if wanted == .map { return }
        if previous == .map, let batch = currentBatch, batch.kind == wanted.batchKind { return }
        searchText = ""
        multipleRows = []
        if let today = defaultBatch(for: Date()) {
            selection = .batch(today.id)
        } else {
            selection = nil
            Task { _ = await ensureBatch() }
        }
    }

    /// Khu đi theo lô vừa được chọn: mở một kết quả tìm, bản quét về, đợt chụp kết thúc hay dùng lại GT đều đưa cửa sổ
    /// sang đúng khu của lô đó. Lô đã mở để kiểm tra và dữ liệu đã nhập chỉ có ở khu quét.
    private func followSelectionMode() {
        let wanted: WorkMode
        switch selection {
        case .batch(let id):
            guard let batch = batches.first(where: { $0.id == id }) else { return }
            wanted = batch.isLandForm ? .landForm : .scan
        case .report, .imported: wanted = .scan
        case nil: return
        }
        if mode != wanted { mode = wanted }
    }

    /// Bước quét cất lại lúc rời khu còn đúng không: hồ sơ vẫn còn (và trang cần quét lại vẫn là trang đó). Giấy đã về
    /// trong lúc đi vắng thì `clearStep` đã bỏ bước ấy rồi.
    private func stillWaits(_ parked: ScanStep) -> Bool {
        func record(_ batchID: UUID, _ caseID: UUID) -> CaseRecord? {
            batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }
        }
        switch parked {
        case .idle: return false
        case .gt(let batchID, let caseID), .gcn(let batchID, let caseID):
            return record(batchID, caseID) != nil
        case .recapture(let batchID, let caseID, let kind, let page):
            return record(batchID, caseID)?.pages(kind).contains(page) == true
        }
    }

    /// Giấy đang chờ đã về: bước ấy xong, kể cả khi nó đang được cất vì người dùng sang khu kia.
    private func clearStep(waitingFor target: ScanTarget) {
        if stepTarget == target { step = .idle }
        if !parkedSteps.isEmpty { parkedSteps = parkedSteps.filter { Self.target(of: $0.value) != target } }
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
                if case .batch(batch.id) = selection { selection = modeBatches.first.map { .batch($0.id) } }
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
        reopenStep = nil
        cancelWaiting()
    }

    /// Nhận từ Continuity Camera. Pasteboard phải đọc ngay trong lời gọi. Quét tài liệu trả PDF; Chụp ảnh trả một tấm ảnh,
    /// nên bước kế tiếp đi theo từng tấm (`photoNext`).
    func receive(pasteboard: NSPasteboard) -> Bool {
        do {
            let photo = !(pasteboard.pasteboardItems ?? []).contains { $0.types.contains(.pdf) }
            let pages = try ScanImport.payloads(from: pasteboard)
            receive(pages: pages, autoOrient: true, oneShot: photo)
            return true
        } catch {
            show(error)
            return false
        }
    }

    /// Đơn nhiều thửa đang sửa, đủ hai mặt thẻ mà chưa có thửa nào: chờ phiếu kê thửa là việc kế tiếp, trong sheet Đọc phiếu
    /// bằng AI của đơn (`LandFormLink.askForSlip`), không phải một bước của khung quét: phiếu không thành trang của hồ sơ.
    /// Mẫu đơn lấy ở bản nháp đang mở; đơn vừa sinh ra từ lượt quét chưa có nháp thì kho còn mẫu mặc định, mẫu thật là mẫu
    /// dùng lần trước (`LandFormDraft.prefilled`).
    private func wantsSlip(_ record: CaseRecord) -> Bool {
        guard let stored = record.form else { return false }
        let form = LandFormDrafts.shared.existing(record.id)?.record.form
            ?? LandFormDraft.prefilled(stored, memory: LandFormMemory.shared).form
        guard form.template.hasParcelTable, form.filledParcels.isEmpty else { return false }
        let gt = record.gtPages.count
        return gt > 0 && gt % 2 == 0 && LandFormEditLock.shared.isEditing(record.id)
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
        let label = kind.title(form: isFormBatch(batchID))
        say("Đang đọc \(files.count) file \(label)…", tone: .info)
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
                let (prepared, blocked) = await preparePages(pages, autoOrient: false, enhance: enhance,
                                                             cards: kind == .gt && isFormBatch(batchID))
                // addPages chốt mọi trang một lần. GT dùng lại có thể bổ sung vào bản sao của riêng hồ sơ này.
                let (batch, id) = try await store.addPages(batchID: batchID, caseID: caseID, kind: kind, images: prepared.map { $0.suited(to: kind) })
                replace(batch)
                // Đơn mới từ file là đơn đang làm: mở sẵn để gõ, như đơn sinh ra từ lượt quét.
                if caseID == nil, batch.isLandForm { LandFormEditLock.shared.begin(id) }
                let saved = batch.cases.first { $0.id == id }
                let target: ScanTarget = kind == .gcn ? .gcn(batchID: batchID, caseID: id) : .gt(batchID: batchID, caseID: id)
                readFormCard(prepared, target: target, caseID: id)
                // Đã có giấy đang chờ. Camera mở trước đó vẫn giữ đích riêng trong armed.
                clearStep(waitingFor: target)
                if laneTargets[batchID] == target { laneTargets[batchID] = nil }
                if caseID == nil, selection == .batch(batchID), selectedCase == originalSelection, !isSearching {
                    selectedCase = id
                    viewedKind = kind
                    showFormInfo(false)
                    if step == .idle, !awaitingScan {
                        if kind == .gcn {
                            step = .gt(batchID: batchID, caseID: id)
                        } else if !batch.isLandForm {
                            // Hồ sơ đơn không chờ bìa nào sau GT: tờ đơn đã có bản app dựng.
                            step = .gcn(batchID: batchID, caseID: id)
                        }
                    }
                }
                if kind == .gcn, saved?.serialStatus == .pending { startReading(batchID: batchID, caseID: id) }
                var message = "Đã thêm \(pages.count) trang \(label) vào hồ sơ \(saved?.displayName ?? ""), lô \(batch.name)."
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
        await createToday()
        return currentBatch
    }

    /// Đích của bản đã nhận khi chưa chốt được lúc nhận, vì nó phụ thuộc bản đứng trước trong cùng lô.
    private func destination(origin: UUID?) async -> ScanTarget? {
        if let origin, let next = laneTargets.removeValue(forKey: origin) { return next }
        if let current = stepTarget, origin == nil || current.batchID == origin { return current }
        if let origin { return .newCase(batchID: origin) }
        return await ensureBatch().map { .newCase(batchID: $0.id) }
    }

    /// `oneShot`: ảnh của Chụp ảnh (Take Photo), mỗi lượt một tấm; xem `photoNext`.
    private func receive(pages: [PagePayload], autoOrient: Bool, sources: [URL] = [], versions: [URL: FileVersion] = [:],
                         oneShot: Bool = false) {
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
            // Đích chốt trước khi xét trang: mặt thẻ của hồ sơ đơn được cắt riêng (`takesFormCards`).
            var chosen = pinned
            if chosen == nil { chosen = await destination(origin: origin) }
            if let chosen {
                let (prepared, blocked) = await preparePages(pages, autoOrient: autoOrient, enhance: enhance,
                                                             cards: takesFormCards(chosen))
                await commit(prepared, to: chosen, sources: sources, versions: versions, blocked: blocked, oneShot: oneShot)
            }
            for (url, version) in versions { inboxInFlight.remove(InboxFile(url: url, version: version)) }
            pendingReceives -= 1
            if pendingReceives == 0 { laneTargets.removeAll() }
        }
    }

    /// Khi thoát app, chờ cả lượt đã nhận nhưng còn đang xét chiều chữ hoặc lưu xuống đĩa.
    func finishReceiving() async {
        while isReceiving, let work = receiveChain { await work.value }
    }

    /// Đích là mặt thẻ căn cước của một hồ sơ đơn: trang quét bằng Scan Documents được cắt thẻ như ảnh gửi qua mã QR, và
    /// thẻ được đọc để điền họ tên, số CCCD.
    private func takesFormCards(_ target: ScanTarget) -> Bool {
        target.kind == .gt && isFormBatch(target.batchID)
    }

    /// Mặt thẻ vừa vào một hồ sơ đơn (iPhone, Camera trên bàn, nhiều iPhone, thư mục nhận, file): đọc họ tên và số CCCD
    /// rồi điền như ảnh gửi qua mã QR. Đọc ở nền, không giữ hàng đợi lưu. Ảnh toàn khung đi kèm trang được đọc thêm vì mã
    /// QR dày cần nhiều điểm ảnh hơn bản đã cắt.
    private func readFormCard(_ pages: [PagePayload], target: ScanTarget, caseID: UUID) {
        guard takesFormCards(target) else { return }
        let originals = pages.compactMap { $0.original == $0.data ? nil : $0.original }
        Task { await LandFormLink.shared.readScannedCard(originals: originals, batchID: target.batchID, caseID: caseID) }
    }

    /// Xét từng trang ngoài luồng chính. Trang không phù hợp giữ nguyên và được báo lại. `cards`: trang PDF của Scan
    /// Documents thành ảnh thẻ đã cắt (`ScanImport.cardPhoto`), rồi luôn đo chiều chữ như ảnh thẻ qua mã QR.
    private func preparePages(_ pages: [PagePayload], autoOrient: Bool, enhance: Bool,
                              cards: Bool = false) async -> ([PagePayload], [EnhanceBlock]) {
        guard autoOrient || enhance || cards else { return (pages, []) }
        return await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                let results = pages.map { page in
                    autoreleasepool {
                        let card = cards ? ScanImport.cardPhoto(from: page) : page
                        let cut = card.fileExtension != page.fileExtension
                        let oriented = autoOrient || cut ? card.autoOriented() : card
                        return enhance ? oriented.enhanced() : (page: oriented, blocked: nil)
                    }
                }
                continuation.resume(returning: (results.map(\.page), results.compactMap(\.blocked)))
            }
        }
    }

    /// `retrying` là bản lỗi đang thử lại. Lần lưu khác thành công không được đụng tới các bản lỗi.
    private func commit(_ pages: [PagePayload], to target: ScanTarget, sources: [URL], versions: [URL: FileVersion] = [:],
                        retrying: UUID? = nil, blocked: [EnhanceBlock] = [], oneShot: Bool = false) async {
        do {
            // Trang vào GT làm rõ bằng công thức cho thẻ, không san phẳng nền.
            let result = try await store.commit(pages: pages.map { $0.suited(to: target.kind) }, to: target)
            replace(result.batch)
            // Đơn vừa sinh ra từ lượt quét (Quét GT trước) là đơn đang làm: mở sẵn để gõ, và ảnh điện thoại tiếp theo vào
            // đơn này, kể cả khi cột nhập chưa hiện (cột hẹp đang ở tab GT).
            if result.batch.isLandForm {
                switch target {
                case .newCase, .newCaseFromGT: LandFormEditLock.shared.begin(result.caseID)
                default: break
                }
            }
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
            // Vừa sang khu kia, lô hôm nay của khu ấy còn đang tạo nên chưa chọn gì: cũng là đã sang việc khác.
            let otherArea = result.batch.kind != mode.batchKind
            if looksElsewhere || stepElsewhere || otherArea {
                clearStep(waitingFor: target)
                let saved = result.batch.cases.first { $0.id == result.caseID }
                let next = oneShot ? saved.flatMap { photoNext(after: target, record: $0, form: result.batch.isLandForm) }
                    : continuation(of: target, caseID: result.caseID, form: result.batch.isLandForm)
                if retrying == nil, let next { laneTargets[target.batchID] = next }
                say("Đã lưu vào lô \(result.batch.name).")
            } else {
                selection = .batch(target.batchID)
                selectedCase = result.caseID
                viewedKind = target.kind
                // Trang vừa quét là thứ cần kiểm ngay, kể cả khi hồ sơ đơn đang mở đoạn Thông tin.
                showFormInfo(false)
                if oneShot, retrying == nil, let saved = result.batch.cases.first(where: { $0.id == result.caseID }) {
                    advancePhotoStep(after: target, record: saved, form: result.batch.isLandForm)
                } else {
                    advanceStep(after: target, caseID: result.caseID, pageCount: pages.count, retrying: retrying != nil,
                                form: result.batch.isLandForm)
                }
            }
            // Lỡ quét mặt sau trước, hay thẻ vợ trước thẻ chồng: thứ tự trang khác thứ tự vừa quét, nên nói ra.
            if result.frontsMovedUp > 0 || result.husbandMovedUp {
                let notes = [result.frontsMovedUp > 0 ? CardSide.frontMovedNote : nil,
                             result.husbandMovedUp ? CardHolderSex.husbandFirstNote : nil].compactMap { $0 }
                say(([notice ?? ""] + notes).joined(separator: " ").trimmingCharacters(in: .whitespaces))
            }
            let enhanced = pages.filter { $0.enhancement != nil }.count
            if enhanced + blocked.count > 0 {
                let note = blocked.first.map { "Làm rõ \(enhanced)/\(enhanced + blocked.count) trang. \($0.message)" }
                    ?? "Đã bật Làm rõ cho \(enhanced) trang."
                say(((notice ?? "") + " " + note).trimmingCharacters(in: .whitespaces), tone: blocked.isEmpty ? .done : .info)
            }
            if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
            readFormCard(pages, target: target, caseID: result.caseID)
        } catch {
            if retrying == nil { failedScans.append(FailedScan(pages: pages, target: target, sources: sources, versions: versions)) }
            if case SmartDocError.recaptureChanged? = error as? SmartDocError {
                // Bước đang dựa trên trang đã cũ thì trả về, để chọn lại được ngay trên trang hiện tại.
                // Thử lại một bản cũ không được hủy yêu cầu mới, nên chỉ so đúng đích này.
                clearStep(waitingFor: target)
                if let fresh = try? await store.batch(target.batchID) { replace(fresh) }
            }
            show(error)
        }
    }

    /// Giấy còn lại của hồ sơ vừa tạo. Hồ sơ đơn (`form`) bắt đầu bằng GT thì không còn gì phải chờ: tờ đơn đã có bản app
    /// dựng, tên là mã của đơn chứ không đọc từ bìa nào.
    private func continuation(of target: ScanTarget, caseID: UUID, form: Bool) -> ScanTarget? {
        switch target {
        case .newCase(let batchID): return .gt(batchID: batchID, caseID: caseID)
        case .newCaseFromGT(let batchID): return form ? nil : .gcn(batchID: batchID, caseID: caseID)
        default: return nil
        }
    }

    /// Giấy còn thiếu của hồ sơ sau một tấm Chụp ảnh. Mỗi lượt Take Photo chỉ có một tấm, nên chưa đủ trang của loại vừa
    /// chụp (GCN chưa đủ hai trang, thẻ mới một mặt) thì chụp tiếp loại đó cho chính hồ sơ này; đủ rồi thì sang loại còn
    /// trống, như sau một lượt Quét tài liệu nhiều trang. Hồ sơ đơn không chờ tờ đơn (đã có bản app dựng); tờ đơn đã ký dài
    /// ngắn tùy số thửa nên chụp tiếp tới khi người dùng bấm Xong. Quét lại một trang thì không có gì để chụp tiếp.
    func photoNext(after target: ScanTarget, record: CaseRecord, form: Bool) -> ScanTarget? {
        let batchID = target.batchID
        let gcn = record.gcnPages.count
        let gt = record.gtPages.count
        switch target {
        case .recapture: return nil
        case .newCase, .gcn:
            if form || gcn < 2 { return .gcn(batchID: batchID, caseID: record.id) }
            return gt == 0 ? .gt(batchID: batchID, caseID: record.id) : nil
        case .newCaseFromGT, .gt:
            if gt % 2 == 1 { return .gt(batchID: batchID, caseID: record.id) }
            return !form && gcn == 0 ? .gcn(batchID: batchID, caseID: record.id) : nil
        }
    }

    /// Bước kế tiếp sau một tấm Chụp ảnh, và một câu báo đã lưu gì; xem `photoNext`.
    private func advancePhotoStep(after target: ScanTarget, record: CaseRecord, form: Bool) {
        if case .recapture = target {
            step = .idle
            say("Đã thay trang.")
            return
        }
        let batchID = target.batchID
        defer { reopenStep = step == .idle ? nil : step }
        if form, target.kind == .gt, wantsSlip(record) {
            // Phiếu kê là tấm kế tiếp: sheet Đọc phiếu mở ra và tự mở camera iPhone, ảnh về là AI đọc.
            step = .idle
            say("Đã lưu hai mặt thẻ.")
            LandFormLink.shared.askForSlip(LandFormLink.Target(batchID: batchID, caseID: record.id))
            return
        }
        switch photoNext(after: target, record: record, form: form) {
        case .gcn(_, let caseID)? where target.kind == .gcn:
            step = .gcn(batchID: batchID, caseID: caseID)
            say("Đã lưu \(form ? "Đơn" : "GCN") trang \(record.gcnPages.count).")
        case .gcn(_, let caseID)?:
            step = .gcn(batchID: batchID, caseID: caseID)
            say("Đã lưu GT \(record.gtPages.count) trang.")
        case .gt(_, let caseID)? where target.kind == .gt:
            step = .gt(batchID: batchID, caseID: caseID)
            say("Đã lưu mặt trước thẻ.")
        case .gt(_, let caseID)?:
            step = .gt(batchID: batchID, caseID: caseID)
            say(form ? "Đã lưu Đơn." : "Đã lưu GCN \(record.gcnPages.count) trang. Đang đọc số seri trên bìa.")
        default:
            step = .idle
            say(target.kind == .gt
                ? "Đã lưu GT \(record.gtPages.count) trang."
                : (form ? "Đã lưu Đơn." : "Đã lưu GCN \(record.gcnPages.count) trang. Đang đọc số seri trên bìa."))
        }
    }

    private func advanceStep(after target: ScanTarget, caseID: UUID, pageCount: Int, retrying: Bool, form: Bool) {
        // Thử lại một bản cũ không được làm lệch bước đang làm dở.
        if retrying, step != .idle {
            say("Đã lưu bản quét.")
            return
        }
        switch target {
        case .newCase:
            step = .gt(batchID: target.batchID, caseID: caseID)
        case .newCaseFromGT where form:
            step = .idle
            say("Đã lưu GT \(pageCount) trang.")
            if let record = currentCase, record.id == caseID, wantsSlip(record) {
                LandFormLink.shared.askForSlip(LandFormLink.Target(batchID: target.batchID, caseID: caseID))
            }
        case .newCaseFromGT:
            step = .gcn(batchID: target.batchID, caseID: caseID)
            say("Đã lưu GT \(pageCount) trang.")
        case .gt:
            step = .idle
            say("Đã lưu GT \(pageCount) trang.")
        case .gcn:
            step = .idle
            say(form ? "Đã lưu Đơn \(pageCount) trang." : "Đã lưu GCN \(pageCount) trang. Đang đọc số seri trên bìa.")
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
              let destination = chooseHeldPDF("Quét lại-\(item.target.kind.title(form: isFormBatch(item.target.batchID))).pdf") else { return }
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
            say("File đang ghi dở trong thư mục nhận.", tone: .info)
            return .waitForChange
        } catch {
            alert = AppAlert(title: "Có lỗi", message: error.localizedDescription, inboxSource: url)
            return .waitForChange
        }
        return .accepted
    }

    /// Thư mục chứa các bản đã xuất (thư mục theo ngày và ZIP). Chưa xuất lần nào thì tạo sẵn để Finder có chỗ mở.
    func showExportFolderInFinder() {
        // Khu Đăng ký mở đúng nơi đơn được xuất ra, không phải thư mục của lô quét.
        let folder = mode == .landForm ? formExportFolder : exportFolder
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        openInFinder(folder)
    }

    /// Mở một thư mục trong Finder. Thay được khi kiểm thử, để test không bật cửa sổ Finder.
    var openInFinder: (URL) -> Void = { NSWorkspace.shared.open($0) }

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
            showFormInfo(false)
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
            showFormInfo(false)
        }
        clearStep(waitingFor: target)
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        readFormCard([page], target: target, caseID: result.caseID)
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
            syncPhoneLinkTitle()
        } catch { show(error) }
    }

    /// Trang chụp trên điện thoại gọi ô GCN là "Đơn" khi ảnh đang vào lô đơn. Gọi lúc mở cổng và mỗi lần đổi khu, vì cổng
    /// đang mở gửi ảnh vào lô đang chọn của khu đang làm.
    private func syncPhoneLinkTitle() {
        guard let hub = phoneLink else { return }
        let wanted = mode == .landForm ? PhoneLinkBoard.formTitle : DocumentKind.gcn.rawValue
        guard hub.gcnTitle != wanted else { return }
        hub.gcnTitle = wanted
        // Trang đã mở trên điện thoại giữ nhãn nút lúc tải: máy đang nối phải tải lại mới thấy tên mới.
        if !hub.board.lanes.isEmpty {
            say("Đã đổi khu trong lúc iPhone đang nối qua mã QR. Trên iPhone, tải lại trang (hoặc quét lại mã) để nút chụp gọi đúng tên \(wanted).",
                tone: .info)
        }
    }

    /// Người ở Mac đang gõ một đơn khác: trang từ điện thoại vẫn lưu đúng chỗ, nhưng không kéo màn hình khỏi đơn đang gõ.
    private func isTypingAnotherForm(than caseID: UUID) -> Bool {
        currentCase?.isForm == true && selectedCase != caseID
    }

    func stopPhoneLink() {
        phoneLink?.stop()
        phoneLink = nil
    }

    /// Một iPhone vừa chuyển sang bổ sung hồ sơ có sẵn (chọn trên điện thoại hay bấm trên Mac): mở đúng hồ sơ ấy để
    /// người ở Mac thấy trang về, nếu họ đang xem lô đó và không bận việc khác.
    private func showPhoneSupplement(batchID: UUID, caseID: UUID, lane: PhoneLane) {
        let record = batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }
        if case .batch(batchID) = selection, step == .idle, desk == nil, !isTypingAnotherForm(than: caseID) { selectedCase = caseID }
        let name = record?.form.map(\.title) ?? record?.serial?.description ?? "hồ sơ chưa có tên"
        say("\(lane.name) chụp bổ sung vào \(name).", tone: .info)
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
        let flipped = (result.frontsMovedUp > 0 ? " " + CardSide.frontMovedNote : "")
            + (result.husbandMovedUp ? " " + CardHolderSex.husbandFirstNote : "")
        let label = target.kind.title(form: result.batch.isLandForm)
        if case .batch(target.batchID) = selection, step == .idle, desk == nil, !isTypingAnotherForm(than: result.caseID) {
            selectedCase = result.caseID
            viewedKind = target.kind
            say("\(lane.name): trang \(count) của \(label).\(flipped)")
        } else {
            say("\(lane.name): trang \(count) của \(label), lô \(result.batch.name).\(flipped)")
        }
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        readFormCard([page], target: target, caseID: result.caseID)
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

    private var stepTarget: ScanTarget? { Self.target(of: step) }

    private static func target(of step: ScanStep) -> ScanTarget? {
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
                say("Đã dùng GT của \(gtSourceName(source.caseID) ?? source.name).")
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
            // Hồ sơ đơn có GT rồi thì không chờ bìa nào: tờ đơn đã có bản app dựng.
            step = record.isForm ? .idle : .gcn(batchID: batchID, caseID: caseID)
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
                say("Đã chuyển \(pages.count) trang sang \(kind == .gcn ? "GT" : record.title(of: .gcn)).")
            } catch { show(error) }
        }
    }

    func swapDocuments(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                let result = try await store.swapDocuments(batchID: batch.id, caseID: record.id)
                apply(result, batchID: batch.id, caseID: record.id)
                say("Đã đổi chỗ \(record.title(of: .gcn)) và GT.")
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
            for record in batch.cases where record.serialStatus == .pending && !record.isForm {
                startReading(batchID: batch.id, caseID: record.id)
            }
        }
    }

    /// Đọc số seri của một hồ sơ ở nền. Đồng bộ với iPhone gọi cho hồ sơ quét iPhone gửi sang mà chưa đọc xong.
    func startReading(batchID: UUID, caseID: UUID) {
        let store = store
        Task {
            guard let batch = try? await store.batch(batchID), let record = batch.cases.first(where: { $0.id == caseID }) else { return }
            // Hồ sơ đơn không có bìa và không có số seri: tên là mã của đơn.
            guard !record.isForm else { return }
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
        guard let batch = currentBatch, !record.isForm else { return }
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
        guard let batch = currentBatch, !record.isForm else { return }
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

    /// Hồ sơ đứng ngay dưới các hồ sơ sắp xóa trong danh sách (mới nhất trước), không còn thì ngay trên: xóa xong mở luôn
    /// hồ sơ kề bên như Mail, khỏi bấm chọn lại mới làm tiếp được. Nil khi lô không còn hồ sơ nào khác.
    func caseAfterDeleting(_ ids: Set<UUID>, in batch: Batch) -> UUID? {
        let listed = Array(batch.cases.reversed())
        guard let last = listed.lastIndex(where: { ids.contains($0.id) }) else { return nil }
        return listed[(last + 1)...].first { !ids.contains($0.id) }?.id ?? listed[..<last].last { !ids.contains($0.id) }?.id
    }

    func delete(_ record: CaseRecord) {
        guard let batch = currentBatch else { return }
        let next = caseAfterDeleting([record.id], in: batch)
        Task {
            do {
                replace(try await store.deleteCase(batchID: batch.id, caseID: record.id))
                if selectedCase == record.id { selectedCase = next }
                if step == .gt(batchID: batch.id, caseID: record.id) || step == .gcn(batchID: batch.id, caseID: record.id) { step = .idle }
            } catch { show(error) }
        }
    }

    /// Lô có hồ sơ này, kể cả khi danh sách đang xem cả ngày.
    func batch(containing caseID: UUID) -> Batch? {
        batches.first { batch in batch.cases.contains { $0.id == caseID } }
    }

    /// Hồ sơ trùng seri: giữ `record`, xóa các bản còn lại của nhóm (`SerialDuplicates`). iPhone xóa theo khi đồng bộ.
    func keepDuplicate(_ record: CaseRecord) {
        guard let batch = batch(containing: record.id), let group = SerialDuplicates.group(of: record.id, in: batch) else { return }
        delete(rows: Set(group.filter { $0.id != record.id }.map { .record(batch: batch.id, caseID: $0.id) }))
    }

    /// Mở một hồ sơ của lô và cuộn danh sách tới nó.
    func open(caseID: UUID, in batchID: UUID) {
        let row = DocumentRow.record(batch: batchID, caseID: caseID)
        searchText = ""
        searchDocument = nil
        selectDocumentRows([row])
        rowToReveal = row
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
                    let next = caseAfterDeleting(ids, in: group.batch)
                    replace(try await store.deleteCases(batchID: group.batch.id, caseIDs: ids))
                    deleted += group.records
                    if let selectedCase, ids.contains(selectedCase) { self.selectedCase = next }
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

    /// Camera trên bàn đã bỏ khỏi giao diện (15/11/2026): mọi cách chụp đi qua iPhone.
    var prefersDeskCapture: Bool { false }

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

    /// Dựng tờ đơn của một hồ sơ đơn chưa có trang quét (`LandFormDocuments`). Thay được khi kiểm thử.
    var composeFormDocument: (_ batchID: UUID, _ record: CaseRecord, _ withCards: Bool) async -> PDFDocument? = { batchID, record, withCards in
        await LandFormDocuments.document(batchID: batchID, record: record, withCards: withCards)
    }

    func casePreview(for record: CaseRecord, kind: DocumentKind, enhanced: Bool, original: UUID?) async -> CasePreview {
        guard let batch = currentBatch else { return .unavailable }
        return await casePreview(for: record, in: batch.id, kind: kind, enhanced: enhanced, original: original)
    }

    /// Bản xem của hồ sơ trang quét đi qua `previewCache`: hồ sơ vừa xem hay đã dựng sẵn mở ngay, không dựng lại PDF (mỗi
    /// lần dựng 0,5–1 giây vì phải làm rõ cả trang). Khóa gồm mọi thứ đổi được bản dựng: file trang (chụp lại, cắt lại ra file
    /// mới), giờ sửa file, cỡ, độ xoay, làm rõ, căn mép.
    private func casePreview(for record: CaseRecord, in batchID: UUID, kind: DocumentKind, enhanced: Bool,
                             original: UUID?) async -> CasePreview {
        let pages = record.pages(kind)
        // Ô Đơn chưa có trang quét: xem bản app dựng từ thông tin đã gõ, đúng như sẽ in và xuất.
        if record.usesComposedForm(kind) {
            return await composeFormDocument(batchID, record, false).map { .ready($0) } ?? .unavailable
        }
        guard !pages.isEmpty else { return .unavailable }
        var sources: [PDFComposer.Source] = []
        var key: [String] = []
        for page in pages {
            let url = await store.pageURL(batchID: batchID, page: page)
            let enhancement = enhanced ? page.enhancement : nil
            let fit = page.fitsPaper(in: kind) && page.id != original
            sources.append(.page(url: url, rotation: page.rotation, enhancement: enhancement, fit: fit))
            let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate)?.timeIntervalSince1970 ?? 0
            key.append("\(url.path)|\(modified)|\(page.width)x\(page.height)|\(page.rotation)|\(enhancement?.rawValue ?? "-")|\(fit)")
        }
        let list = sources
        return await previewCache.preview(key.joined(separator: "\n")) {
            await Task.detached(priority: .userInitiated) {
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
    }

    /// Dựng sẵn ở nền bản xem người dùng sắp mở: loại giấy còn lại của hồ sơ đang xem, rồi hồ sơ ngay dưới và ngay trên trong
    /// danh sách (phím mũi tên). Lần lượt từng bản, để không tranh máy với bản đang mở hay bản quét đang về.
    func prefetchPreviews(around record: CaseRecord, kind: DocumentKind) {
        guard let batch = currentBatch, !record.isForm else { return }
        let listed = Array(batch.cases.reversed())
        guard let index = listed.firstIndex(where: { $0.id == record.id }) else { return }
        var targets: [(CaseRecord, DocumentKind)] = []
        let other: DocumentKind = kind == .gcn ? .gt : .gcn
        if !record.pages(other).isEmpty { targets.append((record, other)) }
        for neighbour in [index + 1, index - 1] where listed.indices.contains(neighbour) {
            let next = listed[neighbour]
            if !next.isForm, !next.gcnPages.isEmpty { targets.append((next, .gcn)) }
        }
        prefetchTask?.cancel()
        prefetchTask = Task { [batchID = batch.id] in
            // Chờ một nhịp: đang giữ phím mũi tên lướt qua thì khỏi dựng sẵn cho từng dòng lướt qua.
            try? await Task.sleep(for: .milliseconds(350))
            for (item, itemKind) in targets {
                guard !Task.isCancelled else { return }
                _ = await casePreview(for: item, in: batchID, kind: itemKind, enhanced: true, original: nil)
            }
        }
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
            do {
                replace(try await store.markUploaded(id, revision: revision, layout: PaperFit.layoutVersion))
                // Đã có đủ trên Drive: PDF dành cho Drive hết việc, chỉ giữ MD5 để lần gửi lại vẫn so trùng được.
                await BatchExporter.releaseUploadFiles(batchID: id, revision: revision, store: store)
            } catch { show(error) }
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
        // Lô đơn xuất từng lô vào thư mục riêng: xuất ngày gom file phẳng của lô quét, không kèm đơn.
        if mode == .landForm {
            if let batch = currentBatch { exportFormLot(batch.id) }
            return
        }
        if let day = selectedDay {
            exportDay(day)
            return
        }
        guard let batch = currentBatch else { return }
        exportBatch(batch)
    }

    /// Thư mục con của thư mục xuất dành cho lô đơn, để bản xuất của đơn không chạm bản xuất của lô quét.
    static let formExportFolderName = LandFormExport.folderName
    var formExportFolder: URL { exportFolder.appendingPathComponent(Self.formExportFolderName) }

    /// Nơi xuất của một lô, theo loại lô chứ không theo khu đang làm.
    func exportDestination(for batch: Batch) -> URL { batch.isLandForm ? formExportFolder : exportFolder }

    /// Chữ đang gõ dở ở đoạn Thông tin phải vào kho trước khi kiểm và dựng file, nên lô đơn lấy bản mới nhất sau bước đó.
    private func exportFormLot(_ id: UUID) {
        Task {
            await LandFormDrafts.flush()
            guard !isExporting, let batch = batches.first(where: { $0.id == id }) else { return }
            exportBatch(batch)
        }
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
        if batch.isLandForm { exportFormLot(batch.id) } else { exportBatch(batch) }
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
        // Đơn chưa xuất được vì thiếu thông tin: chỗ sửa là đoạn Thông tin, không phải trang giấy.
        if currentCase?.isForm == true { showFormInfo(true) }
        rowToReveal = row
    }

    /// Thông báo lỗi trang kèm đích mở. Tên file trong một lô là duy nhất vì lô trùng seri không qua được bước xuất.
    func showUnreadableExport(_ batch: Batch, filename: String, number: Int, title: String? = nil) {
        let error = SmartDocError.unreadableExportPage(filename, number)
        var item = AppAlert(title: title ?? "Chưa xuất được lô \(batch.name)", message: error.localizedDescription)
        // Lô đơn xuất theo cây `<thôn>/<mã>/`: chỉ so tên file, và để lõi tìm hồ sơ (không phân biệt hoa thường như ổ đĩa).
        let name = batch.isLandForm ? (filename as NSString).lastPathComponent : filename
        let formCase = batch.isLandForm ? LandFormExport.caseID(forFile: name, in: batch) : nil
        func fold(_ text: String) -> String { text.precomposedStringWithCanonicalMapping.lowercased() }
        let isFile: (String?) -> Bool = batch.isLandForm ? { $0.map(fold) == fold(name) } : { $0 == name }
        for record in batch.cases where !batch.isLandForm || record.id == formCase {
            for kind in DocumentKind.allCases where isFile(record.exportFileName(kind)) {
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

    /// Lệnh xuất một lô của lõi. Thay được khi kiểm thử, để xem lô nào được xuất và tới đâu.
    var exportRunner: (_ batch: Batch, _ store: BatchStore, _ destination: URL, _ conflict: ExportConflict,
                       _ progress: @escaping @Sendable (Double) -> Void) async throws -> ExportResult = { batch, store, destination, conflict, progress in
        try await BatchExporter.export(batch: batch, store: store, destination: destination, conflict: conflict, progress: progress)
    }

    func export(_ batch: Batch, conflict: ExportConflict) {
        isExporting = true
        exportProgress = 0
        let destination = exportDestination(for: batch)
        Task {
            defer { isExporting = false }
            do {
                let result = try await exportRunner(batch, store, destination, conflict, { value in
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
        var forms: [URL] = []
        var ignored: [String] = []
        for url in urls {
            var isDir: ObjCBool = false
            FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir)
            let type = url.pathExtension.lowercased()
            if isDir.boolValue || type == "zip" {
                // Lô để kiểm tra chỉ có ở khu quét: mở xong thì cửa sổ tự về khu quét theo lô vừa chọn.
                openLot(url)
            } else if type == "pdf", LandFormImport.looksLikeForm(pdf: url) {
                // File đơn có sẵn (có lớp chữ thật) không phải bản quét: thành hồ sơ đơn ở khu Đăng ký.
                forms.append(url)
            } else if ["pdf", "jpg", "jpeg", "png", "heic", "tif", "tiff"].contains(type) {
                scans.append(url)
            } else {
                ignored.append(url.lastPathComponent)
            }
        }
        if !scans.isEmpty {
            if currentBatch == nil, let batch = modeBatches.first { selection = .batch(batch.id) }
            receive(files: scans)
        }
        if !forms.isEmpty { importFormFiles(forms) }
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

    /// Hộp chọn file PDF đơn có sẵn. Thay được khi kiểm thử.
    var chooseFormFiles: () -> [URL] = {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = [.pdf]
        panel.message = "Chọn file PDF Đơn đăng ký đất đai"
        panel.prompt = "Nhập"
        return panel.runModal() == .OK ? panel.urls : []
    }

    /// Lệnh "Nhập đơn từ file PDF…".
    func showFormImportPanel() {
        guard !updateInProgress else { return }
        let files = chooseFormFiles()
        if !files.isEmpty { importFormFiles(files) }
    }

    /// File đơn đang chờ nhập, và lượt nhập đang chạy.
    private var pendingFormFiles: [URL] = []
    private var formImport: Task<Void, Never>?

    /// Sang khu Đăng ký rồi nhập. Thả nhiều file một lúc thì cửa sổ đưa từng file tới đây: gom lại thành một lượt nhập (một
    /// lời báo, một lần dò trùng), và lượt sau chờ lượt trước. Lô hôm nay của khu ấy có sẵn trước khi nhập, để phần nhập
    /// không tạo thêm một lô trùng tên trong lúc lô ấy đang được tạo.
    func importFormFiles(_ files: [URL]) {
        setMode(.landForm)
        let scheduled = !pendingFormFiles.isEmpty
        pendingFormFiles += files
        guard !scheduled else { return }
        let previous = formImport
        formImport = Task {
            await previous?.value
            _ = await ensureBatch()
            let all = pendingFormFiles
            pendingFormFiles = []
            await importForms(from: all)
        }
    }

    func showAddScanPanel() {
        let files = chooseScanFiles("Chọn PDF hoặc ảnh")
        if !files.isEmpty { receive(files: files) }
    }

    func showDocumentFilePanel(batchID: UUID, caseID: UUID?, kind: DocumentKind) {
        guard !updateInProgress, let batch = batches.first(where: { $0.id == batchID }) else { return }
        let message: String
        if let caseID {
            guard let record = batch.cases.first(where: { $0.id == caseID }) else { return }
            message = "Thêm \(record.title(of: kind)) · \(record.displayName)"
        } else {
            message = "Hồ sơ mới từ file \(kind.title(form: batch.isLandForm)) · lô \(batch.name)"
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
        if case .report(lot.folder) = selection { selection = modeBatches.first.map { .batch($0.id) } }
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
        panel.message = "Chọn thư mục lô"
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
            lines.append("Đã dừng vì Mac không đủ dung lượng. Giải phóng dung lượng rồi nhập lại.")
        } else if let failure = report.failure {
            lines.append("Đã dừng vì lỗi: \(failure)")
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
        // Kết quả tìm là một giấy tờ: mở đúng giấy tờ ấy, không mở đoạn Thông tin của hồ sơ đơn.
        if result.caseID != nil { showFormInfo(false) }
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
