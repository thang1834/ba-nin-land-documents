import Foundation

/// Trạng thái tên của một hồ sơ.
public enum SerialStatus: String, Codable, Sendable {
    /// Chưa đọc xong.
    case pending
    /// Đạt quy tắc, app tự đặt.
    case auto
    /// Có đề xuất, chờ người dùng xác nhận.
    case suggested
    /// Người dùng đã xác nhận hoặc tự nhập.
    case confirmed
    /// Không đọc được.
    case missing

    /// Hồ sơ đã có tên dùng được để xuất.
    public var isNamed: Bool { self == .auto || self == .confirmed }
}

public struct PageRecord: Codable, Identifiable, Hashable, Sendable {
    public let id: UUID
    public var file: String
    public var width: Int
    public var height: Int
    /// Độ xoay theo chiều kim đồng hồ: 0, 90, 180, 270.
    public var rotation: Int
    /// Ảnh toàn khung trước khi cắt, nil nếu trang chưa bị cắt. Chỉ dùng để cắt lại và hoàn tác, không xuất.
    public var originalFile: String?
    /// Làm rõ áp dụng lúc dựng PDF, không đổi file của trang, nên độc lập với cắt và xoay.
    public var enhancement: PageEnhancement?
    /// Người dùng chọn giữ nguyên khổ trang gốc thay vì canh theo hình giấy.
    public var keepsFullPage: Bool?
    /// Mặt thẻ đo chắc lúc lưu (ảnh chân dung hay dòng mã), chỉ để tự đặt mặt trước lên trước. Nil với trang lưu từ
    /// trước khi app biết đo mặt thẻ, trang nhập từ file hay đo không chắc. Bản cũ bỏ trường này khi ghi lại: chỉ mất gợi ý, không sai gì, nên
    /// không cần nâng schema.
    public var cardSide: CardSide?
    /// Giới tính đọc được trên thẻ lúc lưu, chỉ để tự xếp thẻ của chồng lên trước thẻ của vợ. Nil như `cardSide`: bản cũ
    /// bỏ trường này khi ghi lại thì chỉ mất gợi ý.
    public var holderSex: CardHolderSex?

    public init(id: UUID = UUID(), file: String, width: Int, height: Int, rotation: Int = 0, originalFile: String? = nil,
                enhancement: PageEnhancement? = nil, keepsFullPage: Bool? = nil, cardSide: CardSide? = nil,
                holderSex: CardHolderSex? = nil) {
        self.id = id
        self.file = file
        self.width = width
        self.height = height
        self.rotation = rotation
        self.originalFile = originalFile
        self.enhancement = enhancement
        self.keepsFullPage = keepsFullPage
        self.cardSide = cardSide
        self.holderSex = holderSex
    }

    /// Chỉ GCN được canh theo hình giấy. GT là thẻ, cả trang PDF có thể chứa nhiều thứ khác.
    public func fitsPaper(in kind: DocumentKind) -> Bool { kind == .gcn && keepsFullPage != true }

    /// Trang đang làm rõ bằng một công thức giữ màu đời trước của loại giấy này (ví dụ `color3` trên GCN, nay là `color4`;
    /// `color2` trên GT, nay là `color5`).
    /// Trắng nền là lựa chọn riêng của người dùng, không tính là đời trước.
    public func usesOlderEnhancement(in kind: DocumentKind) -> Bool {
        guard let enhancement, enhancement != .white1 else { return false }
        return enhancement != PageEnhancement.standard(for: kind)
    }

    /// Bản quét PDF giữ nguyên dữ liệu gốc, không cắt lại được.
    public var canRecrop: Bool { !file.lowercased().hasSuffix(".pdf") }

    var allFiles: [String] { [file] + (originalFile.map { [$0] } ?? []) }

    public var megapixels: Double { Double(width * height) / 1_000_000 }
}

