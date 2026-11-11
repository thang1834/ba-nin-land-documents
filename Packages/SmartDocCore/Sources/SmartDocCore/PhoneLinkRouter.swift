import Foundation

public enum PhoneLinkRoute: Equatable, Sendable {
    case page(authorized: Bool)
    case join(name: String?)
    case state(lane: String)
    case newCase(lane: String)
    case upload(lane: String, kind: DocumentKind)
    case forbidden
    case methodNotAllowed
    case badRequest(String)
    /// GET "/thumb?lane=&page=" — ảnh xem trước của trang vừa lưu.
    case thumb(lane: String, page: String)
    /// POST "/retake?lane=[&cancel=1]" — ảnh tiếp theo thay trang vừa lưu, hoặc thôi.
    case retake(lane: String, cancel: Bool)
    /// POST "/delete?lane=&page=" — bỏ trang vừa lưu.
    case delete(lane: String, page: String)
    /// GET "/cases?lane=" — các hồ sơ của lô, để chọn hồ sơ cần bổ sung.
    case cases(lane: String)
    /// POST "/attach?lane=&case=" — ghim máy vào một hồ sơ đã có; mã để nguyên chuỗi, hub mới kiểm UUID.
    case attach(lane: String, caseID: String)
    case notFound
}

public enum PhoneLinkRouter {
    /// Token so sánh nguyên văn. Trang "/" không bao giờ bị cấm: không có token thì trang chỉ bảo quét QR.
    /// Thứ tự kiểm: đường dẫn → method → token → tham số.
    public static func route(_ request: HTTPRequest, token: String) -> PhoneLinkRoute {
        let method = request.method.uppercased()
        let expected: String
        switch request.path {
        case "/": expected = "GET"
        case "/join", "/new", "/upload", "/retake", "/delete", "/attach": expected = "POST"
        case "/state", "/thumb", "/cases": expected = "GET"
        default: return .notFound
        }
        guard method == expected else { return .methodNotAllowed }

        // Token rỗng nghĩa là Mac chưa sẵn sàng: không để chuỗi rỗng khớp chuỗi rỗng.
        let authorized = !token.isEmpty && request.query["t"] == token
        if request.path == "/" { return .page(authorized: authorized) }
        guard authorized else { return .forbidden }

        if request.path == "/join" {
            let name = request.query["name"]?.trimmingCharacters(in: .whitespacesAndNewlines)
            return .join(name: name?.isEmpty == false ? name : nil)
        }
        guard let lane = request.query["lane"], !lane.isEmpty else { return .badRequest("Thiếu mã điện thoại.") }
        switch request.path {
        case "/state": return .state(lane: lane)
        case "/new": return .newCase(lane: lane)
        case "/retake": return .retake(lane: lane, cancel: request.query["cancel"] == "1")
        case "/cases": return .cases(lane: lane)
        case "/attach":
            guard let caseID = request.query["case"], !caseID.isEmpty else { return .badRequest("Thiếu mã hồ sơ.") }
            return .attach(lane: lane, caseID: caseID)
        case "/thumb", "/delete":
            guard let page = request.query["page"], !page.isEmpty else { return .badRequest("Thiếu mã trang.") }
            return request.path == "/thumb" ? .thumb(lane: lane, page: page) : .delete(lane: lane, page: page)
        default:
            guard let kind = DocumentKind(rawValue: (request.query["kind"] ?? "").uppercased()) else {
                return .badRequest("Loại ảnh phải là GCN hoặc GT.")
            }
            guard !request.body.isEmpty else { return .badRequest("Ảnh gửi lên bị trống.") }
            return .upload(lane: lane, kind: kind)
        }
    }
}
