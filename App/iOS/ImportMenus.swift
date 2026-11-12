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
                        Label {
                            Text("Nhập đơn từ PDF")
                            Text("In từ trang Nhập đơn, hoặc do app xuất")
                        } icon: {
                            Image(systemName: "square.and.arrow.down")
                        }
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

/// Nút "…" trên thanh của khu Quét: kiểm tra lô cũ, nhập dữ liệu cũ, xem dữ liệu đã nhập. Cả hai việc nhận một ZIP hay một
/// thư mục trong Tệp. Đang mở lô hay đang nhập thì nút thành vòng chờ.
struct ScanImportMenu: View {
    private enum Purpose { case check, oldData }

    @ObservedObject private var imports = PhoneImports.shared
    @State private var picking = false
    @State private var purpose = Purpose.check

    var body: some View {
        ZStack {
            if imports.opening {
                ProgressView()
                    .accessibilityLabel("Đang mở lô để kiểm tra")
            } else if let progress = imports.libraryProgress {
                HStack(spacing: 6) {
                    ProgressView()
                    Text(progress, format: .percent.precision(.fractionLength(0)))
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("Đang nhập dữ liệu cũ, \(Int(progress * 100)) phần trăm")
            } else {
                menu
            }
        }
        .fileImporter(isPresented: $picking, allowedContentTypes: [.zip, .folder], allowsMultipleSelection: false) { result in
            switch result {
            case .success(let urls):
                guard let url = urls.first else { return }
                switch purpose {
                case .check: imports.check(url)
                case .oldData: imports.importOldData(url)
                }
            case .failure(let error):
                PhoneModel.shared.show(error)
            }
        }
        .sheet(item: $imports.sheet, onDismiss: { imports.sheetClosed() }) { sheet in
            ImportSheetView(sheet: sheet)
        }
    }

    private var menu: some View {
        Menu {
            Button { pick(.check) } label: {
                Label {
                    Text("Kiểm tra lô cũ")
                    Text("ZIP hoặc thư mục: thiếu cặp, tên sai, số trang lạ")
                } icon: {
                    Image(systemName: "doc.text.magnifyingglass")
                }
            }
            Button { pick(.oldData) } label: {
                Label {
                    Text("Nhập dữ liệu cũ")
                    Text("Chép PDF vào máy, bỏ bản trùng")
                } icon: {
                    Image(systemName: "tray.and.arrow.down")
                }
            }
            if !imports.libraryLots.isEmpty {
                Divider()
                Button { imports.sheet = .library } label: {
                    Label {
                        Text("Dữ liệu đã nhập")
                        Text("\(imports.libraryLots.count) lô")
                    } icon: {
                        Image(systemName: "archivebox")
                    }
                }
            }
        } label: {
            Image(systemName: moreSymbol)
        }
        .accessibilityLabel("Lệnh khác")
    }

    private func pick(_ next: Purpose) {
        purpose = next
        picking = true
    }
}
