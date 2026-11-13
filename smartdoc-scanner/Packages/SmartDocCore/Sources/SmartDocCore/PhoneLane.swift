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
    /// Đang bổ sung một hồ sơ đã có: ảnh tới chỉ vào hồ sơ ấy, không tự mở hồ sơ mới, cho tới khi bấm Xong.
    public var pinned = false
    /// Hồ sơ lúc ghim còn thiếu trang: bổ sung đủ là tự thôi ghim, kẻo quên bấm Xong thì GCN của người sau vào hồ sơ cũ.
    public var pinnedUntilComplete = false
    /// Số trang ô GCN mà hồ sơ đang bổ sung cần có mới là đủ: 2 với GCN. Hồ sơ đơn cần 1 (tờ đơn đã ký chụp lại), hoặc 0
    /// khi tờ đơn app dựng đã có chữ ký.
    public var gcnWanted = 2

    public var snapshot: PhoneLaneSnapshot {
        PhoneLaneSnapshot(lane: id, name: name, gcn: gcnCount, gt: gtCount, cases: caseCount, serial: serial,
                          message: message, busy: busy, page: page, retake: retake, pinned: pinned)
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
    /// Máy đang bổ sung hồ sơ đã có; điện thoại đổi nút "Hồ sơ mới" thành "Xong bổ sung".
    public var pinned: Bool

    public init(lane: String, name: String, gcn: Int, gt: Int, cases: Int, serial: String?, message: String, busy: Bool,
                page: PhonePageInfo? = nil, retake: Bool = false, pinned: Bool = false) {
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
        self.pinned = pinned
    }
}

/// Một hồ sơ của lô, đủ để người cầm điện thoại chọn đúng hồ sơ còn thiếu trang.
public struct PhoneCaseInfo: Codable, Equatable, Sendable {
    public var id: UUID
    /// Seri khi hồ sơ đã có tên dùng được; đề xuất chưa chắc không gửi xuống, như `PhoneLaneSnapshot.serial`.
    public var name: String?
    public var gcn: Int
    public var gt: Int
    /// Còn thiếu gì, đọc được ngay trên nút; nil khi đủ GCN hai trang và GT chẵn mặt.
    public var need: String?

    public init(id: UUID, name: String?, gcn: Int, gt: Int, need: String?) {
        self.id = id
        self.name = name
        self.gcn = gcn
        self.gt = gt
        self.need = need
    }

    /// Hồ sơ thường có GCN hai trang và GT chẵn mặt; thiếu gì thì nói đúng thứ ấy. nil khi đủ.
    public static func need(gcn: Int, gt: Int) -> String? {
        need(gcn: gcn, gt: gt, wanted: 2, title: DocumentKind.gcn.rawValue)
    }

    /// Như trên cho ô GCN mang nhãn `title` và cần `wanted` trang (xem `PhoneLane.gcnWanted`): hồ sơ đơn chỉ thiếu "Đơn"
    /// khi chưa có trang quét nào mà tờ đơn app dựng cũng chưa ký.
    public static func need(gcn: Int, gt: Int, wanted: Int, title: String) -> String? {
        var needs: [String] = []
        if gcn < wanted { needs.append(gcn == 0 ? "thiếu \(title)" : "\(title) mới \(gcn) trang") }
        if gt == 0 { needs.append("thiếu GT") } else if gt % 2 == 1 { needs.append("GT lẻ mặt") }
        return needs.isEmpty ? nil : needs.joined(separator: " · ")
    }

    public static func make(_ record: CaseRecord) -> PhoneCaseInfo {
        let gcn = record.gcnPages.count, gt = record.gtPages.count
        // Hồ sơ đơn không có seri: tên là mã của đơn (chưa đủ mã thì họ tên), và ô GCN của nó là tờ đơn.
        if let form = record.form {
            let need = need(gcn: gcn, gt: gt, wanted: record.gcnPagesWanted, title: PhoneLinkBoard.formTitle)
            return PhoneCaseInfo(id: record.id, name: form.title, gcn: gcn, gt: gt, need: need)
        }
        let name = record.serialStatus.isNamed ? record.serial?.description : nil
        return PhoneCaseInfo(id: record.id, name: name, gcn: gcn, gt: gt, need: need(gcn: gcn, gt: gt))
    }

