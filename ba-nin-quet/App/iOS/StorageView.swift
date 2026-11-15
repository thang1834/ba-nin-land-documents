import SmartDocCore
import SwiftUI
import UIKit

/// Dung lượng app đang chiếm, chia theo loại, cùng chỗ trống còn lại trên iPhone. Kho lô, bản đồ, dữ liệu cũ nằm trong
/// Application Support (không sao lưu iCloud); bản xuất nằm trong Documents (thấy trong app Tệp); tệp tạm là bản chia sẻ,
/// bản in, lô giải nén để kiểm tra.
struct StorageUsage: Sendable {
    enum Kind: CaseIterable, Sendable {
        case scans, forms, maps, imported, exports, temp

        var title: String {
            switch self {
            case .scans: "Hồ sơ quét"
            case .forms: "Đơn đất đai"
            case .maps: "Bản đồ"
            case .imported: "Dữ liệu cũ đã nhập"
            case .exports: "Bản xuất"
            case .temp: "Tệp tạm"
            }
        }

        var color: Color {
            switch self {
            case .scans: .blue
            case .forms: .green
            case .maps: .orange
            case .imported: .purple
            case .exports: .teal
            case .temp: .gray
            }
        }
    }

    struct Part: Identifiable, Sendable {
        let kind: Kind
        let bytes: Int64
        /// Số lô, với hồ sơ quét và đơn.
        let lots: Int?

        var id: Kind { kind }
    }

    let parts: [Part]
    /// Chỗ trống còn lại trên iPhone (phần iOS cho app dùng, đã tính phần iOS dọn được).
    let free: Int64?

    var total: Int64 { parts.reduce(0) { $0 + $1.bytes } }

    func bytes(_ kind: Kind) -> Int64 { parts.first { $0.kind == kind }?.bytes ?? 0 }

    static var batchesRoot: URL { PhoneModel.supportRoot.appendingPathComponent("Batches", isDirectory: true) }
    static var importedRoot: URL { PhoneModel.supportRoot.appendingPathComponent("Imported", isDirectory: true) }
    static var tempRoot: URL { FileManager.default.temporaryDirectory }

    /// Lần đo gần nhất (Cài đặt đo để ghi tổng bên phải dòng Dung lượng): trang Dung lượng hiện ngay số này rồi đo lại, không
    /// để trống chờ vòng quay.
    @MainActor static var last: StorageUsage?

    /// Đo ở nền. `lots`: mã lô → là lô đơn; thư mục lô không có trong danh sách (lô hỏng sổ ghi) tính vào hồ sơ quét.
    static func measure(lots: [UUID: Bool]) async -> StorageUsage {
        let usage = await scan(lots: lots)
        await MainActor.run { last = usage }
        return usage
    }

    private static func scan(lots: [UUID: Bool]) async -> StorageUsage {
        await Task.detached(priority: .utility) {
            var scans: Int64 = 0, forms: Int64 = 0, scanLots = 0, formLots = 0
            let folders = (try? FileManager.default.contentsOfDirectory(at: batchesRoot, includingPropertiesForKeys: nil)) ?? []
            for folder in folders {
                let size = Self.size(of: folder)
                switch UUID(uuidString: folder.lastPathComponent).flatMap({ lots[$0] }) {
                case true?:
                    forms += size
                    formLots += 1
                case false?:
                    scans += size
                    scanLots += 1
                case nil:
                    scans += size
                }
            }
            let parts = [
                Part(kind: .scans, bytes: scans, lots: scanLots),
                Part(kind: .forms, bytes: forms, lots: formLots),
                Part(kind: .maps, bytes: size(of: MapImport.root) + size(of: MapImport.cacheFolder), lots: nil),
                Part(kind: .imported, bytes: size(of: importedRoot), lots: nil),
                Part(kind: .exports, bytes: size(of: PhoneModel.exportRoot), lots: nil),
                Part(kind: .temp, bytes: size(of: tempRoot), lots: nil),
            ]
            let values = try? URL(fileURLWithPath: NSHomeDirectory())
                .resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
            return StorageUsage(parts: parts, free: values?.volumeAvailableCapacityForImportantUsage)
        }.value
    }

    /// Tổng dung lượng trên đĩa của mọi file trong một thư mục.
    nonisolated static func size(of folder: URL) -> Int64 {
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .totalFileAllocatedSizeKey, .fileAllocatedSizeKey]
        guard let walker = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: Array(keys),
                                                          errorHandler: { _, _ in true }) else { return 0 }
        var total: Int64 = 0
        for case let file as URL in walker {
            guard let values = try? file.resourceValues(forKeys: keys), values.isRegularFile == true else { continue }
            total += Int64(values.totalFileAllocatedSize ?? values.fileAllocatedSize ?? 0)
        }
        return total
    }

    /// Xóa mọi thứ trong thư mục tạm, trừ lô đang mở để kiểm tra (`keepChecks`).
    static func cleanTemp(keepChecks: Bool) async {
        await Task.detached(priority: .userInitiated) {
            let items = (try? FileManager.default.contentsOfDirectory(at: tempRoot, includingPropertiesForKeys: nil)) ?? []
            for item in items where !(keepChecks && item.lastPathComponent == "Checks") {
                try? FileManager.default.removeItem(at: item)
            }
        }.value
    }

    static func text(_ bytes: Int64) -> String {
        bytes.formatted(.byteCount(style: .file, allowedUnits: .all, spellsOutZero: false))
    }

    /// Mở app Tệp ở thư mục Bá Nin Quét (Trên iPhone › Bá Nin Quét), nơi có các bản xuất.
    @MainActor static func openExports() {
        let path = PhoneModel.exportRoot.path.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? ""
        guard let url = URL(string: "shareddocuments://" + path) else { return }
        UIApplication.shared.open(url)
    }
}

