import AppKit
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chụp khu Đăng ký đất đai (khung Hồ sơ mới, dòng đơn, cột nhập, cả cửa sổ) trong cửa sổ ẩn để tự xem bố cục.
/// Chỉ chạy khi có LANDUI_SHOTS=<thư mục ảnh>. Dữ liệu hư cấu, không mở cổng mạng.
@MainActor @Suite(.serialized) struct AppLandUIShotsProbe {
    static let folder = ProcessInfo.processInfo.environment["LANDUI_SHOTS"]

    private func save(_ window: NSWindow, _ name: String) throws {
        let url = URL(fileURLWithPath: Self.folder!).appendingPathComponent("\(name).png")
        try LandFormBed.snapshot(window, to: url)
        print("ĐÃ CHỤP \(url.path)")
    }

    private func shoot<Content: View>(_ view: Content, _ name: String, width: CGFloat, height: CGFloat) async throws {
        let window = try await LandFormBed.host(view, size: NSSize(width: width, height: height))
        window.appearance = NSAppearance(named: .darkAqua)
        defer { window.orderOut(nil) }
        try await Task.sleep(for: .seconds(0.8))
        try await LandFormBed.settle(window, ticks: 10)
        try save(window, name)
    }

    @Test(.enabled(if: folder != nil)) func shots() async throws {
        let model = try await LandFormBed.prepare()
        try FileManager.default.createDirectory(atPath: Self.folder!, withIntermediateDirectories: true)
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "chup-ui")
        let multi = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 10))
        let single = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        _ = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormDraft.blank(memory: .shared))
        _ = single

        // Dòng đơn trong danh sách.
        let records = try #require(model.batches.first { $0.id == batch.id }?.cases)
        try await shoot(VStack(spacing: 0) {
            ForEach(records) { record in CaseRow(record: record).padding(.horizontal, 10).frame(height: 44); Divider() }
        }.frame(maxHeight: .infinity, alignment: .top), "dong-don-420", width: 420, height: 200)

        // Khung Hồ sơ mới khi chưa chọn đơn và khi đang chọn đơn.
        model.selectedCase = nil
        for width in [380, 520] as [CGFloat] {
            try await shoot(ScanBanner().environmentObject(model).frame(maxHeight: .infinity, alignment: .top),
                            "khung-quet-\(Int(width))", width: width, height: 150)
        }

        // Khu Quét hồ sơ: mặc định Chụp ảnh, rồi Quét tài liệu.
        let scanLot = try await model.store.createBatch(name: "lo-quet-chup")
        await model.reload()
        model.selection = .batch(scanLot.id)
        UserDefaults.standard.removeObject(forKey: ContinuityCapture.storageKey)
        try await shoot(ScanBanner().environmentObject(model).frame(maxHeight: .infinity, alignment: .top),
                        "quet-chup-anh-560", width: 560, height: 150)
        UserDefaults.standard.set("scan", forKey: ContinuityCapture.storageKey)
        try await shoot(ScanBanner().environmentObject(model).frame(maxHeight: .infinity, alignment: .top),
                        "quet-quet-tai-lieu-560", width: 560, height: 150)
        UserDefaults.standard.removeObject(forKey: ContinuityCapture.storageKey)
        model.selection = .batch(batch.id)

        // Cột nhập đơn nhiều thửa.
        model.selectedCase = multi
        try await shoot(LandFormEditorPanel(batchID: batch.id, record: try LandFormBed.record(model, batch.id, multi)),
                        "cot-nhap-420", width: 420, height: 420)

        // Cả cửa sổ.
        let view = ContentView().environmentObject(model).environmentObject(UpdateManager.shared).environmentObject(DriveManager.shared)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        for width in [1440, 1100] as [CGFloat] {
            let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: width, height: 760)
            let window = LandFormHiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                              backing: .buffered, defer: false)
            window.alphaValue = 0
            window.ignoresMouseEvents = true
            window.isReleasedWhenClosed = false
            window.appearance = NSAppearance(named: .darkAqua)
            window.contentViewController = controller
            window.setFrame(frame, display: false)
            window.orderBack(nil)
            try await Task.sleep(for: .seconds(1.5))
            try await LandFormBed.settle(window, ticks: 20)
            try save(window, "cua-so-\(Int(width))")
            window.contentViewController = nil
            window.orderOut(nil)
        }
    }
}
