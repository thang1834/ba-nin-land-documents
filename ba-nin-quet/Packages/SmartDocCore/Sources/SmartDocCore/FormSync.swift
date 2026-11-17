import CryptoKit
import Foundation

/// Đồng bộ lô Đơn đăng ký đất đai giữa Mac và iPhone trong cùng mạng nội bộ.
///
/// Mac là máy chủ (`FormSyncHub`, cổng `preferredPort`, quảng bá Bonjour `serviceType`), iPhone là máy khách
/// (`FormSyncClient`) ghép một lần bằng mã QR rồi tự đồng bộ mỗi khi mở app. Lô đơn đồng bộ hết; lô quét GCN chỉ những lô
/// tạo trong `scanWindowDays` ngày gần nhất (`inScope`), vì lô quét nặng (cả trăm MB một ngày) mà iPhone chỉ cần lô đang
/// làm. Lô quét ra ngoài cửa sổ thì thôi đồng bộ: ở yên trên máy nào máy đó, xóa ở một máy không xóa theo máy kia.
///
/// Lô quét: Mac là kho chính, giữ tất cả; xóa lô hay hồ sơ quét trên iPhone không bao giờ xóa trên Mac. iPhone chỉ giữ lô
/// quét tạo hôm nay (`phoneScanCutoff`), và lô hôm nay trên iPhone luôn đúng như Mac (`mirrorsMac`): hồ sơ hay lô iPhone đã
/// xóa mà Mac còn thì lần đồng bộ sau tải về lại; muốn bỏ hẳn thì xóa trên Mac, iPhone xóa theo. Lô ngày trước đã lên Mac đủ
/// thì tự bỏ khỏi iPhone, lô ngày cũ của Mac không tải về; lô ngày cũ còn trên iPhone (chưa gửi đủ) mà iPhone xóa bớt thì
/// Mac giữ, iPhone không tải lại (`FormSyncBase.Entry.hidden` / `dropped`). Lô đơn đồng bộ hai chiều như dưới đây, kể cả xóa.
/// Ngoại lệ duy nhất: hồ sơ quét iPhone bỏ bằng nút giữ một bản của hồ sơ trùng seri (`FormSyncClient.removeOnMac`) thì Mac
/// xóa theo nếu Mac chưa sửa nó.
///
/// Ảnh toàn khung của trang đã cắt (`PageRecord.originalFile`) trong lô quét cũng theo luật Mac là kho chính: hồ sơ đã khớp
/// với Mac thì iPhone xóa file đó, và không tải file đó của Mac về; sổ ghi hai bên giữ nguyên (BatchStore+Originals).
///
/// Cách gộp: iPhone nhớ dấu băm từng đơn ở cả hai máy sau lần đồng bộ trước (`FormSyncBase`), nên biết bên nào đã đổi gì.
/// Đơn chỉ đổi một bên thì lấy bên đó; xóa một bên mà bên kia chưa sửa thì xóa cả hai; cả hai cùng sửa một đơn thì giữ
/// bản sửa sau (`CaseRecord.modifiedAt`), bản thua được cất ở `.sync-trash` của kho. Hồ sơ quét không mang mốc sửa (file
/// lô quét giữ nguyên như bản trước), nên cả hai cùng sửa một hồ sơ quét thì giữ bản của Mac. Hai lô cùng tên chưa đồng bộ lần nào
/// (mỗi máy tự tạo lô "13.11.26") được gộp làm một, mang mã lô của Mac.
public enum FormSync {
    /// Đổi khi hình dạng các yêu cầu đổi. Trường mới trong đơn không cần đổi số này: hai bên tự kiểm bằng dấu băm.
    /// 2: có lô quét (tóm tắt mang loại lô và ngày tạo, iPhone gửi mốc cửa sổ `from`).
    public static let protocolVersion = 2
    /// Lô quét tạo trong chừng này ngày gần nhất (kể cả hôm nay) thì đồng bộ.
    public static let scanWindowDays = 7
    public static let serviceType = "_smartdoc-sync._tcp"
    public static let preferredPort: UInt16 = 8790
    /// Scheme của đường dẫn ghép trong mã QR, app iPhone đăng ký để Camera mở thẳng app.
    public static let pairScheme = "smartdoc-sync"
    public static let tokenHeader = "x-smartdoc-token"
    public static let deviceNameHeader = "x-smartdoc-device-name"

    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.sortedKeys]
        e.dateEncodingStrategy = .iso8601
        return e
    }()

    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    /// Dấu băm nội dung một hồ sơ. Mỗi máy tự băm hồ sơ của mình, nên hai bản app khác trường vẫn so được với chính nó.
    public static func digest(_ record: CaseRecord) -> String {
        hex(SHA256.hash(data: (try? encoder.encode(record)) ?? Data()))
    }

    static func hex<D: Sequence>(_ digest: D) -> String where D.Element == UInt8 {
        digest.map { String(format: "%02x", $0) }.joined()
    }

    /// Đầu ngày xa nhất còn trong cửa sổ lô quét. iPhone tính rồi gửi cho Mac, để hai bên dùng đúng một mốc.
    public static func scanCutoff(now: Date = Date(), calendar: Calendar = .current) -> Date {
        let today = calendar.startOfDay(for: now)
        return calendar.date(byAdding: .day, value: -(scanWindowDays - 1), to: today) ?? today
    }

    /// Lô quét iPhone giữ: tạo trong chừng này ngày gần nhất (1 là chỉ hôm nay). Lô cũ hơn đã lên Mac đủ thì iPhone bỏ,
    /// lô cũ hơn của Mac thì iPhone không tải về. Lô đơn không theo luật này.
    public static let phoneScanKeepDays = 1

    /// Mốc ngày của `phoneScanKeepDays`: lô quét tạo trước mốc này là lô ngày cũ.
    public static func phoneScanCutoff(now: Date = Date(), calendar: Calendar = .current) -> Date {
        let today = calendar.startOfDay(for: now)
        return calendar.date(byAdding: .day, value: -(phoneScanKeepDays - 1), to: today) ?? today
    }

    /// Lô quét iPhone đang giữ (tạo từ `phoneScanCutoff`): trên iPhone luôn đúng như Mac. Hồ sơ hay lô iPhone đã xóa mà
    /// Mac còn thì tải về lại; Mac không bao giờ xóa theo iPhone.
    public static func mirrorsMac(createdAt: Date, now: Date = Date()) -> Bool {
        createdAt >= phoneScanCutoff(now: now)
    }

    /// Lô có được đồng bộ không: lô đơn luôn có; lô quét khi tạo từ `from` trở đi. Loại và ngày tạo của một lô không bao giờ
    /// đổi, nên hai máy luôn thấy cùng một kết quả cho cùng một lô.
    public static func inScope(kind: BatchKind?, createdAt: Date, from: Date) -> Bool {
        kind == .landForm || createdAt >= from
    }

    static let isoFormatter: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()
}

