import AppKit
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Thư viện tạm, dữ liệu ảnh tự tạo. Bộ này chạy riêng trong một tiến trình.
@MainActor @Suite(.serialized) struct AppGTSourceTests {
    private func model() async throws -> AppModel {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        let model = AppModel.shared
        for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        return model
    }

    @Test func searchesBeyondTheRecentMenuBySerialAndLot() async throws {
        let model = try await model()
        let page = PageRecord(file: "sample.pdf", width: 800, height: 600)
        func source(_ name: String) -> CaseRecord {
            var record = CaseRecord()
            record.serialStatus = .confirmed
            record.serial = Serial(name)
            record.gtPages = [page]
            return record
        }
        var current = Batch(name: "Hôm nay"), old = Batch(name: "Đợt cũ")
        let target = source("GT 99999999"), sought = source("AB 123456")
        let longer = source("AB 12345678")
        current.cases = [target, sought] + (1...33).map { source(String(format: "KH %08d", $0)) } + [longer]
        old.cases = [source("AB 123456"), CaseRecord()]
        model.batches = [current, old]
        let recent = model.gtSources(for: target.id, in: current.id)
        #expect(recent.count == 30 && recent.first?.caseID == longer.id)
        #expect(recent.allSatisfy { $0.batchID == current.id && $0.caseID != target.id })
        let search = GTSourceSearch()
        func find(_ text: String) async throws -> [GTSource] {
            try await search.results(for: .init(batches: model.batches, target: GTCaseID(batchID: current.id, caseID: target.id), text: text))
        }
        #expect(try await find("").count == 36)
        let exact = try await find("ab-123456")
        #expect(exact.map(\.caseID) == [sought.id, old.cases[0].id, longer.id])
        let oldLot = try await find("dot cu")
        #expect(oldLot.map(\.caseID) == [old.cases[0].id])
        #expect(try await find("ab123456-gt.pdf").count == 2)
        #expect(try await find("---").isEmpty)
        old.name = "Lô mới"
        old.cases.removeFirst()
        model.batches = [current, old]
        #expect(try await find("dot cu").isEmpty)
        #expect(try await find("ab123456-gt.pdf").map(\.caseID) == [sought.id])
    }

    private func jpeg(_ value: CGFloat) throws -> Data {
        let canvas = try #require(CGContext(data: nil, width: 120, height: 160, bitsPerComponent: 8, bytesPerRow: 0,
                                            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        canvas.setFillColor(gray: value, alpha: 1)
        canvas.fill(CGRect(x: 0, y: 0, width: 120, height: 160))
        let out = NSMutableData()
        let dst = try #require(CGImageDestinationCreateWithData(out, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dst, try #require(canvas.makeImage()), nil)
        try #require(CGImageDestinationFinalize(dst))
        return out as Data
    }

    @Test func staleSourceCannotSubstituteADifferentCaseOrOverwriteANewScan() async throws {
        let model = try await model()
        let current = try await model.store.createBatch(name: "8.11.32pm")
        let old = try await model.store.createBatch(name: "7.11.32am")
        let photo = PagePayload(jpeg: try jpeg(0.15), width: 120, height: 160)
        let otherPhoto = PagePayload(jpeg: try jpeg(0.85), width: 120, height: 160)
        let target = try await model.store.commit(pages: [photo], to: .newCase(batchID: current.id)).caseID
        let decoy = try await model.store.commit(pages: [photo], to: .newCaseFromGT(batchID: current.id)).caseID
        let source = try await model.store.commit(pages: [otherPhoto], to: .newCaseFromGT(batchID: old.id)).caseID
        for (batchID, caseID) in [(old.id, source), (current.id, decoy)] {
            _ = try await model.store.setSerial(batchID: batchID, caseID: caseID, serial: Serial("AB 363636"), status: .confirmed)
        }
        await model.reload()
        model.selection = .batch(current.id)
        let search = GTSourceSearch()
        let matches = try await search.results(for: .init(batches: model.batches, target: GTCaseID(batchID: current.id, caseID: target),
                                                           text: "ab363636"))
        let chosen = try #require(matches.first { $0.caseID == source })
        let available = try #require(matches.first { $0.caseID == decoy })

        // Mô phỏng nguồn biến mất sau khi đã hiển thị. Hồ sơ cùng seri vẫn còn.
        let before = try await model.store.batch(current.id)
        _ = try await model.store.deleteCase(batchID: old.id, caseID: source)
        model.alert = nil
        model.reuseGT(from: chosen, for: target, in: current.id)
        await model.finishReceiving()
        #expect(model.alert != nil)
        #expect(try await model.store.batch(current.id) == before)

        // Người dùng vừa quét GT vào đích. Yêu cầu cũ không được ghi đè bản quét.
        _ = try await model.store.commit(pages: [otherPhoto], to: .gt(batchID: current.id, caseID: target))
        let scanned = try await model.store.batch(current.id)
        model.alert = nil
        model.reuseGT(from: available, for: target, in: current.id)
        await model.finishReceiving()
        #expect(model.alert != nil)
        #expect(try await model.store.batch(current.id) == scanned)
        model.alert = nil
    }

