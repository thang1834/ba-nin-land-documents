import AppKit
import Combine
import SmartDocCore

// Việc trên cả hồ sơ đơn: tạo đơn mới, nhập đơn từ file PDF, dọn đơn bỏ không, đưa mã xã vừa khai tới các đơn còn thiếu.

@MainActor
enum LandFormCases {
    /// Đọc một file PDF đơn có sẵn. Tách ra để test thay bằng bản giả khi lõi chưa có bộ đọc thật.
    static var readForm: @Sendable (URL) throws -> LandFormImportResult = { try LandFormImport.read(pdf: $0) }

    /// Ô nhận con trỏ khi đơn mới hiện ra: Họ và tên khi bấm Đơn mới; Điện thoại khi ảnh thẻ từ điện thoại mở đơn (họ
    /// tên và số CCCD sẽ đọc từ thẻ, còn lại số điện thoại phải gõ).
    enum Focus { case name, phone }

    /// Hồ sơ vừa tạo bằng "Đơn mới": cột nhập đặt con trỏ vào ô Họ và tên một lần.
    static var justCreated: UUID?
    /// Ô của `justCreated` nhận con trỏ.
    static var justCreatedFocus = Focus.name

    private static var creating = false
    private static var importing = false
    private static var watcher: AnyCancellable?
    private static var lastCase: UUID?

    /// Nhận bản mới của một lô sau khi kho đã ghi. Bản cũ hơn bản model đang giữ (hai việc ghi xong sát nhau, trả lời về
    /// lệch thứ tự) thì bỏ: bản mới hơn đã gồm cả thay đổi này.
    static func adopt(_ batch: Batch, in model: AppModel) {
        if let known = model.batches.first(where: { $0.id == batch.id }), known.revision > batch.revision { return }
        model.replace(batch)
    }

    // MARK: Lô đơn

    /// Lô đơn đang có của một ngày: lô đúng tên ngày đó, không thì lô đơn khác cùng ngày.
    private static func existingBatch(named name: String, in model: AppModel) -> Batch? {
        let lots = model.batches.filter(\.isLandForm)
        if let exact = lots.first(where: { $0.name == name }) { return exact }
        guard let day = Naming.batchDate(from: name) else { return nil }
        return lots.first { Naming.batchDate(from: $0.name) == day }
    }

    /// Chờ việc tạo lô đang dở ở chỗ khác xong đã, để không ra hai lô cùng ngày. Nhường vài nhịp cho tác vụ kia kịp gọi
    /// kho, rồi đi một vòng qua kho: kho làm tuần tự, nên lúc quay về thì lô kia (nếu có) đã nằm trong danh sách.
    private static func settleLots(in model: AppModel) async {
        for _ in 0..<3 { await Task.yield() }
        _ = await model.store.exportsDir(batchID: UUID())
        await Task.yield()
    }

    /// Lô đơn của một ngày: lô đang có của ngày đó, chưa có thì tạo.
    static func batch(for date: Date, in model: AppModel) async throws -> Batch {
        let name = Naming.batchName(for: date)
        if let found = existingBatch(named: name, in: model) { return found }
        // Lô đơn của hôm nay khi vừa sang khu Đăng ký: cửa sổ chính đang tự tạo nó, và `ensureBatch` gộp các lần tạo trùng
        // nhau thành một. Đi qua đó thay vì tạo thêm ở đây.
        if name == Naming.batchName(for: Date()), model.mode == .landForm, model.currentBatch == nil,
           let ensured = await model.ensureBatch(), ensured.isLandForm, ensured.name == name {
            return ensured
        }
        await settleLots(in: model)
        if let found = existingBatch(named: name, in: model) { return found }
        let made = try await model.store.createBatch(name: name, date: date, kind: .landForm)
        // Cùng thứ tự với lúc mở app: lô mới tạo đứng trước.
        let index = model.batches.firstIndex { $0.createdAt <= made.createdAt } ?? model.batches.count
        model.batches.insert(made, at: index)
        return made
    }

    /// Lô nhận đơn mới: lô đơn đang chọn, không thì lô đơn của hôm nay (tạo khi chưa có).
    private static func currentBatch(in model: AppModel) async throws -> Batch {
        if let current = model.currentBatch, current.isLandForm { return current }
        await settleLots(in: model)
        if let current = model.currentBatch, current.isLandForm { return current }
        if model.mode == .landForm, let ensured = await model.ensureBatch(), ensured.isLandForm { return ensured }
        return try await batch(for: Date(), in: model)
    }

