import SmartDocCore
import SwiftUI

/// Xem lớn các trang cùng loại (GCN hay GT) của một hồ sơ: vuốt ngang lật trang, chụm hay chạm hai lần để phóng, chạm
/// một lần ẩn hiện thanh nút. Đóng như app Ảnh: kéo trang xuống (nền mờ dần lộ lưới trang phía sau) hay chụm nhỏ lại, ngoài
/// nút ×. Trang bị xóa hay chuyển loại thì sang trang bên cạnh; hết trang thì đóng. Sửa trang như bản Mac: xoay, cắt lại,
/// kiểu làm rõ, xem bản gốc (toàn khung, chưa làm rõ) để so. Sắp thứ tự như menu giữ lâu ở màn hồ sơ (dời trang, GT dời
/// cả thẻ); dời xong bản xem vẫn đứng ở trang vừa dời.
///
/// Nơi mở đặt `viewing` trong `PageViewer.presenting` (không hiệu ứng trượt lên): bản xem tự hiện mờ dần, nền trong suốt
/// để lúc kéo xuống thấy màn phía sau; nền đen nằm trong từng trang (`PageZoomView`).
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
    /// Đang kéo trang xuống (hay chụm nhỏ) để đóng: ẩn thanh nút như app Ảnh.
    @State private var dragging = false
    /// Đã hiện hẳn: mở thì mờ dần vào, đóng bằng nút thì mờ dần ra rồi mới đóng.
    @State private var appeared = false
    @State private var deleting: PageRecord?
    @State private var closing = false
    @State private var cropping: PageRecord?
    /// Xem bản gốc thay cho trang: giữ khi lật sang trang khác, như công tắc của bản Mac.
    @State private var showsOriginal = false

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

    /// Mở bản xem không có hiệu ứng trượt lên của màn phủ: bản xem tự mờ dần vào.
    static func presenting(_ change: () -> Void) {
        var transaction = Transaction()
        transaction.disablesAnimations = true
        withTransaction(transaction, change)
    }

    /// Tên loại giấy như ở lưới trang: GCN của hồ sơ đơn là "Đơn".
    private func title(_ kind: DocumentKind) -> String {
        kind == .gcn && record?.isForm == true ? "Đơn" : kind.rawValue
    }

    var body: some View {
        let pages = pages
        let barsShown = !chromeHidden && !dragging
        TabView(selection: $selection) {
            ForEach(pages) { page in
                PageViewerPage(batchID: batchID, page: page, showsOriginal: showsOriginal,
                               isCurrent: page.id == selection) {
                    withAnimation(.easeInOut(duration: 0.2)) { chromeHidden.toggle() }
                } onDismissDrag: { active in
                    withAnimation(.easeOut(duration: 0.15)) { dragging = active }
                } onDismiss: {
                    dismissNow()
                }
                .tag(Optional(page.id))
            }
        }
        .tabViewStyle(.page(indexDisplayMode: .never))
        .ignoresSafeArea()
        .overlay(alignment: .top) {
            if barsShown { topBar(count: pages.count) }
        }
        .overlay(alignment: .bottom) {
            if barsShown { bottomBar }
        }
        // Lỗi khi sửa trang hiện ngay trên bản xem: dòng báo của app nằm dưới màn phủ này.
        .overlay(alignment: .top) { BannerView().padding(.top, 52) }
        .opacity(appeared ? 1 : 0)
        .presentationBackground(.clear)
        .environment(\.colorScheme, .dark)
        .statusBarHidden(chromeHidden || dragging)
        // VoiceOver: vuốt chữ Z bằng hai ngón để đóng.
        .accessibilityAction(.escape) { close() }
        .fullScreenCover(item: $cropping) { page in
            PageCropEditor(batchID: batchID, caseID: caseID, kind: kind, page: page)
                .environmentObject(model)
        }
        .onAppear {
            withAnimation(.easeOut(duration: 0.2)) { appeared = true }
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
            if let index = ids.firstIndex(where: { $0 == selection }) {
                // Vừa sắp lại thứ tự: vẫn trang ấy, chỉ đổi chỗ.
                lastIndex = index
                return
            }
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
        return "Xóa trang \(index + 1) của \(title(kind))?"
    }

    // MARK: Thanh nút

    private func topBar(count: Int) -> some View {
        ZStack {
            if let index = currentIndex, count > 0 {
                Text("\(title(kind)) \(index + 1)/\(count)")
                    .font(.headline)
                    .monospacedDigit()
                    .accessibilityLabel("\(title(kind)), trang \(index + 1) trên \(count)")
            }
            HStack {
                barButton("Đóng", "xmark") { close() }
                Spacer()
                Button { showsOriginal.toggle() } label: {
                    Image(systemName: showsOriginal ? "eye.fill" : "eye")
                        .font(.title3)
                        .frame(minWidth: 44, minHeight: 44)
                        .background(showsOriginal ? AnyShapeStyle(.white.opacity(0.25)) : AnyShapeStyle(.clear), in: Circle())
                        .contentShape(Rectangle())
                        .dimmedWhenDisabled()
                }
                .accessibilityLabel("Xem bản gốc")
                .accessibilityAddTraits(showsOriginal ? .isSelected : [])
                .disabled(current == nil || closing)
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
            // PDF từ Scan Documents giữ nguyên dữ liệu gốc, không cắt lại được (như bản Mac).
            barButton("Cắt lại", "crop") { cropping = current }
                .disabled(current?.canRecrop != true)
            Spacer()
            enhancementMenu
            Spacer()
            barButton("Chụp lại", "camera") { retake() }
            Spacer()
            barButton("Chuyển sang \(title(other))", "arrow.left.arrow.right") {
                guard let current else { return }
                model.movePage(batchID: batchID, caseID: caseID, from: kind, pageID: current.id)
            }
            if pages.count > 1 {
                Spacer()
                orderMenu
            }
            Spacer()
            barButton("Xóa trang", "trash") { deleting = current }
        }
        .disabled(current == nil || closing)
        .foregroundStyle(.white)
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .background(alignment: .bottom) {
            LinearGradient(colors: [.clear, .black.opacity(0.6)], startPoint: .top, endPoint: .bottom)
                .ignoresSafeArea(edges: .bottom)
        }
        .transition(.opacity)
    }

    private var enhancementMenu: some View {
        let style = PageEnhancementStyle(current?.enhancement)
        return Menu {
            PageEnhancementPicker(kind: kind, enhancement: current?.enhancement) { value in
                guard let current else { return }
                model.setEnhancement(value, batchID: batchID, caseID: caseID, kind: kind, pageIDs: [current.id])
            }
        } label: {
            Image(systemName: "wand.and.stars")
                .font(.title3)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(Rectangle())
                .dimmedWhenDisabled()
        }
        .menuOrder(.fixed)
        .accessibilityLabel("Làm rõ")
        .accessibilityValue(style.title)
    }

    /// Như mục Sắp xếp của menu giữ lâu ở màn hồ sơ: dời trang đang xem lên trước / xuống sau; GT có từ hai thẻ (trang
    /// 1–2, 3–4…) còn dời cả thẻ để hai mặt không tách nhau. Chỉ hiện mục làm được. Bản xem chọn trang theo mã nên dời xong
    /// vẫn đứng ở trang ấy.
    private var orderMenu: some View {
        Menu {
            if let current, let index = currentIndex {
                let count = pages.count
                if index > 0 {
                    Button {
                        model.reorderPage(batchID: batchID, caseID: caseID, kind: kind, pageID: current.id, to: index - 1)
                    } label: {
                        Label("Trang lên trước", systemImage: "arrow.left")
                    }
                }
                if index < count - 1 {
                    Button {
                        model.reorderPage(batchID: batchID, caseID: caseID, kind: kind, pageID: current.id, to: index + 1)
                    } label: {
                        Label("Trang xuống sau", systemImage: "arrow.right")
                    }
                }
                if kind == .gt, let cards = record?.gtCards.count, cards > 1 {
                    let card = index / 2
                    if card > 0 {
                        Button { model.moveCard(batchID: batchID, caseID: caseID, pageID: current.id, forward: true) } label: {
                            Label("Cả thẻ lên trước", systemImage: "arrow.up")
                        }
                    }
                    if card < cards - 1 {
                        Button { model.moveCard(batchID: batchID, caseID: caseID, pageID: current.id, forward: false) } label: {
                            Label("Cả thẻ xuống sau", systemImage: "arrow.down")
                        }
                    }
                }
            }
        } label: {
            Image(systemName: "arrow.up.arrow.down")
                .font(.title3)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(Rectangle())
                .dimmedWhenDisabled()
        }
        .menuOrder(.fixed)
        .accessibilityLabel("Sắp xếp")
    }

    private func barButton(_ title: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.title3)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(Rectangle())
                .dimmedWhenDisabled()
        }
        .accessibilityLabel(title)
    }

    // MARK: Việc

    /// Nút ×, hết trang, chụp lại: mờ dần ra rồi đóng.
    private func close() {
        guard !closing else { return }
        closing = true
        withAnimation(.easeIn(duration: 0.18)) {
            appeared = false
        } completion: {
            dismissNow()
        }
    }

    /// Đóng ngay, không trượt xuống: bản xem đã mờ hẳn, hay trang đã bay khỏi màn hình sau khi kéo xuống.
    private func dismissNow() {
        closing = true
        var transaction = Transaction()
        transaction.disablesAnimations = true
        withTransaction(transaction) { dismiss() }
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
/// xong. Trang vừa xoay hay cắt lại thì giữ ảnh cũ tới khi có ảnh mới, như bản Mac. Chỉ đổi làm rõ thì giữ bản lớn kiểu
/// cũ (kèm vòng chờ nhỏ) thay vì ảnh nhỏ mờ của kiểu mới, để so được hai kiểu ở cùng độ nét.
/// `showsOriginal`: hiện bản gốc (toàn khung, chưa làm rõ) thay cho trang; cùng hình thì giữ chỗ đang phóng để so.
private struct PageViewerPage: View {
    let batchID: UUID
    let page: PageRecord
    var showsOriginal = false
    var isCurrent = true
    let onTap: () -> Void
    let onDismissDrag: (Bool) -> Void
    let onDismiss: () -> Void

    @State private var full: (key: String, shape: String, image: UIImage)?
    @State private var quick: (key: String, image: UIImage)?
    @State private var original: (key: String, image: UIImage)?

    var body: some View {
        let loader = PageImageLoader.shared
        let key = PageImageLoader.key(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
        // Cùng file, cùng chiều xoay: bản lớn đã có chỉ khác kiểu làm rõ.
        let shape = "\(page.file)|\(page.rotation)"
        let sharp = loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
            ?? (full?.key == key ? full?.image : nil)
        let previous = full?.shape == shape ? full?.image : nil
        let small = loader.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.thumbnailPixel)
            ?? (quick?.key == key ? quick?.image : nil)
        let current = sharp ?? (previous == nil ? small : nil)
        let shown = current ?? previous ?? full?.image ?? quick?.image
        let originalKey = PageOriginalImage.key(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
        let source = showsOriginal
            ? PageOriginalImage.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel)
                ?? (original?.key == originalKey ? original?.image : nil)
            : nil
        let image = source ?? shown
        // Ảnh đang hiện chưa phải bản cần hiện (đang dựng bản mới sau khi sửa, hay đang mở bản gốc).
        let waiting = showsOriginal ? source == nil : current == nil
        PageZoomView(image: image, isCurrent: isCurrent, onSingleTap: onTap, onDismissDrag: onDismissDrag,
                     onDismiss: onDismiss)
            .overlay {
                if image == nil {
                    ProgressView().tint(.white)
                } else if waiting {
                    ProgressView()
                        .tint(.white)
                        .padding(10)
                        .background(.black.opacity(0.4), in: Circle())
                        .allowsHitTesting(false)
                }
            }
            .ignoresSafeArea()
            .task(id: showsOriginal ? originalKey : nil) {
                guard showsOriginal,
                      PageOriginalImage.cached(batchID: batchID, page: page, maxPixel: PageImageLoader.fullPixel) == nil,
                      let loaded = await PageOriginalImage.image(batchID: batchID, page: page,
                                                                 maxPixel: PageImageLoader.fullPixel) else { return }
                original = (originalKey, loaded)
            }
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
                full = (key, shape, large)
            }
    }
}
