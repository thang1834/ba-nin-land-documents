import CoreGraphics
import CryptoKit
import Foundation
import SmartDocCore

// Local-only audit. No filenames, serials, OCR text, or page images are printed or saved.
// Build as a standalone executable target depending on the unmodified SmartDocCore snapshot.
let root = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL
let fm = FileManager.default
let enumerator = fm.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey], options: [.skipsHiddenFiles])!
let files = enumerator.compactMap { $0 as? URL }.filter {
    $0.pathExtension.lowercased() == "pdf" && (try? $0.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true
}.sorted { $0.path < $1.path }

func digest(_ urls: [URL]) throws -> String {
    var combined = SHA256()
    for url in urls {
        combined.update(data: Data(url.path.utf8))
        combined.update(data: Data(try AppUpdater.sha256(of: url).utf8))
    }
    return combined.finalize().map { String(format: "%02x", $0) }.joined()
}
let before = try digest(files)
struct Item { let url: URL; let truth: Serial; let group: String }
var items: [Item] = []
var metadata: [String: Int] = ["pdf_total": files.count]
var gcns = Set<String>(), gts = Set<String>()
func inc(_ key: String, _ n: Int = 1) { metadata[key, default: 0] += n }
for url in files {
    let group = url.deletingLastPathComponent() == root ? "root_extra" : "lots"
    guard let parsed = Naming.parse(fileName: url.lastPathComponent), let truth = parsed.serial else {
        inc("unparseable_name"); continue
    }
    inc(group + "_" + parsed.kind.rawValue)
    if !parsed.isCanonical { inc("noncanonical_name") }
    if let document = CGPDFDocument(url as CFURL), document.numberOfPages > 0 {
        inc("readable_pdf")
        inc(group + "_" + parsed.kind.rawValue + "_pages_" + String(document.numberOfPages))
    } else { inc("unreadable_pdf") }
    if group == "lots" {
        let key = url.deletingLastPathComponent().path + "/" + truth.compact
        if parsed.kind == .gcn {
            if !gcns.insert(key).inserted { inc("duplicate_gcn") }
        } else {
            if !gts.insert(key).inserted { inc("duplicate_gt") }
        }
    }
    if parsed.kind == .gcn { items.append(Item(url: url, truth: truth, group: group)) }
}
metadata["paired_cases"] = gcns.intersection(gts).count
metadata["missing_gt"] = gcns.subtracting(gts).count
metadata["missing_gcn"] = gts.subtracting(gcns).count
struct Result {
    let group: String
    let status: SerialStatus
    let autoCorrect: Bool
    let suggestionCorrect: Bool
    let truthInCandidates: Bool
    let oneLetter: Bool
    let variantsFailed: Int
    let coverRejected: Bool
    let innerExists: Bool
    let innerAuto: Bool
    let innerWrong: Bool
    let innerRejected: Bool
    let innerLoadFailed: Bool
}
let lock = NSLock()
var rows: [Result] = []
let queue = OperationQueue()
queue.maxConcurrentOperationCount = 2
queue.qualityOfService = .utility
let started = Date()
print("OCR_INPUT gcn=\(items.count) pdf_total=\(files.count)")
for item in items {
    queue.addOperation {
        autoreleasepool {
            // Exact production entry point: only the first PDF page may provide the name.
            let reading = SerialReader().read(files: [item.url])
            var inner: SerialReading?
            let document = CGPDFDocument(item.url as CFURL)
            let hasInner = (document?.numberOfPages ?? 0) > 1
            if hasInner, let page = document?.page(at: 2), let image = ImageTools.render(page: page, maxEdge: 3400) {
                inner = SerialReader().read(image: image)
            }
            let row = Result(group: item.group, status: reading.status,
                autoCorrect: reading.serial == item.truth,
                suggestionCorrect: reading.suggestion == item.truth,
                truthInCandidates: reading.candidates.contains { $0.serial == item.truth },
                oneLetter: item.truth.letters.count == 1, variantsFailed: reading.variantsFailed,
                coverRejected: reading.isContentPage, innerExists: hasInner,
                innerAuto: inner?.status == .auto, innerWrong: inner?.status == .auto && inner?.serial != item.truth,
                innerRejected: inner?.isContentPage == true, innerLoadFailed: hasInner && inner == nil)
            lock.lock()
            rows.append(row)
            if rows.count % 16 == 0 || rows.count == items.count {
                print("OCR_PROGRESS completed=\(rows.count)/\(items.count) elapsed_seconds=\(Int(Date().timeIntervalSince(started)))")
                fflush(stdout)
            }
            lock.unlock()
        }
    }
}
queue.waitUntilAllOperationsAreFinished()
func summary(_ group: String) -> [String: Int] {
    let subset = rows.filter { $0.group == group }
    let auto = subset.filter { $0.status == .auto }
    let suggested = subset.filter { $0.status == .suggested }
    return ["evaluated": subset.count,
        "auto": auto.count, "auto_correct": auto.filter(\.autoCorrect).count,
        "auto_wrong": auto.filter { !$0.autoCorrect }.count,
        "suggested": suggested.count, "suggested_top_correct": suggested.filter(\.suggestionCorrect).count,
        "suggested_top_wrong": suggested.filter { !$0.suggestionCorrect }.count,
        "missing": subset.filter { $0.status == .missing }.count,
        "truth_in_candidates": subset.filter(\.truthInCandidates).count,
        "one_letter_total": subset.filter(\.oneLetter).count,
        "one_letter_auto": subset.filter { $0.oneLetter && $0.status == .auto }.count,
        "variant_failures": subset.reduce(0) { $0 + $1.variantsFailed },
        "covers_rejected_as_content": subset.filter(\.coverRejected).count,
        "inner_pages_evaluated": subset.filter { $0.innerExists && !$0.innerLoadFailed }.count,
        "inner_load_failures": subset.filter(\.innerLoadFailed).count,
        "inner_auto": subset.filter(\.innerAuto).count,
        "inner_auto_wrong": subset.filter(\.innerWrong).count,
        "inner_rejected": subset.filter(\.innerRejected).count]
}
let report: [String: Any] = ["metadata": metadata, "lots": summary("lots"), "root_extra": summary("root_extra"),
    "elapsed_seconds": Int(Date().timeIntervalSince(started)), "sources_unchanged": try digest(files) == before,
    "suggestion_scoring": "actual displayed suggestion; not any candidate"]
print("AGGREGATE_JSON_BEGIN")
print(String(decoding: try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted]), as: UTF8.self))
print("AGGREGATE_JSON_END")
