import CoreGraphics
import Foundation
import Vision

/// Thôn của một hồ sơ quét, đọc từ chữ trên các trang GCN bằng Vision trên máy, để app iPhone xếp hồ sơ vào lô
/// `dd.MM.yy_<Thôn>` (`Naming.batchName(for:hamlet:)`).
///
/// GCN ghi địa chỉ theo đơn vị cũ (huyện Lục Nam, Bắc Giang), nên thôn cũ được đổi sang thôn mới theo bảng người dùng xác
/// nhận ngày 14/11/2026, rồi khớp với danh sách thôn trong Cài đặt › Địa bàn. Ưu tiên địa chỉ thửa (trang có "Thửa đất số",
/// "Tờ bản đồ số"); không có mới dùng địa chỉ khác trên GCN (địa chỉ thường trú của chủ ở trang 1). Không chắc thì không đoán:
/// thôn chưa có trong bảng, hai thôn khác nhau, hay thôn mới không có trong danh sách đều trả nil.
public enum HamletReader {
    /// Thôn cũ → thôn mới (người dùng xác nhận 14/11/2026), khóa viết theo `key`. Thôn cũ khác thì chưa biết, không đoán.
    static let renamed: [String: String] = [
        "kieu bac": "Tam Kiệu", "kieu dong": "Tam Kiệu", "ho dau": "Tam Kiệu",
        "ho chuc": "Trung Tâm",
        // Thôn của xã Đan Hội cũ.
        "buoi": "Đan Hội", "trieu": "Đan Hội",
    ]
    /// Xã cũ nhập trọn vào một thôn mới: "thôn …, xã Đan Hội" là Đan Hội dù thôn cũ nào.
    static let communes: [String: String] = ["dan hoi": "Đan Hội"]

    /// Dòng có những chữ này nói về nơi ở của người (địa chỉ thường trú), không phải địa chỉ thửa.
    static let ownerMarkers = ["thuong tru", "cu tru", "ho khau"]
    /// Trang có những chữ này là trang thửa đất: địa chỉ trên đó là địa chỉ thửa.
    static let parcelMarkers = ["thua dat so", "to ban do so", "dia chi thua dat"]
    /// Tìm tên xã cũ trong chừng này chữ sau tên thôn.
    static let communeWindow = 8

    /// Một lần nhắc tới thôn: thôn mới (chưa khớp danh sách), nil khi thôn lạ.
    struct Mention: Equatable {
        let target: String?
        let owner: Bool
    }

    // MARK: Chữ

    /// Chữ thường không dấu, `đ` thành `d`, chỉ chữ và số cách nhau một dấu cách: "Thôn Kiệu Bắc," → "thon kieu bac".
    static func key(_ text: String) -> String {
        let folded = text.precomposedStringWithCanonicalMapping
            .replacingOccurrences(of: "đ", with: "d").replacingOccurrences(of: "Đ", with: "D")
            .folding(options: [.diacriticInsensitive, .caseInsensitive, .widthInsensitive], locale: nil)
        var out = ""
        var gap = true
        for character in folded {
            if character.isLetter || character.isNumber {
                out.append(character)
                gap = false
            } else if !gap {
                out.append(" ")
                gap = true
            }
        }
        return out.trimmingCharacters(in: .whitespaces)
    }

    /// Thôn mới của chữ trên các trang GCN (mỗi trang một danh sách dòng, theo thứ tự trang), đúng như viết trong
    /// `choices` (danh sách thôn của Cài đặt › Địa bàn). Nil khi không chắc.
    public static func hamlet(pages: [[String]], among choices: [String]) -> String? {
        var byKey: [String: String] = [:]
        for choice in choices where !key(choice).isEmpty { byKey[key(choice)] = byKey[key(choice)] ?? choice }
        guard !byKey.isEmpty else { return nil }
        // Tên thôn tìm sau chữ "thôn": thôn mới trong danh sách và thôn cũ trong bảng.
        var known: [(words: [Substring], target: String)] = byKey.map { ($0.key.split(separator: " "), $0.value) }
        known += renamed.map { ($0.key.split(separator: " "), $0.value) }
        known.sort { $0.words.count > $1.words.count }

        var parcel: [Mention] = [], other: [Mention] = []
        for lines in pages {
            let isParcelPage = parcelMarkers.contains { marker in lines.contains { key($0).contains(marker) } }
            for mention in mentions(in: lines, known: known) {
                if isParcelPage, !mention.owner { parcel.append(mention) } else { other.append(mention) }
            }
        }
        let chosen = parcel.isEmpty ? other : parcel
        guard !chosen.isEmpty, chosen.allSatisfy({ $0.target != nil }) else { return nil }
        let targets = Set(chosen.compactMap(\.target).map(key))
        guard targets.count == 1, let only = targets.first else { return nil }
        return byKey[only]
    }

