import AppKit
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process.
/// A synthetic card on a synthetic desk, through the real photo pipeline. No camera, no real document.
@Suite(.serialized) struct AppCropTests {
    private func deskPhoto(cardTilt: CGFloat = 6) throws -> Data {
        let width = 1920, height = 1440
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                       bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        c.setFillColor(red: 0.3, green: 0.22, blue: 0.16, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let long = (0.17 * Double(width * height) * 1.586).squareRoot(), short = long / 1.586
        c.translateBy(x: 470, y: 720)
        c.rotate(by: cardTilt * .pi / 180)
        c.setFillColor(red: 0.9, green: 0.9, blue: 0.86, alpha: 1)
        c.addPath(CGPath(roundedRect: CGRect(x: -short / 2, y: -long / 2, width: short, height: long), cornerWidth: 26, cornerHeight: 26, transform: nil))
        c.fillPath()
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    @MainActor private func settle(_ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(15)
        while !condition() {
            try #require(ContinuousClock.now < deadline, "Timed out")
            try await Task.sleep(for: .milliseconds(5))
        }
    }

    @MainActor private func prepare() async throws -> AppModel {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        UserDefaults.standard.set(path + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await settle { !model.batches.isEmpty && !model.isReceiving }
        await model.closeDesk()
        model.cancelStep()
        model.alert = nil
        model.deskCamera.autoCrop = true
        model.deskCamera.rotation = 0
        return model
    }

    @MainActor private func shootGT(_ model: AppModel, crop: Bool = true) async throws -> (DeskSession, CaseRecord) {
        let data = try deskPhoto()
        let session = try #require(await model.openDesk(first: .gt, capture: { data }))
        model.deskCamera.autoCrop = crop
        #expect(session.shoot())
        try await settle { session.phase == .ready }
        return (session, try #require(model.deskRecord))
    }

    @MainActor private func target(_ record: CaseRecord, _ session: DeskSession) throws -> CropTarget {
        CropTarget(batchID: session.plan.batchID, caseID: record.id, kind: .gt, page: try #require(record.gtPages.first))
    }

    @MainActor @Test func cropOnCutsCardAndCanGoBackToWholePhoto() async throws {
        let model = try await prepare()
        let (session, record) = try await shootGT(model)
        let page = try #require(record.gtPages.first)
        #expect(session.notice?.contains("Đã cắt theo giấy") == true)
        #expect(page.originalFile != nil)
        #expect(page.width < 800 && page.height < 1100, "Only the card stays")
        #expect(await model.restoreOriginal(try target(record, session)))
        let restored = try #require(model.deskRecord?.gtPages.first)
        #expect(restored.width == 1920 && restored.height == 1440 && restored.originalFile == nil)
        await model.closeDesk()
    }

    @MainActor @Test func cropOffSaysSoAndSavedPageCanBeCutWithoutShootingAgain() async throws {
        let model = try await prepare()
        let (session, record) = try await shootGT(model, crop: false)
        let page = try #require(record.gtPages.first)
        #expect(session.notice?.contains("Cắt theo giấy đang tắt") == true)
        #expect(page.width == 1920 && page.originalFile == nil)
        let cropTarget = try target(record, session)
        let draft = try #require(await model.cropDraft(for: cropTarget))
        let quad = try #require(draft.analysis.quad, "The saved photo holds a clear card")
        #expect(await model.recrop(cropTarget, quad: quad))
        let cut = try #require(model.deskRecord?.gtPages.first)
        #expect(cut.width < 800 && cut.originalFile == page.file)
        #expect(cut.id == page.id)
        #expect(session.savedCount == 1, "No extra photo was taken")
        await model.closeDesk()
    }

    @MainActor @Test func cutOnRotatedPageKeepsRotationAndTheChosenRegion() async throws {
        let model = try await prepare()
        let (session, record) = try await shootGT(model, crop: false)
        let page = try #require(record.gtPages.first)
        _ = try await model.store.rotatePage(batchID: session.plan.batchID, caseID: record.id, kind: .gt, pageID: page.id)
        await model.reload()
        let rotated = try #require(model.deskRecord?.gtPages.first)
        #expect(rotated.rotation == 90)
        let cropTarget = try target(try #require(model.deskRecord), session)
        let draft = try #require(await model.cropDraft(for: cropTarget))
        #expect(draft.image.width == 1440 && draft.image.height == 1920, "The editor shows the page as it is displayed")
        let shown = try #require(draft.analysis.quad)
        #expect(await model.recrop(cropTarget, quad: shown))
        let cut = try #require(model.deskRecord?.gtPages.first)
        #expect(cut.rotation == 90)
        #expect(cut.height > cut.width, "A card standing upright in the source stays upright in the stored pixels")
        await model.closeDesk()
    }

    @MainActor @Test func previewShowsTheCutPage() async throws {
        let model = try await prepare()
        let (session, record) = try await shootGT(model)
        model.selection = .batch(session.plan.batchID)
        let document = try #require(await model.previewDocument(for: record, kind: .gt))
        #expect(document.pageCount == 1)
        let page = try #require(document.page(at: 0))
        let bounds = page.bounds(for: .mediaBox)
        #expect(bounds.height > bounds.width, "A tall card makes a portrait A4 page")
        let tiff = try #require(page.thumbnail(of: CGSize(width: 90, height: 120), for: .mediaBox).tiffRepresentation)
        let picture = try #require(NSBitmapImageRep(data: tiff))
        let center = try #require(picture.colorAt(x: picture.pixelsWide / 2, y: picture.pixelsHigh / 2)?.usingColorSpace(.sRGB))
        #expect(center.redComponent > 0.7, "The cut card fills the page, not the dark desk")
        await model.closeDesk()
    }

    @MainActor @Test func gtCropNeverCreatesAName() async throws {
        let model = try await prepare()
        let (session, record) = try await shootGT(model)
        let cropTarget = try target(record, session)
        _ = await model.restoreOriginal(cropTarget)
        let saved = try #require(model.deskRecord)
        #expect(saved.serial == nil && saved.suggestion == nil && saved.awaitsCover)
        await model.closeDesk()
    }

    @MainActor @Test func cropIsOnAgainWhenCameraReopens() async throws {
        let camera = DeskCameraController(askForAccess: { false })
        camera.autoCrop = false
        await camera.start()
        #expect(camera.autoCrop, "A switch left off earlier must not silently carry over")
        camera.stop()
    }
}
