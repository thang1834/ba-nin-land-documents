import AVFoundation
import SwiftUI
import UIKit

/// Camera chụp ảnh mặc định của iOS (Chụp ảnh, như khi chụp qua mã QR): giao diện, lấy nét, đèn, phím âm lượng đều của
/// Apple, app không vẽ gì lên hình. Bấm Dùng ảnh là trả một JPEG đứng đúng chiều; app cắt, nắn, xoay sau đó. Bấm Hủy trả nil.
/// Simulator không có camera: `SMARTDOC_FAKE_CAMERA` thay bằng ảnh mẫu (`FakeCamera`).
struct SystemCamera: View {
    let onFinish: (Data?) -> Void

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
        let onFinish: (Data?) -> Void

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
            let onFinish: (Data?) -> Void

            init(onFinish: @escaping (Data?) -> Void) { self.onFinish = onFinish }

            func imagePickerController(_ picker: UIImagePickerController,
                                       didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
                guard let image = info[.originalImage] as? UIImage else { return onFinish(nil) }
                let finish = onFinish
                Task.detached(priority: .userInitiated) {
                    let data = Self.jpeg(image)
                    await MainActor.run { finish(data) }
                }
            }

            func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { onFinish(nil) }

            /// Dựng ảnh đứng theo hướng chụp (ảnh của camera mang hướng trong `imageOrientation`), nén nhẹ: bộ cắt đọc
            /// lại từ điểm ảnh nên mức 0,95 giữ gần như trọn chi tiết.
            nonisolated private static func jpeg(_ image: UIImage) -> Data? {
                let format = UIGraphicsImageRendererFormat()
                format.scale = 1
                let upright = UIGraphicsImageRenderer(size: image.size, format: format).image { _ in image.draw(at: .zero) }
                return upright.jpegData(compressionQuality: 0.95)
            }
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
}

/// Màn thay camera của Apple khi chạy ảnh mẫu: hiện ảnh sẽ chụp, nút chụp và Hủy.
private struct FakeCameraView: View {
    let onFinish: (Data?) -> Void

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
            Button { onFinish(FakeCamera.take()) } label: {
                Circle().stroke(.white, lineWidth: 4).frame(width: 74, height: 74)
                    .overlay(Circle().fill(.white).frame(width: 62, height: 62))
            }
            .accessibilityLabel("Chụp")
        }
        .padding(.vertical)
        .background(Color.black.ignoresSafeArea())
        .foregroundStyle(.white)
        .preferredColorScheme(.dark)
    }
}
