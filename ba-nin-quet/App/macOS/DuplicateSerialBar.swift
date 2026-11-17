import SmartDocCore
import SwiftUI

/// Hồ sơ cùng seri với hồ sơ khác trong lô (`SerialDuplicates`), một hàng dưới ô seri ở đầu hồ sơ: các bản theo giờ chụp,
/// bản nên giữ có dấu tích; bấm bản khác để mở nó. Giữ bản này xóa các bản còn lại (`AppModel.keepDuplicate`), iPhone xóa
/// theo khi đồng bộ. Đọc nhầm seri (hai GCN khác nhau) thì sửa seri ở ô trên, hàng này tự hết.
struct DuplicateSerialBar: View {
    let record: CaseRecord
    let batchID: UUID
    let group: [CaseRecord]

    @EnvironmentObject private var model: AppModel
    @State private var confirm = false

    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "vi_VN")
        f.dateFormat = "HH:mm"
        return f
    }()

    var body: some View {
        let keeper = SerialDuplicates.keeper(of: group)?.id
        HStack(spacing: 10) {
            Label("Trùng seri", systemImage: "exclamationmark.circle.fill")
                .foregroundStyle(.orange)
                .fontWeight(.medium)
            ForEach(group) { member in
                HStack(spacing: 3) {
                    if member.id == record.id {
                        Text(describe(member)).fontWeight(.semibold)
                    } else {
                        Button(describe(member)) { model.open(caseID: member.id, in: batchID) }
                            .buttonStyle(.link)
                            .help("Mở bản chụp lúc \(time(member))")
                    }
                    if member.id == keeper {
                        Image(systemName: "checkmark.circle.fill")
                            .foregroundStyle(.green)
                            .help("Bản nên giữ")
                            .accessibilityLabel("Bản nên giữ")
                    }
                }
                .monospacedDigit()
            }
            Spacer(minLength: 8)
            Group {
                if keeper == record.id {
                    Button("Giữ bản này") { confirm = true }.buttonStyle(.borderedProminent)
                } else {
                    Button("Giữ bản này") { confirm = true }
                }
            }
            .disabled(model.updateInProgress || model.isReceiving || model.isExporting)
        }
        .font(.callout)
        .lineLimit(1)
        .confirmationDialog(group.count > 2 ? "Giữ bản \(time(record)), xóa \(group.count - 1) bản còn lại?"
                                            : "Giữ bản \(time(record)), xóa bản còn lại?", isPresented: $confirm) {
            Button("Xóa bản còn lại", role: .destructive) { model.keepDuplicate(record) }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Không hoàn tác được.")
        }
    }

    private func time(_ member: CaseRecord) -> String { Self.clock.string(from: member.createdAt) }

    private func describe(_ member: CaseRecord) -> String {
        time(member) + (member.gtCopiedFrom == nil ? " · GT \(member.gtPages.count)" : " · GT dùng lại")
    }
}
