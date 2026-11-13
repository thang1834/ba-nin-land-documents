import SmartDocCore
import SwiftUI

/// Kết quả tìm hồ sơ trong mọi lô quét theo seri, tên file hay tên người trên giấy tờ. Chạm một hồ sơ để mở.
struct SearchResultsView: View {
    let query: String

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var names = PhoneHolderNames.shared

    var body: some View {
        let hits = model.searchCases(query, names: names)
        List {
            Section {
                ForEach(hits) { hit in
                    if let record = model.record(hit.batchID, hit.caseID) {
                        NavigationLink(value: LotCaseRoute(batchID: hit.batchID, caseID: hit.caseID)) {
                            SearchCaseRow(hit: hit, record: record)
                        }
                    }
                }
            } footer: {
                // Giấy tờ cũ chưa đọc xong tên thì chưa tìm được theo tên: nói ra để không tưởng là không có.
                if names.pending > 0, !hits.isEmpty { pendingNote }
            }
        }
        .listStyle(.insetGrouped)
        .overlay {
            if hits.isEmpty {
                ContentUnavailableView {
                    Label("Không tìm thấy hồ sơ", systemImage: "magnifyingglass")
                } description: {
                    if names.pending > 0 { pendingNote }
                }
            }
        }
    }

    private var pendingNote: Text {
        Text("Đang đọc tên người, còn \(names.pending) giấy tờ")
    }
}

/// Một hồ sơ tìm được: ảnh bìa, tên, tên người trên giấy tờ, lô và số trang.
private struct SearchCaseRow: View {
    let hit: CaseSearchHit
    let record: CaseRecord

    var body: some View {
        HStack(spacing: 12) {
            CaseRowThumbnail(batchID: hit.batchID, record: record)
            VStack(alignment: .leading, spacing: 3) {
                Text(record.displayName)
                    .font(.body.weight(.medium))
                    .monospacedDigit()
                    .lineLimit(1)
                if !hit.names.isEmpty {
                    Text(hit.names.joined(separator: ", "))
                        .font(.subheadline)
                        .lineLimit(1)
                }
                Text("Lô \(hit.lotName) · GCN \(record.gcnPages.count) · GT \(record.gtPages.count)")
                    .font(.subheadline)
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}
