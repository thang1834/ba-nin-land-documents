import Foundation

/// Theo dõi thư mục nhận. Dùng khi quét bằng menu Finder: file về đây sẽ tự vào app.
/// File chỉ được xử lý khi kích thước đã ổn định, và chỉ bị xóa sau khi lưu xong.
@MainActor
final class InboxWatcher {
    private let folder: URL
    private let handler: (URL) -> Bool
    private var source: DispatchSourceFileSystemObject?
    private var sizes: [URL: Int] = [:]
    private var handled = Set<URL>()
    private var timer: Timer?
    private static let types: Set<String> = ["pdf", "jpg", "jpeg", "png", "heic"]

    init(folder: URL, handler: @escaping (URL) -> Bool) {
        self.folder = folder
        self.handler = handler
        // Mở thư mục ngoài luồng chính: lần đầu macOS có thể hỏi quyền Documents, cửa sổ không được treo chờ.
        Task.detached { [weak self] in
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let descriptor = open(folder.path, O_EVTONLY)
            await self?.attach(descriptor)
        }
    }

    private func attach(_ descriptor: Int32) {
        guard descriptor >= 0 else { return }
        let source = DispatchSource.makeFileSystemObjectSource(fileDescriptor: descriptor, eventMask: .write, queue: .main)
        source.setEventHandler { [weak self] in MainActor.assumeIsolated { self?.schedule() } }
        source.setCancelHandler { close(descriptor) }
        source.resume()
        self.source = source
        schedule()
    }

    private func schedule() {
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 0.8, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
    }

    private func poll() {
        let items = ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.fileSizeKey])) ?? [])
            .filter { Self.types.contains($0.pathExtension.lowercased()) && !$0.lastPathComponent.hasPrefix(".") }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
        handled.formIntersection(items)
        var waiting = false
        for url in items where !handled.contains(url) {
            let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            if size > 0, sizes[url] == size {
                if handler(url) {
                    handled.insert(url)
                    sizes[url] = nil
                } else {
                    waiting = true
                }
            } else {
                sizes[url] = size
                waiting = true
            }
        }
        if !waiting {
            timer?.invalidate()
            timer = nil
        }
    }
}
