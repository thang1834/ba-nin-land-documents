import AppKit
import CoreGraphics
import CoreImage
import CoreText
import Foundation
import Testing
@testable import SmartDocCore

/// Bìa và trang giả dựng bằng mã, số và chữ đều hư cấu.
enum FakeCover {
    static let width = 1654, height = 2339

    struct Text { let value: String; let x: CGFloat; let y: CGFloat; var size: CGFloat = 40; var bold = false }

    static func page(width: Int = width, height: Int = height, background: (CGFloat, CGFloat, CGFloat) = (0.98, 0.9, 0.92),
                     texts: [Text], qr: Bool, upsideDown: Bool = false) -> CGImage {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: background.0, green: background.1, blue: background.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        if upsideDown {
            c.translateBy(x: CGFloat(width), y: CGFloat(height))
            c.rotate(by: .pi)
        }
        if qr, let code = qrImage() {
            c.interpolationQuality = .none
            c.draw(code, in: CGRect(x: CGFloat(width) / 2 - 170, y: CGFloat(height) - 430, width: 340, height: 340))
        }
        for text in texts {
            let font = CTFontCreateWithName((text.bold ? "Helvetica-Bold" : "Helvetica") as CFString, text.size, nil)
            let attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: CGColor(gray: 0.05, alpha: 1)]
            let line = CTLineCreateWithAttributedString(NSAttributedString(string: text.value, attributes: attributes))
            c.textPosition = CGPoint(x: text.x, y: text.y)
            CTLineDraw(line, c)
        }
        return c.makeImage()!
    }

    static func qrImage() -> CGImage? {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        filter.setValue(Data("MAU-GIA-KHONG-CO-THAT".utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let output = filter.outputImage else { return nil }
        return CIContext().createCGImage(output.transformed(by: CGAffineTransform(scaleX: 8, y: 8)), from: output.extent.applying(CGAffineTransform(scaleX: 8, y: 8)))
    }

    static let fields = [
        Text(value: "Thửa đất số: 12, tờ bản đồ số: 34", x: 170, y: 1250),
        Text(value: "Diện tích: 100 m2", x: 170, y: 1180),
        Text(value: "Mục đích sử dụng: đất ở", x: 170, y: 1110),
        Text(value: "Thời hạn sử dụng: lâu dài", x: 170, y: 1040),
    ]
    static let title = Text(value: "GIẤY CHỨNG NHẬN", x: 400, y: 1700, size: 84, bold: true)

    /// Mẫu dọc mới: QR trên, tiêu đề, mục đất, số ở chân trái.
    static func portrait(serial: String = "AB 01234567", qr: Bool = true, upsideDown: Bool = false, extra: [Text] = []) -> CGImage {
        page(texts: [title] + fields + [Text(value: serial, x: 170, y: 170, size: 52, bold: true)] + extra, qr: qr, upsideDown: upsideDown)
    }

    /// Trang nội dung có mã cùng dạng ở chân trái, không có tiêu đề đầu trang.
    static func contentPage(number: String = "CS 12345678") -> CGImage {
        page(texts: [Text(value: "II. THÔNG TIN THỬA ĐẤT", x: 170, y: 2100, bold: true)] + fields + [Text(value: number, x: 170, y: 170, size: 52)], qr: false)
    }

    /// Mẫu cũ khổ ngang, số ở góc dưới phải.
    static func oldCover(serial: String = "AB 123456") -> CGImage {
        page(width: 2339, height: 1654, background: (0.95, 0.88, 0.8),
             texts: [Text(value: "GIẤY CHỨNG NHẬN", x: 1300, y: 1250, size: 60, bold: true),
                     Text(value: "QUYỀN SỬ DỤNG ĐẤT", x: 1300, y: 1170, size: 48),
                     Text(value: serial, x: 1700, y: 170, size: 56, bold: true)], qr: false)
    }
}

@Suite struct PortraitCoverRuleTests {
    private func line(_ text: String, x: CGFloat, y: CGFloat, serial: String? = nil, width: CGFloat = 0.3) -> ReadLine {
        var found: [Serial: Float] = [:]
        if let serial, let value = Serial(serial) { found[value] = 1 }
        return ReadLine(text: text, box: CGRect(x: x, y: y, width: width, height: 0.02), serials: found)
    }

    @Test func eightDigitSerialKeepsLeadingZero() throws {
        let serial = try #require(Serial("ab 01234567"))
        #expect(serial.digits == "01234567" && serial.description == "AB 01234567")
        #expect(Naming.fileName(serial: serial, kind: .gcn) == "AB 01234567-GCN.pdf")
    }

    @Test func titleMustStartTheLineAndSitHigh() {
        #expect(PortraitCover.isTitle(line("GIẤY CHỨNG NHẬN", x: 0.2, y: 0.7)))
        #expect(!PortraitCover.isTitle(line("GIẤY CHỨNG NHẬN", x: 0.2, y: 0.3)))
        #expect(!PortraitCover.isTitle(line("Những thay đổi sau khi cấp giấy chứng nhận", x: 0.1, y: 0.8)))
    }

    @Test func onlyFootLeftExactFormCounts() {
        let lines = [line("AB 01234567", x: 0.1, y: 0.08, serial: "AB 01234567"),
                     line("CD 12345678", x: 0.6, y: 0.08, serial: "CD 12345678"),
                     line("EF 12345678", x: 0.1, y: 0.5, serial: "EF 12345678"),
                     line("GH 123456", x: 0.1, y: 0.1, serial: "GH 123456")]
        #expect(Array(PortraitCover.footSerials(lines).keys) == [Serial("AB 01234567")!])
    }

    @Test func registerNumberIsExcludedInAnyLayout() {
        let sameLine = [line("Số vào sổ: CS 12345678", x: 0.1, y: 0.08, serial: "CS 12345678")]
        let toTheLeft = [line("Số vào sổ cấp GCN:", x: 0.02, y: 0.08, width: 0.1), line("CS 12345678", x: 0.15, y: 0.08, serial: "CS 12345678")]
        let above = [line("Số vào sổ cấp GCN", x: 0.1, y: 0.105), line("CS 12345678", x: 0.1, y: 0.08, serial: "CS 12345678")]
        for lines in [sameLine, toTheLeft, above] { #expect(PortraitCover.footSerials(lines).isEmpty) }
    }

    @Test func evidenceNeedsTitleShapeAndSerial() {
        #expect(PortraitCover.evidence(titleOnTop: true, qrOnTop: true, isPortrait: true, hasFootSerial: true) == .full)
        #expect(PortraitCover.evidence(titleOnTop: true, qrOnTop: false, isPortrait: true, hasFootSerial: true) == .partial)
        #expect(PortraitCover.evidence(titleOnTop: false, qrOnTop: true, isPortrait: true, hasFootSerial: true) == .none)
        #expect(PortraitCover.evidence(titleOnTop: true, qrOnTop: true, isPortrait: false, hasFootSerial: true) == .none)
        #expect(PortraitCover.evidence(titleOnTop: true, qrOnTop: true, isPortrait: true, hasFootSerial: false) == .none)
    }
}

/// Chạy Vision thật trên ảnh giả. Chạy lần lượt: Vision đọc chữ cần một luồng Swift concurrency còn rảnh,
/// nên nhiều test cùng chặn hết các luồng đó sẽ kẹt vĩnh viễn. App đọc seri trên hàng đợi riêng nên không gặp.
@Suite(.serialized) struct PortraitCoverReadingTests {
    @Test func newCoverIsNamedAutomatically() throws {
        let reading = SerialReader().read(image: FakeCover.portrait())
        #expect(reading.isPortraitCover && !reading.isContentPage)
        #expect(reading.status == .auto)
        #expect(reading.serial == Serial("AB 01234567"), "\(reading.candidates)")
    }

    @Test func upsideDownCoverIsNamedToo() throws {
        let reading = SerialReader().read(image: FakeCover.portrait(serial: "CD 00123456", upsideDown: true))
        #expect(reading.isPortraitCover)
        #expect(reading.serial == Serial("CD 00123456"), "\(reading.status) \(reading.candidates)")
    }

    @Test(arguments: [true, false]) func sidewaysCoverGetsEnoughIndependentVotes(_ clockwise: Bool) throws {
        let upright = FakeCover.portrait(serial: "CD 00123456")
        let turned = try #require(ImageTools.rotated(upright, degrees: clockwise ? 90 : 270))
        let reading = SerialReader().read(image: turned)
        #expect(reading.isPortraitCover)
        #expect(reading.status == .auto && reading.serial == Serial("CD 00123456"), "\(reading.status) \(reading.candidates)")
        #expect(reading.variantsRun == SerialReader.variants.count + 2)
    }

    @Test func coverWithoutReadableQROnlySuggests() throws {
        let reading = SerialReader().read(image: FakeCover.portrait(qr: false))
        #expect(reading.status == .suggested)
        #expect(reading.serial == nil && reading.suggestion == Serial("AB 01234567"))
    }

    @Test func contentPageGivesNoName() throws {
        let reading = SerialReader().read(image: FakeCover.contentPage())
        #expect(reading.isContentPage && !reading.isPortraitCover)
        #expect(reading.status == .missing && reading.serial == nil && reading.suggestion == nil)
    }

    @Test func registerNumberOnCoverIsNotTheName() throws {
        let image = FakeCover.portrait(extra: [FakeCover.Text(value: "Số vào sổ cấp GCN: CS 87654321", x: 170, y: 260, size: 36)])
        let reading = SerialReader().read(image: image)
        #expect(reading.serial == Serial("AB 01234567"), "\(reading.status) \(reading.candidates)")
    }

    @Test func twoNumbersAtTheFootAreNotChosenBetween() throws {
        let image = FakeCover.portrait(extra: [FakeCover.Text(value: "EF 76543210", x: 170, y: 260, size: 52, bold: true)])
        let reading = SerialReader().read(image: image)
        #expect(reading.status != .auto && reading.serial == nil)
    }

    @Test func numberElsewhereOnNewCoverIsIgnored() throws {
        let image = FakeCover.portrait(extra: [FakeCover.Text(value: "GH 11223344", x: 170, y: 900, size: 44)])
        let reading = SerialReader().read(image: image)
        #expect(reading.serial == Serial("AB 01234567"), "\(reading.status) \(reading.candidates)")
    }

    @Test func oldLandscapeCoverStillReads() throws {
        let reading = SerialReader().read(image: FakeCover.oldCover())
        #expect(!reading.isPortraitCover)
        #expect(reading.status == .auto && reading.serial == Serial("AB 123456"), "\(reading.status) \(reading.candidates)")
    }

    @Test func oldStyleCoverWithoutFieldsStillReadsAtBottomLeftOfPortrait() throws {
        // Không có dấu hiệu nội dung thì đường đọc cũ vẫn chạy như trước.
        let image = FakeCover.page(texts: [FakeCover.title, FakeCover.Text(value: "AB 123456", x: 1100, y: 170, size: 52, bold: true)], qr: false)
        #expect(SerialReader().read(image: image).serial == Serial("AB 123456"))
    }
}

@Suite struct SavedNameIsKeptTests {
    @Test func readingNeverReplacesAConfirmedName() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("KeepName-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 3, height: 4)], to: .newCase(batchID: batch.id))
        let before = try #require(made.batch.cases.first)
        _ = try await store.setSerial(batchID: batch.id, caseID: made.caseID, serial: Serial("AB 11112222"), status: .confirmed)
        let result = try await store.applyReading(batchID: batch.id, caseID: made.caseID, gcnVersion: before.gcnVersion, serialVersion: before.serialVersion,
                                                  status: .auto, serial: Serial("CD 33334444"), suggestion: nil)
        #expect(result == nil)
        #expect(try await store.batch(batch.id).cases.first?.serial == Serial("AB 11112222"))
    }
}
