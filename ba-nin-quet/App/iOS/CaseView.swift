import SmartDocCore
import SwiftUI
import UIKit

/// Một trang của hồ sơ, theo loại giấy.
struct CasePageTarget: Identifiable, Equatable {
    let kind: DocumentKind
    let page: PageRecord
    var id: UUID { page.id }
}

/// Một hồ sơ: tên (số seri), lưới trang GCN và GT. Chạm trang để xem lớn, giữ lâu để xoay, cắt lại, đổi kiểu làm rõ, chụp
/// lại, chuyển loại, sắp xếp (từng trang, hay cả thẻ ở GT) hay xóa; ô "+" cuối mỗi mục mở camera chụp thêm đúng loại đó.
/// GT có đúng hai thẻ thì đầu mục có nút đổi chỗ hai thẻ (thẻ chồng trước thẻ vợ: app tự xếp khi đọc được giới tính).
/// Seri trùng hồ sơ khác trong lô thì dưới ô seri có khối Trùng seri (`DuplicateSerialSection`).
struct CaseView: View {
    let batchID: UUID
    let caseID: UUID

    @EnvironmentObject private var model: PhoneModel
    @Environment(\.dismiss) private var dismiss
    @State private var viewing: CasePageTarget?
    /// Chụp lại bấm trong bản xem lớn: chờ bản xem đóng hẳn rồi mới mở camera.
    @State private var retakeAfterViewer: CasePageTarget?
    @State private var deletingPage: CasePageTarget?
    @State private var cropping: CasePageTarget?
    @State private var confirmDeleteCase = false
    @State private var leaving = false
    /// Bản trùng seri vừa chạm trong khối Trùng seri.
    @State private var openDuplicate: LotCaseRoute?

    private var record: CaseRecord? { model.record(batchID, caseID) }

    var body: some View {
        Group {
            if let record {
                content(record)
            } else {
                Color(uiColor: .systemGroupedBackground).ignoresSafeArea()
            }
        }
        .onAppear(perform: leaveIfGone)
        .onChange(of: record == nil) { leaveIfGone() }
        // Nút chụp giữa thanh dưới, Nhập ảnh, Nhập tệp vào lô của hồ sơ đang xem, như ở màn lô.
        .onAppear {
            if model.batch(batchID)?.isLandForm == false { QuickActions.shared.lotShown(batchID, in: .scan) }
        }
        .onDisappear { QuickActions.shared.lotHidden(batchID, in: .scan) }
    }

