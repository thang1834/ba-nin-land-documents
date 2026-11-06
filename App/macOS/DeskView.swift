import AVFoundation
import AppKit
import SmartDocCore
import SwiftUI

struct DeskPreview: NSViewRepresentable {
    let camera: DeskCameraController

    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        view.wantsLayer = true
        view.layer = CALayer()
        view.layer?.backgroundColor = NSColor.black.cgColor
        let preview = AVCaptureVideoPreviewLayer(session: camera.session)
        preview.videoGravity = .resizeAspect
        preview.frame = view.bounds
        preview.autoresizingMask = [.layerWidthSizable, .layerHeightSizable]
        view.layer?.addSublayer(preview)
        camera.previewLayer = preview
        return view
    }

    func updateNSView(_ view: NSView, context: Context) {}
}

/// Bắt phím cách của đúng cửa sổ camera. Chặn tại đây để phím không kích hoạt nút đang focus.
struct DeskKeyCatcher: NSViewRepresentable {
    let onShoot: () -> Void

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
                                     cameraWindowActive: active, isEnteringText: window?.firstResponder is NSText) {
            case .shoot:
                onShoot()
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

struct DeskThumbnail: View {
    @EnvironmentObject private var model: AppModel
    let batchID: UUID
    let page: PageRecord
    let number: Int
    @State private var image: NSImage?

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            Group {
                if let image {
                    Image(nsImage: image).resizable().scaledToFit()
                } else {
                    Image(systemName: "doc").foregroundStyle(.secondary).frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .frame(width: 112, height: 112)
            .background(.quaternary.opacity(0.4))
            .rotationEffect(.degrees(Double(page.rotation)))
            Text("\(number)")
                .font(.caption.monospacedDigit())
                .padding(.horizontal, 5)
                .background(.regularMaterial, in: Capsule())
                .padding(4)
        }
        .task(id: page.file) {
            let url = await model.store.pageURL(batchID: batchID, page: page)
            let loaded = await Task.detached(priority: .utility) { ImageTools.loadImage(url: url, maxEdge: 240) }.value
            image = loaded.map { NSImage(cgImage: $0, size: .zero) }
        }
    }
}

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

struct DeskView: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var session: DeskSession
    @ObservedObject var camera: DeskCameraController
    @State private var cropTarget: CropTarget?

    private var record: CaseRecord? { model.deskRecord }
    private var pages: [PageRecord] { record?.pages(session.plan.kind) ?? [] }

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                cameraBar
                Divider()
                ZStack {
                    DeskPreview(camera: camera)
                    overlay
                }
                Divider()
                controls
            }
            Divider()
            sidePanel.frame(width: 300)
        }
        .background(DeskKeyCatcher { session.shoot() })
        .task {
            guard model.deskUsesCamera, model.desk === session else { return }
            camera.onAvailability = { [weak session] live in
                if live { session?.cameraDidReturn() } else { session?.cameraDidDisappear() }
            }
            session.cameraDidDisappear()
            await camera.start()
        }
        .onDisappear { Task { await model.closeDesk(session) } }
        .sheet(item: $cropTarget) { CropEditor(target: $0) }
        .onChange(of: session.savedCount) { NSSound(named: "Tink")?.play() }
        .onChange(of: session.phase) { _, phase in
            if phase == .unsaved { NSSound.beep() }
        }
    }

    private var cameraBar: some View {
        HStack(spacing: 12) {
            Picker("Camera", selection: Binding(get: { camera.selectedID ?? "" }, set: { if !$0.isEmpty { camera.select($0) } })) {
                if camera.selectedID == nil { Text("Chọn camera").tag("") }
                ForEach(camera.devices) { Text($0.name).tag($0.id) }
            }
            .frame(maxWidth: 300)
            .disabled(session.isShotInFlight)
            Button { camera.turn() } label: { Label("Xoay", systemImage: "rotate.right") }
                .disabled(session.isShotInFlight)
            Toggle("Cắt theo giấy", isOn: $camera.autoCrop)
                .disabled(session.isShotInFlight)
                .help("Tắt để giữ toàn bộ khung hình. Khi không chắc, app luôn giữ toàn ảnh.")
            Toggle("Tự làm rõ màu", isOn: $model.autoEnhance)
                .disabled(session.isShotInFlight)
                .help("Áp dụng cho các ảnh chụp tiếp theo. Tắt lại được từng trang ở cửa sổ chính.")
            Spacer()
            if let size = camera.photoSize {
                Text("Ảnh \(Int(size.width))×\(Int(size.height))").font(.callout.monospacedDigit()).foregroundStyle(.secondary)
            }
        }
        .padding(10)
    }

    @ViewBuilder private var overlay: some View {
        if camera.access == .denied {
            ContentUnavailableView {
                Label("Chưa có quyền dùng camera", systemImage: "camera.badge.ellipsis")
            } description: {
                Text("Bật SmartDoc Scanner trong System Settings, mục Camera, rồi mở lại cửa sổ này.")
            } actions: {
                Button("Mở System Settings") { camera.openPrivacySettings() }
            }
            .background(.black.opacity(0.75))
        } else if camera.selectedID == nil, camera.access == .granted {
            ContentUnavailableView("Chưa thấy iPhone",
                                   systemImage: "iphone.slash",
                                   description: Text("Khóa iPhone, đặt cố định gần Mac, tốt nhất cắm cáp USB. App không tự dùng camera của Mac; muốn dùng camera khác, chọn ở danh sách phía trên."))
                .background(.black.opacity(0.75))
        } else if camera.failedToOpen {
            ContentUnavailableView("Không mở được camera này",
                                   systemImage: "video.slash",
                                   description: Text("Chọn camera khác ở danh sách phía trên."))
                .background(.black.opacity(0.75))
        } else if model.deskUsesCamera, camera.photoSize == nil {
            ProgressView("Đang nối camera").padding().background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
        } else if session.phase == .cameraLost {
            ContentUnavailableView("Mất hình từ camera đã chọn",
                                   systemImage: "video.slash",
                                   description: Text("Các trang đã báo lưu vẫn an toàn. Kiểm tra iPhone còn khóa và còn kết nối; app sẽ nối lại đúng thiết bị này."))
                .background(.black.opacity(0.75))
        }
    }

    private var controls: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text(session.notice ?? hint).font(.callout)
                    .foregroundStyle(session.phase == .unsaved ? Color.red : Color.secondary)
                    .lineLimit(2)
            }
            Spacer()
            if session.phase == .unsaved {
                Button("Thử lại") { session.retry() }
                Button("Bỏ ảnh") { session.discardPending() }
            }
            if wholePhotoSaved, let target = lastPageTarget {
                Button("Cắt lại") { cropTarget = target }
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

    private var wholePhotoSaved: Bool {
        guard case .keptWhole = session.lastCrop, !session.isShotInFlight else { return false }
        return pages.last?.originalFile == nil
    }

    private var lastPageTarget: CropTarget? {
        guard let record, let page = pages.last, page.canRecrop else { return nil }
        return CropTarget(batchID: session.plan.batchID, caseID: record.id, kind: session.plan.kind, page: page)
    }

    private var hint: String {
        session.plan.kind == .gcn && pages.isEmpty
            ? "Đặt mặt ngoài GCN vào khung rồi nhấn phím cách. Trang đầu là nguồn của số seri."
            : "Nhấn phím cách để chụp."
    }

    private var sidePanel: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                if let record {
                    StatusBadge(record: record)
                    Text(record.displayName).font(.headline.monospaced()).lineLimit(1)
                } else {
                    Text("Hồ sơ mới").font(.headline)
                }
            }
            Picker("", selection: Binding(get: { session.plan.kind }, set: { session.show($0) })) {
                Text("GCN (\(record?.gcnPages.count ?? 0))").tag(DocumentKind.gcn)
                Text("GT (\(record?.gtPages.count ?? 0))").tag(DocumentKind.gt)
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            ScrollView {
                LazyVGrid(columns: [GridItem(.fixed(122)), GridItem(.fixed(122))], spacing: 8) {
                    ForEach(Array(pages.enumerated()), id: \.element.id) { index, page in
                        DeskThumbnail(batchID: session.plan.batchID, page: page, number: index + 1)
                    }
                }
            }
            if let record, let last = pages.last {
                HStack {
                    if let target = lastPageTarget {
                        Button("Cắt lại trang \(pages.count)") { cropTarget = target }
                    }
                    Button("Xóa trang \(pages.count)", role: .destructive) {
                        model.delete(record, inBatch: session.plan.batchID, kind: session.plan.kind, page: last)
                    }
                }
                .disabled(session.isShotInFlight)
            }
            Divider()
            Button { session.nextCase() } label: {
                Label("Hồ sơ tiếp theo", systemImage: "arrow.right.circle").frame(maxWidth: .infinity)
            }
            .controlSize(.large)
            .disabled(record == nil || session.isShotInFlight || session.phase == .unsaved)
            Button { Task { await model.closeDesk() } } label: {
                Text("Kết thúc").frame(maxWidth: .infinity)
            }
            .controlSize(.large)
        }
        .padding(12)
    }
}
