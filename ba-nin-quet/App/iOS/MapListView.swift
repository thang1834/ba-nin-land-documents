import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Khu Bản đồ: các tờ đã chép vào máy theo xã (thư mục con xếp gọn trong mục mở ra được), ô tìm tờ/thửa, tên chủ, seri,
/// diện tích như bản Mac. Chạm một tờ hay một kết quả là mở bản đồ; dòng sổ chưa thấy trên bản đồ thì mở thông tin sổ.
/// Thêm bản đồ ở nút "…": Lấy bản đồ từ Mac đã ghép (các bộ bản đồ của giao diện Bá Nin, `MapMacFetch`, cũng tự lấy khi
/// khu này hiện ra) hay Chép từ app Tệp (thư mục xã, thư mục bản đồ gốc hay từng file .dgn, sổ .xlsx).
struct MapListView: View {
    @ObservedObject private var map = MapLibrary.shared
    @ObservedObject private var fetch = MapMacFetch.shared
    @ObservedObject private var sync = PhoneSync.shared
    @Environment(\.scenePhase) private var scenePhase
    @State private var query = ""
    @State private var results: [MapSearchHit]?
    @State private var showingMap = false
    @State private var picking = false
    @State private var deleting: MapSheetFile?
    @State private var confirmsDeleteAll = false

    var body: some View {
        NavigationStack {
            content
                .searchable(text: $query, prompt: "Tờ/thửa, tên chủ, seri")
                .onSubmit(of: .search, openFirstResult)
                .task(id: "\(query)|\(map.indexRevision)") { await search() }
                .safeAreaInset(edge: .bottom) { progress }
                .areaTitle("Bản đồ")
                .toolbar { toolbar }
                .navigationDestination(isPresented: $showingMap) { MapSheetView() }
                .navigationDestination(for: MapRegisterRoute.self) { MapRegisterView(entry: $0.entry) }
                .fileImporter(isPresented: $picking, allowedContentTypes: MapListView.importTypes, allowsMultipleSelection: true) { result in
                    if case .success(let urls) = result { map.importItems(urls) }
                }
                .confirmationDialog("Xóa tờ \(deleting?.title ?? "")?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                                    titleVisibility: .visible, presenting: deleting) { file in
                    Button("Xóa tờ", role: .destructive) { map.delete(file) }
                } message: { _ in
                    Text("Chỉ xóa bản chép trong máy này; bản gốc trên Mac hay trong app Tệp vẫn còn.")
                }
                .confirmationDialog("Xóa mọi bản đồ trong máy?", isPresented: $confirmsDeleteAll, titleVisibility: .visible) {
                    Button("Xóa mọi bản đồ", role: .destructive) {
                        fetch.forgetAll()
                        map.deleteAll()
                    }
                } message: {
                    Text("Các tờ, sổ cấp giấy và chỉ mục trong app sẽ mất; bản gốc trên Mac hay trong app Tệp vẫn còn. App thôi tự lấy bản đồ từ Mac cho tới khi bấm Lấy bản đồ từ Mac.")
                }
        }
        .onAppear {
            map.start()
            fetch.checkQuietly()
        }
        .onChange(of: scenePhase) { _, phase in
            map.scenePhaseChanged(phase)
            if phase == .active { fetch.checkQuietly() }
        }
        // Vừa ghép Mac: lấy luôn bản đồ.
        .onChange(of: sync.peer?.device) { _, device in if device != nil { fetch.checkQuietly() } }
    }

    /// Thư mục, file .dgn (không có kiểu hệ thống: lấy theo đuôi) và sổ .xlsx.
    static let importTypes: [UTType] = [.folder, UTType(filenameExtension: "dgn") ?? .data,
                                         UTType("org.openxmlformats.spreadsheetml.sheet") ?? .spreadsheet]

