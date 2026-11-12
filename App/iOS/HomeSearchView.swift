import SmartDocCore
import SwiftUI

/// Tìm hồ sơ quét theo số seri hay tên hiện trong danh sách, trong mọi lô quét. Bản tạm của màn tìm kiếm, mở qua
/// `SearchEntry` từ ô tìm ở Trang chủ.
struct HomeSearchView: View {
    @EnvironmentObject private var model: PhoneModel
    @State private var query = ""
    @FocusState private var focused: Bool

    var body: some View {
        let found = results
        List {
            ForEach(found) { item in
                NavigationLink(value: item.route) {
                    RecentCaseRow(batchID: item.batch.id, record: item.record,
                                  reading: model.readingCases.contains(item.record.id), needsReview: false)
                }
            }
        }
        .listStyle(.insetGrouped)
        .overlay {
            if found.isEmpty, !key(query).isEmpty {
                ContentUnavailableView("Không thấy hồ sơ", systemImage: "magnifyingglass")
            }
        }
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Số seri, tên hồ sơ")
        .searchFocused($focused)
        .navigationTitle("Tìm")
        .navigationBarTitleDisplayMode(.inline)
        .tabBarClearance()
        .onAppear { focused = true }
    }

    /// Hồ sơ khớp, mới nhất trước. Bỏ dấu, hoa thường và khoảng trắng: "aa 0123" khớp "AA01234567".
    private var results: [RecentCase] {
        let wanted = key(query)
        guard !wanted.isEmpty else { return [] }
        return model.scanLots
            .flatMap { lot in lot.cases.map { RecentCase(batch: lot, record: $0) } }
            .filter { item in
                let record = item.record
                return [record.displayName, record.serial?.description, record.suggestion?.description]
                    .compactMap { $0 }
                    .contains { key($0).contains(wanted) }
            }
            .sorted { $0.record.createdAt > $1.record.createdAt }
    }

    private func key(_ text: String) -> String {
        text.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: Locale(identifier: "vi_VN"))
            .filter { !$0.isWhitespace }
    }
}