public struct CaseRecord: Codable, Identifiable, Hashable, Sendable {
    public let id: UUID
    public var serial: Serial?
    public var serialStatus: SerialStatus
    /// Đề xuất khi chưa đủ chắc để tự đặt; chỉ hiển thị, không dùng để đặt tên.
    public var suggestion: Serial?
    public var gcnPages: [PageRecord]
    public var gtPages: [PageRecord]
    public let createdAt: Date
    /// Tăng khi trang GCN đổi; kết quả OCR của phiên bản cũ bị bỏ.
    public var gcnVersion: Int
    /// Tăng khi người dùng sửa tên; kết quả OCR đến sau bị bỏ.
    public var serialVersion: Int
    /// Hồ sơ gốc khi GT được dùng lại, ví dụ một người có nhiều GCN.
    public var gtCopiedFrom: UUID?
    /// GT dùng lại do app tự chọn (`GTAutoReuse`), không phải người dùng chọn. GT chụp thật về sau thì thay chỗ bản này;
    /// bản người dùng tự chọn thì không. Nil khi không có GT dùng lại hay người dùng tự chọn.
    public var gtAutoCopied: Bool?
    /// Thông tin đã gõ của Đơn đăng ký đất đai. Khác nil nghĩa là hồ sơ đơn (trong lô loại `landForm`): không có số
    /// seri, tên là mã của đơn, ô GCN là tờ đơn (trang quét tờ đã ký nếu có, không thì bản app dựng từ đây).
    public var form: LandFormRecord?
    /// Người dùng đã tự sắp GT của hồ sơ (Lên trước/Xuống sau, đưa cả thẻ, chuyển trang qua lại, xóa trang giữa làm lệch
    /// cặp mặt): app thôi tự đặt mặt trước lên trước và thôi tự xếp chồng trước vợ sau ở hồ sơ này. Nil khi GT vẫn theo thứ tự chụp. Bản cũ bỏ trường này khi ghi
    /// lại, nhưng cũng bỏ luôn `cardSide` của trang nên không có gì bị tự đổi.
    public var gtOrderedByUser: Bool?
    /// Lần cuối nội dung hồ sơ đổi, do kho đặt khi ghi (`BatchStore.commit`). Đồng bộ Mac–iPhone dùng nó khi cả hai máy cùng
    /// sửa một đơn: giữ bản sửa sau. Nil với hồ sơ ghi từ bản trước; bản cũ bỏ trường này khi ghi lại, chỉ mất mốc so.
    public var modifiedAt: Date?

    public init(id: UUID = UUID(), createdAt: Date = Date()) {
        self.id = id
        self.createdAt = createdAt
        gcnVersion = 0
        serialVersion = 0
        serial = nil
        serialStatus = .pending
        suggestion = nil
        gcnPages = []
        gtPages = []
    }

    public func pages(_ kind: DocumentKind) -> [PageRecord] {
        kind == .gcn ? gcnPages : gtPages
    }

    /// Hồ sơ đơn: tên theo mã của đơn, không đọc số seri.
    public var isForm: Bool { form != nil }

    /// Đã có GT mà chưa có bìa GCN là trạng thái chờ hợp lệ, khác với đọc seri thất bại. Hồ sơ đơn không chờ bìa nào.
    public var awaitsCover: Bool { form == nil && gcnPages.isEmpty && !serialStatus.isNamed }

    /// Loại giấy mở ra khi chọn hồ sơ: mục trống không có gì để xem. Hồ sơ đơn luôn có tờ đơn để xem (bản app dựng).
    public var preferredKind: DocumentKind {
        if form != nil { return .gcn }
        return gcnPages.isEmpty && !gtPages.isEmpty ? .gt : .gcn
    }

    /// Hồ sơ đơn chưa có gì: chưa gõ ô nào, chưa chọn thôn, chưa ký, không trang nào. Xuất lô bỏ qua hồ sơ này thay vì
    /// chặn cả lô vì một đơn mới mở ra rồi để đó.
    public var isBlankForm: Bool {
        guard let form else { return false }
        return gcnPages.isEmpty && gtPages.isEmpty && form.isBlank
    }

    /// Mọi file của hồ sơ trong thư mục trang của lô: file trang, ảnh gốc, và chữ ký của hồ sơ đơn.
    var allFiles: [String] {
        (gcnPages + gtPages).flatMap(\.allFiles) + (form?.signature.map { [$0] } ?? [])
    }

