import CoreGraphics
import ImageIO
import Testing
@testable import SmartDocCore

/// Sổ cũ quét mặt ngoài: trang sau có khung "người được cấp giấy chứng nhận ... cần chú ý" nằm cạnh bìa.
/// Lời dặn nhắc tới diện tích thửa đất, mục đích, thời hạn sử dụng, nhưng không làm bìa thành trang nội dung.
@Suite struct NoticeZoneRuleTests {
    private func line(_ text: String, x: CGFloat, y: CGFloat, width: CGFloat = 0.35, height: CGFloat = 0.02,
                      upright: Bool = true) -> ReadLine {
        ReadLine(text: text, box: CGRect(x: x, y: y, width: width, height: height), isUpright: upright)
    }

    private let heading = "NGƯỜI ĐƯỢC CẤP GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT CẦN CHÚ Ý :"
    private let advice = ["có thay đổi về hình dạng, kích thước, diện tích thửa đất; chuyển mục đích sử dụng đất; có",
                          "thay đổi thời hạn sử dụng đất; chuyển đổi từ hình thức Nhà nước cho thuê đất sang hình"]

    private func markers(_ lines: [ReadLine], orientation: CGImagePropertyOrientation = .up) -> Set<String> {
        let zones = CoverCheck.noticeZones(lines.map { .init(orientation: orientation, line: $0) })
        return CoverCheck.markers(in: lines, orientation: orientation, excluding: zones)
    }

    @Test func adviceUnderTheHeadingIsIgnored() {
        let lines = [line(heading, x: 0.09, y: 0.37)] + advice.enumerated().map { line($1, x: 0.08, y: 0.27 - 0.02 * CGFloat($0)) }
        #expect(markers(lines).isEmpty)
        // Không có tiêu đề thì chính các dòng đó vẫn là dấu hiệu, như trước.
        #expect(markers(Array(lines.dropFirst())).count >= CoverCheck.minMarkers)
    }

    @Test func labelsOutsideTheNoticeStillCount() {
        let notice = [line(heading, x: 0.09, y: 0.37), line(advice[0], x: 0.08, y: 0.27)]
        // Cột bên kia và phần trên tiêu đề vẫn được đếm.
        let beside = [line("Thửa đất số: 12, tờ bản đồ số: 34", x: 0.6, y: 0.2, width: 0.3)]
        let above = [line("Diện tích: 100 m2", x: 0.1, y: 0.6), line("Mục đích sử dụng: đất ở", x: 0.1, y: 0.55)]
        #expect(markers(notice + beside) == ["thua dat", "to ban do"])
        #expect(markers(notice + above) == ["dien tich", "muc dich su dung"])
    }

    @Test func onlyAnUprightHeadingMarksTheNotice() {
        let lines = [line(heading, x: 0.09, y: 0.37, upright: false), line(advice[0], x: 0.08, y: 0.27)]
        #expect(markers(lines).count >= CoverCheck.minMarkers)
    }

    @Test func zoneFoundInOneOrientationCoversLinesReadInAnother() {
        let zones = CoverCheck.noticeZones([.init(orientation: .up, line: line(heading, x: 0.09, y: 0.37))])
        // Cùng dòng lời dặn ở (0.08, 0.27) trên ảnh gốc, đọc theo chiều .left, .right và .down.
        let left = line(advice[0], x: 0.71, y: 0.08, width: 0.02, height: 0.35, upright: false)
        let right = line(advice[0], x: 0.27, y: 0.57, width: 0.02, height: 0.35, upright: false)
        let down = line(advice[0], x: 0.57, y: 0.71, upright: false)
        for (orientation, read) in [(CGImagePropertyOrientation.left, left), (.right, right), (.down, down)] {
            #expect(CoverCheck.markers(in: [read], orientation: orientation, excluding: zones).isEmpty, "\(orientation.rawValue)")
        }
    }
}

/// Chạy Vision thật trên ảnh giả, mã và chữ đều hư cấu.
@Suite(.serialized) struct NoticePageReadingTests {
    private typealias Text = FakeCover.Text

    /// Mặt ngoài sổ cũ: trang sau có khung lời dặn ở bên trái, bìa có số ở góc dưới phải.
    private static func outerSpread(heading: Bool) -> CGImage {
        let notice = [Text(value: "1. Khi có thay đổi về diện tích thửa đất,", x: 200, y: 900, size: 36),
                      Text(value: "chuyển mục đích sử dụng đất, thay đổi", x: 200, y: 845, size: 36),
                      Text(value: "thời hạn sử dụng đất phải đăng ký.", x: 200, y: 790, size: 36)]
        let title = Text(value: "NGƯỜI ĐƯỢC CẤP GIẤY CHỨNG NHẬN CẦN CHÚ Ý:", x: 220, y: 1000, size: 38, bold: true)
        let cover = [Text(value: "GIẤY CHỨNG NHẬN", x: 2050, y: 1350, size: 72, bold: true),
                     Text(value: "QUYỀN SỬ DỤNG ĐẤT", x: 2100, y: 1240, size: 56),
                     Text(value: "Số AB 012345", x: 2350, y: 400, size: 56)]
        return FakeCover.page(width: 3400, height: 2400, background: (0.97, 0.93, 0.88),
                              texts: (heading ? [title] : []) + notice + cover, qr: false)
    }

    @Test func coverBesideTheNoticeIsNamed() {
        let reading = SerialReader().read(image: Self.outerSpread(heading: true))
        #expect(!reading.isContentPage, "\(reading.contentMarkers)")
        #expect(reading.status == .auto && reading.serial == Serial("AB 012345"), "\(reading.status) \(reading.candidates)")
    }

    @Test func sameAdviceWithoutTheHeadingStillBlocksTheName() {
        let reading = SerialReader().read(image: Self.outerSpread(heading: false))
        #expect(reading.isContentPage)
        #expect(reading.status == .missing && reading.serial == nil)
    }
}
