import Foundation

/// Tự dùng lại GT cho hồ sơ chỉ có GCN khi một người mang nhiều GCN tới cùng lúc: người làm chụp căn cước một lần ở hồ
/// sơ đầu, các GCN sau không chụp lại thẻ. Thuần túy (không đọc ảnh, không đụng kho), để test được không cần Vision; tên
/// người do `HolderNameReader` đọc sẵn.
///
/// Nguồn GT là một hồ sơ khác đã có GT, tạo cách hồ sơ cần GT không quá `window`, và:
/// - mọi tên chủ trên GCN của hồ sơ cần GT đều có trong tên đọc trên GT của nguồn (chồng và vợ đứng tên, GT hai thẻ), hoặc
/// - GCN của nguồn đứng đúng những tên chủ ấy (GCN đứng tên cha mẹ, GT là của người con đi nộp: các GCN sau dùng GT ấy).
///
/// Các nguồn hợp lệ phải cùng một bộ người trên GT; hai bộ người khác nhau (hai người trùng tên trong mười phút) thì
/// không chọn. Đo ngày 15/11/2026 trên dữ liệu thật của app Mac, 80 lần người dùng tự dùng lại GT: luật này chọn đúng
/// 43 lần, không lần nào sai người; còn lại không đọc được tên trên GCN (15), không có nguồn khớp (16) hay có hai bộ
/// người (6) thì để người dùng chọn như trước. Hồ sơ nguồn cách hồ sơ dùng lại trung vị 1,4 phút, 90 % dưới 3,6 phút.
public enum GTAutoReuse {
    /// Hồ sơ nguồn được tạo cách hồ sơ cần GT không quá chừng này (trước hay sau đều được).
    public static let window: TimeInterval = 10 * 60

    /// Một hồ sơ quét để xét, với tên đã đọc. Tên rỗng là chưa đọc được.
    public struct Case: Sendable, Equatable {
        public let id: UUID
        public let createdAt: Date
        public let hasGT: Bool
        /// Tên chủ sử dụng đọc trên GCN.
        public let gcnNames: [String]
        /// Tên người đọc trên GT (mã QR căn cước, không có thì chữ in).
        public let gtNames: [String]

        public init(id: UUID, createdAt: Date, hasGT: Bool, gcnNames: [String], gtNames: [String]) {
            self.id = id
            self.createdAt = createdAt
            self.hasGT = hasGT
            self.gcnNames = gcnNames
            self.gtNames = gtNames
        }
    }

    /// Hồ sơ lấy GT cho `target`; nil khi không chắc. Có nhiều nguồn cùng một bộ người thì lấy hồ sơ tạo gần nhất.
    public static func source(for target: Case, among candidates: [Case]) -> UUID? {
        let owners = keys(target.gcnNames)
        guard !target.hasGT, !owners.isEmpty else { return nil }
        var groups: [Set<String>: [Case]] = [:]
        for candidate in candidates where candidate.id != target.id && candidate.hasGT
            && abs(candidate.createdAt.timeIntervalSince(target.createdAt)) <= window {
            let holders = keys(candidate.gtNames)
            guard !holders.isEmpty else { continue }
            if owners.isSubset(of: holders) || keys(candidate.gcnNames) == owners {
                groups[holders, default: []].append(candidate)
            }
        }
        guard groups.count == 1, let sources = groups.values.first else { return nil }
        return sources.min { distance($0, target) < distance($1, target) }?.id
    }

    /// Các hồ sơ có GT trong khung giờ của `target` mà chưa đọc xong tên GT: đọc xong có thể đổi kết quả, nên chờ.
    public static func waitsForNames(_ target: Case, among candidates: [Case]) -> Bool {
        candidates.contains { candidate in
            candidate.id != target.id && candidate.hasGT && candidate.gtNames.isEmpty
                && abs(candidate.createdAt.timeIntervalSince(target.createdAt)) <= window
        }
    }

    static func keys(_ names: [String]) -> Set<String> {
        Set(names.map { PersonNameKey($0).key }.filter { !$0.isEmpty })
    }

    private static func distance(_ a: Case, _ b: Case) -> TimeInterval { abs(a.createdAt.timeIntervalSince(b.createdAt)) }
}
