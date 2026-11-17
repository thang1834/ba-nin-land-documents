import Foundation
import SmartDocCore
import SwiftUI
import UIKit

/// Dòng báo ngắn ở cuối màn hình. Chỉ nói điều cần làm hay điều khác thường, việc bình thường không báo.
struct Banner: Identifiable, Equatable {
    enum Tone { case info, done, problem }
    let id = UUID()
    let text: String
    let tone: Tone
}

/// Xin iOS cho chạy nốt một việc đang dở khi người dùng khóa máy hay rời app ngay sau đó: trang vừa chụp, bản xuất, đơn
/// đang ghi. iOS cho khoảng nửa phút; hết giờ thì trả lại (không trả là iOS tắt app), việc chưa xong chạy tiếp khi app mở lại.
@MainActor
final class BackgroundHold {
    private var id: UIBackgroundTaskIdentifier = .invalid

    init(_ name: String) {
        // Giữ mạnh: hết giờ thì chính lời gọi này trả lại, kể cả khi nơi xin đã quên.
        id = UIApplication.shared.beginBackgroundTask(withName: name) { self.end() }
    }

    func end() {
        guard id != .invalid else { return }
        UIApplication.shared.endBackgroundTask(id)
        id = .invalid
    }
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
    @Published private(set) var exporting: (id: UUID, progress: Double)? {
        didSet {
            guard let value = exporting?.progress else { return }
            exportLive?.update {
                $0.progress = value
                $0.counter = "\(Int((value * 100).rounded()))%"
            }
        }
    }
    /// Thẻ Dynamic Island của lượt xuất đang chạy.
    private var exportLive: LiveJob?
    @Published var banner: Banner?
    /// Đợt chụp đang mở; khác nil là màn hình camera đang hiện.
    @Published private(set) var desk: DeskSession?
    /// Đợt chụp đang mở là của một hồ sơ đơn: màn camera chỉ chụp căn cước, không chọn GCN/GT, không sang hồ sơ kế.
    var deskIsForForm: Bool { desk.flatMap { batch($0.plan.batchID)?.isLandForm } ?? false }
    /// Trang chụp chưa lưu được lúc đóng camera (như `failedScans` của bản Mac): giữ tới khi lưu được hay người dùng bỏ.
    @Published private(set) var unsavedShots: [DeskPendingShot] = []
    @Published private(set) var retryingShots = false
    /// Ảnh chụp, ảnh nhập luôn được làm rõ theo loại giấy (thẻ, tờ giấy mỗi loại một công thức), giữ ảnh gốc để đổi riêng
    /// từng trang ở menu trang. Không còn công tắc: người dùng 15/11/2026 "auto tối ưu tốt nhất cho ảnh chụp scan".
    let autoEnhance = true

    /// Ảnh đã bấm Dùng ảnh (hay chọn trong Ảnh) mà chưa vào đợt chụp. Camera mở lại ngay, không chờ trang trước cắt, lưu
    /// xong; ảnh vào đợt chụp lần lượt, ảnh sau khi ảnh trước đã lưu (`feedDesk`), nên hồ sơ mới, GCN / GT tự xếp và thứ
    /// tự trang y như chụp từng ảnh một.
    @Published private(set) var queuedShots: [PhoneShot] = []
    /// Số ảnh chờ tối đa trước khi phải đợi mới mở lại camera (mỗi ảnh camera giữ chừng 48 MB điểm ảnh).
    static let shotQueueLimit = 3
    /// Ảnh đầu hàng đang được đưa vào đợt chụp: `prepare` của đợt chụp chốt nó ngay lúc bấm.
    private var handedShot: PhoneShot?
    /// Đợt chụp đang đóng (đợi các ảnh chờ lưu xong): không nhận ảnh mới, nút Xong không chạy lại.
    @Published private(set) var closingDesk: DeskSession?
    private let ocrQueue: OperationQueue = {
        let queue = OperationQueue()
        queue.maxConcurrentOperationCount = 1
        queue.qualityOfService = .userInitiated
        return queue
    }()
    /// Đọc thôn trên GCN (`PhoneModel+Hamlet`): hàng riêng, không chờ sau các lượt đọc số seri.
    let hamletQueue: OperationQueue = {
        let queue = OperationQueue()
        queue.maxConcurrentOperationCount = 1
        queue.qualityOfService = .utility
        return queue
    }()
    /// Lô quét đang được tạo, theo tên: hai nơi cùng cần một lô (nút chụp, lô thôn) thì nơi sau chờ nơi trước.
    var creatingLots: [String: Task<Batch, Error>] = [:]

