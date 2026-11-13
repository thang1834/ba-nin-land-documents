import CoreGraphics
import Foundation
import SmartDocCore
import SwiftUI
import UIKit

// Nhập và kiểm tra dữ liệu có sẵn, như bản Mac: đơn PDF có sẵn vào khu Đơn; lô cũ (ZIP hay thư mục) để kiểm tra thiếu cặp,
// tên sai, số trang lạ; PDF cũ chép vào thư viện riêng ("Dữ liệu đã nhập") không trùng, sửa tên file chưa đúng mẫu.

/// Một lô đang xem trong bảng kiểm tra: lô mở từ Tệp (thư mục hay ZIP), hoặc lô trong Dữ liệu đã nhập.
struct CheckedLot: Identifiable {
    enum Source {
        /// Thư mục chọn trong Tệp: giữ quyền đọc tới khi đóng bảng (đọc lại seri, xem PDF đều cần).
        case folder(URL, scoped: Bool)
        /// ZIP giải nén vào thư mục tạm; xóa khi đóng bảng.
        case zip
        /// Lô trong Dữ liệu đã nhập, đúng bản đã đọc.
        case library(ImportedLot)
    }

    /// Lô trong thư viện mang mã của lô đó; lô mở từ Tệp mang mã riêng của lần mở.
    let id: UUID
    let folder: URL
    var name: String
    var report: BatchReport
    let source: Source
    /// Đọc lại số seri trên GCN để so với tên file (chỉ lô mở từ Tệp, như bản Mac).
    var verified = 0
    var toVerify = 0
    var verifying = false

    var isLibrary: Bool {
        if case .library = source { return true }
        return false
    }
}

/// Bảng đang mở ở khu Quét.
enum ImportSheet: String, Identifiable {
    /// Lô vừa mở để kiểm tra.
    case check
    /// Dữ liệu đã nhập.
    case library

    var id: String { rawValue }
}

/// Màn trong ngăn điều hướng của bảng kiểm tra.
enum ImportRoute: Hashable {
    case lot(UUID)
    case item(lot: UUID, key: String)
    case file(lot: UUID, name: String)
}

/// Trạng thái nhập và kiểm tra dữ liệu có sẵn trên iPhone. Việc nặng (đọc PDF, giải nén, chép, đọc chữ) chạy ở nền; ở đây
/// chỉ giữ tiến độ và kết quả.
@MainActor
final class PhoneImports: ObservableObject {
    static let shared = PhoneImports()

    /// Thư viện PDF cũ, cùng cách lưu với bản Mac (`ImportLibrary`); nằm trong Application Support, không hiện trong Tệp.
    let library = ImportLibrary(root: PhoneModel.supportRoot.appendingPathComponent("Imported", isDirectory: true))
    /// Lô trong thư viện, mới sửa trước.
    @Published private(set) var libraryLots: [ImportedLot] = []
    @Published private(set) var libraryProblem: String?
    @Published private(set) var damagedLots = 0
    /// Bảng kiểm tra của từng lô: lô mở từ Tệp và lô trong thư viện đã xem.
    @Published private(set) var reports: [UUID: CheckedLot] = [:]
    @Published private(set) var reportErrors: [UUID: String] = [:]
    /// Lô mở từ Tệp đang hiện trong bảng Kiểm tra.
    @Published private(set) var openedID: UUID?
    @Published var sheet: ImportSheet?
    /// Đang giải nén hay đọc lô vừa chọn để kiểm tra.
    @Published private(set) var opening = false
    /// Nhập dữ liệu cũ đang chạy, 0…1.
    @Published private(set) var libraryProgress: Double?
    /// Kết quả lần nhập dữ liệu cũ vừa xong, hiện ở đầu Dữ liệu đã nhập tới khi đóng bảng.
    @Published private(set) var lastImport: ImportReport?
    /// Nhập đơn đang chạy: số file đã xong trên tổng số.
    @Published private(set) var formProgress: (done: Int, total: Int)?
    @Published private(set) var renaming = false