    /// Chọn một hồ sơ đơn ở cửa sổ chính. Gán lô trước (đổi `selection` xóa hồ sơ đang chọn); khu làm việc đi theo lô.
    private static func select(batchID: UUID, caseID: UUID, in model: AppModel) {
        if model.isSearching { model.searchText = "" }
        model.selection = .batch(batchID)
        if model.mode != .landForm { model.setMode(.landForm) }
        // Đổi khu có thể chọn lại lô hôm nay của khu đó: chọn lại đúng lô của hồ sơ này.
        if model.selection != .batch(batchID) { model.selection = .batch(batchID) }
        model.selectedCase = caseID
        model.rowToReveal = .record(batch: batchID, caseID: caseID)
    }

    // MARK: Đơn mới

    /// Hồ sơ đơn mới (mẫu và địa bàn vừa dùng, ngày hôm nay) trong lô đơn đang chọn, rồi chọn nó. Trả mã hồ sơ mới.
    @discardableResult
    static func create(in model: AppModel, focus: Focus = .name) async -> UUID? {
        guard !creating else { return nil }
        creating = true
        defer { creating = false }
        watch(model)
        do {
            let batch = try await currentBatch(in: model)
            let blank = LandFormDraft.blank(memory: .shared)
            let (updated, caseID) = try await model.store.addFormCase(batchID: batch.id, form: blank)
            adopt(updated, in: model)
            LandFormEditLock.shared.begin(caseID, from: blank)
            justCreated = caseID
            justCreatedFocus = focus
            select(batchID: batch.id, caseID: caseID, in: model)
            return caseID
        } catch {
            model.show(error)
            return nil
        }
    }

    // MARK: Nhân bản đơn

    /// Hồ sơ vừa nhân bản: cột nhập đặt con trỏ vào ô Thửa đất số một lần.
    static var justCopied: UUID?

    /// Đơn mới cho cùng người kê khai (một người làm nhiều đơn, mỗi đơn một thửa). Giữ người kê khai, địa bàn, thôn, mẫu,
    /// giấy tờ nộp kèm, và các ô thường giống nhau giữa các thửa của một người: địa chỉ thửa, loại đất, thời hạn, nguồn gốc,
    /// sử dụng từ. Bỏ tờ, thửa, diện tích, vì mỗi đơn một thửa khác và mã hồ sơ đặt theo tờ, thửa: giữ lại thì hai đơn trùng
    /// mã. Bảng thửa của mẫu nhiều thửa để trống. Ngày làm đơn là hôm nay, như mọi đơn mới.
    static func copied(_ source: LandFormRecord, date: Date = Date()) -> LandFormRecord {
        let old = source.form
        var form = LandForm(template: old.template, date: date)
        form.fullName = old.fullName
        form.idNumber = old.idNumber
        form.address = old.address
        form.phone = old.phone
        form.email = old.email
        form.attachments = old.attachments
        form.recipient = old.recipient
        form.place = old.place
        form.since = old.since
        form.parcel = LandParcel(address: old.parcel.address, landUse: old.template.fixedLandCode ?? old.parcel.landUse,
                                 term: old.parcel.term, origin: old.parcel.origin)
        return LandFormRecord(form: form, locality: source.locality, hamlet: source.hamlet)
    }

