import SmartDocCore
import SwiftUI

/// Màn xem một tờ bản đồ: bản đồ phủ cả màn hình, nút phóng và thước tỉ lệ nổi ở góc dưới, chạm một thửa thì tô ranh và
/// hiện thẻ thửa gọn phía trên thanh tab (chạm thẻ để xem đủ: sổ cấp giấy, toạ độ đỉnh). Giữ ngón tay trên bản đồ để đọc
/// toạ độ VN-2000 chỗ đó. Kính lúp tìm thửa khác (ưu tiên xã của tờ đang xem) mà không rời bản đồ.
struct MapSheetView: View {
    @ObservedObject private var map = MapLibrary.shared
    @State private var searching = false
    @State private var showingDetails = false
    @State private var showingLevels = false
    @State private var probe: MapPoint?
    /// Chiều cao phần nổi ở đáy (thẻ thửa, toạ độ): bản đồ đưa thửa vào giữa phần còn lại.
    @State private var cardHeight: CGFloat = 0

    var body: some View {
        GeometryReader { proxy in
            MapCanvas(scene: map.scene, overlay: map.overlay, highlight: map.selectedParcel?.ring ?? [], focus: map.focus,
                      darkBackground: map.drawsDark, basemap: map.basemap, hiddenLevels: map.hiddenLevels,
                      obscured: UIEdgeInsets(top: proxy.safeAreaInsets.top, left: proxy.safeAreaInsets.leading,
                                             bottom: proxy.safeAreaInsets.bottom + bottomCard, right: proxy.safeAreaInsets.trailing),
                      controller: map.canvas,
                      onPick: { point, reach in
                          probe = nil
                          map.pick(at: point, reach: reach)
                      },
                      onProbe: { probe = $0 })
                // Bản đồ phủ cả dưới thanh trên, thanh tab; khung đo thì không, để `proxy` biết phần bị thanh che.
                .ignoresSafeArea()
        }
        .overlay { status }
        .overlay(alignment: .bottom) { bottomBar }
        .overlay(alignment: .top) { compareChip }
        .navigationTitle(title)
        .navigationBarTitleDisplayMode(.inline)
        .modifier(MapSubtitle(text: subtitle))
        .toolbarBackground(.visible, for: .navigationBar)
        .toolbar { toolbar }
        .sheet(isPresented: $searching) {
            MapSearchSheet(commune: map.selectedFile?.commune) { hit in
                searching = false
                probe = nil
                map.open(hit)
            }
        }
        .sheet(isPresented: $showingDetails) {
            if let parcel = map.selectedParcel {
                MapParcelDetails(parcel: parcel, place: map.sheetCaption(map.selectedFile), entries: map.registerEntries(for: parcel))
                    .presentationDetents([.medium, .large])
            }
        }
        .sheet(isPresented: $showingLevels) {
            MapLevelSheet()
                .presentationDetents([.medium, .large])
        }
        .onChange(of: map.selectedParcel) { _, parcel in
            if parcel == nil { showingDetails = false }
        }
    }

    /// Thẻ thửa vừa chọn chưa kịp đo: tính sẵn chiều cao thường gặp để thửa được đưa vào giữa phần không bị thẻ che.
    private var bottomCard: CGFloat {
        max(cardHeight, map.selectedParcel != nil ? 104 : 0)
    }

    private var title: String {
        guard let file = map.selectedFile else { return "Bản đồ" }
        if map.isMerged, let place = map.merged?.place(of: file) { return "Tờ \(place.number)" }
        return file.title
    }

    private var subtitle: String? {
        guard let file = map.selectedFile else { return nil }
        if map.isMerged, let caption = map.merged?.caption(of: file) { return caption }
        let place = [file.commune, file.folder].filter { !$0.isEmpty }.joined(separator: " › ")
        return place.isEmpty ? nil : place
    }