    private var loading: Set<UUID> = []
    private var verifications: [UUID: Task<Void, Never>] = [:]
    private var pendingForms: [URL] = []
    private var formRun: Task<Void, Never>?

    private var phone: PhoneModel { PhoneModel.shared }

    /// Thư mục giải nén ZIP để kiểm tra; dọn lúc mở app, phòng khi app tắt lúc bảng còn mở.
    private static let checksRoot = FileManager.default.temporaryDirectory.appendingPathComponent("Checks", isDirectory: true)

    private init() {
        try? FileManager.default.removeItem(at: Self.checksRoot)
        Task { await reloadLibrary() }
    }

    // MARK: Thư viện

    func reloadLibrary() async {
        let result = await library.loadAll()
        libraryLots = result.lots.sorted { $0.updatedAt > $1.updatedAt }
        libraryProblem = result.problem
        damagedLots = result.damaged.count
        // Bảng của lô đã đổi (vừa nhận thêm file, vừa sửa tên) được đọc lại khi mở (`prepareLibraryLot`); tới lúc đó bản cũ
        // vẫn hiện, không chớp trắng. Lô không còn trong thư viện thì bỏ.
        for (id, lot) in reports where lot.isLibrary && !libraryLots.contains(where: { $0.id == id }) { reports[id] = nil }
    }

    /// Đọc lô trong thư viện thành bảng kiểm tra, một lần cho mỗi bản của lô.
    func prepareLibraryLot(_ id: UUID) {
        guard let lot = libraryLots.first(where: { $0.id == id }) else { return }
        if let held = reports[id], case .library(let known) = held.source, known == lot { return }
        guard loading.insert(id).inserted else { return }
        reportErrors[id] = nil
        Task {
            defer { loading.remove(id) }
            let folder = await library.filesFolder(lotID: id)
            do {
                let report = try await Task.detached(priority: .userInitiated) { try BatchValidator.validate(folder: folder) }.value
                // Lô vừa đổi trong lúc đọc: lần mở sau đọc lại bản mới.
                guard libraryLots.first(where: { $0.id == id }) == lot else { return }
                reports[id] = CheckedLot(id: id, folder: folder, name: lot.name, report: report, source: .library(lot))
            } catch {
                reportErrors[id] = error.localizedDescription
            }
        }
    }

    // MARK: Kiểm tra lô cũ

    /// Mở một ZIP hay một thư mục lô để kiểm tra: thiếu cặp GCN/GT, tên sai, số trang lạ. Chỉ đọc, không sửa gì ở nơi mở.
    func check(_ url: URL) {
        guard !opening else { return }
        closeChecked()
        opening = true
        let root = Self.checksRoot
        Task {
            defer { opening = false }
            let scoped = url.startAccessingSecurityScopedResource()
            let isZip = url.pathExtension.lowercased() == "zip"
            var source = CheckedLot.Source.folder(url, scoped: scoped)
            var folder = url
            do {
                if isZip {
                    defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                    source = .zip
                    folder = try await Task.detached(priority: .userInitiated) {
                        try Self.coordinated(url) { try ZipReader.extractPDFs(zip: $0, into: root).folder }
                    }.value
                }
                let read = folder
                let report = try await Task.detached(priority: .userInitiated) { try BatchValidator.validate(folder: read) }.value
                let name = isZip ? url.deletingPathExtension().lastPathComponent : url.lastPathComponent
                let lot = CheckedLot(id: UUID(), folder: folder, name: name, report: report, source: source)
                guard !report.cases.isEmpty || !report.otherFiles.isEmpty else {
                    release(lot)
                    phone.say("Trong \(name) không có file PDF.", tone: .problem)
                    return
                }
                reports[lot.id] = lot
                openedID = lot.id
                sheet = .check
                verify(lot.id)
            } catch {
                if isZip {
                    if folder != url { try? FileManager.default.removeItem(at: folder) }
                } else if scoped {
                    url.stopAccessingSecurityScopedResource()
                }
                phone.show(error)
            }
        }
    }