/// Dấu băm của một hồ sơ, theo đúng thứ tự trong lô.
public struct FormSyncCaseDigest: Codable, Hashable, Sendable {
    public let id: UUID
    public let hash: String

    public init(id: UUID, hash: String) {
        self.id = id
        self.hash = hash
    }
}

/// Tóm tắt một lô đơn: đủ để biết lô có đổi so với lần đồng bộ trước không, không cần tải cả manifest.
public struct FormSyncBatchSummary: Codable, Hashable, Sendable {
    public let id: UUID
    public let name: String
    /// Nil là lô quét.
    public let kind: BatchKind?
    public let createdAt: Date
    public let revision: Int
    public let cases: [FormSyncCaseDigest]

    public init(id: UUID, name: String, kind: BatchKind?, createdAt: Date, revision: Int, cases: [FormSyncCaseDigest]) {
        self.id = id
        self.name = name
        self.kind = kind
        self.createdAt = createdAt
        self.revision = revision
        self.cases = cases
    }

    public init(batch: Batch) {
        self.init(id: batch.id, name: batch.name, kind: batch.kind, createdAt: batch.createdAt, revision: batch.revision,
                  cases: batch.cases.map { FormSyncCaseDigest(id: $0.id, hash: FormSync.digest($0)) })
    }

    public func inScope(from: Date) -> Bool { FormSync.inScope(kind: kind, createdAt: createdAt, from: from) }

    public var hashes: [UUID: String] {
        Dictionary(cases.map { ($0.id, $0.hash) }, uniquingKeysWith: { first, _ in first })
    }
}

/// Mac tự giới thiệu: iPhone kiểm đúng Mac đã ghép và cùng giao thức.
public struct FormSyncHello: Codable, Equatable, Sendable {
    public let protocolVersion: Int
    public let device: UUID
    public let name: String

