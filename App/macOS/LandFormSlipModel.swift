import AppKit
import ImageIO
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

// "Đọc phiếu bằng AI": người dùng chọn ảnh một phiếu kê thửa viết tay, bấm Đọc, app gửi ảnh cho nhà cung cấp AI đã chọn
// bằng khóa API của chính người dùng, rồi hiện các dòng đọc được để đối chiếu và sửa trước khi đưa vào đơn. Ảnh chỉ rời máy
// khi người dùng bấm Đọc.

/// Khóa API của từng nhà cung cấp, trong Keychain của người dùng (generic password, mỗi nhà một mục). Không bao giờ ghi
/// khóa vào `UserDefaults`, log hay thông báo.
@MainActor
enum LandFormAIKeys {
    static let service = "SmartDocScanner.ai"

    /// Kho khóa của một nhà cung cấp. Test thay bằng kho giả để không đụng Keychain thật.
    static var vault: (ParcelSlipProvider) -> TokenVault = { KeychainVault(service: service, account: $0.rawValue) }

    struct NotSaved: LocalizedError {
        var errorDescription: String? { "Không lưu được khóa vào Keychain. Mở khóa Keychain của máy rồi thử lại." }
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

/// Lựa chọn nhớ giữa các lần mở: nhà cung cấp và tên model của từng nhà.
@MainActor
enum LandFormAISettings {
    /// Test thay bằng `UserDefaults` riêng.
    static var defaults: UserDefaults = .standard

    static let providerKey = "parcelSlipProvider"
    static func modelKey(_ provider: ParcelSlipProvider) -> String { "parcelSlipModel.\(provider.rawValue)" }

    static var provider: ParcelSlipProvider {
        get { defaults.string(forKey: providerKey).flatMap(ParcelSlipProvider.init(rawValue:)) ?? .claude }
        set { defaults.set(newValue.rawValue, forKey: providerKey) }
    }

