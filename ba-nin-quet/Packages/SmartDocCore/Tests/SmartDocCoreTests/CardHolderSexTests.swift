import Foundation
import Testing
@testable import SmartDocCore

/// Giới tính đọc từ dòng chữ của thẻ, rồi tự xếp thẻ của chồng lên trước thẻ của vợ. Họ tên, số, dòng mã đều hư cấu.
@Suite struct CardHolderSexReadTests {
    @Test func labelOnTheFrontGivesTheSexButNotTheNationality() {
        #expect(CardHolderSex.fromLabel("Giới tính / Sex: Nam   Quốc tịch / Nationality: Việt Nam") == .male)
        #expect(CardHolderSex.fromLabel("Giới tính / Sex: Nữ   Quốc tịch / Nationality: Việt Nam") == .female)
        #expect(CardHolderSex.fromLabel("Ngày sinh: 01/01/1990  Giới tính: Nam") == .male)
        #expect(CardHolderSex.fromLabel("Giới tinh: Nư") == .female, "Vision lệch dấu")
        #expect(CardHolderSex.fromLabel("GIỚI TÍNH/SEX:NỮ") == .female)
        #expect(CardHolderSex.fromLabel("Quốc tịch / Nationality: Việt Nam") == nil, "chữ Nam của Việt Nam không phải giới tính")
        #expect(CardHolderSex.fromLabel("Giới tính / Sex:   Quốc tịch / Nationality: Việt Nam") == nil)
        #expect(CardHolderSex.fromLabel("Nơi thường trú: Hà Nam") == nil)
    }

    @Test func valueSplitOntoItsOwnLineIsTakenOnlyWhenAlone() {
        #expect(CardHolderSex.read(["Giới tính / Sex:", "Nữ", "Quốc tịch / Nationality: Việt Nam"]) == .female)
        #expect(CardHolderSex.read(["Giới tính / Sex:", "Việt Nam"]) == nil)
        #expect(CardHolderSex.read(["Giới tính / Sex:"]) == nil)
    }

    @Test func secondCodeLineCarriesTheSexLetter() {
        #expect(CardHolderSex.fromCodeLine("9001014M4001019VNM<<<<<<<<<<<4") == .male)
        #expect(CardHolderSex.fromCodeLine("9O01014F 4001019VNM<<<<<<<<<<<4") == .female, "số 0 đọc thành O, có khoảng trắng")
        #expect(CardHolderSex.fromCodeLine("IDVNM0990001234001099000123<<1") == nil)
        #expect(CardHolderSex.fromCodeLine("TRAN<<VAN<MAU<<<<<<<<<<<<<<<<<") == nil)
        #expect(CardHolderSex.fromCodeLine("001099000123") == nil, "số định danh")
    }

    @Test func conflictingOrMissingSignsGiveNothing() {
        #expect(CardHolderSex.read(["Giới tính: Nam", "9001014F4001019VNM<<<<<<<<<<<4"]) == nil)
        #expect(CardHolderSex.read(["Giới tính: Nữ", "9001014F4001019VNM<<<<<<<<<<<4"]) == .female)
        #expect(CardHolderSex.read(["CHỨNG MINH NHÂN DÂN", "Họ tên: TRẦN VĂN MẪU"]) == nil, "CMND cũ không in giới tính")
        #expect(CardHolderSex.read([]) == nil)
    }

    @Test func gcnPagesNeverCarryASex() {
        var page = PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 1400, height: 1000, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, gcnPhrases: 2, sex: .male)
        #expect(page.holderSex == nil)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: 1, sex: .female)
        #expect(page.holderSex == .female)
    }
}

@Suite struct HusbandFirstRuleTests {
    private func record(_ sexes: [CardHolderSex?], byHand: Bool = false) -> CaseRecord {
        var record = CaseRecord()
        record.gtPages = sexes.enumerated().map {
            PageRecord(file: "\($0.offset).jpg", width: 1012, height: 638, holderSex: $0.element)
        }
        if byHand { record.gtOrderedByUser = true }
        return record
    }

    private func order(_ sexes: [CardHolderSex?], byHand: Bool = false) -> (swapped: Bool, files: [String]) {
        var r = record(sexes, byHand: byHand)
        let swapped = r.putHusbandFirst()
        return (swapped, r.gtPages.map(\.file))
    }

