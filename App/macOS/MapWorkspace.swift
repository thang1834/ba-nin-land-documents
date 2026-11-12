import AppKit
import SmartDocCore
import SwiftUI

/// Khu Bản đồ: thanh bên là danh sách tờ theo xã (hoặc kết quả tìm), giữa là bản đồ, bên phải là thông tin thửa đang chọn.
struct MapWorkspace: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        Group {
            if map.root == nil {
                ContentUnavailableView {
                    Label("Chưa có thư mục bản đồ", systemImage: "map")
                } description: {
                    Text("Chọn thư mục chứa các thư mục xã có file .dgn.")
                } actions: {
                    Button("Chọn thư mục…") { map.chooseFolder() }
                }
            } else {
                NavigationSplitView {
                    MapSidebar()
                        .navigationSplitViewColumnWidth(min: 200, ideal: 240, max: 340)
                } detail: {
                    MapDetail()
                        .inspector(isPresented: $map.showsInspector) {
                            MapInspector()
                                .inspectorColumnWidth(min: 250, ideal: 290, max: 380)
                        }
                }
            }
        }
        .onAppear { map.start() }
    }
}

// MARK: Thanh bên

private struct MapSidebar: View {
    @ObservedObject private var map = MapModel.shared
    @State private var selection: String?
    @FocusState private var listFocused: Bool

    var body: some View {
        List(selection: $selection) {
            if map.isSearching {
                searchResults
            } else {
                ForEach(map.communes) { commune in
                    Section(commune.name) {
                        ForEach(commune.sheets) { file in row(file) }
                        ForEach(commune.folders, id: \.name) { folder in
                            DisclosureGroup {
                                ForEach(folder.files) { file in row(file) }
                            } label: {
                                Label(folder.name, systemImage: "folder")
                            }
                        }
                    }
                }
            }
        }
        // Thanh công cụ chính để nhãn chỉ biểu tượng; danh sách thì phải có tên tờ.
        .labelStyle(.titleAndIcon)
        .focused($listFocused)
        .safeAreaInset(edge: .top, spacing: 4) {
            MapSearchField(text: $map.searchText, prompt: "Tờ/thửa, tên chủ, diện tích", focus: map.searchFocus,
                           onSubmit: openFirstResult, onMoveDown: enterResults)
                .help("Gõ 100/25, tờ 100 thửa 25, tên chủ (có dấu hay không), tên kèm số tờ (thực 73), diện tích (1240,8) hay seri. Enter mở kết quả đầu, ↓ xuống danh sách.")
                .padding(.horizontal, 10)
                .padding(.top, 4)
        }
        .safeAreaInset(edge: .bottom) {
            if let progress = map.indexing {
                VStack(alignment: .leading, spacing: 4) {
                    ProgressView(value: Double(progress.done), total: Double(max(progress.total, 1)))
                    Text("Đang lập chỉ mục \(progress.done)/\(progress.total) tờ")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .padding(10)
                .help("Tra cứu theo tên và số seri đủ khi chỉ mục xong. Tờ đã có vẫn xem được ngay.")
            }
        }
        .onChange(of: selection) { _, id in
            guard let id else { return }
            if let file = map.files.first(where: { $0.id == id }) {
                map.open(file)
            } else if let hit = map.results.first(where: { "hit:" + $0.id == id }) {
                map.open(hit)
            }
        }
        .onChange(of: map.selectedFile?.id) { _, id in
            // Mở tờ từ kết quả tìm: khi quay lại danh sách tờ, tờ đó đang được chọn.
            // Đổi chọn sau lượt cập nhật này: đổi ngay trong lúc danh sách đang dựng lại thì AppKit báo lỗi lặp vào.
            if !map.isSearching, let id, selection != id { Task { @MainActor in selection = id } }
        }
    }

    /// Enter trong ô tìm: mở kết quả đầu, con trỏ vẫn ở ô để gõ tiếp.
    private func openFirstResult() {
        guard map.isSearching, let first = map.results.first else { return }
        let id = "hit:" + first.id
        if selection == id { map.open(first) } else { selection = id }
    }

    /// ↓ trong ô tìm: xuống danh sách kết quả, chọn (và mở) kết quả đầu; mũi tên tiếp theo đi trong danh sách.
    private func enterResults() {
        guard map.isSearching, let first = map.results.first else { return }
        selection = "hit:" + first.id
        listFocused = true
    }

    @ViewBuilder private var searchResults: some View {
        if map.index == nil {
            Label("Đang lập chỉ mục…", systemImage: "hourglass")
                .foregroundStyle(.secondary)
        } else if map.results.isEmpty {
            Label("Không thấy", systemImage: "magnifyingglass")
                .foregroundStyle(.secondary)
        } else if map.results.first?.approximate == true {
            // Không tên nào khớp đúng: nói rõ đây là tên gần giống, để người tra biết bản đồ ghi khác chữ đã gõ.
            Section("Tên gần giống") { hitRows }
        } else {
            hitRows
        }
    }

    @ViewBuilder private var hitRows: some View {
        ForEach(map.results) { hit in
            VStack(alignment: .leading, spacing: 2) {
                Text(hit.title)
                if !hit.subtitle.isEmpty {
                    Text(hit.subtitle)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            }
            .tag("hit:" + hit.id)
            .help(hit.file?.relativePath ?? "Chỉ có trong sổ cấp giấy")
        }
    }

    private func row(_ file: MapSheetFile) -> some View {
        Label(file.title, systemImage: "map")
            .tag(file.id)
            .help(file.relativePath)
            .contextMenu {
                Button("Hiện trong Finder") {
                    if let root = map.root {
                        NSWorkspace.shared.activateFileViewerSelecting([root.appendingPathComponent(file.relativePath)])
                    }
                }
            }
    }
}

// MARK: Bản đồ

private struct MapDetail: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        ZStack {
            MapCanvas(scene: map.scene, highlight: map.selectedParcel?.ring ?? [], focus: map.focus,
                      darkBackground: map.darkBackground, hiddenLevels: map.hiddenLevels, controller: map.canvas) { map.pick(at: $0) }
            if map.loading {
                ProgressView()
                    .controlSize(.large)
            } else if let error = map.loadError {
                ContentUnavailableView("Không mở được tờ này", systemImage: "exclamationmark.triangle", description: Text(error))
                    .background(.background)
            } else if map.selectedFile == nil {
                ContentUnavailableView("Chọn một tờ bản đồ", systemImage: "map",
                                       description: Text("Hoặc gõ tờ/thửa (100/25), tên chủ hay số seri vào ô tìm."))
                    .background(.background)
            }
        }
        .overlay(alignment: .topTrailing) {
            if map.scene != nil {
                VStack(spacing: 6) {
                    zoomButton("Phóng to (+)", "plus.magnifyingglass") { map.canvas.zoomIn() }
                    zoomButton("Thu nhỏ (−)", "minus.magnifyingglass") { map.canvas.zoomOut() }
                    zoomButton("Xem cả tờ (0)", "arrow.up.left.and.arrow.down.right") { map.canvas.fitSheet() }
                }
                .padding(10)
            }
        }
        .navigationTitle(map.selectedFile?.title ?? "Bản đồ")
        .navigationSubtitle(subtitle)
    }

