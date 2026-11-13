import PDFKit
import SmartDocCore

/// Bản dựng của tờ đơn, cho tab Đơn (khi hồ sơ chưa có trang quét) và cho lệnh in.
@MainActor
enum LandFormDocuments {
    /// Những gì quyết định bản dựng: các ô của đơn (kèm tên file chữ ký) và các trang thẻ in kèm. Lô đổi ở hồ sơ khác
    /// không làm bản dựng của hồ sơ này cũ đi, nên khóa theo nội dung chứ không theo revision của cả lô.
    private struct Key: Hashable {
        let caseID: UUID
        let form: LandFormRecord
        let cards: [PageRecord]
    }

    private static var cache: [(key: Key, pdf: Data)] = []
    private static var running: [Key: Task<Data?, Never>] = [:]
    private static var problems: [UUID: String] = [:]
    private static let cacheLimit = 8

    /// PDF tờ đơn dựng từ `record.form` kèm chữ ký; `withCards` thì thêm trang thẻ dựng từ hai trang GT đầu của hồ sơ.
    /// nil khi hồ sơ không phải hồ sơ đơn hoặc chưa dựng được.
    static func document(batchID: UUID, record: CaseRecord, withCards: Bool) async -> PDFDocument? {
        guard let data = await pdf(batchID: batchID, record: record, withCards: withCards) else { return nil }
        return PDFDocument(data: data)
    }

    /// Lý do lần dựng gần nhất của hồ sơ không ra được đơn (ví dụ chữ gõ có "{{"), để nơi hiện bản xem trước nói rõ.
    static func problem(for caseID: UUID) -> String? { problems[caseID] }

    /// Hai mặt thẻ in kèm đơn, mặt trước rồi mặt sau.
    static func cardPages(of record: CaseRecord) -> [PageRecord] { cardSlots(of: record).map(\.page) }

    /// Như `cardPages`, kèm mặt của từng trang: 0 là mặt trước, 1 là mặt sau. Trang là tờ in các mặt thẻ thì ô nào lấy đúng
    /// mặt của ô đó trên tờ.
    static func cardSlots(of record: CaseRecord) -> [(side: Int, page: PageRecord)] {
        let slots = LandFormLink.shared.cards(of: record)
        return [(0, slots[.front]), (1, slots[.back])].compactMap { side, page in page.map { (side, $0) } }
    }

    /// Dữ liệu PDF của bản dựng. Dựng ở hàng đợi nền; lật qua lại giữa các hồ sơ thì lấy lại bản đã dựng.
    static func pdf(batchID: UUID, record: CaseRecord, withCards: Bool) async -> Data? {
        guard let form = record.form else { return nil }
        let slots = withCards ? cardSlots(of: record) : []
        let pages = slots.map(\.page)
        let key = Key(caseID: record.id, form: form, cards: pages)
        if let index = cache.firstIndex(where: { $0.key == key }) {
            let hit = cache.remove(at: index)
            cache.append(hit)
            return hit.pdf
        }
        if let task = running[key] { return await task.value }
        let store = AppModel.shared.store
        let caseID = record.id
        let task = Task { () -> Data? in
            let built = await Task.detached(priority: .userInitiated) { () -> Result<Data, Error> in
                let signature = await store.signatureURL(batchID: batchID, record: record).flatMap { try? Data(contentsOf: $0) }
                var cards: [Data] = []
                var sheets: [UUID: [Data]] = [:]
                for (side, page) in slots {
                    let url = await store.pageURL(batchID: batchID, page: page)
                    // Tờ in các mặt thẻ (đơn nhập từ file ba-nin): mỗi ô lấy đúng mặt của nó trên tờ. Đọc tờ ngay tại đây,
                    // không chờ ô thẻ đo xong: tờ mới đứng ở một ô (chưa đo) thì lấy cả hai mặt của tờ.
                    if page.rotation == 0, page.originalFile == nil, page.file.lowercased().hasSuffix(".pdf") {
                        if sheets[page.id] == nil { sheets[page.id] = LandFormImportCards.cards(inPDF: url)?.map(\.data) ?? [] }
                        if let sides = sheets[page.id], sides.count >= 2 {
                            if slots.count == 1 { cards += sides.prefix(2) } else { cards.append(sides[min(side, sides.count - 1)]) }
                            continue
                        }
                    }
                    if let jpeg = CitizenCardPhoto.rendered(fileURL: url, rotation: page.rotation, enhancement: page.enhancement) {
                        cards.append(jpeg)
                    }
                }
                return Result { try LandFormComposer.compose(form, signature: signature, cards: cards).pdf }
            }.value
            running[key] = nil
            switch built {
            case .success(let data):
                problems[caseID] = nil
                cache.append((key, data))
                if cache.count > cacheLimit { cache.removeFirst(cache.count - cacheLimit) }
                return data
            case .failure(let error):
                problems[caseID] = error.localizedDescription
                return nil
            }
        }
        running[key] = task
        return await task.value
    }
}
