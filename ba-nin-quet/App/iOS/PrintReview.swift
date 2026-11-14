import PDFKit
import SmartDocCore
import SwiftUI
import UIKit

/// Màn xem lại trước khi in, thay hộp in iOS (trên iPhone thật bấm In trong hộp đó không ra lệnh nào, 13/11/2026).
/// Liệt kê máy in qua Mac đã ghép và máy in Wi-Fi trong mạng; app tự gửi lệnh bằng IPP (`IPPPrintClient`).
/// "Máy in khác…" vẫn mở hộp in iOS. Như hộp in iOS, màn mở ngay khi bấm in: máy in hiện dần khi tìm thấy, các trang hiện
/// khi bản in dựng xong; chưa có gì để in thì nút In tắt.
@MainActor
enum PrintReview {
    private static weak var shown: UIViewController?

    /// Mở màn với bản in đã có. `twoSided`: nil cho đơn đất (theo lựa chọn lần trước, chưa có thì mặc định của máy);
    /// false cho tờ thẻ cỡ thật. `fallback` mở hộp in iOS.
    static func present(_ pdf: Data, title: String, twoSided: Bool?, fallback: @escaping @MainActor () -> Void) {
        open(title: title, twoSided: twoSided)?.load(pdf, other: fallback)
    }

    /// Mở màn ngay, trước khi có bản in, và bắt đầu tìm máy in; bản in đưa vào sau bằng `load` (hay `fail`) trên lần in trả
    /// về. nil khi không mở được (màn in khác đang mở).
    static func open(title: String, twoSided: Bool?) -> PrintJobModel? {
        guard shown == nil, let top = PrintPresenter.topController() else { return nil }
        let job = PrintJobModel(title: title, twoSided: twoSided)
        weak var host: UIViewController?
        let view = PrintReviewSheet(job: job,
                                    onClose: { host?.dismiss(animated: true) },
                                    onOther: { host?.dismiss(animated: true) { job.other?() } })
        let controller = UIHostingController(rootView: view)
        host = controller
        shown = controller
        job.onSent = { host?.dismiss(animated: true) }
        // Mở cao hết cỡ: phần xem trang ở cuối phải thấy ngay, không phải kéo lên.
        controller.sheetPresentationController?.detents = [.large()]
        top.present(controller, animated: true)
        job.findPrinters()
        return job
    }
}

/// Một lần in: tìm máy in, ảnh các trang, lựa chọn của người dùng, gửi. Bản in có thể đến sau khi màn đã mở (`load`).
@MainActor
final class PrintJobModel: ObservableObject {
    typealias Printer = IPPPrintClient.Printer

    let title: String
    private let requestedTwoSided: Bool?
    var onSent: (() -> Void)?

    /// Bản in; nil khi còn đang dựng.
    @Published private(set) var pdf: Data?
    /// Lý do không dựng được bản in.
    @Published private(set) var buildProblem: String?
    /// Mở hộp in iOS với cùng bản in ("Máy in khác…"); có cùng lúc với `pdf`.
    private(set) var other: (@MainActor () -> Void)?
    @Published private(set) var printers: [Printer] = []
    @Published private(set) var searching = false
    @Published private(set) var selectedID: String?
    /// Lý do không có máy nào (hay Mac đã ghép từ chối) để người dùng biết sửa gì.
    @Published private(set) var searchProblem: String?
    @Published var copies = 1
    @Published var twoSided = false
    @Published private(set) var thumbnails: [UIImage?] = []
    @Published var selected: Set<Int> = []
    @Published private(set) var sending = false
    @Published private(set) var sendProblem: String?
    private var userPicked = false
    private var searchID = 0

    private static let targetKey = "print.target"
    private static let formTwoSidedKey = "print.formTwoSided"

    init(title: String, twoSided: Bool?) {
        self.title = title
        requestedTwoSided = twoSided
    }

    var printer: Printer? { printers.first { $0.id == selectedID } }
    var canSend: Bool { pdf != nil && printer != nil && !selected.isEmpty && !sending }

    /// Bản in đã dựng xong: chọn sẵn mọi trang, vẽ ảnh các trang ở nền, trang nào xong hiện trước.
    func load(_ pdf: Data, other: @escaping @MainActor () -> Void) {
        guard self.pdf == nil else { return }
        let count = PDFDocument(data: pdf)?.pageCount ?? 0
        self.pdf = pdf
        self.other = other
        buildProblem = nil
        thumbnails = Array(repeating: nil, count: count)
        selected = Set(0..<count)
        Task.detached(priority: .userInitiated) { [weak self] in
            guard let document = PDFDocument(data: pdf) else { return }
            for index in 0..<document.pageCount {
                // Màn đã đóng thì thôi vẽ.
                guard let job = self else { return }
                let image = document.page(at: index)?.thumbnail(of: CGSize(width: 300, height: 424), for: .mediaBox)
                await job.show(image, at: index)
            }
        }
    }