/// Cài đặt › Dung lượng: một thanh chia màu theo loại như Dung lượng iPhone, từng loại bao nhiêu, chỗ trống còn lại; dọn
/// tệp tạm, mở bản xuất trong Tệp để xóa bớt.
struct StorageView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var imports = PhoneImports.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var printer = CasePrinter.shared
    @ObservedObject private var forms = FormModel.shared
    @State private var usage = StorageUsage.last
    @State private var cleaning = false

    var body: some View {
        Form {
            if let usage {
                summary(usage)
                details(usage)
                // Không có gì để dọn (hay đang có việc dùng thư mục tạm) thì không có nút, không để nút mờ.
                if canClean(usage) || cleaning { actions(usage) }
            } else {
                Section { HStack { Spacer(); ProgressView(); Spacer() } }
            }
        }
        .navigationTitle("Dung lượng")
        .navigationBarTitleDisplayMode(.inline)
        .animation(.default, value: usage?.parts.map(\.bytes))
        .task { await reload() }
        .refreshable { await reload() }
    }

    private func reload() async {
        let lots = Dictionary(model.batches.map { ($0.id, $0.isLandForm) }, uniquingKeysWith: { first, _ in first })
        usage = await StorageUsage.measure(lots: lots)
    }

    private func summary(_ usage: StorageUsage) -> some View {
        Section {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .firstTextBaseline) {
                    Text(StorageUsage.text(usage.total)).font(.title2.weight(.semibold)).monospacedDigit()
                    Spacer()
                    if let free = usage.free {
                        Text("Còn trống \(StorageUsage.text(free))").font(.subheadline).foregroundStyle(.secondary)
                    }
                }
                StorageBar(usage: usage)
            }
            .padding(.vertical, 4)
            .accessibilityElement(children: .combine)
        }
    }

    /// Chỉ các loại đang chiếm chỗ, như Dung lượng iPhone. Dòng Bản xuất mở app Tệp để xóa bớt.
    private func details(_ usage: StorageUsage) -> some View {
        Section {
            ForEach(usage.parts.filter { $0.bytes > 0 }) { part in
                if part.kind == .exports {
                    Button(action: StorageUsage.openExports) { row(part, leavesApp: true) }
                        .accessibilityHint("Mở app Tệp ở thư mục Bá Nin Quét")
                } else {
                    row(part)
                }
            }
        }
    }

    private func row(_ part: StorageUsage.Part, leavesApp: Bool = false) -> some View {
        LabeledContent {
            HStack(spacing: 6) {
                Text(StorageUsage.text(part.bytes)).monospacedDigit().foregroundStyle(Color.secondary)
                if leavesApp {
                    Image(systemName: "arrow.up.forward")
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.tertiary)
                        .accessibilityHidden(true)
                }
            }
        } label: {
            HStack(spacing: 10) {
                Circle().fill(part.kind.color).frame(width: 10, height: 10).accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 1) {
                    // Màu chữ thường cả khi dòng là nút (nút trong danh sách tô màu nhấn).
                    Text(part.kind.title).foregroundStyle(Color.primary)
                    if let lots = part.lots, lots > 0 {
                        Text("\(lots) lô").font(.caption).foregroundStyle(Color.secondary)
                    }
                }
            }
        }
    }

    private func actions(_ usage: StorageUsage) -> some View {
        Section {
            Button {
                Task {
                    cleaning = true
                    await StorageUsage.cleanTemp(keepChecks: imports.openedID != nil)
                    await reload()
                    cleaning = false
                }
            } label: {
                HStack {
                    Label("Dọn tệp tạm", systemImage: "sparkles")
                    Spacer()
                    if cleaning { ProgressView() }
                }
            }
            .disabled(cleaning)
        }
    }

    private func canClean(_ usage: StorageUsage) -> Bool {
        !cleaning && !busy && usage.bytes(.temp) > 0
    }

    /// Việc đang dùng thư mục tạm: dọn lúc này là xóa mất file nó đang đọc hay ghi.
    private var busy: Bool {
        model.importing > 0 || model.exporting != nil || model.desk != nil
            || imports.opening || imports.libraryProgress != nil || imports.formProgress != nil
            || printer.isBusy || forms.printing || drive.uploading != nil
    }
}

/// Thanh chia màu theo loại, như Dung lượng iPhone. Loại quá nhỏ vẫn hiện một vạch để thấy là có.
private struct StorageBar: View {
    let usage: StorageUsage

    var body: some View {
        GeometryReader { geometry in
            let total = max(usage.total, 1)
            let shown = usage.parts.filter { $0.bytes > 0 }
            let gaps = CGFloat(max(shown.count - 1, 0)) * 2
            HStack(spacing: 2) {
                ForEach(shown) { part in
                    Rectangle()
                        .fill(part.kind.color)
                        .frame(width: max(3, (geometry.size.width - gaps) * CGFloat(part.bytes) / CGFloat(total)))
                }
                Spacer(minLength: 0)
            }
            .background(Color(.tertiarySystemFill))
            .clipShape(Capsule())
        }
        .frame(height: 12)
        .accessibilityHidden(true)
    }
}
