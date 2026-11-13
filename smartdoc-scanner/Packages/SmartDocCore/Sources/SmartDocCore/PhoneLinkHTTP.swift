import Foundation

/// Một yêu cầu HTTP/1.x từ điện thoại; máy chủ điền `body` sau khi đọc đủ theo `contentLength`.
public struct HTTPRequest: Sendable, Equatable {
    public var method: String
    public var path: String
    public var query: [String: String]
    public var headers: [String: String]
    public var body: Data

    public init(method: String, path: String, query: [String: String] = [:], headers: [String: String] = [:],
                body: Data = Data()) {
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body
    }

    /// Số âm hay chữ coi như 0; máy chủ tự kiểm header gốc để trả 400.
    public var contentLength: Int {
        guard let raw = headers["content-length"], let value = Int(raw), value >= 0 else { return 0 }
        return value
    }

    public var contentType: String? { headers["content-type"] }
}

public enum HTTPParseError: Error, Equatable {
    case malformedRequestLine
    case malformedHeader
    case headTooLarge
}

public enum HTTPParser {
    public static let maxHeadBytes = 32 * 1024
    private static let separator = Data("\r\n\r\n".utf8)

    /// Trả nil khi chưa nhận đủ phần đầu (chưa có "\r\n\r\n") và buffer còn dưới `maxHeadBytes`.
    /// `headEnd` là chỉ số byte ngay sau "\r\n\r\n"; `request.body` rỗng, thân do máy chủ đọc thêm theo `contentLength`.
    public static func parseHead(_ buffer: Data) throws -> (request: HTTPRequest, headEnd: Int)? {
        guard let range = buffer.range(of: separator) else {
            // Không giới hạn thì một kết nối gửi rác mãi sẽ ăn hết bộ nhớ.
            if buffer.count > maxHeadBytes { throw HTTPParseError.headTooLarge }
            return nil
        }
        if range.lowerBound - buffer.startIndex > maxHeadBytes { throw HTTPParseError.headTooLarge }
        let head = String(decoding: buffer[buffer.startIndex..<range.lowerBound], as: UTF8.self)
        let lines = head.components(separatedBy: "\r\n")

        let parts = lines[0].split(separator: " ", omittingEmptySubsequences: false)
        guard parts.count == 3, !parts[0].isEmpty, !parts[1].isEmpty, parts[2].hasPrefix("HTTP/") else {
            throw HTTPParseError.malformedRequestLine
        }
        let (path, query) = splitTarget(String(parts[1]))

        var headers: [String: String] = [:]
        for line in lines.dropFirst() {
            guard let colon = line.firstIndex(of: ":") else { throw HTTPParseError.malformedHeader }
            let name = line[..<colon].trimmingCharacters(in: .whitespaces).lowercased()
            guard !name.isEmpty else { throw HTTPParseError.malformedHeader }
            let value = line[line.index(after: colon)...].trimmingCharacters(in: .whitespaces)
            // Header lặp gộp bằng dấu phẩy như RFC 9110; Content-Length lặp vì thế thành không hợp lệ.
            headers[name] = headers[name].map { "\($0), \(value)" } ?? value
        }
        let request = HTTPRequest(method: String(parts[0]), path: path, query: query, headers: headers)
        return (request, range.upperBound - buffer.startIndex)
    }

    /// Proxy có thể gửi URL đầy đủ; chỉ giữ phần đường dẫn.
    private static func splitTarget(_ target: String) -> (String, [String: String]) {
        var rest = Substring(target)
        let lowered = target.lowercased()
        if lowered.hasPrefix("http://") || lowered.hasPrefix("https://") {
            rest = rest[rest.index(rest.startIndex, offsetBy: lowered.hasPrefix("http://") ? 7 : 8)...]
            if let slash = rest.firstIndex(where: { $0 == "/" || $0 == "?" }) {
                rest = rest[slash...]
            } else {
                rest = ""
            }
        }
        if let hash = rest.firstIndex(of: "#") { rest = rest[..<hash] }
        let rawPath: Substring
        let rawQuery: Substring
        if let mark = rest.firstIndex(of: "?") {
            rawPath = rest[..<mark]
            rawQuery = rest[rest.index(after: mark)...]
        } else {
            rawPath = rest
            rawQuery = ""
        }
        var path = rawPath.removingPercentEncoding ?? String(rawPath)
        if path.isEmpty { path = "/" }
        if !path.hasPrefix("/") { path = "/" + path }

        var query: [String: String] = [:]
        for pair in rawQuery.split(separator: "&") {
            let pieces = pair.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            let name = decode(pieces[0])
            guard !name.isEmpty, query[name] == nil else { continue }
            query[name] = pieces.count > 1 ? decode(pieces[1]) : ""
        }
        return (path, query)
    }

    /// Form gửi khoảng trắng dạng "+", phải đổi trước khi giải mã phần trăm để "%2B" vẫn là dấu cộng.
    private static func decode(_ raw: Substring) -> String {
        let spaced = raw.replacingOccurrences(of: "+", with: " ")
        return spaced.removingPercentEncoding ?? spaced
    }
}

public struct HTTPResponse: Sendable {
    public var status: Int
    public var headers: [(name: String, value: String)]
    public var body: Data

    public init(status: Int, headers: [(name: String, value: String)] = [], body: Data = Data()) {
        self.status = status
        self.headers = headers
        self.body = body
    }

    public static func html(_ html: String, status: Int = 200) -> HTTPResponse {
        HTTPResponse(status: status,
                     headers: [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store")],
                     body: Data(html.utf8))
    }

    /// Không mã hóa được thì trả 500 thay vì để điện thoại treo chờ.
    public static func json<T: Encodable>(_ value: T, status: Int = 200) -> HTTPResponse {
        guard let body = try? JSONEncoder().encode(value) else {
            return text("Không tạo được phản hồi.", status: 500)
        }
        return HTTPResponse(status: status,
                            headers: [("Content-Type", "application/json; charset=utf-8"), ("Cache-Control", "no-store")],
                            body: body)
    }

    public static func text(_ text: String, status: Int) -> HTTPResponse {
        HTTPResponse(status: status, headers: [("Content-Type", "text/plain; charset=utf-8")], body: Data(text.utf8))
    }

    static func reason(_ status: Int) -> String {
        switch status {
        case 100: "Continue"
        case 200: "OK"
        case 204: "No Content"
        case 400: "Bad Request"
        case 403: "Forbidden"
        case 404: "Not Found"
        case 405: "Method Not Allowed"
        case 409: "Conflict"
        case 411: "Length Required"
        case 413: "Payload Too Large"
        case 500: "Internal Server Error"
        default: "Status"
        }
    }

    /// Content-Length và Connection do máy chủ quyết, bỏ bản người gọi tự đặt để không bị trùng.
    public func serialized() -> Data {
        var head = "HTTP/1.1 \(status) \(Self.reason(status))\r\n"
        for header in headers {
            let name = header.name.lowercased()
            if name == "content-length" || name == "connection" { continue }
            head += "\(header.name): \(header.value)\r\n"
        }
        head += "Content-Length: \(body.count)\r\nConnection: close\r\n\r\n"
        var data = Data(head.utf8)
        data.append(body)
        return data
    }
}
