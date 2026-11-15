import ImageIO
import Network
import SmartDocCore
import SwiftUI
import UIKit

// "Đọc phiếu bằng AI" như bản Mac: ảnh phiếu kê thửa viết tay gửi cho nhà cung cấp AI đã chọn bằng khóa API của chính
// người dùng, rồi hiện các dòng đọc được để đối chiếu và sửa trước khi đưa vào đơn. Ảnh chỉ rời máy khi người dùng đưa nó vào
// màn Đọc phiếu và đã có khóa; chưa có khóa thì không gửi gì.

/// Khóa API của từng nhà cung cấp trong Keychain (mỗi nhà một mục, cùng tên dịch vụ với bản Mac). Không ghi khóa ra chỗ khác.
@MainActor
enum FormAIKeys {
    static let service = "SmartDocScanner.ai"

    private static func vault(_ provider: ParcelSlipProvider) -> TokenVault {
        KeychainVault(service: service, account: provider.rawValue)
    }

    struct NotSaved: LocalizedError {
        var errorDescription: String? { "Không lưu được khóa vào Keychain. Mở khóa máy rồi thử lại." }
    }

    static func key(for provider: ParcelSlipProvider) -> String {
        (vault(provider).load() ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func save(_ key: String, for provider: ParcelSlipProvider) throws {
        let trimmed = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return clear(for: provider) }
        do { try vault(provider).save(trimmed) } catch { throw NotSaved() }
    }

    static func clear(for provider: ParcelSlipProvider) { vault(provider).clear() }
}

/// Nhà cung cấp và tên model của từng nhà, nhớ giữa các lần mở (cùng khóa với bản Mac).
@MainActor
enum FormAISettings {
    static let defaults = UserDefaults.standard
    static let providerKey = "parcelSlipProvider"
    static func modelKey(_ provider: ParcelSlipProvider) -> String { "parcelSlipModel.\(provider.rawValue)" }

    static var provider: ParcelSlipProvider {
        get { defaults.string(forKey: providerKey).flatMap(ParcelSlipProvider.init(rawValue:)) ?? .claude }
        set { defaults.set(newValue.rawValue, forKey: providerKey) }
    }