    // Lô theo thôn (`PhoneModel+Hamlet`).
    /// Còn hồ sơ quét chưa đọc xong thôn hay chưa sang lô thôn của nó: đồng bộ với Mac nên chờ, kẻo hồ sơ lên Mac ở lô cũ
    /// rồi không chuyển được nữa. Chỉ `PhoneModel+Hamlet` ghi.
    @Published var hamletReadsPending = false
    /// Thôn đã đọc của từng hồ sơ và thôn vừa đọc gần nhất, lưu qua các lần mở app.
    var hamletBook = HamletBook.load()
    var hamletRun: Task<Void, Never>?
    var hamletAgain = false
    /// Hồ sơ không chuyển được (trùng seri ở lô thôn): thôi chuyển, không giữ đồng bộ chờ nó.
    var hamletStuck: Set<UUID> = []
    /// Lúc bắt đầu chờ đọc / chuyển liên tục, để không giữ đồng bộ quá lâu khi có gì kẹt.
    var hamletPendingSince: Date?
    var hamletRetry: Task<Void, Never>?
    var hamletWatch: Task<Void, Never>?
    /// Bản lưu đi lần lượt để trang vào kho đúng thứ tự đã chụp.
    private var saveChain: Task<Void, Never>?
    /// Các lượt nhập từ Ảnh/Tệp đi lần lượt: hồ sơ vào lô đúng thứ tự đã chọn.
    private var importChain: Task<Void, Never>?
    /// Hồ sơ cần đọc thêm một lượt khi lượt đang chạy xong (bìa đổi trong lúc đọc nên kết quả lượt đó bị bỏ), kèm mã lô.
    private var readAgain: [UUID: UUID] = [:]
    /// Lô đã xóa: bản ghi về muộn của lô ấy không được đưa nó trở lại danh sách.
    private var deletedLots: Set<UUID> = []
    /// Giữ app chạy từ lúc bấm Dùng ảnh tới khi mọi ảnh chờ đã vào kho: khóa máy ngay sau khi chụp thì trang vẫn được cắt
    /// và lưu xong.
    private var shotHold: BackgroundHold?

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
        // Lần ghi xong trong lúc đang đọc kho đã đưa bản mới hơn vào danh sách: giữ bản đó, và giữ lô vừa tạo.
        var fresh = result.batches.filter { !deletedLots.contains($0.id) }.map { disk in
            batches.first { $0.id == disk.id && Self.isStale(disk, comparedTo: $0) } ?? disk
        }
        fresh += batches.filter { held in !fresh.contains { $0.id == held.id } }
        batches = fresh.sorted(by: Self.newestFirst)
        if !loaded {
            // Một lần mỗi lần mở app, ở nền: bỏ PDF dành cho Drive của bản cũ và của lô đã có đủ trên Drive.
            let store = store, lots = result.batches
            Task.detached(priority: .utility) { await BatchExporter.trimUploadFiles(lots, store: store) }
        }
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
        forgetGoneHamlets()
        considerHamlets()
    }

    /// Đưa bản vừa ghi của một lô vào danh sách. Kết quả các lần ghi về luồng chính không theo thứ tự ghi (đọc số seri, lưu
    /// trang, nháp đơn chạy song song), nên bản cũ hơn bản đang giữ thì bỏ: không để tên vừa đọc hay họ tên từ thẻ biến mất.
    func replace(_ batch: Batch) {
        guard !deletedLots.contains(batch.id) else { return }
        if let index = batches.firstIndex(where: { $0.id == batch.id }) {
            guard !Self.isStale(batch, comparedTo: batches[index]) else { return }
            batches[index] = batch
        } else {
            batches.insert(batch, at: 0)
            batches.sort(by: Self.newestFirst)
        }
        // Hồ sơ mới, trang GCN mới của lô hôm nay: đọc thôn, xếp vào lô thôn.
        if !batch.isLandForm, Naming.isAutoBatchName(batch.name, on: Date()) { considerHamlets() }
    }

    /// Lô mới nhất trước theo ngày ghi trong tên lô (`dd.MM.yy`): lô đồng bộ từ Mac hay nhập lại sau vẫn đứng đúng ngày của
    /// nó, không nhảy lên trên lô ngày sau. Lô đặt tên tay lấy ngày tạo; cùng ngày thì lô tạo sau đứng trước.
    nonisolated static func newestFirst(_ lhs: Batch, _ rhs: Batch) -> Bool {
        let calendar = Calendar(identifier: .gregorian)
        let left = Naming.batchDate(from: lhs.name, calendar: calendar) ?? calendar.startOfDay(for: lhs.createdAt)
        let right = Naming.batchDate(from: rhs.name, calendar: calendar) ?? calendar.startOfDay(for: rhs.createdAt)
        return left != right ? left > right : lhs.createdAt > rhs.createdAt
    }

    /// `incoming` cũ hơn `held`. `revision` tăng ở mọi lần ghi nội dung; dấu mốc xuất và tải lên ghi mà không tăng, nên cùng
    /// revision thì bản thiếu dấu mốc mới hơn là bản cũ.
    nonisolated static func isStale(_ incoming: Batch, comparedTo held: Batch) -> Bool {
        if incoming.revision != held.revision { return incoming.revision < held.revision }
        return (incoming.exportedAt ?? .distantPast) < (held.exportedAt ?? .distantPast)
            || (incoming.driveUploadedAt ?? .distantPast) < (held.driveUploadedAt ?? .distantPast)
    }

    /// Lô quét hôm nay mà nút chụp, nhập ảnh dùng: lô của thôn vừa đọc trên GCN (`06.11.26_TamKieu`) khi đã có, không thì
    /// lô của ngày (`06.11.26`); tạo khi chưa có. Hai nơi cùng cần một lúc thì nơi sau chờ nơi trước, không sinh lô trùng.
    func todayLot() async throws -> Batch {
        // Kho chưa đọc xong thì chưa biết lô hôm nay đã có chưa: tạo lúc này là sinh lô trùng tên.
        var waited = 0
        while !loaded, waited < 100 {
            try await Task.sleep(for: .milliseconds(50))
            waited += 1
        }
        if let id = todayLotID, let lot = batch(id) { return lot }
        return try await scanLot(named: Naming.batchName(for: Date()))
    }

    /// Đúng lô `todayLot()` sẽ dùng, khi đã có: để đánh dấu "Hôm nay".
    var todayLotID: UUID? {
        let now = Date()
        if let hamlet = currentHamlet(on: now),
           let lot = scanLots.first(where: { $0.name == Naming.batchName(for: now, hamlet: hamlet) }) {
            return lot.id
        }
        return scanLots.first { $0.name == Naming.batchName(for: now) }?.id
    }

    /// Lô quét mang đúng tên này; tạo khi chưa có.
    func scanLot(named name: String) async throws -> Batch {
        if let lot = scanLots.first(where: { $0.name == name }) { return lot }
        if let running = creatingLots[name] { return try await running.value }
        let task = Task { [store] in try await store.createBatch(name: name) }
        creatingLots[name] = task
        defer { creatingLots[name] = nil }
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
        let session = DeskSession(
            plan: plan,
            // Ảnh đã nằm sẵn trong bước xử lý mà `prepare` chốt lúc bấm (ảnh đầu hàng chờ), không phải lấy thêm ở đây.
            capture: { Data() },
            prepare: { [unowned self] in
                // Chốt ảnh và lựa chọn ngay lúc bấm chụp.
                let shot = handedShot
                let enhance = autoEnhance
                return { _ in
                    guard let shot else { throw ShotError.noPhoto }
                    let page = try await Self.process(shot)
                    return enhance ? page.enhanced().page : page
                }
            },
            save: { [unowned self] page, target in try await save(page, to: target) },
            abandon: { [unowned self] shot in unsavedShots.append(shot) })
        // Luôn tự nhận loại giấy (thẻ vào GT, tờ giấy vào GCN), không có chỗ chọn tay. Camera của hồ sơ đơn chỉ chụp căn
        // cước: luôn vào GT, không tự xếp (thẻ nhận nhầm là tờ giấy sẽ thành trang Đơn).
        session.autoSort = batch(plan.batchID)?.isLandForm != true
        // Trang lưu xong, ảnh hỏng, bỏ hay lưu lại trang chưa lưu: đưa ảnh chờ kế vào.
        session.onSettled = { [unowned self] in feedDesk() }
        desk = session
    }

    private func holdShot() {
        if shotHold == nil { shotHold = BackgroundHold("Lưu trang vừa chụp") }
    }

    private func releaseShot() {
        shotHold?.end()
        shotHold = nil
    }

    /// Đưa ảnh vừa chụp bằng camera của Apple (hay ảnh chọn trong Ảnh) vào hàng chờ của đợt chụp đang mở: cắt, nắn, tự xếp
    /// rồi lưu như mọi trang, lần lượt theo thứ tự bấm. Ảnh đã chụp thì luôn được nhận, kể cả khi hàng đầy hay có trang
    /// chưa lưu (nó chờ tới khi người dùng Thử lưu lại hay Bỏ ảnh); false chỉ khi không còn đợt chụp hay đợt chụp đang đóng.
    @discardableResult
    func shoot(with shot: PhoneShot) -> Bool {
        guard let desk, closingDesk !== desk, !desk.isClosing else { return false }
        queuedShots.append(shot)
        holdShot()
        feedDesk()
        return true
    }

    /// Mở (lại) được camera cho ảnh kế: đợt chụp đang chạy bình thường (chưa đóng, không có trang chưa lưu, camera không
    /// mất) và hàng chờ chưa đầy.
    var canOpenCamera: Bool {
        guard let desk, closingDesk !== desk, !desk.isClosing else { return false }
        switch desk.phase {
        case .ready, .capturing, .saving: return queuedShots.count < Self.shotQueueLimit
        case .unsaved, .cameraLost, .finished: return false
        }
    }

    /// Còn ảnh đã chụp chưa vào kho (đang cắt, lưu hay chờ trong hàng).
    var hasShotsPending: Bool { !queuedShots.isEmpty || desk?.isShotInFlight == true }

    /// Đợt chụp rảnh thì đưa ảnh đầu hàng vào. Gọi sau mỗi ảnh mới và mỗi lần đợt chụp về trạng thái chờ (`onSettled`).
    /// Không còn gì đang cắt, lưu thì thôi giữ app chạy nền.
    private func feedDesk() {
        guard let desk else { return }
        if desk.canShoot, let next = queuedShots.first {
            handedShot = next
            if desk.shoot() { queuedShots.removeFirst() }
            handedShot = nil
        }
        if !desk.isShotInFlight { releaseShot() }
    }

    enum ShotError: LocalizedError {
        case noPhoto
        var errorDescription: String? { "Camera không trả ảnh." }
    }

    /// Đóng được màn chụp lúc này: không có ảnh chờ kẹt sau một trang chưa lưu (đóng là mất ảnh chờ đó).
    var canCloseCamera: Bool { !(desk?.phase == .unsaved && !queuedShots.isEmpty) }

    /// Đợi các ảnh đã chụp cắt, lưu xong rồi đóng. `animated: false` khi màn chụp đã tự trượt khỏi màn hình (vuốt xuống
    /// để xong): đóng luôn, không chạy thêm hiệu ứng.
    func closeCamera(animated: Bool = true) {
        guard let session = desk, closingDesk !== session else { return }
        guard canCloseCamera else {
            say("Còn ảnh chờ sau trang chưa lưu: bấm Thử lưu lại hay Bỏ ảnh trước khi đóng.", tone: .problem)
            return
        }
        closingDesk = session
        Task {
            defer { if closingDesk === session { closingDesk = nil } }
            while !queuedShots.isEmpty, desk === session, session.phase != .unsaved {
                try? await Task.sleep(for: .milliseconds(30))
            }
            // Trang trước vừa không lưu được trong lúc chờ: ảnh sau nó còn trong hàng, đóng bây giờ là mất.
            guard canCloseCamera else {
                say("Còn ảnh chờ sau trang chưa lưu: bấm Thử lưu lại hay Bỏ ảnh trước khi đóng.", tone: .problem)
                return
            }
            await session.finish()
            guard desk === session else { return }
            queuedShots.removeAll()
            releaseShot()
            var transaction = Transaction()
            transaction.disablesAnimations = !animated
            withTransaction(transaction) { desk = nil }
            // Hồ sơ của đợt chụp vừa xong sang lô thôn của nó.
            considerHamlets()
        }
    }

    /// Ảnh chụp đủ độ phân giải: cắt giấy (tấm thẻ thì nắn theo bốn góc), nắn, tô nền như ảnh Take Photo của bản Mac, rồi
    /// đo chiều chữ để tự xoay. Ảnh camera được dựng đứng, nén JPEG ngay tại đây (hàng đợi nền), không phải lúc bấm Dùng ảnh.
    nonisolated static func process(_ shot: PhoneShot) async throws -> PagePayload {
        try await withCheckedThrowingContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                continuation.resume(with: Result {
                    guard let data = shot.jpegData() else { throw ShotError.noPhoto }
                    return try ScanImport.phonePayload(fromImage: data).autoOriented()
                })
            }
        }
    }

    /// Lưu trang vào kho, lần lượt theo thứ tự đã chụp. Kết quả áp ngay trong lượt lưu, trước khi việc khác trên luồng chính
    /// kịp chen vào.
    private func save(_ page: PagePayload, to target: ScanTarget) async throws -> ScanCommit {
        let store = store
        let previous = saveChain
        let hold = BackgroundHold("Lưu trang vừa chụp")
        let work = Task { () throws -> ScanCommit in
            defer { hold.end() }
            await previous?.value
            let result = try await store.commit(pages: [page], to: target)
            applyCommit(result, target: target)
            return result
        }
        saveChain = Task { _ = await work.result }
        return try await work.value
    }

    private func applyCommit(_ result: ScanCommit, target: ScanTarget) {
        replace(result.batch)
        if result.needsReading { startReading(batchID: target.batchID, caseID: result.caseID) }
    }

    // MARK: Trang chưa lưu

    /// Lưu lại các trang chưa lưu được, đúng đích lúc chụp. Trang lưu được thì rời danh sách; trang còn lỗi thì ở lại.
    func retryUnsavedShots() {
        guard !retryingShots, !unsavedShots.isEmpty else { return }
        retryingShots = true
        Task {
            defer { retryingShots = false }
            var failure: Error?
            for shot in unsavedShots {
                do {
                    _ = try await save(shot.page, to: shot.target)
                    unsavedShots.removeAll { $0.id == shot.id }
                } catch {
                    failure = error
                }
            }
            if let failure { show(failure) }
        }
    }

    /// Người dùng bỏ hẳn các trang chưa lưu.
    func discardUnsavedShots() {
        guard !retryingShots else { return }
        unsavedShots.removeAll()
    }

    // MARK: Nhập từ Ảnh, Tệp

    /// Ảnh và PDF có sẵn vào một đích. Ảnh được cắt như ảnh chụp; PDF giữ nguyên từng trang. Vào hồ sơ mới thì từng trang
    /// tự xếp GCN hay GT như ảnh chụp.
    func importFiles(_ urls: [URL], to target: ScanTarget) {
        let enhance = autoEnhance
        runImport(to: target) {
            var read: [PagePayload] = []
            var unreadable: [String] = []
            for url in urls {
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                do {
                    let data = try Data(contentsOf: url)
                    read += url.pathExtension.lowercased() == "pdf"
                        ? try ScanImport.payloads(fromPDF: data)
                        : [try ScanImport.phonePayload(fromImage: data).autoOriented()]
                } catch {
                    unreadable.append(url.lastPathComponent)
                }
            }
            let problem = unreadable.isEmpty ? nil
                : unreadable.count == 1 ? "Không đọc được \(unreadable[0])." : "Không đọc được \(unreadable.count) tệp."
            return Self.sorted(read, for: target, enhance: enhance, problem: problem)
        }
    }

    func importImages(_ images: [Data], to target: ScanTarget) {
        let enhance = autoEnhance
        runImport(to: target) {
            var read: [PagePayload] = []
            var failed = 0
            for data in images {
                do {
                    read.append(try ScanImport.phonePayload(fromImage: data).autoOriented())
                } catch {
                    failed += 1
                }
            }
            let problem = failed == 0 ? nil : failed == 1 ? "Có ảnh không đọc được." : "\(failed) ảnh không đọc được."
            return Self.sorted(read, for: target, enhance: enhance, problem: problem)
        }
    }

    /// Loại giấy từng trang: vào hồ sơ mới thì đoán theo nội dung (thẻ vào GT, tờ giấy vào GCN; ảnh thẻ cắt sẵn thiếu dấu
    /// hiệu thì nhận qua mã QR căn cước; không đoán được thì theo trang trước), vào một loại giấy đã chọn thì theo loại đó.
    /// Làm rõ theo đúng loại (thẻ không bị san phẳng nền như GCN).
    nonisolated private static func sorted(_ read: [PagePayload], for target: ScanTarget, enhance: Bool,
                                           problem: String?) -> ImportedPages {
        let kinds: [DocumentKind]
        if case .newCase = target {
            kinds = DocumentKindGuess.kinds(read.map { DocumentKindGuess.guessReadingCode($0)?.kind })
        } else {
            kinds = Array(repeating: target.kind, count: read.count)
        }
        let pages = zip(read, kinds).map { page, kind in (enhance ? page.enhanced().page : page).suited(to: kind) }
        return ImportedPages(pages: pages, kinds: kinds, problem: problem)
    }

    /// Trang đã đọc xong của một lượt nhập, kèm loại giấy của từng trang.
    struct ImportedPages: Sendable {
        let pages: [PagePayload]
        let kinds: [DocumentKind]
        let problem: String?
    }

    /// Đọc file, tách PDF, cắt và làm rõ ở nền (PDF dày mất nhiều giây, làm trên luồng chính là đơ màn hình), rồi lưu vào
    /// kho đúng thứ tự trang. Các lượt nhập nối đuôi nhau.
    private func runImport(to target: ScanTarget, _ prepare: @escaping @Sendable () -> ImportedPages) {
        importing += 1
        let store = store, previous = importChain
        let hold = BackgroundHold("Nhập trang")
        importChain = Task {
            defer {
                hold.end()
                importing -= 1
            }
            await previous?.value
            let prepared = await Task.detached(priority: .userInitiated, operation: prepare).value
            if let problem = prepared.problem { say(problem, tone: .problem) }
            guard !prepared.pages.isEmpty else { return }
            do {
                if case .newCase(let batchID) = target {
                    try await commitSorted(prepared, batchID: batchID)
                } else {
                    applyCommit(try await store.commit(pages: prepared.pages, to: target), target: target)
                }
            } catch { show(error) }
        }
    }

    /// Hồ sơ mới từ một lượt nhập: các trang GCN thành hồ sơ, các trang GT vào cùng hồ sơ đó (thứ tự trong mỗi loại giữ như
    /// đã chọn). Không có trang GCN nào thì hồ sơ mở đầu bằng GT.
    private func commitSorted(_ prepared: ImportedPages, batchID: UUID) async throws {
        let pairs = zip(prepared.pages, prepared.kinds)
        let gcn = pairs.filter { $0.1 == .gcn }.map(\.0), gt = pairs.filter { $0.1 == .gt }.map(\.0)
        let first: ScanTarget = gcn.isEmpty ? .newCaseFromGT(batchID: batchID) : .newCase(batchID: batchID)
        let created = try await store.commit(pages: gcn.isEmpty ? gt : gcn, to: first)
        applyCommit(created, target: first)
        guard !gcn.isEmpty, !gt.isEmpty else { return }
        let cards = ScanTarget.gt(batchID: batchID, caseID: created.caseID)
        applyCommit(try await store.commit(pages: gt, to: cards), target: cards)
    }

    // MARK: Số seri

    /// Đọc số seri trên bìa. Hồ sơ đang đọc thì không bỏ yêu cầu: bìa vừa đổi nên kết quả lượt đang chạy sẽ bị kho bỏ, nên
    /// đọc thêm một lượt ngay sau (như bản Mac, không để hồ sơ kẹt ở "đang đọc").
    func startReading(batchID: UUID, caseID: UUID) {
        guard !readingCases.contains(caseID) else {
            readAgain[caseID] = batchID
            return
        }
        readingCases.insert(caseID)
        Task {
            var batchID = batchID
            while true {
                let stale = await readSerial(batchID: batchID, caseID: caseID)
                let asked = readAgain.removeValue(forKey: caseID)
                if let asked { batchID = asked }
                guard stale || asked != nil else { break }
            }
            readingCases.remove(caseID)
        }
    }

    /// Một lượt đọc bìa. Trả true khi kết quả bị kho bỏ (GCN đổi trong lúc đọc: thêm, xóa, xoay trang) mà hồ sơ vẫn chờ
    /// đọc, tức là phải đọc lại bìa hiện tại.
    private func readSerial(batchID: UUID, caseID: UUID) async -> Bool {
        let store = store, queue = ocrQueue
        guard let batch = try? await store.batch(batchID),
              let record = batch.cases.first(where: { $0.id == caseID }), !record.isForm else { return false }
        // Chỉ trang đầu cấp tên.
        guard let cover = record.gcnPages.first else { return false }
        let file = await store.pageURL(batchID: batchID, page: cover)
        let gcnVersion = record.gcnVersion, serialVersion = record.serialVersion
        let outcome: SerialHelper.Outcome = await withCheckedContinuation { continuation in
            queue.addOperation {
                continuation.resume(returning: SerialHelper.read(files: [file], rotation: cover.rotation, rescue: nil))
            }
        }
        let reading = outcome.reading
        do {
            if let updated = try await store.applyReading(batchID: batchID, caseID: caseID, gcnVersion: gcnVersion,
                                                          serialVersion: serialVersion, status: reading.status,
                                                          serial: reading.serial, suggestion: reading.suggestion) {
                replace(updated)
                return false
            }
        } catch {
            // Hồ sơ vừa sang lô thôn của nó trong lúc đọc: đọc lại ở lô mới, không báo lỗi.
            if let moved = batches.first(where: { $0.id != batchID && $0.cases.contains { $0.id == caseID } })?.id {
                readAgain[caseID] = moved
                return false
            }
            show(error)
            return false
        }
        guard let fresh = try? await store.batch(batchID), let now = fresh.cases.first(where: { $0.id == caseID }) else {
            return false
        }
        return !now.isForm && now.serialStatus == .pending && !now.gcnPages.isEmpty
    }

    /// Đọc lại bìa. Tên đã chốt thì không đụng. Hồ sơ còn chờ đọc mà không có lượt nào chạy (lượt trước lỗi) thì đọc luôn.
    func reread(batchID: UUID, caseID: UUID) {
        Task {
            do {
                if let updated = try await store.requestReading(batchID: batchID, caseID: caseID) { replace(updated) }
                guard record(batchID, caseID)?.serialStatus == .pending else { return }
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
        edit({ try await $0.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID) }) { [weak self] batch in
            // Bìa mới (trang kế lên làm bìa) thì đọc ngay trong lượt nhận bản mới, không có lúc hồ sơ chờ đọc mà không ai đọc.
            guard readsAgain, let record = batch.cases.first(where: { $0.id == caseID }),
                  record.serialStatus == .pending, !record.gcnPages.isEmpty else { return }
            self?.startReading(batchID: batchID, caseID: caseID)
        }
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

    /// Đưa cả thẻ (hai mặt) chứa trang này lên trước hay xuống sau một thẻ trong GT.
    func moveCard(batchID: UUID, caseID: UUID, pageID: UUID, forward: Bool) {
        edit { try await $0.moveCard(batchID: batchID, caseID: caseID, pageID: pageID, forward: forward) }
    }

    func deleteCase(batchID: UUID, caseID: UUID) {
        edit { try await $0.deleteCase(batchID: batchID, caseID: caseID) }
    }

    /// Hồ sơ trùng seri: giữ `keep`, xóa các bản còn lại của nhóm ở đây và trên Mac (`PhoneSync.removeOnMac`), khác xóa
    /// thường chỉ xóa ở iPhone. Nhớ trước rồi mới xóa; xóa không được thì bỏ lời nhắc.
    func keepDuplicate(batchID: UUID, keep: UUID) {
        guard let batch = batch(batchID), let group = SerialDuplicates.group(of: keep, in: batch) else { return }
        let others = Set(group.map(\.id)).subtracting([keep])
        guard !others.isEmpty else { return }
        let sync = PhoneSync.shared
        edit { store in
            try await sync.removeOnMac(batchID: batchID, caseIDs: others)
            do {
                return try await store.deleteCases(batchID: batchID, caseIDs: others)
            } catch {
                await sync.cancelMacRemoval(batchID: batchID, caseIDs: others)
                throw error
            }
        }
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
                deletedLots.insert(id)
                batches.removeAll { $0.id == id }
                exportNames[id.uuidString] = nil
            } catch { show(error) }
        }
    }

    /// Đồng bộ với Mac vừa ghi hay xóa lô (đơn hay quét) trên đĩa: đọc lại đúng các lô có revision trên đĩa (`disk`, từ
    /// `syncSummaries`) khác danh sách, bỏ lô không còn trên đĩa. Lô người dùng đã xóa mà đồng bộ đưa về (Mac đã sửa nó)
    /// thì hiện lại. `moved`: lô cũ đã gộp vào lô cùng tên của Mac (mã mới), tên bản xuất đi theo lô mới, bìa GCN đang đọc dở
    /// trong lô cũ được đọc lại ở lô mới.
    func followSync(_ disk: [FormSyncBatchSummary], moved: [UUID: UUID]) async {
        let revisions = Dictionary(disk.map { ($0.id, $0.revision) }, uniquingKeysWith: { first, _ in first })
        var ids = Set(disk.filter { batch($0.id)?.revision != $0.revision }.map(\.id))
        ids.formUnion(batches.map(\.id).filter { revisions[$0] == nil })
        for id in ids {
            do {
                let fresh = try await store.batch(id)
                deletedLots.remove(id)
                replace(fresh)
                guard Set(moved.values).contains(id) else { continue }
                for record in fresh.cases where !record.isForm && record.serialStatus == .pending && !record.gcnPages.isEmpty {
                    startReading(batchID: id, caseID: record.id)
                }
            } catch SmartDocError.batchNotFound {
                batches.removeAll { $0.id == id }
            } catch {
                // Sổ ghi hỏng: giữ bản đang có, lần đọc kho sau báo.
            }
        }
        var names = exportNames
        for (old, new) in moved where batch(old) == nil {
            guard let name = names.removeValue(forKey: old.uuidString), names[new.uuidString] == nil else { continue }
            names[new.uuidString] = name
        }
        if names != exportNames { exportNames = names }
        // Đồng bộ vừa xong: hồ sơ còn chờ sang lô thôn (lượt trước hoãn vì đang đồng bộ) thì chuyển ngay.
        considerHamlets()
    }

    private var editChain: Task<Void, Never>?

    /// Mọi lần sửa đi lần lượt, kết quả thay lô trong danh sách. `then` chạy ngay sau đó, cùng một lượt. Trả về lượt sửa
    /// để nơi cần biết kết quả chờ được: true khi đã ghi, false khi lỗi (lỗi đã báo).
    @discardableResult
    func edit(_ change: @escaping (BatchStore) async throws -> Batch,
              then: (@MainActor (Batch) -> Void)? = nil) -> Task<Bool, Never> {
        let store = store, previous = editChain
        let work = Task { () -> Bool in
            await previous?.value
            do {
                let batch = try await change(store)
                replace(batch)
                then?(batch)
                return true
            } catch {
                show(error)
                return false
            }
        }
        editChain = Task { _ = await work.value }
        return work
    }

    // MARK: Xuất

    func exportCheck(_ batch: Batch) -> ExportCheck { BatchExporter.check(batch) }

    /// Dựng thư mục `<lô>/` và `<lô>.zip` trong Documents (thấy trong app Tệp), thay bản xuất trước của chính lô này. Trả
    /// ZIP để chia sẻ; nil khi lô chưa xuất được (lý do đã báo).
    func export(batchID: UUID) async -> URL? {
        guard exporting == nil, let batch = batch(batchID) else { return nil }
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            say(check.blockers.joined(separator: " "), tone: .problem)
            return nil
        }
        let destination = batch.isLandForm
            ? Self.exportRoot.appendingPathComponent(LandFormExport.folderName, isDirectory: true)
            : Self.exportRoot
        let name = exportName(for: batch, in: destination)
        exportLive = LiveJob.start(.export, subject: name, status: "Đang dựng PDF…", progress: 0, counter: "0%")
        exporting = (batchID, 0)
        // Khóa máy hay rời app ngay sau khi bấm Xuất: iOS cho chạy nốt.
        let hold = BackgroundHold("Xuất lô")
        var ending = LiveJob.Ending.stopped
        defer {
            exportLive?.end(ending)
            exportLive = nil
            exporting = nil
            hold.end()
        }
        try? FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
        var named = batch
        named.name = name
        let result: ExportResult
        do {
            result = try await BatchExporter.export(batch: named, store: store, destination: destination,
                                                    conflict: .replace, progress: { value in
                Task { @MainActor in
                    if PhoneModel.shared.exporting?.id == batchID { PhoneModel.shared.exporting = (batchID, value) }
                }
            })
        } catch {
            show(error)
            ending = .failed("Chưa xuất được \(name)", detail: error.localizedDescription)
            return nil
        }
        ending = .ready("Đã xuất \(name).zip")
        // iPhone không có Thùng rác cho app: bản cũ giữ lại làm đường lui thì bỏ sau khi bản mới đã xong. Bản cũ ấy chắc
        // chắn là của lô này (`exportName`).
        if let backup = result.keptBackup { try? FileManager.default.removeItem(at: backup) }
        exportNames[batchID.uuidString] = name
        do {
            replace(try await store.markExported(batchID, revision: batch.revision))
        } catch { show(error) }
        // Màn bấm Xuất đã đóng trong lúc xuất thì không ai mở bảng chia sẻ: tự mở, không để bản xuất lặng lẽ mất dấu.
        SharePresenter.shared.expect(result.zip)
        return result.zip
    }

    /// Tên thư mục và ZIP đã dùng khi xuất từng lô (mã lô → tên), để xuất lại thì thay đúng bản của lô ấy.
    private var exportNames: [String: String] {
        get { UserDefaults.standard.dictionary(forKey: "exportNames") as? [String: String] ?? [:] }
        set { UserDefaults.standard.set(newValue, forKey: "exportNames") }
    }

    /// Tên khi xuất lô: tên lô, thay bản xuất trước của chính lô này. Tên đã có trong thư mục xuất mà không phải của lô này
    /// (lô khác trùng tên, lô đã xóa, thư mục "Đơn đăng ký" của khu Đơn, file người dùng tự để) thì không đụng tới: lô này
    /// xuất thành "<tên>-2", "-3"… Lô đang giữ một tên (dù bản xuất đã bị xóa) cũng không bị lô khác lấy mất tên ấy.
    private func exportName(for batch: Batch, in folder: URL) -> String {
        func key(_ name: String) -> String { name.precomposedStringWithCanonicalMapping.lowercased() }
        let base = Naming.sanitizedBatchName(batch.name)
        let names = exportNames
        let own = names[batch.id.uuidString].map(key)
        let siblings = batches.filter { $0.id != batch.id && $0.isLandForm == batch.isLandForm }
        let claimed = Set(siblings.compactMap { names[$0.id.uuidString] }.map(key))
        // Xuất trước khi có sổ tên: lô đã xuất mà không lô nào cùng khu trùng tên thì bản mang tên lô là của nó.
        let legacy = own == nil && batch.exportedAt != nil
            && !siblings.contains { key(Naming.sanitizedBatchName($0.name)) == key(base) }
        func usable(_ name: String) -> Bool {
            if !batch.isLandForm, key(name) == key(LandFormExport.folderName) { return false }
            if key(name) == own || (legacy && name == base) { return true }
            if claimed.contains(key(name)) { return false }
            return ![name, "\(name).zip"].contains { FileManager.default.fileExists(atPath: folder.appendingPathComponent($0).path) }
        }
        if usable(base) { return base }
        var number = 2
        while !usable("\(base)-\(number)") { number += 1 }
        return "\(base)-\(number)"
    }
}

