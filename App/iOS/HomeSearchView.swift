import SwiftUI

/// Màn tìm mở từ ô tìm ở đầu Trang chủ: tìm hồ sơ trong mọi lô quét theo seri, tên file hay tên người trên giấy tờ
/// (`SearchResultsView`, cùng kết quả với ô tìm của danh sách lô). Bàn phím mở sẵn.
struct HomeSearchView: View {
    @State private var query = ""
    @FocusState private var focused: Bool

    private var searching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        Group {
            if searching {
                SearchResultsView(query: query)
            } else {
                Color(.systemGroupedBackground)
                    .ignoresSafeArea()
            }
        }
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Seri hoặc tên người")
        .autocorrectionDisabled()
        .searchFocused($focused)
        .navigationTitle("Tìm hồ sơ")
        .navigationBarTitleDisplayMode(.inline)
        .tabBarClearance()
        .task {
            // Chờ màn đẩy vào xong rồi mới mở bàn phím, không thì ô tìm không nhận.
            try? await Task.sleep(for: .milliseconds(350))
            focused = true
        }
    }
}
