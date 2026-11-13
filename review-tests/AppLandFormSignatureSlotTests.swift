import AppKit
import CoreGraphics
import Foundation
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Ô chữ ký của đơn trên Mac: bấm là iPhone mở "Thêm bản phác thảo" (Continuity), bản vẽ về thì thành chữ ký của đơn; kéo
/// thả, dán ảnh hay PDF chữ ký; ô đã có chữ ký giữ nút × và có menu Ký lại / Chọn file / Dán / Bỏ. Không có iPhone thật:
/// bản phác thảo giả là PDF vector gửi thẳng vào `readSelection(from:)` như AppKit làm khi iPhone bấm Xong.
/// Chạy trong harness AppModelReview với SMARTDOC_ROOT=.../CodexDeskApp-..., mỗi bộ một tiến trình.
@MainActor
@Suite(.serialized)
struct AppLandFormSignatureSlotTests {
    /// Bản phác thảo giả: PDF một trang, nét đen gấp khúc trên nền trắng như khung vẽ của iPhone.
    private static func sketchPDF() -> Data {
        let output = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 390, height: 600)
        let context = CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(box)
        context.setStrokeColor(CGColor(gray: 0, alpha: 1))
        context.setLineWidth(4)
        context.move(to: CGPoint(x: 40, y: 280))
        context.addCurve(to: CGPoint(x: 200, y: 320), control1: CGPoint(x: 90, y: 400), control2: CGPoint(x: 150, y: 200))
        context.addCurve(to: CGPoint(x: 350, y: 300), control1: CGPoint(x: 250, y: 420), control2: CGPoint(x: 300, y: 220))
        context.strokePath()
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    /// Ảnh TIFF một màu, như biểu tượng file Finder đặt kèm khi chép file.
    private static func tiff() -> Data {
        let context = CGContext(data: nil, width: 32, height: 32, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        context.setFillColor(CGColor(gray: 0.5, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 32, height: 32))
        return LandFormBed.encode(context.makeImage()!, as: .tiff)
    }

    private static func pasteboard(_ fill: (NSPasteboard) -> Void) -> NSPasteboard {
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        board.clearContents()
        fill(board)
        return board
    }

    /// Mọi view con (kể cả sâu) thuộc kiểu `T`.
    private static func views<T: NSView>(_ type: T.Type, in root: NSView) -> [T] {
        root.subviews.flatMap { (($0 as? T).map { [$0] } ?? []) + views(type, in: $0) }
    }

    private func hosted(_ model: AppModel, record: CaseRecord, batch: UUID, locked: Bool = false)
        async throws -> (window: NSWindow, target: SignatureTargetView) {
        let window = try await LandFormBed.host(LandFormAttachments(batchID: batch, record: record, locked: locked),
                                                size: NSSize(width: 420, height: 140))
        let content = try #require(window.contentView)
        let target = try #require(Self.views(SignatureTargetView.self, in: content).first)
        return (window, target)
    }

    /// Mục nào của menu "Nhập từ iPhone" khớp cách chụp nào, theo đúng tên macOS đặt (tiếng Anh và tiếng Việt).
    @Test func eachContinuityEntryMatchesExactlyOneCapture() {
        let titles: [String: ContinuityCapture] = [
            "Add Sketch": .sketch, "Thêm bản phác thảo": .sketch,
            "Take Photo": .photo, "Chụp ảnh": .photo,
            "Scan Documents": .scan, "Quét tài liệu": .scan,
        ]
        for (title, expected) in titles {
            let matches = [ContinuityCapture.scan, .photo, .sketch].filter { capture in
                capture.entryWords.contains { title.lowercased().contains($0) }
            }
            #expect(matches == [expected], "\(title) khớp \(matches)")
        }
    }

    @Test func aSketchFromTheIPhoneBecomesTheFormSignature() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "phac-thao")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let record = try LandFormBed.record(model, batch.id, id)
        #expect(record.form?.signature == nil)
        let (window, target) = try await hosted(model, record: record, batch: batch.id)
        defer { window.close() }

