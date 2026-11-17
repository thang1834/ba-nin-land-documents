import SmartDocCore
import SwiftUI

/// Hồ sơ cùng seri với hồ sơ khác trong lô (`SerialDuplicates`), ngay dưới ô seri: các bản xếp cạnh nhau theo giờ chụp, bản
/// nên giữ có nút Giữ tô đậm. Chạm một bản khác để mở nó; Giữ thì xóa các bản còn lại ở đây và trên Mac
/// (`PhoneModel.keepDuplicate`). Đọc nhầm seri (hai GCN khác nhau) thì sửa seri ở ô trên, khối này tự hết.
struct DuplicateSerialSection: View {
    let batchID: UUID
    let record: CaseRecord
    let group: [CaseRecord]
    let open: (UUID) -> Void

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var sync = PhoneSync.shared
    @ObservedObject private var names = PhoneHolderNames.shared
    @State private var keeping: CaseRecord?

    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "vi_VN")
        f.dateFormat = "HH:mm"
        return f
    }()

    var body: some View {
        let keeper = SerialDuplicates.keeper(of: group)?.id
        Section {
            ForEach(group) { member in
                row(member, suggested: member.id == keeper)
            }
        } header: {
            Label("Trùng seri", systemImage: "exclamationmark.circle.fill")
                .foregroundStyle(.orange)
        }
        .confirmationDialog(keeping.map { "Giữ bản \(time($0))?" } ?? "",
                            isPresented: Binding(get: { keeping != nil }, set: { if !$0 { keeping = nil } }),
                            titleVisibility: .visible, presenting: keeping) { kept in
            Button(group.count > 2 ? "Xóa \(group.count - 1) bản còn lại" : "Xóa bản còn lại", role: .destructive) {
                model.keepDuplicate(batchID: batchID, keep: kept.id)
            }
            Button("Hủy", role: .cancel) {}
        } message: { _ in
            Text(sync.peer.map { "Xóa trên iPhone và \($0.name)." } ?? "Không hoàn tác được.")
        }
    }

    private func time(_ member: CaseRecord) -> String { Self.clock.string(from: member.createdAt) }

    private func row(_ member: CaseRecord, suggested: Bool) -> some View {
        HStack(spacing: 12) {
            if member.id == record.id {
                summary(member)
            } else {
                Button { open(member.id) } label: {
                    HStack(spacing: 12) {
                        summary(member)
                        Image(systemName: "chevron.right")
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(.tertiary)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityHint("Mở hồ sơ")
            }
            Group {
                if suggested {
                    Button("Giữ") { keeping = member }.buttonStyle(.borderedProminent)
                } else {
                    Button("Giữ") { keeping = member }.buttonStyle(.bordered)
                }
            }
            .buttonBorderShape(.capsule)
            .accessibilityLabel("Giữ bản \(time(member))")
        }
    }

    private func summary(_ member: CaseRecord) -> some View {
        HStack(spacing: 12) {
            CaseRowThumbnail(batchID: batchID, record: member)
            VStack(alignment: .leading, spacing: 2) {
                Text(time(member))
                    .font(.body.weight(member.id == record.id ? .semibold : .regular))
                    .monospacedDigit()
                Text(member.gtCopiedFrom == nil ? "GCN \(member.gcnPages.count) · GT \(member.gtPages.count)"
                     : "GCN \(member.gcnPages.count) · GT dùng lại")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
                if let holder = holderName(member) {
                    Text(holder)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 0)
        }
    }
}
