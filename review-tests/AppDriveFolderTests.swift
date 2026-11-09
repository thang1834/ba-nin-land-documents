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
/// PDF dựng thật từ ảnh giả trong SMARTDOC_ROOT. Không xuất thành công nên Finder không nhảy lên.
private struct Boom: Error {}

@MainActor private final class Gate {
    private var waiters: [CheckedContinuation<Void, Never>] = []
    var isWaiting: Bool { !waiters.isEmpty }
    func wait() async { await withCheckedContinuation { waiters.append($0) } }
    func open() {
        waiters.forEach { $0.resume() }
        waiters = []
    }
}

@MainActor private final class Fake {
    var verifyResult: Result<DriveDestination, Error>
    var verified: [String] = []
    var verifyGate: Gate?
    var picks = 0
    var pickResult: Result<DriveDestination, Error>?
    private var waiting: CheckedContinuation<DriveDestination, Error>?
    var uploads: [DriveUploadPlan] = []
    var uploadGate: Gate?
    /// Có đủ file lúc gửi không, và MD5 của chúng.
    var sent: [[String: String]] = []
    var names: [String]?
    var report: UploadReport?
    var uploadError: Error?
    var account: String? = "test@example.com"
    var signIns = 0
    var cleared = 0
    private var signingIn: CheckedContinuation<DriveBackend.SignIn, Error>?
    var isSigningIn: Bool { signingIn != nil }
    var isPicking: Bool { waiting != nil }

    init(_ result: Result<DriveDestination, Error>) { verifyResult = result }

    func finishPick(_ result: Result<DriveDestination, Error>) {
        waiting?.resume(with: result)
        waiting = nil
    }

    func finishSignIn(_ result: Result<DriveBackend.SignIn, Error>) {
        if case .success(let value) = result { account = value.account }
        signingIn?.resume(with: result)
        signingIn = nil
    }

    var backend: DriveBackend {
        DriveBackend(
            isConfigured: { true },
            isSignedIn: { [unowned self] in account != nil },
            account: { [unowned self] in account },
            verify: { [unowned self] folderID, _ in
                verified.append(folderID)
                await verifyGate?.wait()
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
                var hashes: [String: String] = [:]
                for file in plan.files { hashes[file.lastPathComponent] = try DriveUploader.md5(of: file) }
                sent.append(hashes)
                await uploadGate?.wait()
                if let uploadError { throw uploadError }
                var report = report ?? UploadReport()
                if self.report == nil { plan.files.forEach { report.outcomes[$0.lastPathComponent] = .uploaded } }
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

    /// Lô có tên, chưa từng xuất, đang được chọn.
    @MainActor private func validBatch(withGT: Bool = true) async throws -> (AppModel, UUID, UUID) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await settle { !model.batches.isEmpty && !model.isReceiving }
        let batch = try await model.store.createBatch(name: "lo-gia-\(UUID().uuidString.prefix(6))")
        let page = PagePayload(jpeg: try jpeg(), width: 120, height: 160)
        let caseID = try await model.store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        if withGT { _ = try await model.store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: caseID)) }
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        return (model, batch.id, caseID)
    }

    @MainActor private func connect(_ fake: Fake, chosen: String? = "F_CU") -> DriveManager {
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.result = nil
        drive.folderID = chosen ?? ""
        return drive
    }

    /// Một lần bấm tới khi kết thúc.
    @MainActor private func oneClick(_ drive: DriveManager) async throws {
        drive.requestUpload()
        try await settle { drive.result != nil && !drive.isUploading }
    }

    @MainActor private func exportFolder(_ model: AppModel, _ id: UUID) throws -> URL {
        let name = try #require(model.batches.first { $0.id == id }).name
        return model.exportFolder.appendingPathComponent(Naming.sanitizedBatchName(name))
    }