    private var isSearching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    @ViewBuilder private var content: some View {
        if isSearching {
            List {
                MapSearchResults(results: results, indexing: map.indexing) { open($0) }
            }
            .listStyle(.insetGrouped)
        } else if !map.scanned {
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if map.files.isEmpty {
            ContentUnavailableView {
                Label("Chưa có bản đồ", systemImage: "map")
            } description: {
                if let mac = sync.peer?.name {
                    Text("Lấy các bộ bản đồ của giao diện Bá Nin từ \(mac), hoặc chép thư mục bản đồ (.dgn) từ app Tệp, để xem tờ và tra cứu thửa.")
                } else {
                    Text("Chép thư mục bản đồ (.dgn) từ app Tệp vào máy để xem tờ và tra cứu thửa. Ghép Mac (Cài đặt › Đồng bộ trên Mac) để lấy bản đồ của giao diện Bá Nin.")
                }
            } actions: {
                if let mac = sync.peer?.name {
                    Button("Lấy từ \(mac)") { fetch.fetchNow() }
                        .buttonStyle(.borderedProminent)
                        .disabled(fetch.progress != nil)
                    Button("Chép từ app Tệp") { picking = true }
                        .disabled(map.importing != nil)
                } else {
                    Button("Chép từ app Tệp") { picking = true }
                        .buttonStyle(.borderedProminent)
                        .disabled(map.importing != nil)
                }
            }
        } else {
            List {
                ForEach(map.communes) { commune in
                    Section(commune.name) {
                        ForEach(commune.sheets) { row($0) }
                        ForEach(commune.folders, id: \.name) { folder in
                            DisclosureGroup {
                                ForEach(folder.files) { row($0) }
                            } label: {
                                Label(folder.name, systemImage: "folder")
                            }
                        }
                    }
                }
            }
            .listStyle(.insetGrouped)
        }
    }

    private func row(_ file: MapSheetFile) -> some View {
        Button {
            map.open(file)
            showingMap = true
        } label: {
            HStack {
                Label {
                    Text(file.title)
                } icon: {
                    Image(systemName: "map").foregroundStyle(Color.accentColor)
                }
                Spacer()
                if map.index?.failures[file.id] != nil {
                    Image(systemName: "exclamationmark.triangle")
                        .foregroundStyle(.orange)
                        .accessibilityLabel("Không đọc được thửa của tờ này")
                } else if let count = map.index?.sheets[file.id]?.parcels.count, count > 0 {
                    Text("\(count) thửa")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                Image(systemName: "chevron.right")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.tertiary)
            }
            .contentShape(Rectangle())
        }
        // Hàng mở bản đồ như hàng điều hướng: chữ thường, không tô màu nút.
        .tint(.primary)
        .swipeActions(edge: .trailing) {
            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
            Button { deleting = file } label: { Label("Xóa", systemImage: "trash") }
                .tint(.red)
        }
    }

    /// Một nút "…" như khu Scan, khu Đơn: lấy từ Mac, chép từ app Tệp, xóa mọi bản đồ.
    @ToolbarContentBuilder private var toolbar: some ToolbarContent {
        ToolbarItem(placement: .topBarTrailing) {
            Menu {
                if let mac = sync.peer?.name {
                    Button { fetch.fetchNow() } label: {
                        Label("Lấy bản đồ từ \(mac)", systemImage: "arrow.down.circle")
                    }
                    .disabled(fetch.progress != nil)
                }
                Button { picking = true } label: {
                    Label("Chép từ app Tệp", systemImage: "folder")
                }
                .disabled(map.importing != nil)
                if !map.files.isEmpty {
                    Divider()
                    Button(role: .destructive) { confirmsDeleteAll = true } label: {
                        Label("Xóa mọi bản đồ", systemImage: "trash")
                    }
                }
            } label: {
                Image(systemName: moreSymbol)
            }
            .accessibilityLabel("Tùy chọn bản đồ")
        }
    }

    /// Đang chép hay đang lập chỉ mục: một dòng nhỏ ở đáy; xong thì mất.
    @ViewBuilder private var progress: some View {
        if let fetching = fetch.progress {
            let mac = sync.peer?.name ?? "Mac"
            MapProgressPill(text: fetching.total > 0 ? "Đang lấy bản đồ từ \(mac) \(fetching.done)/\(fetching.total) tệp"
                                                     : "Đang hỏi bản đồ trên \(mac)…",
                            progress: fetching)
        } else if let importing = map.importing {
            MapProgressPill(text: importing.total > 0 ? "Đang chép \(importing.done)/\(importing.total) tệp" : "Đang chép bản đồ…",
                            progress: importing)
        } else if let indexing = map.indexing {
            MapProgressPill(text: "Đang lập chỉ mục \(indexing.done)/\(indexing.total) tờ", progress: indexing)
        }
    }

    private func search() async {
        guard isSearching else {
            results = nil
            return
        }
        try? await Task.sleep(for: .milliseconds(150))
        guard !Task.isCancelled else { return }
        let hits = await map.search(query, commune: map.selectedFile?.commune)
        guard !Task.isCancelled else { return }
        results = hits
    }

    /// Bấm Tìm trên bàn phím: mở kết quả đầu nếu nó có trên bản đồ.
    private func openFirstResult() {
        guard let first = results?.first, first.file != nil else { return }
        open(first)
    }

    private func open(_ hit: MapSearchHit) {
        map.open(hit)
        showingMap = true
    }
}

/// Mở thông tin một dòng sổ cấp giấy (kết quả tìm chưa thấy thửa trên bản đồ).
struct MapRegisterRoute: Hashable {
    let entry: ParcelRegisterEntry
}

/// Kết quả tìm: thửa và tờ thì bấm mở trên bản đồ, dòng sổ chưa thấy trên bản đồ thì mở thông tin sổ.
struct MapSearchResults: View {
    let results: [MapSearchHit]?
    let indexing: MapProgress?
    let onOpen: (MapSearchHit) -> Void

