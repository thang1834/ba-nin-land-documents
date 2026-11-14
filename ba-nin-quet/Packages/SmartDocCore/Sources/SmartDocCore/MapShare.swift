import Foundation

// Bản đồ Mac đưa sang iPhone qua đồng bộ (`GET /sync/maps`, `GET /sync/map?path=`): các bộ bản đồ .dgn của giao diện Bá Nin
// (web) nằm trên Mac, `<thư mục Bá Nin>/data/<tỉnh>/<xã>/dau_vao/ban_do/<mã bộ>/…/*.dgn`, tên bộ có dấu lấy ở
// `data/<tỉnh>/<xã>/ban_do/bo_ban_do.json` ("Cẩm Lý", "Đan Hội-Ở"). Trên iPhone mỗi bộ thành một thư mục xã của kho bản đồ
// (`MapCatalog`): "<tên bộ>/DC 1.dgn". Sổ cấp giấy "<tên bộ>.xlsx" trong thư mục bản đồ của app Mac (nếu có, cùng tên bộ) đi kèm,
// để iPhone tìm được tên chủ, seri.
//
// iPhone giữ sổ các file đã lấy (`MapShareFile` theo đường dẫn): file mới hay đổi trên Mac thì tải lại, file Mac không còn
// đưa thì xóa; file người dùng tự chép từ app Tệp không nằm trong sổ nên không bao giờ bị xóa.

/// Một file Mac đưa sang iPhone.
public struct MapShareFile: Codable, Equatable, Hashable, Sendable {
    /// Đường dẫn trong kho bản đồ của iPhone, NFC, nối bằng "/": "Cẩm Lý/DC 1.dgn", sổ "Cẩm Lý.xlsx".
    public var path: String
    public var size: Int64
    /// Giờ sửa trên Mac, giây Unix (số nguyên: so khớp qua JSON không lệch phần lẻ giây).
    public var modified: Int64

    public init(path: String, size: Int64, modified: Int64) {
        self.path = path
        self.size = size
        self.modified = modified
    }
}

/// Danh sách Mac trả cho `/sync/maps`.
public struct MapShareList: Codable, Equatable, Sendable {
    public var files: [MapShareFile]
    /// Mac không có gì để đưa thì vì sao ("Chưa tìm thấy thư mục Bá Nin…"); nil khi có file.
    public var note: String?

    public init(files: [MapShareFile], note: String? = nil) {
        self.files = files
        self.note = note
    }
}

/// Nơi app Mac lấy bản đồ cho iPhone.
public struct MapShareSource: Equatable, Sendable {
    /// Thư mục Bá Nin (có `data/`); nil là chưa tìm thấy.
    public var baNin: URL?
    /// Thư mục bản đồ của app Mac, nơi có sổ cấp giấy "<xã>.xlsx"; nil là không đưa sổ.
    public var registers: URL?

    public init(baNin: URL? = nil, registers: URL? = nil) {
        self.baNin = baNin
        self.registers = registers
    }
}

/// Danh sách kèm chỗ đọc từng file trên Mac.
public struct MapShareCatalog: Sendable {
    public let list: MapShareList
    let sources: [String: URL]

    /// File thật trên Mac của một đường dẫn trong danh sách; nil khi danh sách không có (không đọc file ngoài danh sách).
    public func url(for path: String) -> URL? { sources[path.precomposedStringWithCanonicalMapping] }

    /// Số tờ .dgn trong danh sách.
    public var sheetCount: Int { list.files.filter { $0.path.lowercased().hasSuffix(".dgn") }.count }
}

/// Việc iPhone phải làm để khớp với Mac.
public struct MapSharePlan: Equatable, Sendable {
    public var download: [MapShareFile]
    public var remove: [String]

    public var isEmpty: Bool { download.isEmpty && remove.isEmpty }
}

public enum MapShare {
    // MARK: Mac — tìm và liệt kê

    /// Thư mục Bá Nin: có `data/cau_hinh.json`, hoặc `data/<tỉnh>/<xã>/dau_vao/ban_do`.
    public static func isBaNinFolder(_ folder: URL) -> Bool {
        let data = folder.appendingPathComponent("data", isDirectory: true)
        if FileManager.default.fileExists(atPath: data.appendingPathComponent("cau_hinh.json").path) { return true }
        return !mapFolders(data: data).isEmpty
    }

    /// Đoán thư mục Bá Nin khi người dùng chưa chọn: app Mac dựng từ `<Bá Nin>/ba-nin-quet` nên nguồn cập nhật dựng sẵn
    /// (`file:///…/ba-nin-quet/release/latest.json`) chỉ ra thư mục ấy; không được thì `~/Documents/jobs/ba-nin-land-documents`.
    public static func guessBaNinFolder(updateFeed: String?, home: URL) -> URL? {
        var candidates: [URL] = []
        if let feed = updateFeed, let url = URL(string: feed), url.isFileURL {
            var folder = url.deletingLastPathComponent()
            for _ in 0..<3 {
                candidates.append(folder)
                folder = folder.deletingLastPathComponent()
            }
        }
        candidates.append(home.appendingPathComponent("Documents/jobs/ba-nin-land-documents", isDirectory: true))
        return candidates.first(where: isBaNinFolder)
    }