    /// Nhân bản một hồ sơ đơn ngay trong lô của nó (xem `copied`), kèm trang GT (căn cước của cùng người) và chữ ký; tờ đơn
    /// đã quét không theo sang, đơn mới in bằng bản app dựng. Chọn đơn mới và trả mã của nó; lỗi giữa chừng thì gỡ đơn dở.
    @discardableResult
    static func duplicate(batchID: UUID, caseID: UUID, in model: AppModel) async -> UUID? {
        guard !creating else { return nil }
        creating = true
        defer { creating = false }
        watch(model)
        // Chữ vừa gõ của đơn gốc còn trong nháp: ghi xuống trước, rồi chép từ kho.
        if let draft = LandFormDrafts.shared.existing(caseID) { await draft.flush() }
        var made: UUID?
        do {
            let batch = try await model.store.batch(batchID)
            guard let source = batch.cases.first(where: { $0.id == caseID }), let form = source.form else {
                throw SmartDocError.caseNotFound
            }
            let copy = copied(form)
            let added = try await model.store.addFormCase(batchID: batchID, form: copy)
            var updated = added.0
            let copyID = added.1
            made = copyID
            if !source.gtPages.isEmpty {
                updated = try await model.store.copyGT(fromBatch: batchID, fromCase: caseID, toBatch: batchID, toCase: copyID,
                                                       expectedPages: source.gtPages)
            }
            if let url = await model.store.signatureURL(batchID: batchID, record: source) {
                let png = try Data(contentsOf: url)
                updated = try await model.store.setSignature(batchID: batchID, caseID: copyID, png: png)
            }
            adopt(updated, in: model)
            // Đơn mới để gõ tờ, thửa: mở sẵn, Lưu (⌘S) khi xong.
            LandFormEditLock.shared.begin(copyID, from: copy)
            justCopied = copyID
            select(batchID: batchID, caseID: copyID, in: model)
            // Đơn mới trông y như đơn gốc (cùng tên, cùng thẻ): nói rõ đang ở đơn nào và việc còn lại.
            let missing = form.form.template.hasParcelTable ? "các thửa" : "tờ, thửa, diện tích"
            model.say("Đã nhân bản đơn. Đang ở đơn mới: gõ \(missing).")
            return copyID
        } catch {
            if let made, let cleaned = try? await model.store.deleteCase(batchID: batchID, caseID: made) {
                adopt(cleaned, in: model)
            }
            model.show(error)
            return nil
        }
    }

    // MARK: Dọn đơn bỏ không

    /// Theo dõi hồ sơ đang chọn: rời một hồ sơ đơn thì ghi nháp của nó, và nếu nó là đơn trống (`isBlankForm`) thì xóa.
    static func watch(_ model: AppModel) {
        guard watcher == nil else { return }
        lastCase = model.selectedCase
        watcher = model.$selectedCase.removeDuplicates().sink { next in
            let previous = lastCase
            lastCase = next
            guard let previous, previous != next else { return }
            Task { await left(previous, in: model) }
        }
    }

    private static func left(_ caseID: UUID, in model: AppModel) async {
        guard let batchID = model.batches.first(where: { $0.isLandForm && $0.cases.contains { $0.id == caseID } })?.id else {
            return
        }
        let draft = LandFormDrafts.shared.existing(caseID)
        if let draft { await draft.flush() }
        // Rời đơn đang sửa: chữ đã gõ được giữ (vừa ghi), đơn khóa lại. Ghi không được thì để mở cho lần sau lưu lại.
        if draft?.isDirty != true, model.selectedCase != caseID { LandFormEditLock.shared.finish(caseID) }
        await removeIfAbandoned(batchID: batchID, caseID: caseID, in: model)
    }

    /// Có bản quét, ảnh điện thoại hay lượt chụp nào đang hướng về hồ sơ này không. Còn thì không dọn: trang về muộn phải
    /// có chỗ để vào.
    private static func isAwaited(batchID: UUID, caseID: UUID, in model: AppModel) -> Bool {
        if model.isReceiving || model.desk != nil || LandFormLink.shared.isReceiving(caseID) { return true }
        switch model.step {
        case .gt(_, caseID), .gcn(_, caseID), .recapture(_, caseID, _, _), .slip(_, caseID): return true
        default: break
        }
        switch model.armed {
        case .gt(_, caseID)?, .gcn(_, caseID)?, .recapture(_, caseID, _, _, _)?: return true
        default: break
        }
        return model.phoneLink?.lanes.contains { $0.caseID == caseID } ?? false
    }