    /// Bộ đang so (tờ 2 cấp): một dòng nhỏ dưới thanh tiêu đề, màu của bộ; chạm để chọn bộ khác hay tắt.
    @ViewBuilder private var compareChip: some View {
        if let source = map.compareSource, map.scene != nil {
            Menu { compareChoices } label: {
                HStack(spacing: 6) {
                    Circle()
                        .fill(Color(cgColor: MapOverlay.color(MapOverlay.ink(for: source.color), darkBackground: false)))
                        .frame(width: 8, height: 8)
                    Text("So với \(source.layer) · \(source.file.title)")
                        .font(.footnote)
                        .lineLimit(1)
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(.regularMaterial, in: Capsule())
            }
            .tint(.primary)
            .padding(.top, 6)
            .accessibilityLabel("So với bộ \(source.layer)")
        }
    }

    /// Các bản vẽ khác của tờ 2 cấp đang xem, như ô So với bộ của web.
    @ViewBuilder private var compareChoices: some View {
        Picker("So với bộ", selection: Binding(get: { map.compareSource?.file.id ?? "" },
                                               set: { map.setCompare($0.isEmpty ? nil : $0) })) {
            Text("Không so sánh").tag("")
            ForEach(map.compareOptions, id: \.file.id) { source in
                Text("\(source.layer) · \(source.file.title)").tag(source.file.id)
            }
        }
    }

    @ViewBuilder private var status: some View {
        if map.loading {
            ProgressView()
                .controlSize(.large)
        } else if let error = map.loadError {
            ContentUnavailableView("Không mở được tờ này", systemImage: "exclamationmark.triangle", description: Text(error))
                .background(.background)
        }
    }

    @ToolbarContentBuilder private var toolbar: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarTrailing) {
            if map.index != nil || map.indexing != nil {
                Button { searching = true } label: { Image(systemName: "magnifyingglass") }
                    .accessibilityLabel("Tìm thửa")
            }
            Menu {
                if !map.compareOptions.isEmpty {
                    Menu { compareChoices } label: { Label("So với bộ", systemImage: "square.2.layers.3d") }
                }
                Picker(selection: $map.basemap) {
                    Label(MapBasemap.none.title, systemImage: MapBasemap.none.systemImage).tag(MapBasemap.none)
                    Section("Apple") {
                        ForEach(MapBasemap.apple) { Label($0.title, systemImage: $0.systemImage).tag($0) }
                    }
                    Section("Google") {
                        ForEach(MapBasemap.google) { Label($0.title, systemImage: $0.systemImage).tag($0) }
                    }
                } label: {
                    Label("Nền bản đồ", systemImage: "map")
                    Text(map.basemap.fullTitle)
                }
                .pickerStyle(.menu)
                Toggle(isOn: $map.darkBackground) { Label("Nền tối", systemImage: "circle.lefthalf.filled") }
                    .disabled(map.basemap != .none)
                if map.scene != nil {
                    Button { showingLevels = true } label: { Label("Level", systemImage: "square.3.layers.3d") }
                }
            } label: {
                Image(systemName: moreSymbol)
            }
            .accessibilityLabel("Tùy chọn bản đồ")
        }
    }

    /// Thước tỉ lệ và nút phóng ở trên, thẻ thửa hay toạ độ chạm giữ ở dưới, ngay trên thanh tab.
    private var bottomBar: some View {
        VStack(spacing: 10) {
            HStack(alignment: .bottom) {
                MapScaleBar(viewport: map.canvas.viewport, dark: map.drawsDark)
                    .padding(.leading, 4)
                Spacer()
                if map.scene != nil { zoomButtons }
            }
            VStack(spacing: 8) {
                if let probe { MapProbeChip(point: probe) { self.probe = nil } }
                if let parcel = map.selectedParcel {
                    MapParcelCard(parcel: parcel, sheet: map.sheetTitle(map.selectedFile), holder: map.registerEntries(for: parcel).first?.holder,
                                  onOpen: { showingDetails = true }, onClose: { map.selectedParcel = nil })
                }
            }
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { cardHeight = $0 > 0 ? $0 + 10 : 0 }
        }
        .padding(.horizontal, 12)
        .padding(.bottom, 8)
        .animation(.snappy(duration: 0.25), value: map.selectedParcel)
        .animation(.snappy(duration: 0.25), value: probe)
    }

    private var zoomButtons: some View {
        VStack(spacing: 0) {
            zoomButton("Phóng to", "plus") { map.canvas.zoomIn() }
            Divider().frame(width: 28)
            zoomButton("Thu nhỏ", "minus") { map.canvas.zoomOut() }
            Divider().frame(width: 28)
            zoomButton("Xem cả tờ", "arrow.up.left.and.arrow.down.right") { map.canvas.fitSheet() }
        }
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
        .shadow(color: .black.opacity(0.12), radius: 6, y: 2)
    }

    private func zoomButton(_ title: String, _ symbol: String, _ run: @escaping () -> Void) -> some View {
        Button(action: run) {
            Image(systemName: symbol)
                .font(.system(size: 17, weight: .medium))
                .frame(width: 44, height: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
    }
}

/// Dòng phụ dưới tiêu đề (xã › thư mục) trên iOS 26+.
private struct MapSubtitle: ViewModifier {
    let text: String?

    func body(content: Content) -> some View {
        if #available(iOS 26.0, *), let text {
            content.navigationSubtitle(text)
        } else {
            content
        }
    }
}