    /// Tên model đã lưu; "" là loại tiết kiệm mặc định.
    static func model(for provider: ParcelSlipProvider) -> String {
        (defaults.string(forKey: modelKey(provider)) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func setModel(_ name: String, for provider: ParcelSlipProvider) {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        defaults.set(trimmed == provider.defaultModel ? "" : trimmed, forKey: modelKey(provider))
    }

    static func choice(for provider: ParcelSlipProvider) -> (FormModelChoice, String) {
        let saved = model(for: provider)
        if saved.isEmpty { return (.saver, "") }
        if saved == provider.strongerModel { return (.stronger, "") }
        return (.other, saved)
    }

    static func store(_ choice: FormModelChoice, custom: String, for provider: ParcelSlipProvider) {
        switch choice {
        case .saver: setModel("", for: provider)
        case .stronger: setModel(provider.strongerModel, for: provider)
        case .other: setModel(custom, for: provider)
        }
    }
}

/// Ba mức model của một nhà cung cấp.
enum FormModelChoice: Hashable, CaseIterable {
    /// Loại rẻ mà đủ việc: mặc định.
    case saver
    case stronger
    /// Tên model người dùng tự gõ.
    case other

    func title(_ provider: ParcelSlipProvider) -> String {
        switch self {
        case .saver: return "Tiết kiệm · \(provider.defaultModel)"
        case .stronger: return "Kỹ hơn · \(provider.strongerModel)"
        case .other: return "Model khác"
        }
    }
}

@MainActor
final class FormSlipModel: ObservableObject {
    enum Phase: Equatable {
        case idle
        case reading
        case done
        case failed(String)
    }

    /// Ảnh phiếu đã chọn, nguyên dữ liệu; lõi thu nhỏ và đổi sang JPEG lúc gửi.
    @Published private(set) var image: Data?
    @Published private(set) var picture: UIImage?
    /// Ảnh vừa chụp đang được cắt, nắn trước khi đọc.
    @Published private(set) var isPreparing = false
    private var preparing: Task<Void, Never>?
    @Published var provider: ParcelSlipProvider {
        didSet {
            guard provider != oldValue else { return }
            FormAISettings.provider = provider
            loadProviderState()
        }
    }
    @Published var modelChoice = FormModelChoice.saver { didSet { if modelChoice != oldValue { storeModel() } } }
    @Published var customModel = "" { didSet { if customModel != oldValue { storeModel() } } }
    @Published private(set) var hasKey = false
    @Published var editsKey = false
    @Published private(set) var keyProblem: String?
    @Published private(set) var phase = Phase.idle
    /// Các dòng đọc được, sửa được trước khi đưa vào đơn.
    @Published var rows: [ParcelSlipRow] = []
    @Published private(set) var remarks = ""
    @Published private(set) var holderName = ""
    /// Kết quả đáng ngờ hoặc không đọc được: mời đọc lại bằng loại kỹ hơn.
    @Published private(set) var suggestsStronger = false
    /// Đường mạng của lần đọc đang chạy: `.cellular` khi Wi-Fi đang nối (Wi-Fi máy in) không ra Internet nên ảnh đi qua 4G.
    @Published private(set) var lane: ParcelSlipRoutedTransport.Lane?

    private var task: Task<Void, Never>?
    /// Người trên đơn đang đọc phiếu cho, hiện trên Dynamic Island; màn Đọc phiếu đặt.
    var subject = ""
    /// Thẻ Dynamic Island và thời gian chạy nền của lần đọc đang chạy: rời app hay khóa máy lúc chờ AI thì vẫn đọc xong.
    private var live: LiveJob?
    private var hold: BackgroundHold?
    private var turn = 0
    private var loadingState = false
    /// Sau một lần hỏng vì mạng: mạng đổi (bật 4G, về Wi-Fi có Internet) thì tự đọc lại một lần.
    private var watcher: NWPathMonitor?
    private var watchedPath: NWPath?

    init() {
        provider = FormAISettings.provider
        loadProviderState()
    }

    deinit { watcher?.cancel() }

    /// Đọc lại nhà cung cấp, model và khóa đã lưu (đổi ở Cài đặt › Đọc phiếu bằng AI rồi quay về).
    func reloadSettings() {
        let saved = FormAISettings.provider
        if saved != provider { provider = saved } else { loadProviderState() }
    }

    private func loadProviderState() {
        loadingState = true
        defer { loadingState = false }
        hasKey = !FormAIKeys.key(for: provider).isEmpty
        editsKey = !hasKey
        keyProblem = nil
        (modelChoice, customModel) = FormAISettings.choice(for: provider)
    }

    private func storeModel() {
        guard !loadingState else { return }
        FormAISettings.store(modelChoice, custom: customModel, for: provider)
    }

    var modelName: String {
        switch modelChoice {
        case .saver: return provider.defaultModel
        case .stronger: return provider.strongerModel
        case .other:
            let name = customModel.trimmingCharacters(in: .whitespacesAndNewlines)
            return name.isEmpty ? provider.defaultModel : name
        }
    }

    var isReading: Bool { phase == .reading }

    // MARK: Ảnh

    /// Ảnh vừa chụp bằng camera của app: cắt, nắn, xoay theo chiều chữ và làm rõ như trang quét GCN
    /// (`ScanImport.phonePage`), rồi nhận như ảnh chọn từ Ảnh. Xử lý không được thì đọc nguyên ảnh chụp.
    func load(photo shot: PhoneShot, enhancement: PageEnhancement?) {
        cancel()
        phase = .idle
        isPreparing = true
        preparing = Task {
            let (page, data) = await Task.detached(priority: .userInitiated) { () -> (Data?, Data?) in
                guard let data = shot.jpegData() else { return (nil, nil) }
                return (try? ScanImport.phonePage(fromImage: data, enhancement: enhancement), data)
            }.value
            guard !Task.isCancelled else { return }
            isPreparing = false
            preparing = nil
            guard let image = page ?? data else {
                phase = .failed("Ảnh phiếu không đọc được. Chụp lại.")
                return
            }
            load(image: image)
        }
    }

    /// Nhận một ảnh (HEIC, JPEG, PNG). Có khóa thì đọc luôn, khỏi bấm Đọc. False khi không phải ảnh mở được.
    @discardableResult
    func load(image data: Data) -> Bool {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0 else {
            phase = .failed("Ảnh phiếu không đọc được. Chụp lại.")
            return false
        }
        let options: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                        kCGImageSourceCreateThumbnailWithTransform: true,
                                        kCGImageSourceThumbnailMaxPixelSize: 2000]
        guard let shown = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            phase = .failed("Ảnh phiếu không đọc được. Chụp lại.")
            return false
        }
        cancel()
        image = data
        picture = UIImage(cgImage: shown)
        rows = []
        remarks = ""
        holderName = ""
        suggestsStronger = false
        phase = .idle
        if hasKey { read() }
        return true
    }

    // MARK: Khóa

    func saveKey(_ text: String) {
        do {
            try FormAIKeys.save(text, for: provider)
            keyProblem = nil
            refreshKey()
        } catch {
            keyProblem = error.localizedDescription
        }
    }

    func removeKey() {
        FormAIKeys.clear(for: provider)
        keyProblem = nil
        refreshKey()
    }

    /// Vừa có khóa mà ảnh đang chờ chưa đọc thì đọc luôn.
    func refreshKey() {
        let had = hasKey
        hasKey = !FormAIKeys.key(for: provider).isEmpty
        if hasKey { editsKey = false }
        if hasKey, !had, image != nil, rows.isEmpty, !isReading { read() }
    }

    // MARK: Đọc

