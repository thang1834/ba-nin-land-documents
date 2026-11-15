import AppKit
import SmartDocCore
import SwiftUI

/// Cột ảnh trang của hồ sơ (quét và đơn), cạnh khung xem, như cột ảnh nhỏ của Preview và màn hồ sơ của bản iPhone: mọi trang của hồ
/// sơ chia GCN / GT, đánh số, trang đang xem viền màu nhấn. Liếc là biết đủ hai trang GCN, hai hay bốn mặt thẻ. Bấm là xem
/// lớn; phím mũi tên đi liền qua GCN rồi GT (`CasePager`). Kéo một trang thả lên trang khác cùng loại là đổi thứ tự, thả sang
/// loại kia là chuyển loại. Chuột phải: Xoay, Cắt lại, Quét lại, Chuyển loại, Xóa trang. Loại chưa có trang thì một ô trống,
/// bấm là xem ô đó (khung xem có nút quét, dùng GT của hồ sơ khác). Hồ sơ đơn: nhóm Đơn là bản app dựng (một ô tờ giấy) tới
/// khi quét tờ đã ký, thêm ô Chữ ký cuối cột, và ô Thông tin đầu cột khi phần điền đơn không đứng cạnh khung xem.
struct PageStrip: View {
    let batchID: UUID
    let record: CaseRecord
    /// Loại giấy và trang đang xem.
    let kind: DocumentKind
    let index: Int
    let select: (DocumentKind, Int) -> Void
    /// Thả trang `page` (cùng loại `kind`) vào chỗ `index`.
    let reorder: (DocumentKind, PageRecord, Int) -> Void
    /// Thả trang `page` của loại `kind` sang loại kia (vào cuối).
    let moveToOther: (DocumentKind, PageRecord) -> Void
    @ViewBuilder let menu: (DocumentKind, PageRecord) -> AnyView
    /// Hồ sơ đơn ở cột hẹp: ô Thông tin đầu cột, bấm là phần điền đơn thế chỗ khung xem. nil: không có ô này.
    var info: (selected: Bool, select: () -> Void)? = nil
    /// Hồ sơ đơn: nhóm Chữ ký cuối cột (ô ký của đơn).
    var signature: AnyView? = nil

    static let width: CGFloat = 92
    private static let tileWidth: CGFloat = 72