    public init(protocolVersion: Int = FormSync.protocolVersion, device: UUID, name: String) {
        self.protocolVersion = protocolVersion
        self.device = device
        self.name = name
    }
}

/// Kết nối Google (OAuth client) của Mac, gửi cho iPhone đã ghép để đăng nhập Drive mà không phải dán Client ID
/// (`GET /sync/google`). Client Desktop có secret: Google coi secret của app cài trên máy là không giữ kín được, và kênh
/// đồng bộ đã chở cả hồ sơ quét, nên gửi được. Mac chưa kết nối Google thì trả 404.
public struct FormSyncGoogleClient: Codable, Equatable, Sendable {
    public let clientID: String
    public let clientSecret: String?

    public init(clientID: String, clientSecret: String?) {
        self.clientID = clientID.trimmingCharacters(in: .whitespacesAndNewlines)
        let secret = clientSecret?.trimmingCharacters(in: .whitespacesAndNewlines)
        self.clientSecret = secret?.isEmpty == false ? secret : nil
    }

    /// Client ID đúng dạng của Google (`….apps.googleusercontent.com`); sai dạng thì nil, Mac không gửi.
    public init?(validID clientID: String, clientSecret: String?) {
        let client = FormSyncGoogleClient(clientID: clientID, clientSecret: clientSecret)
        guard GoogleOAuth(clientID: client.clientID, clientSecret: client.clientSecret) != nil else { return nil }
        self = client
    }
}

/// Bản app iPhone mới nhất Mac đang giữ (`scripts/update-all.sh` gửi tới), cho mục Cập nhật phần mềm của iPhone
/// (`GET /sync/app-update`). Mac chưa có bản iPhone nào thì trả 404. Số phiên bản theo kiểu Apple (`27.2`, `27.2.1`, xem
/// `scripts/update-all.sh`), build tăng dần.
public struct FormSyncAppUpdate: Codable, Equatable, Sendable {
    public let version: String
    public let build: Int
    public let notes: String?

    public init(version: String, build: Int, notes: String? = nil) {
        self.version = version
        self.build = build
        let notes = notes?.trimmingCharacters(in: .whitespacesAndNewlines)
        self.notes = notes?.isEmpty == false ? notes : nil
    }

    /// Mới hơn bản đang chạy: so số phiên bản theo từng phần (`27.10` sau `27.9`), bằng nhau thì so build.
    public func isNewer(than version: String, build: Int) -> Bool {
        switch self.version.compare(version, options: .numeric) {
        case .orderedDescending: true
        case .orderedAscending: false
        case .orderedSame: self.build > build
        }
    }
}

/// iPhone nhờ Mac cài bản mới (`POST /sync/app-update`). App iPhone không tự thay mình được: Mac cài qua cáp hay Wi‑Fi như
/// lúc cài lần đầu. `device` là mã máy (UDID) Mac ghi vào app lúc dựng cho máy ấy (khóa `SDDeviceID` của Info.plist), để
/// Mac cài đúng máy; `version`, `build` là bản iPhone vừa thấy, Mac đã có bản khác thì từ chối để iPhone hỏi lại.
public struct FormSyncInstallRequest: Codable, Equatable, Sendable {
    public let device: String
    public let version: String
    public let build: Int

    public init(device: String, version: String, build: Int) {
        self.device = device
        self.version = version
        self.build = build
    }

    public init(device: String, update: FormSyncAppUpdate) {
        self.init(device: device, version: update.version, build: update.build)
    }

    /// UDID của iPhone: 40 chữ số hex (máy cũ) hay dạng `00008130-0006751E0168001C`. Mac đưa chuỗi này vào lệnh cài nên chỉ
    /// nhận đúng các ký tự đó.
    public static func isDeviceID(_ text: String) -> Bool {
        (20...40).contains(text.count) && text.allSatisfy { $0.isHexDigit || $0 == "-" }
    }
}

/// Mọi lô đơn của Mac. `batches` nil khi `tag` trùng mã iPhone gửi lên: không có gì đổi từ lần hỏi trước.
public struct FormSyncState: Codable, Sendable {
    public let tag: String
    public let batches: [FormSyncBatchSummary]?

    public init(tag: String, batches: [FormSyncBatchSummary]?) {
        self.tag = tag
        self.batches = batches
    }

