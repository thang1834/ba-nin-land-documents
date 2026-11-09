import CryptoKit
import Foundation

/// Thông tin rẻ từ `lstat`, chỉ để biết có cần đọc lại file không.
/// `changed` (ctime) đổi cả khi ghi đè tại chỗ rồi trả lại giờ sửa.
struct FileStamp: Equatable {
    fileprivate let identity: [Int]
    private let changed: [Int]
    let size: Int

    init?(_ url: URL) {
        var info = stat()
        guard lstat(url.path, &info) == 0 else { return nil }
        size = Int(info.st_size)
        identity = [Int(info.st_dev), Int(info.st_ino), size, info.st_mtimespec.tv_sec, info.st_mtimespec.tv_nsec,
                    info.st_birthtimespec.tv_sec, info.st_birthtimespec.tv_nsec]
        changed = [info.st_ctimespec.tv_sec, info.st_ctimespec.tv_nsec]
    }
}

/// Một bản cụ thể của file. Đường dẫn không đủ: file mới có thể vào đúng tên cũ, kể cả khi giống hệt byte.
/// So cả nội dung vì giờ sửa có thể bị trả lại. Không so `ctime` vì đổi tên và gắn nhãn Finder làm nó đổi.
struct FileVersion: Hashable, Sendable {
    private let identity: [Int]
    private let digest: Data

    init?(_ url: URL) {
        guard let stamp = FileStamp(url), let data = try? Data(contentsOf: url, options: .mappedIfSafe) else { return nil }
        identity = stamp.identity
        digest = Data(SHA256.hash(data: data))
    }
}

/// Bản đã đọc từ thư mục nhận. Bản này nằm yên ở đó tới khi lưu xong.
struct InboxFile: Hashable, Sendable {
    let url: URL
    let version: FileVersion

    /// Chỉ xóa đúng bản đã lưu. Kiểm rồi mới xóa theo đường dẫn thì file mới vào giữa hai bước sẽ mất,
    /// nên đổi tên trước: từ đó file đang kiểm không thể bị thay nữa, sai bản thì trả lại.
    /// Trả false khi đúng bản này còn nằm lại vì thư mục không cho dọn.
    @discardableResult
    func removeIfUnchanged() -> Bool {
        guard FileVersion(url) == version else { return true }
        let claim = url.deletingLastPathComponent().appendingPathComponent(".smartdoc-\(UUID().uuidString)")
        guard rename(url.path, claim.path) == 0 else { return FileVersion(url) != version }
        if FileVersion(claim) == version {
            unlink(claim.path)
        } else {
            restore(claim)
        }
        return true
    }

    /// Không ghi đè: tên cũ lại có file thì giữ dưới tên khác để watcher vẫn thấy.
    private func restore(_ claim: URL) {
        let stem = url.deletingPathExtension().lastPathComponent
        for number in 1...99 {
            let name = number == 1 ? url : url.deletingLastPathComponent().appendingPathComponent("\(stem) \(number).\(url.pathExtension)")
            if renamex_np(claim.path, name.path, UInt32(RENAME_EXCL)) == 0 { return }
        }
    }
}

/// Theo dõi thư mục nhận. Dùng khi quét bằng menu Finder: file về đây sẽ tự vào app.
/// File chỉ được xử lý khi kích thước đã ổn định, và chỉ bị xóa sau khi lưu xong.
@MainActor
final class InboxWatcher {
    enum Intake { case accepted, busy, waitForChange }
    private var unfinished: [URL: DispatchSourceFileSystemObject] = [:]
    let folder: URL
    private let handler: (URL, FileVersion) -> Intake
    private var source: DispatchSourceFileSystemObject?
    /// Dấu thấy ở lượt trước: giống nhau hai lượt liền mới coi là đã ghi xong.
    private var seen: [URL: FileStamp] = [:]
    private var handled: [URL: FileVersion] = [:]
    /// Dấu của bản đã xử lý: chưa đổi thì khỏi đọc lại file.
    private var settled: [URL: FileStamp] = [:]
    private var timer: Timer?
    private var stopped = false
    private static let types: Set<String> = ["pdf", "jpg", "jpeg", "png", "heic"]

