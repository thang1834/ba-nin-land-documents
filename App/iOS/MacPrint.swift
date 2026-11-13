import PDFKit
import SmartDocCore
import SwiftUI
import UIKit

/// In qua Mac đã ghép đồng bộ: gửi PDF tới máy in Mac đang chia sẻ (`MacPrintClient`), không qua hộp in AirPrint.
/// Bấm In mở màn xem lại (máy in, số bản, hai mặt, chọn trang) như hộp in iOS; bấm In trên màn đó mới gửi.
@MainActor
enum MacPrint {
    /// Có Mac đã ghép để in qua đó.
    static var available: Bool { PhoneSync.shared.peer != nil }
    private static weak var shown: UIViewController?

    /// `twoSided`: nil theo mặc định hàng chờ trên Mac (đơn đất, như in từ app Mac); false cho tờ thẻ cỡ thật.
    /// `fallback` mở hộp in iOS ("Máy in khác…").
    static func present(_ pdf: Data, title: String, twoSided: Bool?, fallback: @escaping @MainActor () -> Void) {
        guard let peer = PhoneSync.shared.peer else { fallback(); return }
        guard shown == nil, let top = PrintPresenter.topController() else { return }
        let job = MacPrintJob(pdf: pdf, title: title, peer: peer, twoSided: twoSided)
        weak var host: UIViewController?
        let view = MacPrintSheet(job: job,
                                 onClose: { host?.dismiss(animated: true) },
                                 onOther: { host?.dismiss(animated: true) { fallback() } })
        let controller = UIHostingController(rootView: view)
        host = controller
        shown = controller
        job.onSent = { host?.dismiss(animated: true) }
        // Mở cao hết cỡ: phần xem trang ở cuối phải thấy ngay, không phải kéo lên.
        controller.sheetPresentationController?.detents = [.large()]
        top.present(controller, animated: true)
        job.start()
    }
}

/// Một lần in qua Mac: tìm máy in, ảnh các trang, lựa chọn của người dùng, gửi.
@MainActor
final class MacPrintJob: ObservableObject {
    enum Lookup: Equatable {
        case finding
        case ready(MacPrintClient.Printer)
        case failed(String)
    }

    let pdf: Data
    let title: String
    let peer: FormSyncPeer
    private let requestedTwoSided: Bool?
    var onSent: (() -> Void)?

    @Published private(set) var lookup = Lookup.finding
    @Published var copies = 1
    @Published var twoSided = false
    @Published private(set) var thumbnails: [UIImage?]
    @Published var selected: Set<Int>
    @Published private(set) var sending = false
    @Published private(set) var sendProblem: String?

    /// Hàng chờ đã in lần trước, theo mã Mac.
    private var preferredKey: String { "macPrint.printer." + peer.device.uuidString }

    init(pdf: Data, title: String, peer: FormSyncPeer, twoSided: Bool?) {
        self.pdf = pdf
        self.title = title
        self.peer = peer
        requestedTwoSided = twoSided
        let count = PDFDocument(data: pdf)?.pageCount ?? 0
        thumbnails = Array(repeating: nil, count: count)
        selected = Set(0..<count)
    }

    var printer: MacPrintClient.Printer? {
        if case .ready(let printer) = lookup { return printer }
        return nil
    }

    var canSend: Bool { printer != nil && !selected.isEmpty && !sending }

    func start() {
        findPrinter()
        let data = pdf
        Task {
            let images = await Task.detached(priority: .userInitiated) { Self.renderThumbnails(data) }.value
            for (index, image) in images.enumerated() where index < thumbnails.count { thumbnails[index] = image }
        }
    }

    func findPrinter() {
        lookup = .finding
        sendProblem = nil
        Task {
            do {
                let found = try await Self.find(peer, preferred: UserDefaults.standard.string(forKey: preferredKey))
                twoSided = found.twoSidedSupported && (requestedTwoSided ?? found.twoSidedDefault)
                lookup = .ready(found)
            } catch {
                lookup = .failed(Self.message(for: error, mac: peer.name))
            }
        }
    }

    func toggle(_ page: Int) {
        if selected.contains(page) { selected.remove(page) } else { selected.insert(page) }
    }