        // AppKit chỉ hiện "Thêm bản phác thảo" khi responder nhận được ảnh hay PDF.
        #expect(target.validRequestor(forSendType: nil, returnType: .pdf) as? SignatureTargetView === target)
        #expect(target.validRequestor(forSendType: nil, returnType: .png) as? SignatureTargetView === target)
        #expect(target.validRequestor(forSendType: nil, returnType: .tiff) as? SignatureTargetView === target)
        #expect(target.validRequestor(forSendType: nil, returnType: .string) as? SignatureTargetView == nil)
        #expect(target.validRequestor(forSendType: .png, returnType: .png) as? SignatureTargetView == nil)

        // iPhone bấm Xong: AppKit đưa bản vẽ vào responder.
        let sketch = Self.pasteboard { $0.setData(Self.sketchPDF(), forType: .pdf) }
        let taken = target.readSelection(from: sketch)
        #expect(taken)
        try await LandFormBed.wait("chữ ký vào đơn") { (try? LandFormBed.record(model, batch.id, id))?.form?.signature != nil }
        let stored = try await LandFormBed.stored(model, batch.id, id)
        let found = await model.store.signatureURL(batchID: batch.id, record: stored)
        let url = try #require(found)
        let png = try Data(contentsOf: url)
        #expect(png.starts(with: [0x89, 0x50, 0x4E, 0x47]), "chữ ký lưu là PNG đã chuẩn hóa")

