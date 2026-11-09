import Foundation

public enum PhoneLinkID {
    /// Bỏ 0/o, 1/l để người đọc mã bằng mắt không nhầm.
    static let alphabet = Array("23456789abcdefghjkmnpqrstuvwxyz")

    public static func random(_ length: Int) -> String {
        guard length > 0 else { return "" }
        var generator = SystemRandomNumberGenerator()
        return String((0..<length).map { _ in alphabet.randomElement(using: &generator)! })
    }
}

/// Trang vừa lưu của một máy: đủ để điện thoại hiện ảnh, đọc nhận xét và cho chụp lại hay bỏ đúng trang ấy.
public struct PhonePageInfo: Codable, Equatable, Sendable {
    public var id: UUID
    public var kind: DocumentKind
    /// Số thứ tự trong loại giấy, từ 1.
    public var number: Int
    /// "ok" hoặc "warn"; điện thoại chỉ tô màu, chữ lấy từ `verdict`.
    public var level: String
    public var verdict: String
    /// Đường dẫn tương đối tới ảnh xem trước, đã kèm token, lane và số bản để trình duyệt không dùng ảnh cũ sau khi thay.
    public var thumb: String

    public init(id: UUID, kind: DocumentKind, number: Int, level: String, verdict: String, thumb: String) {
        self.id = id
        self.kind = kind
        self.number = number
        self.level = level
        self.verdict = verdict
        self.thumb = thumb
    }
}

/// Nhận xét một dòng về trang vừa lưu, từ những gì Mac đã đo khi cắt. Thuần, test được.
public enum PhoneVerdict {
    public static func make(crop: CropResult?, width: Int, height: Int, kind: DocumentKind) -> (level: String, text: String) {
        let megapixels = Double(width * height) / 1_000_000
        let mp = String(format: "%.1f", megapixels).replacingOccurrences(of: ".", with: ",")
        switch crop {
        case .cropped:
            if megapixels < BatchValidator.lowMegapixels[kind] ?? 0 { return ("warn", "Còn \(mp) MP · đưa máy lại gần rồi chụp lại.") }
            return ("ok", "Đã cắt theo giấy · \(mp) MP")
        case .keptWhole(let reason):
            // Giấy kín khung là chụp đúng; các lý do khác là lời mời chụp lại.
            return (reason == .fillsFrame ? "ok" : "warn", reason.message)
        case nil:
            return ("ok", "Đã lưu · \(mp) MP")
        }
    }
}

/// Một iPhone đang gửi ảnh. `caseID` là hồ sơ đang gom của máy này; mỗi máy một hồ sơ tại một thời điểm.
public struct PhoneLane: Identifiable, Equatable, Sendable, Codable {
    public let id: String
    public var name: String
    public let joinedAt: Date
    public var lastSeen: Date
    public var batchID: UUID?
    public var caseID: UUID?
    public var gcnCount: Int
    public var gtCount: Int
    public var caseCount: Int
    public var busy: Bool
    public var message: String
    public var serial: String?
    /// Trang vừa lưu, còn chụp lại hay bỏ được từ điện thoại.
    public var page: PhonePageInfo? = nil
    /// Ảnh tiếp theo thay `page` thay vì thêm trang mới.
    public var retake = false

    public var snapshot: PhoneLaneSnapshot {
        PhoneLaneSnapshot(lane: id, name: name, gcn: gcnCount, gt: gtCount, cases: caseCount, serial: serial,
                          message: message, busy: busy, page: page, retake: retake)
    }
}

/// Gửi xuống điện thoại qua /state và sau /upload.
public struct PhoneLaneSnapshot: Codable, Equatable, Sendable {
    public var lane: String
    public var name: String
    public var gcn: Int
    public var gt: Int
    public var cases: Int
    public var serial: String?
    public var message: String
    public var busy: Bool
    public var page: PhonePageInfo?
    public var retake: Bool

