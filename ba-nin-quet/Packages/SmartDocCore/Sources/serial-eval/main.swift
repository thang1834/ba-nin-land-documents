import CoreGraphics
import Foundation
import SmartDocCore

// Đánh giá bộ đọc seri trên các lô có tên sẵn. Chỉ in thống kê, không in số seri nào.
// Dùng: serial-eval <thư mục chứa các lô>

guard CommandLine.arguments.count > 1 else {
    print("Dùng: serial-eval <thư mục chứa các lô>")
    exit(2)
}
let root = URL(fileURLWithPath: CommandLine.arguments[1])
let fm = FileManager.default

struct Item { let url: URL; let batch: String; let truth: Serial }
var items: [Item] = []
var skipped = 0
for dir in (try? fm.contentsOfDirectory(at: root, includingPropertiesForKeys: [.isDirectoryKey])) ?? [] {
    guard (try? dir.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true, !dir.lastPathComponent.hasPrefix("Bản đồ") else { continue }
    for f in (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? [] {
        guard let parsed = Naming.parse(fileName: f.lastPathComponent), parsed.kind == .gcn else { continue }
        if let s = parsed.serial { items.append(Item(url: f, batch: dir.lastPathComponent, truth: s)) } else { skipped += 1 }
    }
}

var swappedAuto = 0, swappedAutoWrong = 0, swappedTotal = 0, swappedFlagged = 0
var coverFlagged = 0
var portraitCovers = 0, swappedPortrait = 0
var coverMarkers: [Int: Int] = [:], innerMarkers: [Int: Int] = [:]
var innerAutoPrefixes: [String: Int] = [:]
struct Row { let candidates: [SerialCandidate]; let truth: Serial; let complete: Bool; let batch: String; let pattern: String; let status: SerialStatus; let correct: Bool; let inCandidates: Bool; let topVotes: Int; let candidateCount: Int; let singleLetter: Bool }
let lock = NSLock()
var rows: [Row] = []
let queue = OperationQueue()
queue.maxConcurrentOperationCount = 6
let started = Date()
for item in items {
    queue.addOperation {
        autoreleasepool {
            guard let doc = CGPDFDocument(item.url as CFURL) else { return }
            var images: [CGImage] = []
            for i in 1...min(doc.numberOfPages, 2) {
                if let p = doc.page(at: i), let img = ImageTools.render(page: p, maxEdge: 3400) { images.append(img) }
            }
            let r = SerialReader().read(pages: images)
            let pattern = "\(item.truth.letters.count) chữ + \(item.truth.digits.count) số"
            let chosen = r.serial
            // Ca quét ngược trang: nếu trang nội dung nằm đầu thì có tự đặt nhầm không.
            var inner: SerialReading?
            if images.count > 1 { inner = SerialReader().read(image: images[1]) }
            lock.lock()
            if r.isContentPage { coverFlagged += 1 }
            if r.isPortraitCover { portraitCovers += 1 }
            if inner?.isPortraitCover == true { swappedPortrait += 1 }
            coverMarkers[r.contentMarkers, default: 0] += 1
            if let inner {
                swappedTotal += 1
                if inner.isContentPage { swappedFlagged += 1 }
                innerMarkers[inner.contentMarkers, default: 0] += 1
                if inner.status == .auto {
                    swappedAuto += 1
                    if inner.serial != item.truth { swappedAutoWrong += 1 }
                    if let s = inner.serial { innerAutoPrefixes[s.letters, default: 0] += 1 }
                }
            }
            rows.append(Row(candidates: r.candidates, truth: item.truth, complete: r.variantsFailed == 0, batch: item.batch, pattern: pattern, status: r.status,
                            correct: chosen == item.truth,
                            inCandidates: r.candidates.contains { $0.serial == item.truth },
                            topVotes: r.candidates.first?.votes ?? 0, candidateCount: r.candidates.count,
                            singleLetter: item.truth.letters.count == 1))
            lock.unlock()
        }
    }
}
queue.waitUntilAllOperationsAreFinished()

let auto = rows.filter { $0.status == .auto }
let wrong = auto.filter { !$0.correct }.count
print("hồ sơ:", rows.count, "| bỏ qua tên không hợp lệ:", skipped, "| thời gian:", Int(Date().timeIntervalSince(started)), "s")
print("tự đặt:", auto.count, "| đúng:", auto.count - wrong, "| SAI:", wrong)
print(String(format: "tỷ lệ tự đặt: %.1f%% | false-accept: %.2f%% | cận trên 95%% khi 0 sai: %.1f%%",
             100 * Double(auto.count) / Double(max(rows.count, 1)),
             100 * Double(wrong) / Double(max(auto.count, 1)),
             300 / Double(max(auto.count, 1))))
print("đề xuất (vàng):", rows.filter { $0.status == .suggested }.count, "| đề xuất đúng:", rows.filter { $0.status == .suggested && $0.inCandidates && $0.topVotes > 0 }.count)
print("không đọc được (đỏ):", rows.filter { $0.status == .missing }.count)
print("đúng seri nằm trong ứng viên:", rows.filter(\.inCandidates).count)
print("\ntheo mẫu seri:")
for p in Set(rows.map(\.pattern)).sorted() {
    let c = rows.filter { $0.pattern == p }
    let a = c.filter { $0.status == .auto }
    print(" ", p, "| tổng", c.count, "| tự đặt", a.count, "| sai", a.filter { !$0.correct }.count, "| trong ứng viên", c.filter(\.inCandidates).count)
}
print("\ntheo lô (kiểm chứng chéo, quy tắc không học từ dữ liệu):")
for b in Set(rows.map(\.batch)).sorted() {
    let c = rows.filter { $0.batch == b }
    let a = c.filter { $0.status == .auto }
    print(" ", b, "| tổng", c.count, "| tự đặt", a.count, "| sai", a.filter { !$0.correct }.count)
}
print("\nđộ nhạy số phiếu (chỉ 1 ứng viên, tiền tố 1 chữ):")
for v in 2...5 {
    let c = rows.filter { $0.singleLetter && $0.candidateCount == 1 && $0.topVotes >= v }
    print("  >=\(v) phiếu: \(c.count) hồ sơ, trong đó đúng \(c.filter(\.inCandidates).count)")
}

print("\nquét ngược trang (trang nội dung nằm đầu):")
print("  đánh giá \(swappedTotal) | tự đặt \(swappedAuto) | trong đó sai \(swappedAutoWrong)")
print("  trang nội dung bị nhận ra: \(swappedFlagged)/\(swappedTotal) | bìa bị nhận nhầm là nội dung: \(coverFlagged)/\(rows.count)")
print("  nhận là bìa dọc: bìa \(portraitCovers)/\(rows.count) | trang nội dung \(swappedPortrait)/\(swappedTotal)")
print("  số dấu hiệu trên bìa:", coverMarkers.sorted { $0.key < $1.key }, "| trên trang nội dung:", innerMarkers.sorted { $0.key < $1.key })
print("  tiền tố của ca còn tự đặt:", innerAutoPrefixes.sorted { $0.key < $1.key })
