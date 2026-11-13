import AppKit
import PDFKit
import SwiftUI
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Mở cửa sổ ẩn nên phải chạy riêng
/// một tiến trình: cửa sổ thứ hai trong cùng tiến trình làm vòng lặp chính của AppKit dừng giữa chừng. Dùng lại phần dựng
/// mẫu thử của `AppPrintAndOrderTests`.
@Suite(.serialized) struct AppPageToolbarWidthTests {
    private let base = AppPrintAndOrderTests()

    /// Cột chi tiết hẹp lại (cửa sổ nhỏ nhất, kéo rộng cột giữa): hàng nút dưới trang bớt số trang rồi bớt Đưa lên trang 1,
    /// các nút còn lại vẫn nằm trọn trong cột thay vì bị cắt hai mép.
    @MainActor @Test func narrowDetailColumnKeepsThePageButtonsInside() async throws {
        let model = try await base.prepare()
        let data = try await base.fixture(model, name: "hang-nut-hep")
        let window = try await base.openWindow(model, width: 1180, height: 672)
        defer { window.orderOut(nil) }
        model.selectedCase = data.first
        model.viewedKind = .gt
        try await base.awaitShown(window, index: 0, gray: 0.1)
        let content = try #require(window.contentView)
        let splits = base.subviews(of: content).compactMap { $0 as? NSSplitView }
        let split = try #require(splits.first(where: { $0.arrangedSubviews.count == 3 }))

        var seen: [(detail: CGFloat, counter: Bool, toFront: Bool)] = []
        for target in [CGFloat(560), 500, 470, 450, 435] {
            split.setPosition(split.bounds.width - target - split.dividerThickness, ofDividerAt: 1)
            try await base.pump(window, ticks: 15)
            let detail = split.arrangedSubviews[2]
            let column = window.convertToScreen(detail.convert(detail.bounds, to: nil))
            for label in ["Xoay", "Lên trước", "Xuống sau", "Chuyển sang GCN", "Xóa hồ sơ", "Trang sau"] {
                let node = try base.control(named: label, in: window)
                let frame = (node?.accessibilityFrame?() as NSRect?) ?? .zero
                #expect(node != nil, "Thiếu nút \(label) khi cột chi tiết rộng \(detail.frame.width)")
                #expect(column.insetBy(dx: -1, dy: -1).contains(frame), "\(label) tràn khỏi cột chi tiết rộng \(detail.frame.width): \(frame) ngoài \(column)")
            }
            let counter = try base.control(named: "Trang 1/2", in: window) != nil
            let toFront = try base.control(named: "Đưa lên trang 1", in: window) != nil
            seen.append((detail.frame.width, counter, toFront))
        }
        print("hang nut:", seen.map { "\(Int($0.detail)) so trang=\($0.counter) trang1=\($0.toFront)" }.joined(separator: ", "))
        // Rộng thì đủ cả, hẹp dần thì bớt số trang trước rồi mới tới nút.
        #expect(seen.first?.counter == true && seen.first?.toFront == true)
        #expect(seen.contains { !$0.counter && $0.toFront })
        #expect(seen.allSatisfy { $0.counter == false || $0.toFront == true })
        model.selection = nil
    }
}