    /// Hồ sơ còn thiếu đứng trước, trong mỗi nhóm thì mới nhất trước: thứ cần bổ sung thường vừa quét xong.
    /// `cases` theo thứ tự của lô, cũ trước mới sau.
    public static func list(_ cases: [CaseRecord]) -> [PhoneCaseInfo] {
        let newestFirst = cases.reversed().map(make)
        return newestFirst.filter { $0.need != nil } + newestFirst.filter { $0.need == nil }
    }
}

extension CaseRecord {
    /// Số trang ô GCN hồ sơ cần có để điện thoại coi là đủ, xem `PhoneLane.gcnWanted`.
    var gcnPagesWanted: Int {
        guard let form else { return 2 }
        return form.signature == nil ? 1 : 0
    }
}

/// Trả lời cho /cases.
public struct PhoneCaseList: Codable, Equatable, Sendable {
    public var cases: [PhoneCaseInfo]

    public init(cases: [PhoneCaseInfo]) {
        self.cases = cases
    }
}

/// Trạng thái thuần của mọi hàng đợi; không I/O, để test được.
public struct PhoneLinkBoard: Equatable, Sendable {
    public static let maxNameLength = 24
    /// Nhãn ô GCN ở khu Đăng ký đất đai: ô đó chứa tờ đơn.
    public static let formTitle = "Đơn"
    static let firstMessage = firstMessage(gcnTitle: DocumentKind.gcn.rawValue)
    static let newCaseMessage = newCaseMessage(gcnTitle: DocumentKind.gcn.rawValue)

    static func firstMessage(gcnTitle: String) -> String { "Sẵn sàng · chụp \(gcnTitle) để mở hồ sơ." }
    static func newCaseMessage(gcnTitle: String) -> String { "Hồ sơ mới · chụp \(gcnTitle) trước." }

    /// Nhãn của ô GCN trong mọi lời nhắc gửi xuống điện thoại: "GCN" khi quét hồ sơ, `formTitle` khi lô nhận ảnh là lô
    /// đơn. Chỉ đổi chữ; đích của ảnh vẫn theo `ScanTarget` như cũ.
    public var gcnTitle = DocumentKind.gcn.rawValue