/// Trang chụp chưa lưu được (camera đóng lúc trang còn lỗi): nằm trên thanh tab tới khi lưu được hay người dùng bỏ.
struct UnsavedShotsBar: View {
    @EnvironmentObject private var model: PhoneModel
    @State private var confirmsDiscard = false

    var body: some View {
        let count = model.unsavedShots.count
        if count > 0 {
            HStack(spacing: 16) {
                Label {
                    Text("\(count) trang chưa lưu")
                } icon: {
                    Image(systemName: "exclamationmark.triangle").foregroundStyle(.orange)
                }
                if model.retryingShots {
                    ProgressView()
                        .accessibilityLabel("Đang lưu lại")
                } else {
                    Button { model.retryUnsavedShots() } label: { Image(systemName: "arrow.clockwise") }
                        .accessibilityLabel("Thử lưu lại")
                    Button { confirmsDiscard = true } label: { Image(systemName: "trash") }
                        .tint(.red)
                        .accessibilityLabel("Bỏ")
                }
            }
            .font(.callout)
            .buttonStyle(.borderless)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(.regularMaterial, in: Capsule())
            // Sát trái: góc phải phía trên thanh tab là chỗ của nút camera nổi.
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .confirmationDialog("Bỏ \(count) trang chưa lưu?", isPresented: $confirmsDiscard, titleVisibility: .visible) {
                Button("Bỏ", role: .destructive) { model.discardUnsavedShots() }
            } message: {
                Text("Ảnh đã chụp sẽ mất hẳn.")
            }
        }
    }
}
