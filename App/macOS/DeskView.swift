import AVFoundation
import AppKit
import SmartDocCore
import SwiftUI

struct DeskPreview: NSViewRepresentable {
    @ObservedObject var camera: DeskCameraController
    /// Zoom và tâm vùng xem quan sát riêng: kéo thanh trượt chỉ vẽ lại preview, không dựng lại cả cửa sổ camera.
    @ObservedObject var framing: DeskFramingState

    /// Preview mang transform zoom nên không dùng autoresizing (frame không xác định khi có transform):
    /// mỗi lần đổi cỡ, đặt lại bounds và tâm; lớp cha che phần phóng tràn ra ngoài.
    final class PreviewView: NSView {
        let preview: AVCaptureVideoPreviewLayer
        /// Khung giấy như CamScanner, con của preview nên zoom và xoay theo hình. Đổi đường đi có hoạt ảnh mặc định của CA cho mượt.
        private let outline = CAShapeLayer()
        private var shown: (live: LiveOutline?, zoom: CGFloat, center: CGPoint, frame: CGSize, delivered: Int)?
        /// Lớp đổi cỡ thì transform zoom (có dời tâm) phải tính lại theo cỡ mới.
        var onLayout: (() -> Void)?
        /// Ghi một lần cách API đặt góc trên trái so với cách tự tính, để đối chiếu từ nhật ký máy thật.
        private static var comparedMapping = false

        init(session: AVCaptureSession) {
            preview = AVCaptureVideoPreviewLayer(session: session)
            super.init(frame: .zero)
            wantsLayer = true
            layer = CALayer()
            layer?.backgroundColor = NSColor.black.cgColor
            layer?.masksToBounds = true
            preview.videoGravity = .resizeAspect
            layer?.addSublayer(preview)
            outline.lineWidth = 3
            outline.lineJoin = .round
            outline.fillColor = nil
            outline.strokeColor = nil
            preview.addSublayer(outline)
        }

        func show(_ live: LiveOutline?, zoom: CGFloat, center: CGPoint, frame: CGSize, delivered: Int) {
            shown = (live, zoom, center, frame, delivered)
            guard let live, frame.width > 0, frame.height > 0 else {
                outline.path = nil
                return
            }
            // Khung giấy đo trong vùng, khung và chiều nào thì vẽ theo đúng chúng; tự canh dời vùng và Lật hình đổi chiều
            // giữa hai khung hình.
            let measured = live.frame.width > 0 && live.frame.height > 0
            let frame = measured ? live.frame : frame
            let delivered = measured ? live.rotation : delivered
            let region = live.region.width > 0 && live.region.height > 0
                ? live.region
                : DeskZoom.region(width: Int(frame.width), height: Int(frame.height), zoom: zoom, center: center)
            let shownAngle = Int((preview.connection?.videoRotationAngle ?? 0).rounded())
            // Tự đặt điểm lên lớp preview (hình vừa khít, căn giữa, lớp gốc dưới trái) thay vì
            // `layerPointConverted(fromCaptureDevicePoint:)`: khung từng lật dọc so với giấy trên máy thật.
            let points = LiveOutline.devicePoints(live.quad, region: region, frame: frame).map {
                LiveOutline.layerPoint($0, frame: frame, delivered: delivered, shown: shownAngle, bounds: preview.bounds, flipped: isFlipped)
            }
            guard points.count == 4 else { return }
            if !Self.comparedMapping, preview.connection != nil, preview.bounds.width > 0, preview.bounds.height > 0 {
                Self.comparedMapping = true
                let api = preview.layerPointConverted(fromCaptureDevicePoint: .zero)
                let mine = LiveOutline.layerPoint(.zero, frame: frame, delivered: delivered, shown: shownAngle, bounds: preview.bounds, flipped: isFlipped)
                ContinuityMenu.note(String(format: "khung giay: goc tren trai theo api (%.0f, %.0f), tu tinh (%.0f, %.0f), lop %.0fx%.0f, preview xoay %d, luong xoay %d, flipped %d",
                                           api.x, api.y, mine.x, mine.y, preview.bounds.width, preview.bounds.height, shownAngle, delivered, isFlipped ? 1 : 0))
            }
            let path = CGMutablePath()
            path.addLines(between: points)
            path.closeSubpath()
            let color: NSColor
            switch live.verdict {
            case .willCrop: color = .systemGreen
            case .keepsWhole: color = .systemOrange
            case .checking: color = .white
            }
            // Nét vẽ nằm dưới transform zoom của preview, bù lại để luôn dày 3 điểm trên màn hình.
            outline.lineWidth = 3 / max(zoom, 1)
            outline.strokeColor = color.cgColor
            outline.fillColor = color.withAlphaComponent(0.12).cgColor
            outline.path = path
        }

        required init?(coder: NSCoder) { fatalError("init(coder:) không dùng") }

        override func setFrameSize(_ newSize: NSSize) {
            super.setFrameSize(newSize)
            place()
        }

        override func layout() {
            super.layout()
            place()
        }

        private func place() {
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            preview.bounds = bounds
            preview.position = CGPoint(x: bounds.midX, y: bounds.midY)
            outline.frame = preview.bounds
            if let shown { show(shown.live, zoom: shown.zoom, center: shown.center, frame: shown.frame, delivered: shown.delivered) }
            CATransaction.commit()
            onLayout?()
        }
    }

    func makeNSView(context: Context) -> PreviewView {
        let view = PreviewView(session: camera.session)
        let camera = camera
        view.onLayout = { camera.previewLayoutChanged() }
        camera.previewLayer = view.preview
        return view
    }

    func updateNSView(_ view: PreviewView, context: Context) {
        view.show(camera.liveOutline, zoom: framing.zoom, center: framing.center, frame: camera.photoSize ?? .zero,
                  delivered: camera.videoRotation)
    }
}

/// Thanh − + và công tắc tự canh giấy. Quan sát riêng `framing` để mỗi nấc zoom chỉ vẽ lại thanh này.
struct ZoomControl: View {
    let camera: DeskCameraController
    @ObservedObject var framing: DeskFramingState
    let busy: Bool