    /// Xóa hồ sơ đơn nếu nó đang không được chọn và là đơn trống theo bản mới nhất của kho: chưa gõ ô nào, chưa chọn
    /// thôn, chưa ký, không trang nào. Bấm "Đơn mới" rồi đi chỗ khác thì không để lại dòng "Đơn chưa có tên".
    static func removeIfAbandoned(batchID: UUID, caseID: UUID, in model: AppModel) async {
        guard model.selectedCase != caseID, !isAwaited(batchID: batchID, caseID: caseID, in: model),
              let fresh = try? await model.store.batch(batchID),
              fresh.cases.first(where: { $0.id == caseID })?.isBlankForm == true,
              model.selectedCase != caseID, !isAwaited(batchID: batchID, caseID: caseID, in: model),
              let updated = try? await model.store.deleteCase(batchID: batchID, caseID: caseID) else { return }
        LandFormDrafts.shared.discard(caseID)
        adopt(updated, in: model)
    }

    // MARK: Địa bàn

    /// Người dùng vừa khai mã xã cho một địa bàn: các đơn của địa bàn đó còn thiếu mã xã (nhập từ file, hay làm trước khi
    /// khai) nhận luôn mã xã và danh sách thôn, khỏi mở từng đơn chọn lại. Đơn đã có mã thì giữ nguyên.
    static func spread(_ locality: LandLocality, in model: AppModel) async {
        guard !LandForm.tidy(locality.communeCode).isEmpty else { return }
        let memory = LandFormMemory.shared
        for batch in model.batches where batch.isLandForm {
            for record in batch.cases {
                guard let filled = memory.completed(record.form?.locality), filled.id == locality.id else { continue }
                await LandFormDrafts.shared.edit(batchID: batch.id, caseID: record.id) { form in
                    form.locality = filled
                    settleHamlet(&form)
                }
            }
        }
    }

    /// Thôn của hồ sơ theo danh sách thôn của địa bàn: tên đã có thì viết đúng như trong danh sách (để mọi đơn cùng thôn
    /// xuất vào một thư mục), chưa có thì đoán theo địa chỉ. Địa bàn chưa có danh sách thôn thì giữ nguyên.
    static func settleHamlet(_ record: inout LandFormRecord) {
        guard let hamlets = record.locality?.hamlets, !hamlets.isEmpty else { return }
        let hamlet = record.tidyHamlet
        if let same = hamlets.first(where: { LandForm.tidy($0).compare(hamlet, options: [.caseInsensitive]) == .orderedSame }) {
            record.hamlet = same
        } else if hamlet.isEmpty {
            record.hamlet = guessedHamlet(for: record) ?? ""
        }
    }

    /// Thôn có tên nằm trong địa chỉ thửa đất đầu tiên, không thì trong địa chỉ người kê khai; tên dài nhất thắng.
    static func guessedHamlet(for record: LandFormRecord) -> String? {
        guard let hamlets = record.locality?.hamlets, !hamlets.isEmpty else { return nil }
        let form = record.form
        let parcelAddress = form.template.hasParcelTable ? (form.filledParcels.first?.address ?? "") : form.parcel.address
        for text in [parcelAddress, form.address] where !text.isEmpty {
            let matches = hamlets.filter { !LandForm.tidy($0).isEmpty && text.localizedCaseInsensitiveContains($0) }
            if let best = matches.max(by: { $0.count < $1.count }) { return best }
        }
        return nil
    }

    // MARK: Nhập đơn từ file PDF

    /// Dấu nhận ra cùng một đơn: họ tên và danh sách (tờ, thửa). Nil khi đơn không có cả hai, không đủ để so.
    static func identity(of form: LandForm) -> String? {
        let name = LandForm.tidy(form.fullName).lowercased()
        let parcels = (form.template.hasParcelTable ? form.filledParcels : [form.parcel])
            .map { "\(LandForm.tidy($0.sheet))/\(LandForm.tidy($0.number))".lowercased() }
            .filter { $0 != "/" }
        guard !name.isEmpty, !parcels.isEmpty else { return nil }
        return name + "|" + parcels.joined(separator: ";")
    }

    private struct ReadFile: @unchecked Sendable {
        var result: Result<LandFormImportResult, Error>
        var modified: Date
    }

    private static func load(_ url: URL, _ read: @escaping @Sendable (URL) throws -> LandFormImportResult) async -> ReadFile {
        await Task.detached(priority: .userInitiated) {
            let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
            return ReadFile(result: Result { try read(url) }, modified: modified ?? Date())
        }.value
    }