    private func content(_ record: CaseRecord) -> some View {
        List {
            if !record.isForm {
                CaseNameSection(batchID: batchID, record: record)
                if let batch = model.batch(batchID), let group = SerialDuplicates.group(of: record.id, in: batch) {
                    DuplicateSerialSection(batchID: batchID, record: record, group: group) {
                        openDuplicate = LotCaseRoute(batchID: batchID, caseID: $0)
                    }
                }
            }
            pagesSection(record, kind: .gcn)
            pagesSection(record, kind: .gt)
        }
        .listStyle(.insetGrouped)
        .debugScroll()
        .debugTour("page", "crop") { _ in
            guard let page = record.gcnPages.first ?? record.gtPages.first else { return }
            let target = CasePageTarget(kind: record.gcnPages.isEmpty ? .gt : .gcn, page: page)
            if DebugTour.wants("crop") { cropping = target } else { PageViewer.presenting { viewing = target } }
        }
        .scrollDismissesKeyboard(.interactively)
        .navigationTitle(record.displayName)
        .navigationBarTitleDisplayMode(.inline)
        .navigationDestination(item: $openDuplicate) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) { CasePrintButton(batchID: batchID, caseID: caseID) }
            ToolbarItem(placement: .topBarTrailing) { caseMenu(record) }
        }
        .fullScreenCover(item: $viewing, onDismiss: afterViewer) { target in
            PageViewer(batchID: batchID, caseID: caseID, kind: target.kind, startPageID: target.page.id) { page in
                retakeAfterViewer = CasePageTarget(kind: target.kind, page: page)
            }
            .environmentObject(model)
        }
        .fullScreenCover(item: $cropping, onDismiss: leaveIfGone) { target in
            PageCropEditor(batchID: batchID, caseID: caseID, kind: target.kind, page: target.page)
                .environmentObject(model)
        }
        .confirmationDialog(deletePageTitle(record),
                            isPresented: Binding(get: { deletingPage != nil }, set: { if !$0 { deletingPage = nil } }),
                            titleVisibility: .visible, presenting: deletingPage) { target in
            Button("Xóa trang", role: .destructive) {
                model.deletePage(batchID: batchID, caseID: caseID, kind: target.kind, pageID: target.page.id)
            }
            Button("Hủy", role: .cancel) {}
        }
        .confirmationDialog("Xóa hồ sơ \(record.displayName)?", isPresented: $confirmDeleteCase, titleVisibility: .visible) {
            Button("Xóa hồ sơ", role: .destructive) { deleteCase() }
            Button("Hủy", role: .cancel) {}
        } message: {
            // Đơn vẫn xóa cả trên Mac khi đồng bộ; hồ sơ quét chỉ xóa ở iPhone (lô hôm nay thì về lại từ Mac).
            Text(record.isForm ? "Không hoàn tác được."
                 : PhoneSync.scanDeleteMessage("Không hoàn tác được.",
                                               created: model.batch(batchID).map { [$0.createdAt] } ?? []))
        }
    }

    // MARK: Trang

    private func title(_ kind: DocumentKind, _ record: CaseRecord) -> String {
        kind == .gcn && record.isForm ? "Đơn" : kind.rawValue
    }

    private func pagesSection(_ record: CaseRecord, kind: DocumentKind) -> some View {
        let pages = record.pages(kind)
        let aspect = cellAspect(pages, kind: kind)
        return Section {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 100, maximum: 180), spacing: 12)], spacing: 12) {
                ForEach(Array(pages.enumerated()), id: \.element.id) { index, page in
                    pageTile(record, kind: kind, page: page, index: index, count: pages.count, aspect: aspect)
                }
                // GT người dùng chọn dùng lại không nhận thêm ảnh chụp: ô cuối là bỏ GT ấy; chưa có GT thì thêm ô dùng GT
                // của hồ sơ khác. GT app tự dùng lại thì vẫn có ô chụp: thẻ chụp thật thay chỗ bản tự chép.
                if kind != .gt || record.gtCopiedFrom == nil || record.gtAutoCopied == true {
                    addTile(record, kind: kind, empty: pages.isEmpty, aspect: aspect)
                }
                if kind == .gt { GTReuseTile(batchID: batchID, record: record, aspect: aspect) }
            }
            .padding(.vertical, 4)
            .listRowInsets(EdgeInsets(top: 12, leading: 12, bottom: 12, trailing: 12))
        } header: {
            HStack {
                Text(title(kind, record))
                Spacer()
                if kind == .gt, record.gtCards.count == 2, let second = pages.dropFirst(2).first {
                    Button {
                        model.moveCard(batchID: batchID, caseID: caseID, pageID: second.id, forward: true)
                    } label: {
                        Label("Đổi chỗ hai thẻ", systemImage: "arrow.up.arrow.down")
                            .font(.subheadline)
                            .textCase(nil)
                    }
                }
            }
        }
    }

    /// Mọi ô của một mục cùng hình, theo trang cao nhất trong mục, nên trang nào cũng vừa ô và hàng thẳng nhau. GCN
    /// thường là hai trang mở đôi (nằm ngang), thẻ GT nằm ngang; mục trống lấy hình thường gặp của loại đó.
    private func cellAspect(_ pages: [PageRecord], kind: DocumentKind) -> CGFloat {
        let tallest = pages.map(\.displayAspect).min() ?? (kind == .gcn ? 1.414 : 1.586)
        return min(max(tallest, 0.6), 1.7)
    }

    private func cell<Content: View>(_ aspect: CGFloat, @ViewBuilder content: () -> Content) -> some View {
        Color.clear
            .aspectRatio(aspect, contentMode: .fit)
            .overlay { content() }
    }

    private func pageTile(_ record: CaseRecord, kind: DocumentKind, page: PageRecord, index: Int, count: Int,
                          aspect: CGFloat) -> some View {
        let target = CasePageTarget(kind: kind, page: page)
        return cell(aspect) {
            ThumbnailView(batchID: batchID, page: page)
                .overlay(alignment: .bottomTrailing) { numberBadge(index + 1) }
                .contentShape(.contextMenuPreview, RoundedRectangle(cornerRadius: 4, style: .continuous))
                .contentShape(Rectangle())
                .onTapGesture { PageViewer.presenting { viewing = target } }
                .contextMenu { pageMenu(record, target: target, index: index, count: count) }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(title(kind, record)) trang \(index + 1)")
                .accessibilityAddTraits(.isButton)
                .accessibilityAction { PageViewer.presenting { viewing = target } }
        }
    }

    private func numberBadge(_ number: Int) -> some View {
        Text("\(number)")
            .font(.caption2.weight(.semibold))
            .monospacedDigit()
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(.regularMaterial, in: Capsule())
            .padding(4)
    }

    private func addTile(_ record: CaseRecord, kind: DocumentKind, empty: Bool, aspect: CGFloat) -> some View {
        let name = title(kind, record)
        return cell(aspect) {
            Button { model.continueScanning(batchID: batchID, caseID: caseID, kind: kind) } label: {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(Color.secondary.opacity(0.5), style: StrokeStyle(lineWidth: 1.5, dash: [5, 4]))
                    .overlay {
                        Image(systemName: empty ? "camera" : "plus")
                            .font(.title2)
                            .foregroundStyle(.tint)
                    }
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(empty ? "Chụp \(name)" : "Chụp thêm \(name)")
        }
    }

    @ViewBuilder
    private func pageMenu(_ record: CaseRecord, target: CasePageTarget, index: Int, count: Int) -> some View {
        let kind = target.kind, page = target.page
        let other: DocumentKind = kind == .gcn ? .gt : .gcn
        Button { model.rotate(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id) } label: {
            Label("Xoay", systemImage: "rotate.right")
        }
        if page.canRecrop {
            Button { cropping = target } label: {
                Label("Cắt lại", systemImage: "crop")
            }
        }
        Button { model.retake(batchID: batchID, caseID: caseID, kind: kind, page: page) } label: {
            Label("Chụp lại", systemImage: "camera")
        }
        Button { model.movePage(batchID: batchID, caseID: caseID, from: kind, pageID: page.id) } label: {
            Label("Chuyển sang \(title(other, record))", systemImage: "arrow.left.arrow.right")
        }
        if count > 1 {
            Menu {
                if index > 0 {
                    Button { model.reorderPage(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id, to: index - 1) } label: {
                        Label("Trang lên trước", systemImage: "arrow.left")
                    }
                }
                if index < count - 1 {
                    Button { model.reorderPage(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id, to: index + 1) } label: {
                        Label("Trang xuống sau", systemImage: "arrow.right")
                    }
                }
                // GT đi theo thẻ hai mặt (trang 1–2, 3–4…): đưa cả thẻ để hai mặt không tách nhau.
                if kind == .gt, record.gtCards.count > 1 {
                    let card = index / 2, cards = record.gtCards.count
                    if card > 0 {
                        Button { model.moveCard(batchID: batchID, caseID: caseID, pageID: page.id, forward: true) } label: {
                            Label("Cả thẻ lên trước", systemImage: "arrow.up")
                        }
                    }
                    if card < cards - 1 {
                        Button { model.moveCard(batchID: batchID, caseID: caseID, pageID: page.id, forward: false) } label: {
                            Label("Cả thẻ xuống sau", systemImage: "arrow.down")
                        }
                    }
                }
            } label: {
                Label("Sắp xếp", systemImage: "arrow.up.arrow.down")
            }
        }
        Divider()
        Button(role: .destructive) { deletingPage = target } label: {
            Label("Xóa trang", systemImage: "trash")
        }
    }

    private func deletePageTitle(_ record: CaseRecord) -> String {
        guard let target = deletingPage,
              let index = record.pages(target.kind).firstIndex(where: { $0.id == target.page.id }) else { return "Xóa trang?" }
        return "Xóa trang \(index + 1) của \(title(target.kind, record))?"
    }

    // MARK: Hồ sơ

    private func caseMenu(_ record: CaseRecord) -> some View {
        Menu {
            if !record.isForm, let serial = record.serial, record.serialStatus.isNamed {
                Button { UIPasteboard.general.string = serial.description } label: {
                    Label("Sao chép tên", systemImage: "doc.on.doc")
                }
            }
            GTReuseMenuItems(batchID: batchID, record: record)
            Button(role: .destructive) { confirmDeleteCase = true } label: {
                Label("Xóa hồ sơ", systemImage: "trash")
            }
        } label: {
            Image(systemName: "ellipsis.circle")
        }
        .accessibilityLabel("Tùy chọn hồ sơ")
    }

    private func deleteCase() {
        leaving = true
        model.deleteCase(batchID: batchID, caseID: caseID)
        dismiss()
    }

    private func afterViewer() {
        if let target = retakeAfterViewer {
            retakeAfterViewer = nil
            model.retake(batchID: batchID, caseID: caseID, kind: target.kind, page: target.page)
        }
        leaveIfGone()
    }

    /// Hồ sơ bị xóa (ở đây hay nơi khác): rời màn hình một lần. Bản xem lớn đang mở thì để nó tự đóng trước.
    private func leaveIfGone() {
        guard model.loaded, record == nil, !leaving, viewing == nil, cropping == nil else { return }
        leaving = true
        dismiss()
    }
}