    /// Không dựng được bản in: màn nói lý do, nút In vẫn tắt.
    func fail(_ problem: String) {
        guard pdf == nil else { return }
        buildProblem = problem
    }

    private func show(_ thumbnail: UIImage?, at index: Int) {
        guard thumbnails.indices.contains(index) else { return }
        thumbnails[index] = thumbnail
    }

    /// Tìm song song: máy in của Mac đã ghép và máy in Wi-Fi; máy nào trả lời trước hiện trước.
    func findPrinters() {
        searchID += 1
        let search = searchID
        searching = true
        searchProblem = nil
        sendProblem = nil
        printers = []
        macProblem = nil
        pendingParts = 2
        Task {
            if let peer = PhoneSync.shared.peer {
                do { add(try await Self.macPrinter(peer), search: search) } catch IPPPrintClient.Failure.unreachable {
                    // Mac không ở mạng này: im lặng, còn máy in Wi-Fi.
                } catch {
                    if search == searchID { macProblem = Self.message(for: error, printer: nil, mac: peer.name) }
                }
            }
            partDone(search)
        }
        Task {
            let found = await PrinterBrowser.find()
            await withTaskGroup(of: Printer?.self) { group in
                for item in found { group.addTask { try? await IPPPrintClient(timeout: 4).directPrinter(item) } }
                for await printer in group { if let printer { add(printer, search: search) } }
            }
            partDone(search)
        }
    }

    private var macProblem: String?
    private var pendingParts = 0

    private func partDone(_ search: Int) {
        guard search == searchID else { return }
        pendingParts -= 1
        guard pendingParts == 0 else { return }
        searching = false
        if printers.isEmpty {
            searchProblem = macProblem ?? "Không thấy máy in nào. Máy in và iPhone phải cùng Wi-Fi, hay mở Bá Nin Quét trên Mac đã ghép."
        } else {
            searchProblem = macProblem
        }
    }

    private func add(_ printer: Printer, search: Int) {
        guard search == searchID, !printers.contains(where: { $0.id == printer.id }) else { return }
        printers.append(printer)
        let preferred = UserDefaults.standard.string(forKey: Self.targetKey)
        if selectedID == nil || (!userPicked && printer.id == preferred) { choose(printer.id) }
    }

    func pick(_ id: String) {
        userPicked = true
        choose(id)
    }

    private func choose(_ id: String) {
        selectedID = id
        sendProblem = nil
        guard let printer else { return }
        let remembered = requestedTwoSided == nil
            ? UserDefaults.standard.object(forKey: Self.formTwoSidedKey) as? Bool : requestedTwoSided
        twoSided = printer.twoSidedSupported && (remembered ?? printer.twoSidedDefault)
    }

    func toggle(_ page: Int) {
        if selected.contains(page) { selected.remove(page) } else { selected.insert(page) }
    }

    var allSelected: Bool { selected.count == thumbnails.count }

    /// Chọn hết thì bấm lần nữa là bỏ hết, như Chọn tất cả trong Ảnh.
    func toggleAll() {
        selected = allSelected ? [] : Set(thumbnails.indices)
    }

    func send() {
        guard canSend, let printer, let data = pdf else { return }
        sending = true
        sendProblem = nil
        let pages = selected
        let twoSided = twoSided
        let copies = copies
        // Đổi trang sang ảnh cho máy in Wi-Fi rồi gửi mất vài giây: rời app hay khóa máy lúc ấy thì vẫn gửi xong, và Dynamic
        // Island nói đã gửi hay chưa.
        let live = LiveJob.start(.print, subject: printer.mac.map { "\(printer.info) qua \($0)" } ?? printer.info,
                                 status: "Đang gửi \(pages.count) trang…")
        let hold = BackgroundHold("In")
        Task {
            var ending = LiveJob.Ending.stopped
            defer {
                sending = false
                live?.end(ending)
                hold.end()
            }
            guard let body = await Task.detached(priority: .userInitiated, operation: { Self.subset(data, pages: pages) }).value else {
                sendProblem = "Không dựng được bản in các trang đã chọn."
                ending = .failed("Chưa in được", detail: sendProblem)
                return
            }
            do {
                try await IPPPrintClient().print(body, title: title, twoSided: twoSided, copies: copies, to: printer)
                UserDefaults.standard.set(printer.id, forKey: Self.targetKey)
                if requestedTwoSided == nil, printer.twoSidedSupported { UserDefaults.standard.set(twoSided, forKey: Self.formTwoSidedKey) }
                let what = pages.count == thumbnails.count ? "" : " \(pages.count) trang"
                let target = printer.mac.map { "sang \($0) in trên \(printer.info)" } ?? "tới \(printer.info)"
                PhoneModel.shared.say("Đã gửi\(what) \(target).", tone: .done)
                ending = .done("Đã gửi\(what) \(target)")
                onSent?()
            } catch {
                sendProblem = Self.message(for: error, printer: printer, mac: printer.mac)
                ending = .failed("Chưa in được", detail: sendProblem)
            }
        }
    }