    func send() {
        guard canSend, let printer else { return }
        sending = true
        sendProblem = nil
        let pages = selected
        let data = pdf
        let sides = printer.twoSidedSupported ? (twoSided ? "two-sided-long-edge" : "one-sided") : nil
        let copies = copies
        Task {
            defer { sending = false }
            guard let body = await Task.detached(priority: .userInitiated, operation: { Self.subset(data, pages: pages) }).value else {
                sendProblem = "Không dựng được bản in các trang đã chọn."
                return
            }
            do {
                try await MacPrintClient().print(body, title: title, sides: sides, copies: copies, to: printer)
                UserDefaults.standard.set(printer.name, forKey: preferredKey)
                let what = pages.count == thumbnails.count ? "" : " \(pages.count) trang"
                PhoneModel.shared.say("Đã gửi\(what) sang \(peer.name) in trên \(printer.info).", tone: .done)
                onSent?()
            } catch {
                sendProblem = Self.message(for: error, mac: peer.name)
            }
        }
    }

    // MARK: Phụ

    /// Thử các địa chỉ Mac đã biết (như đồng bộ), không được thì tìm Mac qua Bonjour (cần app Mac đang mở).
    private static func find(_ peer: FormSyncPeer, preferred: String?) async throws -> MacPrintClient.Printer {
        let client = MacPrintClient(timeout: 3)
        var tried = Set<String>()
        var failure: Error = MacPrintClient.Failure.unreachable
        for host in peer.hosts where tried.insert(host).inserted {
            do { return try await client.printer(at: host, preferred: preferred) } catch MacPrintClient.Failure.unreachable {
                continue
            } catch { failure = error }
        }
        if (failure as? MacPrintClient.Failure) == .unreachable, let found = await FormSyncLocator.find(device: peer.device),
           tried.insert(found.host).inserted {
            return try await client.printer(at: found.host, preferred: preferred)
        }
        throw failure
    }

    private static func message(for error: Error, mac: String) -> String {
        switch error as? MacPrintClient.Failure {
        case .unreachable:
            "Không tới được \(mac): Mac phải mở app SmartDoc và cùng mạng với iPhone. Hoặc chọn máy in khác."
        case .noSharedPrinter:
            "\(mac) chưa chia sẻ máy in. Trên Mac: Cài đặt › Cài đặt chung › Chia sẻ › bật Chia sẻ máy in."
        case .notAllowed:
            "\(mac) chặn iPhone in. Trên Mac: Chia sẻ máy in › Người dùng, để Mọi người được in."
        case .paused:
            "Máy in trên \(mac) đang tạm dừng. Mở hàng chờ in trên Mac rồi bấm Tiếp tục."
        case .rejected(let reason):
            "\(mac) không nhận lệnh in: \(reason)"
        case nil:
            "Chưa in được qua \(mac). \(error.localizedDescription)"
        }
    }

    nonisolated private static func renderThumbnails(_ data: Data) -> [UIImage?] {
        guard let document = PDFDocument(data: data) else { return [] }
        return (0..<document.pageCount).map { index in
            document.page(at: index)?.thumbnail(of: CGSize(width: 300, height: 424), for: .mediaBox)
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

/// Màn xem lại trước khi in qua Mac, giống hộp in iOS: máy in, bản sao, hai mặt, các trang (chạm để bỏ/chọn).
struct MacPrintSheet: View {
    @ObservedObject var job: MacPrintJob
    let onClose: () -> Void
    let onOther: () -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    printerRow
                    Button("Máy in khác…", action: onOther)
                } footer: {
                    if let problem = job.sendProblem ?? failure {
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
                    pages
                        .listRowInsets(EdgeInsets(top: 12, leading: 0, bottom: 12, trailing: 0))
                } header: {
                    Text("Trang \(job.selected.count)/\(job.thumbnails.count)")
                }
            }
            .navigationTitle("In qua \(job.peer.name)")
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

    private var failure: String? {
        if case .failed(let text) = job.lookup { return text }
        return nil
    }

    @ViewBuilder private var printerRow: some View {
        LabeledContent("Máy in") {
            switch job.lookup {
            case .finding:
                ProgressView()
            case .ready(let printer):
                VStack(alignment: .trailing, spacing: 2) {
                    Text(printer.info)
                    Text("qua \(job.peer.name)").font(.caption).foregroundStyle(.secondary)
                }
            case .failed:
                Button { job.findPrinter() } label: { Image(systemName: "arrow.clockwise") }
                    .accessibilityLabel("Tìm lại")
            }
        }
    }

    private var pages: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            LazyHStack(spacing: 12) {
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
                Group {
                    if let image = job.thumbnails[index] {
                        Image(uiImage: image).resizable().scaledToFit()
                    } else {
                        Color(.secondarySystemBackground).overlay(ProgressView())
                    }
                }
                .frame(width: 168, height: 238)
                .background(Color.white)
                .overlay(RoundedRectangle(cornerRadius: 4).stroke(Color(.separator)))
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
}
