import Foundation
import Testing
@testable import SmartDocCore

/// Đường đọc seri dự phòng bằng tiến trình mới. Tiến trình phụ ở đây là script giả: không Vision, không ảnh thật.
@Suite struct SerialHelperTests {
    private func reading(_ status: SerialStatus, serial: String? = nil, suggestion: String? = nil, run: Int = 10, failed: Int = 0) -> SerialReading {
        let name = serial.flatMap { Serial($0) }, hint = suggestion.flatMap { Serial($0) }
        let found = [name, hint].compactMap { $0 }.map { SerialCandidate(serial: $0, votes: 7, confidence: 1) }
        return SerialReading(status: status, serial: name, suggestion: hint, candidates: found, variantsRun: run,
                             variantsFailed: failed, isContentPage: false, contentMarkers: 0, isPortraitCover: false)
    }

    /// Script in đúng `body` ra stdout rồi thoát với `status`.
    private func script(_ body: String, status: Int = 0, sleep seconds: Int = 0) throws -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("serial-helper-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let data = dir.appendingPathComponent("answer.json"), url = dir.appendingPathComponent("helper.sh")
        try Data(body.utf8).write(to: data)
        let text = "#!/bin/sh\n" + (seconds > 0 ? "sleep \(seconds)\n" : "") + "cat '\(data.path)'\nexit \(status)\n"
        try Data(text.utf8).write(to: url)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        return url
    }

    private func json(_ reading: SerialReading) throws -> String {
        String(decoding: try JSONEncoder().encode(SerialReadingWire(reading)), as: UTF8.self)
    }

    @Test func wireKeepsWhatTheAppStores() throws {
        let original = reading(.auto, serial: "BG 230405")
        let wire = SerialReadingWire(original)
        let data = try JSONEncoder().encode(wire)
        let decoded = try JSONDecoder().decode(SerialReadingWire.self, from: data)
        #expect(decoded == wire)
        let back = try #require(decoded.reading)
        #expect(back.status == .auto)
        #expect(back.serial == Serial("BG 230405"))
        #expect(back.suggestion == nil)
        #expect(back.candidates == original.candidates)
        #expect(back.variantsRun == 10)
        #expect(back.variantsFailed == 0)
        #expect(back.region == nil)
    }

    @Test func wireWithABrokenNameIsNoReading() throws {
        var wire = SerialReadingWire(reading(.auto, serial: "BG 230405"))
        wire.serial = "khong phai seri"
        #expect(wire.reading == nil)
        wire = SerialReadingWire(reading(.suggested, suggestion: "Q 616588"))
        wire.suggestion = "???"
        #expect(wire.reading == nil)
        wire = SerialReadingWire(reading(.auto, serial: "BG 230405"))
        wire.candidates[0].serial = ""
        #expect(wire.reading == nil)
    }

    @Test func engineFailedOnlyWhenEveryRunFailed() {
        #expect(reading(.missing, run: 10, failed: 10).engineFailed)
        #expect(!reading(.missing, run: 10, failed: 9).engineFailed)
        #expect(!reading(.missing, run: 10, failed: 0).engineFailed)
        // Bìa không mở được: không lượt nào chạy, không phải lỗi của bộ đọc chữ.
        #expect(!reading(.missing, run: 0, failed: 0).engineFailed)
    }

    @Test func betterTakesTheRetryOnlyWithMoreEvidence() {
        let broken = reading(.missing, run: 10, failed: 10)
        let good = reading(.auto, serial: "BG 230405")
        #expect(SerialHelper.better(broken, good).serial == Serial("BG 230405"))
        #expect(SerialHelper.better(broken, nil).status == .missing)
        // Bản dự phòng cũng hỏng y như vậy, hoặc không mở được bìa: giữ bản đầu.
        #expect(SerialHelper.better(broken, reading(.missing, run: 10, failed: 10)).engineFailed)
        #expect(SerialHelper.better(broken, reading(.missing, run: 0, failed: 0)).engineFailed)
        // Hỏng một phần mà bản dự phòng đọc đủ: lấy bản đủ.
        let partial = reading(.suggested, suggestion: "BG 230405", run: 10, failed: 3)
        #expect(SerialHelper.better(partial, good).status == .auto)
        #expect(SerialHelper.better(good, broken).status == .auto)
    }