    /// Đóng lô mở từ Tệp: thôi đọc seri, trả quyền đọc thư mục, xóa bản giải nén.
    func closeChecked() {
        guard let id = openedID else { return }
        openedID = nil
        verifications.removeValue(forKey: id)?.cancel()
        guard let lot = reports[id], !lot.isLibrary else { return }
        reports[id] = nil
        release(lot)
    }

    private func release(_ lot: CheckedLot) {
        switch lot.source {
        case .folder(let url, let scoped):
            if scoped { url.stopAccessingSecurityScopedResource() }
        case .zip:
            try? FileManager.default.removeItem(at: lot.folder)
        case .library:
            break
        }
    }

    /// Đọc lại seri trên bìa GCN để so với tên file, lần lượt từng hồ sơ ở nền. Chỉ thêm cảnh báo, không sửa gì.
    private func verify(_ id: UUID) {
        guard let lot = reports[id] else { return }
        let items = lot.report.cases.filter { $0.gcn != nil && $0.serial != nil }
        guard !items.isEmpty else { return }
        reports[id]?.toVerify = items.count
        reports[id]?.verifying = true
        verifications[id] = Task {
            for item in items {
                let issue = await Task.detached(priority: .utility) {
                    BatchValidator.verifySerial(item, reader: SerialReader())
                }.value
                guard !Task.isCancelled, reports[id] != nil else { return }
                reports[id]?.verified += 1
                if let issue, let index = reports[id]?.report.cases.firstIndex(where: { $0.key == item.key }) {
                    reports[id]?.report.cases[index].issues.append(issue)
                }
            }
            reports[id]?.verifying = false
            verifications[id] = nil
        }
    }

    // MARK: Sửa tên

    /// Đổi tên GCN và GT của một hồ sơ theo số seri, cùng lúc để luôn thành một cặp. Lô trong thư viện đổi tên ngay tại đó;
    /// lô mở từ Tệp được lưu một bản vào thư viện rồi đổi tên trên bản đó, nơi mở không bị đụng tới, và bảng chuyển sang
    /// bản đã lưu. Trả mã lô đang hiện hồ sơ sau khi sửa; nil khi không sửa được (lỗi đã báo).
    func repairFileNames(lotID: UUID, item: CaseReport, serial: Serial) async -> UUID? {
        guard !renaming, libraryProgress == nil, let lot = reports[lotID] else { return nil }
        let renames = item.fileRenames(serial: serial)
        guard !renames.isEmpty else { return lotID }
        renaming = true
        defer { renaming = false }
        let saved: ImportedLot
        do {
            if lot.isLibrary {
                saved = try await library.renameFiles(lotID: lotID, renames: renames)
            } else {
                saved = try await library.saveOpenedLot(folder: lot.folder, name: lot.name, renames: renames)
            }
        } catch {
            await reloadLibrary()
            phone.show(error)
            return nil
        }
        await reloadLibrary()
        let folder = await library.filesFolder(lotID: saved.id)
        if let report = try? await Task.detached(priority: .userInitiated, operation: { try BatchValidator.validate(folder: folder) }).value {
            reports[saved.id] = CheckedLot(id: saved.id, folder: folder, name: saved.name, report: report, source: .library(saved))
        }
        // Bảng sửa tên đã nói trước bản sửa nằm ở đâu; bảng kiểm tra chuyển sang bản đó, không cần báo thêm.
        if !lot.isLibrary, openedID == lotID {
            closeChecked()
            openedID = saved.id
        }
        return saved.id
    }

    // MARK: Nhập dữ liệu cũ