    /// Tên model đã lưu của một nhà; "" là loại tiết kiệm mặc định.
    static func model(for provider: ParcelSlipProvider) -> String {
        (defaults.string(forKey: modelKey(provider)) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func setModel(_ name: String, for provider: ParcelSlipProvider) {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        // Tên của loại tiết kiệm cũng lưu là rỗng: lõi đổi loại mặc định thì app theo, không kẹt ở tên cũ.
        defaults.set(trimmed == provider.defaultModel ? "" : trimmed, forKey: modelKey(provider))
    }
}

/// Ba mức model của một nhà cung cấp trong menu Model.
enum LandFormAIModelChoice: Hashable {
    /// Loại rẻ mà đủ việc: mặc định.
    case saver
    case stronger
    /// Tên model người dùng tự gõ (tên model đổi theo thời gian, không phải chờ bản app mới).
    case other
}

@MainActor
final class LandFormSlipModel: ObservableObject {
    /// Hàm gọi AI: ảnh, nhà cung cấp, khóa, tên model. Test thay bằng hàm giả; bản thật gọi lõi.
    typealias Reader = @Sendable (_ image: Data, _ provider: ParcelSlipProvider, _ apiKey: String, _ model: String) async throws
        -> ParcelSlipReading

    nonisolated static let liveReader: Reader = { image, provider, apiKey, model in
        try await ParcelSlipReader.read(image: image, provider: provider, apiKey: apiKey, model: model)
    }

    enum Phase: Equatable {
        case idle
        case reading
        case done
        case failed(String)
    }

    /// Ảnh phiếu đã chọn, nguyên dữ liệu file. Lõi thu nhỏ và đổi sang JPEG lúc gửi.
    @Published private(set) var image: Data?
    @Published private(set) var picture: NSImage?
    @Published var provider: ParcelSlipProvider {
        didSet {
            guard provider != oldValue else { return }
            LandFormAISettings.provider = provider
            loadProviderState()
        }
    }
    @Published var modelChoice = LandFormAIModelChoice.saver { didSet { if modelChoice != oldValue { storeModel() } } }
    @Published var customModel = "" { didSet { if customModel != oldValue { storeModel() } } }
    @Published private(set) var hasKey = false
    /// Đang hiện ô nhập khóa.
    @Published var editsKey = false
    @Published private(set) var keyProblem: String?
    @Published private(set) var phase = Phase.idle
    /// Các dòng đọc được, sửa được trước khi đưa vào đơn.
    @Published var rows: [ParcelSlipRow] = []
    @Published private(set) var remarks = ""
    @Published private(set) var holderName = ""
    /// Kết quả đáng ngờ (từ một nửa số dòng chưa chắc) hoặc không đọc được: mời đọc lại bằng loại kỹ hơn.
    @Published private(set) var suggestsStronger = false

    private let reader: Reader
    private var task: Task<Void, Never>?
    /// Lượt đọc hiện tại. Kết quả của lượt đã hủy hay đã bị thay về muộn thì bỏ.
    private var turn = 0
    private var loadingState = false

    init(reader: @escaping Reader = LandFormSlipModel.liveReader) {
        self.reader = reader
        provider = LandFormAISettings.provider
        loadProviderState()
    }

    /// Khóa và model của nhà đang chọn.
    private func loadProviderState() {
        loadingState = true
        defer { loadingState = false }
        hasKey = !LandFormAIKeys.key(for: provider).isEmpty
        editsKey = false
        keyProblem = nil
        let saved = LandFormAISettings.model(for: provider)
        if saved.isEmpty {
            modelChoice = .saver
            customModel = ""
        } else if saved == provider.strongerModel {
            modelChoice = .stronger
            customModel = ""
        } else {
            modelChoice = .other
            customModel = saved
        }
    }

    private func storeModel() {
        guard !loadingState else { return }
        switch modelChoice {
        case .saver: LandFormAISettings.setModel("", for: provider)
        case .stronger: LandFormAISettings.setModel(provider.strongerModel, for: provider)
        case .other: LandFormAISettings.setModel(customModel, for: provider)
        }
    }

    /// Tên model sẽ gọi theo lựa chọn đang có. "Khác…" mà chưa gõ tên thì vẫn là loại tiết kiệm.
    var modelName: String {
        switch modelChoice {
        case .saver: return provider.defaultModel
        case .stronger: return provider.strongerModel
        case .other:
            let name = customModel.trimmingCharacters(in: .whitespacesAndNewlines)
            return name.isEmpty ? provider.defaultModel : name
        }
    }

    /// Câu báo trước khi gửi: ảnh sẽ tới công ty nào.
    var sendNotice: String { "Ảnh này sẽ được gửi tới \(provider.company) để đọc." }

    var isReading: Bool { phase == .reading }

    // MARK: Ảnh

    /// Nhận dữ liệu một ảnh (HEIC, JPEG, PNG, TIFF…). False khi không phải ảnh mở được.
    @discardableResult
    func load(image data: Data) -> Bool {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0 else { return false }
        let options: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                        kCGImageSourceCreateThumbnailWithTransform: true,
                                        kCGImageSourceThumbnailMaxPixelSize: 2000]
        guard let shown = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { return false }
        cancel()
        image = data
        picture = NSImage(cgImage: shown, size: NSSize(width: shown.width, height: shown.height))
        // Ảnh mới thì kết quả của ảnh cũ không còn đúng.
        rows = []
        remarks = ""
        holderName = ""
        suggestsStronger = false
        phase = .idle
        return true
    }

    @discardableResult
    func load(file url: URL) -> Bool {
        guard let data = try? Data(contentsOf: url), load(image: data) else {
            phase = .failed("Không mở được \(url.lastPathComponent). Chọn file ảnh HEIC, JPEG hoặc PNG.")
            return false
        }
        return true
    }

    /// Ảnh trong bộ nhớ tạm: file ảnh chép từ Finder, hoặc ảnh chép từ Xem trước, Ảnh, ảnh chụp màn hình.
    @discardableResult
    func paste(from pasteboard: NSPasteboard = .general) -> Bool {
        let options: [NSPasteboard.ReadingOptionKey: Any] = [.urlReadingFileURLsOnly: true,
                                                             .urlReadingContentsConformToTypes: [UTType.image.identifier]]
        if let url = (pasteboard.readObjects(forClasses: [NSURL.self], options: options) as? [URL])?.first {
            return load(file: url)
        }
        let types = [UTType.heic, .jpeg, .png, .tiff].map { NSPasteboard.PasteboardType($0.identifier) }
        for type in types {
            if let data = pasteboard.data(forType: type), load(image: data) { return true }
        }
        phase = .failed("Bộ nhớ tạm không có ảnh. Chép ảnh phiếu rồi dán lại, hoặc chọn file.")
        return false
    }

    // MARK: Khóa

    /// Khóa của nhà đang chọn vừa được lưu hoặc xóa (ở ô nhập khóa): xem lại có khóa chưa, có rồi thì đóng ô nhập.
    func refreshKey() {
        hasKey = !LandFormAIKeys.key(for: provider).isEmpty
        if hasKey { editsKey = false }
    }

    func saveKey(_ text: String) {
        do {
            try LandFormAIKeys.save(text, for: provider)
            keyProblem = nil
            refreshKey()
        } catch {
            keyProblem = error.localizedDescription
        }
    }

    func removeKey() {
        LandFormAIKeys.clear(for: provider)
        keyProblem = nil
        refreshKey()
    }

    // MARK: Đọc

    /// Gửi ảnh cho nhà đang chọn. Đây là chỗ duy nhất ảnh rời máy. Chưa có khóa thì mở ô nhập khóa, không gọi gì.
    /// `stronger` đọc lại một lần bằng loại kỹ hơn mà không đổi lựa chọn Model đã lưu.
    func read(stronger: Bool = false) {
        guard let image, !isReading else { return }
        let key = LandFormAIKeys.key(for: provider)
        guard !key.isEmpty else {
            hasKey = false
            editsKey = true
            return
        }
        let provider = provider, reader = reader
        let model = stronger ? provider.strongerModel : modelName
        turn += 1
        let mine = turn
        phase = .reading
        suggestsStronger = false
        task = Task { [weak self] in
            do {
                let reading = try await reader(image, provider, key, model)
                guard let self, self.turn == mine else { return }
                self.finish(reading, provider: provider, model: model)
            } catch {
                guard let self, self.turn == mine else { return }
                self.fail(error, provider: provider, model: model)
            }
        }
    }

    func cancel() {
        guard isReading else { return }
        turn += 1
        task?.cancel()
        task = nil
        phase = rows.isEmpty ? .idle : .done
    }

    private func finish(_ reading: ParcelSlipReading, provider: ParcelSlipProvider, model: String) {
        task = nil
        rows = reading.rows
        remarks = LandForm.tidy(reading.remarks)
        holderName = LandForm.tidy(reading.holderName)
        let canDoBetter = model != provider.strongerModel
        guard !rows.isEmpty else {
            suggestsStronger = canDoBetter
            phase = .failed("AI không thấy dòng thửa nào trong ảnh. Chụp lại cho rõ, hoặc gõ tay.")
            return
        }
        suggestsStronger = canDoBetter && rows.filter(\.unsure).count * 2 >= rows.count
        phase = .done
    }

    private func fail(_ error: Error, provider: ParcelSlipProvider, model: String) {
        task = nil
        // Lượt đọc bị hủy giữa chừng không phải lỗi: về lại trạng thái trước khi đọc.
        if error is CancellationError {
            phase = rows.isEmpty ? .idle : .done
            return
        }
        guard let failure = error as? ParcelSlipReader.Failure else {
            phase = .failed(error.localizedDescription)
            return
        }
        switch failure {
        case .rejectedKey, .missingKey: editsKey = true
        case .unreadable: suggestsStronger = model != provider.strongerModel
        default: break
        }
        // Câu của lõi nói rõ khóa hay tài khoản của nhà nào.
        phase = .failed(failure.message(for: provider))
    }

    // MARK: Đưa vào đơn

    /// Đưa các dòng (đã sửa) vào bảng thửa của đơn, áp dòng mẫu. Họ tên trên phiếu điền vào ô Họ và tên khi ô đó còn trống.
    @discardableResult
    func deliver(to draft: LandFormDraft, replacing: Bool, placeInAddress: Bool = true) -> Int {
        let count = draft.insert(rows, replacing: replacing, placeInAddress: placeInAddress)
        if count > 0, !holderName.isEmpty, LandForm.tidy(draft.record.form.fullName).isEmpty {
            draft.record.form.fullName = holderName
        }
        return count
    }
}
