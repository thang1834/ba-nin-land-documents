import AppKit
import CoreGraphics
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

// Bố cục trên Drive từ 1.0.92: một thư mục gốc chọn một lần (ví dụ "Hồ Sơ Scan"), app tự vào thư mục ngày `d/m` của lô,
// lô quét vào `<thôn>/`, lô đơn vào `<thôn>_DKDD/<mã>/`. DriveBackend giả: không mạng, không Keychain, không trình duyệt.
// Chạy trong harness AppModelReview với SMARTDOC_ROOT=.../CodexDeskApp-..., một bộ một tiến trình. Tên, số đều hư cấu.

@MainActor private final class LayoutFake {
    let root = DriveDestination(id: "F_GOC", name: "Hồ Sơ Scan", account: "test@example.com")
    var account: String? = "test@example.com"
    /// Phiên đã lưu có quyền xem cả Drive. Phiên của bản trước thì không.
    var full = true
    var configured = true
    var uploads: [DriveUploadPlan] = []
    var verified: [String] = []
    var picks = 0
    var signIns = 0
    var cleared = 0
    private var signingIn: CheckedContinuation<DriveBackend.SignIn, Error>?
    var isSigningIn: Bool { signingIn != nil }

    func finishSignIn() {
        account = "test@example.com"
        full = true
        signingIn?.resume(returning: DriveBackend.SignIn(account: "test@example.com"))
        signingIn = nil
    }

    var backend: DriveBackend {
        DriveBackend(
            isConfigured: { [unowned self] in configured },
            isSignedIn: { [unowned self] in account != nil },
            account: { [unowned self] in account },
            verify: { [unowned self] id, _ in
                verified.append(id)
                return root
            },
            pick: { [unowned self] _ in
                picks += 1
                return root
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
                var report = UploadReport()
                for item in plan.tree {
                    report.outcomes[(item.folders + [item.file.lastPathComponent]).joined(separator: "/")] = .uploaded
                }
                return report
            },
            hasFullAccess: { [unowned self] in full })
    }
}

@MainActor @Suite(.serialized) struct AppDriveLayoutTests {
    private static let keys = ["driveRootID", "driveRootName", "driveRootAccount", "driveRootRecents", "driveLotHamlets",
                               "driveLastHamlet", "driveAccess"]

    private func clean() {
        Self.keys.forEach(UserDefaults.standard.removeObject(forKey:))
    }

    private func settle(_ what: String, _ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(10)
        while !condition() {
            try #require(ContinuousClock.now < deadline, "Hết giờ chờ: \(what)")
            try await Task.sleep(for: .milliseconds(5))
        }
    }

