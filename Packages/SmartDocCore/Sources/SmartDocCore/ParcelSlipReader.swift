import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Đường gửi yêu cầu HTTP, tách ra để test không cần mạng.
public protocol ParcelSlipTransport: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse)
}

/// Nhà cung cấp AI đọc phiếu. Người dùng chọn một nhà và nhập khóa API của riêng nhà đó.
public enum ParcelSlipProvider: String, Codable, CaseIterable, Sendable, Identifiable {
    case claude
    case openAI = "openai"
    case grok

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .claude: return "Claude"
        case .openAI: return "ChatGPT"
        case .grok: return "Grok"
        }
    }

    /// Công ty nhận ảnh, để giao diện nói rõ "Ảnh này sẽ được gửi tới …".
    public var company: String {
        switch self {
        case .claude: return "Anthropic"
        case .openAI: return "OpenAI"
        case .grok: return "xAI"
        }
    }

    /// Model mặc định: loại rẻ của từng nhà, đủ cho việc chép một bảng viết tay.
    public var defaultModel: String {
        switch self {
        case .claude: return "claude-haiku-5-5"
        case .openAI: return "gpt-6-luna"
        case .grok: return "grok-4.3"
        }
    }

    /// Model đắt hơn một bậc, để người dùng chuyển sang khi loại rẻ đọc chưa tốt.
    public var strongerModel: String {
        switch self {
        case .claude: return "claude-sonnet-5-5"
        case .openAI: return "gpt-6.1-terra"
        case .grok: return "grok-4.7"
        }
    }

    /// Nơi tạo khóa API.
    public var keyPage: String {
        switch self {
        case .claude: return "console.anthropic.com"
        case .openAI: return "platform.openai.com"
        case .grok: return "console.x.ai"
        }
    }

    var endpoint: URL {
        switch self {
        case .claude: return URL(string: "https://api.anthropic.com/v1/messages")!
        case .openAI: return URL(string: "https://api.openai.com/v1/responses")!
        case .grok: return URL(string: "https://api.x.ai/v1/responses")!
        }
    }
}

/// Đọc ảnh phiếu kê thửa viết tay bằng AI: Claude (Anthropic Messages API), ChatGPT (OpenAI Responses API) hoặc Grok
/// (xAI Responses API). Ảnh rời máy khi gọi `read`. Không ghi khóa, ảnh hay nội dung trả lời vào đâu cả.
public enum ParcelSlipReader {
    public enum Failure: LocalizedError, Equatable {
        case missingKey
        case rejectedKey
        case refused
        case rateLimited
        case network(String)
        case unreadable(String)
        /// Tài khoản ở nhà cung cấp (tên công ty) hết hạn mức hoặc hết tiền: chờ cũng không hết, phải nạp thêm.
        case outOfCredit(String)

        public var errorDescription: String? {
            switch self {
            case .missingKey: return "Chưa có khóa API. Nhập khóa trong Cài đặt rồi thử lại."
            case .rejectedKey: return "Khóa API không được chấp nhận. Kiểm tra lại khóa trong Cài đặt."
            case .refused: return "AI từ chối đọc ảnh này. Gõ tay các dòng của phiếu."
            case .rateLimited: return "Đang gọi AI quá nhanh hoặc hết hạn mức. Chờ một lát rồi thử lại."
            case .network(let reason): return "Không gọi được AI: \(reason)"
            case .unreadable(let reason): return "Không đọc được kết quả của AI: \(reason)"
            case .outOfCredit(let company):
                return "Tài khoản \(company) hết hạn mức hoặc hết tiền. Nạp thêm hoặc đổi sang nhà cung cấp khác rồi thử lại."
            }
        }

        /// Câu báo lỗi nói rõ khóa của nhà nào và tạo khóa ở đâu; các lỗi khác như `errorDescription`.
        public func message(for provider: ParcelSlipProvider) -> String {
            switch self {
            case .missingKey:
                return "Chưa có khóa API của \(provider.title). Tạo khóa ở \(provider.keyPage), nhập vào rồi thử lại."
            case .rejectedKey:
                return "Khóa API của \(provider.title) không được chấp nhận. Kiểm tra lại khóa ở \(provider.keyPage)."
            case .refused:
                return "\(provider.title) từ chối đọc ảnh này. Gõ tay các dòng của phiếu hoặc thử nhà cung cấp khác."
            default:
                return errorDescription ?? ""
            }
        }
    }