private extension View {
    /// Nút biểu tượng 30 điểm nổi trên bản đồ: vùng chạm 44 điểm như Apple khuyên, mà bố cục giữ nguyên cỡ 30.
    func tapTarget() -> some View {
        frame(width: 44, height: 44)
            .contentShape(Rectangle())
            .padding(-7)
    }
}

// MARK: Thẻ thửa

/// Thẻ gọn của thửa đang chọn: số thửa, tờ, diện tích, loại đất, chủ. Chạm để xem đủ.
private struct MapParcelCard: View {
    let parcel: CadastralParcel
    /// "Tờ 236" (tờ 2 cấp) hay "Tờ 60".
    let sheet: String?
    let holder: String?
    let onOpen: () -> Void
    let onClose: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 3) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text("Thửa \(parcel.number)")
                        .font(.headline)
                    if let sheet {
                        Text(sheet)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
                let facts = [(parcel.area ?? parcel.ringArea).map(MapFormat.area), parcel.landUse].compactMap { $0 }
                    .filter { !$0.isEmpty }
                if !facts.isEmpty {
                    Text(facts.joined(separator: " · "))
                        .font(.subheadline)
                }
                if let owner = holder ?? parcel.owner, !owner.isEmpty {
                    Text(owner)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.up")
                .font(.footnote.weight(.semibold))
                .foregroundStyle(.tertiary)
            Button(action: onClose) {
                Image(systemName: "xmark")
                    .font(.footnote.weight(.semibold))
                    .frame(width: 30, height: 30)
                    .background(.quaternary, in: Circle())
                    .tapTarget()
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Bỏ chọn thửa")
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18))
        .shadow(color: .black.opacity(0.12), radius: 8, y: 2)
        .contentShape(RoundedRectangle(cornerRadius: 18))
        .onTapGesture(perform: onOpen)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint("Xem đủ thông tin thửa")
        .transition(.move(edge: .bottom).combined(with: .opacity))
    }
}

/// Toạ độ chỗ giữ ngón tay, như cách ghi của hồ sơ địa chính: X hướng Bắc, Y hướng Đông (VN-2000).
private struct MapProbeChip: View {
    let point: MapPoint
    let onClose: () -> Void

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "mappin")
                .foregroundStyle(.tint)
            Text("X \(MapFormat.coordinate(point.y))   Y \(MapFormat.coordinate(point.x))")
                .font(.footnote.monospacedDigit())
                .lineLimit(1)
                .minimumScaleFactor(0.8)
            Spacer(minLength: 0)
            Button {
                UIPasteboard.general.string = "\(MapFormat.coordinate(point.y))\t\(MapFormat.coordinate(point.x))"
            } label: {
                Image(systemName: "doc.on.doc")
                    .frame(width: 30, height: 30)
                    .tapTarget()
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("Chép toạ độ")
            Button(action: onClose) {
                Image(systemName: "xmark")
                    .font(.footnote.weight(.semibold))
                    .frame(width: 30, height: 30)
                    .tapTarget()
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("Ẩn toạ độ")
        }
        .padding(.leading, 14)
        .padding(.trailing, 6)
        .padding(.vertical, 4)
        .background(.regularMaterial, in: Capsule())
        .transition(.opacity)
    }
}

// MARK: Thông tin thửa

/// Đủ thông tin của thửa: diện tích (nhãn và theo ranh), loại đất, chủ trên bản đồ, các dòng sổ cấp giấy, toạ độ đỉnh.
struct MapParcelDetails: View {
    let parcel: CadastralParcel
    /// Dòng tờ: "Tờ 236 · Đan Hội 60 · Đan Hội-Ở" hay "Tờ 12 · Cẩm Lý".
    let place: String?
    let entries: [ParcelRegisterEntry]
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        let corners = ParcelCorners(ring: parcel.ring)
        NavigationStack {
            Form {
                Section {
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
                ForEach(entries, id: \.self) { MapRegisterSection(entry: $0) }
                if !corners.points.isEmpty {
                    Section {
                        Grid(alignment: .trailing, horizontalSpacing: 10, verticalSpacing: 4) {
                            GridRow {
                                Text("Điểm").gridColumnAlignment(.leading)
                                Text("X (m)")
                                Text("Y (m)")
                                Text("Cạnh")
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
                            }
                        }
                        .minimumScaleFactor(0.7)
                        .textSelection(.enabled)
                    } header: {
                        HStack {
                            Text("Toạ độ đỉnh VN-2000")
                            Spacer()
                            Button {
                                UIPasteboard.general.string = corners.table
                            } label: {
                                Image(systemName: "doc.on.doc")
                            }
                            .accessibilityLabel("Chép bảng toạ độ")
                        }
                    }
                }
            }
            .navigationTitle("Thửa \(parcel.number)")
            .navigationBarTitleDisplayMode(.inline)
            .modifier(MapSubtitle(text: place))
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
            }
        }
    }
}

