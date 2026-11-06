import AppKit
import CoreGraphics
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process.
/// Dùng DriveBackend giả: không mạng, không Keychain, không trình duyệt, không đăng nhập thật.
private struct Boom: Error {}

@MainActor private final class Fake {
    var verifyResult: Result<DriveDestination, Error>
    var verified: [String] = []
    var picks = 0
    /// Có giá trị thì `pick` trả ngay; nil thì chờ `finishPick`.
    var pickResult: Result<DriveDestination, Error>?
    private var waiting: CheckedContinuation<DriveDestination, Error>?
    var uploads: [DriveUploadPlan] = []
    var report = UploadReport()
    var account: String? = "test@example.com"
    var signIns = 0
    var cleared = 0
    private var signingIn: CheckedContinuation<DriveBackend.SignIn, Error>?
    var isSigningIn: Bool { signingIn != nil }

    func finishSignIn(_ result: Result<DriveBackend.SignIn, Error>) {
        if case .success(let value) = result { account = value.account }
        signingIn?.resume(with: result)
        signingIn = nil
    }

    init(_ result: Result<DriveDestination, Error>) { verifyResult = result }

    var isWaiting: Bool { waiting != nil }

    func finishPick(_ result: Result<DriveDestination, Error>) {
        waiting?.resume(with: result)
        waiting = nil
    }

    var backend: DriveBackend {
        DriveBackend(
            isConfigured: { true },
            isSignedIn: { [unowned self] in account != nil },
            account: { [unowned self] in account },
            verify: { [unowned self] folderID, _ in
                verified.append(folderID)
                return try verifyResult.get()
            },
            pick: { [unowned self] _ in
                picks += 1
                if let pickResult { return try pickResult.get() }
                return try await withCheckedThrowingContinuation { waiting = $0 }
            },
            signIn: { [unowned self] in
                signIns += 1
                return try await withCheckedThrowingContinuation { signingIn = $0 }
            },
            clearSession: { [unowned self] in
                cleared += 1
                account = nil
            },
            upload: { [unowned self] plan, _ in
                uploads.append(plan)
                return report
            })
    }
}

@Suite(.serialized) struct AppDriveFolderTests {
    private let account = "test@example.com"
    private func folder(_ id: String, _ name: String) -> DriveDestination { DriveDestination(id: id, name: name, account: account) }

    private func settle(_ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(10)
        while await !condition() {
            try #require(ContinuousClock.now < deadline, "Timed out")
            try await Task.sleep(for: .milliseconds(2))
        }
    }

