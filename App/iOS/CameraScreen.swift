import AVFoundation
import AVKit
import SmartDocCore
import SwiftUI

/// Màn hình chụp liên tục: mỗi ảnh lưu ngay vào hồ sơ đang chụp. Thẻ tự vào GT, tờ giấy vào GCN; "Hồ sơ kế" mở hồ sơ
/// mới. Phím âm lượng hay nút Camera Control cũng chụp, để khỏi nhìn màn hình khi đang căn giấy.
struct CameraScreen: View {
    @ObservedObject var session: DeskSession
    @EnvironmentObject private var model: PhoneModel
    @State private var failure: String?
    @State private var torch = false
    @State private var flash = false

    private var record: CaseRecord? {
        session.plan.caseID.flatMap { model.record(session.plan.batchID, $0) }
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            ZStack {
                if model.camera.isFake {
                    Color.black.overlay(Text("Ảnh mẫu").foregroundStyle(.secondary))
                } else {
                    CameraPreview(camera: model.camera)
                }
                if flash { Color.white.opacity(0.5).allowsHitTesting(false) }
                if let failure {
                    Text(failure)
                        .multilineTextAlignment(.center)
                        .padding()
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                        .padding()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            controls
        }
        .background(Color.black.ignoresSafeArea())
        .preferredColorScheme(.dark)
        .statusBarHidden()
        .task {
            do { try await model.camera.start() } catch { failure = error.localizedDescription }
        }
        .onDisappear {
            if torch { model.camera.setTorch(false) }
        }
        .onCameraCaptureEvent { event in
            if event.phase == .ended { shoot() }
        }
    }

    // MARK: Thanh trên

    private var topBar: some View {
        HStack {
            Button { model.closeCamera() } label: {
                Image(systemName: "xmark").font(.title3.weight(.semibold)).frame(width: 44, height: 44)
            }
            .accessibilityLabel("Đóng camera")
            Spacer()
            VStack(spacing: 2) {
                Text(record?.displayName ?? "Hồ sơ mới").font(.headline).lineLimit(1)
                if let record {
                    Text("GCN \(record.gcnPages.count) · GT \(record.gtPages.count)")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            Spacer()
            Button {
                torch.toggle()
                model.camera.setTorch(torch)
            } label: {
                Image(systemName: torch ? "flashlight.on.fill" : "flashlight.off.fill")
                    .font(.title3).frame(width: 44, height: 44)
            }
            .accessibilityLabel(torch ? "Tắt đèn" : "Bật đèn")
            .opacity(model.camera.isFake ? 0 : 1)
        }
        .padding(.horizontal, 8)
        .foregroundStyle(.white)
    }

    // MARK: Điều khiển

    private var controls: some View {
        VStack(spacing: 12) {
            if let notice = session.notice {
                Text(notice)
                    .font(.footnote)
                    .multilineTextAlignment(.center)
                    .foregroundStyle(.white.opacity(0.85))
                    .padding(.horizontal)
                    .lineLimit(3)
            }
            if session.phase == .unsaved {
                HStack(spacing: 24) {
                    Button("Thử lưu lại") { session.retry() }
                    Button("Bỏ ảnh", role: .destructive) { session.discardPending() }
                }
                .buttonStyle(.bordered)
            } else if session.plan.retake != nil {
                Button("Thôi chụp lại") { session.cancelRetake() }.buttonStyle(.bordered)
            }
            kindPicker
            HStack {
                lastShot.frame(width: 64, alignment: .leading)
                Spacer()
                shutter
                Spacer()
                Button { session.nextCase() } label: {
                    Image(systemName: "plus.rectangle.on.rectangle")
                        .font(.title2)
                        .frame(width: 64, height: 64)
                }
                .accessibilityLabel("Hồ sơ kế tiếp")
                .disabled(session.plan.caseID == nil || session.isShotInFlight)
            }
            .padding(.horizontal, 24)
        }
        .padding(.vertical, 12)
        .foregroundStyle(.white)
    }

    private var kindPicker: some View {
        Picker("Loại giấy", selection: Binding(get: { session.plan.kind }, set: { session.show($0) })) {
            ForEach(DocumentKind.allCases, id: \.self) { kind in
                Text(kind.rawValue).tag(kind)
            }
        }
        .pickerStyle(.segmented)
        .frame(width: 180)
        .disabled(session.isShotInFlight)
    }

    private var shutter: some View {
        Button(action: shoot) {
            ZStack {
                Circle().stroke(.white, lineWidth: 4).frame(width: 74, height: 74)
                Circle().fill(.white).frame(width: 62, height: 62)
                if session.isShotInFlight { ProgressView().tint(.black) }
            }
        }
        .buttonStyle(.plain)
        .disabled(!session.canShoot || failure != nil)
        .accessibilityLabel("Chụp")
    }

    @ViewBuilder private var lastShot: some View {
        if let record, let pageID = session.lastSavedPageID,
           let page = (record.gcnPages + record.gtPages).first(where: { $0.id == pageID }) {
            ThumbnailView(batchID: session.plan.batchID, page: page, maxPixel: 160)
                .frame(width: 48, height: 64)
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .accessibilityLabel("Trang vừa chụp")
        } else {
            Color.clear.frame(width: 48, height: 64)
        }
    }

    private func shoot() {
        guard failure == nil, session.shoot() else { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        withAnimation(.easeOut(duration: 0.15)) { flash = true }
        withAnimation(.easeIn(duration: 0.25).delay(0.15)) { flash = false }
    }
}

/// Khung xem trực tiếp. Chạm để lấy nét và đo sáng tại chỗ chạm.
struct CameraPreview: UIViewRepresentable {
    let camera: PhoneCamera

    final class PreviewView: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
        var preview: AVCaptureVideoPreviewLayer { layer as! AVCaptureVideoPreviewLayer }
        var onTap: ((CGPoint) -> Void)?

        @objc func tapped(_ gesture: UITapGestureRecognizer) {
            let point = gesture.location(in: self)
            onTap?(preview.captureDevicePointConverted(fromLayerPoint: point))
        }
    }

    func makeUIView(context: Context) -> PreviewView {
        let view = PreviewView()
        view.backgroundColor = .black
        view.preview.session = camera.session
        view.preview.videoGravity = .resizeAspect
        view.onTap = { [camera] point in camera.focus(at: point) }
        view.addGestureRecognizer(UITapGestureRecognizer(target: view, action: #selector(PreviewView.tapped(_:))))
        camera.attach(preview: view.preview)
        return view
    }

    func updateUIView(_ view: PreviewView, context: Context) {}
}
