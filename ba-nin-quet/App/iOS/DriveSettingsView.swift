import SmartDocCore
import SwiftUI

/// Cài đặt › Google Drive, theo kiểu trang tài khoản của iOS. Chưa đăng nhập: biểu tượng, tên, một nút
/// "Đăng nhập bằng Google". Kết nối Google (Client ID) không phải việc của người dùng: iPhone lấy của Bá Nin Quét trên Mac
/// đã ghép ngay lúc bấm nút; chỉ khi chưa ghép mới hiện dòng Ghép với Mac (hay nhập Client ID riêng). Đã đăng nhập:
/// tài khoản ở đầu, thư mục gốc, Nâng cao, Đăng xuất màu đỏ ở cuối.
struct DriveSettingsView: View {
    /// Lô đang chờ khi mở từ nút tải lên: đăng nhập xong thì đi tiếp lô này.
    var pendingLot: PhoneDrive.LockedLot?

    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var sync = PhoneSync.shared
    @ObservedObject private var auto = PhoneDriveAuto.shared
    @State private var confirmSignOut = false

    var body: some View {
        Form {
            if drive.isSignedIn, let account = drive.account {
                accountHeader(account)
                folderSection
                // Cách chạy (lượt nền của iOS, chạy bù khi mở app, lô nào được gửi): docs/quick-start.vi.md.
                Section {
                    Toggle("Tự tải lên khi lô xong", isOn: Binding(get: { drive.autoUpload }, set: { drive.autoUpload = $0 }))
                    Toggle("Tự tải lên sau 18:00", isOn: Binding(get: { auto.isOn }, set: { auto.setOn($0) }))
                        .disabled(!auto.isOn && drive.folderName == nil)
                }
                Section {
                    NavigationLink("Nâng cao") { DriveClientView() }
                }
                Section {
                    // Như bản Android: đăng nhập Gmail khác ngay, Google hỏi chọn tài khoản. Thư mục gốc nhớ theo Gmail.
                    Button { drive.switchAccount() } label: {
                        Text("Đổi Gmail").frame(maxWidth: .infinity)
                    }
                    .disabled(drive.uploading != nil)
                    Button(role: .destructive) { confirmSignOut = true } label: {
                        Text("Đăng xuất").frame(maxWidth: .infinity)
                    }
                }
            } else {
                welcome
                if drive.canSignIn {
                    Section {
                        NavigationLink("Nâng cao") { DriveClientView() }
                    }
                } else {
                    setupSection
                }
            }
        }
        .navigationTitle("Google Drive")
        .navigationBarTitleDisplayMode(.inline)
        .animation(.default, value: drive.isSignedIn)
        .animation(.default, value: drive.isSigningIn)
        .confirmationDialog("Đăng xuất \(drive.account ?? "")?", isPresented: $confirmSignOut, titleVisibility: .visible) {
            Button("Đăng xuất", role: .destructive) { drive.signOut() }
        }
    }

    // MARK: Chưa đăng nhập

    private var welcome: some View {
        Section {
            VStack(spacing: 14) {
                DriveBadge()
                Text("Google Drive").font(.title2.bold())
                signInButton
                    .padding(.top, 6)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 12)
        }
        .listRowBackground(Color.clear)
    }