    private func title(_ kind: DocumentKind) -> String { kind == .gcn ? gcnTitle : kind.rawValue }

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
                             gcnCount: 0, gtCount: 0, caseCount: 0, busy: false,
                             message: Self.firstMessage(gcnTitle: gcnTitle), serial: nil)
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
        // Đang bổ sung: ảnh nào cũng vào hồ sơ đã ghim, theo lô của máy dù Mac đã sang lô khác, và không bao giờ
        // tự mở hồ sơ mới dù hồ sơ ấy đã đủ GCN lẫn GT.
        if lane.pinned, let caseID = lane.caseID, let laneBatch = lane.batchID {
            return kind == .gcn ? .gcn(batchID: laneBatch, caseID: caseID) : .gt(batchID: laneBatch, caseID: caseID)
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
        let message = Self.newCaseMessage(gcnTitle: gcnTitle)
        update(id) { lane in
            lane.caseID = nil
            lane.batchID = nil
            lane.gcnCount = 0
            lane.gtCount = 0
            lane.serial = nil
            lane.page = nil
            lane.retake = false
            lane.pinned = false
            lane.pinnedUntilComplete = false
            lane.gcnWanted = 2
            lane.message = message
        }
    }

    /// Ghim máy vào một hồ sơ đã có để bổ sung trang còn thiếu. Số trang lấy từ hồ sơ; không tính thêm hồ sơ cho máy.
    /// Hồ sơ còn thiếu thì ghim tới khi đủ; hồ sơ đã đủ (thêm trang ngoài lệ) thì ghim tới khi bấm Xong.
    /// `gcnWanted` là số trang ô GCN hồ sơ ấy cần có (xem `PhoneLane.gcnWanted`).
    public mutating func attach(_ id: String, batchID: UUID, caseID: UUID, gcnCount: Int, gtCount: Int, serial: String?,
                                gcnWanted: Int = 2) {
        let slot = gcnTitle
        update(id) { lane in
            lane.caseID = caseID
            lane.batchID = batchID
            lane.gcnCount = gcnCount
            lane.gtCount = gtCount
            lane.serial = serial
            lane.page = nil
            lane.retake = false
            lane.busy = false
            lane.pinned = true
            lane.gcnWanted = gcnWanted
            lane.pinnedUntilComplete = Self.isIncomplete(lane)
            lane.message = "Bổ sung \(serial ?? "hồ sơ chưa có tên") · chụp \(slot) hoặc GT còn thiếu."
        }
    }

    /// Ảnh tiếp theo của máy này thay đúng trang vừa lưu. false khi không có trang để thay.
    @discardableResult
    public mutating func armRetake(_ id: String) -> Bool {
        guard let lane = lane(id), let page = lane.page else { return false }
        let name = title(page.kind)
        update(id) {
            $0.retake = true
            $0.message = "Chụp lại trang \(page.number) của \(name) · ảnh tiếp theo thay trang này."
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
        let slot = gcnTitle
        update(id) { lane in
            guard let page = lane.page else { return }
            switch page.kind {
            case .gcn: lane.gcnCount = pageCount
            case .gt: lane.gtCount = pageCount
            }
            lane.page = nil
            lane.retake = false
            lane.busy = false
            lane.message = "Đã bỏ trang \(page.number) của \(page.kind == .gcn ? slot : page.kind.rawValue)."
            // Trang vừa bỏ là trang làm đủ hồ sơ đang bổ sung: hồ sơ lại thiếu, nên ảnh chụp bù vẫn phải vào đó
            // chứ không mở hồ sơ mới.
            if !lane.pinned, lane.pinnedUntilComplete, Self.isIncomplete(lane) {
                lane.pinned = true
                lane.message += " Vẫn đang bổ sung \(lane.serial ?? "hồ sơ này")."
            }
        }
    }

    /// `frontMovedUp`: Mac vừa đưa mặt trước của thẻ lên trước mặt sau chụp trước nó.
    public mutating func didSave(_ id: String, target: ScanTarget, caseID: UUID, pageCount: Int, serial: String?,
                                 autoSorted: DocumentKind?, page: PhonePageInfo? = nil, frontMovedUp: Bool = false) {
        let slot = gcnTitle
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
                lane.message = "Đã thay trang \(number) của \(kind == .gcn ? slot : kind.rawValue) · chụp tiếp hoặc chụp "
                    + "\(kind == .gcn ? "GT" : slot)."
                return
            }
            lane.page = page
            lane.retake = false
            if lane.pinned {
                // Bổ sung: vẫn là hồ sơ đã ghim, không đếm thành hồ sơ mới của máy và không nhắc "người tiếp theo".
                let kind = autoSorted ?? target.kind
                switch kind {
                case .gcn: lane.gcnCount = pageCount
                case .gt: lane.gtCount = pageCount
                }
                if let serial { lane.serial = serial }
                lane.busy = false
                // Vừa đủ: thôi ghim nhưng vẫn ở hồ sơ ấy, để GCN kế tiếp mở hồ sơ mới như luồng thường.
                // `pinnedUntilComplete` còn giữ: bỏ đúng trang vừa làm đủ thì hồ sơ lại thiếu và máy phải ghim lại.
                let complete = lane.pinnedUntilComplete && !Self.isIncomplete(lane)
                if complete { lane.pinned = false }
                lane.message = Self.supplementFeedback(kind: kind, pageCount: pageCount, name: lane.serial,
                                                       complete: complete, autoSorted: autoSorted, gcnTitle: slot)
                if frontMovedUp { lane.message += " " + Self.frontMovedNote }
                return
            }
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
                lane.pinnedUntilComplete = false
                lane.gcnWanted = 2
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
                                         autoSorted: autoSorted, gcnTitle: slot)
            if frontMovedUp { lane.message += " " + Self.frontMovedNote }
        }
    }

    /// Người cầm điện thoại không thấy dải trang trên Mac, nên nói rõ là Mac đã đổi chỗ.
    public static let frontMovedNote = "Mac đã đưa mặt trước lên trước."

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

    /// `gcnTitle` là nhãn của ô GCN (xem `PhoneLinkBoard.gcnTitle`).
    public static func feedback(kind: DocumentKind, pageCount: Int, newCase: Bool, caseNumber: Int,
                                autoSorted: DocumentKind?, gcnTitle slot: String = DocumentKind.gcn.rawValue) -> String {
        var text: String
        switch (kind, newCase) {
        case (.gcn, true): text = "Hồ sơ \(caseNumber) · đã nhận \(slot) trang 1 · chụp tiếp \(slot) hoặc chụp GT."
        case (.gcn, false): text = "Đã nhận \(slot) trang \(pageCount) · chụp tiếp hoặc chụp GT."
        case (.gt, true):
            // Tên hồ sơ quét đọc từ bìa GCN. Tên hồ sơ đơn là mã người dùng gõ: chụp tờ đơn không đặt tên gì.
            text = slot == DocumentKind.gcn.rawValue ? "Hồ sơ \(caseNumber) · đã nhận GT · chụp GCN để đặt tên."
                : "Hồ sơ \(caseNumber) · đã nhận GT · chụp mặt sau hoặc chụp \(slot)."
        case (.gt, false): text = "Đã nhận GT mặt \(pageCount) · chụp mặt sau hoặc \(slot) của người tiếp theo."
        }
        if let autoSorted { text += " Mac tự xếp vào \(autoSorted == .gcn ? slot : autoSorted.rawValue)." }
        return text
    }

    /// Lời báo sau mỗi trang bổ sung: nói rõ trang vào hồ sơ nào, vì đó không phải hồ sơ máy vừa chụp.
    /// `complete` là trang này vừa làm hồ sơ đủ và máy đã thôi ghim.
    public static func supplementFeedback(kind: DocumentKind, pageCount: Int, name: String?, complete: Bool,
                                          autoSorted: DocumentKind?,
                                          gcnTitle slot: String = DocumentKind.gcn.rawValue) -> String {
        let added = kind == .gcn ? "Đã thêm \(slot) trang \(pageCount)" : "Đã thêm GT mặt \(pageCount)"
        var text = "\(added) vào \(name ?? "hồ sơ này") · "
        text += complete ? "hồ sơ đã đủ. Chụp \(slot) là sang hồ sơ mới." : "chụp tiếp, hoặc bấm Xong."
        if let autoSorted { text += " Mac tự xếp vào \(autoSorted == .gcn ? slot : autoSorted.rawValue)." }
        return text
    }

    /// Hồ sơ của máy còn thiếu trang, tính theo số trang máy đang đếm và số trang ô GCN hồ sơ ấy cần.
    private static func isIncomplete(_ lane: PhoneLane) -> Bool {
        PhoneCaseInfo.need(gcn: lane.gcnCount, gt: lane.gtCount, wanted: lane.gcnWanted, title: "") != nil
    }

    private mutating func update(_ id: String, _ change: (inout PhoneLane) -> Void) {
        guard let index = lanes.firstIndex(where: { $0.id == id }) else { return }
        change(&lanes[index])
    }
}