    // MARK: Phụ

    /// Thử các địa chỉ Mac đã biết (như đồng bộ), không được thì tìm Mac qua Bonjour (cần app Mac đang mở).
    private static func macPrinter(_ peer: FormSyncPeer) async throws -> Printer {
        let client = IPPPrintClient(timeout: 3)
        var tried = Set<String>()
        var failure: Error = IPPPrintClient.Failure.unreachable
        for host in peer.hosts where tried.insert(host).inserted {
            do { return try await client.macPrinter(at: host, mac: peer.name) } catch IPPPrintClient.Failure.unreachable {
                continue
            } catch { failure = error }
        }
        if (failure as? IPPPrintClient.Failure) == .unreachable, let found = await FormSyncLocator.find(device: peer.device),
           tried.insert(found.host).inserted {
            return try await client.macPrinter(at: found.host, mac: peer.name)
        }
        throw failure
    }

    private static func message(for error: Error, printer: Printer?, mac: String?) -> String {
        let who = mac ?? printer?.info ?? "Máy in"
        switch error as? IPPPrintClient.Failure {
        case .unreachable:
            return mac != nil
                ? "Không tới được \(who): Mac phải mở Bá Nin Quét và cùng mạng với iPhone."
                : "Không tới được \(who): máy in phải bật và cùng Wi-Fi với iPhone."
        case .noSharedPrinter:
            return "\(who) chưa chia sẻ máy in. Trên Mac: Cài đặt › Cài đặt chung › Chia sẻ › bật Chia sẻ máy in."
        case .notAllowed:
            return mac != nil
                ? "\(who) chặn iPhone in. Trên Mac: Chia sẻ máy in › Người dùng, để Mọi người được in."
                : "\(who) không cho iPhone in."
        case .paused:
            return mac != nil
                ? "Máy in trên \(who) đang tạm dừng. Mở hàng chờ in trên Mac rồi bấm Tiếp tục."
                : "\(who) đang bận hay tạm dừng. Thử lại sau."
        case .unsupportedFormat:
            return "\(who) không nhận bản in từ app. Chọn máy in khác."
        case .rejected(let reason):
            return "\(who) không nhận lệnh in: \(reason)"
        case nil:
            return "Chưa in được. \(error.localizedDescription)"
        }
    }

    /// PDF chỉ còn các trang đã chọn; chọn hết thì gửi nguyên bản.
    nonisolated private static func subset(_ data: Data, pages: Set<Int>) -> Data? {
        guard let document = PDFDocument(data: data) else { return nil }
        if pages.count == document.pageCount { return data }
        for index in stride(from: document.pageCount - 1, through: 0, by: -1) where !pages.contains(index) {
            document.removePage(at: index)
        }
        return document.pageCount > 0 ? document.dataRepresentation() : nil
    }
}