    enum SourceEdit: Int, CaseIterable { case recapture, rotate, enhance, append, otherCase }

    @Test(.serialized, arguments: SourceEdit.allCases)
    func reuseCopiesOnlyTheGtThatWasSelected(_ edit: SourceEdit) async throws {
        let model = try await model()
        let day = edit.rawValue + 17
        let dest = try await model.store.createBatch(name: "\(day).11.34pm")
        let source = try await model.store.createBatch(name: "\(day).11.34am")
        let light = PagePayload(jpeg: try jpeg(0.9), width: 120, height: 160)
        let dark = PagePayload(jpeg: try jpeg(0.1), width: 120, height: 160)
        let recipient = try await model.store.commit(pages: [light], to: .newCase(batchID: dest.id)).caseID
        let initial = try await model.store.commit(pages: [light, light], to: .newCaseFromGT(batchID: source.id))
        let second = try #require(initial.batch.cases.first?.gtPages.last)
        await model.reload()
        model.selection = .batch(dest.id)
        let target = GTCaseID(batchID: dest.id, caseID: recipient)
        let index = GTSourceSearch()
        func selection() async throws -> GTSource {
            let results = try await index.results(for: .init(batches: model.batches, target: target, text: source.name))
            return try #require(results.first { $0.caseID == initial.caseID })
        }
        let chosen = try await selection()
        let before = try await model.store.batch(dest.id)
        let folder = (await model.store.pageURL(batchID: dest.id, page: second)).deletingLastPathComponent()
        let filesBefore = try FileManager.default.contentsOfDirectory(atPath: folder.path).sorted()
        switch edit {
        case .recapture:
            _ = try await model.store.commit(pages: [dark], to: .recapture(batchID: source.id, caseID: initial.caseID, kind: .gt, pageID: second.id))
        case .rotate:
            _ = try await model.store.rotatePage(batchID: source.id, caseID: initial.caseID, kind: .gt, pageID: second.id)
        case .enhance:
            _ = try await model.store.setEnhancement(.color1, batchID: source.id, caseID: initial.caseID, kind: .gt, pageIDs: [second.id])
        case .append:
            _ = try await model.store.commit(pages: [dark], to: .gt(batchID: source.id, caseID: initial.caseID))
        case .otherCase:
            _ = try await model.store.commit(pages: [dark], to: .newCaseFromGT(batchID: source.id))
        }
        let sourceNow = try await model.store.batch(source.id)
        model.alert = nil
        model.reuseGT(from: chosen, for: recipient, in: dest.id)
        await model.finishReceiving()
        if edit != .otherCase {
            try #require(try await model.store.batch(dest.id) == before, "Lựa chọn đã cũ vẫn ghi GT vào đích")
            #expect(try FileManager.default.contentsOfDirectory(atPath: folder.path).sorted() == filesBefore)
            #expect(model.alert?.message.localizedCaseInsensitiveContains("GT") == true)
            // Mở lại cửa sổ và chọn lại ngay, dù thay đổi xảy ra ở kho dữ liệu trước khi UI kịp nhận.
            model.alert = nil
            model.reuseGT(from: try await selection(), for: recipient, in: dest.id)
            await model.finishReceiving()
        }
        #expect(model.alert == nil)
        let after = try await model.store.batch(dest.id)
        let copied = try #require(after.cases.first { $0.id == recipient })
        let expected = try #require(sourceNow.cases.first { $0.id == initial.caseID })
        #expect(after.revision == before.revision + 1 && copied.gtCopiedFrom == initial.caseID)
        #expect(copied.gtPages.map(\.rotation) == expected.gtPages.map(\.rotation))
        #expect(copied.gtPages.map(\.enhancement) == expected.gtPages.map(\.enhancement))
        for (copy, original) in zip(copied.gtPages, expected.gtPages) {
            let out = await model.store.pageURL(batchID: dest.id, page: copy)
            let input = await model.store.pageURL(batchID: source.id, page: original)
            #expect(try Data(contentsOf: out) == Data(contentsOf: input))
        }
        #expect(try await model.store.batch(source.id) == sourceNow)
    }

