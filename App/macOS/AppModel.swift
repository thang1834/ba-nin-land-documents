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
    case recapture(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID)
}

/// Bản quét đã nhận nhưng chưa lưu được; giữ lại để thử lại.
struct FailedScan: Identifiable {
    let id = UUID()
    let pages: [PagePayload]
    let target: ScanTarget
    let sources: [URL]
}

enum SidebarItem: Hashable {
    case batch(UUID)
    case report(URL)
    case imported(UUID)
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

    /// File ứng với mã đang chọn, nếu đó là PDF rời của lô đã nhập.
    func looseFile(_ id: String?) -> URL? {
        guard isImported, let id, report.otherFiles.contains(where: { Self.looseID($0) == id }) else { return nil }
        return folder.appendingPathComponent(String(id.dropFirst(Self.looseID("").count)))
    }
}

/// Hồ sơ có GT dùng lại được.
struct GTSource: Identifiable, Hashable {
    var id: UUID { caseID }
    let batchID: UUID
    let caseID: UUID
    let name: String
    let pageCount: Int
    /// Tên lô, chỉ có khi nguồn ở lô khác.
    let otherBatch: String?

    var title: String {
        let base = "\(name) (GT \(pageCount) trang)"
        return otherBatch.map { "\(base), lô \($0)" } ?? base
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
}

struct ExportPrompt: Identifiable {
    let id = UUID()
    let title: String
    let message: String
    let confirm: String
    let action: () -> Void
}

@MainActor
final class AppModel: ObservableObject {
    static let shared = AppModel()

    @Published var batches: [Batch] = []
    @Published var damagedCount = 0
    @Published var lots: [OpenedLot] = []
    @Published var selection: SidebarItem? {
        didSet {
            guard selection != oldValue, case .imported = selection else { return }
            selectedReportCase = nil
            prepareImportedLot()
        }
    }
    @Published var selectedCase: UUID? {
        didSet { if selectedCase != oldValue { viewedKind = currentCase?.preferredKind ?? .gcn } }
    }
    /// Nằm ở đây vì trang chi tiết chưa tồn tại khi bản quét đầu tiên của lô về tới.
    @Published var viewedKind: DocumentKind = .gcn
    @Published var selectedReportCase: String?
    @Published var step: ScanStep = .idle
    @Published var notice: String?
    @Published var alert: AppAlert?
    @Published var prompt: ExportPrompt?
    @Published var isExporting = false
    @Published var importedLots: [ImportedLot] = []
    @Published var damagedImportCount = 0
    /// Lý do chưa dùng được thư viện. Lần nhập sau tự thử lại.
    @Published var libraryProblem: String?
    @Published var isImporting = false
    @Published var importProgress = 0.0
    /// Báo cáo của lô đã nhập, dựng khi mở lần đầu vì phải đọc từng PDF.
    @Published private(set) var importedReports: [UUID: OpenedLot] = [:]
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
    /// False khi kiểm thử truyền nguồn ảnh giả: không mở camera, không hỏi quyền.
    private(set) var deskUsesCamera = true

    let store: BatchStore
    let library: ImportLibrary
    lazy var deskCamera = DeskCameraController()
    private let openedRoot: URL
    private let ocrQueue = OperationQueue()
    private var noticeTask: Task<Void, Never>?
    private var receiveChain: Task<Void, Never>?
    private var pendingReceives = 0 { didSet { isReceiving = pendingReceives > 0 } }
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
        armedEnhance = autoEnhance
        switch step {
        case .idle:
            armed = currentBatch.map { kind == .gt ? .newCaseFromGT(batchID: $0.id) : .newCase(batchID: $0.id) }
        case .gt(let batchID, let caseID):
            armed = .gt(batchID: batchID, caseID: caseID)
        case .gcn(let batchID, let caseID):
            armed = .gcn(batchID: batchID, caseID: caseID)
        case .recapture(let batchID, let caseID, let kind, let pageID):
            armed = .recapture(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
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
        inbox = InboxWatcher(folder: inboxFolder) { [weak self] url in self?.receiveFromInbox(url) ?? false }
    }

    // MARK: Lô

    var exportFolder: URL {
        get {
            if let path = UserDefaults.standard.string(forKey: "exportFolder") { return URL(fileURLWithPath: path) }
            return FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("SmartDoc")
        }
        set {
            UserDefaults.standard.set(newValue.path, forKey: "exportFolder")
            objectWillChange.send()
        }
    }

    /// Thư mục dự phòng: quét bằng menu Finder vào đây, file tự vào app.
    var inboxFolder: URL { exportFolder.appendingPathComponent("Nhận từ iPhone") }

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
            let name = Naming.batchName(for: Date())
            if let today = batches.first(where: { $0.name == name }) {
                selection = .batch(today.id)
            } else {
                await createBatch(name: name)
            }
            resumePendingReadings()
        }
    }