    @Test func wifeCardBeforeHusbandCardIsSwappedAsWholeCards() {
        #expect(order([.female, .female, .male, .male]) == (true, ["2.jpg", "3.jpg", "0.jpg", "1.jpg"]))
        #expect(order([.female, nil, nil, .male]).swapped, "mỗi thẻ đọc được một mặt là đủ")
    }

    @Test func otherwiseTheOrderIsLeftAlone() {
        #expect(!order([.male, .male, .female, .female]).swapped, "đã đúng chồng trước")
        #expect(!order([.female, .female, .female, .female]).swapped)
        #expect(!order([.female, .female, .male]).swapped, "thẻ sau còn thiếu một mặt")
        #expect(!order([.female, .female, .male, .male, .male, .male]).swapped, "ba người trở lên: không đoán")
        #expect(!order([.female, .male, .male, .male]).swapped, "hai mặt của thẻ đầu trái nhau")
        #expect(!order([.female, .female, nil, nil]).swapped, "thẻ sau không đọc được")
        #expect(!order([.female, .female, .male, .male], byHand: true).swapped, "người dùng đã tự sắp GT")
    }
}

/// Đi qua `BatchStore.commit` như lúc chụp: đổi chỗ nằm trong cùng lần ghi với trang thứ tư.
@Suite struct HusbandFirstStoreTests {
    private static let bytes = Data([0xff, 0xd8, 0xff, 0xd9])

    private static func side(_ sex: CardHolderSex?, front: Bool) -> PagePayload {
        var page = PagePayload(jpeg: bytes, width: 1012, height: 638, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true,
                                              faces: front ? 1 : 0, codeLines: front ? 0 : 3, sex: sex)
        return page
    }

    private func store() throws -> (BatchStore, URL) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("HusbandFirst-" + UUID().uuidString)
        return (try BatchStore(root: root), root)
    }

    private func shoot(_ store: BatchStore, _ batchID: UUID, _ pages: [PagePayload]) async throws -> (UUID, [ScanCommit]) {
        var caseID: UUID?
        var results: [ScanCommit] = []
        for page in pages {
            let target: ScanTarget = caseID.map { .gt(batchID: batchID, caseID: $0) } ?? .newCaseFromGT(batchID: batchID)
            let result = try await store.commit(pages: [page], to: target)
            caseID = result.caseID
            results.append(result)
        }
        return (try #require(caseID), results)
    }

    @Test func wifeShotFirstEndsBehindHerHusband() async throws {
        let (store, root) = try store()
        let batch = try await store.createBatch(name: "chong-vo")
        let (caseID, results) = try await shoot(store, batch.id, [
            Self.side(.female, front: true), Self.side(.female, front: false),
            Self.side(.male, front: true), Self.side(.male, front: false)])
        #expect(results.map(\.husbandMovedUp) == [false, false, false, true])
        let wife = results[0...1].flatMap(\.pageIDs), husband = results[2...3].flatMap(\.pageIDs)
        let saved = try #require(try await store.batch(batch.id).cases.first { $0.id == caseID })
        #expect(saved.gtPages.map(\.id) == husband + wife)
        #expect(saved.gtPages.map(\.holderSex) == [.male, .male, .female, .female])
        #expect(saved.gtOrderedByUser == nil, "app tự xếp, chưa phải người dùng")
        // Đã ghi xuống đĩa, kể cả giới tính của từng trang; lô không đòi bản mới hơn.
        let again = try await BatchStore(root: root).batch(batch.id)
        #expect(again.cases.first?.gtPages.map(\.holderSex) == [.male, .male, .female, .female])
        #expect(again.requiredSchema == 1)
    }

    @Test func husbandShotFirstStaysFirst() async throws {
        let (store, _) = try store()
        let batch = try await store.createBatch(name: "chong-truoc")
        let (_, results) = try await shoot(store, batch.id, [
            Self.side(.male, front: true), Self.side(.male, front: false),
            Self.side(.female, front: true), Self.side(.female, front: false)])
        #expect(results.allSatisfy { !$0.husbandMovedUp })
    }

    @Test func movingAWholeCardKeepsBothSidesTogetherAndStopsAutoOrder() async throws {
        let (store, _) = try store()
        let batch = try await store.createBatch(name: "dua-the")
        let (caseID, results) = try await shoot(store, batch.id, [
            Self.side(.male, front: true), Self.side(.male, front: false),
            Self.side(.female, front: true), Self.side(.female, front: false),
            Self.side(nil, front: true)])
        let ids = results.flatMap(\.pageIDs)
        // Thẻ thứ hai (trang 3–4) lên trước: cả hai mặt đi cùng nhau.
        var moved = try await store.moveCard(batchID: batch.id, caseID: caseID, pageID: ids[3], forward: true)
        var record = try #require(moved.cases.first { $0.id == caseID })
        #expect(record.gtPages.map(\.id) == [ids[2], ids[3], ids[0], ids[1], ids[4]])
        #expect(record.gtOrderedByUser == true)
        // Thẻ cuối thiếu một mặt vẫn đi như một thẻ.
        moved = try await store.moveCard(batchID: batch.id, caseID: caseID, pageID: ids[4], forward: true)
        record = try #require(moved.cases.first { $0.id == caseID })
        #expect(record.gtPages.map(\.id) == [ids[2], ids[3], ids[4], ids[0], ids[1]])
        // Thẻ đầu không lên được nữa, thẻ cuối không xuống được nữa: không đổi gì.
        moved = try await store.moveCard(batchID: batch.id, caseID: caseID, pageID: ids[2], forward: true)
        #expect(moved.cases.first { $0.id == caseID }?.gtPages.map(\.id) == [ids[2], ids[3], ids[4], ids[0], ids[1]])
        moved = try await store.moveCard(batchID: batch.id, caseID: caseID, pageID: ids[1], forward: false)
        #expect(moved.cases.first { $0.id == caseID }?.gtPages.map(\.id) == [ids[2], ids[3], ids[4], ids[0], ids[1]])
    }

    @Test func userOrderIsNeverUndoneByTheNextShot() async throws {
        let (store, _) = try store()
        let batch = try await store.createBatch(name: "tu-sap")
        let (caseID, results) = try await shoot(store, batch.id, [
            Self.side(.female, front: true), Self.side(.female, front: false), Self.side(.male, front: true)])
        // Người dùng tự sắp trước khi chụp mặt sau thẻ chồng: app không xếp lại nữa.
        _ = try await store.reorderPage(batchID: batch.id, caseID: caseID, kind: .gt, pageID: results[2].pageIDs[0], to: 0)
        let last = try await store.commit(pages: [Self.side(.male, front: false)], to: .gt(batchID: batch.id, caseID: caseID))
        #expect(!last.husbandMovedUp)
    }
}

