import Foundation
import SmartDocCore

// FILE TẠM — XÓA KHI GHÉP VỚI GÓI "intake": lõi `SmartDocCore` sẽ có `ParcelSlipProvider` và
// `ParcelSlipReader.read(image:provider:apiKey:model:transport:)` thật, trùng tên với các khai báo dưới đây.
// File này chỉ để phần giao diện biên dịch và test được trước khi ghép.

/// Nhà cung cấp AI đọc phiếu kê thửa. `rawValue` là tên mục khóa API trong Keychain và đuôi của khóa cài đặt.
enum ParcelSlipProvider: String, Codable, CaseIterable, Sendable, Identifiable {
    case claude
    case openAI = "openai"
    case grok

    var id: String { rawValue }

    var title: String {
        switch self {
        case .claude: return "Claude"
        case .openAI: return "ChatGPT"
        case .grok: return "Grok"
        }
    }

    var company: String {
        switch self {
        case .claude: return "Anthropic"
        case .openAI: return "OpenAI"
        case .grok: return "xAI"
        }
    }

    /// Loại rẻ mà đủ việc của từng nhà: mặc định khi đọc phiếu.
    var defaultModel: String {
        switch self {
        case .claude: return "claude-haiku-5-5"
        case .openAI: return "gpt-6-luna"
        case .grok: return "grok-4.3"
        }
    }

    /// Loại kỹ hơn (đắt hơn), chỉ dùng khi người dùng chọn hoặc bấm đọc lại.
    var strongerModel: String {
        switch self {
        case .claude: return "claude-sonnet-5-5"
        case .openAI: return "gpt-6.1-terra"
        case .grok: return "grok-4.7"
        }
    }

    var keyPage: String {
        switch self {
        case .claude: return "console.anthropic.com"
        case .openAI: return "platform.openai.com"
        case .grok: return "console.x.ai"
        }
    }
}

extension ParcelSlipReader {
    /// Bản tạm: chỉ Claude đi tiếp vào hàm đọc của khung lõi; hai nhà còn lại chờ bản thật của lõi.
    static func read(image: Data, provider: ParcelSlipProvider, apiKey: String, model: String? = nil,
                     transport: ParcelSlipTransport? = nil) async throws -> ParcelSlipReading {
        guard provider == .claude else { throw Failure.unreadable("bản này chưa gọi được \(provider.title)") }
        return try await read(image: image, apiKey: apiKey, transport: transport)
    }
}
