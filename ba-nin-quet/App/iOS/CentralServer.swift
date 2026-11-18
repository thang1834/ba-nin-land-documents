import Foundation
import SmartDocCore
import UIKit

/// Máy chủ trung tâm Bá Nin trên iPhone (như bản Android, `trung_tam/` của kho chung): đăng nhập bằng mã ghép một lần (trang
/// Tiếp nhận hồ sơ trên máy tính → Ghép điện thoại → quét mã QR `https://<máy chủ>/?ghep=<mã>`), chọn địa bàn, rồi gọi các
/// tuyến `/api/v1/…` bằng phiên đó. Hiện chỉ dùng để lấy bản đồ (`MapServerFetch`).
///
/// - Phiên nằm trong Keychain; tài khoản (Gmail, họ tên, máy chủ, địa bàn, mã thiết bị) ở `SmartDoc/TrungTam.json`.
/// - Máy chủ trả 401 (phiên hết hạn, thiết bị bị thu hồi) thì coi như đã đăng xuất.
@MainActor
final class CentralServer: ObservableObject {
    static let shared = CentralServer()

    /// Máy chủ mặc định khi chỉ dán mã (không có liên kết), cùng địa chỉ bản Android dùng.
    static let defaultServer = URL(string: "https://app.banin.id.vn")!

    struct Area: Codable, Hashable, Identifiable {
        let id: Int
        let commune: String
        let province: String
    }

    struct Account: Codable, Equatable {
        var server: URL
        var email: String
        var name: String
        var deviceId: Int?
        var area: Area?
    }

    struct Failure: LocalizedError {
        let message: String
        let status: Int
        var errorDescription: String? { message }
    }

    @Published private(set) var account: Account?
    /// Địa bàn người này được cấp (quản trị viên: mọi địa bàn).
    @Published private(set) var areas: [Area] = []
    @Published private(set) var busy = false

    private let vault = KeychainVault(service: "vn.banin.quet.trung-tam", account: "phien")
    private static let accountURL: URL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("SmartDoc/TrungTam.json")

    private init() {
        if vault.load() != nil, let data = try? Data(contentsOf: Self.accountURL),
           let saved = try? JSONDecoder().decode(Account.self, from: data) {
            account = saved
        }
    }

    /// Dòng giá trị ở Cài đặt: địa bàn, hay Gmail khi chưa chọn địa bàn.
    var summary: String {
        guard let account else { return "" }
        return account.area?.commune ?? account.email
    }

    // MARK: Đăng nhập, đăng xuất

