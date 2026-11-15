import AVFoundation
import SwiftUI
import UIKit

/// Camera chụp ảnh mặc định của iOS (Chụp ảnh, như khi chụp qua mã QR): giao diện, lấy nét, đèn, phím âm lượng đều của
/// Apple, app không vẽ gì lên hình. Bấm Dùng ảnh là trả ngay ảnh vừa chụp: app dựng đứng, nén, cắt, nắn, xoay ở hàng đợi
/// nền (`PhoneShot.jpegData`) nên camera mở lại được ngay. Bấm Hủy trả nil.
/// Simulator không có camera: `SMARTDOC_FAKE_CAMERA` thay bằng ảnh mẫu (`FakeCamera`).
struct SystemCamera: View {
    let onFinish: (PhoneShot?) -> Void

    /// Máy có camera, hay đang chạy ảnh mẫu.
    static var isAvailable: Bool { FakeCamera.isOn || UIImagePickerController.isSourceTypeAvailable(.camera) }

    var body: some View {
        if FakeCamera.isOn {
            FakeCameraView(onFinish: onFinish)
        } else {
            ApplePicker(onFinish: onFinish).ignoresSafeArea()
        }
    }

    /// Xin quyền camera nếu chưa hỏi. False khi đã bị chặn trong Cài đặt của iOS (camera của Apple khi đó chỉ hiện màn đen).
    @MainActor
    static func authorize() async -> Bool {
        if FakeCamera.isOn { return true }
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: return true
        case .notDetermined: return await AVCaptureDevice.requestAccess(for: .video)
        default: return false
        }
    }

    private struct ApplePicker: UIViewControllerRepresentable {
        let onFinish: (PhoneShot?) -> Void

        func makeCoordinator() -> Coordinator { Coordinator(onFinish: onFinish) }

        func makeUIViewController(context: Context) -> UIImagePickerController {
            let picker = UIImagePickerController()
            picker.sourceType = .camera
            picker.cameraCaptureMode = .photo
            picker.delegate = context.coordinator
            return picker
        }

        func updateUIViewController(_ controller: UIImagePickerController, context: Context) {}

        final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
            let onFinish: (PhoneShot?) -> Void

            init(onFinish: @escaping (PhoneShot?) -> Void) { self.onFinish = onFinish }

            func imagePickerController(_ picker: UIImagePickerController,
                                       didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
                onFinish((info[.originalImage] as? UIImage).map(PhoneShot.camera))
            }

            func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { onFinish(nil) }
        }
    }
}

/// Ảnh đã chụp hay đã chọn, chờ vào đợt chụp (`PhoneModel.shoot(with:)`): ảnh camera của Apple (điểm ảnh kèm hướng chụp)
/// hay file ảnh từ Ảnh.
enum PhoneShot: @unchecked Sendable {
    case camera(UIImage)
    case file(Data)

    /// Ảnh đứng đúng chiều dạng JPEG cho bộ cắt. Ảnh camera được vẽ lại theo hướng chụp và nén nhẹ (0,95): bộ cắt đọc lại
    /// từ điểm ảnh nên giữ gần như trọn chi tiết. Giữ đúng bước nén này: bộ cắt nhạy với khác biệt điểm ảnh rất nhỏ ở ảnh
    /// khó (thử đưa thẳng điểm ảnh 15/11/2026: 28/30 ảnh thật ra như cũ, 2 ảnh lệch mép 3–4 %, một tốt hơn một kém hơn).
    /// Nặng: gọi ở hàng đợi nền.
    func jpegData() -> Data? {
        switch self {
        case .file(let data):
            return data
        case .camera(let image):
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1
            let upright = UIGraphicsImageRenderer(size: image.size, format: format).image { _ in image.draw(at: .zero) }
            return upright.jpegData(compressionQuality: 0.95)
        }
    }
}

/// Ảnh mẫu thay camera trên Simulator và khi thử: thư mục ảnh ở `SMARTDOC_FAKE_CAMERA`, lấy lần lượt theo tên.
enum FakeCamera {
    static let shots: [URL]? = {
        guard let path = ProcessInfo.processInfo.environment["SMARTDOC_FAKE_CAMERA"] else { return nil }
        let folder = URL(fileURLWithPath: path, isDirectory: true)
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        return files.filter { ["jpg", "jpeg", "heic", "png"].contains($0.pathExtension.lowercased()) }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
    }()
    nonisolated(unsafe) private static var index = 0

    static var isOn: Bool { shots != nil }

    /// Ảnh sẽ được "chụp" kế tiếp.
    static var next: URL? {
        guard let shots, !shots.isEmpty else { return nil }
        return shots[index % shots.count]
    }

    /// "Chụp" ảnh kế tiếp.
    static func take() -> Data? {
        guard let url = next else { return nil }
        index += 1
        return try? Data(contentsOf: url)
    }

    #if DEBUG
    /// Thử vòng chụp liên tục không cần chạm (bản Debug): `SMARTDOC_FAKE_AUTOSHOOT=<giây>` tự bấm chụp sau chừng ấy giây
    /// mỗi lần camera giả mở, tới khi đã chụp hết ảnh trong thư mục một lượt.
    static var autoShootDelay: Double? {
        guard let shots, index < shots.count,
              let text = ProcessInfo.processInfo.environment["SMARTDOC_FAKE_AUTOSHOOT"] else { return nil }
        return Double(text)
    }
    #endif
}

/// Màn thay camera của Apple khi chạy ảnh mẫu: hiện ảnh sẽ chụp, nút chụp và Hủy.
private struct FakeCameraView: View {
    let onFinish: (PhoneShot?) -> Void

    var body: some View {
        VStack(spacing: 16) {
            HStack {
                Button("Hủy") { onFinish(nil) }
                Spacer()
                Text("Ảnh mẫu").foregroundStyle(.secondary)
            }
            .padding(.horizontal)
            if let url = FakeCamera.next, let image = UIImage(contentsOfFile: url.path) {
                Image(uiImage: image).resizable().scaledToFit().frame(maxHeight: .infinity)
            } else {
                Spacer()
            }
            Button(action: shoot) {
                Circle().stroke(.white, lineWidth: 4).frame(width: 74, height: 74)
                    .overlay(Circle().fill(.white).frame(width: 62, height: 62))
            }
            .accessibilityLabel("Chụp")
        }
        #if DEBUG
        .task {
            guard let delay = FakeCamera.autoShootDelay else { return }
            try? await Task.sleep(for: .seconds(delay))
            if !Task.isCancelled { shoot() }
        }
        #endif
        .padding(.vertical)
        .background(Color.black.ignoresSafeArea())
        .foregroundStyle(.white)
        .preferredColorScheme(.dark)
    }

    /// Đi đúng đường của ảnh camera thật: điểm ảnh kèm hướng, không phải file.
    private func shoot() {
        onFinish(FakeCamera.take().flatMap(UIImage.init(data:)).map(PhoneShot.camera))
    }
}
