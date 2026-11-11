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
    static func cardPages(of record: CaseRecord) -> [PageRecord] {
        let slots = LandFormLink.shared.cards(of: record)
        return [slots[.front], slots[.back]].compactMap { $0 }
    }

    /// Dữ liệu PDF của bản dựng. Dựng ở hàng đợi nền; lật qua lại giữa các hồ sơ thì lấy lại bản đã dựng.
    static func pdf(batchID: UUID, record: CaseRecord, withCards: Bool) async -> Data? {
        guard let form = record.form else { return nil }
        let pages = withCards ? cardPages(of: record) : []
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
                for page in pages {
                    let url = await store.pageURL(batchID: batchID, page: page)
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
