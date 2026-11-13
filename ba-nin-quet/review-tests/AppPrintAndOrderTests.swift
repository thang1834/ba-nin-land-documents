import AppKit
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. PDF giả, không camera, không mở
/// hộp in hay hộp lưu (chỉ gọi phần dựng bản in).
///
/// In: mặc định đúng loại giấy đang xem, thẻ cỡ thật hai mặt một tờ, nhiều hồ sơ in liền một lượt, trang hỏng chỉ đúng
/// trang. Sắp xếp: Lên trước / Xuống sau ở cửa sổ chính đổi đúng thứ tự trong lô và phần xem đi theo trang vừa dời.
final class PrintHiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor var printStartupFinished = false

/// Một trang PDF phủ kín bởi một màu xám, cỡ `size` point.
func printFixturePage(gray: CGFloat, size: CGSize) -> Data {
    let out = NSMutableData()
    var box = CGRect(origin: .zero, size: size)
    let c = CGContext(consumer: CGDataConsumer(data: out)!, mediaBox: &box, nil)!
    c.beginPDFPage(nil)
    let w = Int(size.width * 2), h = Int(size.height * 2)
    let bitmap = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    bitmap.setFillColor(gray: gray, alpha: 1)
    bitmap.fill(CGRect(x: 0, y: 0, width: w, height: h))
    let jpeg = NSMutableData()
    let d = CGImageDestinationCreateWithData(jpeg, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(d, bitmap.makeImage()!, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
    CGImageDestinationFinalize(d)
    let image = CGImage(jpegDataProviderSource: CGDataProvider(data: jpeg)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)!
    c.draw(image, in: box)
    c.endPDFPage()
    c.closePDF()
    return out as Data
}

let printCardSize = CGSize(width: 428, height: 270)
let printSheetSize = CGSize(width: 595, height: 842)

/// Độ sáng trung bình (0–1) của vùng `rect` (toạ độ PDF) trên trang.
func printBrightness(of page: CGPDFPage, in rect: CGRect) -> Double {
    let box = page.getBoxRect(.mediaBox)
    let width = Int(box.width.rounded()), height = Int(box.height.rounded())
    let gray = CGColorSpaceCreateDeviceGray()
    let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width, space: gray,
                        bitmapInfo: CGImageAlphaInfo.none.rawValue)!
    ctx.setFillColor(gray: 1, alpha: 1)
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
    ctx.drawPDFPage(page)
    let data = ctx.data!.assumingMemoryBound(to: UInt8.self)
    let inner = rect.insetBy(dx: 3, dy: 3)
    var sum = 0.0, count = 0.0
    for y in Int(inner.minY)..<Int(inner.maxY) {
        for x in Int(inner.minX)..<Int(inner.maxX) { sum += Double(data[(height - 1 - y) * width + x]); count += 1 }
    }
    return sum / max(count, 1) / 255
}

@Suite(.serialized) struct AppPrintAndOrderTests {
    @MainActor func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/Export"
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let model = AppModel.shared
        if !printStartupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            printStartupFinished = true
        }
        return model
    }

    struct Fixture {
        let batch: UUID
        let first: UUID
        let second: UUID
    }

    /// Hai hồ sơ đã có tên. Hồ sơ đầu: GCN một trang, GT là hai mặt thẻ (mặt sau tối 0,1 chụp trước, mặt trước 0,6 sau).
    /// Hồ sơ sau: GCN hai trang, GT một mặt thẻ.
    @MainActor func fixture(_ model: AppModel, name: String) async throws -> Fixture {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let cover = try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.5, size: printSheetSize))
        let first = try await store.commit(pages: cover, to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: first, serial: Serial("AB 00000011"), status: .confirmed)
        let back = try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.1, size: printCardSize))
        let front = try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.6, size: printCardSize))
        _ = try await store.commit(pages: back, to: .gt(batchID: batch.id, caseID: first))
        _ = try await store.commit(pages: front, to: .gt(batchID: batch.id, caseID: first))
        let pages = try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.5, size: printSheetSize)) + ScanImport.payloads(fromPDF: printFixturePage(gray: 0.5, size: printSheetSize))
        let second = try await store.commit(pages: pages, to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: second, serial: Serial("AB 00000012"), status: .confirmed)
        _ = try await store.commit(pages: try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.3, size: printCardSize)), to: .gt(batchID: batch.id, caseID: second))
        await model.reload()
        model.selection = .batch(batch.id)
        return Fixture(batch: batch.id, first: first, second: second)
    }

    @MainActor func record(_ model: AppModel, _ batch: UUID, _ id: UUID) throws -> CaseRecord {
        try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
    }

    @MainActor func compose(_ model: AppModel, scope: PrintScope) async throws -> (pdf: CGPDFDocument, title: String) {
        let prepared = try #require(await PrintCenter.shared.compose(model.printItems, scope: scope, model: model))
        return (try #require(CGPDFDocument(CGDataProvider(data: prepared.data as CFData)!)), prepared.title)
    }

    // MARK: In

    @MainActor @Test func printFollowsTheViewedDocumentAndPutsBothCardSidesOnOneSheet() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "in-mot-ho-so")
        model.selectedCase = data.first
        model.viewedKind = .gt
        #expect(model.defaultPrintScope == .only(.gt))
        let gt = try await compose(model, scope: model.defaultPrintScope)
        #expect(gt.title == "AB 00000011 GT")
        #expect(gt.pdf.numberOfPages == 1, "Hai mặt thẻ chung một tờ")
        let sheet = try #require(gt.pdf.page(at: 1))
        #expect(sheet.getBoxRect(.mediaBox).size == PrintLayout.a4)
        let slots = PrintLayout.sheets(for: [printCardSize, printCardSize], kind: .gt)[0].placements.map(\.frame)
        #expect(abs(slots[0].width - PrintLayout.card.width) < 0.01, "Thẻ in đúng cỡ thật")
        // Theo đúng thứ tự trang: trang 1 (tối) ở trên.
        #expect(printBrightness(of: sheet, in: slots[0]) < 0.2)
        #expect(printBrightness(of: sheet, in: slots[1]) > 0.5)

        model.viewedKind = .gcn
        #expect(model.defaultPrintScope == .only(.gcn))
        #expect(try await compose(model, scope: model.defaultPrintScope).pdf.numberOfPages == 1)
        let whole = try await compose(model, scope: .whole)
        #expect(whole.pdf.numberOfPages == 2, "Cả hồ sơ: một tờ GCN rồi một tờ GT")
        #expect(whole.title == "AB 00000011")
        model.selection = nil
    }

    @MainActor @Test func severalSelectedCasesPrintInOneGo() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "in-nhieu-ho-so")
        model.multipleRows = [.record(batch: data.batch, caseID: data.first), .record(batch: data.batch, caseID: data.second)]
        #expect(model.defaultPrintScope == .whole)
        // Như danh sách: hồ sơ mới hơn ở trên, in trước.
        #expect(model.printItems.map(\.record.id) == [data.second, data.first])
        let whole = try await compose(model, scope: .whole)
        // GCN 2 + GT 1 tờ, rồi GCN 1 + GT 1 tờ.
        #expect(whole.pdf.numberOfPages == 5)
        #expect(whole.title == "2 hồ sơ")
        let cards = try await compose(model, scope: .only(.gt))
        #expect(cards.pdf.numberOfPages == 2, "Mặt thẻ của hai người không ghép chung tờ")
        #expect(cards.title == "2 hồ sơ GT")
        model.selection = nil
    }

    /// Đang tìm (vùng chọn là dòng file) mà vẫn đang xem một hồ sơ: ⌘P in hồ sơ ấy như nút in ở đầu trang.
    @MainActor @Test func printWorksWhileSearching() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "in-khi-tim")
        model.selectedCase = data.first
        model.viewedKind = .gt
        model.searchText = "AB 00000011"
        #expect(model.isSearching)
        #expect(model.printItems.map(\.record.id) == [data.first])
        #expect(model.defaultPrintScope == .only(.gt))
        model.searchText = ""
        model.selection = nil
    }

    /// Chọn lẫn một hồ sơ đang làm với dòng khác: in cả hồ sơ, không theo tab GCN của lần xem trước.
    @MainActor @Test func mixedSelectionPrintsTheWholeCase() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "in-chon-lan")
        model.multipleRows = [.record(batch: data.batch, caseID: data.first), .report(source: .batch(data.batch), rowID: "khac")]
        #expect(model.printItems.map(\.record.id) == [data.first])
        #expect(model.defaultPrintScope == .whole)
        model.selection = nil
    }

    @MainActor @Test func anUnreadablePageIsNamedAndNothingIsPrinted() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "in-trang-hong")
        let broken = try #require(try record(model, data.batch, data.first).gtPages.last)
        try Data("không phải PDF".utf8).write(to: await model.store.pageURL(batchID: data.batch, page: broken))
        model.selectedCase = data.first
        model.alert = nil
        let prepared = await PrintCenter.shared.compose(model.printItems, scope: .whole, model: model)
        #expect(prepared == nil)
        let alert = try #require(model.alert)
        #expect(alert.exportCase?.caseID == data.first)
        #expect(alert.exportPage?.kind == .gt && alert.exportPage?.number == 2 && alert.exportPage?.page.id == broken.id)
        model.alert = nil
        model.selection = nil
    }

    // MARK: Sắp xếp trang ở cửa sổ chính

    @MainActor func openWindow(_ model: AppModel, width: CGFloat = 1280, height: CGFloat = 780) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: width, height: height)
        let window = PrintHiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                  backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        return window
    }

    @MainActor func pump(_ window: NSWindow, ticks: Int = 20) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    @MainActor func shown(_ window: NSWindow) -> (index: Int, brightness: Double)? {
        guard let content = window.contentView,
              let view = subviews(of: content).compactMap({ $0 as? PDFView }).first,
              let page = view.currentPage, let index = view.document?.index(for: page), let cg = page.pageRef else { return nil }
        // Bản xem đặt thẻ lên tờ A4 có lề trắng: chỉ đo phần giữa, nằm trọn trong ảnh thẻ.
        let box = cg.getBoxRect(.mediaBox)
        return (index, printBrightness(of: cg, in: box.insetBy(dx: box.width * 0.3, dy: box.height * 0.3)))
    }

    @MainActor func control(named label: String, in window: NSWindow) throws -> AnyObject? {
        var out: AnyObject?
        func walk(_ node: AnyObject, _ depth: Int) {
            guard out == nil, depth < 40 else { return }
            if let screen = node.accessibilityFrame?() as NSRect?, !screen.isEmpty {
                // Chữ tĩnh nằm ở value, nút ở label.
                for attribute in ["accessibilityLabel", "accessibilityTitle", "accessibilityValue"] {
                    let selector = NSSelectorFromString(attribute)
                    guard node.responds(to: selector), let value = node.perform(selector)?.takeUnretainedValue() else { continue }
                    if (value as? NSAttributedString)?.string == label || value as? String == label {
                        out = node
                        return
                    }
                }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        for view in subviews(of: content) where String(describing: Swift.type(of: view)).contains("HostingView") { walk(view, 0) }
        return out
    }

    @MainActor func dumpLabels(_ window: NSWindow) {
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            var parts: [String] = []
            for attribute in ["accessibilityRole", "accessibilityLabel", "accessibilityTitle", "accessibilityHelp"] {
                let selector = NSSelectorFromString(attribute)
                if node.responds(to: selector), let value = node.perform(selector)?.takeUnretainedValue() {
                    parts.append("\(attribute)=\((value as? NSAttributedString)?.string ?? String(describing: value))")
                }
            }
            if parts.contains(where: { $0.contains("In ") || $0.contains("printer") || $0.contains("Thêm") }) { print("AX", depth, parts.joined(separator: " | ")) }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        guard let content = window.contentView else { return }
        for view in subviews(of: content) where String(describing: Swift.type(of: view)).contains("HostingView") { walk(view, 0) }
    }

    @MainActor func isEnabled(_ node: AnyObject?) -> Bool? {
        (node as? NSAccessibilityProtocol)?.isAccessibilityEnabled()
    }

    /// Đợi trang `index` đang hiện có độ sáng gần `gray`.
    @MainActor func awaitShown(_ window: NSWindow, index: Int, gray: Double) async throws {
        for _ in 0..<300 {
            if let now = shown(window), now.index == index, abs(now.brightness - gray) < 0.08 { break }
            try await pump(window, ticks: 1)
        }
        try await pump(window, ticks: 5)
        let now = try #require(shown(window))
        #expect(now.index == index)
        #expect(abs(now.brightness - gray) < 0.08)
    }

    @MainActor @Test func backSideCapturedFirstIsMovedBehindTheFrontAndTheViewFollows() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "sap-xep-mat")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        model.selectedCase = data.first
        model.viewedKind = .gt
        try await awaitShown(window, index: 0, gray: 0.1)

        let earlier = try control(named: "Lên trước", in: window)
        let later = try #require(try control(named: "Xuống sau", in: window))
        #expect(isEnabled(earlier) == false, "Trang 1 không lên trước được nữa")
        #expect(isEnabled(later) == true)
        // Nút in ở đầu trang theo loại giấy đang xem.
        let printButton = try control(named: "In GT", in: window)
        if printButton == nil { dumpLabels(window) }
        #expect(printButton != nil)

        let (back, front) = try { let r = try record(model, data.batch, data.first); return (r.gtPages[0].id, r.gtPages[1].id) }()
        _ = later.accessibilityPerformPress?()
        for _ in 0..<200 where (try? record(model, data.batch, data.first).gtPages.map(\.id)) != [front, back] { try await pump(window, ticks: 1) }
        #expect(try record(model, data.batch, data.first).gtPages.map(\.id) == [front, back])
        // Phần xem đi theo mặt sau vừa dời xuống trang 2.
        try await awaitShown(window, index: 1, gray: 0.1)
        let lastDown = try control(named: "Xuống sau", in: window)
        #expect(isEnabled(lastDown) == false, "Trang cuối không xuống được nữa")

        let up = try #require(try control(named: "Lên trước", in: window))
        _ = up.accessibilityPerformPress?()
        for _ in 0..<200 where (try? record(model, data.batch, data.first).gtPages.map(\.id)) != [back, front] { try await pump(window, ticks: 1) }
        #expect(try record(model, data.batch, data.first).gtPages.map(\.id) == [back, front])
        try await awaitShown(window, index: 0, gray: 0.1)
        // GCN không đổi.
        #expect(try record(model, data.batch, data.first).gcnPages.count == 1)

        // Bấm liền hai nút trước khi kho trả lời: lần sau không được tính từ thứ tự cũ trên màn hình.
        _ = try await model.store.commit(pages: try ScanImport.payloads(fromPDF: printFixturePage(gray: 0.85, size: printCardSize)),
                                         to: .gt(batchID: data.batch, caseID: data.first))
        await model.reload()
        let third = try #require(try record(model, data.batch, data.first).gtPages.last?.id)
        let content = try #require(window.contentView)
        // Thêm trang thì bản xem dựng lại thành một PDFView mới: đợi đúng bản có ba trang rồi mới lật.
        func current() -> PDFView? { subviews(of: content).compactMap { $0 as? PDFView }.first { $0.document?.pageCount == 3 } }
        for _ in 0..<300 where current() == nil { try await pump(window, ticks: 1) }
        try await pump(window, ticks: 5)
        let view = try #require(current())
        view.go(to: try #require(view.document?.page(at: 1)))
        try await awaitShown(window, index: 1, gray: 0.6)
        let down = try #require(try control(named: "Xuống sau", in: window))
        let upAgain = try #require(try control(named: "Lên trước", in: window))
        _ = down.accessibilityPerformPress?()
        _ = upAgain.accessibilityPerformPress?()
        for _ in 0..<200 where (try? record(model, data.batch, data.first).gtPages.map(\.id)) != [back, third, front] { try await pump(window, ticks: 1) }
        try await pump(window, ticks: 25)
        #expect(try record(model, data.batch, data.first).gtPages.map(\.id) == [back, third, front], "Chỉ lần bấm đầu được tính")
        model.selection = nil
    }
}
