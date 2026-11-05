import AppKit
import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Camera giả có thể giữ ảnh lại để kiểm trạng thái giữa chừng. Không dùng camera hay hồ sơ thật.
@MainActor
final class FakeCamera {
    var heldBack = false
    var failure: Error?
    private var waiting: [CheckedContinuation<Void, Never>] = []
    private(set) var shots = 0

    func capture() async throws -> Data {
        shots += 1
        if heldBack { await withCheckedContinuation { waiting.append($0) } }
        if let failure { throw failure }
        return Data([0xff, 0xd8, 0xff, 0xd9])
    }

    func release() {
        heldBack = false
        waiting.forEach { $0.resume() }
        waiting = []
    }
}

enum DeskFault: Error { case disk, camera }

@MainActor
final class DeskRig {
    let store: BatchStore
    let batchID: UUID
    let camera = FakeCamera()
    var failSaves = 0
    var saves = 0
    var abandoned: [DeskPendingShot] = []
    private(set) var session: DeskSession!

    init(plan: ((UUID) -> DeskPlan)? = nil) async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Desk-" + UUID().uuidString)
        store = try BatchStore(root: root)
        batchID = try await store.createBatch(name: "giả").id
        let camera = camera
        session = DeskSession(
            plan: plan?(batchID) ?? DeskPlan(batchID: batchID),
            capture: { try await camera.capture() },
            process: { _ in PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 30, height: 40) },
            save: { [unowned self] page, target in
                saves += 1
                if failSaves > 0 {
                    failSaves -= 1
                    throw DeskFault.disk
                }
                return try await store.commit(pages: [page], to: target)
            },
            abandon: { [unowned self] in abandoned.append($0) })
    }

    /// Đợi theo đồng hồ thật: máy bận thì đếm vòng lặp sẽ thoát trước khi ảnh lưu xong.
    func idle() async {
        let deadline = ContinuousClock.now + .seconds(10)
        while session.phase == .capturing || session.phase == .saving {
            guard ContinuousClock.now < deadline else {
                Issue.record("Lượt chụp không xong sau 10 giây, phase \(session.phase)")
                return
            }
            try? await Task.sleep(for: .milliseconds(1))
        }
    }

    func cases() async throws -> [CaseRecord] { try await store.batch(batchID).cases }

    @discardableResult
    func shot() async -> Bool {
        let started = session.shoot()
        #expect(started, "Nút chụp phải sẵn sàng, phase \(session.phase)")
        await idle()
        return started
    }
}

@MainActor @Suite struct DeskSessionTests {
    @Test func planMapsToEveryTarget() {
        let b = UUID(), c = UUID()
        var plan = DeskPlan(batchID: b)
        #expect(plan.target == .newCase(batchID: b))
        plan.didSave(caseID: c)
        #expect(plan.target == .gcn(batchID: b, caseID: c))
        plan.show(.gt)
        #expect(plan.target == .gt(batchID: b, caseID: c))
        plan.nextCase()
        #expect(plan.target == .newCase(batchID: b))

        var first = DeskPlan(batchID: b, first: .gt)
        #expect(first.target == .newCaseFromGT(batchID: b))
        first.didSave(caseID: c)
        #expect(first.target == .gt(batchID: b, caseID: c))
        first.nextCase()
        #expect(first.target == .newCaseFromGT(batchID: b), "GT-first carries over to the next case")

        #expect(DeskPlan(batchID: b, caseID: c, kind: .gcn).target == .gcn(batchID: b, caseID: c))

        var chosen = DeskPlan(batchID: b)
        chosen.show(.gt)
        #expect(chosen.target == .newCaseFromGT(batchID: b))
        chosen.didSave(caseID: c)
        chosen.show(.gcn)
        chosen.nextCase()
        #expect(chosen.target == .newCaseFromGT(batchID: b), "Choosing GT before the first page sticks for later cases")
    }