    init(folder: URL, handler: @escaping (URL, FileVersion) -> Intake) {
        self.folder = folder
        self.handler = handler
        // Mở thư mục ngoài luồng chính: lần đầu macOS có thể hỏi quyền Documents, cửa sổ không được treo chờ.
        Task.detached { [weak self] in
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let descriptor = open(folder.path, O_EVTONLY)
            if let self { await self.attach(descriptor) }
            else if descriptor >= 0 { close(descriptor) }
        }
    }

    /// Dừng hẳn: file còn trong thư mục giữ nguyên, kể cả thư mục mở xong sau lúc này.
    func stop() {
        stopped = true
        for watch in unfinished.values { watch.cancel() }
        unfinished.removeAll()
        timer?.invalidate()
        timer = nil
        source?.cancel()
        source = nil
        seen.removeAll()
        handled.removeAll()
        settled.removeAll()
    }

    private func attach(_ descriptor: Int32) {
        guard descriptor >= 0 else { return }
        guard !stopped else {
            close(descriptor)
            return
        }
        let source = DispatchSource.makeFileSystemObjectSource(fileDescriptor: descriptor, eventMask: .write, queue: .main)
        source.setEventHandler { [weak self] in MainActor.assumeIsolated { self?.schedule() } }
        source.setCancelHandler { close(descriptor) }
        source.resume()
        self.source = source
        schedule()
    }

    /// Xem lại thư mục. Ghi đè tại chỗ không báo sự kiện thư mục, nên nơi gọi đánh thức sau khi dọn file.
    func schedule() {
        guard !stopped, timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 0.8, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
    }

    private func watchForCompletion(_ url: URL, stamp: FileStamp) -> Bool {
        unfinished.removeValue(forKey: url)?.cancel()
        let fd = open(url.path, O_EVTONLY | O_NOFOLLOW)
        guard fd >= 0 else { return false }
        let watch = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd,
            eventMask: [.write, .extend, .rename, .delete, .revoke, .attrib], queue: .main)
        watch.setEventHandler { [weak self] in MainActor.assumeIsolated { self?.schedule() } }
        watch.setCancelHandler { close(fd) }
        unfinished[url] = watch
        watch.resume()
        return FileStamp(url) == stamp
    }

    private func poll() {
        guard !stopped else { return }
        let items = ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.fileSizeKey])) ?? [])
            .filter { Self.types.contains($0.pathExtension.lowercased()) && !$0.lastPathComponent.hasPrefix(".") }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
        let present = Set(items)
        for url in Array(unfinished.keys) where !present.contains(url) { unfinished.removeValue(forKey: url)?.cancel() }
        handled = handled.filter { present.contains($0.key) }
        settled = settled.filter { items.contains($0.key) }
        var waiting = false
        for url in items {
            guard let stamp = FileStamp(url), settled[url] != stamp else { continue }
            guard stamp.size > 0, seen[url] == stamp else {
                seen[url] = stamp
                waiting = true
                continue
            }
            guard let version = FileVersion(url) else { continue }
            // Chỉ đổi thuộc tính như nhãn Finder thì vẫn là bản cũ.
            switch handled[url] == version ? Intake.accepted : handler(url, version) {
            case .accepted:
                unfinished.removeValue(forKey: url)?.cancel()
                handled[url] = version
                settled[url] = stamp
                seen[url] = nil
            case .waitForChange:
                if watchForCompletion(url, stamp: stamp) {
                    settled[url] = stamp
                    seen[url] = nil
                } else { waiting = true }
            case .busy:
                waiting = true
            }
        }
        if !waiting {
            timer?.invalidate()
            timer = nil
        }
    }
}
