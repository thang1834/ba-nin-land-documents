import CoreGraphics
import Foundation

/// Những thứ điện thoại gửi cho một Đơn đăng ký: hai mặt căn cước, chữ ký, và ảnh phiếu kê thửa. Ảnh phiếu không lưu vào
/// hồ sơ: nó vào thẳng sheet "Đọc phiếu bằng AI" đang mở trên Mac, chờ người dùng bấm Đọc. `rawValue` là khóa trong URL và
/// JSON.
public enum FormLinkItem: String, Codable, CaseIterable, Sendable {
    case front = "truoc"
    case back = "sau"
    case signature = "chu_ky"
    case slip = "phieu"

    public var title: String {
        switch self {
        case .front: "Mặt trước"
        case .back: "Mặt sau"
        case .signature: "Chữ ký"
        case .slip: "Phiếu kê thửa"
        }
    }
}

/// Trạng thái đơn đang mở, gửi cho điện thoại. Không có đường dẫn file; họ tên và số chỉ để người chụp đối chiếu.
public struct FormLinkState: Codable, Equatable, Sendable {
    public struct Entry: Codable, Equatable, Sendable {
        /// Thẻ đã cắt được (với chữ ký luôn true).
        public var cropped: Bool
        /// Lời nhắc chụp lại, câu tiếng Việt.
        public var warnings: [String]

        public init(cropped: Bool, warnings: [String] = []) {
            self.cropped = cropped
            self.warnings = warnings
        }
    }

    /// Mã đơn đang mở; đổi khi Mac bấm "Đơn mới".
    public var form: String
    /// Tăng mỗi lần ảnh đổi.
    public var revision: Int
    /// Khóa là `FormLinkItem.rawValue`; chỉ có mục đã gửi.
    public var items: [String: Entry]
    /// Họ tên đã đọc được trên thẻ ("" khi chưa).
    public var name: String
    /// Số CCCD đã đọc được.
    public var number: String
    /// Mac đang mở "Đọc phiếu bằng AI" cho đơn này: trang hiện mục chụp phiếu kê thửa. Ảnh phiếu gửi khi sheet đã đóng
    /// thì không có chỗ nhận.
    public var slip: Bool

    public init(form: String, revision: Int = 0, items: [String: Entry] = [:], name: String = "", number: String = "",
                slip: Bool = false) {
        self.form = form
        self.revision = revision
        self.items = items
        self.name = name
        self.number = number
        self.slip = slip
    }

    /// Bản trạng thái chưa có khóa `slip` (Mac cũ hơn) đọc ra là không mở sheet.
    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        form = try values.decode(String.self, forKey: .form)
        revision = try values.decode(Int.self, forKey: .revision)
        items = try values.decode([String: Entry].self, forKey: .items)
        name = try values.decode(String.self, forKey: .name)
        number = try values.decode(String.self, forKey: .number)
        slip = try values.decodeIfPresent(Bool.self, forKey: .slip) ?? false
    }
}

/// Trả lời cho /upload và /remove: câu hiện trên điện thoại, kèm trạng thái mới để trang vẽ lại ngay, không đợi lần hỏi sau.
public struct FormLinkReply: Codable, Equatable, Sendable {
    public var ok: Bool
    public var message: String
    public var state: FormLinkState?

    public init(ok: Bool, message: String, state: FormLinkState? = nil) {
        self.ok = ok
        self.message = message
        self.state = state
    }
}

enum FormLinkRoute: Equatable, Sendable {
    case page(authorized: Bool)
    case state
    /// POST "/upload?item=&form=" — thân là ảnh; `form` là đơn mà điện thoại tưởng đang mở.
    case upload(item: FormLinkItem, form: String)
    /// POST "/remove?item=&form=" — bỏ ảnh đã gửi.
    case remove(item: FormLinkItem, form: String)
    case forbidden
    case methodNotAllowed
    case badRequest(String)
    case tooLarge
    case notFound
}