/// Camera: thẻ vợ chụp trước thì dòng trạng thái nói đã đổi chỗ.
@MainActor @Suite struct DeskHusbandFirstTests {
    @Test func noticeSaysTheCardsWereSwapped() async throws {
        let store = try BatchStore(root: FileManager.default.temporaryDirectory.appendingPathComponent("DeskHusband-" + UUID().uuidString))
        let batch = try await store.createBatch(name: "ban")
        func side(_ sex: CardHolderSex, front: Bool) -> PagePayload {
            var page = PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 1012, height: 638, crop: .cropped)
            page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true,
                                                  faces: front ? 1 : 0, codeLines: front ? 0 : 3, sex: sex)
            return page
        }
        var queue = [side(.female, front: true), side(.female, front: false), side(.male, front: true), side(.male, front: false)]
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: .gt), capture: { Data([1]) },
                                  process: { _ in queue.removeFirst() },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        for _ in 0..<4 {
            #expect(session.shoot())
            let deadline = ContinuousClock.now + .seconds(10)
            while session.phase == .capturing || session.phase == .saving, ContinuousClock.now < deadline {
                try? await Task.sleep(for: .milliseconds(1))
            }
        }
        let notice = session.notice ?? ""
        #expect(notice.hasPrefix("Đã lưu trang 4 của GT. \(CardHolderSex.husbandFirstNote)"), "\(notice)")
        let record = try #require(try await store.batch(batch.id).cases.first)
        #expect(record.gtPages.map(\.holderSex) == [.male, .male, .female, .female])
    }
}

/// Ảnh thẻ giả (`FakeCard`) đi qua Vision thật như lúc lưu trang.
@Suite(.serialized) struct CardHolderSexVisionTests {
    @Test func codeLineOnTheBackGivesTheSex() throws {
        let page = FakeCard.payload(FakeCard.back()).autoOriented()
        #expect(page.holderSex == .male, "\(String(describing: page.orientation))")
    }

    /// Mặt trước in "Giới tính: Nam": đọc được thì phải là nam, không bao giờ ra nữ.
    @Test func labelOnTheFrontIsNeverMisread() throws {
        let page = FakeCard.payload(FakeCard.front()).autoOriented()
        #expect(page.holderSex != .female, "\(String(describing: page.orientation))")
    }
}
