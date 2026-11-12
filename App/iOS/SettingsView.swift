import SmartDocCore
import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Toggle("Làm rõ khi chụp", isOn: $model.autoEnhance)
                    Toggle("Tự xếp thẻ vào GT", isOn: $model.autoSort)
                } footer: {
                    Text("Thẻ căn cước tự vào GT, tờ giấy vào GCN theo ảnh vừa chụp.")
                }
                Section {
                    NavigationLink("Đơn đăng ký đất đai") { FormSettingsView() }
                    NavigationLink { DriveSettingsView() } label: {
                        LabeledContent("Google Drive", value: drive.account == nil ? "Chưa đăng nhập" : drive.folderName ?? "Chưa chọn thư mục")
                    }
                }
                Section {
                    LabeledContent("Phiên bản", value: Self.version)
                } footer: {
                    Text("Bản xuất nằm trong app Tệp › Trên iPhone › SmartDoc.")
                }
            }
            .tabBarClearance()
            .navigationTitle("Cài đặt")
        }
    }

    static var version: String {
        let info = Bundle.main.infoDictionary
        let short = info?["CFBundleShortVersionString"] as? String ?? "?"
        let build = info?["CFBundleVersion"] as? String ?? "?"
        return "\(short) (\(build))"
    }
}
