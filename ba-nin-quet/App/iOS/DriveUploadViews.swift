import SmartDocCore
import SwiftUI

/// Nút tải lô lên Drive, cạnh nút xuất. Lô đã tải đúng bản hiện tại thì hiện dấu đã có trên Drive (vẫn bấm được để
/// tải lại sau khi đổi thư mục); lô đang tải thì hiện vòng tiến độ.
struct DriveUploadButton: View {
    let batch: Batch
    /// Kiểm lô như khi xuất (lỗi chặn, cảnh báo) rồi mới gọi `PhoneDrive.upload`.
    let action: () -> Void

    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var phone = PhoneModel.shared

    var body: some View {
        if drive.uploading == batch.id {
            DriveProgressRing()
        } else {
            Button(action: action) {
                Image(systemName: batch.isUploaded ? "checkmark.icloud" : "icloud.and.arrow.up")
            }
            .accessibilityLabel(batch.isUploaded ? "Đã có trên Drive. Tải lên lại" : "Tải lên Drive")
            .disabled(batch.cases.isEmpty || drive.uploading != nil || drive.isSigningIn || phone.exporting != nil)
        }
    }
}

/// Vòng tiến độ nhỏ trên thanh công cụ.
private struct DriveProgressRing: View {
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        ProgressView(value: drive.fraction)
            .progressViewStyle(.circular)
            .accessibilityLabel("Đang tải lên Drive")
    }
}

extension PhoneDrive {
    /// Tiến độ chung: dựng PDF rồi gửi.
    var fraction: Double {
        switch phase {
        case .rendering(let part): part
        case .sending: progress?.fraction ?? 0
        default: 0
        }
    }

    var phaseText: String {
        switch phase {
        case .rendering: return "Đang dựng PDF…"
        case .sending:
            guard let progress else { return "Đang đối chiếu với Drive…" }
            return "Đang tải \(progress.fileIndex)/\(progress.fileCount)"
        default: return "Đang kiểm tra Drive…"
        }
    }
}

/// Mọi bảng và thanh tiến độ của Drive, gắn một lần ở gốc app: lượt tải chạy tiếp khi đổi khu.
struct DrivePresenter: ViewModifier {
    @ObservedObject private var drive = PhoneDrive.shared

    func body(content: Content) -> some View {
        content
            .sheet(item: $drive.ask, onDismiss: { drive.askDismissed() }) { ask in
                switch ask {
                case .hamlet(let lot):
                    DriveHamletSheet(lot: lot)
                case .folder(let lot, let message):
                    DriveFolderSheet(lot: lot, message: message)
                case .setup(let lot):
                    DriveSetupSheet(lot: lot)
                }
            }
            .sheet(item: $drive.outcome) { outcome in
                DriveResultSheet(outcome: outcome)
            }
    }
}

/// Thanh tiến độ nổi trên thanh tab trong lúc tải: nơi file vào, file thứ mấy, nút dừng.
struct DriveProgressBar: View {
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        if drive.uploading != nil {
            HStack(spacing: 12) {
                Image(systemName: "icloud.and.arrow.up").foregroundStyle(.tint)
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text(drive.phaseText).monospacedDigit()
                        if let place = drive.activePlace {
                            Text(place).foregroundStyle(.secondary).lineLimit(1).truncationMode(.head)
                        }
                    }
                    .font(.footnote)
                    ProgressView(value: drive.fraction)
                }
                Button { drive.cancelUpload() } label: { Image(systemName: "stop.circle.fill").font(.title3) }
                    .foregroundStyle(.secondary)
                    .accessibilityLabel("Dừng tải lên")
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .padding(.horizontal, 16)
            .transition(.move(edge: .bottom).combined(with: .opacity))
            .accessibilityElement(children: .contain)
        }
    }
}

/// Mở từ nút tải lên khi chưa có Client ID: điền xong, đăng nhập rồi app tự đi tiếp lô đã bấm.
private struct DriveSetupSheet: View {
    let lot: PhoneDrive.LockedLot?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            DriveSettingsView(pendingLot: lot)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button { dismiss() } label: { Image(systemName: "checkmark") }
                            .accessibilityLabel("Xong")
                    }
                }
        }
    }
}

/// Chỉ mở khi còn việc phải xem: trùng tên khác nội dung, lỗi, hay lô đổi trong lúc gửi.
private struct DriveResultSheet: View {
    let outcome: PhoneDrive.Outcome

    @Environment(\.dismiss) private var dismiss

    private var problems: [(String, String)] {
        let report = outcome.report
        return report.names.compactMap { name in
            switch report.outcomes[name] {
            case .conflict: return (name, "Trên Drive có file cùng tên nhưng khác nội dung. Chưa tải.")
            case .failed(let reason): return (name, reason)
            default: return nil
            }
        }
    }

    var body: some View {
        let report = outcome.report
        NavigationStack {
            List {
                Section {
                    Label(report.isComplete ? "Đã có đủ trên Drive" : "Chưa tải xong",
                          systemImage: report.isComplete ? "checkmark.icloud.fill" : "exclamationmark.icloud.fill")
                        .font(.headline)
                        .foregroundStyle(report.isComplete ? Color.green : Color.orange)
                    Text("\(outcome.plan.destination.name)/\(report.folderName)")
                        .foregroundStyle(.secondary)
                    LabeledContent("Tải mới", value: "\(report.uploaded)")
                    LabeledContent("Đã có sẵn", value: "\(report.alreadyThere)")
                    if report.conflicts > 0 { LabeledContent("Trùng tên khác nội dung", value: "\(report.conflicts)") }
                    if report.failed > 0 { LabeledContent("Lỗi", value: "\(report.failed)") }
                    if let stale = outcome.stale {
                        Label(stale.localizedDescription, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                    }
                }
                .monospacedDigit()
                if !problems.isEmpty {
                    Section {
                        ForEach(problems, id: \.0) { item in
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.0).font(.footnote.monospaced())
                                Text(item.1).font(.footnote).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
            }
            .navigationTitle("Tải lên Drive")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                if report.failed > 0 {
                    ToolbarItem(placement: .confirmationAction) {
                        Button { PhoneDrive.shared.retry() } label: { Image(systemName: "arrow.clockwise") }
                            .accessibilityLabel("Thử lại")
                    }
                }
            }
        }
        .presentationDetents([.medium, .large])
    }
}
