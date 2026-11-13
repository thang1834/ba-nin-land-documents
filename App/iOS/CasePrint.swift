import CoreGraphics
import SmartDocCore
import SwiftUI
import UIKit

// In giấy tờ như đem đi photo, như bản Mac (1.0.69): GCN mỗi trang một tờ A4 vừa khít trong lề, thẻ căn cước đúng cỡ thật
// (85,6 × 54 mm) và hai mặt chung một tờ A4 (`PrintLayout` của lõi). Dựng bằng chính `PrintComposer` của lõi từ các trang
// như bản xuất (xoay, làm rõ, căn mép), nên in ra giống cái đang thấy. Hộp in là của iOS; `PrintSheetRenderer` vẽ từng tờ
// đúng cỡ lên giấy.

/// Phần nào của hồ sơ được in: một loại giấy hay cả hồ sơ, như bản Mac.
enum PrintScope: Equatable {
    case only(DocumentKind)
    case whole

    /// Các loại giấy có trang để in của hồ sơ, theo thứ tự in.
    func kinds(of record: CaseRecord) -> [DocumentKind] {
        switch self {
        case .only(let kind): return record.pages(kind).isEmpty ? [] : [kind]
        case .whole: return [DocumentKind.gcn, .gt].filter { !record.pages($0).isEmpty }
        }
    }

    /// `form`: mọi hồ sơ đem in là hồ sơ đơn, ô GCN của chúng là "Đơn".
    func name(form: Bool) -> String {
        switch self {
        case .only(let kind): return Self.title(kind, form: form)
        case .whole: return "\(Self.title(.gcn, form: form)) và GT"
        }
    }

    static func title(_ kind: DocumentKind, form: Bool) -> String { form && kind == .gcn ? "Đơn" : kind.rawValue }
}

/// Một hồ sơ đem in. Hồ sơ được đọc lại từ kho lúc dựng, nên bản in luôn theo trang mới nhất.
struct PrintItem: Hashable {
    let batchID: UUID
    let caseID: UUID
}

/// Bản in đã dựng xong: file PDF (tên để chia sẻ) và tên lệnh in.
struct PreparedPrint: Identifiable {
    let file: URL
    let title: String
    var id: URL { file }
}

/// Dựng bản in rồi mở hộp in của iOS, hay màn xem trước để chia sẻ PDF. Giữ trạng thái để không bấm chồng.
@MainActor
final class CasePrinter: NSObject, ObservableObject, UIPrintInteractionControllerDelegate {
    static let shared = CasePrinter()

    @Published private(set) var isPreparing = false
    /// Hộp in đang mở.
    @Published private(set) var isShowingDialog = false
    private let progress = PrintProgressHUD()
    /// Chỗ để file PDF của bản in (để chia sẻ hay đưa hộp in), xóa sạch mỗi lần dựng bản mới.
    private static let printRoot = FileManager.default.temporaryDirectory.appendingPathComponent("Ban in", isDirectory: true)

    var isBusy: Bool { isPreparing || isShowingDialog }

    /// `title`: tên lệnh in thay cho tên tự đặt (ví dụ tên lô khi in cả lô).
    func print(_ items: [PrintItem], scope: PrintScope, title: String? = nil) {
        prepare(items, scope: scope, title: title) { [weak self] in self?.showDialog($0) }
    }

    /// Xem bản in trước khi in, chia sẻ hay lưu file PDF (gửi đi in nơi khác).
    func preview(_ items: [PrintItem], scope: PrintScope, title: String? = nil) {
        prepare(items, scope: scope, title: title) { [weak self] in self?.showPreview($0) }
    }

    private func prepare(_ items: [PrintItem], scope: PrintScope, title: String?, then: @escaping (PreparedPrint) -> Void) {
        guard !isBusy, PhoneModel.shared.hasPrintablePages(items, scope: scope) else { return }
        isPreparing = true
        progress.show(after: .milliseconds(400))
        Task {
            let prepared = await compose(items, scope: scope, title: title)
            progress.hide()
            isPreparing = false
            if let prepared { then(prepared) }
        }
    }