    @Test func settingsAreFixedWhenShutterIsPressed() async throws {
        // Đổi xoay hoặc cắt khi ảnh đang về không được ảnh hưởng ảnh đó.
        let rig = try await DeskRig()
        var rotation = 0
        var used: [Int] = []
        let camera = rig.camera
        let store = rig.store
        let session = DeskSession(
            plan: DeskPlan(batchID: rig.batchID),
            capture: { try await camera.capture() },
            prepare: {
                let chosen = rotation
                return { @MainActor _ in
                    used.append(chosen)
                    return PagePayload(jpeg: Data([1]), width: 3, height: 4)
                }
            },
            save: { try await store.commit(pages: [$0], to: $1) },
            abandon: { _ in })
        camera.heldBack = true
        #expect(session.shoot())
        rotation = 90
        camera.release()
        await session.finish()
        #expect(used == [0])
    }

    @Test func severalShotsStayInOneCaseUntilNextCase() async throws {
        let rig = try await DeskRig()
        for _ in 0..<3 { #expect(await rig.shot()) }
        #expect(rig.session.show(.gt))
        for _ in 0..<2 { await rig.shot() }
        var cases = try await rig.cases()
        #expect(cases.count == 1)
        #expect(cases[0].gcnPages.count == 3 && cases[0].gtPages.count == 2)
        #expect(rig.session.savedCount == 5)

        #expect(rig.session.nextCase())
        await rig.shot()
        cases = try await rig.cases()
        #expect(cases.count == 2)
        #expect(cases[1].gcnPages.count == 1)
    }

    @Test func gtFirstThenGCNIsOneCaseNamedFromCover() async throws {
        let rig = try await DeskRig { DeskPlan(batchID: $0, first: .gt) }
        await rig.shot()
        await rig.shot()
        var record = try #require(try await rig.cases().first)
        #expect(record.gtPages.count == 2 && record.awaitsCover)
        rig.session.show(.gcn)
        await rig.shot()
        record = try #require(try await rig.cases().first)
        #expect(try await rig.cases().count == 1)
        #expect(record.gcnPages.count == 1 && !record.awaitsCover && record.serialStatus == .pending)
    }

    @Test func existingCaseWaitingForCoverIsTheTarget() async throws {
        let root = try await DeskRig()
        let made = try await root.store.commit(pages: [PagePayload(jpeg: Data([1]), width: 3, height: 4)],
                                               to: .newCaseFromGT(batchID: root.batchID))
        let batch = root.batchID
        let rig = root
        rig.session.nextCase()
        let pinned = DeskSession(plan: DeskPlan(batchID: batch, caseID: made.caseID, kind: .gcn),
                                 capture: { Data([1]) },
                                 process: { _ in PagePayload(jpeg: Data([1]), width: 3, height: 4) },
                                 save: { try await rig.store.commit(pages: [$0], to: $1) },
                                 abandon: { _ in })
        pinned.shoot()
        await pinned.finish()
        let cases = try await rig.cases()
        #expect(cases.count == 1)
        #expect(cases[0].gcnPages.count == 1)
    }

    @Test func pressWhileCapturingOrSavingIsIgnored() async throws {
        let rig = try await DeskRig()
        rig.camera.heldBack = true
        #expect(rig.session.shoot())
        #expect(rig.session.phase == .capturing)
        for _ in 0..<20 { #expect(!rig.session.shoot()) }
        await Task.yield()
        rig.camera.release()
        await rig.idle()
        #expect(rig.camera.shots == 1)
        #expect(try await rig.cases().first?.gcnPages.count == 1)
    }

    @Test func noPlanChangeWhileShotIsInFlight() async throws {
        let rig = try await DeskRig()
        await rig.shot()
        rig.camera.heldBack = true
        rig.session.shoot()
        #expect(!rig.session.show(.gt))
        #expect(!rig.session.nextCase())
        await Task.yield()
        rig.camera.release()
        await rig.idle()
        let record = try #require(try await rig.cases().first)
        #expect(record.gcnPages.count == 2 && record.gtPages.isEmpty)
    }

    @Test func captureFailureSavesNothing() async throws {
        let rig = try await DeskRig()
        rig.camera.failure = DeskFault.camera
        #expect(await rig.shot())
        #expect(rig.saves == 0)
        #expect(rig.session.phase == .ready)
        #expect(rig.session.savedCount == 0)
        #expect(rig.session.notice?.contains("chưa được lưu") == true)
        #expect(try await rig.cases().isEmpty)
    }

    @Test func unreadablePhotoSavesNothing() async throws {
        let rig = try await DeskRig()
        let store = rig.store
        let session = DeskSession(plan: DeskPlan(batchID: rig.batchID), capture: { Data([0]) },
                                  process: { _ in throw SmartDocError.invalidImage },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        session.shoot()
        await session.finish()
        #expect(session.pending == nil)
        #expect(session.savedCount == 0)
        #expect(try await rig.cases().isEmpty)
    }

    @Test func noticeSaysSavedOnlyAfterSaveSucceeds() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 1
        await rig.shot()
        #expect(rig.session.savedCount == 0)
        #expect(rig.session.notice?.contains("Đã lưu") == false)
        rig.session.retry()
        await rig.idle()
        #expect(rig.session.savedCount == 1)
        #expect(rig.session.notice == "Đã lưu trang 1 của GCN.")
    }

    @Test func firstPageFailureLocksShutterAndRetryMakesOneCase() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 2
        await rig.shot()
        #expect(rig.session.phase == .unsaved)
        #expect(rig.session.pending?.target == .newCase(batchID: rig.batchID))
        #expect(!rig.session.shoot(), "Shooting on would create a second case for the same document")
        #expect(!rig.session.show(.gt))
        #expect(!rig.session.nextCase())
        rig.session.retry()
        await rig.idle()
        #expect(rig.session.phase == .unsaved, "A failed retry keeps the photo")
        rig.session.retry()
        await rig.idle()
        #expect(rig.session.phase == .ready)
        #expect(rig.session.pending == nil)
        await rig.shot()
        let cases = try await rig.cases()
        #expect(cases.count == 1)
        #expect(cases[0].gcnPages.count == 2)
    }

    @Test func discardIsTheOnlyWayToDropAPhoto() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 1
        await rig.shot()
        rig.session.discardPending()
        #expect(rig.session.pending == nil && rig.session.phase == .ready)
        #expect(rig.abandoned.isEmpty)
        #expect(try await rig.cases().isEmpty)
    }

