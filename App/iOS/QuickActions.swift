import PhotosUI
import SmartDocCore
import SwiftUI

/// Việc chung của nút camera giữa thanh dưới, lưới nút ở Trang chủ và các thẻ đầu khu Đơn: quét sổ, chụp căn cước làm đơn,
/// nhập ảnh, nhập tệp. Giữ luôn khu đang mở, vì có việc phải đổi khu (làm đơn thì sang khu Đơn, quét thì về Trang chủ để
/// thấy hồ sơ vừa vào).
@MainActor
final class QuickActions: ObservableObject {
    static let shared = QuickActions()

    @Published var tab: AppTab = .scan
    @Published var pickingPhotos = false
    @Published var pickingFiles = false
    /// Số lượt đang lấy ảnh từ Ảnh (trước khi `PhoneModel` nhận nhập), để Trang chủ quay vòng chờ ngay khi chọn xong.
    @Published private(set) var gathering = 0

    // MARK: Chỗ nối cho các nhánh làm song song
    //
    // Nil: nút tương ứng ở Trang chủ (và thẻ Nhập đơn PDF ở khu Đơn) mờ đi, bấm không được. Gán việc thật vào đây là nút
    // sáng lên, không phải sửa giao diện.

    /// In giấy tờ (nút "In giấy tờ" ở Trang chủ).
    @Published var printDocuments: (@MainActor () -> Void)?
    /// Kiểm lô cũ (nút "Kiểm lô cũ" ở Trang chủ).
    @Published var checkOldLot: (@MainActor () -> Void)?
    /// Nhập đơn từ PDF (nút "Nhập đơn PDF" ở Trang chủ và thẻ cùng tên ở khu Đơn).
    @Published var importFormPDF: (@MainActor () -> Void)?

    private var phone: PhoneModel { .shared }

    // MARK: Chụp

    /// Hồ sơ mới trong lô quét hôm nay. Về Trang chủ: đóng camera là thấy hồ sơ vừa chụp trên cùng Gần đây.
    func scanBook() {
        tab = .scan
        phone.startScanning()
    }

    /// Đơn mới trong lô đơn hôm nay, mở camera chụp căn cước luôn (người kế tiếp).
    func cardForm() {
        tab = .forms
        FormModel.shared.create(camera: true)
    }

    /// Đơn trống trong lô đơn hôm nay.
    func blankForm() {
        tab = .forms
        FormModel.shared.create()
    }

    // MARK: Nhập

    /// Ảnh chọn trong Ảnh vào một hồ sơ mới của lô hôm nay, đúng thứ tự đã chọn.
    func importPhotos(_ items: [PhotosPickerItem]) {
        tab = .scan
        gathering += 1
        Task {
            defer { gathering -= 1 }
            var images: [Data] = []
            var failed = 0
            for item in items {
                if let data = try? await item.loadTransferable(type: Data.self) {
                    images.append(data)
                } else {
                    failed += 1
                }
            }
            if failed > 0 { phone.say("Có \(failed) ảnh không lấy được từ Ảnh.", tone: .problem) }
            guard !images.isEmpty else { return }
            do {
                phone.importImages(images, to: .newCase(batchID: try await phone.todayLot().id))
            } catch {
                phone.show(error)
            }
        }
    }

    /// Ảnh và PDF chọn trong Tệp vào một hồ sơ mới của lô hôm nay.
    func importFiles(_ urls: [URL]) {
        tab = .scan
        Task {
            do {
                phone.importFiles(urls, to: .newCase(batchID: try await phone.todayLot().id))
            } catch {
                phone.show(error)
            }
        }
    }
}

extension View {
    /// Bảng chọn Ảnh và Tệp của `QuickActions`. Gắn một lần ở gốc app.
    func quickActionPickers() -> some View {
        modifier(QuickActionPickers())
    }
}

private struct QuickActionPickers: ViewModifier {
    @ObservedObject private var actions = QuickActions.shared
    @State private var photoItems: [PhotosPickerItem] = []

    func body(content: Content) -> some View {
        content
            .photosPicker(isPresented: $actions.pickingPhotos, selection: $photoItems, selectionBehavior: .ordered,
                          matching: .images, preferredItemEncoding: .current)
            .onChange(of: photoItems) { _, items in
                guard !items.isEmpty else { return }
                photoItems = []
                actions.importPhotos(items)
            }
            .fileImporter(isPresented: $actions.pickingFiles, allowedContentTypes: [.pdf, .image],
                          allowsMultipleSelection: true) { result in
                switch result {
                case .success(let urls):
                    if !urls.isEmpty { actions.importFiles(urls) }
                case .failure(let error):
                    PhoneModel.shared.show(error)
                }
            }
    }
}