    public static func tag(of batches: [FormSyncBatchSummary]) -> String {
        let data = (try? FormSync.encoder.encode(batches.sorted { $0.id.uuidString < $1.id.uuidString })) ?? Data()
        return FormSync.hex(SHA256.hash(data: data))
    }
}

/// Một lô kèm tóm tắt băm từ đúng bản đó (không phải bản lúc hỏi `state`, có thể đã cũ).
public struct FormSyncBatchReply: Codable, Sendable {
    public let batch: Batch
    public let summary: FormSyncBatchSummary
}

/// Phần của lô đi qua đồng bộ. Mốc xuất, tải Drive, revision là của riêng từng máy nên không đi theo.
public struct FormSyncContent: Codable, Equatable, Sendable {
    public var id: UUID
    public var name: String
    /// Nil là lô quét.
    public var kind: BatchKind?
    public var createdAt: Date
    public var cases: [CaseRecord]

    public init(id: UUID, name: String, kind: BatchKind?, createdAt: Date, cases: [CaseRecord]) {
        self.id = id
        self.name = name
        self.kind = kind
        self.createdAt = createdAt
        self.cases = cases
    }

    public init(batch: Batch) {
        self.init(id: batch.id, name: batch.name, kind: batch.kind, createdAt: batch.createdAt, cases: batch.cases)
    }

    var files: [String] { cases.flatMap(\.allFiles) }

    /// Bản không còn nhắc tới các ảnh toàn khung `names`: trang giữ nguyên, chỉ thôi có ảnh để cắt lại từ đầu.
    func droppingOriginals(_ names: Set<String>) -> FormSyncContent {
        var copy = self
        for index in copy.cases.indices {
            for kind in DocumentKind.allCases {
                var pages = copy.cases[index].pages(kind)
                guard pages.contains(where: { $0.originalFile.map(names.contains) == true }) else { continue }
                for p in pages.indices where pages[p].originalFile.map(names.contains) == true { pages[p].originalFile = nil }
                copy.cases[index].setPages(pages, kind: kind)
            }
        }
        return copy
    }
}

/// iPhone gửi bản đã gộp của một lô cho Mac ghi.
public struct FormSyncApplyRequest: Codable, Sendable {
    public let content: FormSyncContent
    /// Revision của lô trên Mac mà bản gộp dựa vào; nil là lô mới, Mac chưa có. Mac đã đổi lô từ lúc đó thì từ chối (409).
    public let expectedRevision: Int?
    /// Dấu băm từng hồ sơ do iPhone tính. Mac băm lại sau khi đọc: khác nhau là một bên thiếu trường của bên kia (khác bản).
    public let digests: [FormSyncCaseDigest]

    public init(content: FormSyncContent, expectedRevision: Int?) {
        self.content = content
        self.expectedRevision = expectedRevision
        digests = content.cases.map { FormSyncCaseDigest(id: $0.id, hash: FormSync.digest($0)) }
    }
}

public struct FormSyncReply: Codable, Sendable {
    public let ok: Bool
    public let message: String?
    public let summary: FormSyncBatchSummary?
    /// File trang mà Mac chưa có, iPhone phải gửi trước.
    public let missing: [String]?

    public init(ok: Bool, message: String? = nil, summary: FormSyncBatchSummary? = nil, missing: [String]? = nil) {
        self.ok = ok
        self.message = message
        self.summary = summary
        self.missing = missing
    }
}

/// File trang Mac đã nhận trọn cho một lô mà chưa ghi vào lô (`GET /sync/incoming`): tên → số byte. Lượt trước đứt giữa
/// chừng hay Mac từ chối vì lô vừa đổi (409) thì iPhone chỉ gửi phần còn thiếu, không gửi lại từ đầu. Mac bản cũ chưa có
/// yêu cầu này: iPhone coi như Mac chưa nhận gì.
public struct FormSyncIncoming: Codable, Equatable, Sendable {
    public let files: [String: Int]

    public init(files: [String: Int]) {
        self.files = files
    }
}

/// Mac đã ghép: in vào mã QR trên Mac, iPhone giữ lại để tự nối.
public struct FormSyncPeer: Codable, Equatable, Sendable {
    public var device: UUID
    public var name: String
    /// IPv4 của Mac lúc ghép; đổi mạng thì iPhone tìm lại qua Bonjour theo `device`.
    public var hosts: [String]
    public var port: UInt16
    public var token: String

