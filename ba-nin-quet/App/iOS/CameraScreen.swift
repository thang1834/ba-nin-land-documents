import AVFoundation
import AVKit
import SmartDocCore
import SwiftUI

/// Màn hình chụp liên tục: mỗi ảnh lưu ngay vào hồ sơ đang chụp. Thẻ tự vào GT, tờ giấy vào GCN; "Hồ sơ kế" mở hồ sơ
/// mới. Phím âm lượng hay nút Camera Control cũng chụp, để khỏi nhìn màn hình khi đang căn giấy. Khung giấy trên hình cho
/// biết trước ảnh sẽ được cắt theo giấy (xanh) hay giữ toàn ảnh (cam, kèm lý do), như Camera trên bàn của bản Mac.
///
/// Mở từ một hồ sơ đơn thì chỉ chụp căn cước: không chọn GCN/GT, không sang hồ sơ kế, dòng trên nói mặt thẻ cần chụp.
struct CameraScreen: View {
    @ObservedObject var session: DeskSession
    @EnvironmentObject private var model: PhoneModel
    @State private var failure: String?
    /// Camera bị chặn trong Cài đặt của iOS: lời báo có nút mở thẳng trang của Bá Nin Quét, quay lại là thử mở camera lại.
    @State private var blocked = false
    @Environment(\.scenePhase) private var scenePhase
    @State private var torch = false
    @State private var flash = false
    /// Lời báo mở đầu bằng câu xác nhận việc vừa xong ("Đã lưu trang 1 của GCN.", "Đã bỏ ảnh chưa lưu."): ghi lại lúc phiên
    /// vừa lưu một trang hay vừa bỏ ảnh, để chỉ hiện phần sau câu đó.
    @State private var routineNotice: String?

    private var record: CaseRecord? {
        session.plan.caseID.flatMap { model.record(session.plan.batchID, $0) }
    }

    /// Trang sẽ cắt mà nhỏ hơn chừng này thì khung vàng: ngưỡng "ít điểm ảnh" của loại giấy đang chụp.
    private var minimumMegapixels: Double {
        BatchValidator.lowMegapixels[session.plan.kind] ?? 0
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            ZStack {
                CameraPreview(camera: model.camera, live: model.camera.live, minimumMegapixels: minimumMegapixels)
                LiveFrameHint(live: model.camera.live, minimumMegapixels: minimumMegapixels)
                    .padding(.bottom, 12)
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                if model.camera.isFake {
                    Text("Ảnh mẫu")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .padding(8)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                        .allowsHitTesting(false)
                }
                if flash { Color.white.opacity(0.5).allowsHitTesting(false) }
                if let failure {
                    VStack(spacing: 12) {
                        Text(failure).multilineTextAlignment(.center)
                        if blocked {
                            Button("Bật trong Cài đặt", action: SettingsView.openSystemSettings)
                                .buttonStyle(.borderedProminent)
                        }
                    }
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
        .task { await startCamera() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active, blocked { Task { await startCamera() } }
        }
        .onDisappear {
            if torch { model.camera.setTorch(false) }
        }
        .onCameraCaptureEvent { event in
            if event.phase == .ended { shoot() }
        }
        // Lưu xong một trang thì phiên đặt lời báo ngay trong cùng lượt, nên lúc này `notice` đã là lời của trang đó.
        .onChange(of: session.savedCount) { routineNotice = session.notice }
        // Từ "chưa lưu" về sẵn sàng mà không qua lưu lại là người dùng vừa bấm Bỏ ảnh.
        .onChange(of: session.phase) { old, new in
            if old == .unsaved, new == .ready || new == .cameraLost { routineNotice = session.notice }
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
                if model.deskIsForForm {
                    Text(formTitle).font(.headline).lineLimit(1)
                    Text(cardSide).font(.caption).foregroundStyle(.secondary)
                } else {
                    Text(record?.displayName ?? "Hồ sơ mới").font(.headline).lineLimit(1)
                    if let record {
                        Text("GCN \(record.gcnPages.count) · GT \(record.gtPages.count)")
                            .font(.caption).foregroundStyle(.secondary)
                    }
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

    /// Tên đơn đang chụp căn cước cho nó.
    private var formTitle: String {
        let title = record?.form?.title.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return title.isEmpty ? "Căn cước" : title
    }

    /// Mặt thẻ cần chụp: trang GT 1 là mặt trước, trang 2 là mặt sau (app tự đặt mặt trước lên trước, nên lỡ chụp mặt sau
    /// trước thì còn thiếu mặt trước). Chụp lại thì là mặt của trang đang thay.
    private var cardSide: String {
        let pages = record?.gtPages ?? []
        if let retake = session.plan.retake, let index = pages.firstIndex(where: { $0.id == retake.pageID }) {
            switch pages[index].cardSide {
            case .front: return "Mặt trước"
            case .back: return "Mặt sau"
            case nil: return index == 0 ? "Mặt trước" : "Mặt sau"
            }
        }
        switch pages.count {
        case 0: return "Mặt trước"
        case 1: return pages[0].cardSide == .back ? "Mặt trước" : "Mặt sau"
        default: return "Đủ hai mặt"
        }
    }

    // MARK: Điều khiển

    private var controls: some View {
        VStack(spacing: 12) {
            if let notice = shownNotice {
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
            // Hồ sơ đơn chỉ chụp căn cước: không chọn loại giấy, không sang hồ sơ kế.
            if !model.deskIsForForm { kindPicker }
            HStack {
                lastShot.frame(width: 64, alignment: .leading)
                Spacer()
                shutter
                Spacer()
                if model.deskIsForForm {
                    Color.clear.frame(width: 64, height: 64)
                } else {
                    Button { session.nextCase() } label: {
                        Image(systemName: "plus.rectangle.on.rectangle")
                            .font(.title2)
                            .frame(width: 64, height: 64)
                    }
                    .accessibilityLabel("Hồ sơ kế tiếp")
                    .disabled(session.plan.caseID == nil || session.isShotInFlight)
                }
            }
            .padding(.horizontal, 24)
        }
        .padding(.vertical, 12)
        .foregroundStyle(.white)
    }

    /// Chỉ lời báo cần người dùng làm gì: lỗi, ảnh chưa lưu, đang chụp lại, ảnh giữ nguyên khung, còn ít điểm ảnh, tự xếp
    /// sang loại khác. Câu "Đã lưu trang…" sau mỗi lần chụp thì bỏ: ảnh nhỏ góc dưới và dòng "GCN n · GT n" đã cho biết.
    /// Phiên đặt câu xác nhận đứng đầu, các câu sau ghép bằng dấu cách (`DeskSession.store`), nên bỏ tới hết câu đầu.
    private var shownNotice: String? {
        guard let notice = session.notice else { return nil }
        guard notice == routineNotice else { return notice }
        guard let end = notice.range(of: ". ") else { return nil }
        let rest = notice[end.upperBound...].trimmingCharacters(in: .whitespaces)
        return rest.isEmpty ? nil : rest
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

    private func startCamera() async {
        do {
            try await model.camera.start()
            failure = nil
            blocked = false
        } catch {
            failure = error.localizedDescription
            blocked = (error as? PhoneCamera.CameraError) == .denied
        }
    }

    private func shoot() {
        guard failure == nil, session.shoot() else { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        withAnimation(.easeOut(duration: 0.15)) { flash = true }
        withAnimation(.easeIn(duration: 0.25).delay(0.15)) { flash = false }
    }
}
