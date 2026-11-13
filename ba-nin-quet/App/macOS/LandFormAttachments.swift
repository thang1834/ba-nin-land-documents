import AppKit
import SmartDocCore
import SwiftUI

/// Ba ô của hồ sơ đơn, đứng giữa cột nhập: mặt trước, mặt sau căn cước (hai trang GT đầu của hồ sơ) và chữ ký. Ô thẻ trống
/// bấm để chọn file ảnh; ô chữ ký trống bấm là ký trên iPhone qua Continuity (`SignatureTarget`); ô có ảnh có nút bỏ. Mã QR
/// cho điện thoại chụp thẻ và ký nằm ở khung Hồ sơ mới (`LandFormPhoneButton`).
struct LandFormAttachments: View {
    let batchID: UUID
    let record: CaseRecord
    /// Đơn đang khóa: ba ô thẻ và chữ ký không chọn file, không bỏ được.
    var locked = false
    @ObservedObject private var link = LandFormLink.shared
    @ObservedObject private var thumbnails = LandFormThumbnails.shared
    @State private var window: NSWindow?
    @State private var removing: FormLinkItem?
    /// Đang có ảnh chữ ký kéo ngang qua ô chữ ký.
    @State private var signatureDrop = false

    static let height: CGFloat = 54
    /// Bề rộng một ô: tỷ lệ của thẻ, để ba ô đều nhau và ảnh thẻ vừa khít.
    static let slotWidth: CGFloat = height * 85.6 / 54
    static let spacing: CGFloat = 8
    /// Bề rộng cả hàng ba ô, để biết hàng đứng giữa bắt đầu từ đâu.
    static let rowWidth: CGFloat = slotWidth * 3 + spacing * 2

    private var target: LandFormLink.Target { .init(batchID: batchID, caseID: record.id) }

