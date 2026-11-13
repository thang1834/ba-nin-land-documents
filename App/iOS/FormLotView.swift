import SmartDocCore
import SwiftUI

/// Các đơn của một lô, như màn một lô của khu Quét: nút tròn ở góc chụp căn cước rồi mở đơn mới vào đúng lô này (nút camera
/// giữa thanh dưới luôn vào lô hôm nay), xuất ZIP, tải lên Drive, đổi tên lô, sắp xếp, chọn nhiều đơn để xóa hay chuyển
/// sang lô khác. Đơn cần sửa trước khi xuất có dấu cam.
struct FormLotView: View {
    let batchID: UUID
    @ObservedObject var export: FormLotExport

    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @AppStorage("formListOrder") private var order: FormOrder = .newest

    /// Đơn chờ xác nhận xóa: một đơn (vuốt, giữ lâu) hay các đơn đã chọn.
    @State private var deleting: Set<UUID> = []
    @State private var selecting = false
    @State private var selection: Set<UUID> = []
    @State private var renaming = false
    @State private var newName = ""
    /// Đơn chờ chuyển sang một lô mới (đang hỏi tên lô).
    @State private var movingToNewLot: Set<UUID> = []
    @State private var newLotName = ""

    var body: some View {
        Group {
            if let lot = phone.batch(batchID) {
                content(lot)
            } else {
                Color.clear
            }
        }
        .navigationTitle(title)
    }

    private var title: String {
        guard selecting else { return phone.batch(batchID)?.name ?? "" }
        return selection.isEmpty ? "Chọn đơn" : "Đã chọn \(selection.count)"
    }

