import SmartDocCore
import SwiftUI

/// Khu Đơn: các lô đơn (mỗi ngày một lô, hôm nay trên cùng) và đơn của từng lô. "+" mở đơn mới trong lô hôm nay; nút căn
/// cước mở đơn mới và camera luôn, cho người kế tiếp. Nút ở đầu mục của lô xuất lô rồi chia sẻ ZIP. Cài đặt đơn (địa bàn,
/// AI đọc phiếu) nằm ở tab Cài đặt và ở "Khai địa bàn" trong đơn, không lặp ở đây.
struct FormListView: View {
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared
    @Environment(\.scenePhase) private var scenePhase
    @State private var deleting: FormRoute?
    @StateObject private var export = FormLotExport()

    var body: some View {
        NavigationStack(path: $model.path) {
            content
                .safeAreaInset(edge: .bottom, alignment: .trailing) { actions }
                .tabBarClearance()
                .areaTitle("Đơn", subtitle: todaySummary)
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) { FormImportMenu() }
                }
                .navigationDestination(for: FormRoute.self) { route in
                    FormEditorView(route: route)
                }
        }
        // Gắn ngoài ngăn điều hướng: xuất xong khi đã mở một đơn thì bảng chia sẻ vẫn hiện.
        .formLotExport(export)
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { Task { await model.flushAll() } }
        }
    }

    @ViewBuilder private var content: some View {
        let lots = phone.formLots
        if lots.allSatisfy({ $0.cases.isEmpty }) {
            ContentUnavailableView("Chưa có đơn", systemImage: "doc.text",
                                   description: Text("Bấm nút thẻ để chụp căn cước và mở đơn mới."))
        } else {
            List {
                ForEach(lots) { lot in
                    if !lot.cases.isEmpty {
                        Section {
                            ForEach(lot.cases.reversed()) { record in
                                row(record, in: lot)
                            }
                        } header: {
                            HStack(spacing: 14) {
                                Text(lot.name)
                                Spacer()
                                FormLotExportButton(lot: lot, export: export)
                                DriveUploadButton(batch: lot) { export.start(lot.id, goal: .upload) }
                                    .buttonStyle(.borderless)
                            }
                        }
                    }
                }
            }
            .confirmationDialog("Xóa đơn này?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                                titleVisibility: .visible, presenting: deleting) { route in
                Button("Xóa đơn", role: .destructive) { model.delete(route) }
            } message: { _ in
                Text("Đơn, ảnh căn cước và chữ ký của đơn sẽ mất hẳn.")
            }
        }
    }

    private func row(_ record: CaseRecord, in lot: Batch) -> some View {
        let route = FormRoute(batchID: lot.id, caseID: record.id)
        return NavigationLink(value: route) {
            FormRow(record: record)
        }
        .swipeActions(edge: .trailing) {
            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
            Button { deleting = route } label: { Label("Xóa", systemImage: "trash") }
                .tint(.red)
        }
    }

    /// Nút nổi góc dưới như nút camera của khu Quét: nút chính chụp căn cước rồi mở đơn mới (cách làm hằng ngày), nút "+"
    /// nhỏ phía trên mở đơn trống.
    private var actions: some View {
        VStack(spacing: 14) {
            FloatingActionButton(systemImage: "plus", label: "Đơn mới", prominent: false) { model.create() }
                .disabled(model.creating)
            FloatingActionButton(systemImage: "person.text.rectangle", label: "Chụp căn cước, mở đơn mới") {
                model.create(camera: true)
            }
            .disabled(model.creating || phone.desk != nil)
        }
        .padding(.trailing, 20)
        .padding(.bottom, 12)
    }

    /// "Hôm nay · 3 đơn" dưới tiêu đề; hôm nay chưa có đơn thì không có dòng này.
    private var todaySummary: String? {
        let today = Naming.batchName(for: Date())
        guard let count = phone.formLots.first(where: { $0.name == today })?.cases.count, count > 0 else { return nil }
        return "Hôm nay · \(count) đơn"
    }
}

/// Một dòng đơn: mã hồ sơ trên (chưa có mã thì họ tên), họ tên đủ chữ và thôn dưới.
struct FormRow: View {
    let record: CaseRecord

    var body: some View {
        let form = record.form
        let name = LandForm.tidy(form?.form.fullName ?? "")
        let code = form?.code
        let hamlet = form?.tidyHamlet ?? ""
        let detail = [code != nil ? name : "", hamlet].filter { !$0.isEmpty }.joined(separator: " · ")
        VStack(alignment: .leading, spacing: 2) {
            if let code {
                Text(code).font(.body.monospacedDigit())
            } else {
                Text(name.isEmpty ? "Đơn chưa có tên" : name)
                    .foregroundStyle(name.isEmpty ? .secondary : .primary)
            }
            if !detail.isEmpty {
                Text(detail).font(.subheadline).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
    }
}
