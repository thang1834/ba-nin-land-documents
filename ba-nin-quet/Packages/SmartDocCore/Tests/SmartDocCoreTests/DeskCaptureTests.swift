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
    /// Desk View mà không iPhone nào nhận là của mình: coi như camera khác.
    private let stray = DeskDevice(id: "stray", name: "Desk View", isIPhone: false)
    private let desk = DeskDevice(id: "desk", name: "Desk View", kind: .deskView(phoneID: "phone"))
    private let desk2 = DeskDevice(id: "desk2", name: "Desk View 2", kind: .deskView(phoneID: "phone2"))

    @Test func prefersIPhoneEvenIfListedLast() { #expect(DeskDevice.preferred(in: [mac, stray, phone], remembered: nil) == phone) }
    @Test func defaultsToDeskViewOfThePhone() { #expect(DeskDevice.preferred(in: [mac, phone, desk], remembered: nil) == desk) }
    @Test func deskViewListedFirstStillBelongsToItsPhone() { #expect(DeskDevice.preferred(in: [desk, phone], remembered: nil) == desk) }
    @Test func deskViewOfAnotherPhoneIsNotUsed() { #expect(DeskDevice.preferred(in: [phone, desk2], remembered: nil) == phone) }
    @Test func deskViewWithoutItsPhoneIsNotAutomatic() { #expect(DeskDevice.preferred(in: [mac, desk], remembered: nil) == nil) }
    @Test func remembersMainCameraOverDeskView() { #expect(DeskDevice.preferred(in: [desk, phone], remembered: "phone") == phone) }
    @Test func remembersChosenPhone() { #expect(DeskDevice.preferred(in: [phone, other], remembered: "phone2") == other) }
    @Test func remembersDeskViewOfSecondPhone() {
        #expect(DeskDevice.preferred(in: [desk, phone, desk2, other], remembered: "desk2") == desk2)
    }
    @Test func goneRememberedDeskViewFallsBackToDefault() {
        #expect(DeskDevice.preferred(in: [phone, desk], remembered: "desk-old") == desk)
        #expect(DeskDevice.preferred(in: [phone], remembered: "desk") == phone)
    }
    @Test func noPhoneMeansNoCamera() { #expect(DeskDevice.preferred(in: [mac, stray], remembered: nil) == nil) }
    @Test func rememberedMacCameraIsNotAutomatic() { #expect(DeskDevice.preferred(in: [mac], remembered: "mac") == nil) }
    @Test func rememberedStrayDeskViewIsNotAutomatic() { #expect(DeskDevice.preferred(in: [stray], remembered: "stray") == nil) }
    @Test func goneRememberedPhoneFallsToOtherPhoneOnly() {
        #expect(DeskDevice.preferred(in: [mac, other], remembered: "phone") == other)
    }

    @Test func strayDeskViewIsNeitherPhoneNorDeskView() {
        #expect(!stray.isIPhone && !stray.isDeskView && stray.phoneID == nil)
        #expect(desk.isDeskView && !desk.isIPhone && desk.phoneID == "phone")
        #expect(phone.isIPhone && phone.phoneID == "phone")
    }

    @Test func listsDeskViewsThenPhonesThenOthersInSystemOrder() {
        #expect(DeskDevice.ordered([mac, phone, desk, other, desk2]) == [desk, desk2, phone, other, mac])
    }
}

@Suite struct DeskZoomTests {
    @Test func clampsToRange() {
        #expect(DeskZoom.clamped(0) == 1)
        #expect(DeskZoom.clamped(0.5) == 1)
        #expect(DeskZoom.clamped(5) == 3)
        #expect(DeskZoom.clamped(.nan) == 1)
        #expect(DeskZoom.clamped(1.5) == 1.5)
    }

    @Test func stepsSnapToQuarterMarks() {
        #expect(DeskZoom.stepped(1, direction: 1) == 1.25)
        #expect(DeskZoom.stepped(1.1, direction: 1) == 1.25)
        #expect(DeskZoom.stepped(1.1, direction: -1) == 1)
        #expect(DeskZoom.stepped(1.25, direction: -1) == 1)
        #expect(DeskZoom.stepped(3, direction: 1) == 3)
        #expect(DeskZoom.stepped(1, direction: -1) == 1)
    }

    @Test func regionIsCenteredAndWholeAtOne() {
        #expect(DeskZoom.region(width: 1920, height: 1440, zoom: 1) == CGRect(x: 0, y: 0, width: 1920, height: 1440))
        #expect(DeskZoom.region(width: 1920, height: 1440, zoom: 2) == CGRect(x: 480, y: 360, width: 960, height: 720))
        #expect(DeskZoom.region(width: 1920, height: 1440, zoom: 3) == CGRect(x: 640, y: 480, width: 640, height: 480))
        #expect(DeskZoom.region(width: 1920, height: 1440, zoom: 0.5) == CGRect(x: 0, y: 0, width: 1920, height: 1440))
    }

    /// Ảnh 400×300 nền trắng, ô đỏ 200×150 ở giữa: zoom 2 giữ đúng ô đỏ, zoom 1 giữ cả ảnh.
    @Test func importKeepsOnlyTheCenterWhenZoomed() throws {
        let data = try Self.png(width: 400, height: 300)
        let zoomed = try ScanImport.payload(fromImage: data, crop: false, zoom: 2)
        #expect(zoomed.width == 200 && zoomed.height == 150)
        let image = try #require(ImageTools.decode(zoomed.data, maxEdge: 8192))
        let corner = try #require(Self.pixel(image, x: 2, y: 2))
        let middle = try #require(Self.pixel(image, x: 100, y: 75))
        #expect(corner.red > 200 && corner.green < 60, "góc vùng zoom phải nằm trong ô đỏ")
        #expect(middle.red > 200 && middle.green < 60)
        let plain = try ScanImport.payload(fromImage: data, crop: false, zoom: 1)
        #expect(plain.width == 400 && plain.height == 300)
    }

    private static func png(width: Int, height: Int) throws -> Data {
        let space = CGColorSpaceCreateDeviceRGB()
        let context = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                             space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.setFillColor(CGColor(red: 1, green: 0, blue: 0, alpha: 1))
        context.fill(CGRect(x: width / 4, y: height / 4, width: width / 2, height: height / 2))
        let image = try #require(context.makeImage())
        let out = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(out, UTType.png.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, nil)
        #expect(CGImageDestinationFinalize(destination))
        return out as Data
    }

    private static func pixel(_ image: CGImage, x: Int, y: Int) -> (red: Int, green: Int, blue: Int)? {
        var bytes = [UInt8](repeating: 0, count: 4)
        guard let context = CGContext(data: &bytes, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                                      space: CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        context.draw(image, in: CGRect(x: -x, y: -(image.height - 1 - y), width: image.width, height: image.height))
        return (Int(bytes[0]), Int(bytes[1]), Int(bytes[2]))
    }
}

@Suite struct DeskRetakeTests {
    private let batch = UUID(), caseID = UUID()
    private let page = PageRecord(file: "a.jpg", width: 10, height: 10)

    @Test func retakeTargetsThePageThenClearsAfterSave() {
        var plan = DeskPlan(batchID: batch, caseID: caseID, kind: .gt)
        let began = plan.beginRetake(page)
        #expect(began)
        #expect(plan.target == .recapture(batchID: batch, caseID: caseID, kind: .gt, pageID: page.id, expectedPage: page))
        plan.didSave(caseID: caseID)
        #expect(plan.retake == nil && plan.target == .gt(batchID: batch, caseID: caseID))
    }

    @Test func planCanOpenAlreadyAimedAtAPage() {
        var plan = DeskPlan(batchID: batch, caseID: caseID, kind: .gcn, retake: page)
        #expect(plan.target == .recapture(batchID: batch, caseID: caseID, kind: .gcn, pageID: page.id, expectedPage: page))
        #expect(plan.target(for: .gt) == plan.target)
        plan.didSave(caseID: caseID)
        #expect(plan.retake == nil && plan.target == .gcn(batchID: batch, caseID: caseID))
    }

    @Test func retakeNeedsAnExistingCase() {
        var plan = DeskPlan(batchID: batch, first: .gcn)
        let began = plan.beginRetake(page)
        #expect(!began)
        #expect(plan.target == .newCase(batchID: batch))
    }

    @Test func changingKindOrCaseDropsTheRetake() {
        var plan = DeskPlan(batchID: batch, caseID: caseID, kind: .gcn)
        plan.beginRetake(page)
        plan.show(.gt)
        #expect(plan.retake == nil)
        plan.show(.gcn)
        plan.beginRetake(page)
        plan.nextCase()
        #expect(plan.retake == nil && plan.caseID == nil)
        plan = DeskPlan(batchID: batch, caseID: caseID, kind: .gcn)
        plan.beginRetake(page)
        plan.cancelRetake()
        #expect(plan.retake == nil && plan.target == .gcn(batchID: batch, caseID: caseID))
    }

    @MainActor @Test func sessionRetakeReplacesInPlaceAndReportsIt() async throws {
        let rig = try await DeskRig()
        let session = rig.session!
        await rig.shot()
        await rig.shot()
        let caseID = try #require(session.plan.caseID)
        let before = try #require(try await rig.cases().first { $0.id == caseID }).gcnPages
        #expect(before.count == 2)
        #expect(session.retake(before[0], number: 1))
        #expect(session.notice?.contains("Chụp lại trang 1") == true)
        await rig.shot()
        let after = try #require(try await rig.cases().first { $0.id == caseID }).gcnPages
        #expect(after.count == 2 && after[0].id == before[0].id && after[1] == before[1])
        #expect(after[0].file != before[0].file, "ảnh mới thay vào đúng chỗ, file cũ không dùng lại")
        #expect(session.notice?.hasPrefix("Đã chụp lại trang 1") == true)
        #expect(session.plan.retake == nil)
        #expect(session.plan.target == .gcn(batchID: rig.batchID, caseID: caseID))
    }
}

@Suite struct AutoShootGateTests {
    private let unit = CropQuad(topLeft: CGPoint(x: 0.1, y: 0.9), topRight: CGPoint(x: 0.9, y: 0.9),
                                bottomRight: CGPoint(x: 0.9, y: 0.1), bottomLeft: CGPoint(x: 0.1, y: 0.1))

    private func shifted(_ dx: CGFloat) -> CropQuad {
        var q = unit
        q.topLeft.x += dx; q.topRight.x += dx; q.bottomRight.x += dx; q.bottomLeft.x += dx
        return q
    }

    /// Số lần cổng bảo chụp trong `frames` khung giống nhau.
    private func fires(_ gate: inout AutoShootGate, _ quad: CropQuad, ready: Bool = true, frames: Int) -> Int {
        var count = 0
        for _ in 0..<frames { if gate.frame(quad, ready: ready) { count += 1 } }
        return count
    }

    @Test func firesOnceAfterHoldFramesThenStaysLocked() {
        var gate = AutoShootGate()
        let fired = fires(&gate, unit, frames: 20)
        #expect(fired == 1 && !gate.armed && gate.capturedQuad == unit)
    }

    /// Khung đầu sau khi đặt lại chỉ làm mốc so sánh, nên sáu khung yên là bảy khung nhìn thấy.
    @Test func holdProgressGrowsAndJitterOnlyCostsOneFrame() {
        var gate = AutoShootGate()
        _ = fires(&gate, unit, frames: 6)
        #expect(gate.stableFrames == 5 && abs(gate.hold - 5.0 / 6.0) < 0.001)
        let jitter = gate.frame(shifted(0.05), ready: true)
        #expect(!jitter && gate.stableFrames == 4, "khung lệch chỉ trừ một")
        let first = gate.frame(shifted(0.05), ready: true)
        let second = gate.frame(shifted(0.05), ready: true)
        #expect(!first && second, "hai khung yên nữa là đủ sáu")
    }

    @Test func notReadyFramesDoNotCount() {
        var gate = AutoShootGate()
        let fired = fires(&gate, unit, ready: false, frames: 20)
        #expect(fired == 0 && gate.stableFrames == 0)
    }

    @Test func rearmsWhenPaperLeavesOrMovesFar() {
        var gate = AutoShootGate()
        _ = fires(&gate, unit, frames: 7)
        #expect(!gate.armed)
        let again = fires(&gate, unit, frames: 10)
        #expect(again == 0, "tờ chưa đổi không chụp lại")
        gate.lost()
        #expect(gate.armed && gate.stableFrames == 0)
        let afterLost = fires(&gate, unit, frames: 7)
        #expect(afterLost == 1)
        let far = fires(&gate, shifted(0.3), frames: 7)
        #expect(far == 1, "dời quá 25% khung là tờ khác")
    }

    /// Đợt chụp từ chối (đang lưu tờ trước): mở lại thì cùng tờ đang yên vẫn tự chụp, không phải xê dịch giấy.
    @Test func refusedShotFiresLaterWithoutMovingThePaper() {
        var gate = AutoShootGate()
        #expect(fires(&gate, unit, frames: 7) == 1)
        gate.rearm()
        #expect(gate.armed && gate.stableFrames == 0)
        let early = fires(&gate, unit, frames: AutoShootGate.holdFrames - 1)
        let later = fires(&gate, unit, frames: 1)
        #expect(early == 0 && later == 1, "đếm lại đủ khung yên rồi mới chụp, không bắn ngay")
    }

    /// Đợt chụp nhận: không mở lại, tờ đang yên không bị chụp hai lần.
    @Test func acceptedShotDoesNotFireTwice() {
        var gate = AutoShootGate()
        let fired = fires(&gate, unit, frames: 40)
        #expect(fired == 1 && !gate.armed)
    }

    @Test func manualCaptureLocksUntilPaperLeaves() {
        var gate = AutoShootGate()
        _ = fires(&gate, unit, frames: 3)
        gate.markCaptured(nil)
        let still = fires(&gate, unit, frames: 10)
        let moved = fires(&gate, shifted(0.3), frames: 10)
        #expect(still == 0 && moved == 0, "không biết tứ giác lúc chụp thì chỉ mở khi giấy rời")
        gate.lost()
        let afterLost = fires(&gate, unit, frames: 7)
        #expect(afterLost == 1)
    }
}

@Suite struct LiveOutlineTests {
    @Test func megapixelsFollowQuadAreaInsideTheZoomRegion() {
        let half = CropQuad(topLeft: CGPoint(x: 0.25, y: 0.75), topRight: CGPoint(x: 0.75, y: 0.75),
                            bottomRight: CGPoint(x: 0.75, y: 0.25), bottomLeft: CGPoint(x: 0.25, y: 0.25))
        let full = DeskZoom.region(width: 1920, height: 1440, zoom: 1)
        #expect(abs(LiveOutline.megapixels(of: half, region: full) - 0.6912) < 0.001)
        let zoomed = DeskZoom.region(width: 1920, height: 1440, zoom: 2)
        #expect(abs(LiveOutline.megapixels(of: half, region: zoomed) - 0.1728) < 0.001)
        let live = LiveOutline(quad: half, verdict: .willCrop, sharpness: 12)
        #expect(!live.isSharp && LiveOutline(quad: half, verdict: .willCrop).isSharp)
    }

    private let unit = CropQuad(topLeft: CGPoint(x: 0, y: 1), topRight: CGPoint(x: 1, y: 1),
                                bottomRight: CGPoint(x: 1, y: 0), bottomLeft: CGPoint(x: 0, y: 0))

    @Test func wholeFrameMapsToDeviceCornersWithTopLeftOrigin() {
        let points = LiveOutline.devicePoints(unit, region: CGRect(x: 0, y: 0, width: 1920, height: 1440),
                                              frame: CGSize(width: 1920, height: 1440))
        #expect(points == [CGPoint(x: 0, y: 0), CGPoint(x: 1, y: 0), CGPoint(x: 1, y: 1), CGPoint(x: 0, y: 1)])
    }

    @Test func zoomedRegionMapsIntoTheCenterOfTheFrame() {
        let region = DeskZoom.region(width: 1920, height: 1440, zoom: 2)
        let points = LiveOutline.devicePoints(unit, region: region, frame: CGSize(width: 1920, height: 1440))
        #expect(points[0] == CGPoint(x: 0.25, y: 0.25) && points[2] == CGPoint(x: 0.75, y: 0.75))
        let middle = CropQuad(topLeft: CGPoint(x: 0.5, y: 0.5), topRight: CGPoint(x: 0.5, y: 0.5),
                              bottomRight: CGPoint(x: 0.5, y: 0.5), bottomLeft: CGPoint(x: 0.5, y: 0.5))
        #expect(LiveOutline.devicePoints(middle, region: region, frame: CGSize(width: 1920, height: 1440))[0] == CGPoint(x: 0.5, y: 0.5))
        #expect(LiveOutline.devicePoints(unit, region: region, frame: .zero).isEmpty)
    }

    @Test func movementIsTheLargestCornerShift() {
        var moved = unit
        moved.bottomRight = CGPoint(x: 1.03, y: 0.04)
        #expect(abs(LiveOutline.movement(from: unit, to: moved) - 0.05) < 0.0001)
        #expect(LiveOutline.movement(from: unit, to: unit) == 0)
    }

    @Test func verdictRerunsOnlyWhenMissingMovedOrStale() {
        var moved = unit
        moved.topLeft = CGPoint(x: 0.02, y: 1)
        #expect(LiveOutline.needsVerdict(previous: nil, current: unit, age: nil))
        #expect(LiveOutline.needsVerdict(previous: unit, current: unit, age: nil))
        #expect(!LiveOutline.needsVerdict(previous: unit, current: unit, age: 1))
        #expect(LiveOutline.needsVerdict(previous: unit, current: unit, age: 4))
        #expect(LiveOutline.needsVerdict(previous: unit, current: moved, age: 1))
        var nudged = unit
        nudged.topLeft = CGPoint(x: 0.01, y: 1)
        #expect(!LiveOutline.needsVerdict(previous: unit, current: nudged, age: 1))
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

    /// Trang ra ngoài mép trái khung: không đủ chắc, cắt theo gợi ý như ấn Cắt (15/11/2026). Mép trái dừng ở mép khung,
    /// không cắt sâu thêm vào phần trang còn thấy; ảnh gốc đủ khung đi kèm.
    @Test func pageRunningOffFrameIsCutAtTheFrameEdge() throws {
        let data = try desk(corners: [CGPoint(x: -300, y: 200), CGPoint(x: 1000, y: 200), CGPoint(x: 1000, y: 1300), CGPoint(x: -300, y: 1300)])
        let payload = try ScanImport.payload(fromImage: data)
        #expect(payload.crop == .cropped)
        #expect(abs(payload.width - 1000) <= 40 && abs(payload.height - 1100) <= 40, "\(payload.width)×\(payload.height)")
        let original = try #require(payload.original.flatMap { ImageTools.decode($0, maxEdge: 8192) })
        #expect(original.width == 1920 && original.height == 1440)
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

@Suite struct LiveOutlineGeometryTests {
    private func near(_ a: CGPoint, _ b: CGPoint, _ tolerance: CGFloat = 0.6) -> Bool { abs(a.x - b.x) <= tolerance && abs(a.y - b.y) <= tolerance }

    /// Khung 4:3 trong lớp 1088×875 (lớp cao hơn khung một chút): góc trên trái của hình nằm ở y lớn vì lớp gốc dưới trái.
    @Test func pointsLandOnTheLetterboxedVideoWithYUp() {
        let frame = CGSize(width: 1920, height: 1440), bounds = CGRect(x: 0, y: 0, width: 1088, height: 875)
        func at(_ x: CGFloat, _ y: CGFloat, flipped: Bool = false) -> CGPoint {
            LiveOutline.layerPoint(CGPoint(x: x, y: y), frame: frame, delivered: 0, shown: 0, bounds: bounds, flipped: flipped)
        }
        #expect(near(at(0, 0), CGPoint(x: 0, y: 845.5)))
        #expect(near(at(1, 1), CGPoint(x: 1088, y: 29.5)))
        #expect(near(at(0.5, 0.5), CGPoint(x: 544, y: 437.5)))
        #expect(near(at(0, 0, flipped: true), CGPoint(x: 0, y: 29.5)))
    }

    /// Preview xoay 90° thuận chiều kim đồng hồ so với luồng: góc trên trái của luồng thành góc trên phải của hình đứng.
    @Test func rotationBetweenStreamAndPreviewIsApplied() {
        let frame = CGSize(width: 1920, height: 1440), bounds = CGRect(x: 0, y: 0, width: 1088, height: 875)
        let topLeft = LiveOutline.layerPoint(.zero, frame: frame, delivered: 0, shown: 90, bounds: bounds, flipped: false)
        #expect(near(topLeft, CGPoint(x: 872.1, y: 875)))
        let same = LiveOutline.layerPoint(CGPoint(x: 0.25, y: 0.75), frame: frame, delivered: 90, shown: 90, bounds: bounds, flipped: false)
        let plain = LiveOutline.layerPoint(CGPoint(x: 0.25, y: 0.75), frame: frame, delivered: 0, shown: 0, bounds: bounds, flipped: false)
        #expect(same != plain, "cùng góc thì không xoay điểm nhưng hình đứng chiếm chỗ khác hình ngang")
        let back = LiveOutline.layerPoint(CGPoint(x: 0.25, y: 0.75), frame: frame, delivered: 180, shown: 180, bounds: bounds, flipped: false)
        #expect(near(back, plain), "cùng góc 180 thì điểm nằm đúng chỗ như 0")
    }

    /// Tứ giác Vision lệch 3 % quanh thẻ được dò lại về đúng mép; mép thật là của chính ảnh giả.
    @Test func fastQuadIsPulledBackToTheCardEdges() {
        let image = FakeDesk.image(cards: [.init()])
        let long = (0.17 * 1920 * 1440 * 1.586).squareRoot(), short = long / 1.586
        let x0 = (470 - short / 2) / 1920, x1 = (470 + short / 2) / 1920, y0 = (720 - long / 2) / 1440, y1 = (720 + long / 2) / 1440
        let truth = CropQuad(topLeft: CGPoint(x: x0, y: y1), topRight: CGPoint(x: x1, y: y1), bottomRight: CGPoint(x: x1, y: y0), bottomLeft: CGPoint(x: x0, y: y0))
        let rough = truth.expanded(by: 0.03)
        let refined = LiveOutline.refined(rough, in: image)
        #expect(LiveOutline.movement(from: refined, to: truth) < LiveOutline.movement(from: rough, to: truth) * 0.5, "\(refined)")
        #expect(LiveOutline.movement(from: refined, to: truth) < 0.006)
    }
}


/// Vùng zoom có tâm dời được và tự canh giấy như Center Stage.
@Suite struct DeskFramingTests {
    @Test func regionAroundACenterStaysInsideTheFrame() {
        let centered = DeskZoom.region(width: 1920, height: 1440, zoom: 2)
        #expect(centered == CGRect(x: 480, y: 360, width: 960, height: 720))
        let shifted = DeskZoom.region(width: 1920, height: 1440, zoom: 2, center: CGPoint(x: 0.3, y: 0.4))
        #expect(shifted == CGRect(x: 96, y: 216, width: 960, height: 720))
        let clamped = DeskZoom.region(width: 1920, height: 1440, zoom: 2, center: CGPoint(x: 0.95, y: 0.05))
        #expect(clamped == CGRect(x: 960, y: 0, width: 960, height: 720))
        #expect(DeskZoom.region(width: 1920, height: 1440, zoom: 1, center: CGPoint(x: 0.1, y: 0.1)) == CGRect(x: 0, y: 0, width: 1920, height: 1440))
    }

    @Test func rotatedPointsRoundTrip() {
        let p = CGPoint(x: 0.2, y: 0.1)
        #expect(DeskZoom.rotated(p, clockwise: 180) == CGPoint(x: 0.8, y: 0.9))
        #expect(DeskZoom.rotated(p, clockwise: 90) == CGPoint(x: 0.9, y: 0.2))
        let back = DeskZoom.rotated(DeskZoom.rotated(p, clockwise: 90), clockwise: -90)
        #expect(abs(back.x - p.x) < 1e-9 && abs(back.y - p.y) < 1e-9)
    }

    @Test func framingCentersAndFillsThePaperThenHoldsStill() {
        var framing = DeskFraming()
        let box = CGRect(x: 0.1, y: 0.2, width: 0.3, height: 0.2)
        // Giấy phải đứng yên vài lần nhận rồi khung mới dời.
        for _ in 0..<(DeskFraming.stableFrames - 1) { #expect(framing.zoom == 1 && framing.follow(box) == false) }
        #expect(!framing.isMoving)
        framing.follow(box)
        #expect(framing.isMoving, "đủ số lần đứng yên thì bắt đầu dời")
        var steps = 0
        while framing.isMoving, steps < 80 {
            framing.follow(box)
            steps += 1
        }
        let goal = DeskFraming.target(for: box)
        #expect(abs(goal.zoom - 7.0 / 3) < 0.01 && abs(goal.center.x - 0.25) < 1e-9 && abs(goal.center.y - 0.3) < 1e-9)
        #expect(DeskFraming.target(for: CGRect(x: 0.45, y: 0.45, width: 0.1, height: 0.1)).zoom == DeskFraming.maxZoom)
        #expect(framing.zoom == goal.zoom && framing.center == goal.center, "tới nơi là đứng đúng đích, không còn đuôi lết")
        // Từ khung đầy lên 2,33 lần là quãng dài nhất: xong trong `maxMove`, tức không quá 4 nhịp nhận 0,125 s
        // (trước 1.0.62 mất hơn 11 nhịp cộng một đuôi chậm dần).
        let limit = Int((DeskFraming.maxMove / DeskFraming.step).rounded(.up))
        #expect(steps >= 2 && steps <= limit, "một lần dời là một nhịp ngắn: \(steps) bước")
        let jitter = framing.follow(box.offsetBy(dx: 0.01, dy: -0.01))
        #expect(!jitter && !framing.isMoving, "giấy nhúc nhích trong vùng thoải mái thì khung đứng yên")
        #expect(framing.isComfortable(box))
    }

    @Test func handPlacingThePaperIsNotChased() {
        var framing = DeskFraming()
        let a = CGRect(x: 0.1, y: 0.2, width: 0.3, height: 0.2), b = CGRect(x: 0.6, y: 0.5, width: 0.3, height: 0.2)
        // Hai vị trí thay nhau: chưa lần nào đứng yên đủ lâu, khung không đổi.
        for i in 0..<12 { #expect(framing.follow(i % 2 == 0 ? a : b) == false) }
        #expect(framing.zoom == 1 && framing.center == CGPoint(x: 0.5, y: 0.5))
    }

    @Test func framingReturnsHomeOnlyAfterPatience() {
        var framing = DeskFraming()
        let box = CGRect(x: 0.3, y: 0.3, width: 0.3, height: 0.2)
        for _ in 0..<60 { framing.follow(box) }
        #expect(framing.zoom > 1 && !framing.isMoving)
        let quiet = Int(DeskFraming.patience / DeskFraming.step) - 1
        for _ in 0..<quiet {
            let moved = framing.follow(nil)
            #expect(!moved && !framing.isMoving)
        }
        for _ in 0..<2 where !framing.isMoving { framing.follow(nil) }
        #expect(framing.isMoving, "hết kiên nhẫn thì bắt đầu về khung đầy")
        for _ in 0..<80 { framing.follow(nil) }
        #expect(framing.zoom == 1 && framing.center == CGPoint(x: 0.5, y: 0.5) && !framing.isMoving)
    }

    @Test func aMoveTakesTheSameShortTimeAtAnyTickRate() {
        // Nhịp vẽ 60 lần mỗi giây hay nhịp nhận 8 lần mỗi giây: cùng tới nơi sau cùng một quãng thời gian, đi một mạch.
        for tick in [1.0 / 60, 0.125] {
            var framing = DeskFraming(zoom: 2, center: CGPoint(x: 0.3, y: 0.5))
            let far = CGRect(x: 0.6, y: 0.35, width: 0.3, height: 0.3) // gần cùng cỡ, dời ngang
            var t: TimeInterval = 10
            for _ in 0..<DeskFraming.stableFrames {
                t += 0.125
                framing.follow(far, at: t)
            }
            #expect(framing.isMoving)
            let start = t
            var last = framing.center.x
            var steadilyForward = true
            while framing.isMoving, t - start < 2 {
                t += tick
                framing.advance(at: t)
                if framing.center.x < last - 1e-12 { steadilyForward = false }
                // Mọi điểm trên đường đi đều là vùng xem hợp lệ: không lộ dải đen.
                let half = 0.5 / framing.zoom
                if framing.center.x - half < -1e-9 || framing.center.x + half > 1 + 1e-9 { steadilyForward = false }
                last = framing.center.x
            }
            #expect(steadilyForward, "nhịp \(tick): đi một mạch về đích trong khung")
            #expect(t - start >= DeskFraming.minMove - 1e-9 && t - start <= DeskFraming.maxMove + tick + 1e-9, "nhịp \(tick): mất \(t - start) giây")
            let goal = DeskFraming.target(for: far)
            #expect(framing.zoom == goal.zoom && framing.center == goal.center)
        }
    }

    @Test func detectorJitterDoesNotRestartAMove() {
        var steady = DeskFraming(), jittery = DeskFraming()
        let box = CGRect(x: 0.1, y: 0.2, width: 0.3, height: 0.2)
        var t: TimeInterval = 5
        for _ in 0..<DeskFraming.stableFrames {
            t += 0.125
            steady.follow(box, at: t)
            jittery.follow(box, at: t)
        }
        #expect(steady.isMoving && jittery.isMoving)
        // Giữa quãng đường, bộ nhận báo hộp lệch vài phần nghìn: đích cũ giữ nguyên, hai khung đi y như nhau.
        var flip = false
        while steady.isMoving || jittery.isMoving {
            t += 1.0 / 60
            flip.toggle()
            steady.advance(at: t)
            if Int(t * 60) % 7 == 0 {
                jittery.follow(box.offsetBy(dx: flip ? 0.004 : -0.004, dy: 0.003), at: t)
            } else {
                jittery.advance(at: t)
            }
            #expect(abs(steady.zoom - jittery.zoom) < 1e-9 && abs(steady.center.x - jittery.center.x) < 1e-9)
            if t > 8 { break }
        }
        #expect(!steady.isMoving && !jittery.isMoving)
    }

    @Test func aNewPlaceMidMoveRetargetsFromWhereTheViewIs() {
        var framing = DeskFraming()
        let first = CGRect(x: 0.05, y: 0.1, width: 0.3, height: 0.2), second = CGRect(x: 0.6, y: 0.6, width: 0.3, height: 0.2)
        var t: TimeInterval = 0
        for _ in 0..<DeskFraming.stableFrames {
            t += 0.125
            framing.follow(first, at: t)
        }
        t += 0.1
        framing.advance(at: t)
        let midway = framing.zoom
        #expect(framing.isMoving && midway > 1)
        // Tờ giấy được đặt lại chỗ khác khi khung đang đi: đổi đích, đi tiếp từ chỗ đang đứng, không nhảy về khung đầy.
        for _ in 0..<DeskFraming.stableFrames {
            t += 0.125
            framing.follow(second, at: t)
        }
        #expect(framing.isMoving)
        for _ in 0..<60 {
            t += 1.0 / 60
            framing.advance(at: t)
        }
        let goal = DeskFraming.target(for: second)
        #expect(!framing.isMoving && framing.zoom == goal.zoom && framing.center == goal.center)
    }

    @Test func paperNearTheEdgeKeepsTheRegionInsideTheFrame() {
        let goal = DeskFraming.target(for: CGRect(x: 0.75, y: 0.0, width: 0.25, height: 0.3))
        let half = 0.5 / goal.zoom
        #expect(goal.center.x + half <= 1 + 1e-9 && goal.center.y - half >= -1e-9)
        #expect(DeskFraming.target(for: .zero).zoom == 1)
    }

    @Test func liveOutlineBoxUsesItsOwnRegion() {
        let quad = CropQuad(topLeft: CGPoint(x: 0.25, y: 0.75), topRight: CGPoint(x: 0.75, y: 0.75),
                            bottomRight: CGPoint(x: 0.75, y: 0.25), bottomLeft: CGPoint(x: 0.25, y: 0.25))
        let live = LiveOutline(quad: quad, verdict: .willCrop, region: CGRect(x: 480, y: 360, width: 960, height: 720))
        let box = live.box(frame: CGSize(width: 1920, height: 1440))
        #expect(box == CGRect(x: 0.375, y: 0.375, width: 0.25, height: 0.25))
        #expect(LiveOutline(quad: quad, verdict: .willCrop).box(frame: CGSize(width: 1920, height: 1440)) == nil)
    }
}

/// Transform của lớp preview được kiểm trên CALayer thật: điểm của hình phải rơi đúng chỗ trên lớp cha, không suy từ tài liệu.
@Suite struct PreviewTransformTests {
    private func layers() -> (parent: CALayer, child: CALayer) {
        let parent = CALayer()
        parent.bounds = CGRect(x: 0, y: 0, width: 1147, height: 860)
        let child = CALayer()
        child.bounds = parent.bounds
        child.position = CGPoint(x: parent.bounds.midX, y: parent.bounds.midY)
        parent.addSublayer(child)
        return (parent, child)
    }

    /// Điểm chuẩn hóa (gốc trên trái) của hình → điểm trên lớp con (gốc dưới trái) → điểm trên lớp cha sau transform.
    private func place(_ p: CGPoint, zoom: CGFloat, center: CGPoint) -> CGPoint {
        let (parent, child) = layers()
        let video = parent.bounds.size
        child.transform = DeskZoom.previewTransform(zoom: zoom, center: center, video: video, flipped: false)
        let local = CGPoint(x: p.x * video.width, y: (1 - p.y) * video.height)
        return child.convert(local, to: parent)
    }

    @Test func centeredZoomKeepsTheMiddleStill() {
        let mid = place(CGPoint(x: 0.5, y: 0.5), zoom: 2.5, center: CGPoint(x: 0.5, y: 0.5))
        #expect(abs(mid.x - 573.5) < 0.5 && abs(mid.y - 430) < 0.5)
    }

    @Test func regionCornersLandOnTheLayerCorners() {
        let zoom: CGFloat = 2.7
        let center = CGPoint(x: 0.185, y: 0.185)
        let half = 0.5 / zoom
        let c = DeskZoom.clampedCenter(center, zoom: zoom)
        let topLeft = place(CGPoint(x: c.x - half, y: c.y - half), zoom: zoom, center: center)
        #expect(abs(topLeft.x - 0) < 1 && abs(topLeft.y - 860) < 1, "góc trên trái vùng xem phải ở góc trên trái lớp: \(topLeft)")
        let bottomRight = place(CGPoint(x: c.x + half, y: c.y + half), zoom: zoom, center: center)
        #expect(abs(bottomRight.x - 1147) < 1 && abs(bottomRight.y - 0) < 1, "\(bottomRight)")
        // Tâm lệch quá mức hợp lệ thì bị kéo vào: hình không bao giờ để lộ dải đen.
        let overshoot = place(CGPoint(x: 0, y: 0), zoom: zoom, center: CGPoint(x: 0.06, y: 0.06))
        #expect(abs(overshoot.x - 0) < 1 && abs(overshoot.y - 860) < 1, "\(overshoot)")
    }

    @Test func paperAtTheBottomRightIsBroughtToTheMiddle() {
        let zoom: CGFloat = 2
        let center = CGPoint(x: 0.75, y: 0.75)
        let mid = place(center, zoom: zoom, center: center)
        #expect(abs(mid.x - 573.5) < 1 && abs(mid.y - 430) < 1, "\(mid)")
    }
}


/// Tự xếp loại giấy: thẻ căn cước vào GT, tờ giấy vào GCN, không bắt chọn tab trước.
@Suite struct DocumentKindGuessTests {
    private let bytes = Data([0xff, 0xd8, 0xff, 0xd9])

    private func page(_ width: Int, _ height: Int, faces: Int = 0, codeLines: Int = 0, gcnPhrases: Int = 0, measured: Bool = true) -> PagePayload {
        var page = PagePayload(jpeg: bytes, width: width, height: height, crop: .cropped)
        if measured {
            page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: faces,
                                                  codeLines: codeLines, gcnPhrases: gcnPhrases)
        }
        return page
    }

    /// Tờ GCN nằm xiên được nắn dài tới tỷ lệ thẻ (đo 80 trang một ngày: 1,43…1,59) vẫn là GCN khi đọc được chữ của GCN.
    @Test func deedPhrasesBeatTheCardAspect() {
        #expect(DocumentKindGuess.guess(page(2135, 1371, gcnPhrases: 1)) == DocumentKindGuess.Guess(kind: .gcn, reason: "chữ trên GCN"))
        #expect(DocumentKindGuess.guess(page(526, 333, gcnPhrases: 2))?.kind == .gcn)
        #expect(DocumentKindGuess.guess(page(526, 333, faces: 1, gcnPhrases: 1))?.kind == .gcn, "chữ của GCN thắng cả mặt người đọc nhầm")
        #expect(DocumentKindGuess.guess(page(2135, 1371)) == DocumentKindGuess.Guess(kind: .gt, reason: "tỷ lệ thẻ"), "không đọc được chữ thì vẫn chỉ còn tỷ lệ")
        var whole = PagePayload(jpeg: bytes, width: 1920, height: 1440, crop: .keptWhole(.noEdges))
        whole.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, gcnPhrases: 1)
        #expect(DocumentKindGuess.guess(whole)?.kind == .gcn, "giữ toàn khung vẫn đọc được chữ")
    }

    @Test func deedPhrasesAreRecognizedWithoutDiacriticsAndNotOnCards() {
        for line in ["GIẤY CHỨNG NHẬN", "QUYỀN SỬ DỤNG ĐẤT", "I. Người sử dụng đất, chủ sở hữu nhà ở và tài sản khác gắn liền với đất",
                     "Nội dung thay đổi và cơ sở pháp lý", "Xác nhận của cơ quan có thẩm quyền", "GIAY CHUNG NHAN", "Thua  dat"] {
            #expect(DocumentKindGuess.isGCNPhrase(line), "\(line)")
        }
        for line in ["CĂN CƯỚC CÔNG DÂN", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Họ và tên: NGUYỄN VĂN A", "CMND số: 121295885",
                     "Nơi thường trú: Thôn Hồ Dầu, Xã Cẩm Lý", "IDVNM2030005987027203000598<<0", "Chứng nhận", ""] {
            #expect(!DocumentKindGuess.isGCNPhrase(line), "\(line)")
        }
    }

    @Test func cardsAreGuessedFromFaceCodeLinesOrAspect() {
        #expect(DocumentKindGuess.guess(page(1400, 1000, faces: 1))?.kind == .gt)
        #expect(DocumentKindGuess.guess(page(1400, 1000, codeLines: 2)) == DocumentKindGuess.Guess(kind: .gt, reason: "dòng mã thẻ"))
        #expect(DocumentKindGuess.guess(page(526, 333)) == DocumentKindGuess.Guess(kind: .gt, reason: "tỷ lệ thẻ"))
        #expect(DocumentKindGuess.guess(page(333, 526, measured: false))?.kind == .gt, "thẻ đặt dọc cũng là thẻ")
    }

    @Test func sheetsAreGuessedFromAspectAndOddShapesAreLeftAlone() {
        #expect(DocumentKindGuess.guess(page(1746, 1309)) == DocumentKindGuess.Guess(kind: .gcn, reason: "tỷ lệ tờ giấy"))
        #expect(DocumentKindGuess.guess(page(1563, 1092))?.kind == .gcn)
        #expect(DocumentKindGuess.guess(page(1000, 1000)) == nil, "vuông: không đoán")
        #expect(DocumentKindGuess.guess(page(2000, 1000)) == nil, "quá dài: không đoán")
        var whole = PagePayload(jpeg: bytes, width: 1920, height: 1440, crop: .keptWhole(.noEdges))
        #expect(DocumentKindGuess.guess(whole) == nil, "ảnh giữ toàn khung không nói gì về tỷ lệ giấy")
        whole.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: 1)
        #expect(DocumentKindGuess.guess(whole)?.kind == .gt, "nhưng ảnh chân dung thì vẫn là thẻ")
    }

    @Test func codeLinesLookLikeMachineReadableZones() {
        #expect(DocumentKindGuess.isCodeLine("IDVNM2030005987027203000598<<0"))
        #expect(DocumentKindGuess.isCodeLine("HOANG<<CONG<THANH<<<<<<<<<<<<<"))
        #expect(!DocumentKindGuess.isCodeLine("Họ và tên: NGUYỄN VĂN A"))
        #expect(!DocumentKindGuess.isCodeLine("ABC<<DEF"), "ngắn quá")
    }
}

@MainActor @Suite struct DeskAutoSortTests {
    private let bytes = Data([0xff, 0xd8, 0xff, 0xd9])

    private func session(_ payloads: [PagePayload], first: DocumentKind = .gcn, autoSort: Bool = true) async throws -> (DeskSession, BatchStore, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("DeskSort-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        var queue = payloads
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: first), capture: { Data([1]) },
                                  process: { _ in queue.removeFirst() },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        session.autoSort = autoSort
        return (session, store, batch.id)
    }

    /// `finish()` đóng phiên, nên giữa các lượt chụp chỉ chờ pha về sẵn sàng như `DeskRig.idle()`.
    private func settle(_ session: DeskSession) async {
        let deadline = ContinuousClock.now + .seconds(10)
        while session.phase == .capturing || session.phase == .saving, ContinuousClock.now < deadline {
            try? await Task.sleep(for: .milliseconds(1))
        }
    }

    private func card(_ faces: Int = 1) -> PagePayload {
        var page = PagePayload(jpeg: bytes, width: 526, height: 333, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: faces)
        return page
    }

    private func sheet() -> PagePayload { PagePayload(jpeg: bytes, width: 1746, height: 1309, crop: .cropped) }

    /// Tờ GCN nằm xiên: nắn phối cảnh ra tỷ lệ thẻ, nhưng đọc được chữ của GCN.
    private func skewedDeed() -> PagePayload {
        var page = PagePayload(jpeg: bytes, width: 2135, height: 1371, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 60, share: 1, isConfident: true, gcnPhrases: 3)
        return page
    }

    /// Lỗi 09/11/2026: GCN mở đôi chụp ở Camera trên bàn bị "Tự xếp vào GT (tỷ lệ thẻ)", hồ sơ thành "Chờ GCN".
    @Test func skewedDeedGoesToGCNEvenOnTheGTTab() async throws {
        let (session, store, batchID) = try await session([skewedDeed()], first: .gt)
        session.shoot(); await settle(session)
        #expect(session.plan.kind == .gcn)
        #expect(session.notice?.contains("Tự xếp vào GCN (chữ trên GCN)") == true, "\(session.notice ?? "")")
        let record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gcnPages.count == 1 && record.gtPages.isEmpty, "mở hồ sơ bằng GCN, không phải chờ GCN")
    }

    @Test func cardShotOnTheGCNTabGoesToGTAndTheTabFollows() async throws {
        let (session, store, batchID) = try await session([card(), card(0), sheet()])
        session.shoot(); await settle(session)
        #expect(session.plan.kind == .gt)
        #expect(session.notice?.contains("Tự xếp vào GT (ảnh chân dung)") == true, "\(session.notice ?? "")")
        var record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gtPages.count == 1 && record.gcnPages.isEmpty, "hồ sơ mở bằng GT, chờ GCN")
        // Mặt sau (tỷ lệ thẻ) vẫn vào GT; rồi tờ giấy chuyển tab sang GCN.
        session.shoot(); await settle(session)
        session.shoot(); await settle(session)
        record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gtPages.count == 2 && record.gcnPages.count == 1)
        #expect(session.plan.kind == .gcn)
        #expect(session.notice?.contains("Tự xếp vào GCN (tỷ lệ tờ giấy)") == true, "\(session.notice ?? "")")
    }

    @Test func cardsGetTheCardFormulaAndSheetsKeepColor3() async throws {
        let (session, store, batchID) = try await session([card().enhanced().page, sheet().enhanced().page])
        session.shoot(); await settle(session)
        session.shoot(); await settle(session)
        let record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gtPages.first?.enhancement == .color5, "thẻ nhựa: bỏ bóng, giữ ảnh chân dung, không san phẳng nền")
        #expect(record.gcnPages.first?.enhancement == .color4)
        #expect(PageEnhancement.standard(for: .gt) == .color5 && PageEnhancement.standard(for: .gcn) == .current)
        var chosen = card()
        chosen = chosen.enhanced().page
        #expect(chosen.suited(to: .gt).enhancement == .color5 && chosen.suited(to: .gcn).enhancement == .color4)
        let white = PagePayload(jpeg: bytes, width: 526, height: 333, crop: .cropped, enhancement: .white1)
        #expect(white.suited(to: .gt).enhancement == .white1, "công thức người dùng chọn riêng giữ nguyên")
    }

    @Test func autoSortOffKeepsTheChosenTab() async throws {
        let (session, store, batchID) = try await session([card()], autoSort: false)
        session.shoot(); await settle(session)
        let record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gcnPages.count == 1 && session.plan.kind == .gcn)
        #expect(session.notice?.contains("Tự xếp") == false)
    }

    @Test func retakeIsNeverResorted() async throws {
        let (session, store, batchID) = try await session([sheet(), card()])
        session.shoot(); await settle(session)
        let first = try #require(try await store.batch(batchID).cases.first?.gcnPages.first)
        #expect(session.retake(first, number: 1))
        session.shoot(); await settle(session)
        let record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gcnPages.count == 1 && record.gtPages.isEmpty, "chụp lại thay đúng trang, không xếp sang GT")
    }
}

@Suite struct ShutterKeyTabTests {
    @Test func tabTogglesTheKindOnlyInTheCameraWindow() {
        #expect(ShutterKey.decide(keyCode: ShutterKey.tabKeyCode, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .toggleKind)
        #expect(ShutterKey.decide(keyCode: ShutterKey.tabKeyCode, isRepeat: true, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .swallow)
        #expect(ShutterKey.decide(keyCode: ShutterKey.tabKeyCode, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: true) == .pass)
        #expect(ShutterKey.decide(keyCode: ShutterKey.tabKeyCode, isRepeat: false, hasModifiers: true, cameraWindowActive: true, isEnteringText: false) == .pass)
        #expect(ShutterKey.decide(keyCode: ShutterKey.spaceKeyCode, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .shoot)
        #expect(ShutterKey.decide(keyCode: ShutterKey.leftArrowKeyCode, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .pass)
        #expect(ShutterKey.decide(keyCode: ShutterKey.leftArrowKeyCode, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false, previewOpen: true) == .previousPage)
        #expect(ShutterKey.decide(keyCode: ShutterKey.rightArrowKeyCode, isRepeat: true, hasModifiers: false, cameraWindowActive: true, isEnteringText: false, previewOpen: true) == .nextPage)
    }
}