    private func content(_ lot: Batch) -> some View {
        let review = phone.exportCheck(lot).casesToReview
        return List(selection: $selection) {
            ForEach(order.sorted(lot.cases)) { record in
                row(record, needsReview: review.contains(record.id))
            }
        }
        .listStyle(.insetGrouped)
        .debugScroll()
        .debugTour("formselect") { _ in
            startSelecting()
            selection = Set(lot.cases.prefix(2).map(\.id))
        }
        .environment(\.editMode, .constant(selecting ? .active : .inactive))
        .overlay {
            if lot.cases.isEmpty {
                ContentUnavailableView("Lô chưa có đơn", systemImage: "doc.text",
                                       description: Text("Chụp căn cước bằng nút tròn ở góc để làm đơn đầu tiên."))
            }
        }
        .safeAreaInset(edge: .bottom, alignment: .trailing) {
            if !selecting {
                LotCameraButton(symbol: "person.text.rectangle.fill", label: "Chụp căn cước, mở đơn mới vào lô này") {
                    model.create(camera: true, in: batchID)
                }
                .disabled(model.creating || phone.desk != nil)
            }
        }
        .tabBarClearance()
        .navigationBarBackButtonHidden(selecting)
        .toolbar {
            if selecting {
                selectionToolbar(lot)
            } else {
                ToolbarItemGroup(placement: .topBarTrailing) {
                    exportButton(lot)
                    DriveUploadButton(batch: lot) { export.start(batchID, goal: .upload) }
                    moreMenu(lot)
                }
            }
        }
        // Đơn đã chọn bị xóa hay chuyển đi ở nơi khác thì bỏ khỏi vùng chọn; lô hết đơn thì thôi chọn.
        .onChange(of: lot.cases.map(\.id)) { _, ids in
            selection.formIntersection(ids)
            if ids.isEmpty { selecting = false }
        }
        .confirmationDialog(deleteTitle(lot), isPresented: Binding(get: { !deleting.isEmpty }, set: { if !$0 { deleting = [] } }),
                            titleVisibility: .visible) {
            Button(deleting.count > 1 ? "Xóa \(deleting.count) đơn" : "Xóa đơn", role: .destructive) { delete(deleting) }
        } message: {
            Text(deleting.count > 1 ? "Các đơn, ảnh căn cước và chữ ký sẽ mất hẳn." : "Đơn, ảnh căn cước và chữ ký của đơn sẽ mất hẳn.")
        }
        .alert("Đổi tên lô", isPresented: $renaming) {
            TextField("Tên lô", text: $newName)
            Button("Lưu") {
                // Tên trống thì lõi đặt tên thay, nên giữ tên cũ; tên không đổi thì khỏi ghi lại lô.
                let name = newName.trimmingCharacters(in: .whitespacesAndNewlines)
                if !name.isEmpty, name != lot.name { phone.renameLot(batchID, to: name) }
            }
            .disabled(newName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            Button("Hủy", role: .cancel) {}
        }
        .alert(movingToNewLot.count > 1 ? "Chuyển \(movingToNewLot.count) đơn sang lô mới" : "Chuyển đơn sang lô mới",
               isPresented: Binding(get: { !movingToNewLot.isEmpty }, set: { if !$0 { movingToNewLot = [] } })) {
            TextField("Tên lô", text: $newLotName)
            Button("Chuyển") {
                let ids = movingToNewLot, name = newLotName
                Task {
                    guard let made = await model.createLot(named: name) else { return }
                    await model.move(ids, from: batchID, to: made.id)
                    endSelecting()
                }
            }
            Button("Hủy", role: .cancel) {}
        }
    }

    private func row(_ record: CaseRecord, needsReview: Bool) -> some View {
        let route = FormRoute(batchID: batchID, caseID: record.id)
        return NavigationLink(value: FormNav.form(route)) {
            FormRow(record: record, batchID: batchID, needsReview: needsReview)
        }
        .swipeActions(edge: .trailing) {
            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
            Button { deleting = [record.id] } label: { Label("Xóa", systemImage: "trash") }
                .tint(.red)
        }
        // Vuốt sang phải để in ngay (In = Lưu), khỏi mở đơn: in liền đơn của nhiều người trong lô.
        .swipeActions(edge: .leading) {
            if record.form?.isBlank == false {
                Button { model.print(route) } label: { Label("In", systemImage: "printer") }
                    .tint(.indigo)
            }
        }
        .contextMenu {
            Button { model.print(route) } label: { Label("In đơn", systemImage: "printer") }
                .disabled(record.form?.isBlank != false || model.printing)
            Button { model.duplicate(route) } label: { Label("Nhân bản đơn", systemImage: "plus.square.on.square") }
                .disabled(!model.canDuplicate(record))
            moveMenu([record.id])
            Divider()
            Button(role: .destructive) { deleting = [record.id] } label: { Label("Xóa đơn", systemImage: "trash") }
        }
    }

    // MARK: Thanh công cụ

    @ViewBuilder
    private func exportButton(_ lot: Batch) -> some View {
        if export.isExporting(batchID) {
            ProgressView()
                .accessibilityLabel("Đang xuất lô \(lot.name)")
        } else {
            Button { export.start(batchID) } label: {
                Label("Xuất và chia sẻ", systemImage: "square.and.arrow.up")
            }
            .disabled(lot.cases.isEmpty || export.isBusy)
        }
    }

    private func moreMenu(_ lot: Batch) -> some View {
        Menu {
            Button { model.create(in: batchID) } label: {
                Label("Đơn mới vào lô này", systemImage: "square.and.pencil")
            }
            .disabled(model.creating || phone.desk != nil)
            Button { startSelecting() } label: {
                Label("Chọn đơn", systemImage: "checkmark.circle")
            }
            .disabled(lot.cases.isEmpty)
            Menu {
                Picker("Sắp xếp", selection: $order) {
                    ForEach(FormOrder.allCases, id: \.self) { order in
                        Label(order.title, systemImage: order.icon).tag(order)
                    }
                }
            } label: {
                Label("Sắp xếp", systemImage: "arrow.up.arrow.down")
            }
            Button {
                newName = lot.name
                renaming = true
            } label: {
                Label("Đổi tên lô", systemImage: "pencil")
            }
        } label: {
            Label("Tùy chọn lô", systemImage: "ellipsis.circle")
        }
    }

    /// Menu "Chuyển sang lô": các lô đơn khác (mới nhất trước, kèm số đơn), rồi lô mới đặt tên ngay.
    private func moveMenu(_ ids: Set<UUID>) -> some View {
        Menu {
            Button {
                newLotName = model.suggestedLotName()
                movingToNewLot = ids
            } label: {
                Label("Lô mới…", systemImage: "folder.badge.plus")
            }
            Section {
                ForEach(model.otherLots(than: batchID)) { other in
                    Button {
                        Task {
                            await model.move(ids, from: batchID, to: other.id)
                            endSelecting()
                        }
                    } label: {
                        Text("\(other.name) (\(other.cases.count))")
                    }
                }
            }
        } label: {
            Label(ids.count > 1 ? "Chuyển \(ids.count) đơn sang lô" : "Chuyển sang lô", systemImage: "folder")
        }
        .disabled(ids.isEmpty || isBusy)
    }

    /// Lô đang xuất hay đang tải lên thì giữ nguyên đơn, như lô quét.
    private var isBusy: Bool { export.isExporting(batchID) || drive.uploading == batchID }

    // MARK: Chọn nhiều

    @ToolbarContentBuilder
    private func selectionToolbar(_ lot: Batch) -> some ToolbarContent {
        let ids = selection.intersection(lot.cases.map(\.id))
        let all = !lot.cases.isEmpty && ids.count == lot.cases.count
        ToolbarItem(placement: .topBarLeading) {
            Button {
                selection = all ? [] : Set(lot.cases.map(\.id))
            } label: {
                Label(all ? "Bỏ chọn tất cả" : "Chọn tất cả", systemImage: all ? "checklist.unchecked" : "checklist.checked")
            }
        }
        ToolbarItemGroup(placement: .topBarTrailing) {
            moveMenu(ids)
            Button(role: .destructive) { deleting = ids } label: {
                Label(ids.isEmpty ? "Xóa đơn đã chọn" : "Xóa \(ids.count) đơn", systemImage: "trash")
            }
            .tint(.red)
            .disabled(ids.isEmpty || isBusy)
            Button { endSelecting() } label: {
                Label("Xong", systemImage: "checkmark")
            }
        }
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

    private func deleteTitle(_ lot: Batch) -> String {
        guard deleting.count == 1, let id = deleting.first, let record = lot.cases.first(where: { $0.id == id }) else {
            return "Xóa \(deleting.count) đơn?"
        }
        let name = LandForm.tidy(record.form?.form.fullName ?? "")
        return name.isEmpty ? "Xóa đơn này?" : "Xóa đơn của \(name)?"
    }

    private func delete(_ ids: Set<UUID>) {
        for id in ids { model.delete(FormRoute(batchID: batchID, caseID: id)) }
        selection.subtract(ids)
        if selecting, selection.isEmpty { endSelecting() }
    }
}