    /// Ô một mặt thẻ. `side`: hai mặt thẻ nằm chung một tờ GT, ô này hiện mặt thứ `side` của tờ (0 là mặt trên).
    private func slot(_ item: FormLinkItem, page: PageRecord?, side: Int? = nil) -> some View {
        let picture = page.flatMap { thumbnails.card(batchID: batchID, page: $0, side: side) }
        return ZStack(alignment: .topTrailing) {
            if page != nil {
                Group {
                    if let picture {
                        Image(nsImage: picture).resizable().aspectRatio(contentMode: .fit)
                    } else {
                        ProgressView().controlSize(.small)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color.white)
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.3)))
                .accessibilityLabel(item.title)
                .help("\(item.title) căn cước: trang GT của hồ sơ.")
                removeButton(item, help: side != nil ? "Xóa trang GT có cả hai mặt thẻ" : "Xóa trang GT của \(item.title.lowercased())")
            } else {
                Button { link.pickFile(for: item, target: target, window: window) } label: {
                    emptyFace(item, symbol: "person.text.rectangle")
                }
                .buttonStyle(.plain)
                .background(dashedFrame)
                .help("\(item.title): chụp bằng điện thoại qua mã QR, quét vào GT, hoặc bấm để chọn file ảnh.")
            }
        }
        .frame(width: Self.slotWidth, height: Self.height)
    }

    /// Ô chữ ký. Trống: bấm là iPhone mở khung "Thêm bản phác thảo" để người dân ký, Xong là chữ ký vào đơn. Có chữ ký: bấm
    /// hiện menu Ký lại / Chọn file / Dán / Bỏ. Kéo thả hay dán ảnh, PDF chữ ký vào ô cũng được; ký qua mã QR vẫn như cũ.
    private var signatureSlot: some View {
        let filled = record.form?.signature != nil
        let picture = thumbnails.signature(batchID: batchID, record: record)
        return ZStack(alignment: .topTrailing) {
            Group {
                if filled {
                    Group {
                        if let picture {
                            Image(nsImage: picture).resizable().aspectRatio(contentMode: .fit).padding(5)
                        } else {
                            ProgressView().controlSize(.small)
                        }
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color.white)
                    .clipShape(RoundedRectangle(cornerRadius: 6))
                    .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.3)))
                } else {
                    emptyFace(.signature, symbol: "signature").background(dashedFrame)
                }
            }
            .overlay {
                if signatureDrop { RoundedRectangle(cornerRadius: 6).strokeBorder(Color.accentColor, lineWidth: 2) }
            }
            SignatureTarget(
                filled: filled,
                help: filled
                    ? "Chữ ký của đơn này. Bấm để ký lại trên iPhone, chọn file khác hay bỏ; kéo thả ảnh vào để thay."
                    : "Bấm để ký trên iPhone. Kéo thả hay dán ảnh chữ ký vào đây, chuột phải để chọn file.",
                onReceive: { pasteboard in
                    guard let data = SignaturePasteboard.data(from: pasteboard) else { return false }
                    Task { await link.add(data: data, for: .signature, target: target) }
                    return true
                },
                onPickFile: { link.pickFile(for: .signature, target: target, window: window) },
                onRemove: { removing = .signature },
                onRotate: { Task { await link.rotateSignature(target) } },
                targeted: $signatureDrop)
            if filled { removeButton(.signature, help: "Bỏ chữ ký") }
        }
        .frame(width: Self.slotWidth, height: Self.height)
    }

    private func emptyFace(_ item: FormLinkItem, symbol: String) -> some View {
        VStack(spacing: 2) {
            Image(systemName: symbol)
            Text(item.title).font(.caption2)
        }
        .foregroundStyle(.secondary)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(Rectangle())
    }

    private var dashedFrame: some View {
        RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.4), style: StrokeStyle(lineWidth: 1, dash: [4]))
    }

    private func removeButton(_ item: FormLinkItem, help: String) -> some View {
        Button { removing = item } label: {
            // Dấu × trắng trên nền tròn sẫm: thấy được cả trên ảnh thẻ sáng lẫn ô chữ ký nền trắng.
            Label("Bỏ \(item.title.lowercased())", systemImage: "xmark.circle.fill")
                .symbolRenderingMode(.palette)
                .foregroundStyle(.white, .black.opacity(0.55))
        }
        .buttonStyle(.borderless)
        .labelStyle(.iconOnly)
        .help(help)
        .padding(3)
    }

    var body: some View {
        let cards = link.cards(of: record)
        // Đơn nhập từ file ba-nin: trang GT là tờ in cả hai mặt thẻ. Ô nào đang giữ tờ đó thì hiện đúng mặt của ô: mặt trên
        // cho Mặt trước, mặt dưới cho Mặt sau.
        let onSheet: (PageRecord?) -> Bool = { page in
            page.map { (thumbnails.sheetCards(batchID: batchID, page: $0) ?? 0) >= 2 } ?? false
        }
        HStack(spacing: Self.spacing) {
            slot(.front, page: cards[.front], side: onSheet(cards[.front]) ? 0 : nil)
            slot(.back, page: cards[.back], side: onSheet(cards[.back]) ? 1 : nil)
            signatureSlot
        }
        .disabled(locked)
        // Vòng xoay đứng ngay sau ô chữ ký mà không đẩy hàng ô lệch khỏi giữa cột.
        .overlay(alignment: .trailing) {
            if link.isReceiving(record.id) {
                ProgressView().controlSize(.small).help("Đang xử lý ảnh vừa nhận…")
                    .alignmentGuide(.trailing) { $0[.leading] - Self.spacing }
            }
        }
        .frame(maxWidth: .infinity)
        .background(LandFormWindowReader(window: $window))
        .confirmationDialog(removing == .signature ? "Bỏ chữ ký của đơn này?"
                                : link.sharesOneSheet(record) ? "Xóa trang GT có cả hai mặt thẻ?" : "Xóa trang GT này?",
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                            presenting: removing) { item in
            Button(item == .signature ? "Bỏ chữ ký" : "Xóa trang", role: .destructive) {
                Task {
                    let reply = await link.remove(item, for: target)
                    if !reply.ok { AppModel.shared.alert = AppAlert(title: "Chưa bỏ được", message: reply.message) }
                }
            }
            Button("Hủy", role: .cancel) {}
        } message: { item in
            Text(item == .signature ? "Đơn in ra sẽ để trống chỗ ký."
                : link.sharesOneSheet(record) ? "Mặt trước và mặt sau nằm chung một trang GT. Xóa là mất cả hai mặt, phải chụp lại."
                : "\(item.title) căn cước là một trang GT của hồ sơ. Xóa rồi thì phải chụp lại.")
        }
    }
}

