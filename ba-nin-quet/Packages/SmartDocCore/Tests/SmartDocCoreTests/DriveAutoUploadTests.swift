import Foundation
import Testing
@testable import SmartDocCore

// Chỉ tính giờ và chọn lô trong bộ nhớ: không mạng, không Keychain, không UserDefaults.

@Suite struct DriveAutoUploadTests {
    private let calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Asia/Ho_Chi_Minh")!
        return calendar
    }()

    private func at(_ day: Int, _ hour: Int, _ minute: Int = 0, month: Int = 11) -> Date {
        calendar.date(from: DateComponents(year: 2026, month: month, day: day, hour: hour, minute: minute))!
    }

    private func lot(_ name: String, created: Date? = nil, cases: Int = 1, kind: BatchKind? = nil) -> Batch {
        var batch = Batch(name: name, createdAt: created ?? at(1, 8), kind: kind)
        batch.cases = (0..<cases).map { _ in CaseRecord() }
        return batch
    }

    // MARK: Mốc 18:00

    @Test func theLatestSlotIsTodayOnlyFromSixPM() {
        #expect(DriveAutoUpload.latestSlot(atOrBefore: at(15, 17, 59), calendar: calendar) == at(14, 18))
        #expect(DriveAutoUpload.latestSlot(atOrBefore: at(15, 18), calendar: calendar) == at(15, 18))
        #expect(DriveAutoUpload.latestSlot(atOrBefore: at(15, 23, 30), calendar: calendar) == at(15, 18))
    }

    @Test func theNextSlotIsTomorrowOnceSixPMHasPassed() {
        #expect(DriveAutoUpload.nextSlot(after: at(15, 9), calendar: calendar) == at(15, 18))
        #expect(DriveAutoUpload.nextSlot(after: at(15, 18), calendar: calendar) == at(16, 18))
        #expect(DriveAutoUpload.nextSlot(after: at(30, 20), calendar: calendar) == at(1, 18, month: 12))
    }

    /// Bật buổi sáng: chờ 18:00 hôm nay, không gửi bù hôm qua. Bật buổi tối: chạy mốc hôm nay luôn.
    @Test func turningItOnNeverRunsTheDaysBefore() {
        let morning = DriveAutoUpload.State.enabled(at: at(15, 9), calendar: calendar)
        #expect(morning.due(at: at(15, 9, 1), calendar: calendar) == nil)
        #expect(morning.due(at: at(15, 18), calendar: calendar) == at(15, 18))

        let evening = DriveAutoUpload.State.enabled(at: at(15, 20), calendar: calendar)
        #expect(evening.due(at: at(15, 20), calendar: calendar) == at(15, 18))
    }

    @Test func aFinishedSlotWaitsForTomorrow() {
        var state = DriveAutoUpload.State.enabled(at: at(15, 9), calendar: calendar)
        state.record(DriveAutoUpload.Run(), slot: at(15, 18), at: at(15, 18, 1))
        #expect(state.due(at: at(15, 23), calendar: calendar) == nil)
        #expect(state.due(at: at(16, 8), calendar: calendar) == nil)
        #expect(state.due(at: at(16, 18), calendar: calendar) == at(16, 18))
    }

    /// Máy ngủ lúc 18:00, thức sáng hôm sau: chạy bù mốc hôm qua.
    @Test func aMissedSlotRunsWhenTheMachineWakes() {
        let state = DriveAutoUpload.State(doneSlot: at(13, 18))
        #expect(state.due(at: at(15, 7, 30), calendar: calendar) == at(14, 18))
    }

    @Test func aTemporaryFailureRetriesAfterFifteenMinutes() {
        var state = DriveAutoUpload.State.enabled(at: at(15, 9), calendar: calendar)
        let failed = DriveAutoUpload.Run(stop: .init("không có mạng", isFinal: false))
        state.record(failed, slot: at(15, 18), at: at(15, 18, 2))
        #expect(state.due(at: at(15, 18, 10), calendar: calendar) == nil)
        #expect(state.due(at: at(15, 18, 17), calendar: calendar) == at(15, 18))
    }

    /// Chưa đăng nhập, chưa chọn thư mục: báo một lần cho mốc, không hỏi lại mỗi 15 phút.
    @Test func aStopThatNeedsAPersonFinishesTheSlot() {
        var state = DriveAutoUpload.State.enabled(at: at(15, 9), calendar: calendar)
        let run = DriveAutoUpload.Run(stop: .init("cần đăng nhập lại Google", isFinal: true))
        state.record(run, slot: at(15, 18), at: at(15, 18, 1))
        #expect(state.due(at: at(15, 19), calendar: calendar) == nil)
        #expect(run.summary == "Chưa tự tải lên Drive được: cần đăng nhập lại Google")
    }

    // MARK: Chọn lô

    @Test func onlyLotsOfTheSlotDayAndTheDayBeforeAreSent() {
        let old = lot("13.11.26"), yesterday = lot("14.11.26_TamKieu"), today = lot("15.11.26"), tomorrow = lot("16.11.26")
        let picked = DriveAutoUpload.lots([tomorrow, today, old, yesterday], for: at(15, 18), state: .init(), calendar: calendar)
        #expect(picked.map(\.name) == ["14.11.26_TamKieu", "15.11.26"])
    }

    /// Chạy bù sáng hôm sau: lô hôm nay đang làm không bị gửi.
    @Test func aMorningCatchUpLeavesTodaysLotAlone() {
        let yesterday = lot("14.11.26"), today = lot("15.11.26")
        let picked = DriveAutoUpload.lots([today, yesterday], for: at(14, 18), state: .init(), calendar: calendar)
        #expect(picked.map(\.name) == ["14.11.26"])
    }

    @Test func aLotNamedByHandUsesItsCreationDay() {
        let named = lot("Hồ sơ bổ sung", created: at(15, 10))
        #expect(DriveAutoUpload.workDay(of: named, calendar: calendar) == at(15, 0))
        #expect(DriveAutoUpload.workDay(of: lot("5.11.26pm-2"), calendar: calendar) == at(5, 0))
        #expect(DriveAutoUpload.workDay(of: lot("06.11.2026_AnDuc"), calendar: calendar) == at(6, 0))
    }

    @Test func emptyAndUploadedLotsAreSkipped() {
        var uploaded = lot("15.11.26")
        uploaded.uploadedRevision = uploaded.revision
        uploaded.uploadedLayout = PaperFit.layoutVersion
        let empty = lot("15.11.26-2", cases: 0)
        let form = lot("15.11.26", kind: .landForm)
        let picked = DriveAutoUpload.lots([uploaded, empty, form], for: at(15, 18), state: .init(), calendar: calendar)
        #expect(picked.map(\.id) == [form.id])
    }

    /// Lô thiếu thôn hay trùng tên khác nội dung không thử lại mỗi lượt; lô sửa xong (revision mới) thì tới lượt lại.
    @Test func aLotThatNeedsAPersonComesBackOnlyAfterItChanges() {
        var state = DriveAutoUpload.State()
        var batch = lot("15.11.26")
        let run = DriveAutoUpload.Run(results: [.init(batch, .needsHamlet)])
        state.record(run, slot: at(15, 18), at: at(15, 18, 1))
        #expect(DriveAutoUpload.lots([batch], for: at(16, 18), state: state, calendar: calendar).isEmpty)
        batch.revision += 1
        #expect(DriveAutoUpload.lots([batch], for: at(16, 18), state: state, calendar: calendar).map(\.id) == [batch.id])
    }

    @Test func aLotThatFailedForNowIsTriedAgain() {
        var state = DriveAutoUpload.State()
        let batch = lot("15.11.26")
        let run = DriveAutoUpload.Run(results: [.init(batch, .retry("không có mạng"))])
        state.record(run, slot: at(15, 18), at: at(15, 18, 1))
        #expect(!run.finishesSlot)
        #expect(state.doneSlot == nil)
        #expect(DriveAutoUpload.lots([batch], for: at(15, 18), state: state, calendar: calendar).map(\.id) == [batch.id])
    }

    @Test func marksOfDeletedLotsAreDropped() {
        var state = DriveAutoUpload.State(handled: ["\(UUID())": 3])
        let batch = lot("15.11.26")
        state.record(.init(results: [.init(batch, .done(uploaded: 2, alreadyThere: 0))]), slot: at(15, 18), at: at(15, 18, 1),
                     present: [batch.id])
        #expect(state.handled == [batch.id.uuidString: batch.revision])
    }

    @Test func theStateSurvivesSaving() {
        let state = DriveAutoUpload.State(doneSlot: at(15, 18), lastAttempt: at(15, 18, 3), handled: ["a": 2])
        #expect(DriveAutoUpload.State(data: state.data) == state)
        #expect(DriveAutoUpload.State(data: nil) == nil)
    }

    // MARK: Kết quả và câu báo

    @Test func theUploaderReportDecidesTheOutcome() {
        var report = UploadReport()
        report.outcomes = ["a.pdf": .uploaded, "b.pdf": .alreadyThere]
        #expect(DriveAutoUpload.outcome(of: report) == .done(uploaded: 1, alreadyThere: 1))
        report.outcomes["c.pdf"] = .conflict
        #expect(DriveAutoUpload.outcome(of: report) == .conflicts(1))
        report.outcomes["d.pdf"] = .failed("mạng")
        #expect(DriveAutoUpload.outcome(of: report) == .retry("1 file chưa tải được"))
    }

    @Test func theSummaryNamesWhatWasNotSent() {
        let a = lot("14.11.26"), b = lot("15.11.26"), c = lot("15.11.26_AnDuc")
        let run = DriveAutoUpload.Run(results: [.init(a, .done(uploaded: 3, alreadyThere: 0)),
                                                .init(b, .needsHamlet), .init(c, .conflicts(2))])
        #expect(run.summary == "Đã tự tải 1 lô lên Drive (3 file mới). Chưa tải: 15.11.26: chưa chọn thôn; 15.11.26_AnDuc: 2 file trùng tên khác nội dung trên Drive.")
        let nothing = DriveAutoUpload.Run(results: [.init(a, .done(uploaded: 0, alreadyThere: 4))])
        #expect(nothing.summary == "1 lô đã có đủ trên Drive.")
        #expect(DriveAutoUpload.Run().summary == nil)
    }

    /// Bấm Dừng: thôi tới mốc sau, chỉ báo các lô đã xong trước đó.
    @Test func stoppingByHandEndsTheSlotQuietly() {
        var state = DriveAutoUpload.State.enabled(at: at(15, 9), calendar: calendar)
        let a = lot("15.11.26")
        let run = DriveAutoUpload.Run(results: [.init(a, .done(uploaded: 1, alreadyThere: 0))], stop: .cancelled)
        state.record(run, slot: at(15, 18), at: at(15, 18, 5))
        #expect(state.due(at: at(15, 19), calendar: calendar) == nil)
        #expect(run.summary == "Đã tự tải 1 lô lên Drive (1 file mới).")
        #expect(DriveAutoUpload.Run(stop: .cancelled).summary == nil)
    }
}