    @Test func readRunsTheHelperAndDecodesItsAnswer() throws {
        let answer = try json(reading(.auto, serial: "BG 230405"))
        let helper = try script(answer)
        let read = SerialHelper.read(executable: helper, file: URL(fileURLWithPath: "/tmp/bia.jpg"), rotation: 90)
        let result = try #require(read)
        #expect(result.status == .auto)
        #expect(result.serial == Serial("BG 230405"))
    }

    @Test func readRejectsFailuresGarbageAndTimeouts() throws {
        let file = URL(fileURLWithPath: "/tmp/bia.jpg")
        let answer = try json(reading(.auto, serial: "BG 230405"))
        let exitsBadly = try script(answer, status: 3), garbage = try script("khong phai json"), silent = try script("")
        let slow = try script(answer, sleep: 20)
        let afterBadExit = SerialHelper.read(executable: exitsBadly, file: file, rotation: 0)
        let afterGarbage = SerialHelper.read(executable: garbage, file: file, rotation: 0)
        let afterSilence = SerialHelper.read(executable: silent, file: file, rotation: 0)
        let withoutHelper = SerialHelper.read(executable: URL(fileURLWithPath: "/khong/co/file-nay"), file: file, rotation: 0)
        #expect(afterBadExit == nil)
        #expect(afterGarbage == nil)
        #expect(afterSilence == nil)
        #expect(withoutHelper == nil)
        let started = Date()
        let afterTimeout = SerialHelper.read(executable: slow, file: file, rotation: 0, timeout: 0.5)
        #expect(afterTimeout == nil)
        #expect(Date().timeIntervalSince(started) < 10)
    }

    @Test func helperPassesFlagFileAndRotation() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("serial-helper-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let seen = dir.appendingPathComponent("args.txt"), answer = dir.appendingPathComponent("answer.json")
        let url = dir.appendingPathComponent("helper.sh")
        let body = try json(reading(.missing))
        try Data(body.utf8).write(to: answer)
        try Data("#!/bin/sh\nprintf '%s\\n' \"$@\" > '\(seen.path)'\ncat '\(answer.path)'\n".utf8).write(to: url)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        let result = SerialHelper.read(executable: url, file: URL(fileURLWithPath: "/tmp/co dau cach/bia.jpg"), rotation: 270)
        #expect(result?.status == .missing)
        let args = try String(contentsOf: seen, encoding: .utf8).split(separator: "\n").map(String.init)
        #expect(args == [SerialHelper.flag, "/tmp/co dau cach/bia.jpg", "270"])
    }

    @Test func rescueRunsOnlyWhenVisionFailedLocally() {
        let file = URL(fileURLWithPath: "/tmp/bia.jpg")
        var calls = 0
        let good = reading(.auto, serial: "BG 230405")
        let rescue: (URL, Int) -> SerialReading? = { url, rotation in
            calls += 1
            #expect(url == file)
            #expect(rotation == 180)
            return good
        }
        // Đọc trong tiến trình ổn: không mở tiến trình nào.
        var outcome = SerialHelper.read(files: [file], rotation: 180, rescue: rescue) { _, _ in good }
        #expect(calls == 0)
        #expect(outcome.reading.status == .auto)
        #expect(!outcome.localEngineFailed)
        // Mọi lượt lỗi: bản dự phòng cứu tên, và app vẫn biết bộ đọc trong tiến trình đang hỏng.
        let broken = reading(.missing, run: 10, failed: 10)
        outcome = SerialHelper.read(files: [file], rotation: 180, rescue: rescue) { _, _ in broken }
        #expect(calls == 1)
        #expect(outcome.reading.serial == Serial("BG 230405"))
        #expect(outcome.localEngineFailed)
        // Không có đường dự phòng (trong test của app): giữ kết quả đầu.
        outcome = SerialHelper.read(files: [file], rotation: 180, rescue: nil) { _, _ in broken }
        #expect(outcome.reading.engineFailed)
        #expect(outcome.localEngineFailed)
        // Bản dự phòng cũng không chạy được.
        outcome = SerialHelper.read(files: [file], rotation: 180, rescue: { _, _ in nil }) { _, _ in broken }
        #expect(outcome.reading.engineFailed)
    }
}