    @ViewBuilder private var signInButton: some View {
        if drive.isSigningIn {
            VStack(spacing: 10) {
                HStack(spacing: 10) {
                    ProgressView()
                    Text(waitingText).foregroundStyle(.secondary)
                }
                Button("Hủy") { drive.cancelSignIn() }
                    .buttonStyle(.borderless)
            }
            .frame(minHeight: 50)
        } else if drive.canSignIn {
            // Chưa có kết nối Google thì không có nút mờ: hai dòng Ghép với Mac, Nhập Client ID ngay dưới.
            Button { drive.signIn(for: pendingLot) } label: {
                Text("Đăng nhập bằng Google")
                    .font(.headline)
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .buttonBorderShape(.capsule)
            .controlSize(.large)
        }
    }

    private var waitingText: String {
        guard drive.gettingClient else { return "Đang chờ Google…" }
        return "Đang hỏi \(sync.peer?.name ?? "Mac")…"
    }

    /// Chưa có kết nối Google và chưa ghép Mac: hai đường để có.
    private var setupSection: some View {
        Section {
            NavigationLink { PhoneSyncView() } label: {
                Label("Ghép với Mac", systemImage: "laptopcomputer.and.iphone")
            }
            NavigationLink { DriveClientView() } label: {
                Label("Nhập Client ID", systemImage: "key")
            }
        }
    }

    // MARK: Đã đăng nhập

    private func accountHeader(_ account: String) -> some View {
        Section {
            VStack(spacing: 10) {
                Text(account.prefix(1).uppercased())
                    .font(.system(size: 34, weight: .semibold, design: .rounded))
                    .foregroundStyle(.white)
                    .frame(width: 80, height: 80)
                    .background(Color.accentColor.gradient, in: Circle())
                    .accessibilityHidden(true)
                VStack(spacing: 4) {
                    Text(account)
                        .font(.headline)
                        .lineLimit(1)
                        .truncationMode(.middle)
                    Label("Google Drive", systemImage: "checkmark.circle.fill")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .labelStyle(DriveCheckLabel())
                }
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 8)
            .accessibilityElement(children: .combine)
            .accessibilityLabel("Đã đăng nhập Google Drive bằng \(account)")
        }
        .listRowBackground(Color.clear)
    }

    private var folderSection: some View {
        Section("Thư mục gốc") {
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
        }
    }
}

/// Biểu tượng Drive ở đầu trang: cùng biểu tượng, cùng màu với dòng Google Drive trong Cài đặt.
private struct DriveBadge: View {
    var body: some View {
        Image(systemName: "cloud.fill")
            .font(.system(size: 40, weight: .medium))
            .foregroundStyle(.white)
            .frame(width: 80, height: 80)
            .background(Color.teal.gradient, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
            .accessibilityHidden(true)
    }
}

/// Dấu tích xanh trước chữ, chữ vẫn màu phụ.
private struct DriveCheckLabel: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 4) {
            configuration.icon.foregroundStyle(.green)
            configuration.title
        }
    }
}

/// Cài đặt › Google Drive › Nâng cao: kết nối Google đang dùng; nhập Client ID khi dùng client Google riêng.
private struct DriveClientView: View {
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        Form {
            Section {
                LabeledContent("Kết nối Google", value: sourceText)
            }
            Section("Client Google riêng") {
                DriveClientFields()
            }
        }
        .navigationTitle("Nâng cao")
        .navigationBarTitleDisplayMode(.inline)
    }

    private var sourceText: String {
        switch drive.clientSource {
        case .typed: "Client ID nhập tay"
        case .mac(let name): "Của \(name)"
        case .builtIn: "Có sẵn trong app"
        case .none: "Chưa có"
        }
    }
}

/// Hai ô Client ID và secret nhập tay; gõ tới đâu lưu tới đó.
private struct DriveClientFields: View {
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        TextField("Client ID", text: Binding(get: { drive.clientID }, set: { drive.clientID = $0 }),
                  prompt: Text("….apps.googleusercontent.com"))
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .font(.footnote.monospaced())
        SecureField("Client secret",
                    text: Binding(get: { drive.clientSecret }, set: { drive.clientSecret = $0 }))
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
    }
}

/// Duyệt thư mục trên Drive để chọn thư mục gốc. Không có Google Picker trên iPhone: app đã có quyền xem Drive nên đọc
/// thẳng danh sách thư mục.
struct DriveFolderSheet: View {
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
                        TextField("Thôn", text: $choice, prompt: Text("Tên thôn"))
                    } else {
                        Picker("Thôn", selection: $choice) {
                            ForEach(drive.hamletChoices, id: \.self) { Text($0).tag($0) }
                        }
                        .pickerStyle(.inline)
                        .labelsHidden()
                    }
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