    var body: some View {
        HStack(spacing: 4) {
            Button { camera.zoomOut() } label: { Image(systemName: "minus") }
                .disabled(framing.zoom <= DeskZoom.range.lowerBound || framing.autoFrame)
                .help("Thu nhỏ")
                .accessibilityLabel("Thu nhỏ")
            Slider(value: Binding(get: { framing.zoom }, set: { camera.setZoom($0) }), in: DeskZoom.range)
                .frame(width: 100)
                .disabled(framing.autoFrame)
                .accessibilityLabel("Zoom")
            Button { camera.zoomIn() } label: { Image(systemName: "plus") }
                .disabled(framing.zoom >= DeskZoom.range.upperBound || framing.autoFrame)
                .help("Phóng to")
                .accessibilityLabel("Phóng to")
            Text(zoomText).font(.callout.monospacedDigit()).foregroundStyle(.secondary).frame(width: 40, alignment: .leading)
            // Chỉ biểu tượng như các nút trang: bật thì sáng màu nhấn, rê chuột để xem tên.
            Toggle(isOn: Binding(get: { framing.autoFrame }, set: { camera.setAutoFrame($0) })) {
                Label("Tự canh giấy", systemImage: "doc.viewfinder")
            }
            .toggleStyle(.button)
            .labelStyle(.iconOnly)
            .help("Tự canh giấy: như Center Stage nhưng theo tờ giấy, vùng xem tự phóng và dời theo giấy đang thấy, ảnh chụp giữ đúng vùng đó. Kéo thanh zoom hay pinch trên trackpad là chuyển về zoom tay quanh tâm khung.")
        }
        .disabled(busy)
        .help("Phóng một vùng của khung. Ảnh chụp chỉ giữ vùng đang thấy, nên bóng giá đỡ và vật ngoài rìa không lọt vào. Không thêm điểm ảnh. Pinch trên trackpad cũng được.")
    }

    private var zoomText: String {
        String(format: "%.2g×", Double(framing.zoom)).replacingOccurrences(of: ".", with: ",")
    }
}

/// Bắt phím cách của đúng cửa sổ đang chứa camera. Chặn tại đây để phím không kích hoạt nút đang focus.
/// Camera nằm trong cửa sổ chính, nên chỉ bắt khi cửa sổ đó là key và không ai đang gõ chữ (ô seri, ô tìm).
struct DeskKeyCatcher: NSViewRepresentable {
    let onShoot: () -> Void
    /// Phím Tab: đổi đích chụp GCN ⇄ GT.
    var onToggleKind: () -> Void = {}
    /// Mũi tên trái/phải khi đang xem lớn.
    var onArrow: (Int) -> Void = { _ in }
    var isPreviewOpen: () -> Bool = { false }

    final class Coordinator {
        var monitor: Any?
        deinit { if let monitor { NSEvent.removeMonitor(monitor) } }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        context.coordinator.monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak view] event in
            let window = view?.window
            let active = window != nil && event.window === window && window?.isKeyWindow == true
                && window?.attachedSheet == nil && NSApp.isActive
            let modifiers = event.modifierFlags.intersection([.command, .control, .option, .shift])
            switch ShutterKey.decide(keyCode: event.keyCode, isRepeat: event.isARepeat, hasModifiers: !modifiers.isEmpty,
                                     cameraWindowActive: active, isEnteringText: window?.firstResponder is NSText,
                                     previewOpen: isPreviewOpen()) {
            case .shoot:
                onShoot()
                return nil
            case .toggleKind:
                onToggleKind()
                return nil
            case .previousPage:
                onArrow(-1)
                return nil
            case .nextPage:
                onArrow(1)
                return nil
            case .swallow:
                return nil
            case .pass:
                return event
            }
        }
        return view
    }

    func updateNSView(_ view: NSView, context: Context) {}
}

/// Ô ảnh trong bảng hồ sơ: ảnh bo góc trên nền mờ, số trang ở góc, viền màu nhấn cho trang vừa chụp hay sắp chụp lại (trang mà hàng nút
/// bên dưới tác động), rê chuột hiện dấu phóng to để biết bấm là xem lớn.
struct DeskThumbnail: View {
    @EnvironmentObject private var model: AppModel
    let batchID: UUID
    let page: PageRecord
    let number: Int
    var size: CGFloat = 112
    var isLatest = false
    /// Rê chuột hiện nút × ở góc để xóa ngay trang này.
    var onDelete: (() -> Void)? = nil
    @State private var image: NSImage?
    @State private var hovering = false

    var body: some View {
        ZStack(alignment: .bottomLeading) {
            Group {
                if let image {
                    Image(nsImage: image).resizable().scaledToFit()
                        .rotationEffect(.degrees(Double(page.rotation)))
                        .padding(4)
                } else {
                    Image(systemName: "doc").font(.title2).foregroundStyle(.tertiary)
                }
            }
            .frame(width: size, height: size)
            .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 8))
            Text("\(number)")
                .font(.caption2.weight(.semibold).monospacedDigit())
                .padding(.horizontal, 6)
                .padding(.vertical, 2)
                .background(.regularMaterial, in: Capsule())
                .padding(5)
        }
        .overlay {
            RoundedRectangle(cornerRadius: 8)
                .strokeBorder(isLatest ? Color.accentColor : hovering ? Color.secondary : Color.primary.opacity(0.12),
                              lineWidth: isLatest ? 2 : 1)
        }
        .overlay(alignment: .topTrailing) {
            if hovering, let onDelete {
                Button(action: onDelete) {
                    Image(systemName: "xmark.circle.fill")
                        .font(.title3)
                        .symbolRenderingMode(.palette)
                        .foregroundStyle(.white, .red)
                        .shadow(radius: 1)
                }
                .buttonStyle(.plain)
                .padding(3)
                .help("Xóa trang \(number)")
                .accessibilityLabel("Xóa trang \(number)")
            }
        }
        .onHover { hovering = $0 }
        .task(id: page.file) {
            let url = await model.store.pageURL(batchID: batchID, page: page)
            let loaded = await Task.detached(priority: .utility) { ImageTools.loadImage(url: url, maxEdge: 240) }.value
            image = loaded.map { NSImage(cgImage: $0, size: .zero) }
        }
    }
}

/// Dải thumbnail cuộn ngang tự đưa trang vừa thêm, hay trang sắp chụp lại, vào tầm nhìn; thumbnail mang `.id` là id trang.
/// Đổi thứ tự hay xóa trang thì đứng yên, vì người dùng đang nhìn đúng chỗ vừa thao tác.
private struct DeskStrip<Content: View>: View {
    let ids: [UUID]
    /// Trang sắp chụp lại, nếu nằm trong dải này.
    let retake: UUID?
    let content: Content