    private func jpeg() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 120, height: 160, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(gray: 0.7, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 120, height: 160))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Lô đã xuất, có file giả trong thư mục xuất, đang được chọn.
    @MainActor private func exportedBatch() async throws -> (AppModel, UUID, UUID) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await settle { !model.batches.isEmpty && !model.isReceiving }
        let batch = try await model.store.createBatch(name: "lo-gia-\(UUID().uuidString.prefix(6))")
        let page = PagePayload(jpeg: try jpeg(), width: 120, height: 160)
        let caseID = try await model.store.commit(pages: [page], to: .newCase(batchID: batch.id)).caseID
        await model.reload()
        let current = try #require(model.batches.first { $0.id == batch.id })
        _ = try await model.store.markExported(batch.id, revision: current.revision)
        await model.reload()
        let folder = model.exportFolder.appendingPathComponent(Naming.sanitizedBatchName(batch.name))
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data("pdf gia".utf8).write(to: folder.appendingPathComponent("AB 123456-GCN.pdf"))
        model.selection = .batch(batch.id)
        return (model, batch.id, caseID)
    }

    @MainActor private func open(_ fake: Fake, remembered: String = "F_CU") async throws -> DriveManager {
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.result = nil
        drive.folderID = remembered
        drive.requestUpload()
        try await settle { drive.draft?.status != .checking && drive.draft != nil }
        return drive
    }

    @MainActor @Test func nothingIsSentBeforeConfirmingAndThePlanMatchesTheScreen() async throws {
        let (model, batchID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Thư mục cũ")))
        fake.report.outcomes["AB 123456-GCN.pdf"] = .uploaded
        let drive = try await open(fake)
        #expect(fake.verified == ["F_CU"])
        #expect(drive.draft?.destination?.name == "Thư mục cũ")
        #expect(drive.draft?.account == account)
        #expect(drive.draft?.files.map(\.lastPathComponent) == ["AB 123456-GCN.pdf"])
        #expect(fake.uploads.isEmpty, "Mở bước xác nhận không được gửi file")
        let revision = try #require(model.batches.first { $0.id == batchID }).revision

        drive.confirmUpload()
        try await settle { drive.result != nil }
        let plan = try #require(fake.uploads.first)
        #expect(fake.uploads.count == 1)
        #expect(plan.destination.id == "F_CU")
        #expect(plan.batchID == batchID)
        #expect(plan.revision == revision)
        try await settle { model.batches.first { $0.id == batchID }?.isUploaded == true }
        drive.result = nil
    }

    @MainActor @Test func aChosenFolderIsUsedAndRememberedOnlyOnConfirm() async throws {
        let (model, batchID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.pickResult = .success(folder("F_MOI", "Mới"))
        fake.report.outcomes["AB 123456-GCN.pdf"] = .uploaded
        let drive = try await open(fake)
        drive.chooseFolder()
        try await settle { drive.draft?.status == .ready }
        #expect(drive.draft?.destination?.id == "F_MOI")
        #expect(drive.folderID == "F_CU", "Chưa xác nhận thì chưa nhớ")
        #expect(fake.uploads.isEmpty)

        drive.confirmUpload()
        try await settle { drive.result != nil }
        #expect(fake.uploads.first?.destination.id == "F_MOI")
        #expect(drive.folderID == "F_MOI")
        // Đổi cài đặt sau khi xác nhận không ảnh hưởng bản đã chốt.
        #expect(fake.uploads.first?.destination.id != "F_CU")
        try await settle { model.batches.first { $0.id == batchID }?.isUploaded == true }
        drive.result = nil
    }

    @MainActor @Test func cancellingAfterChoosingChangesNothing() async throws {
        let (model, batchID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.pickResult = .success(folder("F_MOI", "Mới"))
        let drive = try await open(fake)
        drive.chooseFolder()
        try await settle { drive.draft?.destination?.id == "F_MOI" }
        drive.cancelDraft()
        #expect(drive.draft == nil)
        #expect(drive.folderID == "F_CU")
        #expect(fake.uploads.isEmpty)
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
    }

    @MainActor @Test(arguments: [DriveError.pickerCancelled, .accountMismatch("khac@example.com"), .notAFolder, .noWriteAccess, .pickerEmpty])
    func aFailedPickKeepsTheCurrentFolder(error: DriveError) async throws {
        _ = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.pickResult = .failure(error)
        let drive = try await open(fake)
        drive.chooseFolder()
        try await settle { fake.picks == 1 && drive.draft?.status == .ready }
        #expect(drive.draft?.destination?.id == "F_CU")
        #expect(drive.draft?.account == account)
        #expect(drive.folderID == "F_CU")
        #expect(fake.uploads.isEmpty)
        if error == .pickerCancelled {
            #expect(drive.draft?.message == nil, "Hủy không phải lỗi")
        } else {
            #expect(drive.draft?.message == error.localizedDescription)
        }
        drive.cancelDraft()
    }

    @MainActor @Test func aFolderThatCannotBeUsedBlocksSending() async throws {
        _ = try await exportedBatch()
        let fake = Fake(.failure(DriveError.noWriteAccess))
        let drive = try await open(fake)
        #expect(drive.draft?.status == .needsFolder)
        #expect(drive.draft?.destination == nil)
        #expect(drive.draft?.message == DriveError.noWriteAccess.localizedDescription)
        drive.confirmUpload()
        #expect(fake.uploads.isEmpty)
        #expect(drive.draft != nil, "Phải ở lại để chọn thư mục")

        fake.pickResult = .success(folder("F_MOI", "Mới"))
        drive.chooseFolder()
        try await settle { drive.draft?.status == .ready }
        #expect(drive.draft?.message == nil)
        drive.cancelDraft()
    }

    @MainActor @Test func pickingCanBeStoppedAndALateResultIsIgnored() async throws {
        _ = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = try await open(fake)
        drive.chooseFolder()
        try await settle { fake.isWaiting }
        #expect(drive.draft?.status == .picking)
        drive.confirmUpload()
        #expect(fake.uploads.isEmpty, "Đang chọn thì không gửi được")

        drive.cancelPick()
        #expect(drive.draft?.status == .ready)
        #expect(drive.draft?.destination?.id == "F_CU")
        fake.finishPick(.success(folder("F_MUON", "Đến muộn")))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft?.destination?.id == "F_CU", "Lượt đã dừng không được đổi đích")

        // Lượt mới không bị kết quả lượt cũ chen vào, và kết quả cũ không ảnh hưởng bản nháp sau.
        drive.chooseFolder()
        try await settle { fake.isWaiting }
        drive.cancelDraft()
        fake.finishPick(.success(folder("F_MUON", "Đến muộn")))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil)
        #expect(drive.folderID == "F_CU")
    }

    @MainActor @Test func aLotChangedWhileOpenIsNotSent() async throws {
        let (model, batchID, caseID) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = try await open(fake)
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("AB 01234567"), status: .confirmed)
        await model.reload()
        drive.confirmUpload()
        #expect(fake.uploads.isEmpty)
        #expect(drive.draft == nil)
        #expect(drive.folderID == "F_CU", "Không gửi thì không nhớ đích")
        #expect(model.alert?.message == DriveUploadProblem.batchChanged.localizedDescription)
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
        model.alert = nil
    }

    @MainActor @Test func changedFilesAreNotSent() async throws {
        let (model, batchID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = try await open(fake)
        let batch = try #require(model.batches.first { $0.id == batchID })
        let folder = model.exportFolder.appendingPathComponent(Naming.sanitizedBatchName(batch.name))
        try Data("them".utf8).write(to: folder.appendingPathComponent("AB 999999-GT.pdf"))
        drive.confirmUpload()
        #expect(fake.uploads.isEmpty)
        #expect(model.alert?.message == DriveUploadProblem.filesChanged.localizedDescription)
        model.alert = nil
    }

    @MainActor @Test func anAccountChangeBeforeConfirmStops() async throws {
        let (model, _, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = try await open(fake)
        fake.account = "nguoi-khac@example.com"
        drive.confirmUpload()
        #expect(fake.uploads.isEmpty)
        #expect(drive.folderID == "F_CU")
        #expect(model.alert != nil)
        model.alert = nil
    }

    @MainActor @Test func anIncompleteUploadIsNotMarkedAsUploaded() async throws {
        let (model, batchID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.report.outcomes["AB 123456-GCN.pdf"] = .conflict
        let drive = try await open(fake)
        drive.confirmUpload()
        try await settle { drive.result != nil && !drive.isUploading }
        try await Task.sleep(for: .milliseconds(50))
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
        drive.result = nil
    }

    /// Đổi lô trong lúc đăng nhập không được đổi lô sẽ tải, và thư mục chọn lúc đó chỉ nằm trong bản nháp.
    @MainActor @Test func signingInKeepsTheLotAndHoldsTheFolderInTheDraft() async throws {
        let (first, firstID, _) = try await exportedBatch()
        let model = first
        let fake = Fake(.failure(Boom()))
        fake.account = nil
        fake.report.outcomes["AB 123456-GCN.pdf"] = .uploaded
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.folderID = "F_CU"
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        #expect(drive.draft == nil)

        let (_, secondID, _) = try await exportedBatch()
        #expect(model.currentBatch?.id == secondID)
        fake.finishSignIn(.success(.init(account: account, folder: folder("F_DANG_NHAP", "Chọn lúc đăng nhập"))))
        try await settle { drive.draft != nil }
        #expect(drive.draft?.batchID == firstID, "Vẫn là lô lúc bấm nút")
        #expect(drive.draft?.status == .ready)
        #expect(drive.draft?.destination?.id == "F_DANG_NHAP")
        #expect(drive.folderID == "F_CU", "Chưa xác nhận thì chưa nhớ")
        #expect(fake.verified.isEmpty)

        drive.confirmUpload()
        try await settle { drive.result != nil }
        #expect(fake.uploads.first?.batchID == firstID)
        #expect(fake.uploads.first?.destination.id == "F_DANG_NHAP")
        #expect(drive.folderID == "F_DANG_NHAP")
        drive.result = nil
    }

    @MainActor @Test func aFolderUnusableAtSignInNeedsChoosingAgain() async throws {
        _ = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.account = nil
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.folderID = "F_CU"
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        fake.finishSignIn(.success(.init(account: account, pickProblem: DriveError.notAFolder.localizedDescription)))
        try await settle { drive.draft != nil }
        #expect(drive.draft?.status == .needsFolder)
        #expect(drive.draft?.destination == nil)
        #expect(drive.draft?.message == DriveError.notAFolder.localizedDescription)
        #expect(fake.verified.isEmpty, "Không tự sang thư mục cũ")
        drive.cancelDraft()
    }

    @MainActor @Test func aCancelledSignInOpensNothing() async throws {
        let (model, _, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.account = nil
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        fake.finishSignIn(.failure(DriveError.pickerCancelled))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil)
        #expect(model.alert == nil, "Hủy không phải lỗi")
        #expect(fake.uploads.isEmpty)
    }

    @MainActor @Test func signingOutCancelsEveryTurn() async throws {
        _ = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = try await open(fake)
        drive.chooseFolder()
        try await settle { fake.isWaiting }
        drive.signOut()
        #expect(fake.cleared == 1)
        #expect(drive.draft == nil)
        fake.finishPick(.success(folder("F_MUON", "Đến muộn")))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil)
        #expect(drive.folderID == "F_CU")

        // Đăng xuất trong lúc đăng nhập: kết quả đến muộn không mở bước xác nhận.
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        drive.signOut()
        fake.finishSignIn(.success(.init(account: account, folder: folder("F_MUON", "Đến muộn"))))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil)
        #expect(fake.uploads.isEmpty)
    }

    @MainActor @Test func aNewPressReplacesAStuckSignIn() async throws {
        let (_, firstID, _) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.account = nil
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        let (_, secondID, _) = try await exportedBatch()
        fake.finishSignIn(.failure(CancellationError()))
        drive.requestUpload()
        try await settle { fake.signIns == 2 && fake.isSigningIn }
        fake.finishSignIn(.success(.init(account: account, folder: folder("F_MOI", "Mới"))))
        try await settle { drive.draft != nil }
        #expect(drive.draft?.batchID == secondID)
        #expect(drive.draft?.batchID != firstID)
        drive.cancelDraft()
    }

    /// Lượt tải lỗi của lô đầu vào thư mục F_CU, sẵn sàng để thử lại.
    @MainActor private func failedUpload() async throws -> (AppModel, DriveManager, Fake, UUID, UUID) {
        let (model, batchID, caseID) = try await exportedBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.report.outcomes["AB 123456-GCN.pdf"] = .failed("mat mang")
        let drive = try await open(fake)
        drive.confirmUpload()
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.uploads.count == 1)
        return (model, drive, fake, batchID, caseID)
    }

    @MainActor @Test func retryKeepsTheLotAndFolderOfThatRun() async throws {
        let (model, drive, fake, firstID, _) = try await failedUpload()
        _ = try await exportedBatch()
        drive.folderID = "F_CAI_DAT_KHAC"
        #expect(model.currentBatch?.id != firstID)
        fake.verified = []
        drive.retry()
        try await settle { drive.draft?.status == .ready }
        #expect(drive.draft?.batchID == firstID)
        #expect(fake.verified == ["F_CU"], "Thư mục được kiểm lại, không đọc từ cài đặt")
        #expect(drive.draft?.destination?.id == "F_CU")
        #expect(fake.uploads.count == 1, "Thử lại cũng phải xác nhận")

        // Vẫn đổi được đích trong bước xác nhận.
        fake.pickResult = .success(folder("F_MOI", "Mới"))
        drive.chooseFolder()
        try await settle { drive.draft?.destination?.id == "F_MOI" }
        drive.confirmUpload()
        try await settle { fake.uploads.count == 2 && !drive.isUploading }
        #expect(fake.uploads.last?.batchID == firstID)
        #expect(fake.uploads.last?.destination.id == "F_MOI")
        drive.result = nil
    }

    @MainActor @Test func retryRefusesAChangedOrDeletedLot() async throws {
        let (model, drive, fake, batchID, caseID) = try await failedUpload()
        let result = try #require(drive.result)
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("AB 01234567"), status: .confirmed)
        await model.reload()
        drive.retry()
        #expect(drive.draft == nil)
        #expect(model.alert?.message == DriveUploadProblem.batchChanged.localizedDescription)
        model.alert = nil

        drive.result = result
        let batch = try #require(model.batches.first { $0.id == batchID })
        model.delete(batch: batch)
        try await settle { !model.batches.contains { $0.id == batchID } }
        drive.retry()
        #expect(drive.draft == nil)
        #expect(model.alert?.message == DriveUploadProblem.batchGone.localizedDescription)
        #expect(fake.uploads.count == 1)
        model.alert = nil
    }

    @MainActor @Test func theSheetIsRendered() async throws {
        _ = try await exportedBatch()
        guard let shots = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        func snapshot(_ name: String, _ drive: DriveManager) async throws {
            let host = NSHostingView(rootView: DriveUploadSheet().environmentObject(drive).background(Color(nsColor: .windowBackgroundColor)))
            // Cỡ tự tính, như sheet thật: khung cố định sẽ tự cắt chữ.
            let size = host.fittingSize
            #expect(size.width == 480 && size.height > 200)
            host.frame = NSRect(origin: .zero, size: size)
            let window = NSWindow(contentRect: NSRect(origin: CGPoint(x: -5000, y: -5000), size: size), styleMask: [.borderless], backing: .buffered, defer: false)
            window.contentView = host
            window.orderBack(nil)
            for _ in 0..<20 { host.layoutSubtreeIfNeeded(); try await Task.sleep(for: .milliseconds(20)) }
            let image = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: image)
            try #require(image.representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: "\(shots)/\(name).png"))
            window.orderOut(nil)
        }
        let ready = try await open(Fake(.success(folder("F_CU", "Hồ sơ giả 2026"))))
        try await snapshot("xac-nhan-san-sang", ready)
        ready.cancelDraft()
        let empty = try await open(Fake(.failure(DriveError.folderNotFound)))
        try await snapshot("xac-nhan-chua-co-thu-muc", empty)
        empty.cancelDraft()
    }
}