    /// Chép PDF của một thư mục lô (hay thư mục chứa nhiều lô, hay một ZIP) vào thư viện. File đã có không chép lại; trùng
    /// tên khác nội dung thì giữ cả hai. Nơi chọn không bị đổi.
    func importOldData(_ url: URL) {
        guard libraryProgress == nil, !renaming else { return }
        libraryProgress = 0
        let hold = BackgroundHold("Nhập dữ liệu cũ")
        Task {
            defer {
                libraryProgress = nil
                hold.end()
            }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            var folder = url
            var staging: URL?
            defer { if let staging { try? FileManager.default.removeItem(at: staging) } }
            do {
                if url.pathExtension.lowercased() == "zip" {
                    // Thư viện nhận thư mục: ZIP đặt một mình trong thư mục tạm thì thành đúng một lô mang tên ZIP.
                    let box = FileManager.default.temporaryDirectory.appendingPathComponent("Import-\(UUID().uuidString)", isDirectory: true)
                    staging = box
                    try await Task.detached(priority: .userInitiated) {
                        try FileManager.default.createDirectory(at: box, withIntermediateDirectories: true)
                        try Self.coordinated(url) { try FileManager.default.copyItem(at: $0, to: box.appendingPathComponent(url.lastPathComponent)) }
                    }.value
                    folder = box
                }
                let report = try await library.importFolder(folder) { value in
                    Task { @MainActor in
                        let imports = PhoneImports.shared
                        if imports.libraryProgress != nil { imports.libraryProgress = value }
                    }
                }
                await reloadLibrary()
                lastImport = report
                sheet = .library
            } catch {
                await reloadLibrary()
                phone.show(error)
            }
        }
    }

    /// Bảng đã đóng: thôi giữ lô mở từ Tệp và kết quả lần nhập vừa rồi.
    func sheetClosed() {
        closeChecked()
        lastImport = nil
    }

    static func importTitle(_ report: ImportReport) -> String {
        if report.failure != nil { return "Nhập dữ liệu dừng giữa chừng" }
        return report.filesAdded > 0 ? "Đã nhập dữ liệu cũ" : "Không có dữ liệu mới"
    }

    /// Các dòng kết quả như bản Mac.
    static func importSummary(_ report: ImportReport) -> [String] {
        var lines = ["Nhập mới \(report.filesAdded) PDF vào \(report.lotsAdded + report.lotsUpdated) lô."]
        if report.duplicates > 0 { lines.append("\(report.duplicates) PDF đã có, không chép lại.") }
        if report.renamed > 0 { lines.append("\(report.renamed) PDF trùng tên nhưng khác nội dung, giữ cả hai và đặt tên mới.") }
        if report.unreadable > 0 { lines.append("\(report.unreadable) PDF không mở được, đã bỏ qua.") }
        if report.skippedZips > 0 { lines.append("\(report.skippedZips) ZIP không dùng được, đã bỏ qua.") }
        if report.skippedFiles > 0 { lines.append("\(report.skippedFiles) file không phải PDF, đã bỏ qua.") }
        if report.skippedFolders > 0 { lines.append("\(report.skippedFolders) thư mục không có PDF, đã bỏ qua.") }
        if report.stoppedByStorage {
            lines.append("Đã dừng vì iPhone không đủ dung lượng. Phần đã nhập vẫn giữ nguyên. Hãy giải phóng dung lượng rồi nhập lại, app sẽ tiếp tục phần còn thiếu.")
        } else if let failure = report.failure {
            lines.append("Đã dừng vì lỗi: \(failure) Phần đã nhập vẫn giữ nguyên, nhập lại để tiếp tục.")
        }
        return lines
    }

    // MARK: Mở file chia sẻ vào app