    init(ids: [UUID], retake: UUID?, @ViewBuilder content: () -> Content) {
        self.ids = ids
        self.retake = retake
        self.content = content()
    }

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.horizontal) { content }
                .onAppear {
                    if let id = retake ?? ids.last { proxy.scrollTo(id) }
                }
                .onChange(of: ids) { old, new in
                    guard new.contains(where: { !old.contains($0) }), let id = retake ?? new.last else { return }
                    withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(id) }
                }
                .onChange(of: retake) { _, id in
                    guard let id else { return }
                    withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(id) }
                }
        }
    }
}

/// Xem lớn một trang vừa chụp và sửa ngay tại chỗ, như màn hình sau khi chụp của CamScanner: chụp lại, xoay, cắt,
/// làm rõ, đổi thứ tự, xóa. Phủ lên cả cửa sổ như Quick Look: bấm vùng mờ, Esc, phím cách hay Đóng đều đóng.
/// Trang được tra lại từ hồ sơ mỗi lần vẽ nên mọi sửa đổi thấy ngay; trang không còn thì tự đóng.
struct DeskPagePreview: View {
    @EnvironmentObject private var model: AppModel
    let batchID: UUID
    let kind: DocumentKind
    let pageID: UUID
    /// Khung hình (tọa độ cửa sổ camera): bảng nằm gọn trong đó; `.zero` thì chiếm cả cửa sổ.
    var stage: CGRect = .zero
    @State private var image: NSImage?
    @State private var failed = false

    private func dismiss() {
        withAnimation(.easeOut(duration: 0.15)) { model.deskPreview = nil }
    }

    private var record: CaseRecord? { model.deskRecord }
    private var pages: [PageRecord] { record?.pages(kind) ?? [] }
    /// Đợt chụp đang ghi vào lô đơn: ô GCN của nó là tờ đơn.
    private var form: Bool { model.isFormBatch(batchID) }
    private var index: Int? { pages.firstIndex { $0.id == pageID } }
    private var page: PageRecord? { index.map { pages[$0] } }

    var body: some View {
        ZStack {
            // Vùng mờ bắt mọi cú bấm ngoài bảng. Bảng tự nuốt bấm của nó để không đóng nhầm.
            Color.black.opacity(0.55)
                .contentShape(Rectangle())
                .onTapGesture { dismiss() }
            if stage.width > 48, stage.height > 48 {
                let box = stage.insetBy(dx: 12, dy: 12)
                panel
                    .frame(width: box.width, height: box.height)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                    .position(x: box.midX, y: box.midY)
                    .onTapGesture {}
            } else {
                panel
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                    .padding(12)
                    .onTapGesture {}
            }
        }
        .onChange(of: index == nil) { _, gone in
            if gone { dismiss() }
        }
    }

