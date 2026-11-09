import os
import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera.
///
/// Ô seri từng được gán lại trong lúc tải bản xem, nên đổi tab cùng hồ sơ làm mất số đang gõ dở dù chưa lưu.
/// Đo trên cửa sổ SwiftUI thật, ẩn và không lấy focus. Gõ qua `NSTextField` thật của ô seri.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var startupFinished = false

@Suite(.serialized) struct AppSerialDraftTests {
    private static let first = "AB 00000001", second = "AB 00000002", draft = "XZ 34567891"

    private struct Fixture {
        let batch: UUID
        let full: UUID, other: UUID
    }

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var defaults = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        defaults["exportFolder"] = root + "/Export"
        UserDefaults.standard.setVolatileDomain(defaults, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    private func photo() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 600, height: 420, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 600, height: 420))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Hai hồ sơ đủ GCN và GT, đã có tên.
    @MainActor private func fixture(_ model: AppModel, name: String) async throws -> Fixture {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let page = PagePayload(jpeg: try photo(), width: 600, height: 420)
        func make(_ serial: String) async throws -> UUID {
            let id = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
            _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: id))
            _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial(serial), status: .confirmed)
            return id
        }
        let full = try await make(Self.first)
        let other = try await make(Self.second)
        await model.reload()
        model.selection = .batch(batch.id)
        return Fixture(batch: batch.id, full: full, other: other)
    }

    @MainActor private func openWindow(_ model: AppModel) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1280, height: 780)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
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

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 25) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    @MainActor private func field(_ window: NSWindow) throws -> NSTextField {
        let content = try #require(window.contentView)
        let fields = subviews(of: content).compactMap { $0 as? NSTextField }
        return try #require(fields.first { $0.placeholderString?.contains("Số seri") == true })
    }

    @MainActor private func type(_ text: String, _ window: NSWindow) async throws {
        let box = try field(window)
        box.stringValue = text
        box.delegate?.controlTextDidChange?(Notification(name: NSControl.textDidChangeNotification, object: box))
        try await pump(window)
        #expect(try field(window).stringValue == text, "Chữ gõ phải tới được ô SwiftUI")
    }

    /// Gõ qua field editor như bàn phím thật, ô giữ focus sau khi gõ.
    @MainActor private func typeWithFocus(_ text: String, _ window: NSWindow) async throws {
        let box = try field(window)
        #expect(window.makeFirstResponder(box))
        try await pump(window, ticks: 5)
        let editor = try #require(box.currentEditor() as? NSTextView)
        editor.selectAll(nil)
        editor.insertText(text, replacementRange: editor.selectedRange())
        try await pump(window)
        #expect(try field(window).stringValue == text)
    }

    /// Chọn hồ sơ và đợi bản xem của tab đó tải xong, để lần đọc ô seri sau đó không đọc trước lúc tải lại.
    @MainActor private func open(_ model: AppModel, _ id: UUID, _ window: NSWindow) async throws {
        model.selectedCase = id
        model.viewedKind = .gcn
        let content = try #require(window.contentView)
        for _ in 0..<150 where !subviews(of: content).contains(where: { $0 is PDFView }) {
            try await pump(window, ticks: 2)
        }
        try await pump(window)
    }

    /// Lưu giống OCR về sau khi người dùng đang xem: bản ghi đổi, bản xem tải lại.
    @MainActor private func ocrSuggests(_ text: String, _ data: Fixture, _ id: UUID, _ model: AppModel, _ window: NSWindow) async throws {
        _ = try await model.store.setSerial(batchID: data.batch, caseID: id, serial: nil, status: .pending)
        await model.reload()
        let saved = try await model.store.batch(data.batch).cases.first { $0.id == id }
        let record = try #require(saved)
        _ = try await model.store.applyReading(batchID: data.batch, caseID: id, gcnVersion: record.gcnVersion, serialVersion: record.serialVersion,
                                               status: .suggested, serial: nil, suggestion: Serial(text))
        await model.reload()
        model.previewVersion += 1
        try await pump(window)
    }

    @MainActor @Test func switchingTabsOfTheSameCaseKeepsTheDraft() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-doi-tab")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type(Self.draft, window)
        for kind in [DocumentKind.gt, .gcn, .gt] {
            model.viewedKind = kind
            try await pump(window)
            #expect(try field(window).stringValue == Self.draft, "Mở \(kind.rawValue) làm mất số đang gõ")
        }
        #expect(model.currentCase?.serial?.description == Self.first, "Chỉ xem không được lưu bản nháp")
        model.selection = nil
    }

    @MainActor @Test func searchingAndClearingTheQueryKeepsTheSameCasesDraft() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nháp-khi-tìm")
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.searchText = ""; model.selection = nil }
        try await open(model, data.full, window)
        try await typeWithFocus(Self.draft, window)
        let before = try await model.store.batch(data.batch)
        let content = try #require(window.contentView?.superview)
        let search = try #require(subviews(of: content).compactMap { $0 as? NSSearchField }.first)
        func enterQuery(_ query: String) async throws {
            try #require(window.makeFirstResponder(search))
            let editor = try #require(search.currentEditor() as? NSTextView)
            editor.selectAll(nil)
            if query.isEmpty { editor.deleteBackward(nil) } else { editor.insertText(query, replacementRange: editor.selectedRange()) }
            for _ in 0..<100 where model.searchText != query { try await pump(window, ticks: 1) }
            try #require(model.searchText == query)
            try await pump(window)
        }
        for query in ["00000002", "không có kết quả"] {
            try await enterQuery(query)
            try await enterQuery("")
            #expect(model.selectedCase == data.full)
            #expect(try field(window).stringValue == Self.draft)
        }
        try await enterQuery("00000001-GT")
        let sameCase = try #require(model.documentSearchResults(for: model.searchText).first { $0.caseID == data.full && $0.kind == .gt })
        model.selectSearchResult(sameCase)
        try await pump(window)
        #expect(model.viewedKind == .gt && model.selectedCase == data.full)
        #expect(try field(window).stringValue == Self.draft)
        try await enterQuery("00000002")
        let other = try #require(model.documentSearchResults(for: model.searchText).first { $0.caseID == data.other })
        model.selectSearchResult(other)
        try await pump(window)
        #expect(try field(window).stringValue == Self.second)
        #expect(try await model.store.batch(data.batch) == before)
    }

    @MainActor @Test func refreshingThePreviewKeepsTheDraft() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-tai-lai")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type(Self.draft, window)
        model.previewVersion += 1
        try await pump(window)
        #expect(try field(window).stringValue == Self.draft)
        // Đổi độ xoay đi đường `replace` thật, bản xem tải lại mà tên không đổi.
        let page = try #require(model.currentCase?.gcnPages.first)
        model.rotate(try #require(model.currentCase), kind: .gcn, page: page)
        try await pump(window, ticks: 40)
        #expect(try field(window).stringValue == Self.draft, "Xoay trang làm mất số đang gõ")
        model.selection = nil
    }

    @MainActor @Test func aDraftNeverCarriesToAnotherCase() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-doi-ho-so")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type(Self.draft, window)
        try await open(model, data.other, window)
        #expect(try field(window).stringValue == Self.second, "Bản nháp đi theo sang hồ sơ khác")
        try await open(model, data.full, window)
        #expect(try field(window).stringValue == Self.first, "Quay lại hồ sơ cũ phải thấy tên đã lưu")
        #expect(model.currentCase?.serial?.description == Self.first)
        model.selection = nil
    }

    /// Sửa lặp lại cùng một giá trị từng để lại chữ cũ trên ô AppKit: `serialText` đã đổi đúng nhưng màn hình thì không.
    @MainActor @Test func aRepeatedEditNeverLeavesTheOldDraftOnScreen() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-sua-lap")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type(Self.draft, window)
        try await type(Self.draft, window)
        model.selectedCase = data.other
        try await pump(window)
        #expect(try field(window).stringValue == Self.second, "Ô vẫn hiện chữ của hồ sơ trước")
        model.selection = nil
    }

    @MainActor @Test func theNativeFieldIsRecreatedPerCaseAndOnlyPerCase() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-o-rieng")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        let first = try field(window)
        model.viewedKind = .gt
        try await pump(window)
        model.previewVersion += 1
        try await pump(window)
        #expect(try field(window) === first, "Cùng hồ sơ phải giữ nguyên ô, nếu không người dùng mất focus khi đổi tab")
        model.selectedCase = data.other
        try await pump(window)
        #expect(try field(window) !== first, "Sang hồ sơ khác phải là ô mới")
        model.selection = nil
    }

    /// Đường gõ thật: ô còn focus lúc đổi tab, rồi lúc sang hồ sơ khác.
    @MainActor @Test func typingWithFocusSurvivesTabsButNotACaseChange() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-co-focus")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await typeWithFocus(Self.draft, window)
        model.viewedKind = .gt
        try await pump(window)
        #expect(try field(window).stringValue == Self.draft)
        try await typeWithFocus(Self.draft, window)
        model.selectedCase = data.other
        try await pump(window)
        #expect(try field(window).stringValue == Self.second)
        #expect(model.batches.first { $0.id == data.batch }?.cases.first { $0.id == data.full }?.serial?.description == Self.first)
        model.selection = nil
    }

    @MainActor @Test func anUntouchedFieldFollowsTheStoredValue() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-ocr-moi")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await ocrSuggests("XY 67890001", data, data.full, model, window)
        #expect(try field(window).stringValue == "XY 67890001", "Ô chưa sửa phải nhận đề xuất mới")
        // Xác nhận sinh giá trị mới từ nơi khác: ô vẫn chưa bị sửa nên đi theo.
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.full, serial: Serial("XY 67890002"), status: .confirmed)
        await model.reload()
        try await pump(window)
        #expect(try field(window).stringValue == "XY 67890002")
        model.selection = nil
    }

    @MainActor @Test(arguments: [false, true]) func lateOCRNeverOverwritesTyping(whileSearching: Bool) async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-ocr-muon")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type(Self.draft, window)
        if whileSearching {
            model.searchText = "không có kết quả"
            try await pump(window)
        }
        try await ocrSuggests("XY 67890001", data, data.full, model, window)
        model.searchText = ""
        try await pump(window)
        #expect(try field(window).stringValue == Self.draft, "OCR về muộn ghi đè số đang gõ")
        model.selection = nil
    }

    @MainActor @Test func clearingTheFieldIsAnEditToo() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-xoa-trang")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type("", window)
        // Đề xuất đổi thẳng từ tên cũ. Nếu giá trị lưu cũng về rỗng thì ô trống không còn là bản nháp nữa.
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.full, serial: nil, status: .suggested, suggestion: Serial("XY 67890001"))
        await model.reload()
        try await pump(window)
        #expect(try field(window).stringValue == "", "Người dùng đã xóa ô, đề xuất không được điền lại")
        model.selection = nil
    }

    @MainActor @Test func savingShowsTheCanonicalSerial() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-luu")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type("xz34567891", window)
        model.setSerial("xz34567891", for: try #require(model.currentCase))
        try await pump(window, ticks: 40)
        #expect(model.currentCase?.serial?.description == Self.draft)
        #expect(try field(window).stringValue == Self.draft, "Lưu xong phải hiện dạng chuẩn")
        model.selection = nil
    }

    /// Lưu lại đúng số đang có nhưng gõ khác dạng: giá trị lưu không đổi, ô vẫn phải về dạng chuẩn.
    @MainActor @Test func savingTheSameSerialInAnotherFormStillShowsTheCanonicalForm() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-luu-trung")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type("ab00000001", window)
        model.setSerial("ab00000001", for: try #require(model.currentCase))
        try await pump(window, ticks: 40)
        #expect(try field(window).stringValue == Self.first)
        model.selection = nil
    }

    /// Lưu không thành công thì giữ nguyên chữ để người dùng sửa tiếp.
    @MainActor @Test func aRejectedSaveKeepsTheDraft() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "nhap-luu-hong")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.full, window)
        try await type("sai dang", window)
        model.setSerial("sai dang", for: try #require(model.currentCase))
        try await pump(window)
        #expect(model.alert?.title == "Số seri chưa đúng dạng")
        model.alert = nil
        try await pump(window)
        #expect(try field(window).stringValue == "sai dang")
        // Trùng hồ sơ khác: store từ chối, bản nháp vẫn còn.
        try await type(Self.second, window)
        model.setSerial(Self.second, for: try #require(model.currentCase))
        try await pump(window, ticks: 40)
        #expect(model.alert != nil, "Số trùng phải bị từ chối")
        model.alert = nil
        try await pump(window)
        #expect(try field(window).stringValue == Self.second)
        #expect(model.currentCase?.serial?.description == Self.first)
        model.selection = nil
    }
}