    /// Ảnh toàn khung của các trang đã cắt.
    var originalFiles: [String] { (gcnPages + gtPages).compactMap(\.originalFile) }

    public mutating func setPages(_ pages: [PageRecord], kind: DocumentKind) {
        if kind == .gcn { gcnPages = pages } else { gtPages = pages }
    }

    public var displayName: String {
        if let form { return form.title }
        if let serial, serialStatus.isNamed { return serial.description }
        // Số seri chỉ đọc từ bìa GCN, nên quét GT trước thì hồ sơ chờ GCN chứ không phải lỗi đọc.
        if gcnPages.isEmpty { return "Chờ GCN" }
        switch serialStatus {
        case .pending: return "Đang đọc số seri…"
        case .suggested: return suggestion.map { "\($0.description)?" } ?? "Chưa có tên"
        default: return "Chưa có tên"
        }
    }
}

/// Loại của một lô. Lô quét GCN không ghi gì (nil), để manifest của chúng giữ nguyên như trước.
public enum BatchKind: String, Codable, Sendable {
    /// Lô Đơn đăng ký đất đai: mỗi hồ sơ là một đơn của người chưa có GCN.
    case landForm
}

public struct Batch: Codable, Identifiable, Hashable, Sendable {
    /// 2: trang có thể kèm `originalFile`. Bản đọc được tối đa 1 không biết file đó và sẽ dọn nó như file rác,
    /// nên lô có ảnh gốc phải bị các bản đó từ chối.
    public static let originalsSchema = 2
    /// 3: trang có thể kèm `enhancement`. Bản cũ bỏ qua trường này nên sẽ xuất sai lựa chọn và xóa nó khi ghi lại.
    public static let enhancementSchema = 3
    /// 4: trang có thể kèm `keepsFullPage`. Bản cũ không biết lựa chọn này và sẽ bỏ nó khi ghi lại.
    public static let layoutSchema = 4
    /// 5: trang có thể dùng công thức làm rõ `color2`. Bản cũ không đọc được tên công thức này nên phải từ chối lô.
    public static let formulaSchema = 5
    /// 6: trang có thể dùng công thức làm rõ `color3`. Bản cũ không đọc được tên này nên phải từ chối lô.
    public static let color3Schema = 6
    /// 7: trang có thể dùng Trắng nền `white1`. Bản cũ không đọc được tên này nên phải từ chối lô.
    public static let whiteSchema = 7
    /// 8: trang có thể dùng công thức làm rõ `color4`. Bản cũ không đọc được tên này nên phải từ chối lô.
    public static let color4Schema = 8
    /// 9: trang có thể dùng công thức làm rõ `color5` (mặc định của GT). Bản cũ không đọc được tên này nên phải từ chối lô.
    public static let color5Schema = 9
    /// 10: lô Đơn đăng ký đất đai (`kind == .landForm`, hồ sơ có `form`). Bản cũ không biết hồ sơ đơn: sẽ coi là hồ sơ
    /// chờ GCN, dọn file chữ ký như file rác và xuất sai tên, nên phải từ chối lô.
    public static let landFormSchema = 10
    /// Schema ghi cho lô quét mới. Giữ nguyên 9: manifest của lô quét không đổi một byte nào so với bản trước, và bản
    /// cũ vẫn mở được lô quét tạo bằng bản này.
    public static let currentSchema = color5Schema
    /// Schema cao nhất bản này đọc được (chốt ở `BatchStore`).
    public static let readableSchema = landFormSchema