    // MARK: Dựng

    private typealias Job = (record: CaseRecord, kind: DocumentKind)

    /// Dựng PDF các tờ in ở nền. Lỗi thì báo một dòng nói trang nào cần chụp lại, và trả nil.
    private func compose(_ items: [PrintItem], scope: PrintScope, title: String?) async -> PreparedPrint? {
        let model = PhoneModel.shared
        var jobs: [Job] = []
        var documents: [PrintComposer.Document] = []
        for (item, record) in model.printRecords(items) {
            for kind in scope.kinds(of: record) {
                var sources: [PDFComposer.Source] = []
                for page in record.pages(kind) {
                    sources.append(.page(url: await model.pageURL(batchID: item.batchID, page: page), rotation: page.rotation,
                                         enhancement: page.enhancement, fit: page.fitsPaper(in: kind)))
                }
                jobs.append((record, kind))
                documents.append(PrintComposer.Document(kind: kind, sources: sources))
            }
        }
        guard !documents.isEmpty else { return nil }
        let name = title.map { scope == .whole ? $0 : "\($0) \(scope.name(form: Self.allForms(jobs.map(\.record))))" }
            ?? Self.title(jobs.map(\.record), scope: scope)
        // Bản in cũ (kể cả của lần mở app trước) không giữ lại: giấy tờ thật không nên nằm mãi trong thư mục tạm.
        try? FileManager.default.removeItem(at: Self.printRoot)
        let folder = Self.printRoot.appendingPathComponent(UUID().uuidString, isDirectory: true)
        let file = folder.appendingPathComponent("\(Naming.sanitizedBatchName(name)) - bản in.pdf")
        let list = documents
        let result = await Task.detached(priority: .userInitiated) { () -> Result<Void, Error> in
            Result {
                let data = try PrintComposer.data(list)
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
                try data.write(to: file, options: .atomic)
            }
        }.value
        switch result {
        case .success:
            return PreparedPrint(file: file, title: name)
        case .failure(let problem as PrintComposer.UnreadablePage):
            let job = jobs[problem.document]
            let kind = PrintScope.title(job.kind, form: job.record.isForm)
            model.say("Chưa in được: không đọc được trang \(problem.page) của \(kind) hồ sơ \(job.record.displayName). "
                      + "Chụp lại trang đó rồi in lại.", tone: .problem)
        case .failure(let error):
            model.say("Chưa in được. \(error.localizedDescription)", tone: .problem)
        }
        return nil
    }

    private static func allForms(_ records: [CaseRecord]) -> Bool { !records.isEmpty && records.allSatisfy(\.isForm) }

    /// Như bản Mac. Một hồ sơ: "CU 677061 GT". Nhiều hồ sơ: "11 hồ sơ GT".
    static func title(_ records: [CaseRecord], scope: PrintScope) -> String {
        var seen = Set<UUID>()
        let unique = records.filter { seen.insert($0.id).inserted }
        let who = unique.count == 1 ? unique[0].displayName : "\(unique.count) hồ sơ"
        return scope == .whole ? who : "\(who) \(scope.name(form: allForms(unique)))"
    }

    // MARK: Hộp in

    /// Đã ghép Mac: gửi bản in sang máy in Mac, một mặt như hộp in dưới; không tới được Mac thì mở hộp in iOS.
    private func showDialog(_ prepared: PreparedPrint) {
        guard MacPrint.available, let data = try? Data(contentsOf: prepared.file) else {
            showSystemDialog(prepared)
            return
        }
        MacPrint.print(data, title: prepared.title, sides: "one-sided") { [weak self] in self?.showSystemDialog(prepared) }
    }