    private var subtitle: String {
        guard let file = map.selectedFile else { return WorkMode.map.title }
        return [file.commune, file.folder].filter { !$0.isEmpty }.joined(separator: " › ")
    }

    private func zoomButton(_ title: String, _ symbol: String, _ run: @escaping () -> Void) -> some View {
        Button(action: run) {
            Image(systemName: symbol)
                .frame(width: 28, height: 28)
        }
        .buttonStyle(.plain)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 7))
        .help(title)
        .accessibilityLabel(title)
    }
}

// MARK: Thông tin thửa

private struct MapInspector: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        if let parcel = map.selectedParcel {
            ParcelInfo(parcel: parcel, file: map.selectedFile, entries: map.registerEntries(for: parcel))
        } else if let entry = map.selectedRegister {
            Form {
                Section {
                    Text("Tờ \(entry.sheet.map(String.init) ?? "?") · Thửa \(entry.parcelText)")
                        .font(.title3.weight(.semibold))
                    Label("Chưa thấy thửa này trên bản đồ", systemImage: "questionmark.circle")
                        .foregroundStyle(.secondary)
                }
                RegisterSection(entry: entry)
            }
            .formStyle(.grouped)
        } else {
            ContentUnavailableView("Bấm vào một thửa", systemImage: "hand.point.up.left",
                                   description: Text(map.scene == nil ? "" : "Thông tin thửa và toạ độ đỉnh hiện ở đây."))
        }
    }
}

private struct ParcelInfo: View {
    let parcel: CadastralParcel
    let file: MapSheetFile?
    let entries: [ParcelRegisterEntry]

