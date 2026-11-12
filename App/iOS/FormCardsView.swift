import PencilKit
import PhotosUI
import SmartDocCore
import SwiftUI
import UIKit

/// Ảnh nhỏ của trang GT và chữ ký cho dải ba ô của đơn. Nhớ theo file và cách hiện, nên xoay hay chụp lại là dựng lại.
@MainActor
final class FormThumbnails: ObservableObject {
    static let shared = FormThumbnails()

    @Published private var images: [String: UIImage] = [:]
    private var loading: Set<String> = []

    private func remember(_ key: String, _ image: UIImage?) {
        loading.remove(key)
        guard let image else { return }
        if images.count > 60 { images.removeAll() }
        images[key] = image
    }

    func card(batchID: UUID, page: PageRecord) -> UIImage? {
        let key = "\(page.id)|\(page.file)|\(page.rotation)|\(page.enhancement?.rawValue ?? "")"
        if let image = images[key] { return image }
        guard loading.insert(key).inserted else { return nil }
        Task {
            let url = await PhoneModel.shared.store.pageURL(batchID: batchID, page: page)
            let rotation = page.rotation, enhancement = page.enhancement
            let data = await Task.detached(priority: .utility) {
                PhoneLinkThumbnail.jpeg(fileURL: url, rotation: rotation, enhancement: enhancement)
            }.value
            remember(key, data.flatMap(UIImage.init(data:)))
        }
        return nil
    }

    func signature(batchID: UUID, record: CaseRecord) -> UIImage? {
        guard let name = record.form?.signature else { return nil }
        let key = "ky|\(name)"
        if let image = images[key] { return image }
        guard loading.insert(key).inserted else { return nil }
        Task {
            let url = await PhoneModel.shared.store.signatureURL(batchID: batchID, record: record)
            let data = await Task.detached(priority: .utility) { url.flatMap { try? Data(contentsOf: $0) } }.value
            remember(key, data.flatMap(UIImage.init(data:)))
        }
        return nil
    }
}

/// Ba ô của đơn: mặt trước, mặt sau căn cước (hai trang GT đầu của hồ sơ) và chữ ký. Ô thẻ trống chạm là mở camera (chụp
/// liền hai mặt); ô có ảnh chạm để chụp lại, chọn ảnh khác hay xóa. Nút ảnh lấy một hay hai mặt thẻ từ Ảnh.
struct FormCardsSection: View {
    let route: FormRoute
    let record: CaseRecord
    let onSign: () -> Void
    @ObservedObject private var model = FormModel.shared
    @ObservedObject private var thumbnails = FormThumbnails.shared
    @State private var picked: [PhotosPickerItem] = []
    @State private var single: PhotosPickerItem?
    @State private var singleSide: FormCardSide = .front
    @State private var picksSingle = false
    @State private var removing: FormCardSide?
    @State private var removesSignature = false

    private static let height: CGFloat = 58
    private static let width: CGFloat = height * 85.6 / 54

    var body: some View {
        let cards = model.cards(of: record)
        Section {
            strip(cards)
        }
    }

