import PhotosUI
import SmartDocCore
import SwiftUI

/// Mở một hồ sơ từ màn hình lô.
struct LotCaseRoute: Hashable {
    let batchID: UUID
    let caseID: UUID
}

/// Hồ sơ trong một lô, mới chụp trên cùng (`shown`). Khi màn đang mở, nút chụp giữa thanh dưới thêm hồ sơ vào đúng lô này;
/// nhập từ Ảnh hay Tệp, đổi tên lô,
/// xuất rồi chia sẻ ZIP, tải lên Google Drive, chọn nhiều hồ sơ để xóa một lần.
struct LotView: View {
    let batchID: UUID

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared
    @Environment(\.dismiss) private var dismiss

    @State private var deletingCase: CaseRecord?
    @State private var renaming = false
    @State private var newName = ""
    @State private var blocked: ExportBlock?
    @State private var warned: ExportWarning?
    @State private var shareURL: URL?
    @State private var openCase: LotCaseRoute?
    /// Hồ sơ vừa mở bằng "cần xem lại", để bấm lần sau sang hồ sơ kế tiếp.
    @State private var lastReview: UUID?
    @State private var pickingPhotos = false
    @State private var photoItems: [PhotosPickerItem] = []
    @State private var pickingFiles = false
    /// Đang chọn nhiều hồ sơ (để xóa cùng lúc): danh sách ở chế độ sửa, thanh trên đổi sang nút của vùng chọn.
    @State private var selecting = false
    @State private var selection: Set<UUID> = []
    @State private var confirmDeleteSelection = false
    @ObservedObject private var printer = CasePrinter.shared
    /// Hồ sơ đang dựng PDF để chia sẻ.
    @State private var sharing: UUID?

    var body: some View {
        Group {
            if let batch = model.batch(batchID) {
                lot(batch)
            } else {
                Color.clear
            }
        }
        .navigationTitle(model.batch(batchID)?.name ?? "")
        // Nút chụp giữa thanh dưới chụp vào lô này khi màn đang mở.
        .onAppear { QuickActions.shared.lotShown(batchID, in: .scan) }
        .onDisappear { QuickActions.shared.lotHidden(batchID, in: .scan) }
        // Như màn lô đơn: tên lô cạnh nút quay lại; `areaTitle` (`.inlineLarge`) chỉ cho màn gốc, có nút quay lại thì UIKit có
        // lúc đổi thành chữ lớn một hàng riêng dưới thanh. Đang chọn thì nút quay lại ẩn, chữ lớn cùng hàng nút.
        .toolbarTitleDisplayMode(selecting ? .inlineLarge : .inline)
        .debugTour("lotselect") { _ in
            startSelecting()
            // Hai hồ sơ đầu màn hình, tức hai hồ sơ mới nhất.
            selection = Set(model.batch(batchID).map { Self.shown($0).prefix(2).map(\.id) } ?? [])
        }
        // `LotCaseRoute` mở ở màn gốc của khu Quét (`LotListView`), dùng chung với kết quả tìm.
        .navigationDestination(item: $openCase) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        .onChange(of: model.batch(batchID) == nil) { _, gone in
            if gone { dismiss() }
        }
    }

    /// "12 hồ sơ · 48 trang" ở đầu danh sách: thanh trên đã chật nút, dòng tóm tắt dưới tên lô bị cắt.
    private var summary: String? {
        guard let batch = model.batch(batchID), !batch.cases.isEmpty else { return nil }
        let pages = batch.cases.reduce(0) { $0 + $1.gcnPages.count + $1.gtPages.count }
        return "\(batch.cases.count) hồ sơ · \(pages) trang"
    }

    /// Hồ sơ cần xử lý theo thứ tự hiện (mới trên cùng); hồ sơ còn chờ đọc seri chưa cần mở.
    private func reviewCases(_ batch: Batch, _ check: ExportCheck) -> [UUID] {
        Self.shown(batch).map(\.id).filter { check.casesToReview.contains($0) && !model.readingCases.contains($0) }
    }

    /// Bấm "2 cần xem lại": mở hồ sơ cần xử lý kế tiếp sau hồ sơ vừa mở từ đây, hết thì vòng lại đầu. Hồ sơ đã sửa xong thì
    /// ra khỏi danh sách nên bấm lại là tới hồ sơ còn lại.
    private func openNextReview(_ cases: [UUID]) {
        guard !cases.isEmpty else { return }
        let next = lastReview.flatMap { last in cases.firstIndex(of: last).map { cases[($0 + 1) % cases.count] } } ?? cases[0]
        lastReview = next
        openCase = LotCaseRoute(batchID: batchID, caseID: next)
    }