/// Nút Đọc lại: chỉ hồ sơ chưa có tên mới về chờ đọc, và lượt đọc cũ còn chạy không ghi đè được nữa.
@Suite struct SerialRereadTests {
    private func setup() async throws -> (BatchStore, UUID, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-reread-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        // Kho không giải mã ảnh, chỉ cần dữ liệu khác rỗng.
        let page = PagePayload(jpeg: Data([0xFF, 0xD8, 0xFF, 0xD9]), width: 10, height: 10)
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [page])
        return (store, batch.id, id)
    }

    private func apply(_ store: BatchStore, _ b: UUID, _ c: UUID, _ status: SerialStatus, serial: String? = nil,
                       suggestion: String? = nil) async throws {
        let v = try await store.batch(b).cases[0]
        let name = serial.flatMap { Serial($0) }, hint = suggestion.flatMap { Serial($0) }
        _ = try await store.applyReading(batchID: b, caseID: c, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                         status: status, serial: name, suggestion: hint)
    }

    @Test func missingCaseGoesBackToPending() async throws {
        let (store, b, c) = try await setup()
        try await apply(store, b, c, .missing)
        let before = try await store.batch(b).cases[0]
        #expect(before.serialStatus == .missing)
        let updated = try await store.requestReading(batchID: b, caseID: c)
        let after = try #require(updated?.cases.first)
        #expect(after.serialStatus == .pending)
        #expect(after.serialVersion == before.serialVersion + 1)
        #expect(after.gcnVersion == before.gcnVersion)
        // Lượt đọc bắt đầu trước khi bấm Đọc lại không còn hiệu lực.
        let stale = try await store.applyReading(batchID: b, caseID: c, gcnVersion: before.gcnVersion, serialVersion: before.serialVersion,
                                                 status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(stale == nil)
        // Lượt đọc mới thì ghi được.
        try await apply(store, b, c, .auto, serial: "BG 230405")
        let named = try await store.batch(b).cases[0]
        #expect(named.serial == Serial("BG 230405"))
        #expect(named.serialStatus == .auto)
    }

    @Test func suggestionIsDroppedForAFreshRead() async throws {
        let (store, b, c) = try await setup()
        try await apply(store, b, c, .suggested, suggestion: "Q 616588")
        let updated = try await store.requestReading(batchID: b, caseID: c)
        let after = try #require(updated?.cases.first)
        #expect(after.serialStatus == .pending)
        #expect(after.suggestion == nil)
        #expect(after.serial == nil)
    }

    @Test func namedPendingAndCoverlessCasesAreLeftAlone() async throws {
        let (store, b, c) = try await setup()
        // Đang đọc.
        let whilePending = try await store.requestReading(batchID: b, caseID: c)
        #expect(whilePending == nil)
        // Tự đặt.
        try await apply(store, b, c, .auto, serial: "BG 230405")
        let whileAuto = try await store.requestReading(batchID: b, caseID: c)
        #expect(whileAuto == nil)
        // Người dùng đã xác nhận.
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("BG 230406"), status: .confirmed)
        let whileConfirmed = try await store.requestReading(batchID: b, caseID: c)
        #expect(whileConfirmed == nil)
        let kept = try await store.batch(b).cases[0]
        #expect(kept.serial == Serial("BG 230406"))
        #expect(kept.serialStatus == .confirmed)
        // Hồ sơ mở từ GT, chưa có bìa.
        let page = PagePayload(jpeg: Data([0xFF, 0xD8, 0xFF, 0xD9]), width: 10, height: 10)
        let (_, other) = try await store.addPages(batchID: b, caseID: nil, kind: .gt, images: [page])
        let withoutCover = try await store.requestReading(batchID: b, caseID: other)
        #expect(withoutCover == nil)
    }

    @Test func unknownCaseThrows() async throws {
        let (store, b, _) = try await setup()
        await #expect(throws: SmartDocError.self) { _ = try await store.requestReading(batchID: b, caseID: UUID()) }
    }
}

