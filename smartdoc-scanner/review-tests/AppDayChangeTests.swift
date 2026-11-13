import AppKit
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Dữ liệu hư cấu, trang PDF một
/// màu; không camera, không đọc chữ.
///
/// App để mở qua nửa đêm: ngày mới phải tự hiện ở thanh bên (lô hôm nay của khu đang làm) mà không cần thoát mở lại.
/// Người dùng còn đứng ở lô hôm qua thì được đưa sang lô hôm nay khi lô cũ trống hay họ đã rời app; đang làm dở thì ở lại
/// tới khi rời app; đang quét thì chờ quét xong; đang xem lô khác thì không bị kéo đi. Mỗi ca giả "app mở từ hôm qua":
/// lùi `currentDay` một ngày và bỏ lô hôm nay, rồi để đồng hồ thật báo qua ngày qua đúng đường của app (thông báo
/// `NSCalendarDayChanged`, máy thức dậy, lần xét mỗi phút, lệnh Làm mới).
@MainActor private var dayStartupFinished = false

@Suite(.serialized) struct AppDayChangeTests {
    private static let calendar = Calendar(identifier: .gregorian)

    private func daysAgo(_ n: Int) -> Date { Self.calendar.date(byAdding: .day, value: -n, to: Date())! }
    private var todayName: String { Naming.batchName(for: Date()) }

