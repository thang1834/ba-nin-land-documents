import CoreGraphics
import SmartDocCore
import SwiftUI
import UIKit

// In giấy tờ như đem đi photo, như bản Mac (1.0.69): GCN mỗi trang một tờ A4 vừa khít trong lề, thẻ căn cước đúng cỡ thật
// (85,6 × 54 mm) và hai mặt chung một tờ A4 (`PrintLayout` của lõi). Dựng bằng chính `PrintComposer` của lõi từ các trang
// như bản xuất (xoay, làm rõ, căn mép), nên in ra giống cái đang thấy. Màn in (`PrintReview`) mở ngay khi bấm, bản in dựng ở
// nền rồi hiện vào màn; "Máy in khác…" mở hộp in iOS, ở đó `PrintSheetRenderer` vẽ từng tờ đúng cỡ lên giấy.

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

/// Bản in đã dựng xong: file PDF (tên để chia sẻ, đưa hộp in iOS), nội dung file đó và tên lệnh in.
struct PreparedPrint: Identifiable {
    let file: URL
    let data: Data
    let title: String
    var id: URL { file }
}

/// Mở màn in hay màn xem trước ngay khi bấm, dựng bản in ở nền rồi đưa vào màn đó. Giữ trạng thái để không bấm chồng.
@MainActor
final class CasePrinter: NSObject, ObservableObject, UIPrintInteractionControllerDelegate {
    static let shared = CasePrinter()

    /// Đang dựng bản in (màn đã mở, chờ các trang).
    @Published private(set) var isPreparing = false
    /// Hộp in đang mở.
    @Published private(set) var isShowingDialog = false
    /// Chỗ để file PDF của bản in (để chia sẻ hay đưa hộp in), xóa sạch mỗi lần dựng bản mới.
    private static let printRoot = FileManager.default.temporaryDirectory.appendingPathComponent("Ban in", isDirectory: true)

    var isBusy: Bool { isPreparing || isShowingDialog }

    /// Mở ngay màn in của app (qua Mac hay máy in Wi-Fi), mặc định một mặt như hộp in iOS: máy in tìm song song, các trang
    /// hiện khi dựng xong. `title`: tên lệnh in thay cho tên tự đặt (ví dụ tên lô khi in cả lô).
    func print(_ items: [PrintItem], scope: PrintScope, title: String? = nil) {
        guard !isBusy, let plan = plan(items, scope: scope, title: title),
              let job = PrintReview.open(title: plan.name, twoSided: false) else { return }
        build(plan) { [weak self, weak job] outcome in
            switch outcome {
            case .ready(let prepared): job?.load(prepared.data) { self?.showSystemDialog(prepared) }
            case .failed(let problem): job?.fail(problem)
            }
        }
    }

    /// Mở ngay màn xem trước; bản in hiện khi dựng xong, rồi chia sẻ hay lưu file PDF (gửi đi in nơi khác), hoặc in.
    func preview(_ items: [PrintItem], scope: PrintScope, title: String? = nil) {
        guard !isBusy, let plan = plan(items, scope: scope, title: title) else { return }
        let pending = PendingPrint(title: plan.name)
        guard showPreview(pending) else { return }
        build(plan) { [weak pending] outcome in
            switch outcome {
            case .ready(let prepared): pending?.load(prepared)
            case .failed(let problem): pending?.fail(problem)
            }
        }
    }

    // MARK: Dựng

    /// Hồ sơ, loại giấy và tên lệnh in: có ngay lúc bấm (từ danh sách hồ sơ), để mở màn trước khi dựng.
    private struct Plan {
        let name: String
        let jobs: [(item: PrintItem, record: CaseRecord, kind: DocumentKind)]
    }

    /// Bản in dựng xong, hay lý do không dựng được (nói trang nào cần chụp lại).
    private enum Outcome {
        case ready(PreparedPrint)
        case failed(String)
    }