/// Một dòng sổ cấp giấy.
struct MapRegisterSection: View {
    let entry: ParcelRegisterEntry

    var body: some View {
        Section("Sổ cấp giấy · \(entry.hamlet)") {
            LabeledContent("Hộ", value: entry.holder)
            if let serial = entry.serial, !serial.isEmpty {
                LabeledContent("Số phát hành") { Text(serial).textSelection(.enabled) }
            }
            if let book = entry.bookNumber, !book.isEmpty { LabeledContent("Số vào sổ", value: book) }
            if let date = entry.bookDate, !date.isEmpty { LabeledContent("Ngày vào sổ", value: date) }
            if entry.parcels.count > 1 { LabeledContent("Các thửa", value: entry.parcelText) }
            if let note = entry.note, !note.isEmpty { LabeledContent("Ghi chú", value: note) }
        }
    }
}

/// Dòng sổ cấp giấy mà chưa thấy thửa trên bản đồ (kết quả tìm).
struct MapRegisterView: View {
    let entry: ParcelRegisterEntry

    var body: some View {
        Form {
            Section {
                Label("Chưa thấy thửa này trên bản đồ", systemImage: "questionmark.circle")
                    .foregroundStyle(.secondary)
            }
            MapRegisterSection(entry: entry)
        }
        .navigationTitle("Tờ \(MapLibrary.shared.registerSheet(entry)) · Thửa \(entry.parcelText)")
        .navigationBarTitleDisplayMode(.inline)
    }
}

// MARK: Tìm trên màn bản đồ

/// Tìm khi đang xem bản đồ: số trần ("25") là thửa ở các tờ của xã đang xem, như bản Mac. Chọn thửa thì đóng và mở trên
/// bản đồ; dòng sổ chưa thấy trên bản đồ thì xem ngay trong bảng này.
private struct MapSearchSheet: View {
    let commune: String?
    let onOpen: (MapSearchHit) -> Void
    @ObservedObject private var map = MapLibrary.shared
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""
    @State private var results: [MapSearchHit]?
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack {
            List {
                if !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    MapSearchResults(results: results, indexing: map.indexing, onOpen: onOpen)
                }
            }
            .listStyle(.insetGrouped)
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Tờ/thửa, tên chủ, seri")
            .searchFocused($focused)
            .onSubmit(of: .search) {
                // Tìm lại theo chữ đang gõ: kết quả trên màn có thể còn của chữ trước (tìm chờ 150 ms sau phím cuối).
                let text = query
                Task {
                    if let first = await map.search(text, commune: commune)?.first, first.file != nil, text == query { onOpen(first) }
                }
            }
            .task(id: "\(query)|\(map.indexRevision)") {
                guard !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                    results = nil
                    return
                }
                try? await Task.sleep(for: .milliseconds(150))
                guard !Task.isCancelled else { return }
                let hits = await map.search(query, commune: commune)
                guard !Task.isCancelled else { return }
                results = hits
            }
            .navigationTitle("Tìm thửa")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: MapRegisterRoute.self) { MapRegisterView(entry: $0.entry) }
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
            }
            .onAppear { focused = true }
        }
    }
}

// MARK: Level

/// Bật tắt từng level của tờ đang xem, như bảng Level Display của MicroStation.
private struct MapLevelSheet: View {
    @ObservedObject private var map = MapLibrary.shared
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List(map.scene?.levels ?? []) { level in
                Toggle(isOn: Binding(get: { !map.hiddenLevels.contains(level.number) },
                                     set: { on in
                                         if on { map.hiddenLevels.remove(level.number) } else { map.hiddenLevels.insert(level.number) }
                                     })) {
                    HStack {
                        Text("\(level.number)")
                            .monospacedDigit()
                            .frame(minWidth: 28, alignment: .trailing)
                        if let name = level.name, name != String(level.number) {
                            Text(name).lineLimit(1)
                        }
                        Spacer()
                        Text("\(level.count)")
                            .monospacedDigit()
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .navigationTitle("Level")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItemGroup(placement: .topBarLeading) {
                    let asFile = map.scene?.hiddenLevels ?? []
                    if !map.hiddenLevels.isEmpty || map.hiddenLevels != asFile {
                        Menu {
                            if !map.hiddenLevels.isEmpty {
                                Button("Bật hết") { map.hiddenLevels = [] }
                            }
                            if map.hiddenLevels != asFile {
                                Button("Như file") { map.hiddenLevels = asFile }
                            }
                        } label: {
                            Image(systemName: "arrow.uturn.backward")
                        }
                        .accessibilityLabel("Đặt lại level")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
            }
        }
    }
}