    @MainActor @Test func oneClickSendsWithoutExporting() async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Thư mục cũ")))
        let drive = connect(fake)
        try await oneClick(drive)
        #expect(fake.uploads.count == 1)
        let plan = try #require(fake.uploads.first)
        #expect(plan.destination.id == "F_CU" && plan.batchID == batchID)
        #expect(fake.sent.first?.keys.sorted() == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        #expect(drive.draft == nil, "Không có bước bấm thứ hai")
        #expect(model.prompt == nil && model.alert == nil)

        try await settle { model.batches.first { $0.id == batchID }?.isUploaded == true }
        let batch = try #require(model.batches.first { $0.id == batchID })
        #expect(batch.exportedAt == nil && batch.exportedRevision == nil, "Chỉ tải thì không tính là đã xuất")
        #expect(!FileManager.default.fileExists(atPath: try exportFolder(model, batchID).path), "Không tạo gì ở thư mục xuất")
        #expect(drive.folderName == "Thư mục cũ")
        drive.result = nil
    }

    @MainActor @Test func theSameRevisionSendsTheSameBytesAndAnEditSendsNewOnes() async throws {
        let (model, batchID, caseID) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = connect(fake)
        try await oneClick(drive)
        drive.result = nil
        try await Task.sleep(for: .seconds(1.1))
        try await oneClick(drive)
        drive.result = nil
        #expect(fake.sent.count == 2)
        #expect(fake.sent[0] == fake.sent[1], "Bấm lại phải ra đúng file cũ để Drive báo đã có")

        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        await model.reload()
        try await oneClick(drive)
        #expect(fake.sent[2].keys.sorted() == ["CD 654321-GCN.pdf", "CD 654321-GT.pdf"], "Lô vừa sửa dùng PDF mới")
        #expect(fake.uploads[2].revision > fake.uploads[0].revision)
        drive.result = nil
    }

    /// Không tải vào thư mục mặc định nào: chọn xong đi tiếp, Hủy là dừng.
    @MainActor @Test func withoutAChosenFolderItAsksThenContinues() async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.failure(Boom()))
        let drive = connect(fake, chosen: nil)
        #expect(drive.chosenFolderID == nil)
        drive.requestUpload()
        try await settle { fake.isPicking }
        #expect(fake.verified.isEmpty, "Không được đoán thư mục")
        #expect(drive.draft?.status == .picking)
        #expect(drive.draft?.batchID == batchID)

        fake.finishPick(.success(folder("F_MOI", "Mới")))
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.uploads.first?.destination.id == "F_MOI")
        #expect(drive.chosenFolderID == "F_MOI")
        #expect(model.alert == nil)
        drive.result = nil
    }

    @MainActor @Test(arguments: [true, false])
    func cancellingTheChoiceStops(inBrowser: Bool) async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.failure(Boom()))
        let drive = connect(fake, chosen: nil)
        drive.requestUpload()
        try await settle { fake.isPicking }
        if inBrowser {
            fake.finishPick(.failure(DriveError.pickerCancelled))
            try await settle { drive.draft == nil }
        } else {
            drive.cancelDraft()
            fake.finishPick(.success(folder("F_MUON", "Đến muộn")))
            try await Task.sleep(for: .milliseconds(50))
        }
        #expect(drive.draft == nil)
        #expect(fake.uploads.isEmpty)
        #expect(drive.chosenFolderID == nil)
        #expect(model.alert == nil, "Hủy không phải lỗi")
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
    }

    @MainActor @Test func aLostFolderAsksAgainForTheSameLot() async throws {
        let (model, firstID, _) = try await validBatch()
        let fake = Fake(.failure(DriveError.noWriteAccess))
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { drive.draft != nil && !drive.isUploading }
        #expect(drive.draft?.status == .needsFolder)
        #expect(drive.draft?.message == DriveError.noWriteAccess.localizedDescription)
        #expect(fake.picks == 0, "Không tự mở trình duyệt khi chưa thấy lý do")
        #expect(fake.uploads.isEmpty)

        _ = try await validBatch()
        #expect(model.currentBatch?.id != firstID)
        fake.pickResult = .success(folder("F_MOI", "Mới"))
        drive.chooseFolder()
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.uploads.first?.batchID == firstID, "Vẫn là lô lúc bấm")
        #expect(fake.uploads.first?.destination.id == "F_MOI")
        drive.result = nil
    }

    @MainActor @Test(arguments: [DriveError.accountMismatch("khac@example.com"), .notAFolder, .noWriteAccess, .pickerEmpty])
    func aFailedPickKeepsAskingAndSendsNothing(error: DriveError) async throws {
        _ = try await validBatch()
        let fake = Fake(.failure(Boom()))
        fake.pickResult = .failure(error)
        let drive = connect(fake, chosen: nil)
        drive.requestUpload()
        try await settle { fake.picks == 1 && drive.draft?.status == .needsFolder }
        #expect(drive.draft?.message == error.localizedDescription)
        #expect(fake.uploads.isEmpty)
        #expect(drive.chosenFolderID == nil)
        drive.cancelDraft()
    }

    @MainActor @Test func changingTheFolderSendsNothing() async throws {
        _ = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.pickResult = .success(folder("F_MOI", "Mới"))
        let drive = connect(fake)
        drive.changeFolder()
        try await settle { drive.draft == nil && drive.chosenFolderID == "F_MOI" }
        #expect(fake.uploads.isEmpty)
        #expect(drive.folderName == "Mới")

        fake.pickResult = .failure(DriveError.pickerCancelled)
        drive.changeFolder()
        try await settle { fake.picks == 2 && drive.draft == nil }
        #expect(drive.chosenFolderID == "F_MOI", "Hủy thì giữ thư mục đang dùng")
    }

    @MainActor @Test func realBlockersStopWithTheReason() async throws {
        let (model, batchID, caseID) = try await validBatch()
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: nil, status: .missing)
        await model.reload()
        let before = try await model.store.batch(batchID)
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = connect(fake)
        drive.requestUpload()
        #expect(model.alert?.title.hasPrefix("Chưa tải được lô") == true)
        #expect(model.alert?.message.contains("chưa có tên") == true)
        let target = try #require(model.alert?.exportCase)
        #expect(target.batchID == batchID && target.caseID == caseID)
        #expect(model.selectedCase == nil)
        model.alert = nil
        model.openExportCase(batchID: target.batchID, caseID: target.caseID)
        #expect(model.selectedCase == caseID && model.viewedKind == .gcn)
        #expect(try await model.store.batch(batchID) == before)
        #expect(!drive.isUploading && drive.draft == nil && drive.result == nil)
        #expect(fake.signIns == 0 && fake.picks == 0 && fake.verified.isEmpty && fake.uploads.isEmpty)
    }

    @MainActor @Test func onlyANewUploadClickSendsTheCorrectedBatch() async throws {
        let (model, batchID, first) = try await validBatch()
        let page = PagePayload(jpeg: try jpeg(), width: 120, height: 160)
        let gtFirst = try await model.store.commit(pages: [page, page], to: .newCaseFromGT(batchID: batchID)).caseID
        await model.reload()
        model.selectedCase = first
        model.searchText = "123456"
        defer { model.searchText = ""; model.alert = nil }
        let fake = Fake(.success(folder("F_CU", "Thư mục thử")))
        let drive = connect(fake)
        drive.requestUpload()
        let target = try #require(model.alert?.exportCase)
        #expect(target.caseID == gtFirst)

        // Bìa đã được bổ sung trong khi thông báo cũ vẫn đang mở.
        _ = try await model.store.commit(pages: [page, page], to: .gcn(batchID: batchID, caseID: gtFirst))
        _ = try await model.store.setSerial(batchID: batchID, caseID: gtFirst, serial: Serial("CD 654321"), status: .confirmed)
        await model.reload()
        let fixed = try await model.store.batch(batchID)
        model.alert = nil
        model.openExportCase(batchID: target.batchID, caseID: target.caseID)
        #expect(model.selectedCase == first && model.isSearching)
        #expect(try await model.store.batch(batchID) == fixed)
        #expect(fake.signIns == 0 && fake.picks == 0 && fake.verified.isEmpty && fake.uploads.isEmpty)

        try await oneClick(drive)
        #expect(fake.uploads.count == 1 && fake.uploads.first?.batchID == batchID)
        #expect(fake.uploads.first?.revision == fixed.revision)
    }

    /// Cảnh báo mềm không hỏi gì: vẫn một lần bấm, hiện trong kết quả.
    @MainActor @Test func softWarningsDoNotStopTheClick() async throws {
        let (model, _, _) = try await validBatch(withGT: false)
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = connect(fake)
        drive.requestUpload()
        #expect(model.prompt == nil, "Không hỏi Vẫn tải lên")
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.uploads.count == 1)
        #expect(drive.result?.warnings == ["1 hồ sơ chưa có GT."])
        drive.result = nil
    }

    @MainActor @Test func aDoubleClickRunsOnce() async throws {
        _ = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let gate = Gate()
        fake.verifyGate = gate
        let drive = connect(fake)
        drive.requestUpload()
        drive.requestUpload()
        try await settle { gate.isWaiting }
        drive.requestUpload()
        gate.open()
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.verified.count == 1)
        #expect(fake.uploads.count == 1)
        drive.result = nil
    }

    @MainActor @Test func cancellingWhileCheckingSendsNothing() async throws {
        _ = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let gate = Gate()
        fake.verifyGate = gate
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { gate.isWaiting }
        drive.cancel()
        gate.open()
        try await settle { !drive.isUploading }
        #expect(fake.uploads.isEmpty)
        #expect(drive.result == nil)
    }

    @MainActor @Test func aLotChangedBeforeSendingIsNotSent() async throws {
        let (model, batchID, caseID) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let gate = Gate()
        fake.verifyGate = gate
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { gate.isWaiting }
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        await model.reload()
        gate.open()
        try await settle { !drive.isUploading }
        #expect(fake.uploads.isEmpty)
        #expect(model.alert?.message == DriveUploadProblem.batchChanged.localizedDescription)
        #expect(drive.chosenFolderID == "F_CU")
        model.alert = nil
    }

    @MainActor @Test func aLotChangedWhileSendingIsNotMarkedUploaded() async throws {
        let (model, batchID, caseID) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let gate = Gate()
        fake.uploadGate = gate
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { gate.isWaiting }
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        await model.reload()
        gate.open()
        try await settle { drive.result != nil && !drive.isUploading }
        try await Task.sleep(for: .milliseconds(50))
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
        #expect(model.batches.first { $0.id == batchID }?.uploadedRevision == nil)
        drive.result = nil
    }

    @MainActor @Test func aDriveFailureIsNotMarkedAndRetryKeepsLotAndFolder() async throws {
        let (model, firstID, _) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        var failed = UploadReport()
        failed.outcomes["AB 123456-GCN.pdf"] = .failed("mat mang")
        fake.report = failed
        let drive = connect(fake)
        try await oneClick(drive)
        try await Task.sleep(for: .milliseconds(50))
        #expect(model.batches.first { $0.id == firstID }?.isUploaded == false)

        _ = try await validBatch()
        drive.folderID = "F_CAI_DAT_KHAC"
        fake.report = nil
        fake.verified = []
        drive.retry()
        try await settle { fake.uploads.count == 2 && drive.result != nil && !drive.isUploading }
        #expect(fake.uploads[1].batchID == firstID)
        #expect(fake.verified == ["F_CU"], "Thư mục của lượt lỗi, không phải cài đặt")
        #expect(fake.sent[0] == fake.sent[1], "Thử lại gửi đúng các byte cũ")
        try await settle { model.batches.first { $0.id == firstID }?.isUploaded == true }
        drive.result = nil
    }

    @MainActor @Test func retryRefusesAChangedOrDeletedLot() async throws {
        let (model, batchID, caseID) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        var failed = UploadReport()
        failed.outcomes["AB 123456-GCN.pdf"] = .failed("mat mang")
        fake.report = failed
        let drive = connect(fake)
        try await oneClick(drive)
        let result = try #require(drive.result)
        _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        await model.reload()
        drive.retry()
        #expect(fake.uploads.count == 1)
        #expect(model.alert?.message == DriveUploadProblem.batchChanged.localizedDescription)
        model.alert = nil

        drive.result = result
        let batch = try #require(model.batches.first { $0.id == batchID })
        model.delete(batch: batch)
        try await settle { !model.batches.contains { $0.id == batchID } }
        drive.retry()
        #expect(fake.uploads.count == 1)
        #expect(model.alert?.message == DriveUploadProblem.batchGone.localizedDescription)
        model.alert = nil
    }

    /// Đổi lô trong lúc đăng nhập không được đổi lô sẽ tải.
    @MainActor @Test func signingInKeepsTheLotAndContinues() async throws {
        let (model, firstID, _) = try await validBatch()
        let fake = Fake(.failure(Boom()))
        fake.account = nil
        let drive = connect(fake, chosen: nil)
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        _ = try await validBatch()
        #expect(model.currentBatch?.id != firstID)
        fake.finishSignIn(.success(.init(account: account, folder: folder("F_DANG_NHAP", "Chọn lúc đăng nhập"))))
        try await settle { drive.result != nil && !drive.isUploading }
        #expect(fake.uploads.first?.batchID == firstID)
        #expect(fake.uploads.first?.destination.id == "F_DANG_NHAP")
        #expect(fake.verified.isEmpty)
        drive.result = nil
    }

    @MainActor @Test func aFolderUnusableAtSignInAsksAgain() async throws {
        _ = try await validBatch()
        let fake = Fake(.failure(Boom()))
        fake.account = nil
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        fake.finishSignIn(.success(.init(account: account, pickProblem: DriveError.notAFolder.localizedDescription)))
        try await settle { drive.draft != nil }
        #expect(drive.draft?.status == .needsFolder)
        #expect(drive.draft?.message == DriveError.notAFolder.localizedDescription)
        #expect(fake.verified.isEmpty, "Không tự sang thư mục cũ")
        #expect(fake.uploads.isEmpty)
        drive.cancelDraft()
    }

    @MainActor @Test func aCancelledSignInStopsQuietly() async throws {
        let (model, _, _) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        fake.account = nil
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        fake.finishSignIn(.failure(DriveError.pickerCancelled))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil && !drive.isUploading)
        #expect(model.alert == nil)
        #expect(fake.uploads.isEmpty)
    }

    @MainActor @Test func signingOutCancelsEveryTurn() async throws {
        _ = try await validBatch()
        let fake = Fake(.failure(Boom()))
        let drive = connect(fake, chosen: nil)
        drive.requestUpload()
        try await settle { fake.isPicking }
        drive.signOut()
        #expect(fake.cleared == 1)
        #expect(drive.draft == nil)
        fake.finishPick(.success(folder("F_MUON", "Đến muộn")))
        try await Task.sleep(for: .milliseconds(50))
        #expect(drive.draft == nil && fake.uploads.isEmpty)
        #expect(drive.chosenFolderID == nil)

        drive.requestUpload()
        try await settle { fake.isSigningIn }
        drive.signOut()
        fake.finishSignIn(.success(.init(account: account, folder: folder("F_MUON", "Đến muộn"))))
        try await Task.sleep(for: .milliseconds(50))
        #expect(fake.uploads.isEmpty)
    }

    @MainActor @Test func signingOutStopsARunningUpload() async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let gate = Gate()
        fake.verifyGate = gate
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { gate.isWaiting }
        drive.signOut()
        gate.open()
        try await settle { !drive.isUploading }
        #expect(fake.uploads.isEmpty)
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)
    }

    /// A chọn thư mục rồi đăng xuất, B đăng nhập không chọn thư mục: không được gửi vào thư mục của A.
    @MainActor @Test func anotherAccountNeverUsesTheRememberedFolder() async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.success(folder("F_A", "Của A")))
        let drive = connect(fake, chosen: "F_A")
        drive.signOut()
        fake.account = nil
        drive.requestUpload()
        try await settle { fake.isSigningIn }
        fake.finishSignIn(.success(.init(account: "b@example.com")))
        try await settle { fake.isPicking }
        #expect(fake.verified.isEmpty, "Không được kiểm hay gửi vào thư mục của A")
        #expect(drive.chosenFolderID == nil)
        #expect(drive.draft?.account == "b@example.com")
        drive.cancelDraft()
        fake.finishPick(.failure(CancellationError()))
        #expect(fake.uploads.isEmpty)
        #expect(model.batches.first { $0.id == batchID }?.isUploaded == false)

        // A quay lại vẫn dùng được thư mục của mình.
        fake.account = account
        #expect(drive.chosenFolderID == "F_A")
    }

    /// Người dùng 1.0.14 có thư mục nhưng chưa ghi tài khoản: vẫn dùng tiếp, sau đăng xuất thì không.
    @MainActor @Test func aFolderFromTheOldVersionKeepsWorkingUntilSignOut() async throws {
        _ = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = connect(fake)
        UserDefaults.standard.removeObject(forKey: "driveFolderAccount")
        #expect(drive.chosenFolderID == "F_CU")
        try await oneClick(drive)
        #expect(fake.uploads.first?.destination.id == "F_CU")
        drive.result = nil

        UserDefaults.standard.removeObject(forKey: "driveFolderAccount")
        drive.signOut()
        fake.account = "b@example.com"
        #expect(drive.chosenFolderID == nil)
        fake.account = account
        #expect(drive.chosenFolderID == "F_CU")
    }

    @MainActor @Test func retryAfterAnAccountChangeAsksForAFolder() async throws {
        _ = try await validBatch()
        let fake = Fake(.success(folder("F_A", "Của A")))
        var failed = UploadReport()
        failed.outcomes["AB 123456-GCN.pdf"] = .failed("mat mang")
        fake.report = failed
        let drive = connect(fake, chosen: "F_A")
        try await oneClick(drive)
        fake.account = "b@example.com"
        fake.verified = []
        drive.retry()
        #expect(drive.draft?.status == .needsFolder)
        #expect(drive.draft?.message != nil)
        #expect(fake.verified.isEmpty)
        #expect(fake.uploads.count == 1)
        drive.cancelDraft()
    }

    @MainActor @Test func cachedFilesStayInsideTheLot() async throws {
        let (model, batchID, _) = try await validBatch()
        let fake = Fake(.success(folder("F_CU", "Cũ")))
        let drive = connect(fake)
        try await oneClick(drive)
        drive.result = nil
        let cache = await model.store.driveCacheDir(batchID: batchID)
        #expect(fake.uploads.first?.files.first?.path.hasPrefix(cache.path) == true)
        let leftovers = try FileManager.default.contentsOfDirectory(atPath: cache.path).filter { $0.hasPrefix(".tmp") }
        #expect(leftovers.isEmpty)
    }

    @MainActor @Test func theSheetIsRendered() async throws {
        _ = try await validBatch()
        guard let shots = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        func snapshot(_ name: String, _ drive: DriveManager) async throws {
            let host = NSHostingView(rootView: DriveUploadSheet().environmentObject(drive).background(Color(nsColor: .windowBackgroundColor)))
            // Cỡ tự tính, như sheet thật: khung cố định sẽ tự cắt chữ.
            let size = host.fittingSize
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
        let fake = Fake(.failure(DriveError.noWriteAccess))
        let drive = connect(fake)
        drive.requestUpload()
        try await settle { drive.draft != nil && !drive.isUploading }
        try await snapshot("chon-lai-thu-muc", drive)
        drive.cancelDraft()
    }
}