    var body: some View {
        let corners = ParcelCorners(ring: parcel.ring)
        Form {
            Section {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Thửa \(parcel.number)")
                        .font(.title2.weight(.semibold))
                        .textSelection(.enabled)
                    Text([file?.sheet.map { "Tờ \($0)" } ?? file?.title, file?.commune].compactMap { $0 }.filter { !$0.isEmpty }
                        .joined(separator: " · "))
                        .foregroundStyle(.secondary)
                }
                if let area = parcel.area {
                    LabeledContent("Diện tích", value: MapFormat.area(area))
                }
                if let ringArea = parcel.ringArea, parcel.area.map({ abs($0 - ringArea) > max(0.5, $0 * 0.01) }) ?? true {
                    LabeledContent("Tính theo ranh", value: MapFormat.area(ringArea))
                        .help("Diện tích tính từ toạ độ ranh thửa trên bản đồ")
                }
                if let landUse = parcel.landUse, !landUse.isEmpty {
                    LabeledContent("Loại đất", value: landUse)
                }
                if let owner = parcel.owner, !owner.isEmpty {
                    LabeledContent("Chủ trên bản đồ", value: owner)
                }
            }
            ForEach(entries, id: \.self) { entry in RegisterSection(entry: entry) }
            if !corners.points.isEmpty {
                Section {
                    Grid(alignment: .trailing, horizontalSpacing: 8, verticalSpacing: 3) {
                        GridRow {
                            Text("Điểm").gridColumnAlignment(.leading)
                            Text("X (m)")
                            Text("Y (m)")
                            Text("Cạnh (m)")
                        }
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        ForEach(corners.points.indices, id: \.self) { i in
                            GridRow {
                                Text("\(i + 1)").gridColumnAlignment(.leading)
                                Text(MapFormat.coordinate(corners.points[i].y))
                                Text(MapFormat.coordinate(corners.points[i].x))
                                Text(MapFormat.length(corners.edges[i]))
                            }
                            .font(.caption.monospacedDigit())
                            .lineLimit(1)
                            .fixedSize()
                        }
                    }
                    .textSelection(.enabled)
                } header: {
                    HStack {
                        Text("Toạ độ đỉnh VN-2000")
                        Spacer()
                        Button {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(corners.table, forType: .string)
                        } label: {
                            Image(systemName: "doc.on.doc")
                        }
                        .buttonStyle(.borderless)
                        .help("Chép bảng toạ độ (dán được vào Excel)")
                        .accessibilityLabel("Chép bảng toạ độ")
                    }
                }
            }
        }
        .formStyle(.grouped)
    }
}

private struct RegisterSection: View {
    let entry: ParcelRegisterEntry

    var body: some View {
        Section("Sổ cấp giấy · \(entry.hamlet)") {
            LabeledContent("Hộ", value: entry.holder)
            if let serial = entry.serial, !serial.isEmpty {
                LabeledContent("Số phát hành") {
                    HStack(spacing: 6) {
                        Text(serial).textSelection(.enabled)
                        Button {
                            MapModel.shared.findScan(serial: serial)
                        } label: {
                            Image(systemName: "doc.text.magnifyingglass")
                        }
                        .buttonStyle(.borderless)
                        .help("Tìm bản quét GCN này ở khu Quét hồ sơ")
                        .accessibilityLabel("Tìm bản quét GCN")
                    }
                }
            }
            if let book = entry.bookNumber, !book.isEmpty { LabeledContent("Số vào sổ", value: book) }
            if let date = entry.bookDate, !date.isEmpty { LabeledContent("Ngày vào sổ", value: date) }
            if entry.parcels.count > 1 { LabeledContent("Các thửa", value: entry.parcelText) }
            if let note = entry.note, !note.isEmpty { LabeledContent("Ghi chú", value: note) }
        }
    }
}

/// Đỉnh thửa để đọc toạ độ như bản trích đo: bỏ đỉnh thẳng hàng (chỗ ranh bị tách ở chữ T), đi theo chiều kim đồng hồ,
/// bắt đầu từ đỉnh phía Tây Bắc.
struct ParcelCorners {
    let points: [MapPoint]
    /// Cạnh từ đỉnh i tới đỉnh kế tiếp (đỉnh cuối nối về đỉnh đầu).
    let edges: [Double]

    init(ring: [MapPoint]) {
        var points = ring
        if let first = points.first, let last = points.last, first.distance(to: last) < 0.001 { points.removeLast() }
        // Bỏ đỉnh nằm trên đường nối hai đỉnh kề, lệch dưới 1 cm.
        var changed = true
        while changed, points.count > 3 {
            changed = false
            for i in points.indices {
                let a = points[(i + points.count - 1) % points.count], b = points[i], c = points[(i + 1) % points.count]
                let length = a.distance(to: c)
                let offset = length > 0 ? abs((c.x - a.x) * (b.y - a.y) - (c.y - a.y) * (b.x - a.x)) / length : 0
                if offset < 0.01 || a.distance(to: b) < 0.005 {
                    points.remove(at: i)
                    changed = true
                    break
                }
            }
        }
        guard points.count >= 3 else {
            self.points = []
            edges = []
            return
        }
        var signed = 0.0
        for i in points.indices {
            let a = points[i], b = points[(i + 1) % points.count]
            signed += a.x * b.y - b.x * a.y
        }
        if signed > 0 { points.reverse() }
        if let start = points.indices.min(by: { points[$0].x - points[$0].y < points[$1].x - points[$1].y }) {
            points = Array(points[start...] + points[..<start])
        }
        self.points = points
        edges = points.indices.map { points[$0].distance(to: points[($0 + 1) % points.count]) }
    }