        // Pasteboard không có ảnh: không nhận, không đổi chữ ký.
        let text = Self.pasteboard { $0.setString("không phải ảnh", forType: .string) }
        let refused = target.readSelection(from: text)
        #expect(!refused)
    }

    @Test func aDroppedFileWinsOverItsFinderIconAndPDFWinsOverPixels() throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let file = URL(fileURLWithPath: root).appendingPathComponent("chu-ky-\(UUID().uuidString).png")
        let signature = LandFormBed.signature()
        try signature.write(to: file)
        defer { try? FileManager.default.removeItem(at: file) }

        let finder = Self.pasteboard { board in
            board.writeObjects([file as NSURL])
            board.addTypes([.tiff], owner: nil)
            board.setData(Self.tiff(), forType: .tiff)
        }
        #expect(SignaturePasteboard.canRead(finder))
        #expect(SignaturePasteboard.data(from: finder) == signature, "file chép từ Finder, không phải biểu tượng của nó")

        let both = Self.pasteboard { board in
            board.declareTypes([.png, .pdf], owner: nil)
            board.setData(signature, forType: .png)
            board.setData(Self.sketchPDF(), forType: .pdf)
        }
        let vector = both.data(forType: .pdf)
        #expect(vector != nil)
        #expect(SignaturePasteboard.data(from: both) == vector, "bản vector đứng trước bản điểm ảnh")

        let pixels = Self.pasteboard { $0.setData(Self.tiff(), forType: .tiff) }
        #expect(SignaturePasteboard.data(from: pixels) == pixels.data(forType: .tiff))

        let text = Self.pasteboard { $0.setString("chữ", forType: .string) }
        #expect(!SignaturePasteboard.canRead(text))
        #expect(SignaturePasteboard.data(from: text) == nil)
    }

    @Test func emptyAndFilledSlotsOfferTheRightWays() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "o-chu-ky")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())

        // Ô trống: bấm vào giữa ô là vùng ký; menu không có Bỏ.
        let empty = try await hosted(model, record: try LandFormBed.record(model, batch.id, id), batch: batch.id)
        #expect(!empty.target.filled && empty.target.isEnabled)
        #expect(empty.target.actions().items.map(\.title) == ["Ký trên iPhone", "Chọn file ảnh…", "Dán ảnh chữ ký"])
        #expect(empty.target.toolTip?.contains("ký trên iPhone") == true)
        let middle = NSPoint(x: empty.target.bounds.midX, y: empty.target.bounds.midY)
        let hitEmpty = empty.window.contentView?.hitTest(empty.target.convert(middle, to: empty.window.contentView?.superview))
        #expect(hitEmpty === empty.target, "bấm giữa ô trống rơi vào vùng ký: \(String(describing: hitEmpty))")
        empty.window.close()

        // Ô đã có chữ ký: menu thêm Bỏ chữ ký; nút × ở góc trên phải vẫn nhận bấm, vùng ký không che nó.
        let ink = try SignatureInk.normalized(LandFormBed.signature())
        let updated = try await model.store.setSignature(batchID: batch.id, caseID: id, png: ink)
        model.replace(updated)
        let filled = try await hosted(model, record: try LandFormBed.record(model, batch.id, id), batch: batch.id)
        defer { filled.window.close() }
        #expect(filled.target.filled)
        let titles = filled.target.actions().items.map(\.title)
        #expect(titles == ["Ký lại trên iPhone", "Chọn file ảnh…", "Dán ảnh chữ ký", "", "Xoay chữ ký 90°", "Bỏ chữ ký"])
        let host = try #require(filled.window.contentView)
        let center = filled.target.convert(NSPoint(x: filled.target.bounds.midX, y: filled.target.bounds.midY), to: host.superview)
        #expect(host.hitTest(center) === filled.target)
        let corner = filled.target.convert(NSPoint(x: filled.target.bounds.maxX - 8, y: 8), to: host.superview)
        let hitCorner = host.hitTest(corner)
        #expect(hitCorner !== filled.target, "góc có nút × không bị vùng ký che: \(String(describing: hitCorner))")
    }

    @Test func aLockedFormTakesNoSignature() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "khoa")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let (window, target) = try await hosted(model, record: try LandFormBed.record(model, batch.id, id), batch: batch.id,
                                                locked: true)
        defer { window.close() }
        #expect(!target.isEnabled)
        let click = try #require(NSEvent.mouseEvent(with: .rightMouseDown, location: .zero, modifierFlags: [], timestamp: 0,
                                                    windowNumber: window.windowNumber, context: nil, eventNumber: 0,
                                                    clickCount: 1, pressure: 1))
        #expect(target.menu(for: click) == nil)
        #expect(!target.isAccessibilityEnabled())
    }
    // MARK: Cầm máy ngang hay dọc

    // Nét PencilKit của bản phác thảo không dựng được trong tiến trình test: PencilKit lưu trạng thái vào UserDefaults của
    // app và sập (CFEqual với NULL) khi tiến trình không có mã gói. Phần quay theo nét (`SignaturePasteboard.upright`) đã
    // thử bằng một bản chạy có nhúng Info.plist, cả bốn hướng cầm máy; hướng viết đoán ra đã có test ở lõi
    // (`SignatureOrientationTests`).

    private static func size(_ png: Data) throws -> CGSize {
        let image = try #require(NSBitmapImageRep(data: png))
        return CGSize(width: image.pixelsWide, height: image.pixelsHigh)
    }

    @Test func unreadableStrokesFallBackToThePictureThatCameWithThem() throws {
        let picture = LandFormBed.signature()
        let broken = Self.pasteboard { board in
            board.declareTypes([SignaturePasteboard.drawing, .png], owner: nil)
            board.setData(Data("không phải nét".utf8), forType: SignaturePasteboard.drawing)
            board.setData(picture, forType: .png)
        }
        #expect(SignaturePasteboard.data(from: broken) == picture)
        #expect(SignaturePasteboard.upright(drawing: Data()) == nil)
    }

    @Test func rotateTurnsTheStoredSignatureAQuarterClockwise() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "xoay")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let ink = try SignatureInk.normalized(LandFormBed.signature())
        model.replace(try await model.store.setSignature(batchID: batch.id, caseID: id, png: ink))
        let before = try Self.size(ink)
        await LandFormLink.shared.rotateSignature(.init(batchID: batch.id, caseID: id))
        let stored = try await LandFormBed.stored(model, batch.id, id)
        let found = await model.store.signatureURL(batchID: batch.id, record: stored)
        let after = try Self.size(try Data(contentsOf: try #require(found)))
        #expect(after.width == before.height && after.height == before.width, "\(before) → \(after)")
        #expect(try LandFormBed.record(model, batch.id, id).form?.signature == stored.form?.signature)
    }
}
