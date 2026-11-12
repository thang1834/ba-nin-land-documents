import Foundation
import SmartDocCore
import SwiftUI

/// Dòng báo ngắn ở cuối màn hình. Chỉ nói điều cần làm hay điều khác thường, việc bình thường không báo.
struct Banner: Identifiable, Equatable {
    enum Tone { case info, done, problem }
    let id = UUID()
    let text: String
    let tone: Tone
}

/// Trạng thái của cả app trên iPhone: kho lô (dùng chung định dạng với bản Mac), đợt chụp đang mở, đọc số seri, xuất.
///
/// Mỗi ngày một lô quét, tên `dd.MM.yy` như bản Mac; lô chỉ được tạo khi chụp trang đầu, nên mở app không sinh lô trống.
@MainActor
final class PhoneModel: ObservableObject {
    static let shared = PhoneModel()

    let store: BatchStore
    /// Mọi lô, mới nhất trước.
    @Published private(set) var batches: [Batch] = []
    @Published private(set) var loaded = false
    /// Hồ sơ đang đọc số seri.
    @Published private(set) var readingCases: Set<UUID> = []
    /// Số lượt nhập từ Ảnh/Tệp đang xử lý (cắt, xoay mất vài giây mỗi ảnh).
    @Published private(set) var importing = 0
    /// Lô đang xuất, kèm tiến độ 0…1.
    @Published private(set) var exporting: (id: UUID, progress: Double)?
    @Published var banner: Banner?
    /// Đợt chụp đang mở; khác nil là màn hình camera đang hiện.
    @Published private(set) var desk: DeskSession?
    @Published var autoEnhance = UserDefaults.standard.object(forKey: "autoEnhance") as? Bool ?? true {
        didSet { UserDefaults.standard.set(autoEnhance, forKey: "autoEnhance") }
    }
    /// Tự xếp thẻ vào GT, tờ giấy vào GCN theo trang vừa chụp.
    @Published var autoSort = UserDefaults.standard.object(forKey: "autoSort") as? Bool ?? true {
        didSet {
            UserDefaults.standard.set(autoSort, forKey: "autoSort")
            desk?.autoSort = autoSort
        }
    }

    let camera = PhoneCamera()
    private let ocrQueue: OperationQueue = {
        let queue = OperationQueue()
        queue.maxConcurrentOperationCount = 1
        queue.qualityOfService = .userInitiated
        return queue
    }()
    private var creatingToday: Task<Batch, Error>?
    /// Bản lưu đi lần lượt để trang vào kho đúng thứ tự đã chụp.
    private var saveChain: Task<Void, Never>?