    /// Thứ tự hiện: mới chụp trên cùng, như ngày trên Mac. Lõi vẫn lưu theo thứ tự chụp (xuất, đồng bộ, in cả lô dùng thứ
    /// tự đó), nên chỉ đảo khi hiện; hồ sơ chuyển từ lô khác vào cuối lô nên cũng lên đầu.
    private static func shown(_ batch: Batch) -> [CaseRecord] { Array(batch.cases.reversed()) }

    private func lot(_ batch: Batch) -> some View {
        let check = model.exportCheck(batch)
        return ScrollViewReader { proxy in
            List(selection: $selection) {
                Section {
                    // Đang nhập ảnh hay tệp: vòng quay ở đầu, đúng chỗ hồ sơ mới sắp hiện.
                    if model.importing > 0 {
                        ProgressView()
                            .frame(maxWidth: .infinity)
                            .accessibilityLabel("Đang nhập ảnh")
                    }
                    ForEach(Self.shown(batch)) { record in
                        NavigationLink(value: LotCaseRoute(batchID: batchID, caseID: record.id)) {
                            LotCaseRow(batchID: batchID, record: record,
                                       reading: model.readingCases.contains(record.id),
                                       needsReview: check.casesToReview.contains(record.id))
                        }
                        .swipeActions(edge: .trailing) {
                            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
                            Button { deletingCase = record } label: { Label("Xóa", systemImage: "trash") }
                                .tint(.red)
                        }
                        // Vuốt sang phải để in hồ sơ (GCN rồi GT), khỏi mở hồ sơ.
                        .swipeActions(edge: .leading) {
                            if hasPages(record) {
                                Button { printCase(record) } label: { Label("In", systemImage: "printer") }
                                    .tint(.indigo)
                            }
                        }
                        // Giữ lâu: in, chia sẻ PDF, xóa hồ sơ.
                        .contextMenu {
                            Button { printCase(record) } label: { Label("In hồ sơ", systemImage: "printer") }
                                .disabled(!hasPages(record) || printer.isBusy)
                            Button { share(record) } label: { Label("Chia sẻ PDF", systemImage: "square.and.arrow.up") }
                                .disabled(!hasPages(record) || sharing != nil)
                            Divider()
                            Button(role: .destructive) { deletingCase = record } label: { Label("Xóa hồ sơ", systemImage: "trash") }
                        }
                    }
                } header: {
                    let review = reviewCases(batch, check)
                    LotSummaryHeader(text: summary, review: review.isEmpty ? nil : "\(review.count) cần xem lại") {
                        openNextReview(review)
                    }
                }
            }
            .listStyle(.insetGrouped)
            .syncRefreshable()
            .debugScroll()
            .environment(\.editMode, .constant(selecting ? .active : .inactive))
            // Hồ sơ mới lưu ở cuối lô nhưng hiện trên cùng: chụp hay nhập xong mà đang cuộn ở dưới thì cuộn lên để thấy ngay.
            .onChange(of: batch.cases.count) { old, new in
                guard new > old, old > 0, let newest = batch.cases.last?.id else { return }
                withAnimation { proxy.scrollTo(newest, anchor: .top) }
            }
        }
        .overlay {
            if batch.cases.isEmpty {
                ContentUnavailableView("Lô chưa có hồ sơ", systemImage: "doc.viewfinder")
            }
        }
        .navigationBarBackButtonHidden(selecting)
        .tabBarHidden(selecting)
        .toolbar {
            if selecting {
                selectionToolbar(batch)
            } else {
                ToolbarItemGroup(placement: .topBarTrailing) {
                    exportButton(batch)
                    DriveUploadButton(batch: batch) { start(.upload, batch) }
                    moreMenu(batch)
                }
            }
        }
        // Hồ sơ đã chọn bị xóa ở nơi khác thì bỏ khỏi vùng chọn; lô hết hồ sơ thì thôi chọn.
        .onChange(of: batch.cases.map(\.id)) { _, ids in
            selection.formIntersection(ids)
            if ids.isEmpty { selecting = false }
        }
        .confirmationDialog(deleteSelectionTitle(batch), isPresented: $confirmDeleteSelection, titleVisibility: .visible) {
            let ids = selected(in: batch)
            Button(ids.count == 1 ? "Xóa hồ sơ" : "Xóa \(ids.count) hồ sơ", role: .destructive) {
                model.deleteCases(batchID: batchID, caseIDs: ids)
                endSelecting()
            }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text(deleteSelectionMessage(batch))
        }
        .shareSheet(url: $shareURL)
        .confirmationDialog(deletingCase.map { "Xóa hồ sơ \($0.displayName)?" } ?? "",
                            isPresented: Binding(get: { deletingCase != nil }, set: { if !$0 { deletingCase = nil } }),
                            titleVisibility: .visible, presenting: deletingCase) { record in
            Button("Xóa hồ sơ", role: .destructive) { model.deleteCase(batchID: batchID, caseID: record.id) }
            Button("Hủy", role: .cancel) {}
        } message: { _ in
            Text(PhoneSync.scanDeleteMessage("Không hoàn tác được.", created: [batch.createdAt]))
        }
        .alert(blocked?.title ?? "", isPresented: Binding(get: { blocked != nil }, set: { if !$0 { blocked = nil } }),
               presenting: blocked) { block in
            if let caseID = block.caseID {
                Button("Mở hồ sơ cần xử lý") { openCase = LotCaseRoute(batchID: batchID, caseID: caseID) }
            }
            Button("Đóng", role: .cancel) {}
        } message: { block in
            Text(block.message)
        }
        .confirmationDialog(warned.map { $0.goal.question($0.lotName) } ?? "",
                            isPresented: Binding(get: { warned != nil }, set: { if !$0 { warned = nil } }),
                            titleVisibility: .visible, presenting: warned) { warning in
            Button(warning.goal.anyway) { run(warning.goal, batch) }
            Button("Hủy", role: .cancel) {}
        } message: { warning in
            Text(warning.message)
        }
        .alert("Đổi tên lô", isPresented: $renaming) {
            TextField("Tên lô", text: $newName)
            Button("Lưu") {
                // Tên trống thì lõi đặt tên thay, nên giữ tên cũ; tên không đổi thì khỏi ghi lại lô.
                let name = newName.trimmingCharacters(in: .whitespacesAndNewlines)
                if !name.isEmpty, name != batch.name { model.renameLot(batchID, to: name) }
            }
            .disabled(newName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            Button("Hủy", role: .cancel) {}
        }
        .photosPicker(isPresented: $pickingPhotos, selection: $photoItems, selectionBehavior: .ordered,
                      matching: .images, preferredItemEncoding: .current)
        .onChange(of: photoItems) { _, items in
            guard !items.isEmpty else { return }
            photoItems = []
            importPhotos(items)
        }
        .fileImporter(isPresented: $pickingFiles, allowedContentTypes: [.pdf, .image], allowsMultipleSelection: true) { result in
            switch result {
            case .success(let urls):
                if !urls.isEmpty { model.importFiles(urls, to: .newCase(batchID: batchID)) }
            case .failure(let error):
                model.show(error)
            }
        }
    }

    // MARK: Một hồ sơ

    private func hasPages(_ record: CaseRecord) -> Bool { !record.gcnPages.isEmpty || !record.gtPages.isEmpty }

    private func printCase(_ record: CaseRecord) {
        printer.print([PrintItem(batchID: batchID, caseID: record.id)], scope: .whole)
    }

    /// Một PDF của hồ sơ (GCN rồi GT) để gửi ngay, khỏi xuất cả lô.
    private func share(_ record: CaseRecord) {
        guard sharing == nil else { return }
        sharing = record.id
        Task {
            defer { sharing = nil }
            do {
                let file = try await CaseShare.pdf(batchID: batchID, record: record, model: model)
                SharePresenter.shared.share(file) {
                    try? FileManager.default.removeItem(at: file.deletingLastPathComponent())
                }
            } catch {
                model.show(error)
            }
        }
    }

    // MARK: Thanh công cụ

    @ViewBuilder
    private func exportButton(_ batch: Batch) -> some View {
        if model.exporting?.id == batchID {
            ProgressView()
                .accessibilityLabel("Đang xuất")
        } else {
            Button { start(.export, batch) } label: {
                Label("Xuất và chia sẻ", systemImage: "square.and.arrow.up")
            }
            .disabled(batch.cases.isEmpty || model.exporting != nil || drive.uploading != nil)
        }
    }

    private func moreMenu(_ batch: Batch) -> some View {
        Menu {
            Button {
                newName = batch.name
                renaming = true
            } label: {
                Label("Đổi tên lô", systemImage: "pencil")
            }
            Button { startSelecting() } label: {
                Label("Chọn hồ sơ", systemImage: "checkmark.circle")
            }
            .disabled(batch.cases.isEmpty)
            Section {
                Button { pickingPhotos = true } label: {
                    Label("Thêm từ Ảnh", systemImage: "photo.on.rectangle")
                }
                Button { pickingFiles = true } label: {
                    Label("Thêm từ Tệp", systemImage: "folder")
                }
            }
            LotPrintMenu(batch: batch)
            // Thôn đã nhớ cho lô (hay đọc từ tên lô) mà sai: chọn lại thôn rồi tải luôn.
            if let hamlet = drive.hamlet(for: batch) {
                Button { start(.uploadElsewhere, batch) } label: {
                    Label("Tải lên Drive vào thôn khác (đang là \(hamlet))", systemImage: "arrow.triangle.branch")
                }
                .disabled(batch.cases.isEmpty || drive.uploading != nil || model.exporting != nil)
            }
        } label: {
            Label("Tùy chọn lô", systemImage: "ellipsis.circle")
        }
    }

    // MARK: Chọn nhiều

    private func selectionToolbar(_ batch: Batch) -> SelectionToolbar {
        let ids = selected(in: batch)
        return SelectionToolbar(
            count: ids.count, total: batch.cases.count, noun: "hồ sơ",
            toggleAll: { selection = ids.count == batch.cases.count ? [] : Set(batch.cases.map(\.id)) },
            done: endSelecting,
            delete: { confirmDeleteSelection = true },
            // Lô đang xuất hay đang tải lên thì giữ nguyên hồ sơ, như bản Mac.
            canDelete: model.exporting?.id != batchID && drive.uploading != batchID)
    }

    private func startSelecting() {
        selection = []
        withAnimation { selecting = true }
    }

    private func endSelecting() {
        withAnimation {
            selecting = false
            selection = []
        }
    }

    /// Vùng chọn còn trong lô, theo thứ tự hồ sơ.
    private func selected(in batch: Batch) -> Set<UUID> {
        selection.intersection(batch.cases.map(\.id))
    }

    private func deleteSelectionTitle(_ batch: Batch) -> String {
        let records = batch.cases.filter { selection.contains($0.id) }
        return records.count == 1 ? "Xóa hồ sơ \(records[0].displayName)?" : "Xóa \(records.count) hồ sơ?"
    }

    /// Nói rõ hồ sơ nào sẽ mất, như hộp hỏi của bản Mac: vài tên đầu (theo thứ tự trên màn), còn lại là dấu ba chấm.
    private func deleteSelectionMessage(_ batch: Batch) -> String {
        let names = Self.shown(batch).filter { selection.contains($0.id) }.map(\.displayName)
        let note = PhoneSync.scanDeleteMessage("Không hoàn tác được.", created: [batch.createdAt])
        guard names.count > 1 else { return note }
        return names.prefix(4).joined(separator: ", ") + (names.count > 4 ? "…" : "") + ". " + note
    }

    // MARK: Xuất

    /// Lý do chưa xuất được, kèm hồ sơ để mở sửa (như hộp báo của bản Mac).
    struct ExportBlock {
        let title: String
        let message: String
        let caseID: UUID?
    }

    struct ExportWarning {
        let goal: LotGoal
        let lotName: String
        let message: String
    }

    /// Xuất và tải lên Drive qua cùng một bước kiểm lô: lỗi chặn thì báo kèm hồ sơ cần sửa, cảnh báo thì hỏi lại.
    private func start(_ goal: LotGoal, _ batch: Batch) {
        let check = model.exportCheck(batch)
        guard check.canExport else {
            // Hồ sơ mới nhất cần xử lý, giống bản Mac: thường là cái vừa chụp.
            let caseID = batch.cases.last { check.casesToReview.contains($0.id) }?.id
            blocked = ExportBlock(title: goal.blockedTitle(batch.name),
                                  message: check.blockers.joined(separator: "\n"), caseID: caseID)
            return
        }
        if check.warnings.isEmpty {
            run(goal, batch)
        } else {
            warned = ExportWarning(goal: goal, lotName: batch.name, message: check.warnings.joined(separator: "\n"))
        }
    }

    private func run(_ goal: LotGoal, _ batch: Batch) {
        switch goal {
        case .export: runExport()
        case .upload: drive.upload(batch)
        case .uploadElsewhere: drive.upload(batch, askHamlet: true)
        }
    }

    private func runExport() {
        Task {
            if let zip = await model.export(batchID: batchID) { shareURL = zip }
        }
    }

    // MARK: Nhập

    /// Ảnh chọn trong Ảnh vào một hồ sơ mới, đúng thứ tự đã chọn.
    private func importPhotos(_ items: [PhotosPickerItem]) {
        let target = ScanTarget.newCase(batchID: batchID)
        Task {
            var images: [Data] = []
            var failed = 0
            for item in items {
                if let data = try? await item.loadTransferable(type: Data.self) {
                    images.append(data)
                } else {
                    failed += 1
                }
            }
            if failed > 0 { model.say("Có \(failed) ảnh không lấy được từ Ảnh.", tone: .problem) }
            if !images.isEmpty { model.importImages(images, to: target) }
        }
    }
}

/// Một dòng hồ sơ: ảnh bìa (hay thẻ khi chưa có bìa), tên, số trang mỗi loại, dấu đang đọc hay cần xem lại.
private struct LotCaseRow: View {
    let batchID: UUID
    let record: CaseRecord
    let reading: Bool
    let needsReview: Bool