    @State private var dropTarget: String?

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.vertical) {
                VStack(alignment: .leading, spacing: 12) {
                    if let info { infoTile(info) }
                    section(.gcn)
                    section(.gt)
                    if let signature {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("Chữ ký").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                            signature.frame(maxWidth: .infinity)
                        }
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 10)
            }
            .scrollIndicators(.never)
            // Trang đang xem đổi bằng phím mũi tên hay ở khung xem: cột cuộn theo cho trang ấy luôn thấy.
            .onChange(of: selectedID, initial: true) { _, id in
                guard let id else { return }
                withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(id, anchor: .center) }
            }
        }
        .frame(width: Self.width)
    }

    /// Trang đang xem có viền; đang ở ô Thông tin thì không trang nào.
    private var showsPage: Bool { info?.selected != true }

    private var selectedID: String? {
        guard showsPage else { return "info" }
        if record.usesComposedForm(kind) { return "composed" }
        let pages = record.pages(kind)
        return pages.indices.contains(index) ? tileID(kind, pages[index]) : nil
    }

    private func tileID(_ kind: DocumentKind, _ page: PageRecord) -> String { "\(kind.rawValue)-\(page.id)" }

    private func section(_ section: DocumentKind) -> some View {
        let pages = record.pages(section)
        return VStack(alignment: .leading, spacing: 8) {
            Text(record.title(of: section))
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            if record.usesComposedForm(section) {
                composedTile
            } else if pages.isEmpty {
                emptyTile(section)
            } else {
                ForEach(Array(pages.enumerated()), id: \.element.id) { offset, page in
                    tile(section, offset, page)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func tile(_ section: DocumentKind, _ offset: Int, _ page: PageRecord) -> some View {
        let selected = showsPage && section == kind && offset == index
        let id = tileID(section, page)
        return Button { select(section, offset) } label: {
            PageTileImage(batchID: batchID, page: page)
                .frame(width: Self.tileWidth, height: Self.tileWidth / max(page.stripAspect, 0.6))
                .overlay(alignment: .bottomTrailing) {
                    Text("\(offset + 1)")
                        .font(.caption2.weight(.semibold).monospacedDigit())
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(.regularMaterial, in: Capsule())
                        .padding(3)
                }
                .overlay {
                    RoundedRectangle(cornerRadius: 6, style: .continuous)
                        .strokeBorder(selected ? Color.accentColor : dropTarget == id ? Color.secondary : Color.clear,
                                      lineWidth: selected ? 2.5 : 1.5)
                        .padding(-4)
                }
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .frame(maxWidth: .infinity)
        .help("\(record.title(of: section)) trang \(offset + 1)")
        .accessibilityLabel("\(record.title(of: section)) trang \(offset + 1)")
        .accessibilityAddTraits(selected ? .isSelected : [])
        .contextMenu { menu(section, page) }
        .draggable(page.id.uuidString)
        .dropDestination(for: String.self) { items, _ in
            drop(items, on: section, at: offset)
        } isTargeted: { inside in
            dropTarget = inside ? id : (dropTarget == id ? nil : dropTarget)
        }
        .id(id)
    }

    /// Tờ đơn chưa quét bản đã ký: một ô tờ giấy cho bản app dựng từ thông tin đang gõ (đúng như sẽ in), bấm là xem.
    private var composedTile: some View {
        let selected = showsPage && kind == .gcn
        return Button { select(.gcn, 0) } label: {
            RoundedRectangle(cornerRadius: 4, style: .continuous)
                .fill(Color.white)
                .overlay(alignment: .top) {
                    VStack(alignment: .leading, spacing: 4) {
                        ForEach([0.7, 0.45, 0.9, 1, 0.8, 1, 0.6], id: \.self) { width in
                            Capsule().fill(Color.black.opacity(0.18)).frame(width: (Self.tileWidth - 14) * width, height: 2)
                        }
                    }
                    .padding(.top, 9)
                    .frame(maxWidth: .infinity)
                }
                .overlay(RoundedRectangle(cornerRadius: 4, style: .continuous).strokeBorder(Color.primary.opacity(0.15)))
                .frame(width: Self.tileWidth, height: Self.tileWidth * 1.3)
                .overlay {
                    RoundedRectangle(cornerRadius: 6, style: .continuous)
                        .strokeBorder(selected ? Color.accentColor : Color.clear, lineWidth: 2.5)
                        .padding(-4)
                }
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .frame(maxWidth: .infinity)
        .help("Đơn (bản app dựng)")
        .accessibilityLabel("Đơn")
        .accessibilityAddTraits(selected ? .isSelected : [])
        .id("composed")
    }

    /// Ô Thông tin (cột hẹp): phần điền đơn.
    private func infoTile(_ info: (selected: Bool, select: () -> Void)) -> some View {
        Button(action: info.select) {
            VStack(spacing: 4) {
                Image(systemName: "list.bullet.rectangle").font(.title3)
                Text("Thông tin").font(.caption)
            }
            .foregroundStyle(info.selected ? Color.accentColor : Color.secondary)
            .frame(width: Self.tileWidth, height: 52)
            .background(Color.primary.opacity(info.selected ? 0.08 : 0.04), in: RoundedRectangle(cornerRadius: 6, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 6, style: .continuous)
                    .strokeBorder(info.selected ? Color.accentColor : Color.clear, lineWidth: 2.5)
                    .padding(-4)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .frame(maxWidth: .infinity)
        .help("Thông tin của đơn")
        .accessibilityAddTraits(info.selected ? .isSelected : [])
        .id("info")
    }

    /// Ô của loại chưa có trang: bấm là xem ô đó; thả một trang của loại kia vào là chuyển sang.
    private func emptyTile(_ section: DocumentKind) -> some View {
        let id = "\(section.rawValue)-empty"
        return Button { select(section, 0) } label: {
            RoundedRectangle(cornerRadius: 5, style: .continuous)
                .strokeBorder(dropTarget == id ? Color.accentColor : Color.secondary.opacity(0.5),
                              style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                .frame(width: Self.tileWidth, height: Self.tileWidth * 0.66)
                .overlay { Image(systemName: "plus").foregroundStyle(.secondary) }
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .frame(maxWidth: .infinity)
        .help("Chưa có \(record.title(of: section))")
        .dropDestination(for: String.self) { items, _ in
            drop(items, on: section, at: 0)
        } isTargeted: { inside in
            dropTarget = inside ? id : (dropTarget == id ? nil : dropTarget)
        }
    }

    private func drop(_ items: [String], on section: DocumentKind, at offset: Int) -> Bool {
        dropTarget = nil
        guard let id = items.first.flatMap(UUID.init(uuidString:)) else { return false }
        for source in [DocumentKind.gcn, .gt] {
            guard let page = record.pages(source).first(where: { $0.id == id }) else { continue }
            if source == section {
                reorder(source, page, offset)
            } else {
                moveToOther(source, page)
            }
            return true
        }
        return false
    }
}

/// Ảnh nhỏ một trang như sẽ in (xoay, làm rõ), dùng chung bộ nạp ảnh nhỏ với dòng hồ sơ (`PageThumbnails`).
private struct PageTileImage: View {
    let batchID: UUID
    let page: PageRecord
    @Environment(\.displayScale) private var displayScale
    @State private var loaded: (key: String, image: NSImage)?

    private static let maxPixel: CGFloat = 220

    var body: some View {
        let key = PageThumbnails.key(batchID: batchID, page: page, maxPixel: Self.maxPixel)
        let image = PageThumbnails.shared.cached(batchID: batchID, page: page, maxPixel: Self.maxPixel)
            ?? loaded.flatMap { $0.key == key ? $0.image : nil }
        let shape = RoundedRectangle(cornerRadius: 4, style: .continuous)
        ZStack {
            if let image {
                Image(nsImage: image).resizable().interpolation(.medium).aspectRatio(contentMode: .fit)
            } else {
                shape.fill(.quaternary.opacity(0.6))
            }
        }
        .clipShape(shape)
        .overlay(shape.strokeBorder(Color.primary.opacity(0.15), lineWidth: 1 / max(displayScale, 1)))
        .task(id: key) {
            if let image = await PageThumbnails.shared.image(batchID: batchID, page: page, maxPixel: Self.maxPixel,
                                                             store: AppModel.shared.store) {
                loaded = (key, image)
            }
        }
    }
}

private extension PageRecord {
    /// Tỷ lệ rộng / cao khi hiện, sau khi xoay; giữ chỗ đúng hình trước khi ảnh dựng xong.
    var stripAspect: CGFloat {
        guard width > 0, height > 0 else { return 1.4 }
        let ratio = CGFloat(width) / CGFloat(height)
        return (rotation / 90) % 2 == 0 ? ratio : 1 / ratio
    }
}

/// Ô chữ ký của đơn ở cột trang: đúng ô ký của phần điền đơn (`LandFormAttachments`, ký trên iPhone qua Continuity, kéo thả
/// hay dán ảnh chữ ký), khóa theo đơn đang khóa.
struct FormSignatureSlot: View {
    let batchID: UUID
    let record: CaseRecord
    @ObservedObject private var lock = LandFormEditLock.shared

    var body: some View {
        LandFormAttachments(batchID: batchID, record: record, locked: !lock.isEditing(record.id), signatureOnly: true)
    }
}
