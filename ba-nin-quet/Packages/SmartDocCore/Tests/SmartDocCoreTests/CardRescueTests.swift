import CoreGraphics
import Foundation
@testable import SmartDocCore
import Testing

/// Ca khó trên ảnh thật 14/11/2026 (người dùng 15/11/2026: "fix hết cả những ca khó nhất đi"): thẻ căn cước đặt trên trang
/// GCN hồng chữ đỏ lớn, thẻ hiện trên màn hình điện thoại, trang GCN ở mép bàn bị sổ đè một góc. Mọi chữ, số dưới đây là hư cấu.
@Suite(.serialized) struct CardRescueTests {
    private static func quad(_ points: [(CGFloat, CGFloat)]) -> CropQuad {
        CropQuad(topLeft: CGPoint(x: points[0].0, y: points[0].1), topRight: CGPoint(x: points[1].0, y: points[1].1),
                 bottomRight: CGPoint(x: points[2].0, y: points[2].1), bottomLeft: CGPoint(x: points[3].0, y: points[3].1))
    }

    /// Hình chữ nhật thẳng giữa khung đứng 3024 × 4032, rộng `width` (phần khung), tỉ lệ cạnh thật `aspect` (ngang dài hơn).
    private static func rectangle(width: CGFloat, aspect: CGFloat, centerY: CGFloat = 0.5) -> CropQuad {
        let height = width * 3024 / 4032 / aspect
        let x0 = 0.5 - width / 2, x1 = 0.5 + width / 2, y0 = centerY - height / 2, y1 = centerY + height / 2
        return quad([(x0, y1), (x1, y1), (x1, y0), (x0, y0)])
    }

    private static let size = CGSize(width: 3024, height: 4032)

    /// Chữ riêng của thẻ căn cước (hai mặt, mẫu cũ và mẫu 2024) nhận ra dù có dấu, viết thường hay dính liền; chữ của trang
    /// GCN thì không, kể cả quốc hiệu có trên cả hai.
    @Test func citizenCardWordsAreRecognised() {
        for text in ["CĂN CƯỚC CÔNG DÂN", "căn cước", "IDVNM0000000000000000000000<<1", "BỘ CÔNG AN", "Đặc điểm nhân dạng",
                     "Nơi thường trú / Place of residence", "Citizen Identity Card", "Ngón trỏ trái", "Quê quán"] {
            #expect(CardRescue.containsMarker(text), "\(text)")
        }
        for text in ["GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Độc lập - Tự do - Hạnh phúc",
                     "Thửa đất số 12, tờ bản đồ số 3", "Người sử dụng đất", ""] {
            #expect(!CardRescue.containsMarker(text), "\(text)")
        }
    }

    /// Chỉ tứ giác có khổ thẻ ID-1 (đo trên ảnh thật 1,54–1,72), nằm trọn trong khung, mới là tấm thẻ: trang A4 / GCN (1,41)
    /// và dải dẹt như màn hình điện thoại (2,1) thì không.
    @Test func onlyAnIdOneShapeLyingInTheFrameIsACard() {
        #expect(CardRescue.isCard(Self.rectangle(width: 0.6, aspect: 1.586), size: Self.size))
        #expect(CardRescue.isCard(Self.rectangle(width: 0.5, aspect: 1.7), size: Self.size))
        #expect(!CardRescue.isCard(Self.rectangle(width: 0.6, aspect: 1.414), size: Self.size))
        #expect(!CardRescue.isCard(Self.rectangle(width: 0.4, aspect: 2.1), size: Self.size))
        #expect(!CardRescue.isCard(Self.rectangle(width: 0.999, aspect: 1.586), size: Self.size), "chạm mép khung")
    }

    /// Gợi ý chạm mép khung kéo chéo một góc (trang GCN bị sổ đè): tờ giấy bên trong gần cỡ nó thay làm gợi ý; khối nội dung
    /// nhỏ hơn hẳn (bảng, khung chữ) hay chính gợi ý cũ thì không.
    @Test func aSheetInsideAWedgeReplacesIt() {
        let wedge = Self.quad([(0.25, 0.79), (0.83, 0.995), (0.99, 0.03), (0.09, 0.05)])
        let sheet = Self.quad([(0.23, 0.79), (0.95, 0.8), (0.98, 0.04), (0.09, 0.055)])
        let block = Self.quad([(0.35, 0.6), (0.7, 0.6), (0.7, 0.3), (0.35, 0.3)])
        #expect(DocumentCrop.innerSheet(of: wedge, among: [block, sheet, wedge], edgesClear: { _ in true }) == sheet)
        #expect(DocumentCrop.innerSheet(of: wedge, among: [block, wedge], edgesClear: { _ in true }) == nil)
        #expect(DocumentCrop.innerSheet(of: wedge, among: [sheet], edgesClear: { _ in false }) == nil, "mép không rõ")
    }

    /// Tấm thẻ đặt nghiêng trên trang GCN hồng in chữ đỏ, chữ đen dày, trang tràn ra ngoài khung: cắt đúng tấm thẻ; ảnh chụp
    /// bằng app ra trang thẻ đã cắt kèm ảnh gốc.
    @Test func cardLyingOnAPinkCertificatePageIsCut() throws {
        let c = HardScene.canvas(3024, 4032, (0.95, 0.78, 0.8))
        for row in 0..<9 {
            HardScene.write("GIAY CHUNG NHAN QUYEN SU DUNG DAT", at: CGPoint(x: 60, y: 3900 - CGFloat(row) * 430), size: 150,
                            ink: (0.85, 0.2, 0.2), on: c)
            HardScene.write("Nguoi su dung dat, chu so huu nha o", at: CGPoint(x: 60, y: 3700 - CGFloat(row) * 430), size: 90, on: c)
        }
        let card = HardScene.place(HardScene.cardFront(), center: CGPoint(x: 1512, y: 2000), width: 1700, angle: 6, corner: 60, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(HardScene.matches(analysis.quad, card, in: decoded), "\(String(describing: analysis.reason))")
        let page = try ScanImport.phonePayload(fromImage: FakeDesk.jpeg(c.makeImage()!))
        #expect(page.crop == .cropped)
        #expect(page.original != nil)
    }
}
