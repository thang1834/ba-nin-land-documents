import PDFKit
import SmartDocCore
import SwiftUI
import UIKit

/// Hộp in của iOS cho tờ đơn: giấy A4, khổ dọc, không co giãn (trang căn cước in thẻ đúng cỡ thật).
@MainActor
final class FormPrinter: NSObject, UIPrintInteractionControllerDelegate {
    static let shared = FormPrinter()

    /// A4 tính bằng điểm.
    nonisolated static let a4 = CGSize(width: 595.28, height: 841.89)

    /// Mở màn xem lại của app (in qua Mac hay thẳng tới máy in Wi-Fi); "Máy in khác…" trên màn đó mở hộp in iOS.
    func print(_ data: Data, title: String) {
        PrintReview.present(data, title: title, twoSided: nil) { [weak self] in self?.showDialog(data, title: title) }
    }

    private func showDialog(_ data: Data, title: String) {
        let controller = UIPrintInteractionController.shared
        let info = UIPrintInfo(dictionary: nil)
        info.outputType = .general
        info.jobName = title
        info.orientation = .portrait
        controller.printInfo = info
        controller.printingItem = data
        controller.delegate = self
        controller.present(animated: true) { _, _, error in
            if let error { PhoneModel.shared.say(error.localizedDescription, tone: .problem) }
        }
    }

    nonisolated func printInteractionController(_ controller: UIPrintInteractionController,
                                                choosePaper paperList: [UIPrintPaper]) -> UIPrintPaper {
        UIPrintPaper.bestPaper(forPageSize: Self.a4, withPapersFrom: paperList)
    }
}

/// Xem tờ đơn như sẽ in (kèm chữ ký và trang căn cước), rồi in hay chia sẻ file PDF.
struct FormPreviewView: View {
    let route: FormRoute
    @ObservedObject private var model = FormModel.shared
    @Environment(\.dismiss) private var dismiss
    @State private var pdf: Data?
    @State private var file: URL?
    @State private var problem: String?

    var body: some View {
        NavigationStack {
            Group {
                if let pdf {
                    FormPDFView(data: pdf).ignoresSafeArea(edges: .bottom)
                } else if let problem {
                    ContentUnavailableView("Chưa dựng được tờ đơn", systemImage: "exclamationmark.triangle",
                                           description: Text(problem))
                } else {
                    ProgressView()
                }
            }
            .navigationTitle(title.name)
            .navigationBarTitleDisplayMode(.inline)
            .modifier(FormPreviewSubtitle(text: title.code))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                ToolbarItemGroup(placement: .primaryAction) {
                    if let file {
                        ShareLink(item: file) { Image(systemName: "square.and.arrow.up") }
                            .accessibilityLabel("Chia sẻ PDF")
                    }
                    Button {
                        dismiss()
                        // Hộp in mở sau khi màn xem đã đóng hẳn.
                        Task {
                            try? await Task.sleep(for: .milliseconds(400))
                            model.print(route)
                        }
                    } label: { Image(systemName: "printer") }
                        .accessibilityLabel("In đơn")
                        .disabled(pdf == nil || model.printing)
                }
            }
        }
        .task { await build() }
    }

    /// Họ tên người kê khai làm tiêu đề như màn sửa đơn (mã dài "CHUACOGIAY_…" bị cắt giữa chừng trên thanh); mã xuống dòng
    /// phụ trên iOS 26+. Chưa gõ tên thì tiêu đề là mã, chưa có mã nữa thì "Đơn".
    private var title: (name: String, code: String?) {
        let form = model.record(route)?.form
        let name = LandForm.tidy(form?.form.fullName ?? "")
        let code = form?.code
        if name.isEmpty { return (code ?? "Đơn", nil) }
        return (name, code)
    }

    private func build() async {
        switch await model.composePDF(route) {
        case .success(let data):
            pdf = data
            let name = (model.record(route).map(FormModel.title(of:)) ?? "Don") + ".pdf"
            let url = FileManager.default.temporaryDirectory.appendingPathComponent(name)
            if (try? data.write(to: url, options: .atomic)) != nil { file = url }
        case .failure(let error):
            problem = error.localizedDescription
        }
    }
}

/// Mã đơn dưới tên người trên thanh tiêu đề (iOS 26+); bản cũ chỉ có tên.
private struct FormPreviewSubtitle: ViewModifier {
    let text: String?

    func body(content: Content) -> some View {
        if #available(iOS 26.0, *), let text {
            content.navigationSubtitle(text)
        } else {
            content
        }
    }
}

/// Khung xem PDF của PDFKit, cuộn liền các trang.
struct FormPDFView: UIViewRepresentable {
    let data: Data

    func makeUIView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.displayMode = .singlePageContinuous
        view.displayDirection = .vertical
        view.backgroundColor = .secondarySystemBackground
        view.document = PDFDocument(data: data)
        return view
    }

    func updateUIView(_ view: PDFView, context: Context) {}
}