extension AppSerialDraftTests {
    @MainActor @Test func anUnrelatedErrorReplacesTheOpenExportAlert() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "xuất-lô-đổi-thông-báo")
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil }
        model.alert = AppAlert(title: "Chưa xuất được lô", message: "Cần xem hồ sơ", exportCase: (data.batch, data.other))
        try await pump(window)
        try #require(window.attachedSheet != nil)
        model.alert = AppAlert(title: "Lỗi đọc file", message: "Không mở được trang thử.")
        func newMessageIsVisible() -> Bool {
            guard let content = window.attachedSheet?.contentView else { return false }
            return subviews(of: content).compactMap { ($0 as? NSTextField)?.stringValue }.contains("Không mở được trang thử.")
        }
        for _ in 0..<150 where !newMessageIsVisible() { try await pump(window, ticks: 1) }
        #expect(newMessageIsVisible())
        let content = try #require(window.attachedSheet?.contentView)
        #expect(subviews(of: content).compactMap { ($0 as? NSButton)?.title } == ["Đóng"])
        try await pressExportAlertButton("Đóng", window: window)
    }

    @MainActor private func pressExportAlertButton(_ title: String, window: NSWindow, alsoOffers option: String? = nil) async throws {
        for _ in 0..<100 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
        let sheet = try #require(window.attachedSheet)
        let content = try #require(sheet.contentView)
        let buttons = subviews(of: content).compactMap { $0 as? NSButton }
        if let option {
            let discard = try #require(buttons.first { $0.title == option })
            #expect(discard.keyEquivalent != "\r", "Phím Return không được bỏ nháp")
            #expect(sheet.defaultButtonCell?.controlView !== discard)
        }
        let button = try #require(buttons.first { $0.title == title }, "Các nút đang hiện: \(buttons.map(\.title))")
        button.performClick(nil)
        for _ in 0..<100 where window.attachedSheet != nil { try await pump(window, ticks: 1) }
        try #require(window.attachedSheet == nil)
    }

    @MainActor @Test(arguments: [false, true])
    func blockedExportCanBeClosedWithoutLosingTheDraftOrOpenedOnTheExactRow(groupedByDay: Bool) async throws {
        let model = try await prepare()
        if groupedByDay { _ = try await model.store.createBatch(name: "7.11.26pm") }
        let data = try await fixture(model, name: groupedByDay ? "7.11.26am" : "xuất-lô-tìm-hồ-sơ")
        let payload = PagePayload(jpeg: try photo(), width: 600, height: 420)
        var start = data.other
        for n in 3...36 {
            start = try await model.store.commit(pages: [payload], to: .newCase(batchID: data.batch)).caseID
            _ = try await model.store.setSerial(batchID: data.batch, caseID: start, serial: Serial(String(format: "AB %08d", n)), status: .confirmed)
        }
        let updated = try await model.store.setSerial(batchID: data.batch, caseID: data.full, serial: nil, status: .suggested, suggestion: Serial(Self.first))
        _ = try await model.store.markExported(data.batch, revision: updated.revision)
        _ = try await model.store.markUploaded(data.batch, revision: updated.revision)
        await model.reload()
        let before = try await model.store.batch(data.batch)
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil }
        try await open(model, start, window)
        try await typeWithFocus(Self.draft, window)
        let content = try #require(window.contentView)
        func caseTable() throws -> NSTableView {
            try #require(subviews(of: content).compactMap { $0 as? NSTableView }.first { $0.numberOfRows >= 36 })
        }
        let table = try caseTable()
        try #require(table.selectedRow >= 0)
        let targetRow = table.selectedRow + before.cases.count - 1
        try #require(targetRow < table.numberOfRows)
        #expect(!table.visibleRect.intersects(table.rect(ofRow: targetRow)))

        model.exportCurrent()
        try await pressExportAlertButton("Đóng", window: window, alsoOffers: "Bỏ nháp và mở hồ sơ")
        #expect(model.selectedCase == start)
        #expect(try field(window).stringValue == Self.draft)
        #expect(try await model.store.batch(data.batch) == before)

        model.searchText = "00000036"
        try await pump(window)
        model.exportCurrent()
        try await pressExportAlertButton("Đóng", window: window, alsoOffers: "Bỏ nháp và mở hồ sơ")
        #expect(model.isSearching && model.selectedCase == start)
        model.searchText = ""
        try await pump(window)
        #expect(try field(window).stringValue == Self.draft)
        model.searchText = "00000036"
        try await pump(window)
        model.exportCurrent()
        try await pressExportAlertButton("Bỏ nháp và mở hồ sơ", window: window)
        try await pump(window)
        #expect(!model.isSearching)
        #expect(model.selectedCase == data.full && model.viewedKind == .gcn)
        let revealed = try caseTable()
        let selected = revealed.selectedRow
        try #require(selected >= 0)
        #expect(selected == targetRow)
        #expect(revealed.visibleRect.intersects(revealed.rect(ofRow: selected)))
        #expect(try field(window).stringValue == Self.first)
        // Người dùng cuộn danh sách nhưng vẫn đang chọn chính hồ sơ có lỗi. Phải cuộn về cả khi UUID chưa đổi.
        revealed.scrollRowToVisible(0)
        try await pump(window)
        try #require(revealed.selectedRow == selected && !revealed.visibleRect.intersects(revealed.rect(ofRow: selected)))
        model.exportCurrent()
        try await pressExportAlertButton("Mở hồ sơ cần xử lý", window: window)
        try await pump(window)
        #expect(revealed.visibleRect.intersects(revealed.rect(ofRow: selected)))
        #expect(try await model.store.batch(data.batch) == before)
        #expect(!model.isExporting)
    }

    @MainActor @Test func leavingAnEditedCaseRequiresChoosingToDiscardItsDraft() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "xuất-lô-nháp")
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.other, serial: nil, status: .missing)
        await model.reload()
        let before = try await model.store.batch(data.batch)
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil }
        try await open(model, data.full, window)
        try await typeWithFocus(Self.draft, window)
        model.exportCurrent()
        try await pressExportAlertButton("Bỏ nháp và mở hồ sơ", window: window)
        #expect(model.selectedCase == data.other)
        #expect(try field(window).stringValue.isEmpty)
        try await typeWithFocus(Self.draft, window)
        model.viewedKind = .gt
        try await pump(window)
        model.exportCurrent()
        try await pressExportAlertButton("Mở hồ sơ cần xử lý", window: window)
        #expect(model.selectedCase == data.other && model.viewedKind == .gcn)
        #expect(try field(window).stringValue == Self.draft)
        #expect(try await model.store.batch(data.batch) == before)
    }
}