    /// Model trên kho tạm, địa bàn hư cấu có hai thôn, Drive giả đã chọn sẵn thư mục gốc.
    private func connect(_ fake: LayoutFake, root: Bool = true) async throws -> (AppModel, DriveManager) {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        clean()
        let drive = DriveManager.shared
        drive.backend = fake.backend
        drive.draft = nil
        drive.result = nil
        if root {
            drive.folderID = fake.root.id
            UserDefaults.standard.set(fake.root.name, forKey: "driveRootName")
        }
        model.notice = nil
        model.alert = nil
        return (model, drive)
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

    /// Lô quét một hồ sơ, đủ GCN và GT, đang chọn.
    private func scanLot(_ model: AppModel, name: String) async throws -> Batch {
        let batch = try await model.store.createBatch(name: name)
        let page = PagePayload(jpeg: try jpeg(), width: 120, height: 160)
        let caseID = try await model.store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await model.store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: caseID))
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        return try #require(model.batches.first { $0.id == batch.id })
    }

    private func finished(_ drive: DriveManager) async throws {
        try await settle("tải xong") { drive.result != nil && !drive.isUploading }
    }

    // MARK: Lô quét

    @Test func aScanLotAsksItsHamletOnceThenGoesStraightIntoDayAndHamlet() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let lot = try await scanLot(model, name: "lo-quet-\(UUID().uuidString.prefix(6))")
        let day = DriveLayout.dayFolderName(for: lot)

        drive.requestUpload()
        let draft = try #require(drive.draft)
        #expect(draft.status == .needsHamlet, "Lô chưa biết thôn: hỏi trước")
        #expect(fake.uploads.isEmpty && fake.signIns == 0 && fake.picks == 0, "Chưa gửi, chưa mở trình duyệt")
        #expect(drive.hamletChoices == ["Đồng Mẫu", "Bãi Mẫu"], "Thôn lấy từ Cài đặt › Địa bàn")

        drive.chooseHamlet("Bãi Mẫu")
        try await finished(drive)
        let plan = try #require(fake.uploads.first)
        #expect(plan.destination.id == "F_GOC")
        #expect(plan.tree.map(\.folders) == [[day, "Bãi Mẫu"], [day, "Bãi Mẫu"]])
        #expect(plan.tree.map(\.file.lastPathComponent).sorted() == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        #expect(model.notice == "Đã tải 2 file lên \(day)/Bãi Mẫu.")
        #expect(drive.hamlet(for: lot) == "Bãi Mẫu" && drive.lastHamlet == "Bãi Mẫu")

        // Bấm lại: không hỏi nữa, không chọn thư mục nữa.
        drive.result = nil
        drive.requestUpload()
        #expect(drive.draft == nil)
        try await finished(drive)
        #expect(fake.uploads.count == 2 && fake.picks == 0)
        #expect(fake.uploads.last?.tree.map(\.folders).first == [day, "Bãi Mẫu"])
        clean()
    }

    @Test func anUnconnectedDriveSaysSoBeforeAskingTheHamlet() async throws {
        let fake = LayoutFake()
        fake.configured = false
        let (model, drive) = try await connect(fake)
        _ = try await scanLot(model, name: "lo-chua-noi-\(UUID().uuidString.prefix(6))")
        drive.requestUpload()
        #expect(model.alert?.title == "Chưa kết nối Google Drive")
        #expect(drive.draft == nil, "Không hỏi thôn khi chưa gửi được")
        #expect(fake.uploads.isEmpty && fake.signIns == 0)
        model.alert = nil
        clean()
    }

    @Test func theHamletSheetPreselectsTheLastHamlet() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let first = try await scanLot(model, name: "lo-a-\(UUID().uuidString.prefix(6))")
        drive.setHamlet("Bãi Mẫu", for: first.id)
        _ = try await scanLot(model, name: "lo-b-\(UUID().uuidString.prefix(6))")
        drive.requestUpload()
        #expect(drive.draft?.status == .needsHamlet)
        #expect(drive.lastHamlet == "Bãi Mẫu")
        drive.cancelDraft()
        #expect(drive.draft == nil && fake.uploads.isEmpty)
        clean()
    }

    @Test func aHamletInTheLotNameIsUsedWithoutAsking() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let lot = try await scanLot(model, name: "12.11.26 bãi mẫu")
        #expect(drive.hamlet(for: lot) == "Bãi Mẫu")
        drive.requestUpload()
        #expect(drive.draft == nil)
        try await finished(drive)
        #expect(fake.uploads.first?.tree.first?.folders == ["12/11", "Bãi Mẫu"], "Thư mục ngày theo tên lô")
        clean()
    }

    @Test func changingTheHamletInTheMenuMovesOnlyThatLot() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let a = try await scanLot(model, name: "lo-a-\(UUID().uuidString.prefix(6))")
        let b = try await scanLot(model, name: "lo-b-\(UUID().uuidString.prefix(6))")
        drive.setHamlet("Đồng Mẫu", for: a.id)
        drive.setHamlet("Bãi Mẫu", for: b.id)
        drive.setHamlet("Bãi Mẫu", for: a.id)
        #expect(drive.hamlet(for: a) == "Bãi Mẫu" && drive.hamlet(for: b) == "Bãi Mẫu")
        drive.setHamlet("Đồng Mẫu", for: b.id)
        #expect(drive.hamlet(for: a) == "Bãi Mẫu" && drive.hamlet(for: b) == "Đồng Mẫu")
        #expect(drive.place(for: b) == "\(DriveLayout.dayFolderName(for: b))/Đồng Mẫu")
        clean()
    }

    // MARK: Lô đơn

    @Test func aFormLotGoesIntoHamletDKDDAndCodeFoldersAndIsMarkedUploaded() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let batch = try await LandFormBed.formBatch(model, name: "11.11.26")
        var other = LandFormBed.filledForm()
        other.hamlet = "Bãi Mẫu"
        other.form.parcel.number = "124"
        _ = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        _ = try await LandFormBed.addCase(model, batch: batch.id, form: other)
        let lot = try #require(model.batches.first { $0.id == batch.id })
        let codes = lot.cases.compactMap { $0.form?.code }.sorted()
        try #require(codes.count == 2)
        #expect(drive.place(for: lot) == "11/11", "Hai thôn: chỉ nói thư mục ngày")

        drive.requestUpload()
        #expect(drive.draft == nil, "Lô đơn không hỏi thôn: mỗi đơn theo thôn của nó")
        try await finished(drive)
        let plan = try #require(fake.uploads.first)
        let folders = Set(plan.tree.map(\.folders))
        #expect(folders.contains(["11/11", "Đồng Mẫu_DKDD", codes.first { $0.hasSuffix("_123") } ?? "?"]))
        #expect(folders.contains(["11/11", "Bãi Mẫu_DKDD", codes.first { $0.hasSuffix("_124") } ?? "?"]))
        #expect(plan.tree.allSatisfy { $0.folders.count == 3 && $0.file.lastPathComponent.hasPrefix($0.folders[2]) })
        try await settle("đánh dấu đã tải") { model.batches.first { $0.id == batch.id }?.isUploaded == true }
        clean()
    }

    @Test func aOneHamletFormLotNamesItsDKDDFolder() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake)
        let batch = try await LandFormBed.formBatch(model, name: "11.11.26")
        _ = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let lot = try #require(model.batches.first { $0.id == batch.id })
        #expect(drive.place(for: lot) == "11/11/Đồng Mẫu_DKDD")
        drive.requestUpload()
        try await finished(drive)
        // Đơn chưa ký, chưa có GT là cảnh báo mềm: bảng kết quả mở thay cho một dòng báo, vẫn nói đúng nơi file nằm.
        #expect(drive.result?.report.folderName == "11/11/Đồng Mẫu_DKDD")
        clean()
    }

    // MARK: Thư mục gốc và quyền

    @Test func withoutARootTheFolderIsAskedOnceAndRemembered() async throws {
        let fake = LayoutFake()
        let (model, drive) = try await connect(fake, root: false)
        let lot = try await scanLot(model, name: "lo-goc-\(UUID().uuidString.prefix(6))")
        drive.setHamlet("Đồng Mẫu", for: lot.id)
        drive.requestUpload()
        try await finished(drive)
        #expect(fake.picks == 1)
        #expect(drive.chosenFolderID == "F_GOC" && drive.folderName == "Hồ Sơ Scan")
        drive.result = nil
        drive.requestUpload()
        try await finished(drive)
        #expect(fake.picks == 1, "Thư mục gốc chọn một lần")
        clean()
    }

    @Test func anOldLimitedSessionSignsInAgainOnceThenSends() async throws {
        let fake = LayoutFake()
        fake.full = false
        UserDefaults.standard.set(DriveAccess.picked.rawValue, forKey: "driveAccess")
        let (model, drive) = try await connect(fake)
        UserDefaults.standard.set(DriveAccess.picked.rawValue, forKey: "driveAccess")
        let lot = try await scanLot(model, name: "lo-quyen-\(UUID().uuidString.prefix(6))")
        drive.setHamlet("Đồng Mẫu", for: lot.id)
        drive.requestUpload()
        try await settle("mở đăng nhập lại") { fake.isSigningIn }
        #expect(fake.cleared == 1, "Bỏ phiên quyền tối thiểu")
        #expect(drive.access == .full)
        #expect(fake.uploads.isEmpty)
        fake.finishSignIn()
        try await finished(drive)
        #expect(fake.signIns == 1 && fake.uploads.count == 1)
        #expect(model.alert == nil)
        clean()
    }

    @Test func aSignInThatStillLacksAccessStopsInsteadOfLooping() async throws {
        let fake = LayoutFake()
        fake.full = false
        let (model, drive) = try await connect(fake)
        let lot = try await scanLot(model, name: "lo-thieu-\(UUID().uuidString.prefix(6))")
        drive.setHamlet("Đồng Mẫu", for: lot.id)
        drive.requestUpload()
        try await settle("mở đăng nhập lại") { fake.isSigningIn }
        fake.finishSignIn()
        fake.full = false
        try await settle("báo thiếu quyền") { model.alert != nil }
        #expect(model.alert?.title == "Chưa có quyền xem Drive")
        #expect(fake.signIns == 1 && fake.uploads.isEmpty)
        model.alert = nil
        clean()
    }

    @Test func aPastedDriveLinkBecomesTheFolderID() {
        #expect(DriveManager.folderID(fromLink: "https://drive.google.com/drive/folders/1cmigwaRk-X_9?usp=sharing") == "1cmigwaRk-X_9")
        #expect(DriveManager.folderID(fromLink: "https://drive.google.com/drive/u/0/folders/ABC123") == "ABC123")
        #expect(DriveManager.folderID(fromLink: "  ABC123 \n") == "ABC123")
    }
}
