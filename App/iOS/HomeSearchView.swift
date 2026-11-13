import SwiftUI

/// Màn tìm mở từ ô tìm ở đầu Trang chủ: tìm hồ sơ trong mọi lô quét theo seri, tên file hay tên người trên giấy tờ
/// (`SearchResultsView`, cùng kết quả với ô tìm của danh sách lô). Bàn phím mở sẵn. Ô còn trống thì hiện các lần tìm gần
/// đây, chạm là tìm lại.
struct HomeSearchView: View {
    @State private var query = ""
    @FocusState private var focused: Bool
    @AppStorage(RecentSearches.key) private var stored = ""

    private var searching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        Group {
            if searching {
                SearchResultsView(query: query)
            } else {
                recent
            }
        }
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Seri hoặc tên người")
        .autocorrectionDisabled()
        .searchFocused($focused)
        .onSubmit(of: .search) { remember() }
        .debugTour("search") { if let text = $0 { query = text } }
        // Mở một hồ sơ trong kết quả (màn hồ sơ đẩy lên trên) hay quay về: nhớ chữ đang tìm.
        .onDisappear { remember() }
        .navigationTitle("Tìm hồ sơ")
        .navigationBarTitleDisplayMode(.inline)
        .tabBarClearance()
        .task {
            // Chờ màn đẩy vào xong rồi mới mở bàn phím, không thì ô tìm không nhận.
            try? await Task.sleep(for: .milliseconds(350))
            focused = true
        }
    }

    @ViewBuilder private var recent: some View {
        let items = RecentSearches.list(stored)
        if items.isEmpty {
            Color(.systemGroupedBackground)
                .ignoresSafeArea()
        } else {
            List {
                Section {
                    ForEach(items, id: \.self) { item in
                        Button { query = item } label: {
                            Label(item, systemImage: "clock.arrow.circlepath")
                                .foregroundStyle(Color.primary)
                        }
                        .swipeActions {
                            Button { stored = RecentSearches.removing(item, from: stored) } label: {
                                Label("Xóa", systemImage: "trash")
                            }
                            .tint(.red)
                        }
                    }
                } header: {
                    HStack {
                        Text("Tìm gần đây")
                        Spacer()
                        Button("Xóa hết") { stored = "" }
                            .font(.footnote)
                            .textCase(nil)
                    }
                }
            }
            .listStyle(.insetGrouped)
        }
    }

    private func remember() {
        stored = RecentSearches.adding(query, to: stored)
    }
}

/// Các lần tìm gần đây của Trang chủ, mới nhất trước, tối đa 8; lưu một chuỗi nhiều dòng trong UserDefaults.
enum RecentSearches {
    static let key = "home.recentSearches"
    private static let limit = 8

    static func list(_ stored: String) -> [String] {
        stored.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
    }

    static func adding(_ query: String, to stored: String) -> String {
        let clean = query.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard clean.count >= 2 else { return stored }
        let rest = list(stored).filter { $0.caseInsensitiveCompare(clean) != .orderedSame }
        return ([clean] + rest).prefix(limit).joined(separator: "\n")
    }

    static func removing(_ item: String, from stored: String) -> String {
        list(stored).filter { $0 != item }.joined(separator: "\n")
    }
}