    /// Mọi file Mac đưa sang iPhone. Địa bàn đang làm (`data/cau_hinh.json`) đi trước; bộ trùng tên với bộ đã có thì thêm
    /// mã bộ vào tên. Bộ không có tờ nào thì bỏ.
    public static func catalog(_ source: MapShareSource) -> MapShareCatalog {
        guard let baNin = source.baNin else {
            return MapShareCatalog(list: MapShareList(files: [], note: "Bá Nin Quét trên Mac chưa tìm thấy thư mục Bá Nin. Chọn ở Cài đặt › Đồng bộ trên Mac."),
                                   sources: [:])
        }
        let data = baNin.appendingPathComponent("data", isDirectory: true)
        var files: [MapShareFile] = []
        var sources: [String: URL] = [:]
        var usedNames = Set<String>()
        var titles: [String] = []
        for (input, maps) in mapFolders(data: data) {
            let names = setNames(in: maps.appendingPathComponent("bo_ban_do.json"))
            // Bộ: thư mục con có .dgn. Tờ nằm thẳng trong ban_do/ (bố cục phẳng cũ) thành bộ mang tên thư mục xã.
            var sets: [(code: String, folder: URL, files: [(path: String, url: URL)])] = []
            for child in entries(of: input) where isFolder(child) {
                let code = child.lastPathComponent.precomposedStringWithCanonicalMapping
                guard code != "raw", code != "sao_luu", !code.hasPrefix("_") else { continue }
                let sheets = sheets(under: child, prefix: "")
                if !sheets.isEmpty { sets.append((code, child, sheets)) }
            }
            let loose = entries(of: input).filter { !isFolder($0) && isSheet($0) && size(of: $0) > 0 }
            if !loose.isEmpty {
                sets.append((input.deletingLastPathComponent().deletingLastPathComponent().lastPathComponent, input,
                             loose.map { (name(of: $0), $0) }))
            }
            for set in sets {
                var title = clean(names[set.code] ?? set.code)
                if title.isEmpty { title = set.code }
                if usedNames.contains(title.lowercased()) { title = "\(title) (\(set.code))" }
                usedNames.insert(title.lowercased())
                titles.append(title)
                for (relative, url) in set.files {
                    let path = "\(title)/\(relative)"
                    guard sources[path] == nil, let file = shareFile(path: path, url: url) else { continue }
                    files.append(file)
                    sources[path] = url
                }
            }
        }
        if let registers = source.registers {
            let available = Dictionary(entries(of: registers).filter { !isFolder($0) && $0.pathExtension.lowercased() == "xlsx" }
                .map { (String(name(of: $0).dropLast(5)).lowercased(), $0) }, uniquingKeysWith: { first, _ in first })
            for title in titles {
                guard let url = available[title.lowercased()] else { continue }
                let path = "\(title).xlsx"
                if let file = shareFile(path: path, url: url) {
                    files.append(file)
                    sources[path] = url
                }
            }
        }
        let note = files.isEmpty ? "Giao diện Bá Nin trên Mac chưa có bản đồ .dgn nào (data/<địa bàn>/dau_vao/ban_do)." : nil
        return MapShareCatalog(list: MapShareList(files: files, note: note), sources: sources)
    }

    /// (`dau_vao/ban_do`, `ban_do`) của từng địa bàn có thư mục bản đồ; địa bàn đang làm trước, rồi theo tên.
    static func mapFolders(data: URL) -> [(input: URL, maps: URL)] {
        var current: String?
        if let raw = try? Data(contentsOf: data.appendingPathComponent("cau_hinh.json")),
           let json = try? JSONSerialization.jsonObject(with: raw) as? [String: Any], let value = json["dia_ban"] as? String {
            current = value.replacingOccurrences(of: "\\", with: "/").precomposedStringWithCanonicalMapping
        }
        var found: [(key: String, input: URL, maps: URL)] = []
        for province in entries(of: data) where isFolder(province) && !name(of: province).hasPrefix("_") {
            for commune in entries(of: province) where isFolder(commune) {
                let input = commune.appendingPathComponent("dau_vao/ban_do", isDirectory: true)
                guard isFolder(input) else { continue }
                found.append(("\(name(of: province))/\(name(of: commune))", input, commune.appendingPathComponent("ban_do", isDirectory: true)))
            }
        }
        return found.sorted { a, b in
            a.key == current || b.key == current ? a.key == current && b.key != current : a.key < b.key
        }.map { ($0.input, $0.maps) }
    }

    /// Mã bộ → tên hiển thị trong `bo_ban_do.json` ({"bo": {mã: {"ten": …}}}); file thiếu hay hỏng thì rỗng.
    static func setNames(in file: URL) -> [String: String] {
        guard let raw = try? Data(contentsOf: file),
              let json = try? JSONSerialization.jsonObject(with: raw) as? [String: Any],
              let sets = json["bo"] as? [String: Any] else { return [:] }
        var names: [String: String] = [:]
        for (code, value) in sets {
            if let title = (value as? [String: Any])?["ten"] as? String, !title.isEmpty {
                names[code.precomposedStringWithCanonicalMapping] = title.precomposedStringWithCanonicalMapping
            }
        }
        return names
    }