    /// PDF mở bằng Bá Nin Quét từ app khác (Tệp, Mail, Zalo…): file đơn có sẵn vào khu Đơn; PDF khác thành hồ sơ mới trong lô
    /// quét hôm nay. Trả khu cần mở; nil khi file không dùng được (đã báo).
    func receive(_ url: URL) async -> AppTab? {
        guard url.isFileURL else { return nil }
        guard url.pathExtension.lowercased() == "pdf" else {
            phone.say("Bá Nin Quét chỉ nhận file PDF.", tone: .problem)
            return nil
        }
        let local = await Task.detached(priority: .userInitiated) { Self.leaveInbox(url) }.value
        let isForm = await Task.detached(priority: .userInitiated) { () -> Bool in
            let scoped = local.startAccessingSecurityScopedResource()
            defer { if scoped { local.stopAccessingSecurityScopedResource() } }
            return (try? Self.coordinated(local) { LandFormImport.looksLikeForm(pdf: $0) }) ?? false
        }.value
        if isForm {
            importForms([local])
            return .forms
        }
        do {
            let lot = try await phone.todayLot()
            phone.importFiles([local], to: .newCase(batchID: lot.id))
            return .scan
        } catch {
            phone.show(error)
            return nil
        }
    }

    /// File iOS chép vào Documents/Inbox (mở từ Mail) hiện cả trong Tệp › Bá Nin Quét: chuyển sang thư mục tạm của app.
    nonisolated private static func leaveInbox(_ url: URL) -> URL {
        let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let inbox = documents.appendingPathComponent("Inbox", isDirectory: true).resolvingSymlinksInPath().path
        guard url.resolvingSymlinksInPath().path.hasPrefix(inbox + "/") else { return url }
        let box = FileManager.default.temporaryDirectory.appendingPathComponent("Opened-\(UUID().uuidString)", isDirectory: true)
        let moved = box.appendingPathComponent(url.lastPathComponent)
        do {
            try FileManager.default.createDirectory(at: box, withIntermediateDirectories: true)
            try FileManager.default.moveItem(at: url, to: moved)
            return moved
        } catch {
            return url
        }
    }

    /// Đọc file qua bộ điều phối của iOS: file trên iCloud chưa tải về được tải trước khi đọc.
    nonisolated static func coordinated<T>(_ url: URL, _ body: (URL) throws -> T) throws -> T {
        var failure: NSError?
        var result: Result<T, Error>?
        NSFileCoordinator().coordinate(readingItemAt: url, options: [], error: &failure) { actual in
            result = Result { try body(actual) }
        }
        if let failure { throw failure }
        guard let result else { throw CocoaError(.fileReadUnknown) }
        return try result.get()
    }
}

// MARK: Nhập đơn có sẵn

extension PhoneImports {
    /// Mỗi file PDF đơn (in từ trang Nhập đơn, hay do app xuất) thành một hồ sơ đơn: các ô đọc từ lớp chữ, trang đơn giữ
    /// nguyên làm trang Đơn, trang căn cước làm GT. Đơn vào lô đơn của ngày sửa file. Các lượt nhập nối đuôi nhau.
    func importForms(_ urls: [URL]) {
        guard !urls.isEmpty else { return }
        pendingForms += urls
        if let progress = formProgress { formProgress = (progress.done, progress.total + urls.count) }
        guard formRun == nil else { return }
        formProgress = (0, pendingForms.count)
        formRun = Task {
            let hold = BackgroundHold("Nhập đơn")
            while !pendingForms.isEmpty {
                let next = pendingForms
                pendingForms = []
                await runFormImport(next)
            }
            hold.end()
            formProgress = nil
            formRun = nil
        }
    }

    private func advanceForms(by count: Int = 1) {
        guard let progress = formProgress else { return }
        formProgress = (min(progress.done + count, progress.total), progress.total)
    }

