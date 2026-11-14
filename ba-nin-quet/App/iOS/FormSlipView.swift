import PhotosUI
import SmartDocCore
import SwiftUI
import UIKit

/// Màn "Đọc phiếu bằng AI": chụp ảnh (app tự cắt, nắn thẳng tờ phiếu) hay chọn ảnh phiếu kê thửa, AI đọc ngay khi đã
/// có khóa, rồi các dòng đọc được hiện ra để sửa trước khi đưa vào bảng thửa của đơn. Mở ra là vào thẳng camera.
struct FormSlipSheet: View {
    @ObservedObject var draft: FormDraft
    @StateObject private var model = FormSlipModel()
    @Environment(\.dismiss) private var dismiss
    @State private var scanning = false
    @State private var photo: PhotosPickerItem?
    @State private var asksHow = false
    @State private var zoomed = false
    /// Đã tự mở camera trong lần mở màn này.
    @State private var autoOpened = false

    var body: some View {
        NavigationStack {
            List {
                pictureSection
                noKeySection
                statusSection
                if !model.rows.isEmpty { resultSection }
            }
            // Về từ trang Cài đặt AI (thêm, đổi khóa): đọc lại khóa đã lưu.
            .onAppear { model.reloadSettings() }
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
                        .disabled(model.rows.isEmpty || model.isReading || model.isPreparing)
                }
            }
            .confirmationDialog("Bảng thửa đã có dòng", isPresented: $asksHow, titleVisibility: .visible) {
                Button("Thêm vào cuối") { deliver(replacing: false) }
                Button("Thay các dòng đang có", role: .destructive) { deliver(replacing: true) }
            }
            .fullScreenCover(isPresented: $scanning) {
                SystemCamera { data in
                    scanning = false
                    // Cắt, nắn, xoay, làm rõ như trang quét; làm rõ theo Cài đặt › Làm rõ khi chụp.
                    if let data {
                        model.load(photo: data, enhancement: PhoneModel.shared.autoEnhance
                            ? PageEnhancement.standard(for: .gcn) : nil)
                    }
                }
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
                VisionWarmUp.start()
                // Mở ra là để chụp phiếu: vào thẳng camera khi đã có khóa (chưa có khóa thì nhập khóa trước). Chỉ một lần
                // mỗi lần mở: đóng camera làm màn này hiện lại, mở lại camera lúc ấy là nhốt người dùng trong camera.
                try? await Task.sleep(for: .milliseconds(450))
                guard !Task.isCancelled, !autoOpened else { return }
                autoOpened = true
                if model.picture == nil, !model.isPreparing, model.hasKey, SystemCamera.isAvailable { scanning = true }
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
                if SystemCamera.isAvailable {
                    Button { scanning = true } label: { Image(systemName: "camera") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Chụp phiếu")
                }
                PhotosPicker(selection: $photo, matching: .images) { Image(systemName: "photo.on.rectangle") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Chọn ảnh phiếu")
                Spacer()
            }
            .font(.title2)
            .disabled(model.isReading || model.isPreparing)
        } footer: {
            // Ảnh có thông tin người dân rời máy: nói rõ, nhưng không cần kể AI hay model nào (xem ở Cài đặt).
            if model.hasKey { Text("Ảnh phiếu được gửi tới AI để đọc.") }
        }
    }

    // MARK: AI

    /// Chưa có khóa AI: một dòng mở thẳng Cài đặt › Đọc phiếu bằng AI. Chọn AI, model, khóa chỉ ở đó, màn này không lặp lại.
    @ViewBuilder private var noKeySection: some View {
        if !model.hasKey {
            Section {
                NavigationLink { FormSettingsView(part: .ai) } label: {
                    Label {
                        Text("Chưa có khóa AI để đọc phiếu")
                    } icon: {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    }
                }
            } footer: {
                Text("Thêm khóa ở Cài đặt › Đọc phiếu bằng AI.")
            }
        }
    }

    // MARK: Trạng thái

    @ViewBuilder private var statusSection: some View {
        let failed: String? = { if case .failed(let message) = model.phase { return message } else { return nil } }()
        if model.isPreparing || model.isReading || failed != nil || model.suggestsStronger
            || (model.picture != nil && model.hasKey) {
            Section {
                if model.isPreparing {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text("Đang cắt, nắn ảnh phiếu…").foregroundStyle(.secondary)
                    }
                } else if model.isReading {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text(model.lane == .cellular ? "Đang đọc phiếu qua 4G…" : "Đang đọc phiếu…")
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
                            Label("Đọc lại kỹ hơn", systemImage: "sparkles")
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