    private func createBatch(name: String) async {
        do {
            let batch = try await store.createBatch(name: name)
            batches.insert(batch, at: 0)
            selection = .batch(batch.id)
        } catch { show(error) }
    }

    func newBatch() {
        Task {
            var name = Naming.batchName(for: Date())
            if batches.contains(where: { $0.name == name }) {
                var n = 2
                while batches.contains(where: { $0.name == "\(name)-\(n)" }) { n += 1 }
                name = "\(name)-\(n)"
            }
            await createBatch(name: name)
        }
    }

    private func replace(_ batch: Batch) {
        if let i = batches.firstIndex(where: { $0.id == batch.id }) { batches[i] = batch }
        previewVersion += 1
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
            receive(pages: try ScanImport.payloads(from: pasteboard))
            return true
        } catch {
            show(error)
            return false
        }
    }

    func receive(files: [URL]) {
        do {
            receive(pages: try files.flatMap { try ScanImport.payloads(fromFile: $0) })
        } catch { show(error) }
    }

    private func ensureBatch() async -> Batch? {
        if let batch = currentBatch { return batch }
        let name = Naming.batchName(for: Date())
        if let today = batches.first(where: { $0.name == name }) {
            selection = .batch(today.id)
            return today
        }
        await createBatch(name: name)
        return currentBatch
    }

    /// Đích của bản đã nhận khi chưa chốt được lúc nhận, vì nó phụ thuộc bản đứng trước trong cùng lô.
    private func destination(origin: UUID?) async -> ScanTarget? {
        if let origin, let next = laneTargets.removeValue(forKey: origin) { return next }
        if let current = stepTarget, origin == nil || current.batchID == origin { return current }
        if let origin { return .newCase(batchID: origin) }
        return await ensureBatch().map { .newCase(batchID: $0.id) }
    }

    private func receive(pages: [PagePayload], sources: [URL] = []) {
        guard !pages.isEmpty else { return }
        // Bản quét thuộc về yêu cầu camera đã mở nó. Chốt và trả yêu cầu ngay tại đây, trước mọi bước chờ:
        // đổi lô, Hủy chờ hay mở camera cho người tiếp theo sau lúc này không được chuyển hướng bản quét.
        var pinned = cameraMayBeOpen ? armed : nil
        let enhance = (cameraMayBeOpen ? armedEnhance : nil) ?? autoEnhance
        cancelWaiting()
        // Không có yêu cầu camera: nơi nhận vẫn là lô đang làm lúc này. Khi hàng đợi rỗng thì biết ngay đích;
        // còn bản đang chờ phía trước thì chỉ chốt lô, đích tính đúng lượt để GCN rồi GT vào cùng một hồ sơ.
        if pinned == nil, pendingReceives == 0 { pinned = stepTarget }
        let origin = pinned?.batchID ?? stepTarget?.batchID ?? currentBatch?.id
        let previous = receiveChain
        pendingReceives += 1
        receiveChain = Task {
            await previous?.value
            let marked = enhance ? await marked(pages) : (pages, [])
            var chosen = pinned
            if chosen == nil { chosen = await destination(origin: origin) }
            if let chosen { await commit(marked.0, to: chosen, sources: sources, blocked: marked.1) }
            pendingReceives -= 1
            if pendingReceives == 0 { laneTargets.removeAll() }
        }
    }

    /// Xét từng trang ngoài luồng chính. Trang không phù hợp giữ nguyên và được báo lại.
    private func marked(_ pages: [PagePayload]) async -> ([PagePayload], [EnhanceBlock]) {
        await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                let results = pages.map { $0.enhanced() }
                continuation.resume(returning: (results.map(\.page), results.compactMap(\.blocked)))
            }
        }
    }

    /// `retrying` là bản lỗi đang thử lại. Lần lưu khác thành công không được đụng tới các bản lỗi.
    private func commit(_ pages: [PagePayload], to target: ScanTarget, sources: [URL], retrying: UUID? = nil,
                        blocked: [EnhanceBlock] = []) async {
        do {
            let result = try await store.commit(pages: pages, to: target)
            replace(result.batch)
            for url in sources { try? FileManager.default.removeItem(at: url) }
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
            let enhanced = pages.filter { $0.enhancement != nil }.count
            if enhanced + blocked.count > 0 {
                let note = blocked.first.map { "Làm rõ \(enhanced)/\(enhanced + blocked.count) trang. \($0.message)" }
                    ?? "Đã bật Làm rõ cho \(enhanced) trang."
                say(((notice ?? "") + " " + note).trimmingCharacters(in: .whitespaces))
            }
            if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        } catch {
            if retrying == nil { failedScans.append(FailedScan(pages: pages, target: target, sources: sources)) }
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

    func retryFailedScan() {
        for failed in failedScans {
            pendingReceives += 1
            let previous = receiveChain
            receiveChain = Task {
                await previous?.value
                await commit(failed.pages, to: failed.target, sources: failed.sources, retrying: failed.id)
                pendingReceives -= 1
            }
        }
    }

    func discardFailedScan() {
        if !failedScans.isEmpty { failedScans.removeFirst() }
    }

    /// Trả false để thư mục nhận giữ file lại và thử sau.
    private func receiveFromInbox(_ url: URL) -> Bool {
        guard !updateInProgress else { return false }
        do {
            receive(pages: try ScanImport.payloads(fromFile: url), sources: [url])
        } catch { show(error) }
        return true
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
        case .recapture:
            return nil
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
        let session = DeskSession(
            plan: plan,
            capture: capture ?? { try await camera.capturePhoto() },
            prepare: { [unowned self] in
                // Chốt lúc bấm chụp, như xoay và cắt.
                let chosen = process ?? camera.processor
                guard autoEnhance else { return chosen }
                return { data in try await chosen(data).enhanced().page }
            },
            save: { [unowned self] page, target in try await saveDeskPage(page, to: target) },
            abandon: { [unowned self] shot in
                failedScans.append(FailedScan(pages: [shot.page], target: shot.target, sources: []))
            })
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
        // Người dùng đang xem nơi khác thì không kéo màn hình đi.
        if case .batch(target.batchID) = selection {
            selectedCase = result.caseID
            viewedKind = target.kind
        }
        if stepTarget == target { step = .idle }
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        return result
    }

    private var stepTarget: ScanTarget? {
        switch step {
        case .gt(let batchID, let caseID): return .gt(batchID: batchID, caseID: caseID)
        case .gcn(let batchID, let caseID): return .gcn(batchID: batchID, caseID: caseID)
        case .recapture(let batchID, let caseID, let kind, let pageID):
            return .recapture(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
        case .idle: return nil
        }
    }

    // MARK: Làm rõ

    /// Bật hoặc tắt trên các trang đã chọn. Không đụng vào file trang, ảnh gốc, độ xoay, vùng cắt hay tên.
    func setEnhancement(_ value: PageEnhancement?, record: CaseRecord, kind: DocumentKind, pages: [PageRecord]) {
        guard let batch = currentBatch else { return }
        Task {
            do {
                let change = try await store.setEnhancement(value, batchID: batch.id, caseID: record.id, kind: kind, pageIDs: pages.map(\.id))
                replace(change.batch)
                if let reason = change.blocked.first {
                    say("Làm rõ \(change.changed)/\(change.changed + change.blocked.count) trang. \(reason.message)")
                }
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

    /// Hồ sơ có GT, gần nhất trước: lô của hồ sơ đích, rồi tới các lô khác.
    func gtSources(for caseID: UUID, in batchID: UUID) -> [GTSource] {
        func sources(_ batch: Batch, other: Bool) -> [GTSource] {
            batch.cases.reversed().filter { $0.id != caseID && !$0.gtPages.isEmpty }.map {
                GTSource(batchID: batch.id, caseID: $0.id, name: $0.displayName, pageCount: $0.gtPages.count,
                         otherBatch: other ? batch.name : nil)
            }
        }
        let own = batches.first { $0.id == batchID }.map { sources($0, other: false) } ?? []
        let others = batches.filter { $0.id != batchID }.flatMap { sources($0, other: true) }
        return Array((own + others).prefix(30))
    }

    func gtSourceName(_ caseID: UUID) -> String? {
        batches.lazy.flatMap(\.cases).first { $0.id == caseID }?.displayName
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
                                                     toBatch: batchID, toCase: caseID)
                replace(updated)
                selection = .batch(batchID)
                selectedCase = caseID
                // Không xóa đích đã chốt: nếu camera còn mở, bản quét về sau vẫn đi đúng hồ sơ này.
                if step == .gt(batchID: batchID, caseID: caseID) { step = .idle }
                viewedKind = .gt
                say("Đã dùng GT của \(source.name). Hãy kiểm tra đúng người.")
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
        Task {
            do {
                let result = try await store.movePages(batchID: batch.id, caseID: record.id, pageIDs: pages.map(\.id), from: kind)
                apply(result, batchID: batch.id, caseID: record.id)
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
            var files: [URL] = []
            if let cover = record.gcnPages.first { files.append(await store.pageURL(batchID: batchID, page: cover)) }
            let gcnVersion = record.gcnVersion, serialVersion = record.serialVersion
            let reading: SerialReading = await withCheckedContinuation { continuation in
                ocrQueue.addOperation { continuation.resume(returning: SerialReader().read(files: files)) }
            }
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
        Task {
            do { replace(try await store.rotatePage(batchID: batch.id, caseID: record.id, kind: kind, pageID: page.id)) } catch { show(error) }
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
        step = .recapture(batchID: batch.id, caseID: record.id, kind: kind, pageID: page.id)
    }

    /// Dựng PDF xem trước đúng như lúc xuất, không để lại file.
    /// `enhanced` false để so sánh trước khi làm rõ, không đổi lựa chọn đã lưu.
    func previewDocument(for record: CaseRecord, kind: DocumentKind, enhanced: Bool = true) async -> PDFDocument? {
        guard let batch = currentBatch else { return nil }
        let pages = record.pages(kind)
        guard !pages.isEmpty else { return nil }
        var sources: [PDFComposer.Source] = []
        for page in pages {
            sources.append(.page(url: await store.pageURL(batchID: batch.id, page: page), rotation: page.rotation,
                                 enhancement: enhanced ? page.enhancement : nil, fit: page.fitsPaper(in: kind)))
        }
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

    func exportCurrent() {
        guard let batch = currentBatch else { return }
        // Xuất lại sẽ thay file đang được đọc để tải lên.
        guard !uploadInProgress else {
            alert = AppAlert(title: "Đang tải lên Drive", message: "Hãy chờ tải xong rồi xuất lại.")
            return
        }
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            alert = AppAlert(title: "Chưa xuất được lô \(batch.name)", message: check.blockers.joined(separator: "\n"))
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
            } catch { show(error) }
        }
    }

    // MARK: Mở lô để kiểm tra

    func open(_ urls: [URL]) {
        var scans: [URL] = []
        for url in urls {
            var isDir: ObjCBool = false
            FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir)
            if isDir.boolValue || url.pathExtension.lowercased() == "zip" {
                openLot(url)
            } else if ["pdf", "jpg", "jpeg", "png", "heic", "tif", "tiff"].contains(url.pathExtension.lowercased()) {
                scans.append(url)
            }
        }
        if !scans.isEmpty {
            if currentBatch == nil, let batch = batches.first { selection = .batch(batch.id) }
            receive(files: scans)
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

    func showAddScanPanel() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = [.pdf, .jpeg, .png, .heic, .tiff]
        panel.prompt = "Thêm"
        if panel.runModal() == .OK { receive(files: panel.urls) }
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
                guard !report.cases.isEmpty else {
                    alert = AppAlert(title: "Không có hồ sơ", message: "Trong \(name) không có file -GCN.pdf hoặc -GT.pdf.")
                    return
                }
                lots.removeAll { $0.folder == folder }
                lots.insert(OpenedLot(folder: folder, name: name, report: report, temporary: isZip), at: 0)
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
        if let first = report.lotIDs.first { selection = .imported(first) }
        prepareImportedLot()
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

    private func prepareImportedLot() {
        guard case .imported(let id) = selection, importedReports[id] == nil,
              let lot = importedLots.first(where: { $0.id == id }) else { return }
        let library = library
        Task {
            let folder = await library.filesFolder(lotID: id)
            do {
                let report = try await Task.detached { try BatchValidator.validate(folder: folder) }.value
                // Lô có thể vừa nhận thêm file trong lúc đọc.
                guard importedLots.first(where: { $0.id == id })?.updatedAt == lot.updatedAt else { return }
                importedReports[id] = OpenedLot(folder: folder, name: lot.name, report: report, temporary: false, isImported: true)
            } catch { show(error) }
        }
    }

    // MARK: Thông báo

    func say(_ text: String) {
        notice = text
        noticeTask?.cancel()
        noticeTask = Task {
            try? await Task.sleep(for: .seconds(4))
            if !Task.isCancelled { notice = nil }
        }
    }

    func show(_ error: Error) {
        alert = AppAlert(title: "Có lỗi", message: error.localizedDescription)
    }
}