    @Test func finishWaitsForShotInFlight() async throws {
        let rig = try await DeskRig()
        rig.camera.heldBack = true
        rig.session.shoot()
        await Task.yield()
        let closing = Task { await rig.session.finish() }
        await Task.yield()
        #expect(!rig.session.shoot())
        rig.camera.release()
        await closing.value
        #expect(rig.session.phase == .finished)
        #expect(try await rig.cases().first?.gcnPages.count == 1)
        #expect(!rig.session.shoot())
    }

    @Test func finishHandsUnsavedPhotoOverOnce() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 1
        await rig.shot()
        let page = rig.session.pending?.page.data
        await rig.session.finish()
        await rig.session.finish()
        #expect(rig.abandoned.count == 1)
        #expect(rig.abandoned.first?.page.data == page)
        #expect(rig.abandoned.first?.target == .newCase(batchID: rig.batchID))
    }

    @Test func photoInFlightWhenCameraDisappearsIsStillSaved() async throws {
        let rig = try await DeskRig()
        rig.camera.heldBack = true
        rig.session.shoot()
        await Task.yield()
        rig.session.cameraDidDisappear()
        rig.camera.release()
        await rig.idle()
        #expect(rig.session.phase == .cameraLost)
        #expect(try await rig.cases().first?.gcnPages.count == 1)
    }

    @Test func lostCameraBlocksShutterUntilItReturns() async throws {
        let rig = try await DeskRig()
        await rig.shot()
        rig.session.cameraDidDisappear()
        #expect(rig.session.phase == .cameraLost)
        #expect(!rig.session.shoot())
        #expect(rig.camera.shots == 1, "A lost camera must not fall through to another capture")
        #expect(rig.session.show(.gt), "The user may still end the document")
        rig.session.show(.gcn)
        rig.session.cameraDidReturn()
        #expect(rig.session.phase == .ready)
        await rig.shot()
        #expect(try await rig.cases().first?.gcnPages.count == 2)
    }

    @Test func unsavedPhotoSurvivesCameraComingBack() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 1
        await rig.shot()
        rig.session.cameraDidDisappear()
        #expect(rig.session.phase == .unsaved)
        rig.session.cameraDidReturn()
        #expect(rig.session.phase == .unsaved)
        #expect(rig.session.pending != nil)
    }

    @Test func retryAfterCameraLossSettlesOnLost() async throws {
        let rig = try await DeskRig()
        rig.failSaves = 1
        await rig.shot()
        rig.session.cameraDidDisappear()
        rig.session.retry()
        await rig.idle()
        #expect(rig.session.phase == .cameraLost)
        #expect(rig.session.savedCount == 1)
    }
}

