import PDFKit
import SmartDocCore
import SwiftUI

/// Bản xem PDF đã dựng của vài hồ sơ gần đây, theo khóa của `AppModel.casePreview`. Lướt danh sách hồ sơ (phím mũi tên, quay
/// lại hồ sơ vừa xem, đổi GCN / GT) thì mở ngay thay vì dựng lại. Cùng khóa đang dựng thì chờ chung một lượt. Chỉ giữ bản dựng
/// được; trang không đọc được thì lần sau dựng lại.
@MainActor
final class CasePreviewCache {
    /// Một bản xem chừng 3–6 MB (ảnh trang giữ nguyên trong PDF).
    private let limit = 12
    private var documents: [String: PDFDocument] = [:]
    /// Khóa theo thứ tự dùng gần nhất, cũ nhất đầu mảng.
    private var order: [String] = []
    private var running: [String: Task<AppModel.CasePreview, Never>] = [:]

    func preview(_ key: String, build: @escaping @MainActor () async -> AppModel.CasePreview) async -> AppModel.CasePreview {
        if let document = documents[key] {
            touch(key)
            return .ready(document)
        }
        if let task = running[key] { return await task.value }
        // Không gắn với lượt xem đã gọi: người dùng lướt qua thì bản đang dựng vẫn xong và vào bộ đệm cho lần sau.
        let task = Task { await build() }
        running[key] = task
        let result = await task.value
        running[key] = nil
        if case .ready(let document) = result { keep(document, for: key) }
        return result
    }

    private func touch(_ key: String) {
        order.removeAll { $0 == key }
        order.append(key)
    }

    private func keep(_ document: PDFDocument, for key: String) {
        documents[key] = document
        touch(key)
        while order.count > limit {
            documents[order.removeFirst()] = nil
        }
    }
}


/// Vòng quay chỉ hiện khi chờ quá một nhịp: bản xem đã dựng sẵn mở xong trước đó, khung xem không chớp vòng quay.
struct DelayedProgress: View {
    let title: String
    var delay: Duration = .milliseconds(250)
    @State private var visible = false

    var body: some View {
        ZStack {
            if visible { ProgressView(title).transition(.opacity) }
        }
        .frame(maxWidth: .infinity)
        .task {
            try? await Task.sleep(for: delay)
            withAnimation(.easeIn(duration: 0.15)) { visible = true }
        }
    }
}

/// Tên người của hồ sơ quét cạnh ô số seri, như dòng dưới số seri ở danh sách: tên đọc trên GT, không có thì chủ sử dụng
/// trên GCN. Chưa đọc xong thì không hiện gì.
struct HolderNameLabel: View {
    let record: CaseRecord
    @ObservedObject private var names = AppModel.shared.holderNames

    var body: some View {
        if let name = names.persons(for: record).first?.name {
            Text(name)
                .font(.title3)
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .truncationMode(.tail)
                .textSelection(.enabled)
                .help(name)
        }
    }
}
