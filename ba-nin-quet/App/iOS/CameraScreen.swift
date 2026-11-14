import AVFoundation
import PhotosUI
import SmartDocCore
import SwiftUI

/// Màn chụp liên tục: chụp bằng camera mặc định của Apple (`SystemCamera`, như khi chụp qua mã QR: không khung giấy, không
/// gì vẽ thêm lên hình). Bấm Dùng ảnh là app cắt, nắn, tự nhận loại giấy (thẻ vào GT, tờ giấy vào GCN; không chọn tay) và
/// lưu ngay vào hồ sơ đang chụp, rồi camera tự mở lại cho trang kế. Bấm Hủy trong camera là về màn này: "Hồ sơ kế", chụp
/// tiếp, lấy ảnh có sẵn trong Ảnh (đi đúng đường của ảnh vừa chụp, vào hồ sơ đang mở) hay đóng. Trang không đoán được loại
/// vào cùng loại với trang trước; trang xếp nhầm thì chuyển ở màn hồ sơ.
///
/// Mở từ một hồ sơ đơn thì chỉ chụp căn cước: luôn vào GT, không sang hồ sơ kế, dòng trên nói mặt thẻ cần chụp; đủ hai
/// mặt là màn tự đóng.
struct CameraScreen: View {
    @ObservedObject var session: DeskSession
    @EnvironmentObject private var model: PhoneModel
    /// Camera của Apple đang mở.
    @State private var shooting = false
    /// Lưu xong một trang thì tự mở lại camera. Hủy trong camera, chụp lại một trang hay ảnh chưa lưu được thì thôi.
    @State private var continuous = true
    /// Camera bị chặn trong Cài đặt của iOS: lời báo có nút mở thẳng trang của Bá Nin Quét, quay lại là thử lại.
    @State private var blocked = false
    @Environment(\.scenePhase) private var scenePhase
    /// Lời báo mở đầu bằng câu xác nhận việc vừa xong ("Đã lưu trang 1 của GCN.", "Đã bỏ ảnh chưa lưu."): ghi lại lúc phiên
    /// vừa lưu một trang hay vừa bỏ ảnh, để chỉ hiện phần sau câu đó.
    @State private var routineNotice: String?
    @State private var picked: [PhotosPickerItem] = []
    /// Đang đưa lần lượt các ảnh chọn trong Ảnh vào hồ sơ.
    @State private var importing = false