    public var schemaVersion: Int
    public let id: UUID
    public var name: String
    /// Loại lô. Nil là lô quét GCN như trước nay; `landForm` là lô Đơn đăng ký đất đai, tách hẳn khỏi lô quét: danh sách
    /// riêng, xuất riêng. Ghi trong manifest để lõi biết cách đặt tên và xuất mà không phụ thuộc giao diện.
    public var kind: BatchKind?
    public let createdAt: Date
    public var updatedAt: Date
    public var exportedAt: Date?
    /// Lần cuối mọi file của lô đã có trên Drive đúng nội dung.
    public var driveUploadedAt: Date?
    /// Tăng mỗi lần nội dung lô đổi. Không dùng thời gian vì không biết file trên đĩa ứng với bản nào.
    public var revision: Int
    /// Revision của đúng bản đã đem đi xuất, chốt lúc bắt đầu xuất.
    public var exportedRevision: Int?
    /// Cách dựng PDF của lần xuất đó. nil là trước khi có canh theo hình giấy.
    public var exportedLayout: Int?
    public var uploadedRevision: Int?
    /// Cách dựng PDF của lần tải đó. Tải không cần xuất nên có thể mới hơn bản đã xuất.
    public var uploadedLayout: Int?
    public var cases: [CaseRecord]

    public init(id: UUID = UUID(), name: String, createdAt: Date = Date(), kind: BatchKind? = nil) {
        schemaVersion = kind == nil ? Self.currentSchema : Self.landFormSchema
        self.id = id
        self.name = name
        self.kind = kind
        self.createdAt = createdAt
        updatedAt = createdAt
        exportedAt = nil
        revision = 0
        cases = []
    }

    /// Schema thấp nhất đọc đúng được các trường lô đang dùng.
    /// Số trang còn làm rõ bằng công thức đời trước, để mời làm rõ lại cả lô.
    public var olderEnhancementCount: Int {
        var count = 0
        for record in cases {
            for kind in DocumentKind.allCases {
                count += record.pages(kind).filter { $0.usesOlderEnhancement(in: kind) }.count
            }
        }
        return count
    }

    public var isLandForm: Bool { kind == .landForm }

    var requiredSchema: Int {
        if kind != nil || cases.contains(where: { $0.form != nil }) { return Self.landFormSchema }
        let pages = cases.flatMap { $0.gcnPages + $0.gtPages }
        if pages.contains(where: { $0.enhancement == .color5 }) { return Self.color5Schema }
        if pages.contains(where: { $0.enhancement == .color4 }) { return Self.color4Schema }
        if pages.contains(where: { $0.enhancement == .white1 }) { return Self.whiteSchema }
        if pages.contains(where: { $0.enhancement == .color3 }) { return Self.color3Schema }
        if pages.contains(where: { $0.enhancement == .color2 }) { return Self.formulaSchema }
        if pages.contains(where: { $0.keepsFullPage != nil }) { return Self.layoutSchema }
        if pages.contains(where: { $0.enhancement != nil }) { return Self.enhancementSchema }
        if pages.contains(where: { $0.originalFile != nil }) { return Self.originalsSchema }
        return 1
    }

    private enum CodingKeys: String, CodingKey {
        case schemaVersion, id, name, kind, createdAt, updatedAt, exportedAt, driveUploadedAt
        case revision, exportedRevision, exportedLayout, uploadedRevision, uploadedLayout, cases
    }

