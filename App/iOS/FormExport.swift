import SmartDocCore
import SwiftUI

/// Xuất một lô đơn rồi mở bảng chia sẻ với ZIP của lô, hay tải lô lên Drive (`LotGoal.upload`) qua cùng bước kiểm. Xuất (`Đơn đăng ký/<lô>.zip` trong Documents, thấy trong app Tệp), như
/// nút Xuất của lô quét (`LotView`) và `exportFormLot` của bản Mac: chữ đang gõ dở vào kho trước khi kiểm; lô chưa xuất
/// được thì nói lý do và mở đơn cần sửa; có điều cần lưu ý (thiếu GT, chưa ký) thì hỏi "Vẫn xuất".
@MainActor
final class FormLotExport: ObservableObject {
    /// Lý do chưa xuất được, kèm đơn để mở sửa.
    struct Block {
        let title: String
        let message: String
        let route: FormRoute?
    }

    struct Warning {
        let batchID: UUID
        let goal: LotGoal
        let lotName: String
        let message: String
    }

    @Published var blocked: Block?
    @Published var warned: Warning?
    @Published var shareURL: URL?
    /// Lô vừa bấm xuất, từ lúc ghi nháp tới khi có ZIP hay dừng, để nút thành vòng tiến độ ngay khi bấm.
    @Published private(set) var running: UUID?

    private var phone: PhoneModel { .shared }

    func isExporting(_ batchID: UUID) -> Bool { running == batchID || phone.exporting?.id == batchID }

    /// Mỗi lần xuất một lô, kể cả lô quét ở khu Quét.
    var isBusy: Bool { running != nil || phone.exporting != nil || PhoneDrive.shared.uploading != nil }

    func start(_ batchID: UUID, goal: LotGoal = .export) {
        guard !isBusy else { return }
        running = batchID
        Task {
            await FormModel.shared.flushAll()
            guard let lot = phone.batch(batchID) else {
                running = nil
                return
            }
            let check = phone.exportCheck(lot)
            if !check.canExport {
                running = nil
                // Đơn mới nhất cần sửa, như bản Mac: thường là đơn vừa làm, nằm trên cùng danh sách.
                let caseID = lot.cases.last { check.casesToReview.contains($0.id) }?.id
                blocked = Block(title: goal.blockedTitle(lot.name), message: check.blockers.joined(separator: "\n"),
                                route: caseID.map { FormRoute(batchID: batchID, caseID: $0) })
            } else if !check.warnings.isEmpty {
                running = nil
                warned = Warning(batchID: batchID, goal: goal, lotName: lot.name, message: check.warnings.joined(separator: "\n"))
            } else {
                await run(batchID, goal: goal)
            }
        }
    }

    /// "Vẫn xuất" sau cảnh báo.
    func confirm(_ warning: Warning) {
        guard !isBusy else { return }
        running = warning.batchID
        Task { await run(warning.batchID, goal: warning.goal) }
    }

    private func run(_ batchID: UUID, goal: LotGoal) async {
        defer { running = nil }
        switch goal {
        case .export:
            if let zip = await phone.export(batchID: batchID) { shareURL = zip }
        case .upload, .uploadElsewhere:
            // Lượt tải chạy ở `PhoneDrive`; thanh tiến độ của nó nằm trên thanh tab.
            if let lot = phone.batch(batchID) { PhoneDrive.shared.upload(lot) }
        }
    }

    /// Mở đơn cần sửa, mở khóa sẵn: người dùng mở nó để sửa, khỏi bấm Sửa. Rời đơn mà không đổi gì thì đơn khóa lại.
    /// Đơn một thửa chưa đủ mã mà địa bàn đã có mã xã thì thiếu tờ, thửa: con trỏ vào ô thửa luôn.
    func open(_ route: FormRoute) {
        let forms = FormModel.shared
        guard let form = forms.record(route)?.form else { return }
        if !forms.isEditing(route.caseID) { forms.begin(route.caseID) }
        if form.code == nil, !form.form.template.hasParcelTable, !LandForm.tidy(form.locality?.communeCode ?? "").isEmpty {
            forms.justCreated = (route.caseID, .parcel)
        }
        forms.path = [route]
    }
}

extension View {
    /// Hộp báo lô chưa xuất được, hộp hỏi "Vẫn xuất" và bảng chia sẻ ZIP của `FormLotExport`.
    func formLotExport(_ export: FormLotExport) -> some View {
        modifier(FormLotExportDialogs(export: export))
    }
}

private struct FormLotExportDialogs: ViewModifier {
    @ObservedObject var export: FormLotExport

    func body(content: Content) -> some View {
        content
            .shareSheet(url: $export.shareURL)
            .alert(export.blocked?.title ?? "",
                   isPresented: Binding(get: { export.blocked != nil }, set: { if !$0 { export.blocked = nil } }),
                   presenting: export.blocked) { block in
                if let route = block.route {
                    Button("Mở đơn cần sửa") { export.open(route) }
                }
                Button("Đóng", role: .cancel) {}
            } message: { block in
                Text(block.message)
            }
            .confirmationDialog(export.warned.map { $0.goal.question($0.lotName) } ?? "",
                                isPresented: Binding(get: { export.warned != nil }, set: { if !$0 { export.warned = nil } }),
                                titleVisibility: .visible, presenting: export.warned) { warning in
                Button(warning.goal.anyway) { export.confirm(warning) }
                Button("Hủy", role: .cancel) {}
            } message: { warning in
                Text(warning.message)
            }
    }
}

/// Nút xuất ở đầu mục của một lô đơn. Lô đang xuất thì vòng tiến độ thay chỗ nút.
struct FormLotExportButton: View {
    let lot: Batch
    @ObservedObject var export: FormLotExport
    @ObservedObject private var phone = PhoneModel.shared

    var body: some View {
        Group {
            if export.isExporting(lot.id) {
                ExportRing(progress: phone.exporting?.id == lot.id ? phone.exporting?.progress : nil)
                    .accessibilityLabel("Đang xuất lô \(lot.name)")
            } else {
                Button { export.start(lot.id) } label: {
                    Image(systemName: "square.and.arrow.up")
                        .font(.body)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .trailing)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.borderless)
                .accessibilityLabel("Xuất lô \(lot.name)")
                .disabled(export.isBusy)
            }
        }
        // Đủ rộng để chạm trúng mà không làm cao thêm đầu mục; nút và vòng cùng khung nên đầu mục không nhảy. Sát phải
        // cho thẳng hàng mũi tên của các dòng đơn.
        .frame(width: 44, height: 28, alignment: .trailing)
    }
}

/// Vòng tiến độ nhỏ; chưa có số (đang ghi nháp, đang kiểm) thì quay.
private struct ExportRing: View {
    let progress: Double?

    var body: some View {
        if let progress {
            ZStack {
                Circle().stroke(Color.secondary.opacity(0.25), lineWidth: 2.5)
                Circle()
                    .trim(from: 0, to: max(progress, 0.03))
                    .stroke(Color.accentColor, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .animation(.linear(duration: 0.2), value: progress)
            }
            .frame(width: 17, height: 17)
            .accessibilityElement()
            .accessibilityValue("\(Int((progress * 100).rounded())) phần trăm")
        } else {
            ProgressView()
        }
    }
}