    // Các hộp chọn ảnh, hỏi xóa gắn vào hàng (không gắn vào Section: Section rải modifier xuống từng dòng).
    private func strip(_ cards: [FormCardSide: PageRecord]) -> some View {
        HStack(spacing: 10) {
            cardSlot(.front, page: cards[.front])
            cardSlot(.back, page: cards[.back])
            signatureSlot
            Spacer(minLength: 0)
            if model.isReceiving(record.id) {
                ProgressView().accessibilityLabel("Đang đọc thẻ")
            }
            PhotosPicker(selection: $picked, maxSelectionCount: 2, matching: .images) {
                Image(systemName: "photo.on.rectangle").imageScale(.large)
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("Chọn ảnh căn cước")
        }
        .padding(.vertical, 2)
        .onChange(of: picked) { _, items in
            guard !items.isEmpty else { return }
            picked = []
            take(items, cards: cards)
        }
        .photosPicker(isPresented: $picksSingle, selection: $single, matching: .images)
        .onChange(of: single) { _, item in
            guard let item else { return }
            single = nil
            let side = singleSide
            Task {
                guard let data = try? await item.loadTransferable(type: Data.self) else { return }
                await model.receiveCard(side, data: data, route: route)
            }
        }
        .confirmationDialog(removing.map { "Xóa ảnh \($0.title.lowercased())?" } ?? "",
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                            titleVisibility: .visible, presenting: removing) { side in
            Button("Xóa ảnh", role: .destructive) { model.removeCard(side, route: route) }
        }
        .confirmationDialog("Bỏ chữ ký của đơn này?", isPresented: $removesSignature, titleVisibility: .visible) {
            Button("Bỏ chữ ký", role: .destructive) { model.removeSignature(route) }
        }
    }

    /// Ảnh chọn từ Ảnh: hai ảnh là mặt trước rồi mặt sau; một ảnh vào mặt còn trống (cả hai đã có thì thay mặt trước).
    private func take(_ items: [PhotosPickerItem], cards: [FormCardSide: PageRecord]) {
        let sides: [FormCardSide]
        if items.count >= 2 {
            sides = [.front, .back]
        } else {
            sides = [cards[.front] == nil ? .front : cards[.back] == nil ? .back : .front]
        }
        Task {
            for (item, side) in zip(items, sides) {
                guard let data = try? await item.loadTransferable(type: Data.self) else { continue }
                await model.receiveCard(side, data: data, route: route)
            }
        }
    }

    private func frame<Content: View>(@ViewBuilder _ content: () -> Content) -> some View {
        content()
            .frame(width: Self.width, height: Self.height)
            .background(Color.white)
            .clipShape(RoundedRectangle(cornerRadius: 6))
            .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.3)))
    }

    private func empty(_ symbol: String) -> some View {
        Image(systemName: symbol)
            .imageScale(.large)
            .foregroundStyle(.secondary)
            .frame(width: Self.width, height: Self.height)
            .background(RoundedRectangle(cornerRadius: 6)
                .strokeBorder(Color.secondary.opacity(0.45), style: StrokeStyle(lineWidth: 1, dash: [4])))
            .contentShape(Rectangle())
    }

    @ViewBuilder private func cardSlot(_ side: FormCardSide, page: PageRecord?) -> some View {
        if let page {
            Menu {
                Button { model.startCardCamera(route, replacing: page) } label: { Label("Chụp lại", systemImage: "camera") }
                Button {
                    singleSide = side
                    picksSingle = true
                } label: { Label("Chọn ảnh khác", systemImage: "photo") }
                Button(role: .destructive) { removing = side } label: { Label("Xóa ảnh", systemImage: "trash") }
            } label: {
                frame {
                    if let image = thumbnails.card(batchID: route.batchID, page: page) {
                        Image(uiImage: image).resizable().scaledToFit()
                    } else {
                        ProgressView()
                    }
                }
            }
            .buttonStyle(.borderless)
            .accessibilityLabel(side.title)
        } else {
            Button { model.startCardCamera(route) } label: {
                empty(side == .front ? "person.text.rectangle" : "rectangle.and.text.magnifyingglass")
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("Chụp \(side.title.lowercased()) căn cước")
        }
    }

    @ViewBuilder private var signatureSlot: some View {
        if record.form?.signature != nil {
            Menu {
                Button(action: onSign) { Label("Ký lại", systemImage: "signature") }
                Button(role: .destructive) { removesSignature = true } label: { Label("Bỏ chữ ký", systemImage: "trash") }
            } label: {
                frame {
                    if let image = thumbnails.signature(batchID: route.batchID, record: record) {
                        Image(uiImage: image).resizable().scaledToFit().padding(5)
                    } else {
                        ProgressView()
                    }
                }
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("Chữ ký")
        } else {
            Button(action: onSign) { empty("signature") }
                .buttonStyle(.borderless)
                .accessibilityLabel("Ký tên")
        }
    }
}

// MARK: Chữ ký

/// Khung ký bằng ngón tay hay bút: nét đen trên nền trắng; Lưu thì nét được chuẩn hóa và cắt sát như chữ ký từ điện thoại.
struct FormSignatureSheet: View {
    let route: FormRoute
    @Environment(\.dismiss) private var dismiss
    @State private var canvas = PKCanvasView()
    @State private var hasInk = false
    @State private var saving = false

    var body: some View {
        NavigationStack {
            FormSignatureCanvas(canvas: canvas, hasInk: $hasInk)
                .background(Color.white)
                .clipShape(RoundedRectangle(cornerRadius: 10))
                .overlay(alignment: .bottom) {
                    Rectangle().fill(Color.secondary.opacity(0.4)).frame(height: 1).padding(.horizontal, 24).padding(.bottom, 56)
                }
                .padding(16)
                .navigationTitle("Chữ ký")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button { dismiss() } label: { Image(systemName: "xmark") }
                            .accessibilityLabel("Đóng")
                    }
                    ToolbarItemGroup(placement: .confirmationAction) {
                        Button {
                            canvas.drawing = PKDrawing()
                            hasInk = false
                        } label: { Image(systemName: "eraser") }
                            .accessibilityLabel("Ký lại")
                            .disabled(!hasInk || saving)
                        if saving {
                            ProgressView()
                        } else {
                            Button(action: save) { Image(systemName: "checkmark") }
                                .accessibilityLabel("Lưu chữ ký")
                                .fontWeight(.semibold)
                                .disabled(!hasInk)
                        }
                    }
                }
        }
        .interactiveDismissDisabled(hasInk)
    }

    private func save() {
        let drawing = canvas.drawing
        guard !drawing.bounds.isEmpty else { return }
        var image = UIImage()
        // Nét đen kể cả khi máy đang ở chế độ tối (PencilKit đổi màu nét theo giao diện).
        UITraitCollection(userInterfaceStyle: .light).performAsCurrent {
            image = drawing.image(from: drawing.bounds.insetBy(dx: -12, dy: -12), scale: 3)
        }
        guard let png = image.pngData() else { return }
        saving = true
        Task {
            let done = await FormModel.shared.setSignature(png, route: route)
            saving = false
            if done { dismiss() }
        }
    }
}

struct FormSignatureCanvas: UIViewRepresentable {
    let canvas: PKCanvasView
    @Binding var hasInk: Bool

    func makeCoordinator() -> Coordinator { Coordinator(hasInk: $hasInk) }

    func makeUIView(context: Context) -> PKCanvasView {
        canvas.drawingPolicy = .anyInput
        canvas.tool = PKInkingTool(.pen, color: .black, width: 5)
        canvas.backgroundColor = .white
        canvas.isOpaque = true
        canvas.overrideUserInterfaceStyle = .light
        canvas.delegate = context.coordinator
        return canvas
    }

    func updateUIView(_ view: PKCanvasView, context: Context) {}

    final class Coordinator: NSObject, PKCanvasViewDelegate {
        var hasInk: Binding<Bool>

        init(hasInk: Binding<Bool>) { self.hasInk = hasInk }

        func canvasViewDrawingDidChange(_ canvasView: PKCanvasView) {
            hasInk.wrappedValue = !canvasView.drawing.strokes.isEmpty
        }
    }
}
