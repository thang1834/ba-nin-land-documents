import SmartDocCore
import SwiftUI

/// Hồ sơ quét kèm lô của nó, cho danh sách trộn nhiều lô (Gần đây ở Trang chủ).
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

/// Dòng hồ sơ kiểu CamScanner: ảnh vuông, tên đậm, rồi việc cần làm (màu cam) hay tên người trên giấy tờ, rồi "ngày giờ ·
/// số trang"; vòng quay khi đang đọc seri.
struct RecentCaseRow: View {
    let batchID: UUID
    let record: CaseRecord
    let reading: Bool
    let needsReview: Bool

    /// Tên người đọc xong ở nền thì dòng tự hiện tên.
    @ObservedObject private var names = PhoneHolderNames.shared

    var body: some View {
        let review = needsReview && !reading
        let holder = review ? nil : holderName(record)
        HStack(spacing: 12) {
            DocThumb(batchID: batchID, page: record.gcnPages.first ?? record.gtPages.first, placeholder: "doc")
            VStack(alignment: .leading, spacing: 3) {
                Text(record.displayName)
                    .font(.body.weight(.semibold))
                    .monospacedDigit()
                    .lineLimit(1)
                if review {
                    ReviewNote(text: ReviewReason.scan(record))
                } else if let holder {
                    Text(holder)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                DateAndPages(date: record.createdAt, pages: record.gcnPages.count + record.gtPages.count,
                             font: review || holder != nil ? .footnote : .subheadline)
            }
            Spacer(minLength: 8)
            if reading {
                ProgressView()
                    .accessibilityLabel("Đang đọc số seri")
            }
        }
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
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