    var body: some View {
        if let results {
            if results.isEmpty {
                Label("Không thấy", systemImage: "magnifyingglass")
                    .foregroundStyle(.secondary)
            } else if results.first?.approximate == true {
                // Không tên nào khớp đúng: nói rõ đây là tên gần giống, để người tra biết bản đồ ghi khác chữ đã gõ.
                Section("Tên gần giống") { rows(results) }
            } else {
                rows(results)
            }
        } else if indexing != nil {
            Label("Đang lập chỉ mục, tìm được khi xong…", systemImage: "hourglass")
                .foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private func rows(_ results: [MapSearchHit]) -> some View {
        ForEach(results) { hit in
            if hit.file == nil, let entry = hit.register {
                NavigationLink(value: MapRegisterRoute(entry: entry)) { label(hit) }
            } else {
                Button { onOpen(hit) } label: { label(hit) }
                    .tint(.primary)
            }
        }
    }

    private func label(_ hit: MapSearchHit) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(hit.title)
                .foregroundStyle(.primary)
            // Dòng sổ chưa thấy thửa trên bản đồ: nói rõ để người tra không chờ bản đồ mở ra.
            let detail = [hit.file == nil ? "Chỉ có trong sổ cấp giấy" : "", hit.subtitle].filter { !$0.isEmpty }
                .joined(separator: " · ")
            if !detail.isEmpty {
                Text(detail)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(2)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
    }
}

/// Dòng tiến độ nổi ở đáy danh sách.
struct MapProgressPill: View {
    let text: String
    let progress: MapProgress

    var body: some View {
        HStack(spacing: 10) {
            if progress.total > 0 {
                ProgressView(value: Double(progress.done), total: Double(progress.total))
                    .frame(width: 70)
            } else {
                ProgressView()
            }
            Text(text)
                .font(.footnote.monospacedDigit())
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 9)
        .background(.regularMaterial, in: Capsule())
        .padding(.bottom, 8)
    }
}