    private var panel: some View {
        VStack(spacing: 12) {
            HStack(spacing: 10) {
                Button { go(-1) } label: { Image(systemName: "chevron.left") }
                    .disabled(index == nil || index == 0)
                    .help("Trang trước")
                    .accessibilityLabel("Trang trước")
                Text("\(kind.title(form: form)) \((index ?? 0) + 1)/\(pages.count)").font(.headline).monospacedDigit()
                Button { go(1) } label: { Image(systemName: "chevron.right") }
                    .disabled(index == nil || index == pages.count - 1)
                    .help("Trang sau")
                    .accessibilityLabel("Trang sau")
                Spacer()
                // Cỡ trang đang lưu, đổi chiều theo độ xoay; ảnh đang xem chỉ là bản thu nhỏ để hiển thị. Trang PDF không có cỡ ảnh.
                if let page, page.canRecrop {
                    let turned = page.rotation % 180 != 0
                    // `verbatim`: chuỗi bản địa hóa chèn dấu tách hàng nghìn vào số (1.920×1.440).
                    Text(verbatim: "\(turned ? page.height : page.width)×\(turned ? page.width : page.height)")
                        .font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                }
                Button { dismiss() } label: { Image(systemName: "xmark.circle.fill").font(.title3) }
                    .buttonStyle(.plain)
                    .foregroundStyle(.secondary)
                    .keyboardShortcut(.cancelAction)
                    .help("Đóng (Esc, phím cách, bấm ra ngoài)")
                    .accessibilityLabel("Đóng")
            }
            Group {
                if let image {
                    Image(nsImage: image).resizable().scaledToFit()
                } else if failed {
                    ContentUnavailableView("Không đọc được ảnh trang này", systemImage: "doc")
                } else {
                    ProgressView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(.quaternary.opacity(0.4))
            // Thanh nút chỉ biểu tượng theo nhóm, cùng kiểu với thanh camera; bật/tắt hiện bằng màu nhấn, tên trong tooltip.
            HStack(spacing: 10) {
                ControlGroup {
                    action("Chụp lại", "arrow.triangle.2.circlepath.camera") { retake() }
                        .disabled(model.desk?.canShoot != true)
                }
                ControlGroup {
                    action("Xoay trái", "rotate.left") { rotate(-90) }
                    action("Xoay phải", "rotate.right") { rotate(90) }
                    action("Cắt lại", "crop") { crop() }
                        .disabled(page?.canRecrop != true)
                }
                ControlGroup {
                    Toggle(isOn: Binding(get: { enhanced }, set: { _ in toggleEnhance() })) { Label("Làm rõ", systemImage: "wand.and.stars") }
                        .help("Làm rõ màu")
                    Toggle(isOn: Binding(get: { white }, set: { _ in toggleWhite() })) { Label("Trắng nền", systemImage: "eraser.line.dashed") }
                        .help("Trắng nền (giấy trắng)")
                }
                ControlGroup {
                    action("Lên trước", "arrow.left") { move(-1) }
                        .disabled(index == nil || index == 0)
                    action("Xuống sau", "arrow.right") { move(1) }
                        .disabled(index == nil || index == pages.count - 1)
                    action("Chuyển sang \(kind == .gcn ? "GT" : DocumentKind.gcn.title(form: form))", "arrow.left.arrow.right") { moveKind() }
                }
                Button(role: .destructive) { delete() } label: { Label("Xóa trang", systemImage: "trash") }
                    .help("Xóa trang")
                Spacer()
            }
            .labelStyle(.iconOnly)
            .controlSize(.large)
            .fixedSize()
        }
        .padding(16)
        // Làm rõ chỉ áp lúc dựng PDF, file trang không đổi: áp lên bản xem (như ảnh xem trước gửi điện thoại) để bật/tắt
        // thấy ngay. Trong lúc tính, ảnh cũ vẫn hiện.
        .task(id: page.map { "\($0.file)|\($0.rotation)|\($0.enhancement?.rawValue ?? "")" }) {
            guard let page else { return }
            let url = await model.store.pageURL(batchID: batchID, page: page)
            let turn = page.rotation
            let formula = page.enhancement
            let loaded = await Task.detached(priority: .userInitiated) { () -> CGImage? in
                guard let raw = ImageTools.loadImage(url: url, maxEdge: 2400),
                      let turned = ImageTools.rotated(raw, degrees: turn) else { return nil }
                return formula.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
            }.value
            image = loaded.map { NSImage(cgImage: $0, size: NSSize(width: $0.width, height: $0.height)) }
            failed = loaded == nil
        }
    }

    private func action(_ title: String, _ symbol: String, run: @escaping () -> Void) -> some View {
        Button(action: run) { Label(title, systemImage: symbol) }.help(title)
    }

    /// Trang xếp nhầm loại: chuyển sang loại kia, bản xem đóng vì trang không còn trong loại này.
    private func moveKind() {
        guard let record, let page else { return }
        model.move(record, inBatch: batchID, kind: kind, pages: [page])
        model.desk?.show(kind == .gcn ? .gt : .gcn)
    }

    private var enhanced: Bool { page?.enhancement != nil }
    private var white: Bool { page?.enhancement == .white1 }

    private func go(_ delta: Int) {
        guard let index, pages.indices.contains(index + delta) else { return }
        model.deskPreview = pages[index + delta].id
    }

    private func move(_ delta: Int) {
        guard let record, let page, let index else { return }
        model.movePage(record, inBatch: batchID, kind: kind, page: page, to: index + delta)
    }

    /// Đóng bản xem để thấy camera; ảnh chụp kế tiếp thay trang này tại chỗ.
    private func retake() {
        guard let page, let index, let desk = model.desk, desk.retake(page, number: index + 1) else { return }
        dismiss()
    }

    /// Trang đang chờ chụp lại mà bị sửa hay xóa thì thôi chụp lại trước: kho từ chối thay một trang đã khác lúc chọn
    /// hay không còn, và ảnh chụp kế tiếp sẽ kẹt ở "chưa lưu được".
    private func keepInsteadOfRetake(_ page: PageRecord) {
        if model.desk?.plan.retake?.pageID == page.id { model.desk?.cancelRetake() }
    }

    private func rotate(_ degrees: Int) {
        guard let record, let page else { return }
        keepInsteadOfRetake(page)
        model.rotate(record, inBatch: batchID, kind: kind, page: page, degrees: degrees)
    }

    private func crop() {
        guard let record, let page else { return }
        keepInsteadOfRetake(page)
        model.deskPreview = nil
        model.deskCrop = CropTarget(batchID: batchID, caseID: record.id, kind: kind, page: page)
    }

    private func toggleEnhance() {
        guard let record, let page else { return }
        keepInsteadOfRetake(page)
        model.setEnhancement(enhanced ? nil : PageEnhancement.standard(for: kind), inBatch: batchID, record: record, kind: kind, pages: [page])
    }

    private func toggleWhite() {
        guard let record, let page else { return }
        keepInsteadOfRetake(page)
        model.setEnhancement(white ? PageEnhancement.standard(for: kind) : .white1, inBatch: batchID, record: record, kind: kind, pages: [page])
    }

    private func delete() {
        guard let record, let page else { return }
        keepInsteadOfRetake(page)
        model.delete(record, inBatch: batchID, kind: kind, page: page)
    }
}

/// Giữ cho harness kiểm thử dựng camera trong cửa sổ riêng. App không còn scene này.
struct DeskWindow: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismissWindow) private var dismissWindow

    var body: some View {
        Group {
            if let session = model.desk {
                DeskView(session: session, camera: model.deskCamera)
            } else {
                ContentUnavailableView("Camera trên bàn đã đóng", systemImage: "camera")
            }
        }
        .frame(minWidth: 960, minHeight: 620)
        .onChange(of: model.desk == nil) { _, closed in
            if closed { dismissWindow(id: "desk") }
        }
    }
}

