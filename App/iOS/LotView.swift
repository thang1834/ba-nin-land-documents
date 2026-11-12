import PhotosUI
import SmartDocCore
import SwiftUI

/// Mở một hồ sơ từ màn hình lô.
struct LotCaseRoute: Hashable {
    let batchID: UUID
    let caseID: UUID
}

/// Hồ sơ trong một lô theo thứ tự đã lưu. Chụp thêm hồ sơ, nhập từ Ảnh hay Tệp, đổi tên lô, xuất rồi chia sẻ ZIP,
/// tải lên Google Drive.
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
    @State private var pickingPhotos = false
    @State private var photoItems: [PhotosPickerItem] = []
    @State private var pickingFiles = false

    var body: some View {
        Group {
            if let batch = model.batch(batchID) {
                lot(batch)
            } else {
                Color.clear
            }
        }
        .navigationTitle(model.batch(batchID)?.name ?? "")
        .navigationDestination(for: LotCaseRoute.self) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        .navigationDestination(item: $openCase) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        .onChange(of: model.batch(batchID) == nil) { _, gone in
            if gone { dismiss() }
        }
    }

    private func lot(_ batch: Batch) -> some View {
        let check = model.exportCheck(batch)
        return ScrollViewReader { proxy in
            List {
                ForEach(batch.cases) { record in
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
                }
                if model.importing > 0 {
                    ProgressView()
                        .frame(maxWidth: .infinity)
                        .accessibilityLabel("Đang nhập ảnh")
                }
            }
            .listStyle(.insetGrouped)
            // Hồ sơ mới nằm cuối lô: chụp hay nhập xong thì cuộn tới để thấy ngay.
            .onChange(of: batch.cases.count) { old, new in
                guard new > old, old > 0, let last = batch.cases.last?.id else { return }
                withAnimation { proxy.scrollTo(last, anchor: .bottom) }
            }
        }
        .overlay {
            if batch.cases.isEmpty {
                ContentUnavailableView("Lô chưa có hồ sơ", systemImage: "doc.viewfinder")
            }
        }
        .safeAreaInset(edge: .bottom, alignment: .trailing) {
            LotCameraButton { model.startScanning(batchID: batchID) }
        }
        .tabBarClearance()
        .toolbar {
            ToolbarItemGroup(placement: .topBarTrailing) {
                exportButton(batch)
                DriveUploadButton(batch: batch) { start(.upload, batch) }
                moreMenu(batch)
            }
        }
        .shareSheet(url: $shareURL)
        .confirmationDialog(deletingCase.map { "Xóa hồ sơ \($0.displayName)?" } ?? "",
                            isPresented: Binding(get: { deletingCase != nil }, set: { if !$0 { deletingCase = nil } }),
                            titleVisibility: .visible, presenting: deletingCase) { record in
            Button("Xóa hồ sơ", role: .destructive) { model.deleteCase(batchID: batchID, caseID: record.id) }
            Button("Hủy", role: .cancel) {}
        } message: { _ in
            Text("Không hoàn tác được.")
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

    @ScaledMetric(relativeTo: .body) private var thumbWidth: CGFloat = 44

    var body: some View {
        HStack(spacing: 12) {
            thumbnail
            VStack(alignment: .leading, spacing: 3) {
                Text(record.displayName)
                    .font(.body.weight(.medium))
                    .monospacedDigit()
                    .lineLimit(1)
                Text("GCN \(record.gcnPages.count) · GT \(record.gtPages.count)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            if reading {
                ProgressView()
                    .accessibilityLabel("Đang đọc số seri")
            } else if needsReview {
                Image(systemName: "exclamationmark.circle")
                    .foregroundStyle(.orange)
                    .accessibilityLabel("Cần xem lại")
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }

    private var thumbnail: some View {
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
