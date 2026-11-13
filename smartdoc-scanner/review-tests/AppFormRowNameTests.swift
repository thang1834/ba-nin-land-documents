import AppKit
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process; cần `AppLandFormSupport.swift`.
///
/// Dòng đơn trong danh sách: họ tên người kê khai nằm dưới mã, đọc được đủ chữ và mọi tên bắt đầu cùng một chỗ dù mã dài ngắn
/// khác nhau (lỗi cũ: tên đứng cạnh mã nên bị cắt "Nguyễn Văn…" và lệch theo độ dài mã). Họ tên app tự điền từ bản quét
/// (chữ in trên thẻ, phiếu kê thửa) viết hoa chữ cái đầu mỗi tiếng. Đo trên cửa sổ chính thật, ẩn và không lấy focus.
@MainActor
@Suite(.serialized)
struct AppFormRowNameTests {
    private func openWindow(_ model: AppModel) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1180, height: 780)
        let window = LandFormHiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                          backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.appearance = NSAppearance(named: .aqua)
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await LandFormBed.settle(window, ticks: 40)
        return window
    }

    /// Danh sách hồ sơ ở cột giữa: bảng đầu tiên nằm bên phải thanh bên.
    private func caseTable(_ window: NSWindow) throws -> NSTableView {
        let content = try #require(window.contentView)
        return try #require(LandFormBed.subviews(of: content).compactMap { $0 as? NSTableView }
            .first { $0.convert($0.bounds, to: nil).minX > 100 })
    }

    /// Chữ tĩnh trong các dòng của bảng, khung đổi về tọa độ của bảng (gốc trên trái).
    private func texts(in table: NSTableView) -> [(text: String, box: CGRect)] {
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        var out: [(String, CGRect)] = []
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 30 else { return }
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            let role = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue ?? ""
            if role == "AXStaticText", let text = value ?? node.accessibilityLabel?(), let screen = node.accessibilityFrame?() as NSRect?,
               !screen.isEmpty, let window = table.window {
                let inWindow = window.convertFromScreen(screen)
                let local = table.convert(inWindow, from: nil)
                out.append((text, local))
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        for row in 0..<table.numberOfRows {
            if let view = table.rowView(atRow: row, makeIfNecessary: false) { walk(view, 0) }
        }
        return out
    }

    private static let names = ["Nguyễn Thị Thanh Hương Mẫu", "Vũ Văn Mẫu", "Ngô Đình Bình Mẫu"]

    @Test func namesSitUnderTheirCodesInFullAndLineUp() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "ten-duoi-ma")
        // Mã dài ngắn khác nhau: tờ 7 thửa 9 ngắn nhất, tờ 246 thửa 1238 dài nhất.
        for (name, (sheet, number)) in zip(Self.names, [("45", "123"), ("7", "9"), ("246", "1238")]) {
            var form = LandFormBed.filledForm()
            form.form.fullName = name
            form.form.parcel.sheet = sheet
            form.form.parcel.number = number
            _ = try await LandFormBed.addCase(model, batch: batch.id, form: form)
        }
        // Đơn mới chưa gõ gì: một dòng chữ, vẫn cao bằng các dòng hai tầng.
        _ = try await LandFormBed.addCase(model, batch: batch.id)
        model.selection = .batch(batch.id)
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        if let shot = ProcessInfo.processInfo.environment["FORMROW_SHOT"] {
            try LandFormBed.snapshot(window, to: URL(fileURLWithPath: shot))
        }

        let table = try caseTable(window)
        #expect(table.numberOfRows == 4)
        let heights = (0..<table.numberOfRows).map { table.rect(ofRow: $0).height }
        let expected = DocumentList<EmptyView, EmptyView>.formRowHeight
        #expect(heights.allSatisfy { abs($0 - expected) < 0.5 },
                "mọi dòng đơn cao đúng \(expected) pt (nội dung không cao hơn mức tối thiểu, dòng thêm sau không lệch): \(heights)")

        let found = texts(in: table)
        let font = NSFont.preferredFont(forTextStyle: .callout)
        var starts: [CGFloat] = []
        for name in Self.names {
            let box = try #require(found.first { $0.text == name }?.box, "không thấy tên \(name) trong danh sách: \(found.map(\.text))")
            let full = (name as NSString).size(withAttributes: [.font: font]).width
            #expect(box.width >= full - 1, "\(name): rộng \(box.width) pt, cần \(full) pt để không bị cắt")
            let code = found.filter { $0.text.hasPrefix("CHUACOGIAY_") && abs($0.box.minX - box.minX) < 1 }
                .first { $0.box.maxY <= box.minY + 1 && box.minY - $0.box.maxY < 6 }
            #expect(code != nil, "\(name) nằm ngay dưới mã của đơn, cùng mép trái")
            starts.append(box.minX)
        }
        #expect((starts.max() ?? 0) - (starts.min() ?? 0) < 1, "các tên thẳng hàng: \(starts)")
    }

    @Test func capitalNamesReadFromACardAreFilledWithCapitalInitials() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "the-in-hoa")
        let id = try await LandFormBed.addCase(model, batch: batch.id)
        LandFormDrafts.saveDelay = .milliseconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        // Chữ in trên thẻ đọc bằng Vision: in hoa toàn bộ, chưa có số.
        LandFormLink.readCardInfo = { _ in CitizenCardInfo(number: "", fullName: "VŨ  TRÍ MẪU", source: .text) }
        defer { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }
        let front = await LandFormLink.shared.receive(.front, LandFormBed.cardPhoto("MAT TRUOC"))
        #expect(front.ok, "\(front.message)")
        #expect(draft.record.form.fullName == "Vũ Trí Mẫu")
        #expect(LandFormLink.shared.state.name == "Vũ Trí Mẫu", "điện thoại cũng thấy tên đã viết hoa chữ đầu")
        try await LandFormBed.wait("ghi họ tên từ thẻ") {
            (try? await LandFormBed.stored(model, batch.id, id))?.form?.form.fullName == "Vũ Trí Mẫu"
        }
    }

    @Test func aCapitalNameOnTheSlipIsDeliveredWithCapitalInitials() async throws {
        LandFormBed.freshSettings()
        let reading = ParcelSlipReading(rows: [ParcelSlipRow(sheet: "7", number: "10", area: "300,5", note: "", unsure: false)],
                                        holderName: "TRẦN THỊ MẪU", remarks: "")
        let slip = LandFormSlipModel(reader: { _, _, _, _ in reading })
        #expect(slip.load(image: LandFormBed.slipPhoto()))
        slip.saveKey("khoa-gia")
        slip.read()
        try await LandFormBed.wait("đọc xong") { !slip.isReading }
        #expect(slip.holderName == "Trần Thị Mẫu", "tên trên phiếu hiện trong sheet đã viết hoa chữ đầu")
        LandFormDrafts.saveDelay = .seconds(3600)
        var record = CaseRecord()
        record.form = LandFormBed.tableForm(count: 1)
        record.form?.form.fullName = ""
        let draft = LandFormDraft(batchID: UUID(), record: record)
        #expect(slip.deliver(to: draft, replacing: false) == 1)
        #expect(draft.record.form.fullName == "Trần Thị Mẫu")
    }
}