    /// Tên bộ làm tên thư mục: bỏ ký tự cắt đường dẫn, khoảng trắng thừa.
    static func clean(_ title: String) -> String {
        title.precomposedStringWithCanonicalMapping
            .replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: ":", with: "-")
            .trimmingCharacters(in: .whitespacesAndNewlines.union(CharacterSet(charactersIn: ".")))
    }

    /// Mọi .dgn dưới `folder` (đệ quy), đường dẫn tương đối NFC kèm URL thật.
    private static func sheets(under folder: URL, prefix: String) -> [(path: String, url: URL)] {
        var result: [(String, URL)] = []
        for child in entries(of: folder) {
            let relative = prefix.isEmpty ? name(of: child) : "\(prefix)/\(name(of: child))"
            if isFolder(child) {
                result += sheets(under: child, prefix: relative)
            } else if isSheet(child), size(of: child) > 0 {
                result.append((relative, child))
            }
        }
        return result
    }

    private static func shareFile(path: String, url: URL) -> MapShareFile? {
        guard let attributes = try? FileManager.default.attributesOfItem(atPath: url.path),
              let size = (attributes[.size] as? NSNumber)?.int64Value, size > 0 else { return nil }
        let modified = (attributes[.modificationDate] as? Date).map { Int64($0.timeIntervalSince1970.rounded(.down)) } ?? 0
        return MapShareFile(path: path, size: size, modified: modified)
    }

    // MARK: iPhone — so với sổ, tải, ghi

    /// Việc phải làm để kho iPhone khớp với `remote`. `held`: sổ các file đã lấy từ Mac. File mới hay đổi trên Mac thì tải;
    /// file có trong sổ mà Mac không còn đưa thì xóa. `refetchMissing` (người dùng bấm lấy): tải cả file trong sổ mà máy
    /// không còn hay khác cỡ (đã xóa tay); tự lấy thì không, để tờ người dùng xóa không tự quay lại.
    public static func plan(remote: [MapShareFile], held: [String: MapShareFile], refetchMissing: Bool,
                            localSize: (String) -> Int64?) -> MapSharePlan {
        var download: [MapShareFile] = []
        var offered = Set<String>()
        for file in remote where isSafe(file.path) && offered.insert(file.path).inserted {
            if held[file.path] != file {
                download.append(file)
            } else if refetchMissing, localSize(file.path) != file.size {
                download.append(file)
            }
        }
        let remove = held.keys.filter { !offered.contains($0) && isSafe($0) }.sorted()
        return MapSharePlan(download: download, remove: remove)
    }

    /// Đường dẫn tương đối không thoát ra ngoài kho: không rỗng, không bắt đầu bằng "/", không có "." hay "..".
    public static func isSafe(_ path: String) -> Bool {
        guard !path.isEmpty, !path.hasPrefix("/"), !path.contains("\\") else { return false }
        return path.split(separator: "/", omittingEmptySubsequences: false).allSatisfy { !$0.isEmpty && $0 != "." && $0 != ".." }
    }

    /// Ghi một file tải về vào kho (ghi tạm rồi thay, file đang đọc dở không hỏng).
    public static func write(_ data: Data, root: URL, path: String) throws {
        guard isSafe(path) else { throw FormSyncError.server("Đường dẫn bản đồ không hợp lệ: \(path)") }
        let target = root.appendingPathComponent(path)
        try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: target, options: .atomic)
    }

    /// Danh sách của Mac; nil khi Mac là bản cũ chưa có đường này (404).
    public static func list(transport: FormSyncTransport) async throws -> MapShareList? {
        let (status, data) = try await transport.send("GET", "/sync/maps", query: [:], body: nil)
        if status == 404 { return nil }
        return try FormSyncClient.decode(status, data)
    }

    public static func download(_ path: String, transport: FormSyncTransport) async throws -> Data {
        let (status, data) = try await transport.send("GET", "/sync/map", query: ["path": path], body: nil)
        guard (200..<300).contains(status) else { try FormSyncClient.fail(status, data) }
        return data
    }

    // MARK: Nội bộ

    private static func entries(of folder: URL) -> [URL] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        return names.filter { !$0.hasPrefix(".") && !$0.hasPrefix("~$") }
            .sorted { $0.localizedStandardCompare($1) == .orderedAscending }
            .map { folder.appendingPathComponent($0) }
    }

    private static func isFolder(_ url: URL) -> Bool {
        var folder: ObjCBool = false
        return FileManager.default.fileExists(atPath: url.path, isDirectory: &folder) && folder.boolValue
    }

    private static func isSheet(_ url: URL) -> Bool { url.pathExtension.lowercased() == "dgn" }

    private static func size(of url: URL) -> Int64 {
        ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? NSNumber)?.int64Value ?? 0
    }

    private static func name(of url: URL) -> String { url.lastPathComponent.precomposedStringWithCanonicalMapping }
}