    public init(device: UUID, name: String, hosts: [String], port: UInt16, token: String) {
        self.device = device
        self.name = name
        self.hosts = hosts
        self.port = port
        self.token = token
    }

    /// `smartdoc-sync://pair?d=…&n=…&h=ip1,ip2&p=…&t=…`
    public var pairURL: URL {
        var parts = URLComponents()
        parts.scheme = FormSync.pairScheme
        parts.host = "pair"
        parts.queryItems = [
            URLQueryItem(name: "d", value: device.uuidString),
            URLQueryItem(name: "n", value: name),
            URLQueryItem(name: "h", value: hosts.joined(separator: ",")),
            URLQueryItem(name: "p", value: String(port)),
            URLQueryItem(name: "t", value: token),
        ]
        return parts.url ?? URL(string: "\(FormSync.pairScheme)://pair")!
    }

    public init?(pairURL url: URL) {
        guard url.scheme?.lowercased() == FormSync.pairScheme, url.host?.lowercased() == "pair",
              let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems else { return nil }
        func value(_ name: String) -> String? { items.first { $0.name == name }?.value }
        guard let device = value("d").flatMap(UUID.init(uuidString:)),
              let port = value("p").flatMap(UInt16.init), port > 0,
              let token = value("t"), FormLinkHub.isUsableToken(token) else { return nil }
        let hosts = (value("h") ?? "").split(separator: ",").map(String.init).filter { !$0.isEmpty }
        self.init(device: device, name: value("n") ?? "Mac", hosts: hosts, port: port, token: token)
    }
}

/// Những gì iPhone nhớ sau lần đồng bộ thành công trước với một Mac: tên lô và dấu băm từng đơn ở cả hai máy.
public struct FormSyncBase: Codable, Equatable, Sendable {
    public struct Entry: Codable, Equatable, Sendable {
        public var name: String
        /// Loại và ngày tạo của lô, để biết lô đã ra khỏi cửa sổ đồng bộ (thôi theo dõi) hay bị xóa. Ghi nhớ từ bản chỉ có lô
        /// đơn không có hai trường này: coi là lô đơn.
        public var kind: BatchKind?
        public var createdAt: Date?
        /// Mã hồ sơ → dấu băm trên máy này (iPhone).
        public var local: [String: String]
        /// Mã hồ sơ → dấu băm trên máy kia (Mac).
        public var remote: [String: String]
        /// Lô quét: hồ sơ máy này đã xóa mà Mac vẫn giữ. Không gửi đi xóa, không tải lại, không có trong `local` / `remote`;
        /// ghi lô lên Mac thì chen lại đúng chỗ cũ. Nil như rỗng (ghi nhớ từ bản trước).
        public var hidden: [String]?
        /// Lô quét máy này đã bỏ (người dùng xóa, hay lô ngày cũ tự bỏ) mà Mac vẫn giữ: thôi đồng bộ, không tải lại, trừ khi
        /// máy này lại có lô cùng tên gộp vào (khi ấy các hồ sơ cũ vẫn ẩn).
        public var dropped: Bool?

        public init(name: String, kind: BatchKind?, createdAt: Date, local: [UUID: String], remote: [UUID: String],
                    hidden: Set<UUID> = []) {
            self.name = name
            self.kind = kind
            self.createdAt = createdAt
            self.local = Dictionary(uniqueKeysWithValues: local.map { ($0.key.uuidString, $0.value) })
            self.remote = Dictionary(uniqueKeysWithValues: remote.filter { !hidden.contains($0.key) }
                .map { ($0.key.uuidString, $0.value) })
            self.hidden = hidden.isEmpty ? nil : hidden.map(\.uuidString).sorted()
        }

        public var hiddenIDs: Set<UUID> { Set((hidden ?? []).compactMap(UUID.init(uuidString:))) }
        public var isDropped: Bool { dropped == true }

        /// Bỏ cả lô khỏi máy này, Mac giữ: mọi hồ sơ của Mac (lần trước và `also`, bản Mac đang có) thành hồ sơ ẩn.
        mutating func drop(also ids: [UUID] = []) {
            let all = Set(remote.keys).union(hidden ?? []).union(local.keys).union(ids.map(\.uuidString))
            hidden = all.sorted()
            local = [:]
            remote = [:]
            dropped = true
        }

