import SmartDocCore
import SwiftUI

/// Cài đặt › Google Drive: tài khoản, thư mục gốc. Client ID của Google là chuyện kỹ thuật: có sẵn trong bản dựng
/// (`SD_GOOGLE_CLIENT_ID`) hay đã dán rồi thì nằm trong Nâng cao; chưa có thì là bước đầu tiên, hiện ngay trên đầu.
struct DriveSettingsView: View {
    /// Lô đang chờ khi mở từ nút tải lên: đăng nhập xong thì đi tiếp lô này.
    var pendingLot: PhoneDrive.LockedLot?

    @ObservedObject private var drive = PhoneDrive.shared
    /// Chốt lúc mở màn: dán xong Client ID thì ô vẫn ở yên chỗ, không nhảy vào Nâng cao giữa lúc gõ.
    @State private var needsClient: Bool
    @State private var confirmSignOut = false

    init(pendingLot: PhoneDrive.LockedLot? = nil) {
        self.pendingLot = pendingLot
        _needsClient = State(initialValue: !PhoneDrive.shared.isConfigured)
    }

    var body: some View {
        Form {
            if needsClient { clientSection }
            accountSection
            if drive.isSignedIn { folderSection }
            if !needsClient {
                Section {
                    NavigationLink("Nâng cao") { DriveClientView() }
                }
            }
        }
        .navigationTitle("Google Drive")
        .navigationBarTitleDisplayMode(.inline)
        .confirmationDialog("Đăng xuất \(drive.account ?? "")?", isPresented: $confirmSignOut, titleVisibility: .visible) {
            Button("Đăng xuất", role: .destructive) { drive.signOut() }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Lượt tải đang chạy sẽ dừng. Lần sau tải lên phải đăng nhập lại.")
        }
    }

    private var accountSection: some View {
        Section {
            if drive.isSigningIn {
                HStack {
                    ProgressView()
                    Text("Đang chờ đăng nhập Google…").foregroundStyle(.secondary)
                    Spacer()
                    Button("Hủy") { drive.cancelSignIn() }
                }
            } else if drive.isSignedIn, let account = drive.account {
                HStack {
                    Label(account, systemImage: "person.crop.circle")
                        .lineLimit(1)
                        .truncationMode(.middle)
                    Spacer()
                    Button { confirmSignOut = true } label: {
                        Image(systemName: "rectangle.portrait.and.arrow.right")
                    }
                    .accessibilityLabel("Đăng xuất Google")
                }
            } else {
                Button { drive.signIn(for: pendingLot) } label: {
                    Label("Đăng nhập Google", systemImage: "person.crop.circle.badge.plus")
                }
                .disabled(!drive.isConfigured)
            }
        } footer: {
            if !drive.isSignedIn, drive.isConfigured {
                Text("Cho phép Bá Nin Quét xem và sửa file trên Drive để app thấy thư mục ngày và thôn do đồng nghiệp tạo.")
            }
        }
    }

    private var folderSection: some View {
        Section {
            Button { drive.chooseFolder() } label: {
                HStack {
                    Label(drive.folderName ?? "Chọn thư mục gốc", systemImage: "folder")
                        .foregroundStyle(drive.folderName == nil ? Color.accentColor : .primary)
                    Spacer()
                    Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
                }
            }
            .accessibilityLabel(drive.folderName.map { "Thư mục gốc \($0). Đổi thư mục" } ?? "Chọn thư mục gốc")
            ForEach(drive.otherRecentFolders, id: \.id) { folder in
                Button { drive.use(folder) } label: {
                    Label(folder.name, systemImage: "clock.arrow.circlepath")
                }
                .accessibilityLabel("Dùng lại thư mục \(folder.name)")
            }
        } header: {
            Text("Thư mục gốc")
        } footer: {
            Text("Ví dụ Hồ Sơ Scan. App tự vào thư mục ngày của lô, chưa có thì tạo; hồ sơ quét vào thư mục thôn, đơn vào <thôn>_DKDD. File đã có trên Drive không bị ghi đè.")
        }
    }

    /// Bản dựng chưa có Client ID: phải dán trước khi đăng nhập được.
    private var clientSection: some View {
        Section {
            DriveClientFields()
        } header: {
            Text("Kết nối Google")
        } footer: {
            Text("Dán Client ID của Google (….apps.googleusercontent.com). Client Desktop dùng chung với bản Mac thì dán thêm secret.")
        }
    }
}

/// Cài đặt › Google Drive › Nâng cao: đổi Client ID khi dùng client Google riêng.
private struct DriveClientView: View {
    var body: some View {
        Form {
            Section {
                DriveClientFields()
            } footer: {
                Text("Chỉ đổi khi dùng client Google riêng. Client iOS: chỉ dán Client ID. Client Desktop dùng chung với bản Mac: dán cả Client ID và secret.")
            }
        }
        .navigationTitle("Nâng cao")
        .navigationBarTitleDisplayMode(.inline)
    }
}

/// Hai ô Client ID và secret; gõ tới đâu lưu tới đó.
private struct DriveClientFields: View {
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        TextField("Client ID", text: Binding(get: { drive.clientID }, set: { drive.clientID = $0 }),
                  prompt: Text("Client ID"))
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .font(.footnote.monospaced())
        SecureField("Client secret (chỉ client Desktop)",
                    text: Binding(get: { drive.clientSecret }, set: { drive.clientSecret = $0 }))
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
    }
}

/// Duyệt thư mục trên Drive để chọn thư mục gốc. Không có Google Picker trên iPhone: app đã có quyền xem Drive nên đọc
/// thẳng danh sách thư mục.
struct DriveFolderSheet: View {
    let lot: PhoneDrive.LockedLot?
    let message: String?

