import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Biểu tượng "…" của nút lệnh phụ: iOS 26 vẽ nền kính quanh nút trên thanh, nên chỉ cần ba chấm.
private var moreSymbol: String {
    if #available(iOS 26.0, *) { return "ellipsis" }
    return "ellipsis.circle"
}

/// Nút "…" trên thanh của khu Đơn: nhập đơn PDF có sẵn từ Tệp. Đang nhập thì nút thành vòng chờ kèm số file đã xong.
struct FormImportMenu: View {
    @ObservedObject private var imports = PhoneImports.shared
    @State private var picking = false

    var body: some View {
        ZStack {
            if let progress = imports.formProgress {
                HStack(spacing: 6) {
                    ProgressView()
                    Text("\(progress.done)/\(progress.total)")
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("Đang nhập đơn, xong \(progress.done) trên \(progress.total) file")
            } else {
                Menu {
                    Button { picking = true } label: {
                        Label("Nhập đơn từ PDF", systemImage: "square.and.arrow.down")
                    }
                } label: {
                    Image(systemName: moreSymbol)
                }
                .accessibilityLabel("Lệnh khác")
            }
        }
        .fileImporter(isPresented: $picking, allowedContentTypes: [.pdf], allowsMultipleSelection: true) { result in
            switch result {
            case .success(let urls): imports.importForms(urls)
            case .failure(let error): PhoneModel.shared.show(error)
            }
        }
    }
}