    /// Đăng nhập bằng liên kết / mã ghép; trả câu lỗi, nil khi xong.
    func signIn(_ text: String) async -> String? {
        guard let link = CentralPairLink(text) else {
            return "Không đọc được mã ghép. Trên máy tính mở trang Tiếp nhận hồ sơ, bấm Ghép điện thoại rồi quét mã QR."
        }
        busy = true
        defer { busy = false }
        let server = link.server ?? Self.defaultServer
        var body: [String: Any] = ["ma": link.code, "thiet_bi": ["ten": UIDevice.current.name, "loai": "ios"]]
        if account?.server == server, let id = account?.deviceId { body["thiet_bi_id"] = id }
        do {
            let data = try await Self.send(server: server, path: "/api/v1/dang-nhap/ma-ghep", method: "POST", token: nil,
                                           json: body)
            guard let object = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let token = object["phien"] as? String, !token.isEmpty else {
                return "Máy chủ trả lời lạ khi đăng nhập."
            }
            let person = object["nguoi"] as? [String: Any]
            try vault.save(token)
            account = Account(server: server, email: person?["email"] as? String ?? "", name: person?["ho_ten"] as? String ?? "",
                              deviceId: (object["thiet_bi_id"] as? NSNumber)?.intValue, area: nil)
            save()
            await loadAreas(prefer: (object["dia_ban_id"] as? NSNumber)?.intValue)
            return nil
        } catch {
            return (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func signOut() async {
        if account != nil, vault.load() != nil {
            _ = try? await request("/api/v1/dang-xuat", method: "POST", json: [:])
        }
        forget()
    }

    /// Bỏ phiên trên máy (không hỏi máy chủ).
    private func forget() {
        vault.clear()
        account = nil
        areas = []
        try? FileManager.default.removeItem(at: Self.accountURL)
    }

    // MARK: Địa bàn

    /// Đọc địa bàn được cấp. `prefer`: địa bàn của mã ghép; chưa chọn mà chỉ có một địa bàn thì chọn luôn.
    func loadAreas(prefer: Int? = nil) async {
        guard account != nil else { return }
        guard let data = try? await request("/api/v1/dia-ban"),
              let list = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return }
        areas = list.compactMap { item in
            guard let id = (item["id"] as? NSNumber)?.intValue else { return nil }
            return Area(id: id, commune: item["ten_xa"] as? String ?? "", province: item["ten_tinh"] as? String ?? "")
        }
        guard var current = account else { return }
        if let prefer, let area = areas.first(where: { $0.id == prefer }) {
            current.area = area
        } else if let chosen = current.area, let fresh = areas.first(where: { $0.id == chosen.id }) {
            current.area = fresh
        } else if areas.count == 1 {
            current.area = areas[0]
        } else if let chosen = current.area, !areas.contains(where: { $0.id == chosen.id }) {
            current.area = nil
        }
        let changed = current.area != account?.area
        account = current
        save()
        if changed { MapServerFetch.shared.areaChanged() }
    }

    func choose(_ area: Area) {
        guard var current = account, current.area != area else { return }
        current.area = area
        account = current
        save()
        MapServerFetch.shared.areaChanged()
    }

    private func save() {
        guard let account, let data = try? JSONEncoder().encode(account) else { return }
        try? FileManager.default.createDirectory(at: Self.accountURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: Self.accountURL, options: .atomic)
    }

    // MARK: Gọi máy chủ

    /// Gọi một tuyến của máy chủ đang đăng nhập; 401 thì đăng xuất trên máy rồi ném lỗi.
    func request(_ path: String, query: [URLQueryItem] = [], method: String = "GET", json: [String: Any]? = nil,
                 timeout: TimeInterval = 60) async throws -> Data {
        guard let account, let token = vault.load() else {
            throw Failure(message: "Chưa đăng nhập máy chủ Bá Nin (Cài đặt › Máy chủ Bá Nin).", status: 401)
        }
        do {
            return try await Self.send(server: account.server, path: path, query: query, method: method, token: token, json: json,
                                       timeout: timeout)
        } catch let failure as Failure where failure.status == 401 {
            forget()
            throw Failure(message: "Phiên đăng nhập máy chủ Bá Nin đã hết. Ghép lại ở Cài đặt › Máy chủ Bá Nin.", status: 401)
        }
    }

    private static func send(server: URL, path: String, query: [URLQueryItem] = [], method: String, token: String?,
                             json: [String: Any]?, timeout: TimeInterval = 30) async throws -> Data {
        guard var components = URLComponents(url: server.appendingPathComponent(path), resolvingAgainstBaseURL: false) else {
            throw Failure(message: "Địa chỉ máy chủ không hợp lệ.", status: 0)
        }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw Failure(message: "Địa chỉ máy chủ không hợp lệ.", status: 0) }
        var request = URLRequest(url: url, timeoutInterval: timeout)
        request.httpMethod = method
        if let token { request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        if let json {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: json)
        }
        let result: (Data, URLResponse)
        do {
            result = try await URLSession.shared.data(for: request)
        } catch {
            throw Failure(message: "Không kết nối được máy chủ Bá Nin (\(server.host ?? server.absoluteString)). Kiểm tra mạng rồi thử lại.",
                          status: 0)
        }
        let (data, response) = result
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(status) else {
            // Lỗi của máy chủ: {"loi": "<câu>", "ma": "<mã>"}.
            let object = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            let message = object?["loi"] as? String ?? "Máy chủ Bá Nin báo lỗi \(status)."
            throw Failure(message: message, status: status)
        }
        return data
    }
}