enum FormLinkRouter {
    /// Token so sánh nguyên văn. Trang "/" không bao giờ bị cấm: không có token thì trang chỉ bảo quét QR.
    /// Thứ tự kiểm như `PhoneLinkRouter`: đường dẫn → method → token → tham số → thân.
    static func route(_ request: HTTPRequest, token: String) -> FormLinkRoute {
        let method = request.method.uppercased()
        let expected: String
        switch request.path {
        case "/", "/state": expected = "GET"
        case "/upload", "/remove": expected = "POST"
        default: return .notFound
        }
        guard method == expected else { return .methodNotAllowed }

        // Token rỗng nghĩa là Mac chưa sẵn sàng: không để chuỗi rỗng khớp chuỗi rỗng.
        let authorized = !token.isEmpty && request.query["t"] == token
        if request.path == "/" { return .page(authorized: authorized) }
        guard authorized else { return .forbidden }
        if request.path == "/state" { return .state }

        guard let item = FormLinkItem(rawValue: request.query["item"] ?? "") else {
            return .badRequest("Loại ảnh phải là truoc, sau, chu_ky hoặc phieu.")
        }
        // Mã đơn rỗng không bao giờ khớp, kể cả khi Mac chưa mở đơn nào.
        guard let form = request.query["form"], !form.isEmpty else {
            return .badRequest("Thiếu mã đơn. Tải lại trang rồi thử lại.")
        }
        if request.path == "/remove" { return .remove(item: item, form: form) }
        guard !request.body.isEmpty else { return .badRequest("Ảnh gửi lên bị trống.") }
        guard request.body.count <= FormLinkHub.maxUpload else { return .tooLarge }
        return .upload(item: item, form: form)
    }
}

/// Máy chủ của cửa sổ Đơn đăng ký: điện thoại quét mã QR, chụp hai mặt căn cước, ký tên, và chụp phiếu kê thửa cho đơn đang
/// mở trên Mac.
/// Riêng với "Quét từ nhiều điện thoại" (`PhoneLinkHub`): cổng khác, token khác, không dùng chung trạng thái.
@MainActor
public final class FormLinkHub: ObservableObject {
    /// Những gì hub cần từ app, gom một chỗ để test thay từng phần.
    public struct Backend {
        /// Ảnh điện thoại gửi cho đơn đang mở. App xử lý (cắt thẻ, chuẩn chữ ký, đọc tên) rồi trả lời.
        public var receive: @MainActor (FormLinkItem, Data) async -> FormLinkReply
        /// Bỏ một ảnh đã gửi.
        public var remove: @MainActor (FormLinkItem) async -> FormLinkReply
        public var state: @MainActor () -> FormLinkState

        public init(receive: @escaping @MainActor (FormLinkItem, Data) async -> FormLinkReply,
                    remove: @escaping @MainActor (FormLinkItem) async -> FormLinkReply,
                    state: @escaping @MainActor () -> FormLinkState) {
            self.receive = receive
            self.remove = remove
            self.state = state
        }
    }

    public nonisolated static let preferredPort: UInt16 = 8788
    /// Ảnh gửi lên lớn nhất (byte); quá thì 413.
    public nonisolated static let maxUpload = 25 * 1024 * 1024
    static let movedOn = "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp."

    public let token: String
    public let address: String
    public private(set) var port: UInt16 = 0
    public private(set) var qr: CGImage?

    private var server: PhoneLinkServer?
    private let backend: Backend
    /// Việc cuối hàng đợi; mọi lần gửi và bỏ ảnh nối vào sau nó.
    private var tail: Task<Void, Never>?

    init(token: String, address: String, backend: Backend) {
        self.token = token
        self.address = address
        self.backend = backend
    }

    public var url: String { "http://\(address):\(port)/?t=\(token)" }

