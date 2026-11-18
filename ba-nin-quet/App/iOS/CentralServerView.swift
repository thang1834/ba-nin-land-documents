import SmartDocCore
import SwiftUI

/// Cài đặt › Máy chủ Bá Nin: ghép bằng mã QR của trang Tiếp nhận hồ sơ trên máy tính (hay dán liên kết / mã), chọn địa bàn,
/// lấy bản đồ của máy chủ, đăng xuất.
struct CentralServerView: View {
    @ObservedObject private var server = CentralServer.shared
    @ObservedObject private var fetch = MapServerFetch.shared
    @State private var link = ""
    @State private var scanning = false
    @State private var scanned = false
    @State private var error: String?

    var body: some View {
        Form {
            if let account = server.account {
                Section {
                    if !account.name.isEmpty { LabeledContent("Họ tên", value: account.name) }
                    LabeledContent("Gmail", value: account.email)
                    LabeledContent("Máy chủ", value: account.server.host ?? account.server.absoluteString)
                }
                Section {
                    if server.areas.isEmpty {
                        LabeledContent("Địa bàn", value: account.area?.commune ?? "Chưa được cấp địa bàn nào")
                    } else {
                        Picker("Địa bàn", selection: Binding(get: { account.area }, set: { if let area = $0 { server.choose(area) } })) {
                            if account.area == nil { Text("Chọn địa bàn").tag(CentralServer.Area?.none) }
                            ForEach(server.areas) { area in
                                Text(area.province.isEmpty ? area.commune : "\(area.commune), \(area.province)")
                                    .tag(CentralServer.Area?.some(area))
                            }
                        }
                    }
                } footer: {
                    Text("Khu Bản đồ lấy các tờ của địa bàn này từ máy chủ (tờ 2 cấp như trang Bản đồ trên máy tính, kèm tên chủ đã ghép), "
                         + "tự lấy lại tờ đổi khi mở khu Bản đồ.")
                }
                Section {
                    Button {
                        fetch.fetchNow()
                    } label: {
                        HStack {
                            Label("Lấy bản đồ từ máy chủ", systemImage: "arrow.down.circle")
                            if let progress = fetch.progress {
                                Spacer()
                                Text(progress.total > 0 ? "\(progress.done)/\(progress.total) tờ" : "Đang hỏi…")
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    .disabled(account.area == nil || fetch.progress != nil)
                }
                Section {
                    Button("Đăng xuất", role: .destructive) {
                        Task { await server.signOut() }
                    }
                }
            } else {
                Section {
                    if PairScanner.isSupported {
                        Button {
                            scanned = false
                            scanning = true
                        } label: {
                            Label("Quét mã ghép", systemImage: "qrcode.viewfinder")
                        }
                        .disabled(server.busy)
                    }
                    TextField("Hoặc dán liên kết / mã ghép", text: $link, axis: .vertical)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Đăng nhập") { signIn(link) }
                        .disabled(link.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || server.busy)
                } header: {
                    Text("Ghép với máy chủ")
                } footer: {
                    Text("Trên máy tính mở trang Tiếp nhận hồ sơ (bản web hay app Bá Nin), bấm Ghép điện thoại rồi quét mã QR "
                         + "trong 10 phút. iPhone vào bằng tài khoản của người đang dùng máy tính.")
                }
                if server.busy {
                    Section { ProgressView("Đang đăng nhập…") }
                }
            }
            if let error {
                Section {
                    Label(error, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
                }
            }
        }
        .navigationTitle("Máy chủ Bá Nin")
        .navigationBarTitleDisplayMode(.inline)
        .task { await server.loadAreas() }
        .sheet(isPresented: $scanning) {
            NavigationStack {
                PairScanner { text in
                    // Máy quét báo mỗi lần thấy mã: chỉ lấy lần đầu.
                    guard !scanned else { return }
                    scanned = true
                    scanning = false
                    signIn(text)
                }
                .ignoresSafeArea()
                .navigationTitle("Quét mã ghép")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button("Hủy") { scanning = false } }
                }
            }
        }
    }

    private func signIn(_ text: String) {
        error = nil
        Task {
            if let message = await server.signIn(text) {
                error = message
            } else {
                link = ""
            }
        }
    }
}