    public init(lane: String, name: String, gcn: Int, gt: Int, cases: Int, serial: String?, message: String, busy: Bool,
                page: PhonePageInfo? = nil, retake: Bool = false) {
        self.lane = lane
        self.name = name
        self.gcn = gcn
        self.gt = gt
        self.cases = cases
        self.serial = serial
        self.message = message
        self.busy = busy
        self.page = page
        self.retake = retake
    }
}

/// Trạng thái thuần của mọi hàng đợi; không I/O, để test được.
public struct PhoneLinkBoard: Equatable, Sendable {
    public static let maxNameLength = 24
    static let firstMessage = "Sẵn sàng · chụp GCN để mở hồ sơ."
    static let newCaseMessage = "Hồ sơ mới · chụp GCN trước."

    public private(set) var lanes: [PhoneLane] = []
    /// Đếm riêng để tên mặc định không lặp lại nếu sau này có máy rời phiên.
    private var joinedCount = 0

    public init() {}

    public mutating func join(name: String?, now: Date = Date()) -> PhoneLane {
        joinedCount += 1
        let trimmed = (name ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let finalName = trimmed.isEmpty ? "iPhone \(joinedCount)" : String(trimmed.prefix(Self.maxNameLength))
        var id = PhoneLinkID.random(6)
        while lanes.contains(where: { $0.id == id }) { id = PhoneLinkID.random(6) }
        let lane = PhoneLane(id: id, name: finalName, joinedAt: now, lastSeen: now, batchID: nil, caseID: nil,
                             gcnCount: 0, gtCount: 0, caseCount: 0, busy: false, message: Self.firstMessage, serial: nil)
        lanes.append(lane)
        return lane
    }

    public func lane(_ id: String) -> PhoneLane? { lanes.first { $0.id == id } }

    public mutating func touch(_ id: String, now: Date = Date()) {
        update(id) { $0.lastSeen = now }
    }

    public func target(for id: String, kind: DocumentKind, batchID: UUID) -> ScanTarget? {
        guard let lane = lane(id) else { return nil }
        // Đang chờ chụp lại: ảnh nào tới cũng thay đúng trang ấy, loại giấy theo trang chứ không theo nút vừa bấm.
        if lane.retake, let page = lane.page, let caseID = lane.caseID, let laneBatch = lane.batchID {
            return .recapture(batchID: laneBatch, caseID: caseID, kind: page.kind, pageID: page.id, expectedPage: nil)
        }
        guard let caseID = lane.caseID, lane.batchID == batchID else {
            return kind == .gcn ? .newCase(batchID: batchID) : .newCaseFromGT(batchID: batchID)
        }
        switch kind {
        // Đã đủ GCN và GT mà lại chụp GCN: người quét chuyển sang người tiếp theo. Hồ sơ mở từ GT (chưa có GCN)
        // thì GCN này chính là trang đặt tên, như lời nhắc "chụp GCN để đặt tên".
        case .gcn:
            let next = lane.gtCount > 0 && lane.gcnCount > 0
            return next ? .newCase(batchID: batchID) : .gcn(batchID: batchID, caseID: caseID)
        case .gt: return .gt(batchID: batchID, caseID: caseID)
        }
    }

    public mutating func startNewCase(_ id: String) {
        update(id) { lane in
            lane.caseID = nil
            lane.batchID = nil
            lane.gcnCount = 0
            lane.gtCount = 0
            lane.serial = nil
            lane.page = nil
            lane.retake = false
            lane.message = Self.newCaseMessage
        }
    }

    /// Ảnh tiếp theo của máy này thay đúng trang vừa lưu. false khi không có trang để thay.
    @discardableResult
    public mutating func armRetake(_ id: String) -> Bool {
        guard let lane = lane(id), let page = lane.page else { return false }
        update(id) {
            $0.retake = true
            $0.message = "Chụp lại trang \(page.number) của \(page.kind.rawValue) · ảnh tiếp theo thay trang này."
        }
        return true
    }

    public mutating func cancelRetake(_ id: String) {
        update(id) {
            $0.retake = false
            $0.message = "Đã thôi chụp lại · chụp tiếp như thường."
        }
    }

    /// Sau khi Mac bỏ trang vừa lưu. `pageCount` là số trang còn lại của loại đó.
    public mutating func didDelete(_ id: String, pageCount: Int) {
        update(id) { lane in
            guard let page = lane.page else { return }
            switch page.kind {
            case .gcn: lane.gcnCount = pageCount
            case .gt: lane.gtCount = pageCount
            }
            lane.page = nil
            lane.retake = false
            lane.busy = false
            lane.message = "Đã bỏ trang \(page.number) của \(page.kind.rawValue)."
        }
    }

    public mutating func didSave(_ id: String, target: ScanTarget, caseID: UUID, pageCount: Int, serial: String?,
                                 autoSorted: DocumentKind?, page: PhonePageInfo? = nil) {
        update(id) { lane in
            if case .recapture = target {
                // Thay trang: hồ sơ và số trang không đổi, chỉ ảnh và nhận xét mới.
                let kind = target.kind
                switch kind {
                case .gcn: lane.gcnCount = pageCount
                case .gt: lane.gtCount = pageCount
                }
                if let serial { lane.serial = serial }
                lane.page = page
                lane.retake = false
                lane.busy = false
                let number = page?.number ?? pageCount
                lane.message = "Đã thay trang \(number) của \(kind.rawValue) · chụp tiếp hoặc chụp \(kind == .gcn ? "GT" : "GCN")."
                return
            }
            lane.page = page
            lane.retake = false
            let isNew: Bool
            switch target {
            case .newCase, .newCaseFromGT: isNew = true
            default: isNew = lane.caseID != caseID || lane.batchID != target.batchID
            }
            if isNew {
                lane.caseCount += 1
                lane.gcnCount = 0
                lane.gtCount = 0
                lane.serial = nil
            }
            lane.caseID = caseID
            lane.batchID = target.batchID
            // Mac đã tự xếp sang loại khác thì đếm vào loại thật của trang.
            let kind = autoSorted ?? target.kind
            switch kind {
            case .gcn: lane.gcnCount = pageCount
            case .gt: lane.gtCount = pageCount
            }
            if let serial { lane.serial = serial }
            lane.busy = false
            lane.message = Self.feedback(kind: kind, pageCount: pageCount, newCase: isNew, caseNumber: lane.caseCount,
                                         autoSorted: autoSorted)
        }
    }

    public mutating func didFail(_ id: String, message: String) {
        update(id) { lane in
            lane.busy = false
            lane.message = message
        }
    }

    public mutating func setBusy(_ id: String, _ busy: Bool) {
        update(id) { $0.busy = busy }
    }

    public mutating func setSerial(_ id: String, _ serial: String?) {
        update(id) { $0.serial = serial }
    }

    public static func feedback(kind: DocumentKind, pageCount: Int, newCase: Bool, caseNumber: Int,
                                autoSorted: DocumentKind?) -> String {
        var text: String
        switch (kind, newCase) {
        case (.gcn, true): text = "Hồ sơ \(caseNumber) · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT."
        case (.gcn, false): text = "Đã nhận GCN trang \(pageCount) · chụp tiếp hoặc chụp GT."
        case (.gt, true): text = "Hồ sơ \(caseNumber) · đã nhận GT · chụp GCN để đặt tên."
        case (.gt, false): text = "Đã nhận GT mặt \(pageCount) · chụp mặt sau hoặc GCN của người tiếp theo."
        }
        if let autoSorted { text += " Mac tự xếp vào \(autoSorted.rawValue)." }
        return text
    }

    private mutating func update(_ id: String, _ change: (inout PhoneLane) -> Void) {
        guard let index = lanes.firstIndex(where: { $0.id == id }) else { return }
        change(&lanes[index])
    }
}