    /// Trình duyệt tải trùng một file thì thêm số trong ngoặc vào cuối tên ("Don_A (1).pdf"). Trả về tên chung của các bản
    /// tải (cùng thư mục, bỏ số) và số thứ tự; bản tải đầu là 0.
    static func downloadCopy(of url: URL) -> (key: String, copy: Int) {
        var stem = url.deletingPathExtension().lastPathComponent
        var copy = 0
        if let tail = stem.range(of: #"\s*\(\d{1,3}\)$"#, options: .regularExpression) {
            copy = Int(stem[tail].filter(\.isNumber)) ?? 0
            stem = String(stem[..<tail.lowerBound])
        }
        let folder = url.deletingLastPathComponent().standardizedFileURL.path
        return ("\(folder)/\(stem).\(url.pathExtension)".lowercased(), copy)
    }

    /// Hai bản tải của cùng một đơn: họ tên giống nhau khi bỏ dấu (tên file sinh từ họ tên không dấu, nên sửa dấu vẫn ra cùng
    /// tên file) và số giấy tờ không khác hẳn nhau (sửa một hai chữ số gõ nhầm vẫn là một người). Hai người trùng họ tên có
    /// số giấy tờ khác nhiều chữ số: đó là hai đơn, không bản nào thay bản nào.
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

    /// Địa bàn đọc từ file chỉ có tên: lấy mã xã và danh sách thôn của địa bàn đã nhớ cùng tên. Chưa nhớ thì thêm vào danh
    /// sách, để người dùng khai mã xã một lần cho mọi đơn vừa nhập.
    private static func settleLocality(_ record: inout LandFormRecord, memory: LandFormMemory) {
        guard let read = record.locality, !LandForm.tidy(read.name).isEmpty else { return settleHamlet(&record) }
        if let known = memory.known(like: read) {
            if LandForm.tidy(read.communeCode).isEmpty {
                var taken = known
                if LandForm.tidy(taken.province).isEmpty { taken.province = read.province }
                record.locality = taken
            }
        } else {
            let chosen = memory.localityID
            memory.upsert(read)
            // Địa bàn đã biết mã xã thì bản vừa nhớ có mã: đơn lấy luôn bản đó.
            record.locality = memory.known(like: read) ?? read
            // Nhập file không đổi địa bàn người dùng đang làm.
            if chosen != nil { memory.choose(chosen) }
        }
        settleHamlet(&record)
    }

    /// Lý do bỏ qua một file, ngắn, không lặp tên file.
    private static func reason(_ error: Error) -> String {
        switch error as? LandFormImport.Failure {
        case .notAForm?: return "không phải Đơn đăng ký đất đai"
        case .unreadable?: return "không đọc được"
        case nil: return error.localizedDescription
        }
    }

    private static func listed(_ names: [String]) -> String {
        let shown = names.prefix(3).joined(separator: "; ")
        return names.count > 3 ? "\(shown) và \(names.count - 3) file khác" : shown
    }