    /// nil khi không có trang nào để in.
    private func plan(_ items: [PrintItem], scope: PrintScope, title: String?) -> Plan? {
        let jobs = PhoneModel.shared.printRecords(items).flatMap { entry in
            scope.kinds(of: entry.record).map { (item: entry.item, record: entry.record, kind: $0) }
        }
        guard !jobs.isEmpty else { return nil }
        let records = jobs.map(\.record)
        let name = title.map { scope == .whole ? $0 : "\($0) \(scope.name(form: Self.allForms(records)))" }
            ?? Self.title(records, scope: scope)
        return Plan(name: name, jobs: jobs)
    }

    /// Dựng ở nền, khóa các nút in khác tới khi xong. Màn đã đóng trước khi xong thì kết quả bỏ đi: người dùng đã thôi in.
    private func build(_ plan: Plan, then: @escaping (Outcome) -> Void) {
        isPreparing = true
        Task {
            let outcome = await compose(plan)
            isPreparing = false
            then(outcome)
        }
    }

    /// Dựng PDF các tờ in ở nền và ghi ra file (để chia sẻ hay đưa hộp in iOS).
    private func compose(_ plan: Plan) async -> Outcome {
        let model = PhoneModel.shared
        var documents: [PrintComposer.Document] = []
        for job in plan.jobs {
            var sources: [PDFComposer.Source] = []
            for page in job.record.pages(job.kind) {
                sources.append(.page(url: await model.pageURL(batchID: job.item.batchID, page: page), rotation: page.rotation,
                                     enhancement: page.enhancement, fit: page.fitsPaper(in: job.kind)))
            }
            documents.append(PrintComposer.Document(kind: job.kind, sources: sources))
        }
        // Bản in cũ (kể cả của lần mở app trước) không giữ lại: giấy tờ thật không nên nằm mãi trong thư mục tạm.
        try? FileManager.default.removeItem(at: Self.printRoot)
        let folder = Self.printRoot.appendingPathComponent(UUID().uuidString, isDirectory: true)
        let file = folder.appendingPathComponent("\(Naming.sanitizedBatchName(plan.name)) - bản in.pdf")
        let list = documents
        let result = await Task.detached(priority: .userInitiated) { () -> Result<Data, Error> in
            Result {
                let data = try PrintComposer.data(list)
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
                try data.write(to: file, options: .atomic)
                return data
            }
        }.value
        switch result {
        case .success(let data):
            return .ready(PreparedPrint(file: file, data: data, title: plan.name))
        case .failure(let problem as PrintComposer.UnreadablePage):
            let job = plan.jobs[problem.document]
            let kind = PrintScope.title(job.kind, form: job.record.isForm)
            return .failed("Không đọc được trang \(problem.page) của \(kind) hồ sơ \(job.record.displayName). "
                           + "Chụp lại trang đó rồi in lại.")
        case .failure(let error):
            return .failed(error.localizedDescription)
        }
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

    /// Màn in của app với bản in đã dựng (từ màn xem trước), mặc định một mặt như hộp in dưới; "Máy in khác…" mở hộp in iOS.
    private func showDialog(_ prepared: PreparedPrint) {
        PrintReview.present(prepared.data, title: prepared.title, twoSided: false) { [weak self] in
            self?.showSystemDialog(prepared)
        }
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

    /// false khi không có màn nào để mở lên.
    private func showPreview(_ pending: PendingPrint) -> Bool {
        guard let top = PrintPresenter.topController() else { return false }
        weak var host: UIViewController?
        let view = PrintSheetPreview(pending: pending, onClose: { host?.dismiss(animated: true) }, onPrint: { [weak self] prepared in
            // Màn in mở sau khi màn xem đã đóng hẳn.
            host?.dismiss(animated: true) { self?.showDialog(prepared) }
        })
        let controller = UIHostingController(rootView: view)
        host = controller
        top.present(controller, animated: true)
        return true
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