    /// Như `LandFormCases.importForms` của bản Mac: file trùng với hồ sơ đã có trong lô (cùng họ tên, cùng tờ và thửa) thì
    /// bỏ qua; bản tải trùng ("… (1).pdf") thay cho bản tải trước của cùng đơn. Mỗi file xong là hiện ngay trong danh sách.
    private func runFormImport(_ urls: [URL]) async {
        let forms = FormModel.shared
        let memory = forms.memory
        var waited = 0
        while !phone.loaded, waited < 100 {
            try? await Task.sleep(for: .milliseconds(50))
            waited += 1
        }
        await forms.flushAll()

        var imported: [FormRoute] = []
        var skipped: [String] = []
        var uncoded: Set<String> = []
        /// Lô đơn tạo ra trong lượt này; lô rốt cuộc không nhận đơn nào thì gỡ, không để lại một ngày trống.
        var created: Set<UUID> = []
        let before = Set(phone.batches.map(\.id))
        var ready: [URL: ReadForm] = [:]
        var replaced: [URL: URL] = [:]
        for copies in Dictionary(grouping: urls, by: { Self.downloadCopy(of: $0).key }).values where Set(copies).count > 1 {
            let ordered = Set(copies).sorted { Self.downloadCopy(of: $0).copy < Self.downloadCopy(of: $1).copy }
            for url in ordered { ready[url] = await Self.load(url) }
            guard let last = ordered.last(where: { (try? ready[$0]?.result.get()) != nil }),
                  let kept = try? ready[last]?.result.get() else { continue }
            for url in ordered where Self.downloadCopy(of: url).copy < Self.downloadCopy(of: last).copy {
                guard let old = try? ready[url]?.result.get(), Self.isRedownload(old.record.form, of: kept.record.form) else { continue }
                replaced[url] = last
            }
        }
        // Bản thay đứng vào chỗ của bản tải trước, để đơn xếp theo thứ tự file đã chọn.
        let newest = Set(replaced.values)
        var queue: [URL] = []
        for url in urls {
            if let newer = replaced[url] {
                // Bản tải sau thay bản tải trước là việc thường (tải lại sau khi sửa chỗ sai): không báo.
                advanceForms()
                if !queue.contains(newer) { queue.append(newer) }
            } else if !newest.contains(url) || !queue.contains(url) {
                queue.append(url)
            }
        }
        for url in queue {
            defer { advanceForms() }
            let name = url.lastPathComponent
            let file: ReadForm
            if let loaded = ready.removeValue(forKey: url) { file = loaded } else { file = await Self.load(url) }
            do {
                let made = try file.result.get()
                var record = made.record
                Self.settleLocality(&record, memory: memory)
                let target = try await formLot(for: file.modified)
                if !before.contains(target.id) { created.insert(target.id) }
                let current = phone.batch(target.id) ?? target
                if let key = Self.identity(of: record.form),
                   current.cases.contains(where: { $0.form.flatMap { Self.identity(of: $0.form) } == key }) {
                    skipped.append("\(name) (đã có ở lô \(target.name))")
                    continue
                }
                let store = phone.store
                let (added, caseID) = try await store.addFormCase(batchID: target.id, form: record)
                var latest = added
                do {
                    if !made.formPages.isEmpty {
                        latest = try await store.addPages(batchID: target.id, caseID: caseID, kind: .gcn, images: made.formPages).0
                    }
                    if !made.cardPages.isEmpty {
                        latest = try await store.addPages(batchID: target.id, caseID: caseID, kind: .gt, images: made.cardPages).0
                    }
                } catch {
                    // Không để lại hồ sơ thiếu trang của một file nhập dở.
                    if let cleaned = try? await store.deleteCase(batchID: target.id, caseID: caseID) { phone.replace(cleaned) }
                    throw error
                }
                phone.replace(latest)
                imported.append(FormRoute(batchID: target.id, caseID: caseID))
                if let locality = record.locality, LandForm.tidy(locality.communeCode).isEmpty, !locality.title.isEmpty {
                    uncoded.insert(locality.title)
                }
            } catch {
                skipped.append("\(name) (\(Self.reason(error)))")
            }
        }
        for id in created where phone.batch(id)?.cases.isEmpty == true { phone.deleteLot(id) }

        // Một đơn thì mở luôn, như bản Mac chọn đơn vừa nhập; nhiều đơn cùng một lô thì mở lô đó để thấy cả lượt.
        if imported.count == 1, let only = imported.first {
            forms.open(only)
        } else if let lot = imported.first?.batchID, imported.allSatisfy({ $0.batchID == lot }) {
            forms.path = [.lot(lot)]
        }
        var message = imported.isEmpty ? "Chưa nhập được đơn nào." : "Đã nhập \(imported.count) đơn."
        if !skipped.isEmpty { message += " Bỏ qua \(Self.listed(skipped))." }
        if !imported.isEmpty, let place = uncoded.sorted().first {
            message += " \(place) chưa có mã xã: khai trong Cài đặt."
        }
        let clean = skipped.isEmpty && uncoded.isEmpty
        // Một đơn nhập gọn thì đơn đã mở ra trước mắt: không báo gì thêm.
        if clean, imported.count == 1 { return }
        phone.say(message, tone: clean ? .done : .problem)
    }