    private var record: CaseRecord? {
        session.plan.caseID.flatMap { model.record(session.plan.batchID, $0) }
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            lastShot
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding()
            controls
        }
        .background(Color.black.ignoresSafeArea())
        .preferredColorScheme(.dark)
        .fullScreenCover(isPresented: $shooting) {
            SystemCamera { data in
                shooting = false
                if let data { take(data) } else { continuous = false }
            }
        }
        .task { await openCamera() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active, blocked { Task { await openCamera() } }
        }
        // Lưu xong một trang thì phiên đặt lời báo ngay trong cùng lượt, nên lúc này `notice` đã là lời của trang đó.
        .onChange(of: session.savedCount) {
            routineNotice = session.notice
            afterSave()
        }
        // Từ "chưa lưu" về sẵn sàng mà không qua lưu lại là người dùng vừa bấm Bỏ ảnh.
        .onChange(of: session.phase) { old, new in
            if old == .unsaved, new == .ready || new == .cameraLost { routineNotice = session.notice }
            // Không lưu được hay không đọc được ảnh: dừng ở màn này cho người dùng thấy lời báo.
            if new == .unsaved || (old == .saving && new == .ready && session.notice?.hasPrefix("Không") == true) {
                continuous = false
            }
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
            Color.clear.frame(width: 44, height: 44)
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
            if blocked {
                VStack(spacing: 12) {
                    Text("Bá Nin Quét chưa được dùng camera.").multilineTextAlignment(.center)
                    Button("Bật trong Cài đặt", action: SettingsView.openSystemSettings)
                        .buttonStyle(.borderedProminent)
                }
                .padding(.horizontal)
            } else if let notice = shownNotice {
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
            // Hồ sơ đơn chỉ chụp căn cước: không sang hồ sơ kế.
            HStack {
                album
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

    /// Ảnh có sẵn trong Ảnh (ảnh chụp từ trước, ảnh người dân gửi qua Zalo…): chọn nhiều ảnh theo thứ tự chọn; hồ sơ đơn
    /// chỉ lấy hai mặt thẻ.
    private var album: some View {
        PhotosPicker(selection: $picked, maxSelectionCount: model.deskIsForForm ? 2 : 30, selectionBehavior: .ordered,
                     matching: .images) {
            Image(systemName: "photo.on.rectangle")
                .font(.title2)
                .frame(width: 64, height: 64)
        }
        .accessibilityLabel("Chọn ảnh trong Ảnh")
        .disabled(!session.canShoot || importing)
        .onChange(of: picked) { _, items in
            guard !items.isEmpty else { return }
            picked = []
            importPhotos(items)
        }
    }

    /// Mở camera của Apple cho ảnh kế; đang lưu ảnh trước thì vòng quay thay biểu tượng.
    private var shutter: some View {
        Button {
            continuous = true
            Task { await openCamera() }
        } label: {
            ZStack {
                Circle().stroke(.white, lineWidth: 4).frame(width: 74, height: 74)
                Circle().fill(.white).frame(width: 62, height: 62)
                if session.isShotInFlight {
                    ProgressView().tint(.black)
                } else {
                    Image(systemName: "camera.fill").font(.title2).foregroundStyle(.black)
                }
            }
        }
        .buttonStyle(.plain)
        .disabled(!session.canShoot)
        .accessibilityLabel("Chụp")
    }

    /// Trang vừa lưu, lớn giữa màn để soát nhanh ảnh đã cắt; chưa có thì hình camera mờ.
    @ViewBuilder private var lastShot: some View {
        if let record, let pageID = session.lastSavedPageID,
           let page = (record.gcnPages + record.gtPages).first(where: { $0.id == pageID }) {
            ThumbnailView(batchID: session.plan.batchID, page: page, maxPixel: 1200)
                .scaledToFit()
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .accessibilityLabel("Trang vừa chụp")
        } else if session.isShotInFlight {
            ProgressView().tint(.white)
        } else {
            Image(systemName: "camera.viewfinder")
                .font(.system(size: 56))
                .foregroundStyle(.white.opacity(0.35))
        }
    }

    // MARK: Chụp

    private func openCamera() async {
        guard !shooting, session.canShoot else { return }
        guard await SystemCamera.authorize() else {
            blocked = true
            return
        }
        blocked = false
        shooting = true
    }

    /// Từng ảnh lần lượt qua đợt chụp như ảnh vừa chụp (cắt, nắn, tự xếp, lưu), ảnh sau chờ ảnh trước lưu xong. Không
    /// tự mở camera sau đó. Ảnh chưa lưu được hay màn đã đóng thì dừng.
    private func importPhotos(_ items: [PhotosPickerItem]) {
        continuous = false
        importing = true
        Task {
            defer { importing = false }
            var failed = 0
            for item in items {
                guard let data = try? await item.loadTransferable(type: Data.self) else {
                    failed += 1
                    continue
                }
                while !session.canShoot {
                    guard model.desk === session, session.phase != .unsaved else { return }
                    try? await Task.sleep(for: .milliseconds(50))
                }
                guard model.desk === session else { return }
                model.shoot(with: data)
            }
            if failed > 0 { model.say("Có \(failed) ảnh không lấy được từ Ảnh.", tone: .problem) }
        }
    }

    private func take(_ data: Data) {
        // Chụp lại một trang: xong ảnh đó là thôi, không mở lại camera.
        if session.plan.retake != nil { continuous = false }
        guard model.shoot(with: data) else { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
    }

    /// Lưu xong một trang: hồ sơ đơn đủ hai mặt thẻ thì đóng, không thì mở lại camera khi còn chụp liên tục.
    private func afterSave() {
        if model.deskIsForForm, session.plan.retake == nil, (record?.gtPages.count ?? 0) >= 2 {
            model.closeCamera()
            return
        }
        guard continuous else { return }
        Task {
            // Chờ phiên về sẵn sàng (lưu xong hẳn) rồi mới mở camera cho ảnh kế.
            while session.isShotInFlight { try? await Task.sleep(for: .milliseconds(50)) }
            if continuous { await openCamera() }
        }
    }
}
