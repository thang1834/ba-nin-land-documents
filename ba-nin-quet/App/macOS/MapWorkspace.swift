import AppKit
import SmartDocCore
import SwiftUI

/// Khu Bản đồ: thanh bên là danh sách tờ (tờ 2 cấp như web; thư mục bản đồ không có bộ nào thuộc bảng quy đổi thì theo thư
/// mục xã) hay kết quả tìm, giữa là bản đồ, bên phải là thông tin thửa đang chọn.
struct MapWorkspace: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        Group {
            if map.root == nil {
                ContentUnavailableView {
                    Label("Chưa có thư mục bản đồ", systemImage: "map")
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
            } else if map.isMerged, let merged = map.merged {
                ForEach(merged.sections) { section in
                    Section(section.title) {
                        ForEach(section.sheets) { sheet in mergedRow(sheet) }
                    }
                }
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
                // Nền thanh: dòng tiến độ không đè lên dòng tờ cuộn bên dưới.
                .background(.bar)
            }
        }
        .onChange(of: selection) { _, id in
            guard let id else { return }
            if let file = map.files.first(where: { $0.id == id }) {
                // Tờ 2 cấp đang xem (có thể đang mở bản vẽ khác của tờ ấy, từ kết quả tìm): giữ nguyên.
                if map.isMerged, map.selectedMerged?.main.file.id == id { return }
                map.open(file)
            } else if let hit = map.results.first(where: { "hit:" + $0.id == id }) {
                map.open(hit)
            }
        }
        .onChange(of: map.selectedFile?.id) { _, id in
            // Mở tờ từ kết quả tìm: khi quay lại danh sách tờ, tờ đó đang được chọn.
            // Đổi chọn sau lượt cập nhật này: đổi ngay trong lúc danh sách đang dựng lại thì AppKit báo lỗi lặp vào.
            // Tờ 2 cấp: chọn dòng của tờ ấy dù đang mở bản vẽ ở bộ khác.
            guard !map.isSearching, let id else { return }
            let row = map.selectedMerged?.main.file.id ?? id
            if selection != row { Task { @MainActor in selection = row } }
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

    /// Một tờ 2 cấp: số tờ, số tờ cũ khi khác, số bộ khi có bản vẽ ở nhiều bộ.
    private func mergedRow(_ sheet: MapMergedSheet) -> some View {
        let note = [sheet.main.oldSheet == sheet.number ? "" : "tờ cũ \(sheet.main.oldSheet)",
                    sheet.layerCount > 1 ? "\(sheet.layerCount) bộ" : ""].filter { !$0.isEmpty }.joined(separator: " · ")
        return HStack {
            Label("Tờ \(sheet.number)", systemImage: "map")
            Spacer(minLength: 4)
            if !note.isEmpty {
                Text(note)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .tag(sheet.main.file.id)
        .help(sheet.sources.map { "\($0.layer): \($0.file.relativePath)" }.joined(separator: "\n"))
        .contextMenu {
            Button("Hiện trong Finder") {
                if let root = map.root {
                    NSWorkspace.shared.activateFileViewerSelecting([root.appendingPathComponent(sheet.main.file.relativePath)])
                }
            }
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
            MapCanvas(scene: map.scene, overlay: map.overlay, highlight: map.selectedParcel?.ring ?? [], focus: map.focus,
                      darkBackground: map.drawsDark, basemap: map.basemap, hiddenLevels: map.hiddenLevels,
                      controller: map.canvas) { map.pick(at: $0) }
            if map.loading {
                ProgressView()
                    .controlSize(.large)
            } else if let error = map.loadError {
                ContentUnavailableView("Không mở được tờ này", systemImage: "exclamationmark.triangle", description: Text(error))
                    .background(.background)
            } else if map.selectedFile == nil {
                ContentUnavailableView("Chọn một tờ bản đồ", systemImage: "map")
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
        .overlay(alignment: .topLeading) {
            if map.scene != nil, !map.compareOptions.isEmpty { MapCompareControl().padding(10) }
        }
        // Thanh dưới nổi trên bản đồ như ứng dụng Bản đồ, vẫn đứng giữa cửa sổ như ở các khu khác.
        .overlay(alignment: .bottom) { WindowCenteredTabBar() }
        .navigationTitle(title)
        .navigationSubtitle(subtitle)
    }

    private var title: String {
        guard let file = map.selectedFile else { return "Bản đồ" }
        if map.isMerged, let place = map.merged?.place(of: file) { return "Tờ \(place.number)" }
        return file.title
    }

    private var subtitle: String {
        // Chưa mở tờ: tiêu đề đã là "Bản đồ", không lặp ở dòng phụ.
        guard let file = map.selectedFile else { return "" }
        if map.isMerged, let caption = map.merged?.caption(of: file) { return caption }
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

/// "So với bộ" như web: chọn bản vẽ ở bộ khác của tờ 2 cấp đang xem để vẽ chồng (ranh nét đứt màu bộ).
private struct MapCompareControl: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        HStack(spacing: 6) {
            if let source = map.compareSource {
                Circle()
                    .fill(Color(cgColor: MapOverlay.color(MapOverlay.ink(for: source.color), darkBackground: false)))
                    .frame(width: 9, height: 9)
            }
            Picker("So với bộ", selection: Binding(get: { map.compareSource?.file.id ?? "" },
                                                   set: { map.setCompare($0.isEmpty ? nil : $0) })) {
                Text("Không so sánh").tag("")
                ForEach(map.compareOptions, id: \.file.id) { source in
                    Text("\(source.layer) · \(source.file.title)").tag(source.file.id)
                }
            }
            .pickerStyle(.menu)
            .fixedSize()
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 5)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
        .help("So với bộ")
    }
}

// MARK: Thông tin thửa

private struct MapInspector: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        if let parcel = map.selectedParcel {
            ParcelInfo(parcel: parcel, place: map.sheetCaption(map.selectedFile), entries: map.registerEntries(for: parcel))
        } else if let entry = map.selectedRegister {
            Form {
                Section {
                    Text("Tờ \(map.registerSheet(entry)) · Thửa \(entry.parcelText)")
                        .font(.title3.weight(.semibold))
                    Label("Chưa thấy thửa này trên bản đồ", systemImage: "questionmark.circle")
                        .foregroundStyle(.secondary)
                }
                RegisterSection(entry: entry)
            }
            .formStyle(.grouped)
        } else {
            ContentUnavailableView("Chọn một thửa", systemImage: "hand.point.up.left")
        }
    }
}

private struct ParcelInfo: View {
    let parcel: CadastralParcel
    /// Dòng tờ: "Tờ 236 · Đan Hội 60 · Đan Hội-Ở" hay "Tờ 12 · Cẩm Lý".
    let place: String
    let entries: [ParcelRegisterEntry]

    var body: some View {
        let corners = ParcelCorners(ring: parcel.ring)
        Form {
            Section {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Thửa \(parcel.number)")
                        .font(.title2.weight(.semibold))
                        .textSelection(.enabled)
                    Text(place)
                        .foregroundStyle(.secondary)
                }
                if let area = parcel.area {
                    LabeledContent("Diện tích", value: MapFormat.area(area))
                }
                if let ringArea = parcel.ringArea, parcel.area.map({ abs($0 - ringArea) > max(0.5, $0 * 0.01) }) ?? true {
                    LabeledContent("Tính theo ranh", value: MapFormat.area(ringArea))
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
                        .help("Chép bảng toạ độ")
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

// MARK: Lệnh trên thanh công cụ

/// Các nút của khu Bản đồ trên thanh công cụ chính, chỉ biểu tượng. Chưa có thư mục bản đồ thì không nút nào: giữa cửa sổ
/// đã có nút Chọn thư mục….
struct MapActions: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        if map.root != nil { MapToolbarButtons() }
    }
}

private struct MapToolbarButtons: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        Button { map.chooseFolder() } label: { Label("Chọn thư mục bản đồ", systemImage: "folder") }
            .help("Thư mục bản đồ: \(map.root?.path ?? "chưa chọn")")
        Button { map.refreshIndex() } label: { Label("Đọc lại các tờ đã đổi", systemImage: "arrow.clockwise") }
            .help("Đọc lại các tờ đã đổi")
            .disabled(map.root == nil || map.indexing != nil)
        // Level và nền chỉ có việc khi đang xem một tờ.
        if map.scene != nil {
            LevelButton()
            Menu {
                MapBasemapPicker(selection: $map.basemap)
            } label: {
                Label("Nền bản đồ", systemImage: map.basemap == .none ? "map" : "map.fill")
            }
            .help("Nền bản đồ: \(map.basemap.fullTitle)")
            Toggle(isOn: $map.darkBackground) { Label("Nền tối như MicroStation", systemImage: "circle.lefthalf.filled") }
                .help(map.darkBackground ? "Nền trắng như bản in" : "Nền tối như MicroStation")
                .disabled(map.basemap != .none)
        }
        Toggle(isOn: $map.showsInspector) { Label("Thông tin thửa", systemImage: "sidebar.right") }
            .help(map.showsInspector ? "Ẩn thông tin thửa (⌥⌘I)" : "Hiện thông tin thửa (⌥⌘I)")
            .keyboardShortcut("i", modifiers: [.command, .option])
    }
}

/// Dòng Thư mục bản đồ trong Cài đặt › Chung, cùng việc với nút thư mục trên thanh công cụ khu Bản đồ.
struct MapFolderSetting: View {
    @ObservedObject private var map = MapModel.shared

    var body: some View {
        LabeledContent("Thư mục bản đồ") {
            HStack {
                Text(map.root.map { ($0.path as NSString).abbreviatingWithTildeInPath } ?? "Chưa chọn")
                    .lineLimit(1).truncationMode(.middle)
                    .foregroundStyle(map.root == nil ? .secondary : .primary)
                Button("Chọn…") { map.chooseFolder() }
                if map.root != nil {
                    Button { map.revealRoot() } label: { Label("Mở trong Finder", systemImage: "folder") }
                        .labelStyle(.iconOnly)
                        .help("Mở thư mục bản đồ trong Finder")
                }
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
            .help("Level")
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

/// Chọn ảnh nền: không nền, rồi từng loại của Apple và Google.
struct MapBasemapPicker: View {
    @Binding var selection: MapBasemap

    var body: some View {
        Picker("Nền bản đồ", selection: $selection) {
            Label(MapBasemap.none.title, systemImage: MapBasemap.none.systemImage).tag(MapBasemap.none)
            Section("Apple") {
                ForEach(MapBasemap.apple) { Label($0.title, systemImage: $0.systemImage).tag($0) }
            }
            Section("Google") {
                ForEach(MapBasemap.google) { Label($0.title, systemImage: $0.systemImage).tag($0) }
            }
        }
        .pickerStyle(.inline)
    }
}