@Suite struct ShutterKeyTests {
    private func decide(key: UInt16 = ShutterKey.spaceKeyCode, repeating: Bool = false, modifiers: Bool = false,
                        active: Bool = true, typing: Bool = false) -> ShutterKey.Decision {
        ShutterKey.decide(keyCode: key, isRepeat: repeating, hasModifiers: modifiers,
                          cameraWindowActive: active, isEnteringText: typing)
    }

    @Test func spaceShoots() { #expect(decide() == .shoot) }
    @Test func holdingSpaceDoesNotShootAgain() { #expect(decide(repeating: true) == .swallow) }
    @Test func typingKeepsSpace() { #expect(decide(typing: true) == .pass) }
    @Test func typingKeepsRepeatedSpace() { #expect(decide(repeating: true, typing: true) == .pass) }
    @Test func otherWindowKeepsSpace() { #expect(decide(active: false) == .pass) }
    @Test func modifiersKeepSpace() { #expect(decide(modifiers: true) == .pass) }
    @Test func otherKeysPass() { #expect(decide(key: 36) == .pass) }
}

@Suite struct DeskDeviceTests {
    private let phone = DeskDevice(id: "phone", name: "iPhone", isIPhone: true)
    private let other = DeskDevice(id: "phone2", name: "iPhone 2", isIPhone: true)
    private let mac = DeskDevice(id: "mac", name: "FaceTime", isIPhone: false)
    private let desk = DeskDevice(id: "desk", name: "Desk View", isIPhone: false)

    @Test func prefersIPhoneEvenIfListedLast() { #expect(DeskDevice.preferred(in: [mac, desk, phone], remembered: nil) == phone) }
    @Test func remembersChosenPhone() { #expect(DeskDevice.preferred(in: [phone, other], remembered: "phone2") == other) }
    @Test func noPhoneMeansNoCamera() { #expect(DeskDevice.preferred(in: [mac, desk], remembered: nil) == nil) }
    @Test func rememberedMacCameraIsNotAutomatic() { #expect(DeskDevice.preferred(in: [mac], remembered: "mac") == nil) }
    @Test func goneRememberedPhoneFallsToOtherPhoneOnly() {
        #expect(DeskDevice.preferred(in: [mac, other], remembered: "phone") == other)
    }
}

@Suite struct DeskFormatTests {
    @Test func picksLargestPhotoAcrossFormats() {
        let formats = [DeskFormat(index: 0, photoWidth: 1920, photoHeight: 1080, maxFrameRate: 30),
                       DeskFormat(index: 1, photoWidth: 4032, photoHeight: 3024, maxFrameRate: 30),
                       DeskFormat(index: 2, photoWidth: 1920, photoHeight: 1440, maxFrameRate: 60)]
        #expect(DeskFormat.best(formats)?.index == 1)
    }

    @Test func tieGoesToLowerFrameRate() {
        let formats = [DeskFormat(index: 0, photoWidth: 1920, photoHeight: 1440, maxFrameRate: 60),
                       DeskFormat(index: 1, photoWidth: 1920, photoHeight: 1440, maxFrameRate: 30)]
        #expect(DeskFormat.best(formats)?.index == 1)
    }

    @Test func noFormatsMeansNoChoice() { #expect(DeskFormat.best([]) == nil) }
}

@Suite struct DeskPhotoSizeTests {
    @Test func picksLargestOfActiveFormat() {
        let sizes = [DeskPhotoSize(width: 1920, height: 1080), DeskPhotoSize(width: 1280, height: 720)]
        #expect(DeskPhotoSize.largest(of: sizes) == DeskPhotoSize(width: 1920, height: 1080))
    }

    @Test func emptyMeansNoRequest() { #expect(DeskPhotoSize.largest(of: []) == nil) }
}

@Suite struct ObjCExceptionTests {
    @Test func raisedExceptionBecomesAnError() {
        #expect(throws: ObjCFailure(name: "NSInvalidArgumentException", reason: "kích thước sai")) {
            try ObjCExceptions.catching {
                NSException(name: .invalidArgumentException, reason: "kích thước sai", userInfo: nil).raise()
            }
        }
    }

    @Test func normalBlockRunsOnce() throws {
        var runs = 0
        try ObjCExceptions.catching { runs += 1 }
        #expect(runs == 1)
    }
}

@Suite struct DocumentCropSafetyTests {
    private func p(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x, y: y) }

    @Test func clearPageIsSafe() {
        #expect(DocumentCrop.isSafe(corners: [p(0.2, 0.9), p(0.8, 0.9), p(0.8, 0.1), p(0.2, 0.1)]))
    }

    @Test func mildPerspectiveIsSafe() {
        #expect(DocumentCrop.isSafe(corners: [p(0.25, 0.9), p(0.75, 0.9), p(0.85, 0.1), p(0.15, 0.1)]))
    }

    @Test func cornerAtFrameEdgeIsNotSafe() {
        #expect(!DocumentCrop.isSafe(corners: [p(0.0, 0.9), p(0.8, 0.9), p(0.8, 0.1), p(0.2, 0.1)]))
    }

    @Test func tinyOrFullFrameIsNotSafe() {
        #expect(!DocumentCrop.isSafe(corners: [p(0.45, 0.55), p(0.55, 0.55), p(0.55, 0.45), p(0.45, 0.45)]))
        #expect(!DocumentCrop.isSafe(corners: [p(0.02, 0.98), p(0.98, 0.98), p(0.98, 0.02), p(0.02, 0.02)]))
    }

    @Test func concaveOrCrossedIsNotSafe() {
        #expect(!DocumentCrop.isSafe(corners: [p(0.2, 0.9), p(0.5, 0.3), p(0.8, 0.1), p(0.2, 0.1)]))
        #expect(!DocumentCrop.isSafe(corners: [p(0.2, 0.9), p(0.8, 0.1), p(0.8, 0.9), p(0.2, 0.1)]))
    }

    @Test func strongPerspectiveIsNotSafe() {
        #expect(!DocumentCrop.isSafe(corners: [p(0.45, 0.9), p(0.55, 0.9), p(0.9, 0.1), p(0.1, 0.1)]))
    }

    @Test func wrongCornerCountIsNotSafe() {
        #expect(!DocumentCrop.isSafe(corners: [p(0.2, 0.9), p(0.8, 0.9), p(0.8, 0.1)]))
    }
}

/// Ảnh giả: tờ giấy trắng trên nền tối, bốn góc có ô màu để biết cắt có mất nội dung không.
@Suite struct DeskPhotoTests {
    private func desk(corners: [CGPoint], width: Int = 1920, height: Int = 1440) throws -> Data {
        let ctx = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                         space: CGColorSpaceCreateDeviceRGB(),
                                         bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        ctx.setFillColor(CGColor(red: 0.16, green: 0.12, blue: 0.1, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.setFillColor(CGColor(red: 0.97, green: 0.97, blue: 0.95, alpha: 1))
        ctx.beginPath()
        ctx.addLines(between: corners + [corners[0]])
        ctx.fillPath()
        let colors: [CGColor] = [CGColor(red: 1, green: 0, blue: 0, alpha: 1), CGColor(red: 0, green: 0.7, blue: 0, alpha: 1),
                                 CGColor(red: 0, green: 0, blue: 1, alpha: 1), CGColor(red: 0.9, green: 0.6, blue: 0, alpha: 1)]
        let center = CGPoint(x: corners.map(\.x).reduce(0, +) / 4, y: corners.map(\.y).reduce(0, +) / 4)
        for (corner, color) in zip(corners, colors) {
            let spot = CGPoint(x: corner.x + (center.x - corner.x) * 0.12, y: corner.y + (center.y - corner.y) * 0.12)
            ctx.setFillColor(color)
            ctx.fillEllipse(in: CGRect(x: spot.x - 30, y: spot.y - 30, width: 60, height: 60))
        }
        let image = try #require(ctx.makeImage())
        let bytes = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(bytes, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, nil)
        #expect(CGImageDestinationFinalize(destination))
        return bytes as Data
    }

    /// Đếm màu còn lại sau khi cắt, thay vì tin vào kích thước.
    private func markerColors(_ payload: PagePayload) throws -> Int {
        let image = try #require(NSBitmapImageRep(data: payload.data))
        var seen = Set<Int>()
        let step = max(image.pixelsWide, image.pixelsHigh) / 300
        for x in stride(from: 0, to: image.pixelsWide, by: max(step, 1)) {
            for y in stride(from: 0, to: image.pixelsHigh, by: max(step, 1)) {
                guard let c = image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { continue }
                // Ngưỡng rộng vì đổi không gian màu nâng kênh xanh lá lên khoảng 0,3.
                if c.redComponent > 0.75, c.greenComponent < 0.4, c.blueComponent < 0.25 { seen.insert(0) }
                if c.greenComponent > 0.5, c.redComponent < 0.35, c.blueComponent < 0.35 { seen.insert(1) }
                if c.blueComponent > 0.75, c.redComponent < 0.3, c.greenComponent < 0.5 { seen.insert(2) }
                if c.redComponent > 0.75, c.greenComponent > 0.45, c.greenComponent < 0.75, c.blueComponent < 0.25 { seen.insert(3) }
            }
        }
        return seen.count
    }

    @Test func straightPageKeepsAllCorners() throws {
        let data = try desk(corners: [CGPoint(x: 500, y: 120), CGPoint(x: 1420, y: 120), CGPoint(x: 1420, y: 1320), CGPoint(x: 500, y: 1320)])
        #expect(try markerColors(ScanImport.payload(fromImage: data)) == 4)
    }

    @Test func tiltedPageKeepsAllCorners() throws {
        let data = try desk(corners: [CGPoint(x: 620, y: 80), CGPoint(x: 1500, y: 240), CGPoint(x: 1300, y: 1340), CGPoint(x: 420, y: 1180)])
        #expect(try markerColors(ScanImport.payload(fromImage: data)) == 4)
    }

    @Test func perspectivePageKeepsAllCorners() throws {
        let data = try desk(corners: [CGPoint(x: 560, y: 180), CGPoint(x: 1360, y: 180), CGPoint(x: 1500, y: 1300), CGPoint(x: 420, y: 1300)])
        #expect(try markerColors(ScanImport.payload(fromImage: data)) == 4)
    }

    @Test func pageRunningOffFrameKeepsWholePhoto() throws {
        let data = try desk(corners: [CGPoint(x: -300, y: 200), CGPoint(x: 1000, y: 200), CGPoint(x: 1000, y: 1300), CGPoint(x: -300, y: 1300)])
        let payload = try ScanImport.payload(fromImage: data)
        #expect(payload.width == 1920 && payload.height == 1440, "A page cut by the frame edge must not be cropped further")
    }

    @Test func cropOffKeepsWholePhoto() throws {
        let data = try desk(corners: [CGPoint(x: 500, y: 120), CGPoint(x: 1420, y: 120), CGPoint(x: 1420, y: 1320), CGPoint(x: 500, y: 1320)])
        let payload = try ScanImport.payload(fromImage: data, crop: false)
        #expect(payload.width == 1920 && payload.height == 1440)
    }

    @Test func rotationTurnsPixelsClockwiseBeforeSaving() throws {
        let width = 80, height = 40
        let ctx = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                         space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.setFillColor(CGColor(red: 1, green: 0, blue: 0, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width / 2, height: height))
        let image = try #require(ctx.makeImage())
        let turned = try #require(ImageTools.rotated(image, degrees: 90))
        #expect(turned.width == 40 && turned.height == 80)
        let rep = NSBitmapImageRep(cgImage: turned)
        let top = try #require(rep.colorAt(x: 20, y: 10)?.usingColorSpace(.sRGB))
        let bottom = try #require(rep.colorAt(x: 20, y: 70)?.usingColorSpace(.sRGB))
        #expect(top.blueComponent < 0.2, "The left half lands on top after a clockwise quarter turn")
        #expect(bottom.blueComponent > 0.8)
        #expect(ImageTools.rotated(image, degrees: 0)?.width == 80)
        #expect(ImageTools.rotated(image, degrees: 360)?.width == 80)
        #expect(ImageTools.rotated(image, degrees: -90)?.width == 40)
    }
}