    /// Lô đơn của một ngày: lô đang có của ngày đó (đúng tên, không thì cùng ngày), chưa có thì tạo. Lô hôm nay đi qua
    /// `FormModel.todayLot` để không sinh hai lô cùng ngày khi nút Đơn mới đang tạo nó.
    private func formLot(for date: Date) async throws -> Batch {
        let name = Naming.batchName(for: date)
        if name == Naming.batchName(for: Date()) { return try await FormModel.shared.todayLot() }
        let day = Naming.batchDate(from: name)
        if let lot = phone.formLots.first(where: { $0.name == name })
            ?? phone.formLots.first(where: { day != nil && Naming.batchDate(from: $0.name) == day }) {
            return lot
        }
        let made = try await phone.store.createBatch(name: name, date: date, kind: .landForm)
        phone.replace(made)
        return made
    }

    /// Địa bàn đọc từ file chỉ có tên: lấy mã xã và danh sách thôn của địa bàn đã nhớ cùng tên. Chưa nhớ thì thêm vào danh
    /// sách (không đổi địa bàn đang dùng), để người dùng khai mã xã một lần cho mọi đơn vừa nhập.
    private static func settleLocality(_ record: inout LandFormRecord, memory: FormMemory) {
        guard let read = record.locality, !LandForm.tidy(read.name).isEmpty else { return FormModel.settleHamlet(&record) }
        if let known = memory.known(like: read) {
            if LandForm.tidy(read.communeCode).isEmpty {
                var taken = known
                if LandForm.tidy(taken.province).isEmpty { taken.province = read.province }
                record.locality = taken
            }
        } else {
            memory.upsert(read, choosing: false)
            record.locality = memory.known(like: read) ?? read
        }
        FormModel.settleHamlet(&record)
    }

    /// Dấu nhận ra cùng một đơn: họ tên và danh sách (tờ, thửa). Nil khi đơn không có cả hai, không đủ để so.
    static func identity(of form: LandForm) -> String? {
        let name = LandForm.tidy(form.fullName).lowercased()
        let parcels = (form.template.hasParcelTable ? form.filledParcels : [form.parcel])
            .map { "\(LandForm.tidy($0.sheet))/\(LandForm.tidy($0.number))".lowercased() }
            .filter { $0 != "/" }
        guard !name.isEmpty, !parcels.isEmpty else { return nil }
        return name + "|" + parcels.joined(separator: ";")
    }

    /// Trình duyệt tải trùng một file thì thêm số trong ngoặc vào cuối tên ("Don_A (1).pdf"): tên chung của các bản tải
    /// (cùng thư mục, bỏ số) và số thứ tự; bản tải đầu là 0.
    nonisolated static func downloadCopy(of url: URL) -> (key: String, copy: Int) {
        var stem = url.deletingPathExtension().lastPathComponent
        var copy = 0
        if let tail = stem.range(of: #"\s*\(\d{1,3}\)$"#, options: .regularExpression) {
            copy = Int(stem[tail].filter(\.isNumber)) ?? 0
            stem = String(stem[..<tail.lowerBound])
        }
        let folder = url.deletingLastPathComponent().standardizedFileURL.path
        return ("\(folder)/\(stem).\(url.pathExtension)".lowercased(), copy)
    }