    /// Các lần nhắc tới thôn trên một trang: sau mỗi chữ "thôn" là tên thôn đã biết (dài nhất trước), không thì thôn lạ;
    /// "xã Đan Hội" (xã cũ) ngay sau đó, hay đứng riêng, là Đan Hội. Tên có thể vắt sang dòng sau.
    static func mentions(in lines: [String], known: [(words: [Substring], target: String)]) -> [Mention] {
        var words: [(word: Substring, line: Int)] = []
        var lineKeys: [String] = []
        for (index, line) in lines.enumerated() {
            let text = key(line)
            lineKeys.append(text)
            words += text.split(separator: " ").map { ($0, index) }
        }
        func owner(_ line: Int) -> Bool {
            let near = [line - 1, line].filter { $0 >= 0 }.map { lineKeys[$0] }
            return ownerMarkers.contains { marker in near.contains { $0.contains(marker) } }
        }
        func matches(_ name: [Substring], at start: Int) -> Bool {
            start + name.count <= words.count && name.indices.allSatisfy { words[start + $0].word == name[$0] }
        }
        /// Xã cũ trong khoảng `range` của chữ: vị trí chữ "xã" và thôn mới của nó.
        func commune(in range: Range<Int>) -> (at: Int, target: String)? {
            for index in range where index < words.count && words[index].word == "xa" {
                for (name, target) in communes where matches(name.split(separator: " "), at: index + 1) {
                    return (index, target)
                }
            }
            return nil
        }

        var found: [Mention] = []
        var used = Set<Int>()
        var index = 0
        while index < words.count {
            guard words[index].word == "thon" else {
                index += 1
                continue
            }
            let start = index + 1
            let name = known.first { matches($0.words, at: start) }
            let after = start + (name?.words.count ?? 0)
            let old = commune(in: after..<min(after + communeWindow, words.count))
            if let old { used.insert(old.at) }
            found.append(Mention(target: old?.target ?? name?.target, owner: owner(words[index].line)))
            index = after
        }
        // "xã Đan Hội" không đi sau tên thôn nào (địa chỉ chỉ ghi xứ đồng, xã).
        for index in words.indices where words[index].word == "xa" && !used.contains(index) {
            guard let old = commune(in: index..<(index + 1)) else { continue }
            found.append(Mention(target: old.target, owner: owner(words[index].line)))
        }
        return found
    }

    // MARK: Ảnh

    /// Các dòng chữ trên một trang đã xoay đúng chiều, theo thứ tự Vision trả. Nil khi Vision lỗi.
    public static func lines(in image: CGImage) -> [String]? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        request.recognitionLanguages = ["vi-VT"]
        let handler = VNImageRequestHandler(cgImage: image, orientation: .up, options: [:])
        guard (try? handler.perform([request])) != nil else { return nil }
        return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    }

    /// Đọc thôn trên các trang GCN đã lưu (JPEG hay PDF một trang, kèm góc xoay của trang). Chạy Vision, nên gọi ngoài
    /// luồng chính. Trang không mở được hay Vision lỗi thì bỏ trang ấy.
    public static func read(files: [(url: URL, rotation: Int)], among choices: [String]) -> String? {
        guard !choices.isEmpty else { return nil }
        var pages: [[String]] = []
        for file in files {
            guard let image = ImageTools.loadImage(url: file.url, maxEdge: 3000) else { continue }
            let upright = ImageTools.rotated(image, degrees: file.rotation) ?? image
            if let lines = lines(in: upright) { pages.append(lines) }
        }
        return hamlet(pages: pages, among: choices)
    }
}

extension FormSyncBase {
    /// Lô và hồ sơ đã lên ít nhất một Mac đã ghép, theo các file ghi nhớ đồng bộ (`base-<mã Mac>.json`) trong `directory`.
    /// Hồ sơ máy này đã xóa mà Mac vẫn giữ cũng tính. Chưa ghép, chưa đồng bộ lần nào thì rỗng.
    public static func onPeers(in directory: URL) -> (batches: Set<UUID>, cases: Set<UUID>) {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        var batches = Set<UUID>(), cases = Set<UUID>()
        for file in files where file.lastPathComponent.hasPrefix("base-") && file.pathExtension == "json" {
            guard let data = try? Data(contentsOf: file),
                  let base = try? FormSync.decoder.decode(FormSyncBase.self, from: data) else { continue }
            for (id, entry) in base.batches {
                if let id = UUID(uuidString: id) { batches.insert(id) }
                let ids = Array(entry.local.keys) + Array(entry.remote.keys) + (entry.hidden ?? [])
                cases.formUnion(ids.compactMap(UUID.init(uuidString:)))
            }
        }
        return (batches, cases)
    }
}
