import PhotosUI
import SmartDocCore
import SwiftUI
import UIKit
import VisionKit

/// Màn "Đọc phiếu bằng AI": chụp (Quét tài liệu tự cắt, nắn thẳng tờ phiếu) hay chọn ảnh phiếu kê thửa, AI đọc ngay khi đã
/// có khóa, rồi các dòng đọc được hiện ra để sửa trước khi đưa vào bảng thửa của đơn. Mở ra là vào thẳng camera.
struct FormSlipSheet: View {
    @ObservedObject var draft: FormDraft
    @StateObject private var model = FormSlipModel()
    @Environment(\.dismiss) private var dismiss
    @State private var scanning = false
    @State private var photo: PhotosPickerItem?
    @State private var asksHow = false
    @State private var zoomed = false
    @State private var keyText = ""
    /// Đã tự mở camera trong lần mở màn này.
    @State private var autoOpened = false

    var body: some View {
        NavigationStack {
            List {
                pictureSection
                aiSection
                statusSection
                if !model.rows.isEmpty { resultSection }
            }
            .navigationTitle("Đọc phiếu")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button {
                        if draft.record.form.filledParcels.isEmpty { deliver(replacing: false) } else { asksHow = true }
                    } label: { Image(systemName: "checkmark") }
                        .accessibilityLabel("Đưa \(model.rows.count) dòng vào đơn")
                        .fontWeight(.semibold)
                        .disabled(model.rows.isEmpty || model.isReading)
                }
            }
            .confirmationDialog("Bảng thửa đã có dòng", isPresented: $asksHow, titleVisibility: .visible) {
                Button("Thêm vào cuối") { deliver(replacing: false) }
                Button("Thay các dòng đang có", role: .destructive) { deliver(replacing: true) }
            }
            .fullScreenCover(isPresented: $scanning) {
                FormSlipCamera { data in
                    scanning = false
                    if let data { model.load(image: data) }
                }
                .ignoresSafeArea()
            }
            .onChange(of: photo) { _, item in
                guard let item else { return }
                photo = nil
                Task {
                    guard let data = try? await item.loadTransferable(type: Data.self) else { return }
                    model.load(image: data)
                }
            }
            .task {
                // Tên trên Dynamic Island trong lúc AI đọc (rời app lúc chờ thì vẫn biết phiếu của ai).
                model.subject = draft.record.form.fullName
                // Mở ra là để chụp phiếu: vào thẳng camera khi đã có khóa (chưa có khóa thì nhập khóa trước). Chỉ một lần
                // mỗi lần mở: đóng camera làm màn này hiện lại, mở lại camera lúc ấy là nhốt người dùng trong camera.
                try? await Task.sleep(for: .milliseconds(450))
                guard !Task.isCancelled, !autoOpened else { return }
                autoOpened = true
                if model.picture == nil, model.hasKey, FormSlipCamera.isAvailable { scanning = true }
            }
            // Camera phủ toàn màn hình cũng làm màn này "biến mất": chỉ dừng đọc khi màn đóng thật.
            .onDisappear { if !scanning { model.cancel() } }
        }
    }

    private func deliver(replacing: Bool) {
        model.deliver(to: draft, replacing: replacing)
        dismiss()
    }

    // MARK: Ảnh

    private var pictureSection: some View {
        Section {
            if let picture = model.picture {
                Image(uiImage: picture)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: zoomed ? 640 : 260)
                    .onTapGesture { withAnimation { zoomed.toggle() } }
                    .accessibilityLabel("Ảnh phiếu kê thửa")
            }
            HStack(spacing: 28) {
                Spacer()
                if FormSlipCamera.isAvailable {
                    Button { scanning = true } label: { Image(systemName: "doc.viewfinder") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Chụp phiếu")
                }
                PhotosPicker(selection: $photo, matching: .images) { Image(systemName: "photo.on.rectangle") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Chọn ảnh phiếu")
                Spacer()
            }
            .font(.title2)
            .disabled(model.isReading)
        }
    }

    // MARK: AI

    private var aiSection: some View {
        Section {
            Picker("Nhà cung cấp", selection: $model.provider) {
                ForEach(ParcelSlipProvider.allCases) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            .accessibilityLabel("Nhà cung cấp AI")
            Picker("Model", selection: $model.modelChoice) {
                ForEach(FormModelChoice.allCases, id: \.self) { Text($0.title(model.provider)).tag($0) }
            }
            if model.modelChoice == .other {
                TextField("Tên model", text: $model.customModel, prompt: Text(model.provider.defaultModel))
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
            }
            keyRow
        } footer: {
            Text("Ảnh gửi tới \(model.provider.company) để đọc.")
        }
        .disabled(model.isReading)
    }

    @ViewBuilder private var keyRow: some View {
        if model.editsKey || !model.hasKey {
            HStack(spacing: 12) {
                SecureField("Khóa API của \(model.provider.title)", text: $keyText)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .onSubmit(saveKey)
                Button(action: saveKey) { Image(systemName: "checkmark.circle") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Lưu khóa")
                    .disabled(keyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                if let page = URL(string: "https://\(model.provider.keyPage)") {
                    Link(destination: page) { Image(systemName: "safari") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Tạo khóa ở \(model.provider.keyPage)")
                }
            }
            if let problem = model.keyProblem {
                Text(problem).font(.footnote).foregroundStyle(.red)
            }
        } else {
            HStack {
                Label("Khóa API", systemImage: "key.fill")
                Spacer()
                Button { model.editsKey = true } label: { Image(systemName: "pencil") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Đổi khóa API")
                Button(role: .destructive) { model.removeKey() } label: { Image(systemName: "trash") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Xóa khóa API")
            }
        }
    }

    private func saveKey() {
        model.saveKey(keyText)
        if model.keyProblem == nil { keyText = "" }
    }

    // MARK: Trạng thái

    @ViewBuilder private var statusSection: some View {
        let failed: String? = { if case .failed(let message) = model.phase { return message } else { return nil } }()
        if model.isReading || failed != nil || model.suggestsStronger || (model.picture != nil && model.hasKey) {
            Section {
                if model.isReading {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text(model.lane == .cellular ? "Đang đọc bằng \(model.provider.title) qua 4G…"
                            : "Đang đọc bằng \(model.provider.title)…")
                            .foregroundStyle(.secondary)
                        Spacer()
                        Button { model.cancel() } label: { Image(systemName: "stop.circle") }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Dừng đọc")
                    }
                } else {
                    if let failed {
                        Label(failed, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    }
                    if model.suggestsStronger {
                        Button { model.read(stronger: true) } label: {
                            Label("Đọc lại bằng \(model.provider.strongerModel)", systemImage: "sparkles")
                        }
                    } else if model.picture != nil, model.hasKey {
                        Button { model.read() } label: {
                            Label(model.rows.isEmpty ? "Đọc" : "Đọc lại", systemImage: "arrow.clockwise")
                        }
                    }
                }
            }
        }
    }

    // MARK: Kết quả

    private var resultSection: some View {
        Section {
            if !model.holderName.isEmpty {
                LabeledContent("Tên trên phiếu", value: model.holderName)
            }
            if !model.remarks.isEmpty {
                Label(model.remarks, systemImage: "info.circle").font(.callout).foregroundStyle(.secondary)
            }
            HStack(spacing: 8) {
                Text("#").frame(width: 24, alignment: .trailing)
                ForEach(FormColumn.allCases, id: \.self) { column in
                    Text(column.name).frame(maxWidth: .infinity, alignment: column == .area ? .trailing : .leading)
                }
            }
            .font(.caption)
            .foregroundStyle(.secondary)
            ForEach($model.rows) { $row in
                let number = (model.rows.firstIndex { $0.id == row.id } ?? 0) + 1
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 8) {
                        Text("\(number)")
                            .foregroundStyle(row.unsure ? Color.orange : .secondary)
                            .frame(width: 24, alignment: .trailing)
                        TextField("Tờ", text: $row.sheet).keyboardType(.numbersAndPunctuation)
                            .frame(maxWidth: .infinity)
                        TextField("Thửa", text: $row.number).keyboardType(.numbersAndPunctuation)
                            .frame(maxWidth: .infinity)
                        TextField("Diện tích", text: $row.area).keyboardType(.decimalPad)
                            .multilineTextAlignment(.trailing)
                            .frame(maxWidth: .infinity)
                    }
                    .font(.body.monospacedDigit())
                    if row.unsure || !row.note.isEmpty {
                        Text(row.note.isEmpty ? "Chưa chắc: đối chiếu với ảnh." : row.note)
                            .font(.caption)
                            .foregroundStyle(row.unsure ? Color.orange : .secondary)
                            .padding(.leading, 32)
                    }
                }
                .listRowBackground(row.unsure ? Color.orange.opacity(0.1) : nil)
            }
            .onDelete { model.rows.remove(atOffsets: $0) }
        }
    }
}

/// Camera chụp phiếu: Quét tài liệu của iOS (tự tìm mép, nắn thẳng) khi máy có; không thì camera thường. Trả JPEG trang đầu.
struct FormSlipCamera: UIViewControllerRepresentable {
    let onFinish: (Data?) -> Void

    static var isAvailable: Bool {
        VNDocumentCameraViewController.isSupported || UIImagePickerController.isSourceTypeAvailable(.camera)
    }

    func makeCoordinator() -> Coordinator { Coordinator(onFinish: onFinish) }

    func makeUIViewController(context: Context) -> UIViewController {
        if VNDocumentCameraViewController.isSupported {
            let scanner = VNDocumentCameraViewController()
            scanner.delegate = context.coordinator
            return scanner
        }
        let picker = UIImagePickerController()
        picker.sourceType = .camera
        picker.delegate = context.coordinator
        return picker
    }

    func updateUIViewController(_ controller: UIViewController, context: Context) {}

    final class Coordinator: NSObject, VNDocumentCameraViewControllerDelegate, UIImagePickerControllerDelegate,
        UINavigationControllerDelegate {
        let onFinish: (Data?) -> Void

        init(onFinish: @escaping (Data?) -> Void) { self.onFinish = onFinish }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFinishWith scan: VNDocumentCameraScan) {
            let image = scan.pageCount > 0 ? scan.imageOfPage(at: 0) : nil
            onFinish(image?.jpegData(compressionQuality: 0.9))
        }

        func documentCameraViewControllerDidCancel(_ controller: VNDocumentCameraViewController) { onFinish(nil) }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFailWithError error: Error) {
            onFinish(nil)
        }

        func imagePickerController(_ picker: UIImagePickerController,
                                   didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            let image = info[.originalImage] as? UIImage
            onFinish(image?.jpegData(compressionQuality: 0.9))
        }

        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { onFinish(nil) }
    }
}