    /// Bảng chép ra Excel: cột cách bằng tab, số thập phân dấu phẩy.
    var table: String {
        var lines = ["Điểm\tX (m)\tY (m)\tCạnh (m)"]
        for i in points.indices {
            let x = String(format: "%.2f", points[i].y).replacingOccurrences(of: ".", with: ",")
            let y = String(format: "%.2f", points[i].x).replacingOccurrences(of: ".", with: ",")
            let edge = String(format: "%.2f", edges[i]).replacingOccurrences(of: ".", with: ",")
            lines.append("\(i + 1)\t\(x)\t\(y)\t\(edge)")
        }
        return lines.joined(separator: "\n")
    }
}

// MARK: Lệnh trên thanh công cụ

/// Các nút của khu Bản đồ trên thanh công cụ chính, chỉ biểu tượng.
struct MapActions: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        Button { map.chooseFolder() } label: { Label("Chọn thư mục bản đồ", systemImage: "folder") }
            .help("Thư mục bản đồ: \(map.root?.path ?? "chưa chọn")")
        Button { map.refreshIndex() } label: { Label("Đọc lại các tờ đã đổi", systemImage: "arrow.clockwise") }
            .help("Đọc lại các tờ và sổ cấp giấy đã đổi")
            .disabled(map.root == nil || map.indexing != nil)
        LevelButton()
        Toggle(isOn: $map.darkBackground) { Label("Nền tối như MicroStation", systemImage: "circle.lefthalf.filled") }
            .help(map.darkBackground ? "Nền trắng như bản in" : "Nền tối như MicroStation")
        Toggle(isOn: $map.showsInspector) { Label("Thông tin thửa", systemImage: "sidebar.right") }
            .help(map.showsInspector ? "Ẩn thông tin thửa" : "Hiện thông tin thửa")
            .disabled(map.root == nil)
    }
}

/// Dòng Thư mục bản đồ trong Cài đặt › Chung, cùng việc với nút thư mục trên thanh công cụ khu Bản đồ.
struct MapFolderSetting: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        LabeledContent("Thư mục bản đồ") {
            HStack {
                Text(map.root?.path ?? "Chưa chọn").lineLimit(1).truncationMode(.middle)
                Button("Chọn…") { map.chooseFolder() }
                Button { map.revealRoot() } label: { Label("Mở trong Finder", systemImage: "folder") }
                    .labelStyle(.iconOnly)
                    .help("Mở thư mục bản đồ trong Finder")
                    .disabled(map.root == nil)
            }
        }
    }
}

/// Bật tắt từng level của tờ đang xem, như bảng Level Display của MicroStation.
private struct LevelButton: View {
    @ObservedObject private var map = MapModel.shared
    @State private var showing = false

    var body: some View {
        Button { showing.toggle() } label: { Label("Level", systemImage: "square.3.layers.3d") }
            .help("Bật tắt level của tờ đang xem")
            .disabled(map.scene == nil)
            .popover(isPresented: $showing, arrowEdge: .bottom) {
                if let scene = map.scene { LevelList(levels: scene.levels) }
            }
    }
}

private struct LevelList: View {
    @ObservedObject private var map = MapModel.shared
    let levels: [MapScene.LevelInfo]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Level").font(.headline)
                Spacer()
                Button("Bật hết") { map.hiddenLevels = [] }
                    .disabled(map.hiddenLevels.isEmpty)
                Button("Như file") { map.hiddenLevels = map.scene?.hiddenLevels ?? [] }
                    .disabled(map.hiddenLevels == (map.scene?.hiddenLevels ?? []))
                    .help("Trở về các level file để tắt sẵn")
            }
            List(levels) { level in
                Toggle(isOn: Binding(get: { !map.hiddenLevels.contains(level.number) },
                                     set: { on in
                                         if on { map.hiddenLevels.remove(level.number) } else { map.hiddenLevels.insert(level.number) }
                                     })) {
                    HStack {
                        Text("\(level.number)").monospacedDigit().frame(minWidth: 28, alignment: .trailing)
                        if let name = level.name, name != String(level.number) { Text(name).lineLimit(1) }
                        Spacer()
                        Text("\(level.count)").monospacedDigit().foregroundStyle(.secondary)
                    }
                }
                .toggleStyle(.checkbox)
            }
            .listStyle(.plain)
            .frame(width: 300, height: min(CGFloat(levels.count) * 24 + 12, 420))
        }
        .padding(12)
    }
}