extension AppSerialDraftTests {
    @MainActor @Test func returnAndEscapeNeverDiscardAnEditedSerialAtTheExportAlert() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "xuất-lô-phím")
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.other, serial: nil, status: .missing)
        await model.reload()
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil }
        try await open(model, data.full, window)
        try await typeWithFocus(Self.draft, window)
        for (key, code) in [("\r", UInt16(36)), ("\u{1b}", UInt16(53))] {
            model.exportCurrent()
            for _ in 0..<100 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
            let sheet = try #require(window.attachedSheet)
            for eventType in [NSEvent.EventType.keyDown, .keyUp] {
                let event = try #require(NSEvent.keyEvent(with: eventType, location: .zero, modifierFlags: [],
                                                         timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: sheet.windowNumber,
                                                         context: nil, characters: key, charactersIgnoringModifiers: key,
                                                         isARepeat: false, keyCode: code))
                if eventType == .keyUp || !sheet.performKeyEquivalent(with: event) { sheet.sendEvent(event) }
            }
            try await pump(window)
            #expect(model.selectedCase == data.full)
            #expect(try field(window).stringValue == Self.draft)
            if code == 53 { #expect(window.attachedSheet == nil, "Escape phải đóng hộp thoại") }
            if window.attachedSheet != nil { try await pressExportAlertButton("Đóng", window: window) }
        }
    }
}