/// Camera trên bàn ngay trong cột chi tiết của cửa sổ chính. Đủ rộng thì bảng hồ sơ nằm bên phải; cột hẹp
/// (cửa sổ ở bề rộng tối thiểu) thì bảng dồn xuống dưới khung hình, thumbnail xếp hàng ngang.
struct DeskView: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var session: DeskSession
    @ObservedObject var camera: DeskCameraController
    /// Khung hình trong tọa độ cửa sổ camera, để bản xem lớn nằm đúng trong đó dù lớp mờ phủ cả cửa sổ.
    @State private var stageFrame: CGRect = .zero

    /// Bên phải khung hình cần chừng này mới đặt được bảng hồ sơ cạnh preview.
    private static let wideLayout: CGFloat = 820

    private var record: CaseRecord? { model.deskRecord }
    private var pages: [PageRecord] { record?.pages(session.plan.kind) ?? [] }
    private var lotName: String { model.batches.first { $0.id == session.plan.batchID }?.name ?? "" }
    /// Đợt chụp đang ghi vào lô đơn: ô GCN của nó là tờ đơn đã ký, không có bìa hay số seri.
    private var form: Bool { model.isFormBatch(session.plan.batchID) }

    private func title(_ kind: DocumentKind) -> String { kind.title(form: form) }

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 0) {
                VStack(spacing: 0) {
                    cameraBar
                    Divider()
                    stage
                    Divider()
                    controls
                }
                Divider()
                sidePanel.frame(width: 260)
            }
            .frame(minWidth: Self.wideLayout)
            VStack(spacing: 0) {
                cameraBar
                Divider()
                stage
                Divider()
                controls
                Divider()
                compactPanel
            }
        }
        .coordinateSpace(name: "desk")
        // Xem lớn: bảng nằm trong khung hình, lớp mờ phủ cả cửa sổ camera nên bấm bất kỳ đâu ngoài bảng là đóng.
        .overlay {
            if let pageID = model.deskPreview {
                DeskPagePreview(batchID: session.plan.batchID, kind: session.plan.kind, pageID: pageID, stage: stageFrame)
                    .transition(.opacity)
            }
        }
        // Phím cách: đang xem lớn thì đóng bản xem (như Quick Look), không thì chụp.
        .background(DeskKeyCatcher(onShoot: {
            if model.deskPreview != nil {
                withAnimation(.easeOut(duration: 0.15)) { model.deskPreview = nil }
            } else {
                session.shoot()
            }
        }, onToggleKind: {
            // Đang xem lớn thì Tab không đổi đích: bản xem gắn với loại giấy đang chụp, đổi là nó tự đóng.
            if model.deskPreview == nil { session.show(session.plan.kind == .gcn ? .gt : .gcn) }
        }, onArrow: { delta in stepPreview(delta) }, isPreviewOpen: { model.deskPreview != nil }))
        .task {
            guard model.deskUsesCamera, model.desk === session else { return }
            camera.onAvailability = { [weak session] live in
                if live { session?.cameraDidReturn() } else { session?.cameraDidDisappear() }
            }
            // Tự chụp: không khi đang xem lớn, đang chụp/lưu hay còn ảnh chưa lưu. Trả về có chụp thật không, để cổng tự chụp
            // nạp lại khi lần chụp bị từ chối.
            camera.onAutoShoot = { [weak session, weak model] in
                guard let session, model?.deskPreview == nil, session.canShoot else { return false }
                return session.shoot()
            }
            camera.autoShootMinimumMegapixels = BatchValidator.lowMegapixels[session.plan.kind] ?? 0
            session.cameraDidDisappear()
            await camera.start()
        }
        .onDisappear {
            model.deskPreview = nil
            Task { await model.closeDesk(session) }
        }
        .sheet(item: $model.deskCrop) { CropEditor(target: $0) }
        .onChange(of: session.savedCount) { NSSound(named: "Tink")?.play() }
        .onChange(of: session.plan.kind) { _, kind in camera.autoShootMinimumMegapixels = BatchValidator.lowMegapixels[kind] ?? 0 }
        .onChange(of: session.phase) { _, phase in
            if phase == .unsaved { NSSound.beep() }
        }
    }

    /// Mũi tên trái/phải khi đang xem lớn: sang trang kề trong cùng loại giấy.
    private func stepPreview(_ delta: Int) {
        guard let id = model.deskPreview, let index = pages.firstIndex(where: { $0.id == id }), pages.indices.contains(index + delta) else { return }
        model.deskPreview = pages[index + delta].id
    }

    /// Khung preview giữ đúng tỷ lệ ảnh của camera, để vùng thấy khi zoom trùng với vùng sẽ lưu.
    private var stage: some View {
        ZStack {
            DeskPreview(camera: camera, framing: camera.framing)
                .aspectRatio(camera.photoSize.map { $0.width / $0.height } ?? 4 / 3, contentMode: .fit)
            overlay
        }
        .onGeometryChange(for: CGRect.self) { $0.frame(in: .named("desk")) } action: { stageFrame = $0 }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.black)
        // Pinch trên trackpad như Ảnh: tỷ lệ tính từ lúc đặt hai ngón, thả ra là chốt.
        .gesture(MagnifyGesture()
            .onChanged { value in camera.pinch(magnification: value.magnification) }
            .onEnded { _ in camera.endPinch() })
    }

    // MARK: Thanh camera

    /// Menu kéo xuống thay cho pop-up: pop-up mở danh sách đè lên chính ô chọn và đẩy phần đầu (tiêu đề nhóm) lên trên ô,
    /// nên đầu danh sách hay bị che hay cắt; menu mở dưới ô, ô vẫn hiện tên camera đang dùng. Desk View là camera của iPhone
    /// nên đứng cùng mục iPhone, camera của Mac ở mục Mac.
    private var cameraPicker: some View {
        let phones = camera.devices.filter { $0.isIPhone || $0.isDeskView }
        let others = camera.devices.filter { !$0.isIPhone && !$0.isDeskView }
        let current = camera.devices.first { $0.id == camera.selectedID }
        return Menu {
            Picker("Camera", selection: Binding(get: { camera.selectedID ?? "" }, set: { if !$0.isEmpty { camera.select($0) } })) {
                if !phones.isEmpty { Section("iPhone") { ForEach(phones) { Text($0.name).tag($0.id) } } }
                if !others.isEmpty { Section("Mac") { ForEach(others) { Text($0.name).tag($0.id) } } }
            }
            .pickerStyle(.inline)
            .labelsHidden()
        } label: {
            Label(current?.name ?? "Chọn camera", systemImage: current == nil ? "camera" : current?.isDeskView == true ? "iphone.gen3.radiowaves.left.and.right" : current?.isIPhone == true ? "iphone" : "web.camera")
                .lineLimit(1)
                .truncationMode(.middle)
        }
        .frame(minWidth: 160, maxWidth: 300)
        .fixedSize(horizontal: false, vertical: true)
        .disabled(session.isShotInFlight)
        .help("Desk View của iPhone nhìn thẳng từ trên xuống, giấy đặt lệch vẫn cắt được. Chọn camera chính của iPhone khi cần đưa máy sát giấy.")
    }

    private var turnButton: some View {
        Button { camera.turn() } label: { Label("Lật hình", systemImage: "arrow.up.and.down.righttriangle.up.righttriangle.down") }
            .labelStyle(.iconOnly)
            .disabled(session.isShotInFlight)
            .help("Lật hình camera 180° khi iPhone gá ngược. Hình luôn nằm ngang đầy khung như CamScanner; chữ trong trang được tự xoay sau khi chụp.")
    }

    /// Thanh − + như Desk View của macOS, kèm Tự canh giấy. Zoom số: không thêm điểm ảnh, nhưng ảnh chỉ còn đúng vùng đang thấy.
    private var zoomControl: some View {
        ZoomControl(camera: camera, framing: camera.framing, busy: session.isShotInFlight)
    }

    /// Ba chế độ chụp dưới dạng nút biểu tượng gom một nhóm, như hàng nút trang: bật thì sáng màu nhấn, rê chuột để xem tên.
    private var modeToggles: some View {
        ControlGroup {
            cropToggle
            autoShootToggle
            enhanceToggle
            autoSortToggle
        }
        .fixedSize()
    }

    private var autoShootToggle: some View {
        Toggle(isOn: $camera.autoShoot) { Label("Tự chụp", systemImage: "camera.badge.clock") }
            .labelStyle(.iconOnly)
            .disabled(!camera.autoCrop)
            .help(camera.autoCrop ? "Tự chụp khi giấy đứng yên và nét" : "Tự chụp cần bật Cắt theo giấy")
    }

    private var cropToggle: some View {
        Toggle(isOn: $camera.autoCrop) { Label("Cắt theo giấy", systemImage: "crop") }
            .labelStyle(.iconOnly)
            .disabled(session.isShotInFlight)
            .help("Cắt theo giấy")
    }

    private var enhanceToggle: some View {
        Toggle(isOn: $model.autoEnhance) { Label("Tự làm rõ màu", systemImage: "wand.and.stars") }
            .labelStyle(.iconOnly)
            .disabled(session.isShotInFlight)
            .help("Tự làm rõ màu cho ảnh chụp tiếp")
    }

    @ViewBuilder private var sizeText: some View {
        if let size = camera.photoSize {
            // `verbatim`: chuỗi bản địa hóa chèn dấu tách hàng nghìn vào số.
            Text(verbatim: "Ảnh \(Int(size.width))×\(Int(size.height))").font(.callout.monospacedDigit()).foregroundStyle(.secondary)
        }
    }

    private var cameraBar: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 12) {
                cameraPicker
                turnButton
                zoomControl
                modeToggles
                Spacer()
                sizeText
            }
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 12) {
                    cameraPicker
                    turnButton
                    Spacer()
                    sizeText
                }
                HStack(spacing: 12) {
                    zoomControl
                    modeToggles
                    Spacer()
                }
            }
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 12) {
                    cameraPicker
                    turnButton
                    Spacer()
                }
                HStack(spacing: 12) {
                    zoomControl
                    Spacer()
                    sizeText
                }
                HStack(spacing: 12) {
                    modeToggles
                    Spacer()
                }
            }
        }
        .padding(10)
    }

    @ViewBuilder private var overlay: some View {
        if camera.access == .denied {
            ContentUnavailableView {
                Label("Chưa có quyền dùng camera", systemImage: "camera.badge.ellipsis")
            } description: {
                Text("Bật SmartDoc Scanner trong System Settings, mục Camera, rồi mở lại camera.")
            } actions: {
                Button("Mở System Settings") { camera.openPrivacySettings() }
            }
            .background(.black.opacity(0.75))
        } else if camera.selectedID == nil, camera.access == .granted {
            ContentUnavailableView {
                Label(camera.phoneBusy ? "iPhone đang bị app khác dùng" : "Chưa thấy iPhone", systemImage: "iphone.slash")
            } description: {
                Text(camera.phoneBusy
                     ? "Camera iPhone chỉ cho một app trên Mac dùng một lúc. Đóng app đang dùng nó (ví dụ CamScanner, FaceTime) rồi bấm Tìm lại."
                     : "Cắm cáp USB là cách chắc nhất. Không dây cần iPhone khóa màn hình, gần Mac, cùng Apple ID, Wi-Fi và Bluetooth bật trên cả hai máy, và macOS có thể mất tới một phút mới thấy. App khác trên Mac đang dùng camera iPhone (ví dụ CamScanner) thì iPhone cũng không hiện: đóng app đó. App tự tìm lại mỗi 3 giây; muốn dùng camera khác, chọn ở danh sách phía trên.")
            } actions: {
                Button("Tìm lại iPhone") { camera.rediscover() }
            }
            .background(.black.opacity(0.75))
        } else if camera.failedToOpen {
            ContentUnavailableView {
                Label("Không mở được camera này", systemImage: "video.slash")
            } description: {
                Text(camera.phoneBusy
                     ? "Camera iPhone đang bị app khác trên Mac dùng (ví dụ CamScanner). Đóng app đó rồi bấm Tìm lại."
                     : "Chọn camera khác ở danh sách phía trên.")
            } actions: {
                Button("Tìm lại") { camera.rediscover() }
            }
            .background(.black.opacity(0.75))
        } else if model.deskUsesCamera, camera.photoSize == nil {
            ProgressView("Đang nối camera").padding().background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
        } else if session.phase == .cameraLost {
            ContentUnavailableView("Mất hình từ camera đã chọn",
                                   systemImage: "video.slash",
                                   description: Text("Các trang đã báo lưu vẫn an toàn. Kiểm tra iPhone còn khóa và còn kết nối; app sẽ nối lại đúng thiết bị này."))
                .background(.black.opacity(0.75))
        } else if let live = camera.liveOutline {
            liveChip(live)
        }
    }

    /// Lời của bộ cắt thật cho khung đang thấy, để biết trước khi bấm Chụp sẽ cắt hay vì sao giữ toàn ảnh; kèm nét,
    /// cỡ trang và vòng đếm tự chụp.
    private func liveChip(_ live: LiveOutline) -> some View {
        let minimum = BatchValidator.lowMegapixels[session.plan.kind] ?? 0
        let closer = DeskSession.closerAdvice(deskView: camera.selectedDevice?.isDeskView == true, sentence: false)
        let size = String(format: "%.1f", live.megapixels).replacingOccurrences(of: ".", with: ",")
        var text: String
        var color: Color
        var good = false
        if !live.isSharp {
            text = "Mờ: giữ yên hoặc \(closer)"
            color = .orange
        } else {
            switch live.verdict {
            case .willCrop:
                good = true
                text = "Sẽ cắt · \(size) MP"
                color = .green
                if live.megapixels < minimum {
                    text += " · nên \(closer)"
                    color = .yellow
                }
            case .keepsWhole(let reason):
                text = reason.message
                color = .orange
            case .checking:
                text = "Đang kiểm mép giấy…"
                color = .secondary
            }
        }
        if camera.autoShoot, good, live.megapixels >= minimum, session.canShoot, model.deskPreview == nil {
            text += live.hold > 0 ? " · giữ yên để tự chụp" : " · tự chụp khi đứng yên"
        }
        return HStack(spacing: 8) {
            Label(text, systemImage: good ? "checkmark.circle.fill" : "exclamationmark.circle.fill")
            if camera.autoShoot, live.hold > 0 {
                ProgressView(value: live.hold).progressViewStyle(.circular).controlSize(.small)
            }
        }
        .font(.callout)
        .foregroundStyle(color)
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(.regularMaterial, in: Capsule())
        .padding(12)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
        .allowsHitTesting(false)
    }

    // MARK: Chụp

    private var controls: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text(session.notice ?? hint).font(.callout)
                    .foregroundStyle(session.phase == .unsaved ? Color.red : Color.secondary)
                    .lineLimit(2)
                // Thông báo vừa lưu nói việc đã làm; việc kế tiếp đi dưới, nhỏ hơn, như CamScanner nhắc lật thẻ.
                if session.notice != nil, let nextStep {
                    Text(nextStep).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            Spacer()
            if session.phase == .unsaved {
                Button("Thử lại") { session.retry() }
                Button("Bỏ ảnh") { session.discardPending() }
            }
            // Mất camera vẫn phải thôi chụp lại được, không thì trang cứ bị nhắm tới khi camera về.
            if session.plan.retake != nil, session.phase == .ready || session.phase == .cameraLost {
                Button("Thôi chụp lại") { session.cancelRetake() }
            }
            if wholePhotoSaved, let target = lastPageTarget {
                Button("Cắt lại") { model.deskCrop = target }
            }
            Button { session.shoot() } label: {
                Label(session.phase == .capturing ? "Đang chụp" : session.phase == .saving ? "Đang lưu" : "Chụp", systemImage: "camera.fill")
                    .frame(minWidth: 96)
            }
            .controlSize(.large)
            .buttonStyle(.borderedProminent)
            .disabled(!session.canShoot)
            .help("Phím cách")
        }
        .padding(12)
    }

    /// Trang vừa chụp. Mặt trước chụp sau mặt sau đã được đưa lên trước, nên không còn là trang cuối.
    private var lastSavedPage: PageRecord? {
        pages.first { $0.id == session.lastSavedPageID } ?? pages.last
    }

    private var wholePhotoSaved: Bool {
        guard case .keptWhole = session.lastCrop, !session.isShotInFlight else { return false }
        return lastSavedPage?.originalFile == nil
    }

    private var lastPageTarget: CropTarget? {
        guard let record, let page = lastSavedPage, page.canRecrop else { return nil }
        return CropTarget(batchID: session.plan.batchID, caseID: record.id, kind: session.plan.kind, page: page)
    }

    private func openPreview(_ page: PageRecord) {
        withAnimation(.easeOut(duration: 0.15)) { model.deskPreview = page.id }
    }

    /// Đưa đích chụp sang `kind`; trả về `kind` có là đích sau đó không. Đã là đích thì không gọi `show`: `show` hủy trang
    /// đang chờ chụp lại và quên kết quả cắt vừa rồi, trong khi thông báo vẫn nói chụp lại.
    @discardableResult
    private func aim(at kind: DocumentKind) -> Bool {
        session.plan.kind == kind || session.show(kind)
    }

    /// Xóa trang từ nút × trên thumbnail. Trang đang chờ chụp lại thì thôi chụp lại trước, để ảnh kế tiếp không bị gửi
    /// vào một trang không còn.
    private func delete(_ page: PageRecord, kind: DocumentKind) {
        guard let record else { return }
        if session.plan.retake?.pageID == page.id { session.cancelRetake() }
        model.delete(record, inBatch: session.plan.batchID, kind: kind, page: page)
    }

    /// Trang sắp chụp lại, nếu nằm trong `list`: dải thumbnail cuộn tới nó.
    private func retakeID(in list: [PageRecord]) -> UUID? {
        guard let id = session.plan.retake?.pageID, list.contains(where: { $0.id == id }) else { return nil }
        return id
    }

    /// Thả trang đang kéo vào chỗ của trang `index` trong `kind`: trang kéo đứng ở vị trí đó, các trang khác dồn theo.
    /// Đích chụp chỉ đổi sang `kind` khi trang kéo đúng là của loại đó: thả trang của loại kia hay chuỗi lạ thì không đổi gì.
    private func drop(_ items: [String], at index: Int, kind: DocumentKind) -> Bool {
        guard let record, let text = items.first, let id = UUID(uuidString: text),
              let moving = record.pages(kind).first(where: { $0.id == id }), !session.isShotInFlight else { return false }
        aim(at: kind)
        model.movePage(record, inBatch: session.plan.batchID, kind: kind, page: moving, to: index)
        return true
    }

    /// Desk View cho hình mặt bàn trước iPhone đang dựng đứng, không nhìn theo hướng máy, nên sổ lớn phải đặt nằm ngang
    /// trước máy mới vừa khung 4:3; chữ được tự xoay lại sau khi cắt.
    /// Việc kế tiếp sau mặt trước thẻ, như CamScanner ("Front side captured. Please flip the ID card."): chỉ khi còn
    /// chụp được và không đang chụp lại một trang.
    private var nextStep: String? {
        guard session.plan.kind == .gt, pages.count == 1, session.canShoot, session.plan.retake == nil else { return nil }
        return "Lật thẻ, chụp mặt sau"
    }

    private var hint: String {
        if camera.yieldedToSystemCenterStage {
            return "Center Stage của macOS đang bật nên app tắt Tự canh giấy để nhường. Tắt Center Stage trong Control Center rồi bật lại Tự canh giấy."
        }
        if camera.systemCenterStage, camera.framing.autoFrame {
            return "Center Stage của macOS đang hoạt động trên camera này và giành khung với Tự canh giấy; tắt nó trong Control Center."
        }
        if camera.access == .granted, camera.selectedID != nil, !camera.devices.contains(where: \.isIPhone) {
            return "Không thấy iPhone: khóa iPhone và để yên trên giá; app khác trên iPhone đang dùng camera thì tắt đi. iPhone về là app tự chuyển sang Desk View."
        }
        if let retake = session.plan.retake {
            let number = pages.firstIndex { $0.id == retake.pageID }.map { " \($0 + 1)" } ?? ""
            return "Chụp lại trang\(number) của \(title(session.plan.kind)) · phím cách, ảnh mới thay vào đúng chỗ"
        }
        if let nextStep { return nextStep }
        guard session.plan.kind == .gcn, pages.isEmpty else { return "Phím cách để chụp" }
        return form ? "Đặt tờ đơn đã ký vào khung · phím cách để chụp" : "Đặt mặt ngoài GCN vào khung · phím cách để chụp"
    }

    // MARK: Hồ sơ đang chụp

    /// Hai loại giấy hiện cùng lúc, không phải bấm tab để xem; tiêu đề loại là nút chọn đích chụp (chấm tròn đầy),
    /// phím Tab đổi đích, và Tự xếp để app tự chọn theo trang vừa chụp nên thường không phải bấm gì.
    private var kindSections: some View {
        VStack(alignment: .leading, spacing: 8) {
            kindSection(.gcn)
            kindSection(.gt)
        }
    }

    private func kindSection(_ kind: DocumentKind) -> some View {
        let list = record?.pages(kind) ?? []
        let active = session.plan.kind == kind
        return VStack(alignment: .leading, spacing: 6) {
            Button { aim(at: kind) } label: {
                HStack(spacing: 6) {
                    Image(systemName: active ? "largecircle.fill.circle" : "circle")
                        .foregroundStyle(active ? Color.accentColor : Color.secondary)
                    Text("\(title(kind)) \(list.count)").fontWeight(active ? .semibold : .regular).monospacedDigit()
                    Spacer(minLength: 0)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(session.isShotInFlight)
            .help("Chụp vào \(title(kind)) (Tab đổi)")
            if !list.isEmpty {
                DeskStrip(ids: list.map(\.id), retake: retakeID(in: list)) {
                    HStack(spacing: 6) {
                        ForEach(Array(list.enumerated()), id: \.element.id) { index, page in
                            DeskThumbnail(batchID: session.plan.batchID, page: page, number: index + 1, size: 72,
                                          isLatest: active && (session.plan.retake.map { $0.pageID == page.id } ?? (index == list.count - 1)),
                                          onDelete: { delete(page, kind: kind) })
                                .contentShape(Rectangle())
                                // Bản xem lớn theo loại đang là đích: đổi đích bị từ chối (đang lưu, còn ảnh chưa lưu) thì không mở.
                                .onTapGesture { if aim(at: kind) { openPreview(page) } }
                                .draggable(page.id.uuidString)
                                .dropDestination(for: String.self) { items, _ in drop(items, at: index, kind: kind) }
                                .help("Bấm để xem lớn. Kéo thả để đổi thứ tự trang.")
                                .id(page.id)
                        }
                    }
                    .padding(2)
                }
                .frame(height: 80)
            }
        }
    }

    /// Hai nút nhỏ cho cột hẹp, cùng ý nghĩa với tiêu đề loại ở bảng rộng.
    private var kindChips: some View {
        HStack(spacing: 4) {
            ForEach([DocumentKind.gcn, .gt], id: \.self) { kind in
                let active = session.plan.kind == kind
                Button("\(title(kind)) \(record?.pages(kind).count ?? 0)") { aim(at: kind) }
                    .buttonStyle(.bordered)
                    .tint(active ? .accentColor : nil)
                    .fontWeight(active ? .semibold : .regular)
                    .help("Chụp vào \(title(kind)) (Tab đổi)")
            }
        }
        .controlSize(.small)
        .disabled(session.isShotInFlight)
    }

    private var autoSortToggle: some View {
        Toggle(isOn: Binding(get: { session.autoSort }, set: { on in
            session.autoSort = on
            UserDefaults.standard.set(on, forKey: "deskAutoSort")
        })) {
            Label("Tự xếp", systemImage: "wand.and.rays")
        }
        .toggleStyle(.button)
        .labelStyle(.iconOnly)
        .help("Tự xếp: thẻ vào GT, tờ giấy vào \(title(.gcn))")
    }

    /// ⌘↩ chứ không phải Return trần: bộ bắt phím camera để nguyên Return cho hệ thống. Đang xem lớn thì khóa nút,
    /// vì lớp mờ chỉ chặn được chuột, phím tắt vẫn tới.
    private var nextCaseButton: some View {
        Button { session.nextCase() } label: {
            Label("Hồ sơ tiếp theo", systemImage: "arrow.right.circle").frame(maxWidth: .infinity)
        }
        .controlSize(.large)
        .keyboardShortcut(.return, modifiers: .command)
        .disabled(record == nil || session.isShotInFlight || session.phase == .unsaved || model.deskPreview != nil)
        .help("Kết thúc hồ sơ này; trang chụp tiếp mở hồ sơ mới trong cùng lô (⌘↩).")
    }

    private var finishButton: some View {
        Button { Task { await model.closeDesk() } } label: {
            Text("Kết thúc").frame(maxWidth: .infinity)
        }
        .controlSize(.large)
        .help("Đóng camera và mở lại hồ sơ, trang vừa chụp.")
    }

    private var sidePanel: some View {
        VStack(alignment: .leading, spacing: 10) {
            kindSections
            Spacer(minLength: 0)
            Divider()
            nextCaseButton
            finishButton
        }
        .padding(12)
    }

    /// Cột hẹp: vài hàng dưới khung hình. Thumbnail xếp ngang để khung hình giữ được chiều cao; ở 480 pt vẫn đủ chỗ
    /// cho hai nút chính, thao tác trang xuống hàng riêng.
    private var compactPanel: some View {
        HStack(alignment: .center, spacing: 10) {
            kindChips.fixedSize()
            if !pages.isEmpty {
                DeskStrip(ids: pages.map(\.id), retake: retakeID(in: pages)) {
                    HStack(spacing: 6) {
                        ForEach(Array(pages.enumerated()), id: \.element.id) { index, page in
                            DeskThumbnail(batchID: session.plan.batchID, page: page, number: index + 1, size: 88,
                                          isLatest: session.plan.retake.map { $0.pageID == page.id } ?? (index == pages.count - 1),
                                          onDelete: { delete(page, kind: session.plan.kind) })
                                .contentShape(Rectangle())
                                .onTapGesture { openPreview(page) }
                                .draggable(page.id.uuidString)
                                .dropDestination(for: String.self) { items, _ in drop(items, at: index, kind: session.plan.kind) }
                                .help("Bấm để xem lớn. Kéo thả để đổi thứ tự.")
                                .id(page.id)
                        }
                    }
                    .padding(2)
                }
                .frame(height: 96)
            }
            Spacer(minLength: 0)
            nextCaseButton.frame(width: 170)
            finishButton.frame(width: 110)
        }
        .padding(10)
    }
}