    /// Hộp in của iOS: giấy A4 dọc, một mặt; `PrintSheetRenderer` vẽ tờ đúng cỡ, không co theo lề máy in.
    private func showSystemDialog(_ prepared: PreparedPrint) {
        guard let document = CGPDFDocument(prepared.file as CFURL), document.numberOfPages > 0 else {
            PhoneModel.shared.say("Chưa in được: không mở được bản in vừa dựng. Thử lại.", tone: .problem)
            return
        }
        let controller = UIPrintInteractionController.shared
        let info = UIPrintInfo(dictionary: nil)
        info.outputType = .general
        info.jobName = prepared.title
        info.orientation = .portrait
        info.duplex = .none
        controller.printInfo = info
        controller.printPageRenderer = PrintSheetRenderer(document: document)
        controller.showsPaperSelectionForLoadedPapers = true
        controller.delegate = self
        isShowingDialog = true
        let shown = controller.present(animated: true) { [weak self] _, _, error in
            self?.isShowingDialog = false
            if let error { PhoneModel.shared.say("Chưa in được. \(error.localizedDescription)", tone: .problem) }
        }
        // Không mở được (màn khác đang che) thì không có lời gọi lại nào: mở khóa nút ngay và nói người dùng thử lại.
        if !shown {
            isShowingDialog = false
            PhoneModel.shared.say("Chưa mở được hộp in. Thử lại.", tone: .problem)
        }
    }

    nonisolated func printInteractionController(_ controller: UIPrintInteractionController,
                                                choosePaper paperList: [UIPrintPaper]) -> UIPrintPaper {
        UIPrintPaper.bestPaper(forPageSize: PrintLayout.a4, withPapersFrom: paperList)
    }

    // MARK: Xem trước

    private func showPreview(_ prepared: PreparedPrint) {
        guard let top = PrintPresenter.topController() else { return }
        weak var host: UIViewController?
        let view = PrintSheetPreview(prepared: prepared, onClose: { host?.dismiss(animated: true) }, onPrint: { [weak self] in
            // Hộp in mở sau khi màn xem đã đóng hẳn.
            host?.dismiss(animated: true) { self?.showDialog(prepared) }
        })
        let controller = UIHostingController(rootView: view)
        host = controller
        top.present(controller, animated: true)
    }
}

/// Controller trên cùng của cửa sổ đang hiện, để mở màn xem trước từ bất kỳ màn nào (hồ sơ, lô).
@MainActor
enum PrintPresenter {
    static func keyWindow() -> UIWindow? {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        let scene = scenes.first { $0.activationState == .foregroundActive } ?? scenes.first
        return scene?.keyWindow ?? scene?.windows.first
    }

    static func topController() -> UIViewController? {
        guard var top = keyWindow()?.rootViewController else { return nil }
        while let next = top.presentedViewController, !next.isBeingDismissed { top = next }
        return top
    }
}

/// Vòng xoay nhỏ giữa màn hình khi dựng bản in lâu (cả lô). Không chặn thao tác; tắt khi dựng xong.
@MainActor
final class PrintProgressHUD {
    private var view: UIView?
    private var pending: Task<Void, Never>?

    func show(after delay: Duration) {
        pending?.cancel()
        pending = Task { [weak self] in
            try? await Task.sleep(for: delay)
            guard !Task.isCancelled else { return }
            self?.present()
        }
    }

    func hide() {
        pending?.cancel()
        pending = nil
        view?.removeFromSuperview()
        view = nil
    }

    private func present() {
        guard view == nil, let window = PrintPresenter.keyWindow() else { return }
        let box = UIVisualEffectView(effect: UIBlurEffect(style: .systemThickMaterial))
        box.frame = CGRect(x: 0, y: 0, width: 80, height: 80)
        box.center = CGPoint(x: window.bounds.midX, y: window.bounds.midY)
        box.autoresizingMask = [.flexibleLeftMargin, .flexibleRightMargin, .flexibleTopMargin, .flexibleBottomMargin]
        box.layer.cornerRadius = 16
        box.layer.cornerCurve = .continuous
        box.clipsToBounds = true
        box.isUserInteractionEnabled = false
        box.isAccessibilityElement = true
        box.accessibilityLabel = "Đang dựng bản in"
        let spinner = UIActivityIndicatorView(style: .large)
        spinner.center = CGPoint(x: 40, y: 40)
        spinner.startAnimating()
        box.contentView.addSubview(spinner)
        window.addSubview(box)
        view = box
    }
}
