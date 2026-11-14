import SmartDocCore
import SwiftUI

/// Hồ sơ quét kèm lô của nó, cho danh sách trộn nhiều lô (`DebugTour` chọn hồ sơ thứ n mới nhất).
struct RecentCase: Identifiable {
    let batch: Batch
    let record: CaseRecord

    var id: UUID { record.id }
    var route: LotCaseRoute { LotCaseRoute(batchID: batch.id, caseID: record.id) }

    /// Hồ sơ quét mới nhất trong mọi lô quét, mới nhất trước.
    static func newest(in lots: [Batch], limit: Int) -> [RecentCase] {
        let all = lots.flatMap { lot in lot.cases.map { RecentCase(batch: lot, record: $0) } }
        return Array(all.sorted { $0.record.createdAt > $1.record.createdAt }.prefix(limit))
    }
}

/// "13/11/26 09:12 · ▢ 3": ngày giờ tạo và số trang, chữ nhỏ màu phụ.
struct DateAndPages: View {
    let date: Date
    let pages: Int
    var font: Font = .subheadline

    private static let format: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "dd/MM/yy HH:mm"
        return formatter
    }()

    var body: some View {
        HStack(spacing: 5) {
            Text(Self.format.string(from: date))
            Text("·")
            HStack(spacing: 2) {
                Image(systemName: "doc")
                    .imageScale(.small)
                Text("\(pages)")
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("\(pages) trang")
        }
        .font(font)
        .monospacedDigit()
        .foregroundStyle(.secondary)
        .lineLimit(1)
    }
}

/// Ô ảnh vuông của một hồ sơ: trang đầu vừa khít trong ô, chưa có trang thì biểu tượng `placeholder`.
struct DocThumb: View {
    let batchID: UUID
    let page: PageRecord?
    var placeholder = "doc"

    @ScaledMetric(relativeTo: .body) private var side: CGFloat = 56

    var body: some View {
        let length = min(side, 76)
        RoundedRectangle(cornerRadius: 8, style: .continuous)
            .fill(Color(.tertiarySystemFill))
            .overlay {
                if let page {
                    ThumbnailView(batchID: batchID, page: page, maxPixel: 220)
                        .padding(4)
                } else {
                    Image(systemName: placeholder)
                        .font(.title2)
                        .foregroundStyle(.secondary)
                }
            }
            .frame(width: length, height: length)
            .accessibilityHidden(true)
    }
}