    /// Model Claude mặc định (bằng `ParcelSlipProvider.claude.defaultModel`).
    public static let model = "claude-haiku-5-5"

    // MARK: Gọi

    /// Gửi ảnh (JPEG, PNG, HEIC…) cho Claude và nhận các dòng của phiếu. `transport` nil thì dùng `URLSession`.
    public static func read(image: Data, apiKey: String,
                            transport: ParcelSlipTransport? = nil) async throws -> ParcelSlipReading {
        try await read(image: image, provider: .claude, apiKey: apiKey, transport: transport)
    }

    /// Gửi ảnh cho nhà cung cấp đã chọn. `model` nil hoặc rỗng thì dùng `provider.defaultModel`. Lỗi là `Failure`; tác vụ
    /// bị hủy giữa chừng thì ném `CancellationError`.
    public static func read(image: Data, provider: ParcelSlipProvider, apiKey: String, model: String? = nil,
                            transport: ParcelSlipTransport? = nil) async throws -> ParcelSlipReading {
        let request = try request(image: image, provider: provider, apiKey: apiKey, model: model)
        let body: Data, response: HTTPURLResponse
        do {
            (body, response) = try await (transport ?? ParcelSlipSession()).send(request)
        } catch let failure as Failure {
            throw failure
        } catch is CancellationError {
            throw CancellationError()
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch {
            throw Failure.network(reason(error))
        }
        return try parse(provider: provider, status: response.statusCode, body: body)
    }

    private static func reason(_ error: Error) -> String {
        guard let error = error as? URLError else { return "lỗi mạng" }
        switch error.code {
        case .notConnectedToInternet, .networkConnectionLost, .dataNotAllowed, .internationalRoamingOff:
            return "máy đang không có mạng. Kiểm tra mạng rồi thử lại."
        case .timedOut:
            return "chờ quá lâu chưa có trả lời. Thử lại."
        case .cannotFindHost, .cannotConnectToHost, .dnsLookupFailed:
            return "không kết nối được tới máy chủ. Kiểm tra mạng rồi thử lại."
        case .secureConnectionFailed, .serverCertificateUntrusted, .serverCertificateHasBadDate,
             .serverCertificateNotYetValid, .serverCertificateHasUnknownRoot:
            return "kết nối bảo mật không thành. Kiểm tra ngày giờ và mạng của máy rồi thử lại."
        default:
            return "lỗi mạng (\(error.code.rawValue)). Thử lại."
        }
    }

    // MARK: Yêu cầu

    /// Yêu cầu gửi Claude với model mặc định.
    public static func request(image: Data, apiKey: String) throws -> URLRequest {
        try request(image: image, provider: .claude, apiKey: apiKey)
    }

    /// Dựng yêu cầu HTTP cho một nhà cung cấp. Khóa rỗng → `.missingKey`; dữ liệu không phải ảnh → `.unreadable`.
    public static func request(image: Data, provider: ParcelSlipProvider, apiKey: String,
                               model: String? = nil) throws -> URLRequest {
        let key = apiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else { throw Failure.missingKey }
        let chosen = model?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let model = chosen.isEmpty ? provider.defaultModel : chosen
        let base64 = try jpeg(from: image).base64EncodedString()

        var request = URLRequest(url: provider.endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = timeout
        request.cachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: String
        switch provider {
        case .claude:
            request.setValue(key, forHTTPHeaderField: "x-api-key")
            request.setValue("2026-10-21", forHTTPHeaderField: "anthropic-version")
            // Máy chủ tự chuyển sang model dự phòng khi model chính từ chối: chỉ các model này có, nơi khác gửi là thừa
            // (Haiku 5.5 không có dự phòng phía máy chủ).
            let fallbacks = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5"].contains(where: model.hasPrefix)
            if fallbacks { request.setValue("server-side-fallback-2026-07-01", forHTTPHeaderField: "anthropic-beta") }
            let fallbackField = fallbacks ? "\"fallbacks\":\"default\"," : ""
            body = """
            {"model":\(quoted(model)),"max_tokens":16000,"thinking":{"type":"adaptive"},\
            "output_config":{"effort":"high","format":{"type":"json_schema","schema":\(schema)}},\
            \(fallbackField)\
            "messages":[{"role":"user","content":[\
            {"type":"image","source":{"type":"base64","media_type":"image/jpeg","data":"\(base64)"}},\
            {"type":"text","text":\(quoted(instructions))}]}]}
            """
        case .openAI, .grok:
            request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
            // "store": false: mặc định hai nơi này giữ yêu cầu và trả lời 30 ngày, mà đây là giấy tờ của người dân.
            body = """
            {"model":\(quoted(model)),"store":false,"input":[{"role":"user","content":[\
            {"type":"input_text","text":\(quoted(instructions))},\
            {"type":"input_image","image_url":"data:image/jpeg;base64,\(base64)",\
            "detail":"\(provider == .grok ? "high" : "auto")"}]}],\
            "text":{"format":{"type":"json_schema","name":"phieu_ke_thua","strict":true,"schema":\(schema)}}}
            """
        }
        request.httpBody = Data(body.utf8)
        return request
    }

    static let timeout: TimeInterval = 120

    /// Chuỗi thành hằng JSON có ngoặc kép.
    private static func quoted(_ text: String) -> String {
        let data = (try? JSONSerialization.data(withJSONObject: text, options: [.fragmentsAllowed])) ?? Data("\"\"".utf8)
        return String(decoding: data, as: UTF8.self)
    }

    /// Dạng trả lời bắt buộc. Viết tay thành chuỗi để giữ thứ tự khóa (bộ dựng JSON của Foundation xếp lại khóa): các
    /// dòng đứng trước lời nhắn chung, và trong mỗi dòng `note`, `unsure` đứng sau các ô đã đọc, là thứ tự hợp với việc
    /// đọc xong rồi mới nhận xét. Mọi object có đủ `required` và `additionalProperties: false`, không ràng buộc số hay
    /// độ dài: đúng luật "strict" của cả ba nhà.
    static let schema = """
    {"type":"object","properties":{"holder_name":{"type":"string"},"rows":{"type":"array","items":\
    {"type":"object","properties":{"sheet":{"type":"string"},"number":{"type":"string"},"area":{"type":"string"},\
    "place":{"type":"string"},"note":{"type":"string"},"unsure":{"type":"boolean"}},\
    "required":["sheet","number","area","place","note","unsure"],"additionalProperties":false}},\
    "remarks":{"type":"string"}},"required":["holder_name","rows","remarks"],"additionalProperties":false}
    """

    /// Lời dặn gửi kèm ảnh.
    static let instructions = """
    Đây là ảnh một phiếu kê các thửa đất viết tay. Hãy chép lại bảng trong phiếu.
    - Cột của phiếu khác nhau tùy nơi (số tờ bản đồ, số thửa, xứ đồng hay địa danh, diện tích, ghi chú…). Xếp vào: \
    sheet = số tờ, number = số thửa, area = diện tích, place = xứ đồng hay địa danh, note = ghi chú. Không chép cột số thứ tự.
    - Mỗi dòng của phiếu là một phần tử của rows, đúng thứ tự trên phiếu. Không bịa dòng, không gộp dòng, không bỏ dòng; \
    bỏ dòng tiêu đề và dòng tổng cộng.
    - Số chép đúng như viết. Diện tích giữ dấu phẩy thập phân như trên phiếu, không kèm đơn vị. Ô không có gì thì để \
    chuỗi rỗng.
    - Chỗ nào đọc không chắc (chữ số mờ, bị sửa, bị che) thì vẫn điền phương án hợp lý nhất, đặt unsure = true và nói \
    ngắn trong note là chưa chắc ở đâu.
    - holder_name là họ tên người kê khai ghi trên phiếu; không có thì chuỗi rỗng.
    - remarks để nói điều người dùng cần biết về cả phiếu (ảnh mờ, bị che, bị cắt mất dòng); không có gì thì chuỗi rỗng.
    """

    // MARK: Ảnh

    /// Cạnh dài tối đa của ảnh gửi đi: đủ nét cho chữ viết tay cả trang, mà yêu cầu vẫn gọn.
    static let maxEdge = 2200

    /// Ảnh gửi đi: JPEG đúng chiều (theo EXIF), nền trắng, cạnh dài tối đa `maxEdge`, nén 0,85. Dựng lại từ điểm ảnh nên
    /// ảnh HEIC của iPhone thành JPEG và mọi thông tin kèm ảnh (nơi chụp, máy chụp) không rời máy.
    static func jpeg(from data: Data) throws -> Data {
        let space = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
        guard !data.isEmpty, let source = CGImageSourceCreateWithData(data as CFData, nil),
              CGImageSourceGetCount(source) > 0,
              let decoded = ImageTools.decode(source, index: 0, maxEdge: CGFloat(maxEdge)),
              decoded.width > 0, decoded.height > 0,
              let context = CGContext(data: nil, width: decoded.width, height: decoded.height, bitsPerComponent: 8,
                                      bytesPerRow: 0, space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            throw Failure.unreadable("ảnh không mở được")
        }
        let frame = CGRect(x: 0, y: 0, width: decoded.width, height: decoded.height)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(frame)
        context.draw(decoded, in: frame)
        guard let flat = context.makeImage() else { throw Failure.unreadable("ảnh không mở được") }
        // Ảnh nhiều chi tiết mà vẫn quá nặng thì nén mạnh hơn: base64 còn làm thân yêu cầu to thêm một phần ba.
        for quality in [0.85, 0.7, 0.55] {
            let output = NSMutableData()
            let type = UTType.jpeg.identifier as CFString
            guard let destination = CGImageDestinationCreateWithData(output, type, 1, nil) else { break }
            let options = [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary
            CGImageDestinationAddImage(destination, flat, options)
            guard CGImageDestinationFinalize(destination) else { break }
            if output.length <= 3_500_000 || quality == 0.55 { return output as Data }
        }
        throw Failure.unreadable("ảnh không mở được")
    }

    // MARK: Trả lời

    /// Đọc trả lời của Claude.
    public static func parse(status: Int, body: Data) throws -> ParcelSlipReading {
        try parse(provider: .claude, status: status, body: body)
    }

    /// Đọc trả lời HTTP của một nhà cung cấp thành các dòng của phiếu, hoặc ném `Failure` nói vì sao không được.
    public static func parse(provider: ParcelSlipProvider, status: Int, body: Data) throws -> ParcelSlipReading {
        guard status == 200 else { throw failure(provider: provider, status: status, body: body) }
        guard let object = (try? JSONSerialization.jsonObject(with: body)) as? [String: Any] else {
            throw Failure.unreadable(body.isEmpty ? "máy chủ trả lời trống" : "trả lời không đúng dạng")
        }
        var text = ""
        switch provider {
        case .claude:
            // Xét lý do dừng trước khi đọc nội dung: từ chối hay bị cắt thì nội dung không theo dạng đã yêu cầu.
            let stop = object["stop_reason"] as? String
            if stop == "refusal" { throw Failure.refused }
            if stop == "max_tokens" { throw Failure.unreadable("kết quả bị cắt") }
            // Khối đầu có thể là "thinking" (rỗng), "fallback"…: tìm theo loại, không theo vị trí.
            for block in object["content"] as? [[String: Any]] ?? [] where block["type"] as? String == "text" {
                text += block["text"] as? String ?? ""
            }
        case .openAI, .grok:
            if let error = object["error"], !(error is NSNull) {
                throw Failure.unreadable(errorDetails(object).message ?? "máy chủ báo lỗi")
            }
            for item in object["output"] as? [[String: Any]] ?? [] where item["type"] as? String == "message" {
                for part in item["content"] as? [[String: Any]] ?? [] {
                    switch part["type"] as? String {
                    case "refusal": throw Failure.refused
                    case "output_text": text += part["text"] as? String ?? ""
                    default: break
                    }
                }
            }
            if object["status"] as? String == "incomplete" { throw Failure.unreadable("kết quả bị cắt") }
        }
        return try reading(from: text)
    }

    /// Chữ AI trả về phải là JSON đúng dạng đã yêu cầu; thiếu khóa hay sai kiểu là hỏng, không đoán.
    private static func reading(from text: String) throws -> ParcelSlipReading {
        guard !LandForm.tidy(text).isEmpty else { throw Failure.unreadable("AI không trả lời gì") }
        let malformed = Failure.unreadable("kết quả không đúng dạng")
        guard let object = (try? JSONSerialization.jsonObject(with: Data(text.utf8))) as? [String: Any],
              let holder = object["holder_name"] as? String, let remarks = object["remarks"] as? String,
              let items = object["rows"] as? [[String: Any]] else { throw malformed }
        let rows = try items.map { item -> ParcelSlipRow in
            guard let sheet = item["sheet"] as? String, let number = item["number"] as? String,
                  let area = item["area"] as? String, let place = item["place"] as? String,
                  let note = item["note"] as? String, let unsure = item["unsure"] as? NSNumber,
                  CFGetTypeID(unsure) == CFBooleanGetTypeID() else { throw malformed }
            return ParcelSlipRow(sheet: LandForm.tidy(sheet), number: LandForm.tidy(number), area: LandForm.tidy(area),
                                 place: LandForm.tidy(place), note: LandForm.tidy(note), unsure: unsure.boolValue)
        }
        return ParcelSlipReading(rows: rows, holderName: LandForm.tidy(holder), remarks: LandForm.tidy(remarks))
    }

    // MARK: Lỗi HTTP

    private struct ErrorDetails {
        var message: String?
        /// `error.type` và `error.code` của thân lỗi, chữ thường.
        var labels: [String] = []
    }

    /// Thân lỗi đọc phòng thủ: `error` có thể là object (`message`, `type`, `code`) hoặc một chuỗi.
    private static func errorDetails(_ object: [String: Any]?) -> ErrorDetails {
        guard let object else { return ErrorDetails() }
        var details = ErrorDetails()
        func take(_ source: [String: Any]) {
            if details.message == nil, let message = source["message"] as? String { details.message = message }
            for key in ["type", "code"] {
                if let label = source[key] as? String { details.labels.append(label.lowercased()) }
            }
        }
        if let error = object["error"] as? [String: Any] {
            take(error)
        } else if let error = object["error"] as? String {
            details.message = error
        }
        take(object)
        // Một dòng, không quá dài: câu này hiện thẳng cho người dùng.
        details.message = details.message.map { String(LandForm.tidy($0).prefix(300)) }.flatMap { $0.isEmpty ? nil : $0 }
        return details
    }

    private static func failure(provider: ParcelSlipProvider, status: Int, body: Data) -> Failure {
        let details = errorDetails((try? JSONSerialization.jsonObject(with: body)) as? [String: Any])
        // Hết tiền hay hết hạn mức chi tiêu: OpenAI và xAI báo bằng 429 như lúc gọi quá nhanh, phân biệt qua mã lỗi.
        let spent = details.labels.contains { label in
            ["insufficient_quota", "credit_balance_exhausted", "billing_error"].contains(label)
                || label.contains("spend_limit") || label.contains("usage_limit")
        }
        switch status {
        case 401, 403: return .rejectedKey
        case 402: return .outOfCredit(provider.company)
        case 429: return spent ? .outOfCredit(provider.company) : .rateLimited
        // 529: máy chủ Anthropic đang quá tải, chờ rồi thử lại như 429.
        case 529 where provider == .claude: return .rateLimited
        case 500...599: return .network("máy chủ \(provider.company) đang lỗi (\(status)). Thử lại sau ít phút.")
        case 400...499: return .unreadable(details.message ?? "yêu cầu không được nhận (\(status))")
        default: return .unreadable("máy chủ trả lời lạ (\(status))")
        }
    }
}

/// Đường gửi mặc định: phiên `URLSession` không lưu gì xuống đĩa (không cache, không cookie), chờ tối đa 120 giây.
struct ParcelSlipSession: ParcelSlipTransport {
    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = ParcelSlipReader.timeout
        configuration.timeoutIntervalForResource = ParcelSlipReader.timeout
        configuration.urlCache = nil
        configuration.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        configuration.httpCookieStorage = nil
        configuration.httpShouldSetCookies = false
        return URLSession(configuration: configuration)
    }()

    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let (data, response) = try await Self.session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        return (data, http)
    }
}