extension AppSerialDraftTests {
    @MainActor @Test func aGroupAcrossTwoBatchesRetainsTheDraftOnlyWhileItIncludesItsCase() async throws {
        let model = try await prepare()
        let morning = try await fixture(model, name: "8.11.31am")
        let afternoon = try await fixture(model, name: "8.11.31pm")
        model.selection = .batch(morning.batch)
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil }
        try await open(model, morning.full, window)
        let content = try #require(window.contentView)
        let table = try #require(subviews(of: content).compactMap { $0 as? NSTableView }
            .filter { $0.selectedRow >= 0 && $0.numberOfRows >= 4 }
            .max { $0.convert(.zero, to: nil).x < $1.convert(.zero, to: nil).x })
        let edited = DocumentRow.record(batch: morning.batch, caseID: morning.full)
        let neighbour = DocumentRow.record(batch: morning.batch, caseID: morning.other)
        // Hai lô có hồ sơ trùng tên nhưng khác UUID.
        let sameName = DocumentRow.record(batch: afternoon.batch, caseID: afternoon.full)
        var indices: [DocumentRow: Int] = [:]
        for row in [neighbour, sameName, edited] {
            model.selectDocumentRows([row])
            try await pump(window)
            try #require(table.selectedRow >= 0)
            indices[row] = table.selectedRow
        }
        try #require(Set(indices.values).count == 3)
        func select(_ rows: Set<DocumentRow>) async throws {
            let selected = try rows.map { row in try #require(indices[row]) }
            table.selectRowIndexes(IndexSet(selected), byExtendingSelection: false)
            try await pump(window)
            try #require(model.documentSelection == rows)
        }
        let savedMorning = try await model.store.batch(morning.batch)
        let savedAfternoon = try await model.store.batch(afternoon.batch)
        try await typeWithFocus(Self.draft, window)
        try await select([edited, sameName])
        #expect(model.selectedCase == nil && model.multipleRows.count == 2)
        try await select([edited])
        #expect(try field(window).stringValue == Self.draft)

        // Bỏ hàng gốc khỏi một nhóm vẫn có hai hàng, rồi chọn lại hàng đó.
        try await select([edited, neighbour, sameName])
        try await select([neighbour, sameName])
        try await select([edited, neighbour, sameName])
        try await select([edited])
        #expect(try field(window).stringValue == Self.first)

        try await typeWithFocus(Self.draft, window)
        try await select([edited, sameName])
        try await select([sameName])
        #expect(model.currentBatch?.id == afternoon.batch)
        #expect(try field(window).stringValue == Self.first)
        try await select([edited])
        #expect(try field(window).stringValue == Self.first)
        #expect(try await model.store.batch(morning.batch) == savedMorning)
        #expect(try await model.store.batch(afternoon.batch) == savedAfternoon)
    }

    @MainActor @Test func groupedSearchFilesKeepTheDraftWithItsCase() async throws {
        let model = try await prepare()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let data = try await fixture(model, name: "nháp-nhóm-file-tìm")
        let savedName = "KH 82731001"
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.full, serial: Serial(savedName), status: .confirmed)
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.other, serial: Serial("KH 82731002"), status: .confirmed)
        await model.reload()
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.searchText = ""; model.selection = nil }
        model.searchText = "827310"
        let hits = model.documentSearchResults(for: model.searchText)
        func row(_ id: UUID, _ kind: DocumentKind) throws -> DocumentRow {
            .file(try #require(hits.first { $0.source == .batch(data.batch) && $0.caseID == id && $0.kind == kind }))
        }
        let cover = try row(data.full, .gcn), attachment = try row(data.full, .gt)
        let otherCover = try row(data.other, .gcn), otherAttachment = try row(data.other, .gt)
        func select(_ rows: Set<DocumentRow>) async throws {
            model.selectDocumentRows(rows)
            try await pump(window)
            try #require(model.documentSelection == rows)
        }
        let before = try await model.store.batch(data.batch)
        try await select([cover])
        try await typeWithFocus(Self.draft, window)
        try await select([cover, attachment, otherCover])
        let renamed = "Lô tìm đã đổi tên"
        _ = try await model.store.renameBatch(data.batch, name: renamed)
        let afterRename = try await model.store.batch(data.batch)
        #expect(afterRename.cases == before.cases)
        await model.reload()
        try await pump(window)
        #expect(model.multipleRows == [cover, attachment, otherCover], "Đổi tên lô phải giữ các file đã chọn")
        #expect(model.documentSearchResults(for: model.searchText).first { $0.caseID == data.full }?.sourceName == renamed)
        func showsRenamedLot(_ node: AnyObject, depth: Int = 0) -> Bool {
            guard depth < 40 else { return false }
            for attribute in ["accessibilityLabel", "accessibilityValue", "accessibilityTitle"] {
                let getter = NSSelectorFromString(attribute)
                guard node.responds(to: getter), let value = node.perform(getter)?.takeUnretainedValue() else { continue }
                let text = (value as? NSAttributedString)?.string ?? (value as? String)
                if text?.contains(renamed + " · " + SidebarItem.batch(data.batch).typeName) == true { return true }
            }
            return ((node.accessibilityChildren?() as [Any]?) ?? []).contains { showsRenamedLot($0 as AnyObject, depth: depth + 1) }
        }
        let hosts = subviews(of: try #require(window.contentView)).filter { String(describing: Swift.type(of: $0)).contains("HostingView") }
        #expect(hosts.contains { showsRenamedLot($0) })
        try await select([attachment, otherCover])
        try await select([attachment])
        #expect(model.currentCase?.id == data.full && model.viewedKind == .gt)
        #expect(try field(window).stringValue == Self.draft)
        try await select([attachment, otherCover, otherAttachment])
        try await select([otherCover, otherAttachment])
        try await select([cover])
        #expect(try field(window).stringValue == savedName)
        #expect(try await model.store.batch(data.batch) == afterRename)
    }
}