    /// Lô tạo trước khi có revision vẫn đọc được; chúng được coi là chưa xuất bản hiện tại.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = try c.decode(Int.self, forKey: .schemaVersion)
        id = try c.decode(UUID.self, forKey: .id)
        name = try c.decode(String.self, forKey: .name)
        kind = try c.decodeIfPresent(BatchKind.self, forKey: .kind)
        createdAt = try c.decode(Date.self, forKey: .createdAt)
        updatedAt = try c.decode(Date.self, forKey: .updatedAt)
        exportedAt = try c.decodeIfPresent(Date.self, forKey: .exportedAt)
        driveUploadedAt = try c.decodeIfPresent(Date.self, forKey: .driveUploadedAt)
        revision = try c.decodeIfPresent(Int.self, forKey: .revision) ?? 0
        exportedRevision = try c.decodeIfPresent(Int.self, forKey: .exportedRevision)
        exportedLayout = try c.decodeIfPresent(Int.self, forKey: .exportedLayout)
        uploadedRevision = try c.decodeIfPresent(Int.self, forKey: .uploadedRevision)
        uploadedLayout = try c.decodeIfPresent(Int.self, forKey: .uploadedLayout)
        cases = try c.decode([CaseRecord].self, forKey: .cases)
    }

    public var pageCount: Int { cases.reduce(0) { $0 + $1.gcnPages.count + $1.gtPages.count } }

    /// Hồ sơ đã đổi so với bản đã xuất, nên file trên đĩa không còn đúng.
    public var changedSinceExport: Bool { exportedRevision != revision || exportUsesOldLayout }

    /// Bản hiện tại đã có đủ trên Drive.
    public var isUploaded: Bool {
        guard uploadedRevision == revision else { return false }
        let layout = uploadedLayout ?? exportedLayout ?? 1
        return layout >= PaperFit.layoutVersion || !hasFittedGCN
    }

    private var hasFittedGCN: Bool {
        cases.contains { record in record.gcnPages.contains { !$0.canRecrop && $0.fitsPaper(in: .gcn) } }
    }

    /// Bản cũ có thể còn viền hoặc dùng khổ khác. Kiểm theo manifest, không đọc lại từng PDF.
    public var exportUsesOldLayout: Bool {
        guard exportedRevision != nil, (exportedLayout ?? 1) < PaperFit.layoutVersion else { return false }
        return hasFittedGCN
    }
}

/// Một trang chờ lưu: JPEG, hoặc PDF một trang giữ nguyên dữ liệu ảnh từ iPhone.
public struct PagePayload: Sendable {
    public let data: Data
    public let fileExtension: String
    public let width: Int
    public let height: Int
    /// JPEG toàn khung khi trang đã được cắt.
    public let original: Data?
    /// Kết quả cắt tự động; nil với bản quét không đi qua bước cắt.
    public let crop: CropResult?
    /// Chọn làm rõ ngay từ lúc quét.
    public private(set) var enhancement: PageEnhancement?
    /// Góc hiển thị bổ sung theo chiều kim đồng hồ, sau hướng có sẵn trong file.
    public internal(set) var rotation = 0
    /// Kết quả đo chiều chữ, có khi trang đã qua `autoOriented()`; `rotation` lấy từ đây khi đo chắc.
    public internal(set) var orientation: OrientationMeasure?

    public init(data: Data, fileExtension: String, width: Int, height: Int, original: Data? = nil, crop: CropResult? = nil,
                enhancement: PageEnhancement? = nil) {
        self.data = data
        self.fileExtension = fileExtension
        self.width = width
        self.height = height
        self.original = original
        self.crop = crop
        self.enhancement = enhancement
    }

    /// Bật làm rõ nếu trang phù hợp. PDF có chữ thật, nét vẽ hoặc ghi chú được giữ nguyên.
    public func enhanced() -> (page: PagePayload, blocked: EnhanceBlock?) {
        if fileExtension == "pdf", case .blocked(let reason) = PDFContentInspector.inspect(data: data) {
            return (self, reason)
        }
        var page = self
        page.enhancement = .current
        return (page, nil)
    }

    /// Trang đi vào loại `kind`: làm rõ mặc định đổi theo loại (thẻ dùng `color5`); công thức người dùng chọn riêng giữ nguyên.
    public func suited(to kind: DocumentKind) -> PagePayload {
        guard enhancement == PageEnhancement.current else { return self }
        var page = self
        page.enhancement = PageEnhancement.standard(for: kind)
        return page
    }

    public init(jpeg: Data, width: Int, height: Int, original: Data? = nil, crop: CropResult? = nil, enhancement: PageEnhancement? = nil) {
        self.init(data: jpeg, fileExtension: "jpg", width: width, height: height, original: original, crop: crop, enhancement: enhancement)
    }
}