    @ObservedObject private var names = PhoneHolderNames.shared

    var body: some View {
        let review = needsReview && !reading
        let holder = review ? nil : holderName(record)
        HStack(spacing: 12) {
            CaseRowThumbnail(batchID: batchID, record: record)
            VStack(alignment: .leading, spacing: 2) {
                Text(record.displayName)
                    .font(.body.weight(.medium))
                    .monospacedDigit()
                    .lineLimit(1)
                if review {
                    ReviewNote(text: ReviewReason.scan(record))
                } else if let holder {
                    Text(holder)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                // GT 0 tô cam: hồ sơ còn thiếu căn cước, xuất được nhưng sẽ bị hỏi lại.
                (Text("GCN \(record.gcnPages.count) · ")
                    + Text("GT \(record.gtPages.count)").foregroundStyle(record.gtPages.isEmpty ? .orange : .secondary))
                    .font(review || holder != nil ? .footnote : .subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            if reading {
                ProgressView()
                    .accessibilityLabel("Đang đọc số seri")
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

/// Ảnh bìa của một hồ sơ trong danh sách (thẻ khi chưa có bìa), cùng cỡ ở màn lô và kết quả tìm.
struct CaseRowThumbnail: View {
    let batchID: UUID
    let record: CaseRecord

    @ScaledMetric(relativeTo: .body) private var thumbWidth: CGFloat = 44

    var body: some View {
        let width = min(thumbWidth, 66)
        let height = width * 60 / 44
        return Group {
            if let page = record.gcnPages.first ?? record.gtPages.first {
                ThumbnailView(batchID: batchID, page: page, maxPixel: 200)
            } else {
                Image(systemName: "doc")
                    .foregroundStyle(.tertiary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color(.secondarySystemFill))
            }
        }
        .frame(width: width, height: height)
        .clipShape(RoundedRectangle(cornerRadius: 4, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 4, style: .continuous)
                .strokeBorder(Color(.separator), lineWidth: 0.5)
        }
        .accessibilityHidden(true)
    }
}

/// Việc làm với cả lô sau bước kiểm: xuất ZIP, hay tải lên Drive.
enum LotGoal {
    case export
    case upload
    /// Tải lên Drive nhưng hỏi lại thôn của lô quét.
    case uploadElsewhere

    func question(_ lot: String) -> String {
        self == .export ? "Xuất lô \(lot)?" : "Tải lô \(lot) lên Drive?"
    }

    var anyway: String { self == .export ? "Vẫn xuất" : "Vẫn tải lên" }

    func blockedTitle(_ lot: String) -> String {
        self == .export ? "Chưa xuất được lô \(lot)" : "Chưa tải được lô \(lot) lên Drive"
    }
}

/// PDF của một hồ sơ quét để chia sẻ: trang GCN rồi GT, dựng như bản xuất, vào thư mục tạm riêng của lượt chia sẻ.
enum CaseShare {
    static func pdf(batchID: UUID, record: CaseRecord, model: PhoneModel) async throws -> URL {
        var sources: [PDFComposer.Source] = []
        for kind in DocumentKind.allCases {
            for page in record.pages(kind) {
                let url = await model.pageURL(batchID: batchID, page: page)
                sources.append(.page(url: url, rotation: page.rotation, enhancement: page.enhancement, fit: page.fitsPaper(in: kind)))
            }
        }
        let folder = FileManager.default.temporaryDirectory
            .appendingPathComponent("Chia sẻ", isDirectory: true)
            .appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = folder.appendingPathComponent("\(fileStem(record)).pdf")
        let list = sources
        try await Task.detached(priority: .userInitiated) {
            try PDFComposer.write(list, to: file)
        }.value
        return file
    }

    /// Số seri khi hồ sơ đã có tên, không thì "Hồ sơ <ngày giờ chụp>".
    private static func fileStem(_ record: CaseRecord) -> String {
        if let serial = record.serial, record.serialStatus.isNamed { return serial.description }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "dd.MM.yy HH'h'mm"
        return "Hồ sơ \(formatter.string(from: record.createdAt))"
    }
}
