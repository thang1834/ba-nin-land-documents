import SmartDocCore
import SwiftUI

/// Đầu mỗi lô đơn trong khu Đơn: tên lô, nút xuất ZIP để chia sẻ, nút tải lên Drive (`<ngày>/<thôn>_DKDD/<mã>/`).
/// Cả hai qua cùng bước kiểm lô như bản Mac; chữ đang gõ dở được ghi vào lô trước khi kiểm.
struct FormLotHeader: View {
    let lot: Batch

    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @State private var blocked: LotView.ExportBlock?
    @State private var warned: LotView.ExportWarning?
    @State private var shareURL: URL?

    var body: some View {
        HStack(spacing: 18) {
            Text(lot.name).font(.subheadline.weight(.semibold)).foregroundStyle(.secondary)
            Spacer()
            if phone.exporting?.id == lot.id {
                ProgressView().accessibilityLabel("Đang xuất")
            } else {
                Button { start(.export) } label: { Image(systemName: "square.and.arrow.up") }
                    .accessibilityLabel("Xuất và chia sẻ lô \(lot.name)")
                    .disabled(phone.exporting != nil || drive.uploading != nil)
            }
            DriveUploadButton(batch: lot) { start(.upload) }
        }
        .buttonStyle(.borderless)
        .font(.body)
        .textCase(nil)
        .shareSheet(url: $shareURL)
        .alert(blocked?.title ?? "", isPresented: Binding(get: { blocked != nil }, set: { if !$0 { blocked = nil } }),
               presenting: blocked) { block in
            if let caseID = block.caseID {
                Button("Mở đơn cần xử lý") { FormModel.shared.path = [FormRoute(batchID: lot.id, caseID: caseID)] }
            }
            Button("Đóng", role: .cancel) {}
        } message: { block in
            Text(block.message)
        }
        .confirmationDialog(warned.map { $0.goal.question($0.lotName) } ?? "",
                            isPresented: Binding(get: { warned != nil }, set: { if !$0 { warned = nil } }),
                            titleVisibility: .visible, presenting: warned) { warning in
            Button(warning.goal.anyway) { run(warning.goal) }
            Button("Hủy", role: .cancel) {}
        } message: { warning in
            Text(warning.message)
        }
    }

    private func start(_ goal: LotGoal) {
        Task {
            await FormModel.shared.flushAll()
            guard let batch = phone.batch(lot.id) else { return }
            let check = phone.exportCheck(batch)
            guard check.canExport else {
                let caseID = batch.cases.last { check.casesToReview.contains($0.id) }?.id
                blocked = LotView.ExportBlock(title: goal.blockedTitle(batch.name),
                                              message: check.blockers.joined(separator: "\n"), caseID: caseID)
                return
            }
            if check.warnings.isEmpty {
                run(goal)
            } else {
                warned = LotView.ExportWarning(goal: goal, lotName: batch.name, message: check.warnings.joined(separator: "\n"))
            }
        }
    }

    private func run(_ goal: LotGoal) {
        guard let batch = phone.batch(lot.id) else { return }
        switch goal {
        case .export:
            Task { if let zip = await phone.export(batchID: batch.id) { shareURL = zip } }
        case .upload, .uploadElsewhere:
            drive.upload(batch)
        }
    }
}
