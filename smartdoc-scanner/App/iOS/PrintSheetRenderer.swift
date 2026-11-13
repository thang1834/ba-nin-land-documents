import CoreGraphics
import UIKit

/// Vẽ từng tờ của bản in (PDF của `PrintComposer`) lên giấy đúng cỡ thật. Đưa thẳng file PDF cho hộp in thì iOS co tờ vào
/// vùng in được của máy in, nên thẻ căn cước ra nhỏ hơn thẻ thật; ở đây tờ A4 nằm đúng tờ giấy A4 như bản Mac in không co
/// giãn. Tờ ngang (trang GCN nằm ngang) xoay theo giấy dọc. Giấy nhỏ hơn tờ (Letter) thì thu vừa giấy, ở giữa.
final class PrintSheetRenderer: UIPrintPageRenderer {
    private let document: CGPDFDocument

    init(document: CGPDFDocument) {
        self.document = document
        super.init()
    }

    override var numberOfPages: Int { document.numberOfPages }

    override func drawPage(at pageIndex: Int, in printableRect: CGRect) {
        guard let page = document.page(at: pageIndex + 1), let context = UIGraphicsGetCurrentContext() else { return }
        let media = page.getBoxRect(.mediaBox)
        let fit = Self.fit(sheet: media.size, paper: paperRect.size)
        context.saveGState()
        context.translateBy(x: paperRect.minX + fit.frame.minX, y: paperRect.minY + fit.frame.minY)
        context.scaleBy(x: fit.scale, y: fit.scale)
        // Giấy in có gốc trên trái, trang PDF có gốc dưới trái.
        context.translateBy(x: 0, y: fit.frame.height / fit.scale)
        context.scaleBy(x: 1, y: -1)
        if fit.rotated {
            // Quay ngược chiều kim đồng hồ: đầu tờ ngang nằm bên trái giấy dọc.
            context.translateBy(x: media.height, y: 0)
            context.rotate(by: .pi / 2)
        }
        context.translateBy(x: -media.minX, y: -media.minY)
        context.drawPDFPage(page)
        context.restoreGState()
    }

    /// Chỗ đặt tờ trên giấy: có xoay không, tỷ lệ (1 là đúng cỡ thật) và khung trên giấy, gốc trên trái.
    struct Fit: Equatable {
        let rotated: Bool
        let scale: CGFloat
        let frame: CGRect
    }

    static func fit(sheet: CGSize, paper: CGSize) -> Fit {
        guard sheet.width > 0, sheet.height > 0, paper.width > 0, paper.height > 0 else {
            return Fit(rotated: false, scale: 1, frame: CGRect(origin: .zero, size: sheet))
        }
        let rotated = (sheet.width > sheet.height) != (paper.width > paper.height)
        let size = rotated ? CGSize(width: sheet.height, height: sheet.width) : sheet
        // A4 của máy in tính ra 595,2 × 841,8 điểm, lệch tờ dựng chưa tới một phần nghìn: coi là vừa, giữ đúng cỡ thật.
        let shrink = min(paper.width / size.width, paper.height / size.height)
        let scale = shrink >= 0.995 ? 1 : shrink
        let shown = CGSize(width: size.width * scale, height: size.height * scale)
        let frame = CGRect(x: (paper.width - shown.width) / 2, y: (paper.height - shown.height) / 2,
                           width: shown.width, height: shown.height)
        return Fit(rotated: rotated, scale: scale, frame: frame)
    }
}