extension AppSerialDraftTests {
    enum BrokenOpen: Int, CaseIterable { case dismiss, openOther, openSame, staleOther, editDuringOpen }
    @MainActor @Test(.serialized, arguments: BrokenOpen.allCases)
    func openingABrokenPageRespectsTheSerialBeingTyped(_ choice: BrokenOpen) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let old = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        var settings = old
        settings["exportFolder"] = root + "/Export"
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(old, forName: UserDefaults.argumentDomain) }
        let model = try await prepare()
        let f = try await fixture(model, name: "xuat-trang-hong-\(choice.rawValue)")
        let id = choice == .openSame ? f.full : f.other
        let batch = try await model.store.batch(f.batch)
        let page = try #require(batch.cases.first { $0.id == id }?.gtPages.last)
        let file = await model.store.pageURL(batchID: f.batch, page: page)
        try Data("bad JPEG test only".utf8).write(to: file, options: .atomic)
        let window = try await openWindow(model)
        defer { window.orderOut(nil); model.selection = nil; model.alert = nil }
        try await open(model, f.full, window)
        try await type(Self.draft, window)
        model.exportCurrent()
        var expected = batch
        switch choice {
        case .dismiss:
            try await pressExportAlertButton("Đóng", window: window, alsoOffers: "Bỏ nháp và mở hồ sơ")
            #expect(model.selectedCase == f.full && model.viewedKind == .gcn)
            #expect(try field(window).stringValue == Self.draft)
        case .openOther:
            try await pressExportAlertButton("Bỏ nháp và mở hồ sơ", window: window)
            try await pump(window)
            #expect(model.selectedCase == f.other && model.viewedKind == .gt)
            #expect(try field(window).stringValue == Self.second)
        case .editDuringOpen:
            for _ in 0..<150 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
            let otherBatch = try await model.store.createBatch(name: "30.12.41am")
            let reached = OSAllocatedUnfairLock(initialState: false), resume = DispatchSemaphore(value: 0)
            defer { resume.signal() }
            await model.store.setFaultInjector { point in
                guard point == "beforeManifest" else { return }
                reached.withLock { $0 = true }
                _ = resume.wait(timeout: .now() + 8)
            }
            let frame = PagePayload(jpeg: try photo(), width: 600, height: 420)
            let work = Task.detached { try await model.store.commit(pages: [frame], to: .newCase(batchID: otherBatch.id)) }
            for _ in 0..<150 where !reached.withLock({ $0 }) { try await pump(window, ticks: 1) }
            try #require(reached.withLock { $0 })
            try await pressExportAlertButton("Bỏ nháp và mở hồ sơ", window: window)
            let newText = "ZZ 87654321"
            try await type(newText, window)
            try #require(try field(window).stringValue == newText)
            resume.signal()
            _ = try await work.value
            await model.store.setFaultInjector(nil)
            try await pump(window)
            #expect(model.selectedCase == f.full && model.viewedKind == .gcn)
            #expect(try field(window).stringValue == newText)
        case .staleOther:
            for _ in 0..<150 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
            try #require(window.attachedSheet != nil)
            _ = try await model.store.rotatePage(batchID: f.batch, caseID: id, kind: .gt, pageID: page.id)
            expected = try await model.store.batch(f.batch)
            try await pressExportAlertButton("Bỏ nháp và mở hồ sơ", window: window)
            try await pump(window)
            #expect(model.selectedCase == f.full && model.viewedKind == .gcn)
            #expect(try field(window).stringValue == Self.draft)
        case .openSame:
            try await pressExportAlertButton("Mở trang lỗi", window: window)
            try await pump(window)
            #expect(model.selectedCase == f.full && model.viewedKind == .gt)
            #expect(try field(window).stringValue == Self.draft)
        }
        #expect(model.step == .idle)
        #expect(try await model.store.batch(f.batch) == expected)
    }
}