        public func inScope(from: Date) -> Bool {
            guard let createdAt else { return true }
            return FormSync.inScope(kind: kind, createdAt: createdAt, from: from)
        }

        func local(_ id: UUID) -> String? { local[id.uuidString] }
        func remote(_ id: UUID) -> String? { remote[id.uuidString] }

        func matchesLocal(_ summary: FormSyncBatchSummary) -> Bool {
            summary.name == name && Self.same(summary, local)
        }

        /// Hồ sơ ẩn (máy này đã xóa) không tính: Mac sửa chúng không phải việc của máy này.
        func matchesRemote(_ summary: FormSyncBatchSummary) -> Bool {
            let hidden = Set(hidden ?? [])
            let cases = summary.cases.filter { !hidden.contains($0.id.uuidString) }
            return summary.name == name && Self.same(cases, remote)
        }

        private static func same(_ summary: FormSyncBatchSummary, _ hashes: [String: String]) -> Bool {
            same(summary.cases, hashes)
        }

        private static func same(_ cases: [FormSyncCaseDigest], _ hashes: [String: String]) -> Bool {
            cases.count == hashes.count && cases.allSatisfy { hashes[$0.id.uuidString] == $0.hash }
        }
    }

    public var peer: UUID
    public var batches: [String: Entry]
    /// `FormSyncState.tag` của Mac ngay sau lần đồng bộ trước; trùng thì Mac không đổi gì.
    public var remoteTag: String?

    public init(peer: UUID, batches: [String: Entry] = [:], remoteTag: String? = nil) {
        self.peer = peer
        self.batches = batches
        self.remoteTag = remoteTag
    }

    public subscript(id: UUID) -> Entry? {
        get { batches[id.uuidString] }
        set { batches[id.uuidString] = newValue }
    }
}

/// Luật gộp một lô giữa hai máy. Hàm thuần, không đụng đĩa hay mạng.
public enum FormSyncMerge {
    public enum Outcome: Equatable, Sendable {
        /// Hai bên đã như nhau.
        case keep
        /// Máy kia đã xóa lô, máy này không sửa gì từ lần trước: xóa ở máy này.
        case deleteLocal
        case deleteRemote
        /// Ghi bản gộp vào máy này (`local`), gửi cho máy kia (`remote`), hoặc cả hai.
        case write(FormSyncContent, local: Bool, remote: Bool)
    }

    /// `local`, `remote`: lô đầy đủ ở hai máy (nil là máy đó không có); `localHashes`, `remoteHashes`: dấu băm do chính máy đó
    /// tính; `base`: lần đồng bộ trước (nil là chưa đồng bộ lô này lần nào).
    public static func outcome(local: Batch?, localHashes: [UUID: String], remote: Batch?, remoteHashes: [UUID: String],
                               base: FormSyncBase.Entry?) -> Outcome {
        switch (local, remote) {
        case (nil, nil):
            return .keep
        case (let l?, nil):
            if let base, !changed(l, localHashes, name: base.name, base.local) { return .deleteLocal }
            return .write(FormSyncContent(batch: l), local: false, remote: true)
        case (nil, let r?):
            if let base, !changed(r, remoteHashes, name: base.name, base.remote) { return .deleteRemote }
            return .write(FormSyncContent(batch: r), local: true, remote: false)
        case (let l?, let r?):
            let merged = both(l, localHashes, r, remoteHashes, base: base)
            let writeLocal = merged.name != l.name || merged.cases != l.cases
            let writeRemote = merged.name != r.name || merged.cases != r.cases
            guard writeLocal || writeRemote else { return .keep }
            return .write(merged, local: writeLocal, remote: writeRemote)
        }
    }

    private static func changed(_ batch: Batch, _ hashes: [UUID: String], name: String, _ base: [String: String]) -> Bool {
        guard batch.name == name, batch.cases.count == base.count else { return true }
        return batch.cases.contains { hashes[$0.id] == nil || hashes[$0.id] != base[$0.id.uuidString] }
    }