/// Đích của một lượt quét, chốt lúc bắt đầu. Không phụ thuộc lô đang chọn lúc bản quét về tới.
public enum ScanTarget: Equatable, Sendable {
    /// Hồ sơ mới, quét GCN trước.
    case newCase(batchID: UUID)
    /// Hồ sơ mới, quét GT trước; hồ sơ chờ GCN.
    case newCaseFromGT(batchID: UUID)
    case gt(batchID: UUID, caseID: UUID)
    /// GCN bổ sung cho hồ sơ đã có.
    case gcn(batchID: UUID, caseID: UUID)
    /// `expectedPage` là trang lúc người dùng chọn quét lại: trang đã đổi thì từ chối. Nil thì thay theo UUID.
    case recapture(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, expectedPage: PageRecord? = nil)

    public var batchID: UUID {
        switch self {
        case .newCase(let id), .newCaseFromGT(let id), .gt(let id, _), .gcn(let id, _), .recapture(let id, _, _, _, _):
            return id
        }
    }

    public var kind: DocumentKind {
        switch self {
        case .newCase, .gcn: return .gcn
        case .newCaseFromGT, .gt: return .gt
        case .recapture(_, _, let kind, _, _): return kind
        }
    }
}

/// Kết quả bật hoặc tắt làm rõ trên nhiều trang.
public struct EnhancementChange: Sendable {
    public let batch: Batch
    public let changed: Int
    /// Trang được giữ nguyên và lý do.
    public let blocked: [EnhanceBlock]
}

/// Kết quả chuyển trang giữa GCN và GT.
public struct PageMove: Sendable {
    public let batch: Batch
    /// Bìa GCN đổi nên phải đọc lại số seri.
    public let needsReading: Bool
}

public struct ScanCommit: Sendable {
    public let batch: Batch
    public let caseID: UUID
    /// Bìa GCN đổi nên cần đọc lại số seri.
    public let needsReading: Bool
    /// Trang của lượt quét này theo thứ tự đã gửi. Trang vừa lưu không chắc là trang cuối: mặt trước có thể vừa được đưa
    /// lên trước mặt sau.
    public var pageIDs: [UUID] = []
    /// Số thẻ vừa được đổi chỗ để mặt trước đứng trước mặt sau.
    public var frontsMovedUp = 0
    /// Hai thẻ vừa được đổi chỗ để thẻ của chồng đứng trước thẻ của vợ.
    public var husbandMovedUp = false
}

public enum SmartDocError: LocalizedError, Equatable {
    case batchNotFound
    case caseNotFound
    case pageNotFound
    case duplicateSerial(String)
    case unsupportedSchema(Int)
    case exportBlocked(String)
    case emptyBatch
    case invalidImage
    case incompleteJPEG
    case incompletePNG
    case incompletePDF
    case unreadableExportPage(String, Int)
    case outputNotWritten(String)
    case exportSourceUnreadable(String)
    case exportOverlapsSource(String)
    case renameConflict(String)
    case renameSourceMissing(String)
    case repairSourceIncomplete(String)
    case storageFull
    case zipTooLarge
    case noScanData
    case lockedPDF
    case noGTToCopy
    case gtAlreadyExists
    case gtSourceChanged
    case pageChanged
    case recaptureChanged
    case noOriginal
    case originalOnMac
    case sameCase
    case damagedManifest
    case libraryUnavailable
    case destinationExists(String)
    case exportRollbackIncomplete(String)
    /// Hồ sơ đơn không có số seri để đặt hay đọc.
    case formHasNoSerial
    /// Chuyển hồ sơ sang chính lô đang chứa nó.
    case moveToSameBatch
    /// Chuyển hồ sơ sang lô khác loại; `form` là hồ sơ đem chuyển là đơn.
    case moveToOtherKind(form: Bool)