    /// Hai bản tải của cùng một đơn: họ tên giống nhau khi bỏ dấu và số giấy tờ không khác hẳn nhau (sửa một hai chữ số gõ
    /// nhầm vẫn là một người). Hai người trùng họ tên có số giấy tờ khác nhiều chữ số: đó là hai đơn.
    static func isRedownload(_ earlier: LandForm, of later: LandForm) -> Bool {
        func folded(_ text: String) -> String {
            LandForm.tidy(text).folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "vi_VN"))
                .replacingOccurrences(of: "đ", with: "d")
        }
        guard folded(earlier.fullName) == folded(later.fullName) else { return false }
        let a = Array(earlier.idNumber.filter(\.isNumber)), b = Array(later.idNumber.filter(\.isNumber))
        if a.isEmpty || b.isEmpty || a == b { return true }
        guard a.count == b.count else { return abs(a.count - b.count) == 1 }
        return zip(a, b).filter { $0 != $1 }.count <= 2
    }

    private static func reason(_ error: Error) -> String {
        switch error as? LandFormImport.Failure {
        case .notAForm?: return "không phải đơn"
        case .unreadable?: return "không đọc được"
        case nil: return error.localizedDescription
        }
    }

    private static func listed(_ names: [String]) -> String {
        let shown = names.prefix(2).joined(separator: "; ")
        return names.count > 2 ? "\(shown) và \(names.count - 2) file khác" : shown
    }

    /// Một file đơn đã đọc ở nền, kèm ngày sửa file (đơn vào lô của ngày đó).
    private struct ReadForm: @unchecked Sendable {
        var result: Result<LandFormImportResult, Error>
        var modified: Date
    }

    private static func load(_ url: URL) async -> ReadForm {
        await Task.detached(priority: .userInitiated) {
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
            let result = Result { () throws -> LandFormImportResult in
                guard let data = try? coordinated(url, { try Data(contentsOf: $0) }) else {
                    throw LandFormImport.Failure.unreadable(url.lastPathComponent)
                }
                var made = try LandFormImport.read(pdfData: data, name: url.lastPathComponent)
                made.cardPages = cardSides(made.cardPages)
                return made
            }
            return ReadForm(result: result, modified: modified ?? Date())
        }.value
    }

    /// Tờ in cả hai mặt thẻ căn cước (ba-nin in hai mặt lên một tờ A4) thành từng trang GT một mặt, mặt trên trước, như bản
    /// Mac làm khi tách tờ ra (`LandFormImportCards`): ô Mặt trước / Mặt sau của đơn hiện đúng từng mặt, tờ đơn in lại có
    /// hai ảnh thẻ. Mặt lấy ra đã là ảnh thẻ gọn nên kèm chính nó làm ảnh gốc (tính là đã cắt). Trang không tách được giữ
    /// nguyên.
    nonisolated static func cardSides(_ pages: [PagePayload]) -> [PagePayload] {
        pages.flatMap { page -> [PagePayload] in
            guard page.fileExtension == "pdf", let provider = CGDataProvider(data: page.data as CFData),
                  let document = CGPDFDocument(provider), document.numberOfPages == 1, let sheet = document.page(at: 1),
                  let sides = LandFormImportCards.cards(on: sheet), sides.count >= 2 else { return [page] }
            return sides.map { side in
                PagePayload(data: side.data, fileExtension: side.fileExtension, width: side.width, height: side.height,
                            original: side.fileExtension == "jpg" ? side.data : nil)
            }
        }
    }
}