    private static func both(_ l: Batch, _ lh: [UUID: String], _ r: Batch, _ rh: [UUID: String],
                             base: FormSyncBase.Entry?) -> FormSyncContent {
        let name: String
        if let base, l.name != base.name, r.name == base.name { name = l.name } else { name = r.name }

        let localCases = Dictionary(l.cases.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        let remoteCases = Dictionary(r.cases.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        var chosen: [UUID: CaseRecord] = [:]
        for id in Set(localCases.keys).union(remoteCases.keys) {
            let baseLocal = base?.local(id), baseRemote = base?.remote(id)
            switch (localCases[id], remoteCases[id]) {
            case (let lc?, let rc?):
                if lc == rc {
                    chosen[id] = rc
                    continue
                }
                let localChanged = lh[id] != baseLocal, remoteChanged = rh[id] != baseRemote
                if localChanged && !remoteChanged {
                    chosen[id] = lc
                } else if remoteChanged && !localChanged {
                    chosen[id] = rc
                } else {
                    chosen[id] = newer(lc, rc)
                }
            case (let lc?, nil):
                // Đã có ở Mac lúc đồng bộ trước mà nay mất: Mac đã xóa. iPhone chưa sửa thì xóa theo, đã sửa thì giữ lại.
                if baseRemote != nil, lh[id] == baseLocal { continue }
                chosen[id] = lc
            case (nil, let rc?):
                if baseLocal != nil, rh[id] == baseRemote { continue }
                chosen[id] = rc
            case (nil, nil):
                continue
            }
        }

        // Thứ tự theo Mac; đơn chỉ có ở iPhone chen ngay sau đơn đứng trước nó trên iPhone. Chưa có đơn nào đứng trước (lô
        // cùng tên của hai máy, hay đơn đầu lô) thì xếp theo giờ tạo.
        var order = r.cases.map(\.id).filter { chosen[$0] != nil }
        var anchor: Int?
        for record in l.cases where chosen[record.id] != nil {
            if let index = order.firstIndex(of: record.id) {
                anchor = index
                continue
            }
            let at: Int
            if let anchor {
                at = anchor + 1
            } else {
                at = order.firstIndex { (chosen[$0]?.createdAt ?? .distantPast) > record.createdAt } ?? order.count
            }
            order.insert(record.id, at: at)
            anchor = at
        }
        // Đánh số đơn cùng thửa ngay ở đây, đúng như kho sẽ làm khi ghi, để so với hai bên không thấy khác giả.
        var numbered = Batch(id: r.id, name: name, createdAt: r.createdAt, kind: r.kind)
        numbered.cases = order.compactMap { chosen[$0] }
        numbered.numberSameParcelForms()
        return FormSyncContent(id: r.id, name: name, kind: r.kind, createdAt: r.createdAt, cases: numbered.cases)
    }

    /// Cả hai máy cùng sửa một đơn: giữ bản sửa sau. Không biết mốc thì giữ bản của Mac.
    static func newer(_ local: CaseRecord, _ remote: CaseRecord) -> CaseRecord {
        (local.modifiedAt ?? .distantPast) > (remote.modifiedAt ?? .distantPast) ? local : remote
    }
}

public enum FormSyncError: LocalizedError, Equatable {
    /// Không nối được Mac qua mạng nội bộ.
    case unreachable
    /// Mã ghép không còn đúng (Mac đã đổi mã).
    case forbidden
    /// Máy trả lời không phải Mac đã ghép.
    case otherMac(String)
    /// Hai app khác bản: một bên không hiểu hết dữ liệu của bên kia.
    case versionMismatch
    /// Lô vừa đổi trong lúc đồng bộ; lần sau gộp lại.
    case changedDuringSync
    case missingFile(String)
    case server(String)

    public var errorDescription: String? {
        switch self {
        case .unreachable: "Không thấy Mac. Mở Bá Nin Quét trên Mac và nối cùng mạng Wi-Fi với iPhone."
        case .forbidden: "Mac đã đổi mã ghép. Quét lại mã QR trong Cài đặt › Đồng bộ trên Mac."
        case .otherMac(let name): "\(name) không phải Mac đã ghép. Quét lại mã QR trên Mac cần đồng bộ."
        case .versionMismatch: "Bá Nin Quét trên Mac và iPhone khác bản. Vào Cập nhật phần mềm trên cả hai máy để lên bản mới nhất rồi đồng bộ lại."
        case .changedDuringSync: "Lô vừa đổi trong lúc đồng bộ. App sẽ đồng bộ lại ngay."
        case .missingFile(let name): "Thiếu file \(name) của lô khi đồng bộ."
        case .server(let message): message
        }
    }
}