    @ObservedObject private var drive = PhoneDrive.shared
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                if let message {
                    Label(message, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
                Section {
                    NavigationLink(value: DriveFolderLevel(id: "root", name: "Drive của tôi")) {
                        Label("Drive của tôi", systemImage: "externaldrive")
                    }
                    NavigationLink(value: DriveFolderLevel(id: nil, name: "Được chia sẻ với tôi")) {
                        Label("Được chia sẻ với tôi", systemImage: "person.2")
                    }
                } footer: {
                    Text("Mở thư mục chứa các thư mục ngày, ví dụ Hồ Sơ Scan, rồi bấm ✓."
                         + (lot.map { " App tải lô \($0.name) ngay sau đó." } ?? ""))
                }
                if !drive.otherRecentFolders.isEmpty {
                    Section("Đã dùng") {
                        ForEach(drive.otherRecentFolders, id: \.id) { folder in
                            DriveChooseRow(name: folder.name, id: folder.id)
                        }
                    }
                }
                Section {
                    PasteButton(payloadType: String.self) { texts in
                        guard let text = texts.first else { return }
                        Task { await DriveChooseRow.choose(PhoneDrive.folderID(fromLink: text)) }
                    }
                    .labelStyle(.titleAndIcon)
                } footer: {
                    Text("Hoặc dán link thư mục đã sao chép từ app Google Drive.")
                }
            }
            .navigationTitle("Thư mục gốc")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: DriveFolderLevel.self) { DriveFolderList(level: $0) }
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Hủy")
                }
            }
        }
    }
}

struct DriveFolderLevel: Hashable {
    /// Nil là danh sách thư mục được chia sẻ; "root" là Drive của tôi (không chọn được làm gốc).
    let id: String?
    let name: String

    var canChoose: Bool { id != nil && id != "root" }
}

/// Thư mục con của một thư mục. Chạm để vào trong; nút ✓ chọn chính thư mục đang xem.
private struct DriveFolderList: View {
    let level: DriveFolderLevel

    @State private var folders: [DriveItem]?
    @State private var problem: String?
    @State private var choosing = false

    var body: some View {
        List {
            if let problem {
                Label(problem, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
            }
            ForEach(folders ?? [], id: \.id) { folder in
                NavigationLink(value: DriveFolderLevel(id: folder.id, name: folder.name)) {
                    Label(folder.name, systemImage: "folder")
                }
            }
        }
        .overlay {
            if folders == nil, problem == nil {
                ProgressView()
            } else if folders?.isEmpty == true {
                ContentUnavailableView("Không có thư mục con", systemImage: "folder")
            }
        }
        .navigationTitle(level.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if level.canChoose {
                ToolbarItem(placement: .confirmationAction) {
                    if choosing {
                        ProgressView()
                    } else {
                        Button { choose() } label: { Image(systemName: "checkmark") }
                            .accessibilityLabel("Chọn thư mục \(level.name)")
                    }
                }
            }
        }
        .task { await load() }
        .refreshable { await load() }
    }

    private func load() async {
        do {
            folders = try await PhoneDrive.shared.folders(in: level.id)
            problem = nil
        } catch {
            problem = error.localizedDescription
        }
    }

    private func choose() {
        guard let id = level.id else { return }
        choosing = true
        Task {
            defer { choosing = false }
            do { try await PhoneDrive.shared.choose(folderID: id) } catch { problem = error.localizedDescription }
        }
    }
}

/// Một thư mục đã dùng: chạm là chọn lại.
private struct DriveChooseRow: View {
    let name: String
    let id: String

    var body: some View {
        Button { Task { await Self.choose(id) } } label: {
            Label(name, systemImage: "clock.arrow.circlepath")
        }
        .accessibilityLabel("Chọn thư mục \(name)")
    }

    static func choose(_ id: String) async {
        do { try await PhoneDrive.shared.choose(folderID: id) } catch { PhoneModel.shared.show(error) }
    }
}

/// Hỏi một lần cho mỗi lô quét: lô thuộc thôn nào. Chọn sẵn thôn vừa dùng, nên thường chỉ cần bấm tải lên.
struct DriveHamletSheet: View {
    let lot: PhoneDrive.LockedLot

    @ObservedObject private var drive = PhoneDrive.shared
    @Environment(\.dismiss) private var dismiss
    @State private var choice = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    if drive.hamletChoices.isEmpty {
                        TextField("Thôn", text: $choice, prompt: Text("Tên thôn, ví dụ An Đức"))
                    } else {
                        Picker("Thôn", selection: $choice) {
                            ForEach(drive.hamletChoices, id: \.self) { Text($0).tag($0) }
                        }
                        .pickerStyle(.inline)
                        .labelsHidden()
                    }
                } footer: {
                    Text("File vào thư mục ngày rồi thư mục thôn này trên Drive. Lần sau lô này tải thẳng.")
                }
            }
            .navigationTitle("Lô \(lot.name) thuộc thôn nào?")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Hủy")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button { drive.chooseHamlet(choice) } label: { Image(systemName: "icloud.and.arrow.up") }
                        .accessibilityLabel("Tải lên")
                        .disabled(LandForm.tidy(choice).isEmpty)
                }
            }
            .onAppear {
                let choices = drive.hamletChoices
                let last = drive.lastHamlet.flatMap { last in choices.first { PhoneDrive.sameHamlet($0, last) } }
                choice = last ?? choices.first ?? ""
            }
        }
        .presentationDetents([.medium, .large])
    }
}