/// Màn xem lại, giống hộp in iOS: máy in, bản sao, hai mặt, các trang (chạm để bỏ/chọn). Cái gì còn đang tìm hay đang dựng
/// thì hiện vòng xoay ngay chỗ của nó.
struct PrintReviewSheet: View {
    @ObservedObject var job: PrintJobModel
    let onClose: () -> Void
    let onOther: () -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    printerRow
                    Button("Máy in khác…", action: onOther)
                        .disabled(job.pdf == nil)
                } footer: {
                    if let problem = job.sendProblem ?? job.searchProblem {
                        Text(problem).foregroundStyle(.red)
                    }
                }
                Section {
                    Stepper(value: $job.copies, in: 1...20) {
                        LabeledContent("Bản sao") { Text("\(job.copies)").monospacedDigit() }
                    }
                    if job.printer?.twoSidedSupported == true {
                        Toggle("Hai mặt", isOn: $job.twoSided)
                    }
                }
                Section {
                    if let problem = job.buildProblem {
                        ContentUnavailableView("Chưa in được", systemImage: "exclamationmark.triangle",
                                               description: Text(problem))
                    } else {
                        pages
                            .listRowInsets(EdgeInsets(top: 12, leading: 0, bottom: 12, trailing: 0))
                    }
                } header: {
                    HStack {
                        Text(pagesTitle)
                        Spacer()
                        if job.thumbnails.count > 1 {
                            Button(job.allSelected ? "Bỏ chọn" : "Chọn hết") { job.toggleAll() }
                                .font(.footnote)
                        }
                    }
                    .textCase(nil)
                }
            }
            .navigationTitle("In")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(action: onClose) { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                ToolbarItem(placement: .confirmationAction) {
                    if job.sending {
                        ProgressView()
                    } else {
                        Button { job.send() } label: { Image(systemName: "printer.fill") }
                            .buttonStyle(.borderedProminent)
                            .accessibilityLabel("In")
                            .disabled(!job.canSend)
                    }
                }
            }
        }
        .interactiveDismissDisabled(job.sending)
    }

    /// "In cả 3 trang", "In 2 trên 3 trang": số trang sẽ in, không đọc nhầm thành "trang thứ 3".
    private var pagesTitle: String {
        if job.buildProblem != nil { return "Bản in" }
        if job.pdf == nil { return "Đang dựng bản in…" }
        let total = job.thumbnails.count
        let chosen = job.selected.count
        if chosen == 0 { return "Chưa chọn trang nào" }
        if chosen == total { return total == 1 ? "In 1 trang" : "In cả \(total) trang" }
        return "In \(chosen) trên \(total) trang"
    }

    @ViewBuilder private var printerRow: some View {
        if let printer = job.printer {
            NavigationLink {
                PrinterPicker(job: job)
            } label: {
                LabeledContent("Máy in") { PrinterLabel(printer: printer, alignment: .trailing) }
            }
        } else if job.searching {
            LabeledContent("Máy in") {
                HStack(spacing: 8) {
                    Text("Đang tìm…")
                    ProgressView()
                }
            }
        } else {
            LabeledContent("Máy in") {
                Button { job.findPrinters() } label: { Image(systemName: "arrow.clockwise") }
                    .accessibilityLabel("Tìm lại")
            }
        }
    }

    private var pages: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            LazyHStack(spacing: 12) {
                if job.pdf == nil {
                    // Giữ chỗ một tờ tới khi bản in dựng xong.
                    paper(nil)
                        .accessibilityElement()
                        .accessibilityLabel("Đang dựng bản in")
                }
                ForEach(job.thumbnails.indices, id: \.self) { index in
                    page(index)
                }
            }
            .padding(.horizontal, 16)
        }
        .frame(height: 260)
    }

    private func page(_ index: Int) -> some View {
        let on = job.selected.contains(index)
        return Button { job.toggle(index) } label: {
            ZStack(alignment: .bottom) {
                paper(job.thumbnails[index])
                    .opacity(on ? 1 : 0.4)
                HStack(spacing: 6) {
                    Image(systemName: on ? "checkmark.circle.fill" : "circle")
                        .foregroundStyle(on ? Color.accentColor : Color.secondary)
                    Text("\(index + 1)/\(job.thumbnails.count)")
                }
                .font(.footnote.weight(.semibold))
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(.thinMaterial, in: Capsule())
                .padding(.bottom, 8)
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Trang \(index + 1)")
        .accessibilityValue(on ? "Có in" : "Không in")
    }

    /// Một tờ: ảnh trang, chưa vẽ xong thì vòng xoay.
    private func paper(_ image: UIImage?) -> some View {
        Group {
            if let image {
                Image(uiImage: image).resizable().scaledToFit()
            } else {
                Color(.secondarySystemBackground).overlay(ProgressView())
            }
        }
        .frame(width: 168, height: 238)
        .background(Color.white)
        .overlay(RoundedRectangle(cornerRadius: 4).stroke(Color(.separator)))
    }
}

/// Tên máy in và đường đi (qua Mac nào, hay Wi-Fi).
private struct PrinterLabel: View {
    let printer: IPPPrintClient.Printer
    let alignment: HorizontalAlignment

    var body: some View {
        VStack(alignment: alignment, spacing: 2) {
            Text(printer.info)
            Text(printer.mac.map { "qua \($0)" } ?? "Wi-Fi").font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// Chọn máy in trong các máy tìm được.
private struct PrinterPicker: View {
    @ObservedObject var job: PrintJobModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            Section {
                ForEach(job.printers) { printer in
                    Button {
                        job.pick(printer.id)
                        dismiss()
                    } label: {
                        HStack {
                            PrinterLabel(printer: printer, alignment: .leading)
                            Spacer()
                            if printer.id == job.selectedID { Image(systemName: "checkmark").foregroundStyle(Color.accentColor) }
                        }
                    }
                    .foregroundStyle(Color.primary)
                }
            } footer: {
                if job.searching { ProgressView() }
            }
        }
        .navigationTitle("Máy in")
        .toolbar {
            Button { job.findPrinters() } label: { Image(systemName: "arrow.clockwise") }
                .accessibilityLabel("Tìm lại")
                .disabled(job.searching)
        }
    }
}