    @MainActor private func prepare(mode: WorkMode = .scan) async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/Export"
        // Các tiến trình test dùng chung một miền UserDefaults: khu đã nhớ của lần chạy khác không được quyết định khu ở đây.
        settings["workMode"] = WorkMode.scan.rawValue
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !dayStartupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            dayStartupFinished = true
        }
        model.cancelStep()
        model.alert = nil
        model.searchText = ""
        if model.mode != mode { model.setMode(mode) }
        try await wait("lô hôm nay của khu \(mode.title)") { model.currentBatch?.kind == mode.batchKind }
        return model
    }

    @MainActor private func wait(_ what: String, until done: () -> Bool) async throws {
        for _ in 0..<500 where !done() { try await Task.sleep(for: .milliseconds(10)) }
        try #require(done(), "Chờ quá lâu: \(what)")
    }

    private static func pdfData() -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let context = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 0.5, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    /// Lô có ngày `date` ở khu đang làm, kèm `cases` hồ sơ (hồ sơ quét chỉ có GT, hồ sơ đơn chỉ có tên). Trả mã lô và
    /// mã hồ sơ đầu.
    @MainActor private func lot(on date: Date, cases: Int, in model: AppModel) async throws -> (id: UUID, firstCase: UUID?) {
        let kind = model.mode.batchKind
        let made = try await model.store.createBatch(name: Naming.batchName(for: date), date: date, kind: kind)
        var first: UUID?
        for n in 0..<cases {
            let id: UUID
            if kind == .landForm {
                var form = LandForm(template: .residential)
                form.fullName = "Người Thử \(n)"
                id = try await model.store.addFormCase(batchID: made.id, form: LandFormRecord(form: form)).1
            } else {
                let page = PagePayload(data: Self.pdfData(), fileExtension: "pdf", width: 100, height: 140)
                id = try await model.store.addPages(batchID: made.id, caseID: nil, kind: .gt, images: [page]).1
            }
            first = first ?? id
        }
        return (made.id, first)
    }

    /// Giả app đã mở từ hôm qua, người dùng đang ở lô hôm qua của khu đang làm, và lô hôm nay của khu này chưa có.
    @MainActor private func openedYesterday(_ model: AppModel, cases: Int) async throws -> (id: UUID, firstCase: UUID?) {
        let yesterday = try await lot(on: daysAgo(1), cases: cases, in: model)
        await model.reload()
        model.selection = .batch(yesterday.id)
        let today = AppModel.dayStart(Date())
        for old in model.modeBatches where Naming.batchDate(from: old.name) == today {
            try await model.store.deleteBatch(old.id)
        }
        await model.reload()
        model.currentDay = AppModel.dayStart(daysAgo(1))
        try #require(model.selection == .batch(yesterday.id))
        try #require(model.defaultBatch(for: Date()) == nil)
        try #require(!titles(model).contains(DayGroup.label(for: todayName)), "Lô hôm nay còn sót trước khi qua ngày")
        if let first = yesterday.firstCase { model.selectedCase = first }
        return yesterday
    }

    @MainActor private func titles(_ model: AppModel) -> [String] { model.dayGroups.map(\.title) }

    @MainActor private func todayLots(_ model: AppModel) -> [Batch] { model.modeBatches.filter { $0.name == todayName } }

    /// Ngày mới đã hiện ở thanh bên: nhóm đầu là hôm nay, và chỉ có một lô hôm nay.
    @MainActor private func expectNewDayShown(_ model: AppModel) {
        #expect(titles(model).first == DayGroup.label(for: todayName))
        #expect(todayLots(model).count == 1)
        #expect(model.currentDay == AppModel.dayStart(Date()))
    }

    /// Trả app về trạng thái thường cho ca sau (và cho lần xét mỗi phút đang chạy nền).
    @MainActor private func finish(_ model: AppModel) async {
        model.lastInteraction = Date()
        model.cancelStep()
        await model.refreshDay(manual: true)
    }

    // MARK: Qua nửa đêm khi người dùng đã rời app

    @Test @MainActor func newDayAppearsAndOpensWithoutRelaunchWhenAway() async throws {
        let model = try await prepare()
        let yesterday = try await openedYesterday(model, cases: 2)
        model.searchText = "nguoi thu"
        model.lastInteraction = Date().addingTimeInterval(-3 * 3600)

        NotificationCenter.default.post(name: .NSCalendarDayChanged, object: nil)
        try await wait("lô hôm nay được mở") { model.currentBatch?.name == todayName }

        expectNewDayShown(model)
        #expect(model.currentBatch?.kind == nil)
        #expect(model.currentBatch?.cases.isEmpty == true)
        #expect(model.selectedCase == nil)
        // Như lúc mở app: không còn ô tìm kiếm của hôm qua.
        #expect(model.searchText.isEmpty)
        // Lô hôm qua vẫn nguyên, vẫn hiện ngay dưới hôm nay.
        #expect(model.batches.first { $0.id == yesterday.id }?.cases.count == 2)
        #expect(titles(model).dropFirst().first == DayGroup.label(for: Naming.batchName(for: daysAgo(1))))
        await finish(model)
    }

    // MARK: Đang làm lúc qua nửa đêm

    @Test @MainActor func workingAtMidnightKeepsPlaceButShowsNewDayThenMovesAfterLeaving() async throws {
        let model = try await prepare()
        let yesterday = try await openedYesterday(model, cases: 1)
        model.lastInteraction = Date()

        NotificationCenter.default.post(name: .NSCalendarDayChanged, object: nil)
        try await wait("ngày mới hiện ở thanh bên") { model.defaultBatch(for: Date()) != nil }
        await model.refreshDay()

        expectNewDayShown(model)
        // Không bị kéo đi giữa chừng: vẫn đúng lô và hồ sơ đang mở.
        #expect(model.selection == .batch(yesterday.id))
        #expect(model.selectedCase == yesterday.firstCase)

        // Lần xét mỗi phút khi người dùng vẫn đang làm: chưa đưa đi.
        model.lastInteraction = Date().addingTimeInterval(-60)
        await model.refreshDay()
        #expect(model.selection == .batch(yesterday.id))

        // Rời app đủ lâu rồi máy thức dậy: sang lô hôm nay.
        model.lastInteraction = Date().addingTimeInterval(-(AppModel.awayBeforeDaySwitch + 60))
        NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.didWakeNotification, object: NSWorkspace.shared)
        try await wait("lô hôm nay được mở sau khi rời app") { model.currentBatch?.name == todayName }
        expectNewDayShown(model)
        await finish(model)
    }

    @Test @MainActor func emptyOldLotMovesToTodayRightAway() async throws {
        let model = try await prepare()
        _ = try await openedYesterday(model, cases: 0)
        model.lastInteraction = Date()

        await model.refreshDay()

        #expect(model.currentBatch?.name == todayName)
        expectNewDayShown(model)
        await finish(model)
    }

    @Test @MainActor func pendingScanStepKeepsOldLotUntilItIsDone() async throws {
        let model = try await prepare()
        let yesterday = try await openedYesterday(model, cases: 1)
        let caseID = try #require(yesterday.firstCase)
        model.step = .gcn(batchID: yesterday.id, caseID: caseID)
        model.lastInteraction = Date().addingTimeInterval(-3 * 3600)

        await model.refreshDay()
        expectNewDayShown(model)
        #expect(model.selection == .batch(yesterday.id))
        #expect(model.step == .gcn(batchID: yesterday.id, caseID: caseID))

        model.cancelStep()
        await model.refreshDay()
        #expect(model.currentBatch?.name == todayName)
        await finish(model)
    }

    @Test @MainActor func olderLotBeingViewedIsLeftAlone() async throws {
        let model = try await prepare()
        _ = try await openedYesterday(model, cases: 1)
        let older = try await lot(on: daysAgo(5), cases: 1, in: model)
        await model.reload()
        model.selection = .batch(older.id)
        model.lastInteraction = Date().addingTimeInterval(-3 * 3600)

        await model.refreshDay()
        expectNewDayShown(model)
        #expect(model.selection == .batch(older.id))
        // Các lần xét sau cũng không kéo đi.
        await model.refreshDay()
        #expect(model.selection == .batch(older.id))
        await finish(model)
        #expect(model.selection == .batch(older.id))
    }

    // MARK: Khu Đăng ký đất đai

    @Test @MainActor func landFormAreaGetsItsOwnNewDay() async throws {
        let model = try await prepare(mode: .landForm)
        let yesterday = try await openedYesterday(model, cases: 1)
        let scanLotsBefore = model.batches.filter { $0.kind == nil }.count
        model.lastInteraction = Date().addingTimeInterval(-3 * 3600)

        NotificationCenter.default.post(name: .NSCalendarDayChanged, object: nil)
        try await wait("lô đơn hôm nay được mở") { model.currentBatch?.name == todayName }

        #expect(model.mode == .landForm)
        #expect(model.currentBatch?.isLandForm == true)
        expectNewDayShown(model)
        #expect(model.batches.first { $0.id == yesterday.id }?.cases.count == 1)
        // Chỉ lô của khu đang làm được tạo; khu quét có lô hôm nay khi người dùng sang đó.
        #expect(model.batches.filter { $0.kind == nil }.count == scanLotsBefore)
        await finish(model)
        model.setMode(.scan)
        try await wait("về khu quét") { model.currentBatch?.kind == nil }
    }

    // MARK: Làm mới bằng tay

    @Test @MainActor func manualRefreshMovesNowAndRereadsTheStore() async throws {
        let model = try await prepare()
        let yesterday = try await openedYesterday(model, cases: 1)
        model.lastInteraction = Date()
        await model.refreshDay()
        #expect(model.selection == .batch(yesterday.id))

        // Lô ghi thẳng vào kho, không qua app đang chạy: chỉ đọc lại mới thấy.
        let outside = try BatchStore(root: AppModel.supportRoot.appendingPathComponent("Batches"))
        let written = try await outside.createBatch(name: "Lô ngoài app", kind: nil)
        #expect(!model.batches.contains { $0.id == written.id })

        await model.refreshDay(manual: true)
        #expect(model.currentBatch?.name == todayName)
        #expect(model.batches.contains { $0.id == written.id })
        expectNewDayShown(model)

        // Cùng ngày, đang xem lô khác: Làm mới không kéo đi.
        model.selection = .batch(yesterday.id)
        await model.refreshDay(manual: true)
        #expect(model.selection == .batch(yesterday.id))
        await finish(model)
    }

    @Test @MainActor func refreshOnTheSameDayChangesNothing() async throws {
        let model = try await prepare()
        let before = model.batches.map(\.id)
        let selection = model.selection
        model.lastInteraction = Date().addingTimeInterval(-3 * 3600)

        // App quay lại trước, lần xét mỗi phút: vẫn hôm nay, không tạo lô, không đổi chỗ.
        NotificationCenter.default.post(name: NSApplication.didBecomeActiveNotification, object: nil)
        await model.refreshDay()
        #expect(model.batches.map(\.id) == before)
        #expect(model.selection == selection)
        #expect(todayLots(model).count == 1)
    }
}