    /// Kho nằm trong Application Support (không hiện trong Tệp); bản xuất nằm trong Documents để mở được từ app Tệp.
    static let supportRoot: URL = {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return base.appendingPathComponent("SmartDoc", isDirectory: true)
    }()
    static let exportRoot: URL = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]

    init() {
        let root = Self.supportRoot.appendingPathComponent("Batches", isDirectory: true)
        try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        do {
            store = try BatchStore(root: root)
        } catch {
            fatalError("Không mở được kho lô: \(error.localizedDescription)")
        }
        Task { await reload() }
    }

    // MARK: Đọc kho

    var scanLots: [Batch] { batches.filter { !$0.isLandForm } }
    var formLots: [Batch] { batches.filter(\.isLandForm) }

    func batch(_ id: UUID) -> Batch? { batches.first { $0.id == id } }

    func record(_ batchID: UUID, _ caseID: UUID) -> CaseRecord? {
        batch(batchID)?.cases.first { $0.id == caseID }
    }

    func pageURL(batchID: UUID, page: PageRecord) async -> URL {
        await store.pageURL(batchID: batchID, page: page)
    }

    func reload() async {
        let result = await store.loadAll()
        batches = result.batches.sorted { $0.createdAt > $1.createdAt }
        loaded = true
        if !result.damaged.isEmpty {
            say("\(result.damaged.count) lô bị hỏng sổ ghi, đã giữ nguyên để phục hồi.", tone: .problem)
        }
        // Hồ sơ còn đang đọc dở lúc app tắt thì đọc lại.
        for batch in batches where !batch.isLandForm {
            for record in batch.cases where record.serialStatus == .pending && !record.gcnPages.isEmpty {
                startReading(batchID: batch.id, caseID: record.id)
            }
        }
    }

    func replace(_ batch: Batch) {
        if let index = batches.firstIndex(where: { $0.id == batch.id }) {
            batches[index] = batch
        } else {
            batches.insert(batch, at: 0)
            batches.sort { $0.createdAt > $1.createdAt }
        }
    }

    /// Lô quét hôm nay; tạo khi chưa có. Hai nơi cùng cần một lúc thì nơi sau chờ nơi trước, không sinh lô trùng.
    func todayLot() async throws -> Batch {
        let name = Naming.batchName(for: Date())
        if let lot = scanLots.first(where: { $0.name == name }) { return lot }
        if let running = creatingToday { return try await running.value }
        let task = Task { [store] in try await store.createBatch(name: name) }
        creatingToday = task
        defer { creatingToday = nil }
        let lot = try await task.value
        replace(lot)
        return lot
    }

    // MARK: Báo

    func say(_ text: String, tone: Banner.Tone = .info) {
        banner = Banner(text: text, tone: tone)
    }

    func show(_ error: Error) {
        say(error.localizedDescription, tone: .problem)
    }

    // MARK: Chụp

    /// Hồ sơ mới trong lô hôm nay.
    func startScanning() {
        Task {
            do { open(DeskPlan(batchID: try await todayLot().id)) } catch { show(error) }
        }
    }

    /// Hồ sơ mới trong một lô đã có.
    func startScanning(batchID: UUID) {
        open(DeskPlan(batchID: batchID))
    }

    /// Chụp tiếp cho hồ sơ đã có (thêm GCN, thêm GT, hồ sơ đang chờ GCN).
    func continueScanning(batchID: UUID, caseID: UUID, kind: DocumentKind) {
        open(DeskPlan(batchID: batchID, caseID: caseID, kind: kind))
    }

    /// Chụp lại một trang: ảnh đầu thay đúng trang ấy.
    func retake(batchID: UUID, caseID: UUID, kind: DocumentKind, page: PageRecord) {
        open(DeskPlan(batchID: batchID, caseID: caseID, kind: kind, retake: page))
    }

    private func open(_ plan: DeskPlan) {
        guard desk == nil else { return }
        let camera = camera
        let session = DeskSession(
            plan: plan,
            capture: { try await camera.capturePhoto() },
            prepare: { [unowned self] in
                // Chốt lựa chọn ngay lúc bấm chụp.
                let enhance = autoEnhance
                return { data in
                    let page = try await Self.process(data)
                    return enhance ? page.enhanced().page : page
                }
            },
            save: { [unowned self] page, target in try await save(page, to: target) },
            abandon: { [unowned self] shot in
                say("Một trang chụp chưa lưu được nên đã bỏ: \(shot.target.kind.rawValue).", tone: .problem)
            })
        session.autoSort = autoSort
        desk = session
    }

    func closeCamera() {
        guard let session = desk else { return }
        Task {
            await session.finish()
            camera.stop()
            if desk === session { desk = nil }
        }
    }

    /// Ảnh chụp đủ độ phân giải: cắt giấy, nắn, tô nền như ảnh Take Photo của bản Mac, rồi đo chiều chữ để tự xoay.
    nonisolated static func process(_ data: Data) async throws -> PagePayload {
        try await withCheckedThrowingContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                continuation.resume(with: Result { try ScanImport.payload(fromImage: data).autoOriented() })
            }
        }
    }

    private func save(_ page: PagePayload, to target: ScanTarget) async throws -> ScanCommit {
        let store = store
        let previous = saveChain
        let work = Task { () throws -> ScanCommit in
            await previous?.value
            return try await store.commit(pages: [page], to: target)
        }
        saveChain = Task { _ = await work.result }
        let result = try await work.value
        replace(result.batch)
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        return result
    }

    // MARK: Nhập từ Ảnh, Tệp

    /// Ảnh và PDF có sẵn vào một đích. Ảnh được cắt như ảnh chụp; PDF giữ nguyên từng trang.
    func importFiles(_ urls: [URL], to target: ScanTarget) {
        Task {
            importing += 1
            defer { importing -= 1 }
            var pages: [PagePayload] = []
            for url in urls {
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                do {
                    let data = try Data(contentsOf: url)
                    if url.pathExtension.lowercased() == "pdf" {
                        pages += try ScanImport.payloads(fromPDF: data)
                    } else {
                        pages.append(try await Self.process(data))
                    }
                } catch {
                    say("Không đọc được \(url.lastPathComponent).", tone: .problem)
                }
            }
            await commitImported(pages, to: target)
        }
    }

    func importImages(_ images: [Data], to target: ScanTarget) {
        Task {
            importing += 1
            defer { importing -= 1 }
            var pages: [PagePayload] = []
            for data in images {
                do { pages.append(try await Self.process(data)) } catch { say("Có ảnh không đọc được.", tone: .problem) }
            }
            await commitImported(pages, to: target)
        }
    }

    private func commitImported(_ pages: [PagePayload], to target: ScanTarget) async {
        guard !pages.isEmpty else { return }
        let enhance = autoEnhance
        let ready = pages.map { (enhance ? $0.enhanced().page : $0).suited(to: target.kind) }
        do {
            let result = try await store.commit(pages: ready, to: target)
            replace(result.batch)
            if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
        } catch { show(error) }
    }

    // MARK: Số seri

    func startReading(batchID: UUID, caseID: UUID) {
        guard !readingCases.contains(caseID) else { return }
        readingCases.insert(caseID)
        let store = store, queue = ocrQueue
        Task {
            defer { readingCases.remove(caseID) }
            guard let batch = try? await store.batch(batchID),
                  let record = batch.cases.first(where: { $0.id == caseID }), !record.isForm else { return }
            // Chỉ trang đầu cấp tên.
            guard let cover = record.gcnPages.first else { return }
            let file = await store.pageURL(batchID: batchID, page: cover)
            let gcnVersion = record.gcnVersion, serialVersion = record.serialVersion
            let outcome: SerialHelper.Outcome = await withCheckedContinuation { continuation in
                queue.addOperation {
                    continuation.resume(returning: SerialHelper.read(files: [file], rotation: cover.rotation, rescue: nil))
                }
            }
            let reading = outcome.reading
            do {
                guard let updated = try await store.applyReading(batchID: batchID, caseID: caseID, gcnVersion: gcnVersion,
                                                                 serialVersion: serialVersion, status: reading.status,
                                                                 serial: reading.serial, suggestion: reading.suggestion)
                else { return }
                replace(updated)
            } catch { show(error) }
        }
    }

    /// Đọc lại bìa. Tên đã chốt thì không đụng.
    func reread(batchID: UUID, caseID: UUID) {
        Task {
            do {
                guard let updated = try await store.requestReading(batchID: batchID, caseID: caseID) else { return }
                replace(updated)
                startReading(batchID: batchID, caseID: caseID)
            } catch { show(error) }
        }
    }

    /// Nhập hay xác nhận số seri. Trả false khi chữ gõ vào không phải số seri hợp lệ.
    @discardableResult
    func setSerial(_ text: String, batchID: UUID, caseID: UUID) -> Bool {
        guard let serial = Serial(text) else { return false }
        Task {
            do {
                replace(try await store.setSerial(batchID: batchID, caseID: caseID, serial: serial, status: .confirmed))
            } catch { show(error) }
        }
        return true
    }

    // MARK: Sửa trang, hồ sơ, lô

    func rotate(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, degrees: Int = 90) {
        edit { try await $0.rotatePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID, degrees: degrees) }
    }

    func deletePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID) {
        let readsAgain = kind == .gcn && record(batchID, caseID)?.gcnPages.first?.id == pageID
        edit { try await $0.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID) }
        if readsAgain { afterEdit { [weak self] in self?.startReading(batchID: batchID, caseID: caseID) } }
    }

    /// Chuyển trang sang loại kia (GCN ⇄ GT) của cùng hồ sơ.
    func movePage(batchID: UUID, caseID: UUID, from kind: DocumentKind, pageID: UUID) {
        Task {
            do {
                let move = try await store.movePages(batchID: batchID, caseID: caseID, pageIDs: [pageID], from: kind)
                replace(move.batch)
                if move.needsReading { startReading(batchID: batchID, caseID: caseID) }
            } catch { show(error) }
        }
    }

    func reorderPage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, to index: Int) {
        Task {
            do {
                let move = try await store.reorderPage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID, to: index)
                replace(move.batch)
                if move.needsReading { startReading(batchID: batchID, caseID: caseID) }
            } catch { show(error) }
        }
    }

    func deleteCase(batchID: UUID, caseID: UUID) {
        edit { try await $0.deleteCase(batchID: batchID, caseID: caseID) }
    }

    func renameLot(_ id: UUID, to name: String) {
        let clean = Naming.sanitizedBatchName(name)
        guard !clean.isEmpty else { return }
        edit { try await $0.renameBatch(id, name: clean) }
    }

    func deleteLot(_ id: UUID) {
        Task {
            do {
                try await store.deleteBatch(id)
                batches.removeAll { $0.id == id }
            } catch { show(error) }
        }
    }

    private var editChain: Task<Void, Never>?

    /// Mọi lần sửa đi lần lượt, kết quả thay lô trong danh sách.
    private func edit(_ change: @escaping (BatchStore) async throws -> Batch) {
        let store = store, previous = editChain
        editChain = Task {
            await previous?.value
            do { replace(try await change(store)) } catch { show(error) }
        }
    }

    private func afterEdit(_ then: @escaping @MainActor () -> Void) {
        let previous = editChain
        editChain = Task {
            await previous?.value
            then()
        }
    }

    // MARK: Xuất

    func exportCheck(_ batch: Batch) -> ExportCheck { BatchExporter.check(batch) }

    /// Dựng thư mục `<lô>/` và `<lô>.zip` trong Documents (thấy trong app Tệp), thay bản xuất cũ cùng tên. Trả ZIP để chia
    /// sẻ; nil khi lô chưa xuất được (lý do đã báo).
    func export(batchID: UUID) async -> URL? {
        guard exporting == nil, let batch = batch(batchID) else { return nil }
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            say(check.blockers.joined(separator: " "), tone: .problem)
            return nil
        }
        exporting = (batchID, 0)
        defer { exporting = nil }
        let destination = batch.isLandForm
            ? Self.exportRoot.appendingPathComponent(LandFormExport.folderName, isDirectory: true)
            : Self.exportRoot
        try? FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
        do {
            let result = try await BatchExporter.export(batch: batch, store: store, destination: destination,
                                                        conflict: .replace, progress: { value in
                Task { @MainActor in
                    if PhoneModel.shared.exporting?.id == batchID { PhoneModel.shared.exporting = (batchID, value) }
                }
            })
            // iPhone không có Thùng rác cho app: bản cũ giữ lại làm đường lui thì bỏ sau khi bản mới đã xong.
            if let backup = result.keptBackup { try? FileManager.default.removeItem(at: backup) }
            replace(try await store.markExported(batchID, revision: batch.revision))
            return result.zip
        } catch {
            show(error)
            return nil
        }
    }
}