/// Nút mã QR của khu Đăng ký đất đai ở khung Hồ sơ mới, chỉ biểu tượng như các nút bên cạnh, chấm xanh khi cổng đang mở.
/// Điện thoại chụp căn cước và ký tên vào đơn đang chọn; đơn đã xong (khóa) hay chưa chọn đơn nào thì ảnh tới tự mở đơn mới,
/// nên nút không theo khóa của đơn.
struct LandFormPhoneButton: View {
    @ObservedObject private var link = LandFormLink.shared
    @State private var showsLink = false

    var body: some View {
        Button { showsLink.toggle() } label: {
            Label("Chụp căn cước và ký trên điện thoại", systemImage: "qrcode")
        }
        .labelStyle(.iconOnly)
        .overlay(alignment: .topTrailing) {
            if link.hub != nil {
                Circle().fill(Color.green).frame(width: 7, height: 7).offset(x: 2, y: -2)
                    .allowsHitTesting(false).accessibilityHidden(true)
            }
        }
        .help(link.hub == nil
            ? "Điện thoại qua mã QR: chụp căn cước hai mặt và ký tên trên màn hình, vào đơn đang chọn. Mở lại app vẫn dùng mã này."
            : "Điện thoại đang nối: ảnh thẻ và chữ ký vào đơn đang chọn, đơn đã xong thì mở đơn mới. Bấm để xem mã QR hay dừng.")
        .popover(isPresented: $showsLink, arrowEdge: .bottom) { LandFormLinkPanel(link: link) }
    }
}

/// Mã QR để điện thoại mở trang chụp căn cước và ký tên cho hồ sơ đơn đang chọn; mở từ sheet Đọc phiếu thì để chụp phiếu kê
/// thửa (cùng một trang điện thoại).
struct LandFormLinkPanel: View {
    enum Purpose { case cards, slip }

    @ObservedObject var link: LandFormLink
    var purpose = Purpose.cards

    private var caption: String {
        switch purpose {
        case .cards:
            "Điện thoại cùng Wi-Fi với Mac: mở Camera, quét mã, chụp hai mặt căn cước rồi ký trên màn hình. "
                + "Điện thoại đi theo đơn đang chọn; đơn đã lưu hay đã in thì ảnh kế tiếp tự mở đơn mới. "
                + "Mở lại app vẫn dùng mã này."
        case .slip:
            "Điện thoại cùng Wi-Fi với Mac: mở Camera, quét mã, bấm Chụp phiếu kê thửa. Ảnh hiện ngay trong sheet này."
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let hub = link.hub {
                if let qr = hub.qr {
                    Image(decorative: qr, scale: 1)
                        .interpolation(.none)
                        .resizable()
                        .frame(width: 220, height: 220)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                        .frame(maxWidth: .infinity)
                }
                Text(hub.url)
                    .font(.callout.monospaced())
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity)
                Text(caption)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    Button {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(hub.url, forType: .string)
                    } label: { Label("Chép liên kết", systemImage: "doc.on.doc") }
                        .help("Chép liên kết để gửi cho máy không quét được mã QR.")
                    Spacer()
                    Button(role: .destructive) { link.stop() } label: { Label("Dừng nhận", systemImage: "stop.circle") }
                        .help("Đóng cổng nhận và bỏ mã này: lần mở sau là mã QR mới. Ảnh đã gửi vẫn ở trong hồ sơ.")
                }
                .labelStyle(.iconOnly)
            } else {
                HStack(spacing: 8) {
                    if link.isStarting { ProgressView().controlSize(.small) }
                    Button("Mở nhận từ điện thoại") { Task { await link.start() } }
                        .disabled(link.isStarting)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .padding(14)
        .frame(width: 290)
        .task { await link.start() }
    }
}