    private func pump(_ window: NSWindow, ticks: Int = 12) async throws {
        for _ in 0..<ticks {
            window.contentView?.superview?.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(_ view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap(subviews) }

    private func controls(in window: NSWindow) throws -> [(node: AnyObject, role: String, title: String)] {
        var all: [(node: AnyObject, role: String, title: String)] = []
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let role = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue ?? ""
            if role == "AXButton" || role == "AXMenuButton" || role == "AXPopUpButton" {
                for attr in ["accessibilityLabel", "accessibilityTitle", "accessibilityHelp", "accessibilityValue"] {
                    let sel = NSSelectorFromString(attr)
                    guard node.responds(to: sel), let raw = node.perform(sel)?.takeUnretainedValue() else { continue }
                    let text = (raw as? NSAttributedString)?.string ?? (raw as? String) ?? ""
                    if !text.isEmpty { all.append((node, role, text)) }
                }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        walk(content, 0)
        for view in subviews(content) where String(describing: type(of: view)).contains("HostingView") { walk(view, 0) }
        return all
    }

    private func openFinder(_ window: NSWindow) async throws -> NSWindow {
        let items = try controls(in: window)
        let dropdown = try #require(items.first { $0.role == "AXPopUpButton" && $0.title.hasPrefix("Dùng khi cùng một người") },
                                    "Các nút đang hiện: \(items.map { $0.role + " " + $0.title })")
        // Mục tìm nằm trong menu của mũi tên, cạnh nút chép nhanh.
        let split = try #require(dropdown.node as? NSSegmentedCell)
        let menu = try #require((0..<split.segmentCount).compactMap { split.menu(forSegment: $0) }.first)
        menu.delegate?.menuNeedsUpdate?(menu)
        menu.delegate?.menuWillOpen?(menu)
        menu.update()
        let action = try #require(menu.items.firstIndex { $0.title == "Tìm hồ sơ có GT…" },
                                  "Các mục trong menu: \(menu.items.map(\.title))")
        menu.performActionForItem(at: action)
        for _ in 0..<100 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
        return try #require(window.attachedSheet)
    }

    @Test func nativePickerDistinguishesAChangedGtFromAnUnrelatedEdit() async throws {
        let model = try await model()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let dest = try await model.store.createBatch(name: "23.11.34pm")
        let source = try await model.store.createBatch(name: "23.11.34am")
        let light = PagePayload(jpeg: try jpeg(0.9), width: 120, height: 160)
        let dark = PagePayload(jpeg: try jpeg(0.1), width: 120, height: 160)
        let target = try await model.store.commit(pages: [light], to: .newCase(batchID: dest.id)).caseID
        let a = try await model.store.commit(pages: [light], to: .newCaseFromGT(batchID: source.id))
        let b = try await model.store.commit(pages: [dark], to: .newCaseFromGT(batchID: source.id))
        let selectedPage = try #require(a.batch.cases.first?.gtPages.first)
        let recipient = try await model.store.batch(dest.id)
        model.batches = [recipient, b.batch]
        model.selection = .batch(dest.id)
        let host = NSHostingController(rootView: GTSourcePicker(target: .init(batchID: dest.id, caseID: target)).environmentObject(model))
        let window = NSWindow(contentViewController: host)
        window.alphaValue = 0
        window.isReleasedWhenClosed = false
        window.orderBack(nil)
        defer { window.orderOut(nil) }
        try await pump(window)
        let content = try #require(window.contentView)
        func table() throws -> NSTableView {
            try #require(subviews(content).compactMap { $0 as? NSTableView }.first)
        }
        func enabled() throws -> Bool {
            let controls = try controls(in: window)
            let copy = try #require(controls.first { $0.role == "AXButton" && $0.title == "Dùng GT" }, "Các nút: \(controls.map(\.title))")
            return copy.node.isAccessibilityEnabled?() == true
        }
        let initial = try table()
        try #require(initial.numberOfRows == 2)
        initial.selectRowIndexes(IndexSet(integer: 1), byExtendingSelection: false)
        try await pump(window)
        try #require(try enabled())
        let other = try await model.store.setSerial(batchID: source.id, caseID: b.caseID, serial: Serial("AB 123498"), status: .confirmed)
        model.batches = [recipient, other]
        try await pump(window)
        #expect(try table().selectedRow == 1 && enabled(), "Sửa hồ sơ khác không làm mất nguồn đã chọn")
        let replaced = try await model.store.commit(pages: [dark], to: .recapture(batchID: source.id, caseID: a.caseID,
                                                                                 kind: .gt, pageID: selectedPage.id))
        model.batches = [recipient, replaced.batch]
        try await pump(window)
        #expect(try table().selectedRow == -1 && !enabled(), "Đã chụp lại nguồn thì phải chọn lại")
        #expect(try await model.store.batch(dest.id) == recipient)
    }

    @Test(.serialized, arguments: [false, true])
    func previewOfAmbiguousCasesAndAReadableButDamagedFile(darkMode: Bool) async throws {
        let model = try await model()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let dest = try await model.store.createBatch(name: darkMode ? "4.12.34pm" : "3.12.34pm")
        let lot = try await model.store.createBatch(name: darkMode ? "4.12.34am" : "3.12.34am")
        let dark = PagePayload(jpeg: try jpeg(0.1), width: 120, height: 160)
        let light = PagePayload(jpeg: try jpeg(0.9), width: 120, height: 160)
        let bad = PagePayload(data: Data("synthetic broken PDF with a nonempty body".utf8), fileExtension: "pdf", width: 120, height: 160)
        _ = try await model.store.commit(pages: [bad], to: .newCaseFromGT(batchID: lot.id))
        _ = try await model.store.commit(pages: [dark, light], to: .newCaseFromGT(batchID: lot.id))
        _ = try await model.store.commit(pages: [light, dark], to: .newCaseFromGT(batchID: lot.id))
        let target = try await model.store.commit(pages: [dark], to: .newCase(batchID: dest.id)).caseID
        let original = try await model.store.batch(dest.id), other = try await model.store.batch(lot.id)
        await model.reload()
        model.selection = .batch(dest.id)
        model.selectedCase = target
        model.viewedKind = .gt
        let host = NSHostingController(rootView: ContentView().environmentObject(model).environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared).frame(minWidth: 1180, minHeight: 620))
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 780), styleMask: [.titled, .resizable],
                              backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: darkMode ? .darkAqua : .aqua)
        window.contentViewController = host
        window.alphaValue = 0
        window.isReleasedWhenClosed = false
        window.orderBack(nil)
        defer { window.orderOut(nil) }
        try await pump(window)
        let sheet = try await openFinder(window)
        let content = try #require(sheet.contentView)
        #expect(sheet.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == (darkMode ? .darkAqua : .aqua))
        let searchField = try #require(subviews(content).compactMap { $0 as? NSTextField }.first {
            $0.placeholderString == "Tìm seri hoặc tên lô đang làm"
        })
        try #require(sheet.makeFirstResponder(searchField))
        let editor = try #require(searchField.currentEditor() as? NSTextView)
        editor.insertText(lot.name, replacementRange: editor.selectedRange())
        try await pump(sheet)
        let table = try #require(subviews(content).compactMap { $0 as? NSTableView }.first)
        try #require(table.numberOfRows == 3)
        func preview() -> PDFView? { subviews(content).compactMap { $0 as? PDFView }.first }
        func shade() -> Double? {
            guard let page = preview()?.currentPage,
                  let pixels = page.thumbnail(of: .init(width: 50, height: 50), for: .mediaBox).tiffRepresentation,
                  let rep = NSBitmapImageRep(data: pixels),
                  let color = rep.colorAt(x: rep.pixelsWide / 2, y: rep.pixelsHigh / 2)?.usingColorSpace(.deviceGray) else { return nil }
            return color.whiteComponent
        }
        for (row, lightFirst) in [(0, true), (1, false)] {
            table.selectRowIndexes(IndexSet(integer: row), byExtendingSelection: false)
            for _ in 0..<100 {
                if let gray = shade(), lightFirst ? gray > 0.65 : gray < 0.4 { break }
                try await pump(sheet, ticks: 1)
            }
            let gray = try #require(shade())
            #expect(lightFirst ? gray > 0.65 : gray < 0.4)
            #expect(preview()?.document?.pageCount == 2)
        }
        let viewer = try #require(preview())
        let doc = try #require(viewer.document)
        viewer.go(to: try #require(doc.page(at: 1)))
        try await pump(sheet)
        let rear = try #require(shade())
        try #require(rear > 0.65)
        // Một lô khác vừa cập nhật trong lúc người dùng đang đối chiếu mặt sau.
        var unrelated = Batch(name: "24.12.34pm")
        let page = PageRecord(file: "fake.pdf", width: 120, height: 160)
        unrelated.cases = (0..<4000).map { i in
            var record = CaseRecord()
            record.serialStatus = .confirmed
            record.serial = Serial(String(format: "XA %08d", i))
            record.gtPages = [page]
            return record
        }
        model.batches.append(unrelated)
        try await pump(sheet, ticks: 25)
        let afterUpdate = try #require(shade())
        #expect(afterUpdate > 0.65, "Đang xem mặt sau thì thay đổi ở lô khác đưa về mặt trước")
        table.selectRowIndexes(IndexSet(integer: 2), byExtendingSelection: false)
        try await pump(sheet, ticks: 25)
        #expect(preview()?.document == nil)
        let buttons = try controls(in: sheet)
        let copy = try #require(buttons.first { $0.title == "Dùng GT" && $0.role == "AXButton" })
        func submit() throws {
            let key = try #require(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0,
                                                   windowNumber: sheet.windowNumber, context: nil, characters: "\r",
                                                   charactersIgnoringModifiers: "\r", isARepeat: false, keyCode: 36))
            _ = sheet.performKeyEquivalent(with: key)
        }
        let enabled = copy.node.isAccessibilityEnabled?() == true
        #expect(!enabled, "Nguồn báo không mở được nhưng vẫn cho chép")
        try submit()
        await model.finishReceiving()
        try await pump(window)
        let final = try await model.store.batch(dest.id)
        try #require(final == original)
        #expect(try await model.store.batch(lot.id) == other)
        // Sau khi xem lỗi, chọn lại hàng hợp lệ trong chính cửa sổ này và chép đủ hai trang.
        table.selectRowIndexes(IndexSet(integer: 1), byExtendingSelection: false)
        for _ in 0..<100 {
            if let gray = shade(), gray < 0.4 { break }
            try await pump(sheet, ticks: 1)
        }
        let validControls = try controls(in: sheet)
        let validCopy = try #require(validControls.first { $0.title == "Dùng GT" && $0.role == "AXButton" })
        try #require(validCopy.node.isAccessibilityEnabled?() == true)
        try submit()
        try await pump(window)
        await model.finishReceiving()
        let recovered = try await model.store.batch(dest.id)
        let gt = try #require(recovered.cases.first?.gtPages)
        try #require(gt.count == 2)
        #expect(recovered.revision == original.revision + 1)
        for (page, expected) in zip(gt, [dark.data, light.data]) {
            let url = await model.store.pageURL(batchID: dest.id, page: page)
            #expect(try Data(contentsOf: url) == expected)
        }
        #expect(try await model.store.batch(lot.id) == other)
    }

    @Test func nativePickerCopiesOnlyTheExplicitlyChosenOlderGT() async throws {
        let model = try await model()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let current = try await model.store.createBatch(name: "8.11.31pm")
        let old = try await model.store.createBatch(name: "7.11.31am")
        let dark = try jpeg(0.15), light = try jpeg(0.8)
        let darkPage = PagePayload(jpeg: dark, width: 120, height: 160)
        let lightPage = PagePayload(jpeg: light, width: 120, height: 160)
        func makeGT(_ batchID: UUID, _ name: String, _ pages: [PagePayload]) async throws -> UUID {
            let id = try await model.store.commit(pages: pages, to: .newCaseFromGT(batchID: batchID)).caseID
            _ = try await model.store.setSerial(batchID: batchID, caseID: id, serial: Serial(name), status: .confirmed)
            return id
        }
        let olderID = try await makeGT(old.id, "AB 123456", [lightPage, lightPage])
        _ = try await makeGT(current.id, "AB 123456", [darkPage])
        for n in 1...32 { _ = try await makeGT(current.id, String(format: "KH %08d", n), [darkPage]) }
        let target = try await model.store.commit(pages: [darkPage], to: .newCase(batchID: current.id)).caseID
        _ = try await model.store.setSerial(batchID: current.id, caseID: target, serial: Serial("XY 555555"), status: .confirmed)
        await model.reload()
        model.selection = .batch(current.id); model.selectedCase = target; model.viewedKind = .gt
        let before = try await model.store.batch(current.id), sourceBefore = try await model.store.batch(old.id)
        let host = NSHostingController(rootView: ContentView().environmentObject(model).environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared).frame(minWidth: 1180, minHeight: 620))
        let window = NSWindow(contentRect: NSRect(x: 10, y: 10, width: 1280, height: 780),
                              styleMask: [.titled, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.contentViewController = host
        window.alphaValue = 0; window.ignoresMouseEvents = true; window.isReleasedWhenClosed = false
        window.orderBack(nil)
        defer { window.orderOut(nil); model.selection = nil }
        try await pump(window)

        func search(_ query: String, in sheet: NSWindow) async throws {
            let content = try #require(sheet.contentView)
            let field = try #require(subviews(content).compactMap { $0 as? NSTextField }
                .first { $0.placeholderString == "Tìm seri hoặc tên lô đang làm" })
            try #require(sheet.makeFirstResponder(field))
            let editor = try #require(field.currentEditor() as? NSTextView)
            editor.selectAll(nil)
            if query.isEmpty { editor.deleteBackward(nil) } else { editor.insertText(query, replacementRange: editor.selectedRange()) }
            try await pump(sheet)
        }
        func button(_ title: String, in sheet: NSWindow) throws -> AnyObject {
            let buttons = try controls(in: sheet)
            let button = try #require(buttons.first { $0.title == title && $0.role == "AXButton" }, "Tìm \(title), đang hiện \(buttons.map(\.title))")
            return button.node
        }
        func press(_ title: String, in sheet: NSWindow) throws {
            let control = try button(title, in: sheet)
            try #require(control.accessibilityPerformPress?() == true)
        }
        func list(_ sheet: NSWindow) throws -> NSTableView {
            let content = try #require(sheet.contentView)
            return try #require(subviews(content).compactMap { $0 as? NSTableView }.first)
        }

        let cancel = try await openFinder(window)
        try await search("AB 123456", in: cancel)
        let inactive = try button("Dùng GT", in: cancel)
        #expect(inactive.isAccessibilityEnabled?() == false)
        let firstList = try list(cancel)
        #expect(firstList.numberOfRows == 2)
        firstList.selectRowIndexes(IndexSet(integer: 1), byExtendingSelection: false)
        try await pump(cancel)
        try await search("7.11.31", in: cancel)
        #expect(try list(cancel).selectedRow == -1, "Đổi từ khóa phải chọn lại nguồn")
        let afterSearch = try button("Dùng GT", in: cancel)
        #expect(afterSearch.isAccessibilityEnabled?() == false)
        try press("Hủy", in: cancel)
        try await pump(window)
        #expect(try await model.store.batch(current.id) == before)
        #expect(try await model.store.batch(old.id) == sourceBefore)

        let sheet = try await openFinder(window)
        try await search("ab123456-gt.pdf", in: sheet)
        let rows = try list(sheet)
        try #require(rows.numberOfRows == 2)
        rows.selectRowIndexes(IndexSet(integer: 1), byExtendingSelection: false)
        try await pump(sheet)
        try press("Dùng GT", in: sheet)
        await model.finishReceiving()
        try await pump(window)
        let after = try await model.store.batch(current.id)
        let copied = try #require(after.cases.first { $0.id == target })
        #expect(copied.gtCopiedFrom == olderID && copied.gtPages.count == 2)
        #expect(model.currentCase?.id == target && model.viewedKind == .gt)
        #expect(model.gtSourceName(olderID) == "AB 123456 (lô 7.11.31am)")
        #expect(after.revision == before.revision + 1)
        for page in copied.gtPages {
            let url = await model.store.pageURL(batchID: current.id, page: page)
            #expect(try Data(contentsOf: url) == light)
        }
        #expect(try await model.store.batch(old.id) == sourceBefore)
    }
}