    /// Mở máy chủ trên mọi giao diện; cổng quen bận thì lấy cổng bất kỳ (QR mang cổng thật nên người quét không cần biết).
    /// Không có mạng → `PhoneLinkError.noNetwork`.
    public static func start(port: UInt16 = preferredPort, backend: Backend) async throws -> FormLinkHub {
        guard let address = LANAddress.primaryIPv4() else { throw PhoneLinkError.noNetwork }
        let hub = FormLinkHub(token: PhoneLinkID.random(10), address: address, backend: backend)
        let handler = handler(for: hub)
        let server: PhoneLinkServer
        do {
            server = try await PhoneLinkServer.start(port: port, handler: handler)
        } catch {
            server = try await PhoneLinkServer.start(port: 0, handler: handler)
        }
        hub.attach(server)
        return hub
    }

    /// Handler chỉ giữ tham chiếu yếu: hub đã dừng thì yêu cầu tới muộn được trả lời rõ, không giữ hub sống thêm.
    static func handler(for hub: FormLinkHub) -> PhoneLinkServer.Handler {
        { [weak hub] request in
            guard let hub else { return .text("SmartDoc Scanner đã dừng nhận.", status: 503) }
            return await hub.handle(request)
        }
    }

    func attach(_ server: PhoneLinkServer) {
        self.server = server
        port = server.port
        qr = QRCode.image(url, side: 512)
    }

    /// Đóng cổng. Ảnh đang xử lý vẫn đi hết hàng đợi, chỉ không nhận thêm.
    public func stop() {
        server?.stop()
        server = nil
    }

    /// Một yêu cầu từ trang web; tách khỏi mạng để test gọi thẳng.
    public func handle(_ request: HTTPRequest) async -> HTTPResponse {
        switch FormLinkRouter.route(request, token: token) {
        case .page(let authorized):
            return .html(FormLinkPage.html(token: authorized ? token : nil))
        case .state:
            return .json(backend.state())
        case .upload(let item, let form):
            let body = request.body
            return await enqueue { await self.deliver(form: form) { await self.backend.receive(item, body) } }
        case .remove(let item, let form):
            return await enqueue { await self.deliver(form: form) { await self.backend.remove(item) } }
        case .forbidden:
            return .json(FormLinkReply(ok: false, message: "Mã phiên không còn đúng. Quét lại mã QR trên Mac."), status: 403)
        case .methodNotAllowed:
            return .text("", status: 405)
        case .badRequest(let reason):
            return .json(FormLinkReply(ok: false, message: reason), status: 400)
        case .tooLarge:
            let megabytes = Self.maxUpload / (1024 * 1024)
            let message = "Ảnh quá lớn (trên \(megabytes) MB). Chụp lại bằng camera của điện thoại."
            return .json(FormLinkReply(ok: false, message: message), status: 413)
        case .notFound:
            return .text("Không có trang này.", status: 404)
        }
    }

    /// Một hàng đợi cho mọi máy: việc sau chờ việc trước, để hai mặt thẻ gửi sát nhau không cùng lúc ghi vào một đơn.
    private func enqueue<T: Sendable>(_ work: @escaping @MainActor () async -> T) async -> T {
        let previous = tail
        let task = Task { () -> T in
            await previous?.value
            return await work()
        }
        tail = Task { _ = await task.value }
        return await task.value
    }

    /// Chạy trong hàng đợi. Đơn được kiểm ngay trước khi giao cho app, không phải lúc yêu cầu tới: ảnh chờ trong hàng từ
    /// trước khi Mac bấm "Đơn mới" không được rơi vào đơn của người kế tiếp.
    private func deliver(form: String, _ work: @MainActor () async -> FormLinkReply) async -> HTTPResponse {
        let current = backend.state()
        guard current.form == form else {
            return .json(FormLinkReply(ok: false, message: Self.movedOn, state: current), status: 409)
        }
        var reply = await work()
        // Trang vẽ lại theo trạng thái trong trả lời; app quên kèm thì lấy trạng thái lúc này.
        if reply.state == nil { reply.state = backend.state() }
        return .json(reply)
    }
}
