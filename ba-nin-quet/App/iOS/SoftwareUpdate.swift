import SmartDocCore
import SwiftUI
import UIKit

/// Cập nhật phần mềm như Cài đặt › Cài đặt chung › Cập nhật phần mềm của iOS: Mac đã ghép giữ bản app iPhone mới nhất
/// (`scripts/update-all.sh` gửi tới, không cài lên máy nào), iPhone hỏi qua đồng bộ; có bản mới thì chỉ báo (số đỏ ở Cài
/// đặt, chấm đỏ trên tab Cài đặt), người dùng bấm Cập nhật ngay khi tiện. App iPhone không tự thay mình được, nên bấm là nhờ
/// Mac cài (như lần cài đầu, qua Wi‑Fi hay cáp); app bị đóng khi cài xong, mở lại là bản mới.
@MainActor
final class PhoneUpdate: ObservableObject {
    static let shared = PhoneUpdate()

    enum Phase: Equatable {
        case idle
        case checking
        case upToDate
        case available(FormSyncAppUpdate)
        /// Đang gửi lời nhờ cài.
        case sending(FormSyncAppUpdate)
        /// Mac đã nhận việc; app sẽ bị đóng khi cài xong.
        case requested(FormSyncAppUpdate, at: Date)
        case failed(String)
    }

    @Published private(set) var phase: Phase = .idle
    /// Bản mới ở lần hỏi gần nhất, cho các dấu đỏ; nil là đang mới nhất hay chưa hỏi được.
    @Published private(set) var available: FormSyncAppUpdate?
    private var lastCheck: Date?

    static var version: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0" }
    static var build: Int { Int(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? 0 }
    static var versionText: String { "\(version) (\(build))" }

    /// Mã máy (UDID) Mac ghi vào app lúc dựng cho máy này (`SD_DEVICE_ID` của `scripts/iphone-install.sh`). Bản dựng từ Xcode
    /// không có: không nhờ Mac cài được.
    static var deviceID: String? {
        guard let id = Bundle.main.object(forInfoDictionaryKey: "SDDeviceID") as? String,
              FormSyncInstallRequest.isDeviceID(id) else { return nil }
        return id
    }

    /// Hỏi ngay qua kết nối của lượt đồng bộ vừa xong, nhiều nhất 10 phút một lần; lỗi thì để lần sau, không báo.
    func checkIfDue(_ transport: FormSyncTransport) async {
        guard lastCheck.map({ Date().timeIntervalSince($0) > 10 * 60 }) ?? true, !busy else { return }
        lastCheck = Date()
        if let update = try? await FormSyncClient.appUpdate(transport: transport) { adopt(update) } else { adopt(nil) }
    }

    /// Hỏi khi mở trang Cập nhật phần mềm hay kéo xuống làm mới.
    func check() async {
        guard !busy else { return }
        guard let peer = PhoneSync.shared.peer else {
            phase = .failed("Ghép iPhone với Mac (Cài đặt › Đồng bộ với Mac) để nhận bản cập nhật.")
            return
        }
        phase = .checking
        do {
            let transport = try await FormSyncConnector.connect(to: peer, deviceName: UIDevice.current.name)
            let update = try await FormSyncClient.appUpdate(transport: transport)
            lastCheck = Date()
            adopt(update)
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    /// Nhờ Mac cài bản đang báo.
    func install() async {
        guard case .available(let update) = phase else { return }
        guard let device = Self.deviceID else {
            phase = .failed("Bản này dựng từ Xcode, không cập nhật qua Mac được.")
            return
        }
        guard let peer = PhoneSync.shared.peer else { return }
        phase = .sending(update)
        do {
            let transport = try await FormSyncConnector.connect(to: peer, deviceName: UIDevice.current.name)
            try await FormSyncClient.requestInstall(FormSyncInstallRequest(device: device, update: update),
                                                    transport: transport)
            phase = .requested(update, at: Date())
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    /// Đang hỏi, đang gửi, hay Mac vừa nhận việc cài (trong 10 phút: app sắp bị đóng, hỏi lại chỉ làm rối).
    private var busy: Bool {
        switch phase {
        case .checking, .sending: true
        case .requested(_, let at): Date().timeIntervalSince(at) < 10 * 60
        default: false
        }
    }

    private func adopt(_ update: FormSyncAppUpdate?) {
        if let update, update.isNewer(than: Self.version, build: Self.build) {
            available = update
            phase = .available(update)
        } else {
            available = nil
            phase = .upToDate
        }
    }
}

/// Số đỏ trên dòng có việc cần làm, như Cài đặt của iOS báo có bản cập nhật.
struct UpdateBadge: View {
    var body: some View {
        Text("1")
            .font(.footnote.weight(.semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 7)
            .padding(.vertical, 2)
            .background(Capsule().fill(.red))
            .accessibilityLabel("Có bản cập nhật")
    }
}

/// Trang Cập nhật phần mềm.
struct SoftwareUpdateView: View {
    @ObservedObject private var update = PhoneUpdate.shared
    var body: some View {
        Form {
            switch update.phase {
            case .idle, .checking:
                Section {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text("Đang kiểm tra bản cập nhật…").foregroundStyle(.secondary)
                    }
                }
            case .upToDate:
                Section {
                    VStack(spacing: 6) {
                        Text("Bá Nin Quét \(PhoneUpdate.version)").font(.headline)
                        Text("Bá Nin Quét đã là bản mới nhất.").foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
                }
            case .available(let new), .sending(let new):
                details(new)
                Section {
                    Button {
                        Task { await update.install() }
                    } label: {
                        HStack {
                            Text("Cập nhật ngay")
                            if case .sending = update.phase { Spacer(); ProgressView() }
                        }
                    }
                    .disabled(update.phase != .available(new))
                }
            case .requested(let new, let at):
                details(new)
                Section {
                    LabeledContent {
                        Text(at.formatted(date: .omitted, time: .shortened)).foregroundStyle(.secondary)
                    } label: {
                        HStack(spacing: 10) {
                            ProgressView()
                            Text("Mac đang cài bản \(new.version)…")
                        }
                    }
                }
            case .failed(let message):
                Section {
                    Label(message, systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                }
            }
            Section {
                LabeledContent("Phiên bản đang dùng", value: PhoneUpdate.versionText)
            }
        }
        .navigationTitle("Cập nhật phần mềm")
        .navigationBarTitleDisplayMode(.inline)
        .refreshable { await recheck() }
        .task { await recheck() }
    }

    /// Đã nhờ Mac cài mà quá 10 phút app chưa bị đóng (cài lỗi) thì hỏi lại được, để bấm lần nữa.
    private func recheck() async {
        await update.check()
    }

    private func details(_ new: FormSyncAppUpdate) -> some View {
        Section {
            VStack(alignment: .leading, spacing: 6) {
                Text("Bá Nin Quét \(new.version)").font(.headline)
                Text("Build \(new.build) · đang dùng \(PhoneUpdate.versionText)").font(.subheadline).foregroundStyle(.secondary)
                if let notes = new.notes {
                    Text(notes).font(.callout).padding(.top, 4)
                }
            }
            .padding(.vertical, 4)
        }
    }
}