    public var errorDescription: String? {
        switch self {
        case .batchNotFound: return "Không tìm thấy lô."
        case .caseNotFound: return "Không tìm thấy hồ sơ."
        case .pageNotFound: return "Không tìm thấy trang."
        case .duplicateSerial(let s): return "Số seri \(s) đã có trong lô này."
        case .unsupportedSchema(let v): return "Dữ liệu được tạo bởi phiên bản mới hơn (schema \(v))."
        case .exportBlocked(let reason): return reason
        case .emptyBatch: return "Lô chưa có hồ sơ."
        case .incompletePNG: return "Ảnh PNG chưa đủ dữ liệu. Hãy đợi sao chép xong hoặc quét lại."
        case .incompleteJPEG: return "Ảnh JPEG chưa đủ dữ liệu. Hãy đợi sao chép xong hoặc quét lại."
        case .incompletePDF: return "PDF chưa đủ dữ liệu. App sẽ thử lại khi file thay đổi."
        case .invalidImage: return "Ảnh không hợp lệ."
        case .unreadableExportPage(let filename, let number): return "Không đọc được trang \(number) của \(filename)."
        case .outputNotWritten(let filename): return "Chưa ghi được \(filename). File cũ, nếu có, vẫn còn nguyên. Hãy kiểm tra chỗ trống và quyền ghi của thư mục rồi thử lại."
        case .exportSourceUnreadable(let filename): return "\(filename) của lô đã nhập hoặc đã mở không còn là PDF đọc được: file đã mất, đã đổi nội dung hoặc cần mật khẩu. Bản xuất cũ vẫn còn nguyên. Hãy mở lại lô đó rồi thử lại."
        case .exportOverlapsSource(let folder): return "Thư mục xuất đang trùng với lô đã mở \(folder), nên chưa xuất để giữ nguyên file trong lô đó. Hãy chọn thư mục xuất khác, hoặc đóng lô rồi xuất lại."
        case .renameConflict(let name): return "Trong lô đã có \(name). Chưa đổi tên file nào. Hãy sửa số seri hoặc xử lý file đó trước."
        case .renameSourceMissing(let name): return "Không còn thấy \(name) trong lô. Chưa đổi tên file nào. Hãy mở lại lô rồi thử lại."
        case .repairSourceIncomplete(let name): return "\(name) trong lô không đọc được nên chưa lưu bản sửa. Lô đang mở giữ nguyên, chưa có gì được lưu. Hãy xử lý file đó rồi thử lại."
        case .storageFull: return "Bộ nhớ đã đầy."
        case .zipTooLarge: return "Lô quá lớn để nén ZIP."
        case .noScanData: return "Không nhận được dữ liệu quét."
        case .lockedPDF: return "PDF cần mật khẩu. Hãy chọn bản PDF đã mở khóa."
        case .noGTToCopy: return "Hồ sơ này chưa có GT để dùng lại."
        case .gtAlreadyExists: return "Hồ sơ đã có GT. Hãy bỏ GT hiện có trước khi dùng GT khác."
        case .gtSourceChanged: return "GT của hồ sơ nguồn vừa thay đổi nên chưa chép. Hãy chọn lại nguồn."
        case .pageChanged: return "Trang đã thay đổi. Hãy mở lại Cắt lại."
        case .recaptureChanged: return "Trang đã thay đổi từ lúc bạn chọn quét lại. Bản quét đang được giữ riêng."
        case .noOriginal: return "Trang này chưa bị cắt nên không có ảnh gốc để quay về."
        case .originalOnMac: return "Ảnh gốc của trang này chỉ còn trên Mac. Hãy về ảnh gốc trên Mac."
        case .sameCase: return "Không thể dùng lại GT của chính hồ sơ này."
        case .damagedManifest: return "Dữ liệu của lô bị hỏng."
        case .libraryUnavailable: return "Chưa dùng được thư viện dữ liệu cũ. Lô đang quét không bị ảnh hưởng."
        case .destinationExists(let n): return "Đã có \(n) ở thư mục đích."
        case .exportRollbackIncomplete(let p): return "Xuất lô lỗi và chưa trả được bản cũ về chỗ. Bản cũ vẫn còn tại: \(p)"
        case .moveToSameBatch: return "Hồ sơ đã ở lô này."
        case .moveToOtherKind(let form): return form ? "Đơn chỉ chuyển được sang lô Đăng ký đất đai khác."
            : "Hồ sơ quét chỉ chuyển được sang lô quét khác."
        case .formHasNoSerial: return "Hồ sơ đơn không dùng số seri. Tên của nó là mã của đơn: sửa số tờ, số thửa ở phần Thông tin."
        }
    }
}
