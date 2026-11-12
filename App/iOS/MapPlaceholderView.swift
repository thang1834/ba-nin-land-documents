import SwiftUI

/// Chỗ của khu Bản đồ trên thanh dưới, tới khi nhánh Bản đồ ghép màn thật vào `RootView`.
struct MapPlaceholderView: View {
    var body: some View {
        NavigationStack {
            ContentUnavailableView("Chưa có bản đồ", systemImage: "map")
                .tabBarClearance()
                .areaTitle(AppTab.map.title)
        }
    }
}