/// Tiến trình phụ có thư mục nhà riêng, nên đệm mô hình của nó là thứ app được phép xóa để biên dịch lại. Ngày
/// 10/11/2026 macOS dọn đệm 5–6 phút một lần vì ổ đĩa đầy và xóa mô hình app đang dùng. Tiến trình phụ ở đây là script giả.
@Suite struct SerialHelperPrivateCacheTests {
    private struct Rig {
        let dir: URL, home: URL, helper: URL, runs: URL
        var poison: URL { SerialHelper.caches(in: home).appendingPathComponent("poison") }
        var runCount: Int { ((try? String(contentsOf: runs, encoding: .utf8)) ?? "").split(separator: "\n").count }
    }

    private func wire(_ status: SerialStatus, serial: String? = nil, run: Int = 10, failed: Int = 0) throws -> String {
        let name = serial.flatMap { Serial($0) }
        let found = name.map { [SerialCandidate(serial: $0, votes: 7, confidence: 1)] } ?? []
        let reading = SerialReading(status: status, serial: name, suggestion: nil, candidates: found, variantsRun: run,
                                    variantsFailed: failed, isContentPage: false, contentMarkers: 0, isPortraitCover: false)
        return String(decoding: try JSONEncoder().encode(SerialReadingWire(reading)), as: UTF8.self)
    }