    /// Gửi ảnh cho nhà đang chọn. Chưa có khóa thì mở ô nhập khóa, không gửi gì. `stronger`: đọc lại một lần bằng loại kỹ hơn.
    func read(stronger: Bool = false) {
        guard let image, !isReading else { return }
        let key = FormAIKeys.key(for: provider)
        guard !key.isEmpty else {
            hasKey = false
            editsKey = true
            return
        }
        let provider = provider
        let model = stronger ? provider.strongerModel : modelName
        stopWatchingNetwork()
        turn += 1
        let mine = turn
        phase = .reading
        suggestsStronger = false
        lane = nil
        endLive(.stopped)
        hold = BackgroundHold("Đọc phiếu")
        let who = LandForm.tidy(subject)
        live = LiveJob.start(.slip, subject: who.isEmpty ? "Đơn đang mở" : who, status: "AI đang đọc phiếu…",
                             detail: provider.title)
        // Thử mạng thường trước; Wi-Fi máy in không ra Internet thì gửi qua 4G, không phải rời Wi-Fi máy in.
        let transport = ParcelSlipRoutedTransport { [weak self] lane in
            Task { @MainActor in
                guard let self, self.turn == mine else { return }
                self.lane = lane
                if lane == .cellular { self.live?.update { $0.detail = "\(provider.title) · qua 4G" } }
            }
        }
        task = Task { [weak self] in
            do {
                let reading = try await ParcelSlipReader.read(image: image, provider: provider, apiKey: key, model: model,
                                                              transport: transport)
                guard let self, self.turn == mine else { return }
                self.finish(reading, provider: provider, model: model)
            } catch {
                guard let self, self.turn == mine else { return }
                self.fail(error, provider: provider, model: model)
            }
        }
    }

    func cancel() {
        stopWatchingNetwork()
        preparing?.cancel()
        preparing = nil
        isPreparing = false
        guard isReading else { return }
        turn += 1
        task?.cancel()
        task = nil
        phase = rows.isEmpty ? .idle : .done
        endLive(.stopped)
    }

    private func endLive(_ ending: LiveJob.Ending) {
        live?.end(ending)
        live = nil
        hold?.end()
        hold = nil
    }

    private func finish(_ reading: ParcelSlipReading, provider: ParcelSlipProvider, model: String) {
        task = nil
        rows = reading.rows
        remarks = LandForm.tidy(reading.remarks)
        holderName = PersonName.capitalized(reading.holderName)
        let canDoBetter = model != provider.strongerModel
        guard !rows.isEmpty else {
            suggestsStronger = canDoBetter
            phase = .failed("AI không thấy dòng thửa nào trong ảnh. Chụp lại cho rõ, hoặc gõ tay.")
            endLive(.failed("AI không thấy dòng thửa nào", detail: "Chụp lại cho rõ, hoặc gõ tay."))
            return
        }
        suggestsStronger = canDoBetter && rows.filter(\.unsure).count * 2 >= rows.count
        phase = .done
        let unsure = rows.filter(\.unsure).count
        endLive(.ready("Đọc được \(rows.count) dòng",
                       detail: unsure > 0 ? "\(unsure) dòng cần xem lại" : nil))
    }

    private func fail(_ error: Error, provider: ParcelSlipProvider, model: String) {
        task = nil
        if error is CancellationError {
            phase = rows.isEmpty ? .idle : .done
            endLive(.stopped)
            return
        }
        guard let failure = error as? ParcelSlipReader.Failure else {
            phase = .failed(error.localizedDescription)
            endLive(.failed("Chưa đọc được phiếu", detail: error.localizedDescription))
            return
        }
        switch failure {
        case .rejectedKey, .missingKey: editsKey = true
        case .unreadable: suggestsStronger = model != provider.strongerModel
        case .network: watchNetwork()
        default: break
        }
        phase = .failed(failure.message(for: provider))
        endLive(.failed("Chưa đọc được phiếu", detail: failure.message(for: provider)))
    }

    // MARK: Mạng

    /// Theo dõi mạng sau lần hỏng vì mạng. Lần báo đầu là mạng hiện tại (vừa hỏng), chỉ đọc lại khi mạng đổi thật.
    private func watchNetwork() {
        stopWatchingNetwork()
        let monitor = NWPathMonitor()
        monitor.pathUpdateHandler = { [weak self] path in
            Task { @MainActor in self?.networkChanged(path) }
        }
        watcher = monitor
        monitor.start(queue: .main)
    }

    private func networkChanged(_ path: NWPath) {
        guard watcher != nil else { return }
        guard let watchedPath else {
            watchedPath = path
            return
        }
        guard path != watchedPath else { return }
        self.watchedPath = path
        guard path.status == .satisfied, case .failed = phase, image != nil, hasKey, !isReading else { return }
        read()
    }

    private func stopWatchingNetwork() {
        watcher?.cancel()
        watcher = nil
        watchedPath = nil
    }

    // MARK: Đưa vào đơn

    /// Đưa các dòng (đã sửa) vào bảng thửa của đơn, áp dòng mẫu. Họ tên trên phiếu điền vào ô Họ và tên khi ô còn trống.
    @discardableResult
    func deliver(to draft: FormDraft, replacing: Bool) -> Int {
        let count = draft.insert(rows, replacing: replacing)
        if count > 0, !holderName.isEmpty, LandForm.tidy(draft.record.form.fullName).isEmpty {
            draft.record.form.fullName = holderName
        }
        return count
    }
}
