import SmartDocCore
import SwiftUI

/// Xem lớn các trang cùng loại (GCN hay GT) của một hồ sơ: vuốt ngang lật trang, chụm hay chạm hai lần để phóng, chạm
/// một lần ẩn hiện thanh nút. Trang bị xóa hay chuyển loại thì sang trang bên cạnh; hết trang thì đóng.
struct PageViewer: View {
    let batchID: UUID
    let caseID: UUID
    let kind: DocumentKind
    let startPageID: UUID
    /// Chụp lại: nơi mở bản xem đóng nó rồi mới mở camera, vì camera cũng phủ toàn màn hình. Nil thì bản xem tự đóng rồi
    /// mở camera sau khi đóng xong.
    var onRetake: ((PageRecord) -> Void)? = nil

    @EnvironmentObject private var model: PhoneModel
    @Environment(\.dismiss) private var dismiss
    @State private var selection: UUID?
    @State private var lastIndex = 0
    @State private var chromeHidden = false
    @State private var deleting: PageRecord?
    @State private var closing = false

    init(batchID: UUID, caseID: UUID, kind: DocumentKind, startPageID: UUID, onRetake: ((PageRecord) -> Void)? = nil) {
        self.batchID = batchID
        self.caseID = caseID
        self.kind = kind
        self.startPageID = startPageID
        self.onRetake = onRetake
        // Mở thẳng ở trang đã chạm, không lướt qua trang 1.
        _selection = State(initialValue: startPageID)
    }

    private var record: CaseRecord? { model.record(batchID, caseID) }
    private var pages: [PageRecord] { record?.pages(kind) ?? [] }
    private var current: PageRecord? { pages.first { $0.id == selection } }
    private var currentIndex: Int? { pages.firstIndex { $0.id == selection } }
    private var other: DocumentKind { kind == .gcn ? .gt : .gcn }

    var body: some View {
        let pages = pages
        ZStack {
            Color.black.ignoresSafeArea()
            TabView(selection: $selection) {
                ForEach(pages) { page in
                    PageViewerPage(batchID: batchID, page: page) {
                        withAnimation(.easeInOut(duration: 0.2)) { chromeHidden.toggle() }
                    }
                    .tag(Optional(page.id))
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .ignoresSafeArea()
        }
        .overlay(alignment: .top) {
            if !chromeHidden { topBar(count: pages.count) }
        }
        .overlay(alignment: .bottom) {
            if !chromeHidden { bottomBar }
        }
        .environment(\.colorScheme, .dark)
        .statusBarHidden(chromeHidden)
        .onAppear {
            if pages.isEmpty {
                close()
            } else if currentIndex == nil {
                selection = pages.first?.id
            }
            lastIndex = currentIndex ?? 0
        }
        .onChange(of: selection) {
            if let index = currentIndex { lastIndex = index }
        }
        .onChange(of: pages.map(\.id)) { _, ids in
            guard !ids.contains(where: { $0 == selection }) else { return }
            // Trang đang xem vừa bị xóa hay chuyển loại: sang trang đứng ở chỗ đó, hoặc trang cuối.
            if ids.isEmpty {
                close()
            } else {
                selection = ids[min(lastIndex, ids.count - 1)]
            }
        }
        .confirmationDialog(deleteTitle, isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible, presenting: deleting) { page in
            Button("Xóa trang", role: .destructive) {
                model.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id)
            }
            Button("Hủy", role: .cancel) {}
        }
    }

    private var deleteTitle: String {
        guard let deleting, let index = pages.firstIndex(where: { $0.id == deleting.id }) else { return "Xóa trang?" }
        return "Xóa trang \(index + 1) của \(kind.rawValue)?"
    }

    // MARK: Thanh nút

    private func topBar(count: Int) -> some View {
        ZStack {
            if let index = currentIndex, count > 0 {
                Text("\(index + 1)/\(count)")
                    .font(.headline)
                    .monospacedDigit()
                    .accessibilityLabel("Trang \(index + 1) trên \(count)")
            }
            HStack {
                barButton("Đóng", "xmark") { close() }
                Spacer()
            }
        }
        .foregroundStyle(.white)
        .padding(.horizontal, 8)
        .padding(.bottom, 8)
        .background(alignment: .top) {
            LinearGradient(colors: [.black.opacity(0.6), .clear], startPoint: .top, endPoint: .bottom)
                .ignoresSafeArea(edges: .top)
        }
        .transition(.opacity)
    }

    private var bottomBar: some View {
        HStack {
            barButton("Xoay", "rotate.right") {
                guard let current else { return }
                model.rotate(batchID: batchID, caseID: caseID, kind: kind, pageID: current.id)
            }
            Spacer()
            barButton("Chụp lại", "camera") { retake() }
            Spacer()
            barButton("Chuyển sang \(other.rawValue)", "arrow.left.arrow.right") {
                guard let current else { return }
                model.movePage(batchID: batchID, caseID: caseID, from: kind, pageID: current.id)
            }
            Spacer()
            barButton("Xóa trang", "trash") { deleting = current }
        }
        .disabled(current == nil || closing)
        .foregroundStyle(.white)
        .padding(.horizontal, 24)
        .padding(.top, 8)
        .background(alignment: .bottom) {
            LinearGradient(colors: [.clear, .black.opacity(0.6)], startPoint: .top, endPoint: .bottom)
                .ignoresSafeArea(edges: .bottom)
        }
        .transition(.opacity)
    }

    private func barButton(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.title3)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(Rectangle())
        }
        .accessibilityLabel(title)
    }

    // MARK: Việc

    private func close() {
        guard !closing else { return }
        closing = true
        dismiss()
    }

    /// Camera cũng phủ toàn màn hình nên bản xem phải đóng hẳn trước khi mở camera.
    private func retake() {
        guard let page = current, !closing else { return }
        if let onRetake {
            onRetake(page)
            close()
            return
        }
        let model = model, batchID = batchID, caseID = caseID, kind = kind
        close()
        Task { @MainActor in
            try? await Task.sleep(for: .milliseconds(600))
            model.retake(batchID: batchID, caseID: caseID, kind: kind, page: page)
        }
    }
}

/// Một trang trong bản xem lớn: hiện ngay ảnh nhỏ (có sẵn từ lưới, hay dựng trước vì rẻ), rồi thay bằng bản lớn khi dựng
/// xong. Trang vừa xoay thì giữ ảnh cũ tới khi có ảnh mới, như bản Mac.
private struct PageViewerPage: View {
    let batchID: UUID
    let page: PageRecord
    let onTap: () -> Void

    @State private var full: (key: String, image: UIImage)?
    @State private var quick: (key: String, image: UIImage)?

    var body: some View {
        let loader = PageImageLoader.shared
        let key = PageImageLoader.key(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
        let image = loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
            ?? (full?.key == key ? full?.image : nil)
            ?? loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.thumbnailPixel)
            ?? (quick?.key == key ? quick?.image : nil)
            ?? full?.image
            ?? quick?.image
        PageZoomView(image: image, onSingleTap: onTap)
            .overlay {
                if image == nil { ProgressView().tint(.white) }
            }
            .ignoresSafeArea()
            .task(id: key) {
                if loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel) == nil,
                   loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.thumbnailPixel) == nil,
                   let small = await loader.image(batchID: batchID, page: page, maxPixel: PageImageLoader.thumbnailPixel,
                                                  priority: .veryHigh) {
                    quick = (key, small)
                }
                guard !Task.isCancelled,
                      let large = await loader.image(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel,
                                                     priority: .veryHigh) else { return }
                full = (key, large)
            }
    }
}