    /// Script ghi lại mỗi lần chạy cùng HOME nó thấy; có file `poison` trong đệm riêng thì trả `poisoned`, không thì `clean`.
    private func rig(clean: String, poisoned: String, status: Int = 0) throws -> Rig {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("serial-helper-home-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let rig = Rig(dir: dir, home: dir.appendingPathComponent("nha rieng"), helper: dir.appendingPathComponent("helper.sh"),
                      runs: dir.appendingPathComponent("runs.txt"))
        let good = dir.appendingPathComponent("clean.json"), bad = dir.appendingPathComponent("poisoned.json")
        try Data(clean.utf8).write(to: good)
        try Data(poisoned.utf8).write(to: bad)
        let text = """
        #!/bin/sh
        printf '%s|%s\\n' "$HOME" "$CFFIXED_USER_HOME" >> '\(rig.runs.path)'
        if [ -f "$HOME/Library/Caches/poison" ]; then cat '\(bad.path)'; else cat '\(good.path)'; fi
        exit \(status)

        """
        try Data(text.utf8).write(to: rig.helper)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: rig.helper.path)
        return rig
    }

    private func poison(_ rig: Rig) throws {
        try FileManager.default.createDirectory(at: SerialHelper.caches(in: rig.home), withIntermediateDirectories: true)
        try Data("gói dở".utf8).write(to: rig.poison)
    }

    private let cover = URL(fileURLWithPath: "/tmp/bia.jpg")

    @Test func helperRunsInItsOwnHome() throws {
        let good = try wire(.auto, serial: "BG 230405")
        let rig = try rig(clean: good, poisoned: good)
        let result = SerialHelper.read(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(result?.serial == Serial("BG 230405"))
        let seen = try String(contentsOf: rig.runs, encoding: .utf8).trimmingCharacters(in: .newlines)
        #expect(seen == "\(rig.home.path)|\(rig.home.path)")
        var isDirectory: ObjCBool = false
        #expect(FileManager.default.fileExists(atPath: SerialHelper.caches(in: rig.home).path, isDirectory: &isDirectory))
        #expect(isDirectory.boolValue)
        // Không truyền thư mục nhà thì tiến trình phụ thấy đúng môi trường của app.
        let plain = try self.rig(clean: good, poisoned: good)
        _ = SerialHelper.read(executable: plain.helper, file: cover, rotation: 0)
        let inherited = try String(contentsOf: plain.runs, encoding: .utf8).trimmingCharacters(in: .newlines)
        #expect(!inherited.contains(plain.home.path))
    }

    @Test func aBrokenPrivateCacheIsDroppedAndTheReadRetriedOnce() throws {
        let good = try wire(.auto, serial: "BG 230405"), broken = try wire(.missing, run: 10, failed: 10)
        let rig = try rig(clean: good, poisoned: broken)
        try poison(rig)
        let result = SerialHelper.readWithPrivateCache(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(result?.status == .auto)
        #expect(result?.serial == Serial("BG 230405"))
        #expect(rig.runCount == 2)
        #expect(!FileManager.default.fileExists(atPath: rig.poison.path))
    }

    @Test func aWorkingPrivateCacheIsKeptAndReadOnce() throws {
        let good = try wire(.auto, serial: "BG 230405")
        let rig = try rig(clean: good, poisoned: good)
        try poison(rig)
        let result = SerialHelper.readWithPrivateCache(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(result?.serial == Serial("BG 230405"))
        #expect(rig.runCount == 1)
        // Mô hình đã biên dịch còn nguyên: lần đọc sau không phải biên dịch lại.
        #expect(FileManager.default.fileExists(atPath: rig.poison.path))
    }

    @Test func twoFailuresKeepTheEngineFailureAndStopThere() throws {
        let broken = try wire(.missing, run: 10, failed: 10)
        let rig = try rig(clean: broken, poisoned: broken)
        let result = SerialHelper.readWithPrivateCache(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(result?.engineFailed == true)
        #expect(rig.runCount == 2)
        // Tiến trình phụ thoát lỗi cả hai lần: không có kết quả nào.
        let dead = try self.rig(clean: broken, poisoned: broken, status: 3)
        let none = SerialHelper.readWithPrivateCache(executable: dead.helper, file: cover, rotation: 0, home: dead.home)
        #expect(none == nil)
        #expect(dead.runCount == 2)
    }

    @Test func aPartlyFailedFirstReadIsReplacedOnlyByABetterOne() throws {
        let partial = try wire(.missing, run: 10, failed: 4), good = try wire(.auto, serial: "BG 230405")
        let rig = try rig(clean: good, poisoned: partial)
        try poison(rig)
        let healed = SerialHelper.readWithPrivateCache(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(healed?.status == .auto)
        // Lần thử lại còn tệ hơn thì giữ bản đầu.
        let worse = try wire(.missing, run: 10, failed: 10)
        let stuck = try self.rig(clean: worse, poisoned: partial)
        try poison(stuck)
        let kept = SerialHelper.readWithPrivateCache(executable: stuck.helper, file: cover, rotation: 0, home: stuck.home)
        #expect(kept?.variantsFailed == 4)
        #expect(stuck.runCount == 2)
    }

    @Test func anUnreadableCoverIsNotRetried() throws {
        let unread = try wire(.missing, run: 0, failed: 0)
        let rig = try rig(clean: unread, poisoned: unread)
        try poison(rig)
        let result = SerialHelper.readWithPrivateCache(executable: rig.helper, file: cover, rotation: 0, home: rig.home)
        #expect(result?.variantsRun == 0)
        #expect(rig.runCount == 1)
        #expect(FileManager.default.fileExists(atPath: rig.poison.path))
    }
}

@Suite struct LowDiskTests {
    private let gigabyte: Int64 = 1_073_741_824

    @Test func lowMeansBelowTheThreshold() {
        #expect(LowDisk.isLow(7 * gigabyte))
        #expect(LowDisk.isLow(0))
        #expect(LowDisk.isLow(LowDisk.threshold - 1))
        #expect(!LowDisk.isLow(LowDisk.threshold))
        #expect(!LowDisk.isLow(120 * gigabyte))
        // Không hỏi được chỗ trống thì không đổ lỗi cho ổ đĩa.
        #expect(!LowDisk.isLow(nil))
        // Mức ngày 10/11/2026, lúc macOS dọn đệm 5–6 phút một lần, phải nằm trong vùng báo.
        #expect(LowDisk.isLow(Int64(6.9 * 1_073_741_824)))
    }

    @Test func describeReadsLikeFinder() {
        #expect(LowDisk.describe(Int64(6.9 * 1_073_741_824)) == "6,9 GB")
        #expect(LowDisk.describe(gigabyte / 2) == "0,5 GB")
        #expect(LowDisk.describe(24 * gigabyte) == "24 GB")
        #expect(LowDisk.describe(0) == "0,0 GB")
        #expect(LowDisk.describe(-5) == "0,0 GB")
    }

    @Test func freeBytesAnswersForTheHomeVolume() throws {
        let free = try #require(LowDisk.freeBytes())
        #expect(free > 0)
        #expect(LowDisk.freeBytes(at: URL(fileURLWithPath: "/khong/co/thu-muc-nay")) == nil)
    }
}