    /// Mỗi file PDF đơn thành một hồ sơ đơn: thông tin đọc từ lớp chữ, các trang đơn giữ nguyên làm trang ô Đơn, trang căn
    /// cước làm GT. Đơn vào lô đơn của ngày sửa file, để đơn hôm nào về đúng ngày đó. File trùng với hồ sơ đã có trong lô
    /// (cùng họ tên, cùng tờ và thửa) thì bỏ qua. Trong một lượt nhập, bản tải trùng ("… (1).pdf") thay cho bản tải trước
    /// của cùng đơn: người làm đơn tải lại sau khi sửa chỗ sai, nên bản sau mới là bản đúng.
    static func importForms(_ urls: [URL], in model: AppModel) async {
        guard !urls.isEmpty else { return }
        guard !importing else {
            model.say("Đang nhập đơn. Chờ xong rồi thêm file tiếp.", tone: .info)
            return
        }
        importing = true
        defer { importing = false }
        watch(model)
        await LandFormDrafts.flush()
        if urls.count > 3 { model.say("Đang nhập \(urls.count) file đơn…", tone: .info) }

        let read = readForm
        let memory = LandFormMemory.shared
        var imported: [(batchID: UUID, caseID: UUID)] = []
        var skipped: [String] = []
        var latest: [UUID: Batch] = [:]
        var uncoded: Set<String> = []
        /// Lô đơn tạo ra trong lượt nhập này; lô nào rốt cuộc không nhận được đơn nào thì gỡ, không để lại một ngày trống.
        var created: Set<UUID> = []
        let before = Set(model.batches.map(\.id))
        // Bản tải trùng: chỉ giữ bản tải sau cùng đọc được; bản trước của cùng đơn bị thay.
        var ready: [URL: ReadFile] = [:]
        var replaced: [URL: URL] = [:]
        for copies in Dictionary(grouping: urls, by: { downloadCopy(of: $0).key }).values where Set(copies).count > 1 {
            let ordered = Set(copies).sorted { downloadCopy(of: $0).copy < downloadCopy(of: $1).copy }
            for url in ordered { ready[url] = await load(url, read) }
            guard let last = ordered.last(where: { (try? ready[$0]?.result.get()) != nil }),
                  let kept = try? ready[last]?.result.get() else { continue }
            for url in ordered where downloadCopy(of: url).copy < downloadCopy(of: last).copy {
                guard let old = try? ready[url]?.result.get(), isRedownload(old.record.form, of: kept.record.form) else { continue }
                replaced[url] = last
            }
        }
        // Bản thay đứng vào chỗ của bản tải trước trong danh sách, để hồ sơ xếp theo thứ tự file người dùng đưa vào.
        let newest = Set(replaced.values)
        var queue: [URL] = []
        for url in urls {
            if let newer = replaced[url] {
                skipped.append("\(url.lastPathComponent) (đã có bản tải sau: \(newer.lastPathComponent))")
                if !queue.contains(newer) { queue.append(newer) }
            } else if !newest.contains(url) || !queue.contains(url) {
                queue.append(url)
            }
        }
        for url in queue {
            let name = url.lastPathComponent
            let file: ReadFile
            if let loaded = ready[url] { file = loaded } else { file = await load(url, read) }
            do {
                let made = try file.result.get()
                var record = made.record
                settleLocality(&record, memory: memory)
                let target = try await batch(for: file.modified, in: model)
                if !before.contains(target.id) { created.insert(target.id) }
                let current = latest[target.id] ?? target
                if let key = identity(of: record.form),
                   current.cases.contains(where: { $0.form.flatMap { identity(of: $0.form) } == key }) {
                    skipped.append("\(name) (đã có trong lô \(DayGroup.label(for: target.name)))")
                    continue
                }
                let (created, caseID) = try await model.store.addFormCase(batchID: target.id, form: record)
                latest[target.id] = created
                do {
                    if !made.formPages.isEmpty {
                        latest[target.id] = try await model.store.addPages(batchID: target.id, caseID: caseID, kind: .gcn,
                                                                         images: made.formPages).0
                    }
                    if !made.cardPages.isEmpty {
                        latest[target.id] = try await model.store.addPages(batchID: target.id, caseID: caseID, kind: .gt,
                                                                         images: made.cardPages).0
                    }
                } catch {
                    // Không để lại hồ sơ thiếu trang của một file nhập dở.
                    if let cleaned = try? await model.store.deleteCase(batchID: target.id, caseID: caseID) {
                        latest[target.id] = cleaned
                    }
                    throw error
                }
                imported.append((target.id, caseID))
                if let locality = record.locality, LandForm.tidy(locality.communeCode).isEmpty, !locality.title.isEmpty {
                    uncoded.insert(locality.title)
                }
            } catch {
                skipped.append("\(name) (\(reason(error)))")
            }
        }
        for batch in latest.values { adopt(batch, in: model) }
        for id in created where model.batches.first(where: { $0.id == id })?.cases.isEmpty == true {
            guard (try? await model.store.deleteBatch(id)) != nil else { continue }
            model.batches.removeAll { $0.id == id }
        }

        if let first = imported.first { select(batchID: first.batchID, caseID: first.caseID, in: model) }
        var message = imported.isEmpty ? "Chưa nhập được đơn nào." : "Đã nhập \(imported.count) đơn."
        if !skipped.isEmpty { message += " Bỏ qua \(skipped.count) file: \(listed(skipped))." }
        if !imported.isEmpty, let place = uncoded.sorted().first {
            message += " \(place) chưa có mã xã: bấm bút cạnh ô Địa bàn để khai."
        }
        model.say(message, tone: skipped.isEmpty && uncoded.isEmpty ? .done : .info)
    }
}
