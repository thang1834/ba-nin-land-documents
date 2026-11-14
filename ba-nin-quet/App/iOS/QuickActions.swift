import PhotosUI
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Việc chung của nút chụp giữa thanh dưới và menu "…" của khu Scan, khu Đơn: quét sổ, chụp căn cước làm đơn, nhập ảnh,
/// nhập tệp, nhập đơn PDF, kiểm lô cũ. Giữ luôn khu đang mở, vì có việc phải đổi khu (làm đơn thì sang khu Đơn, quét thì
/// về khu Scan để thấy hồ sơ vừa vào).
@MainActor
final class QuickActions: ObservableObject {
    static let shared = QuickActions()

    /// Chọn gì trong Tệp, để làm gì. Một bảng Tệp cho cả app (`quickActionPickers`).
    enum FilePick {
        /// Ảnh, PDF thành hồ sơ mới của lô quét hôm nay.
        case scanFiles
        /// Đơn có sẵn (PDF) vào khu Đơn (`PhoneImports.importForms`).
        case formPDFs
        /// Một lô cũ (ZIP hay thư mục) để kiểm tra (`PhoneImports.check`).
        case oldLot
        /// Dữ liệu cũ (ZIP hay thư mục) chép vào thư viện (`PhoneImports.importOldData`).
        case oldData

        var types: [UTType] {
            switch self {
            case .scanFiles: [.pdf, .image]
            case .formPDFs: [.pdf]
            case .oldLot, .oldData: [.zip, .folder]
            }
        }

        var multiple: Bool { self == .scanFiles || self == .formPDFs }
    }

    @Published var tab: AppTab = .scan
    /// Lô đang mở trong từng khu (màn một lô): nút chụp giữa thanh dưới chụp vào đúng lô này thay vì lô hôm nay.
    @Published private(set) var openLot: [AppTab: UUID] = [:]
    /// Lần xin tạo lô đơn mới từ nút chụp giữ lâu: khu Đơn mở hộp đặt tên lô.
    @Published private(set) var newFormLotAsked = 0
    /// Lần chạm lại khu đang mở trên thanh dưới: khu đó về màn gốc, như chạm lại tab của iOS.
    @Published private(set) var reselected = Reselect(tab: .scan, count: 0)
    @Published var pickingPhotos = false
    /// Bảng Tệp đang mở cho việc này; nil khi đóng.
    @Published var filePick: FilePick?
    /// Việc của lần mở bảng Tệp gần nhất: bảng đóng (đặt `filePick` về nil) trước khi trả file đã chọn.
    private(set) var lastPick: FilePick = .scanFiles
    /// Số lượt đang lấy ảnh từ Ảnh (trước khi `PhoneModel` nhận nhập), để khu Scan quay vòng chờ ngay khi chọn xong.
    @Published private(set) var gathering = 0

    private var phone: PhoneModel { .shared }

    struct Reselect: Equatable {
        let tab: AppTab
        let count: Int
    }

    func reselect(_ tab: AppTab) {
        reselected = Reselect(tab: tab, count: reselected.count + 1)
    }

    /// Màn một lô hiện ra (`id`) hay rời đi (nil, chỉ xóa khi vẫn là lô đó).
    func lotOpened(_ id: UUID?, in area: AppTab, leaving: UUID? = nil) {
        if let id {
            openLot[area] = id
        } else if openLot[area] == leaving {
            openLot[area] = nil
        }
    }

    func askNewFormLot() {
        tab = .forms
        newFormLotAsked += 1
    }

    // MARK: Chụp

    /// Hồ sơ mới trong lô quét hôm nay. Về khu Scan: đóng camera là thấy lô hôm nay trên cùng.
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

    /// Mở bảng Tệp cho một việc.
    func pick(_ purpose: FilePick) {
        lastPick = purpose
        filePick = purpose
    }

    /// File vừa chọn trong Tệp, theo việc của lần mở bảng.
    func picked(_ urls: [URL]) {
        guard !urls.isEmpty else { return }
        switch lastPick {
        case .scanFiles: importFiles(urls)
        case .formPDFs:
            // Sang khu Đơn: thẻ "Nhập đơn PDF" đếm số file đã xong, đơn mới hiện trong danh sách.
            tab = .forms
            PhoneImports.shared.importForms(urls)
        case .oldLot: PhoneImports.shared.check(urls[0])
        case .oldData: PhoneImports.shared.importOldData(urls[0])
        }
    }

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
    /// Bảng chọn Ảnh và Tệp của `QuickActions`, và bảng kết quả kiểm lô cũ, nhập dữ liệu cũ của `PhoneImports`. Gắn một
    /// lần ở gốc app, nên bảng kết quả hiện ở khu nào cũng được (kể cả khi mở PDF từ app khác).
    func quickActionPickers() -> some View {
        modifier(QuickActionPickers())
    }
}

private struct QuickActionPickers: ViewModifier {
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var imports = PhoneImports.shared
    @State private var photoItems: [PhotosPickerItem] = []

    func body(content: Content) -> some View {
        let pick = actions.filePick ?? actions.lastPick
        content
            .photosPicker(isPresented: $actions.pickingPhotos, selection: $photoItems, selectionBehavior: .ordered,
                          matching: .images, preferredItemEncoding: .current)
            .onChange(of: photoItems) { _, items in
                guard !items.isEmpty else { return }
                photoItems = []
                actions.importPhotos(items)
            }
            // Một bảng Tệp cho mọi việc: nhiều `fileImporter` gắn cùng chỗ thì chỉ cái cuối mở được.
            .fileImporter(isPresented: Binding(get: { actions.filePick != nil }, set: { if !$0 { actions.filePick = nil } }),
                          allowedContentTypes: pick.types, allowsMultipleSelection: pick.multiple) { result in
                switch result {
                case .success(let urls): actions.picked(urls)
                case .failure(let error): PhoneModel.shared.show(error)
                }
            }
            .sheet(item: $imports.sheet, onDismiss: { imports.sheetClosed() }) { sheet in
                ImportSheetView(sheet: sheet)
            }
    }
}
