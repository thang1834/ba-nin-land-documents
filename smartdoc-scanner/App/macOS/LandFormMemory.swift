import Foundation
import SmartDocCore

/// Những gì khu Đăng ký đất đai nhớ giữa các đơn và các lần mở app: danh sách địa bàn, địa bàn và mẫu vừa dùng, thôn chọn
/// lần trước ở từng địa bàn, loại đất / thời hạn / nguồn gốc của dòng mẫu vừa dùng. Dùng lại đúng khóa `UserDefaults` của bản 1.0.71 nên địa bàn đã khai vẫn còn.
@MainActor
final class LandFormMemory: ObservableObject {
    /// Test thay bằng một bản dùng `UserDefaults` riêng để không đụng cài đặt thật.
    static var shared = LandFormMemory()

    enum Keys {
        static let localities = "landFormLocalities"
        static let locality = "landFormLocality"
        static let template = "landFormTemplate"
        static let parcelDefaults = "landFormParcelDefaults"
        static let parcelColumns = "landFormParcelColumns"
        static let hamlets = "landFormHamlets"
    }

    let defaults: UserDefaults
    @Published private(set) var localities: [LandLocality]
    /// Địa bàn vừa dùng: đơn mới lấy địa bàn này.
    @Published private(set) var localityID: UUID?
    /// Địa bàn mà Cài đặt › Địa bàn cần mở tới (ô Địa bàn của đơn bấm bánh răng). Tab Địa bàn nhận xong thì đặt lại nil.
    @Published var settingsFocus: UUID?
    /// Thứ tự cột Tờ, Thửa, Diện tích của bảng thửa (kéo đầu cột để đổi). Chỉ là chỗ gõ: đơn in vẫn theo mẫu.
    @Published private(set) var parcelColumns: [ParcelCell.Column]

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        parcelColumns = ParcelCell.Column.order(stored: defaults.string(forKey: Keys.parcelColumns))
        let stored = defaults.data(forKey: Keys.localities).flatMap { try? JSONDecoder().decode([LandLocality].self, from: $0) } ?? []
        // Địa bàn khai từ bản trước mà chưa có mã xã: lấy mã đã biết của địa bàn cùng tên.
        let saved = stored.map(\.withKnownCommuneCode)
        localities = saved
        if saved != stored { defaults.set(try? JSONEncoder().encode(saved), forKey: Keys.localities) }
        let chosen = defaults.string(forKey: Keys.locality).flatMap(UUID.init(uuidString:))
        localityID = saved.contains { $0.id == chosen } ? chosen : saved.first?.id
    }

    var locality: LandLocality? { localities.first { $0.id == localityID } }

    /// Mẫu vừa dùng: đơn mới mở bằng mẫu này.
    var template: LandFormTemplate {
        get { defaults.string(forKey: Keys.template).flatMap(LandFormTemplate.init(rawValue:)) ?? .residential }
        set { defaults.set(newValue.rawValue, forKey: Keys.template) }
    }

    /// Loại đất, thời hạn, nguồn gốc của dòng mẫu vừa dùng ở bảng nhiều thửa. Địa chỉ không nhớ: mỗi người một thôn, điền
    /// sẵn địa chỉ của người trước là sai mà khó thấy.
    var parcelDefaults: LandParcel {
        get {
            guard let data = defaults.data(forKey: Keys.parcelDefaults),
                  let saved = try? JSONDecoder().decode(LandParcel.self, from: data) else { return LandParcel() }
            return LandParcel(landUse: saved.landUse, term: saved.term, origin: saved.origin)
        }
        set {
            let kept = LandParcel(landUse: newValue.landUse, term: newValue.term, origin: newValue.origin)
            defaults.set(try? JSONEncoder().encode(kept), forKey: Keys.parcelDefaults)
        }
    }

    /// Đổi thứ tự cột của bảng thửa; nhớ cho mọi đơn và các lần mở app sau. Thứ tự chuẩn thì xóa khóa đã lưu.
    func arrangeParcelColumns(_ order: [ParcelCell.Column]) {
        let order = ParcelCell.Column.order(stored: ParcelCell.Column.stored(order))
        guard order != parcelColumns else { return }
        parcelColumns = order
        if order == ParcelCell.Column.standard {
            defaults.removeObject(forKey: Keys.parcelColumns)
        } else {
            defaults.set(ParcelCell.Column.stored(order), forKey: Keys.parcelColumns)
        }
    }

    /// Thôn chọn lần trước ở mỗi địa bàn, theo mã địa bàn. Lưu dạng JSON.
    private var chosenHamlets: [String: String] {
        get { defaults.data(forKey: Keys.hamlets).flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:] }
        set { defaults.set(try? JSONEncoder().encode(newValue), forKey: Keys.hamlets) }
    }

    /// Thôn chọn lần trước ở địa bàn này, viết đúng như trong danh sách thôn của nó; nil khi chưa chọn lần nào hoặc thôn
    /// đó nay không còn trong danh sách.
    func hamlet(for locality: LandLocality?) -> String? {
        guard let locality, let saved = chosenHamlets[locality.id.uuidString].map(LandForm.tidy), !saved.isEmpty else { return nil }
        return locality.hamlets.first { LandForm.tidy($0).compare(saved, options: [.caseInsensitive]) == .orderedSame }
    }

    /// Nhớ thôn người dùng vừa chọn trong danh sách thôn của địa bàn: đơn mới của địa bàn này lấy sẵn thôn đó. Bỏ chọn
    /// thôn không xóa thôn đã nhớ.
    func remember(hamlet: String, for locality: LandLocality?) {
        guard let locality, !LandForm.tidy(hamlet).isEmpty, locality.hamlets.contains(hamlet) else { return }
        var all = chosenHamlets
        guard all[locality.id.uuidString] != hamlet else { return }
        all[locality.id.uuidString] = hamlet
        chosenHamlets = all
    }

    func choose(_ id: UUID?) {
        guard localityID != id, id == nil || localities.contains(where: { $0.id == id }) else { return }
        localityID = id
        defaults.set(id?.uuidString, forKey: Keys.locality)
    }

    /// Thêm hoặc sửa một địa bàn. `choosing`: chọn luôn làm địa bàn của đơn mới (Cài đặt › Địa bàn sửa mà không đổi địa
    /// bàn đang làm); chưa có địa bàn nào được chọn thì vẫn chọn.
    func upsert(_ locality: LandLocality, choosing: Bool = true) {
        // Ô mã xã bỏ trống mà địa bàn này đã biết mã: điền luôn, để mã hồ sơ của đơn có ngay.
        let locality = locality.withKnownCommuneCode
        if let index = localities.firstIndex(where: { $0.id == locality.id }) {
            // Cài đặt ghi theo từng chữ gõ: bản không đổi thì khỏi ghi và khỏi báo các đơn đang mở.
            if localities[index] != locality {
                localities[index] = locality
                store()
            }
        } else {
            localities.append(locality)
            store()
        }
        if choosing || localityID == nil { choose(locality.id) }
    }

    func remove(locality id: UUID) {
        localities.removeAll { $0.id == id }
        store()
        if chosenHamlets[id.uuidString] != nil { chosenHamlets[id.uuidString] = nil }
        if localityID == id {
            localityID = localities.first?.id
            defaults.set(localityID?.uuidString, forKey: Keys.locality)
        }
    }

    private func store() {
        defaults.set(try? JSONEncoder().encode(localities), forKey: Keys.localities)
    }

    private static func sameName(_ a: LandLocality, _ b: LandLocality) -> Bool {
        let name = LandForm.tidy(a.name)
        return !name.isEmpty && a.level == b.level && name.compare(LandForm.tidy(b.name), options: [.caseInsensitive]) == .orderedSame
    }

    /// Địa bàn đã nhớ ứng với `other`: cùng mã, không thì cùng cấp và cùng tên (đơn nhập từ file chỉ có tên).
    func known(like other: LandLocality) -> LandLocality? {
        localities.first { $0.id == other.id } ?? localities.first { Self.sameName($0, other) }
    }

    /// Bản chụp địa bàn của một đơn còn thiếu mã xã mà địa bàn đã nhớ cùng tên nay đã có: lấy mã xã và danh sách thôn của
    /// địa bàn đã nhớ. Điền chỗ còn trống thì không làm sai đơn đã làm; đơn đã có mã thì giữ nguyên bản chụp. Nil khi
    /// không có gì để bổ sung.
    func completed(_ snapshot: LandLocality?) -> LandLocality? {
        guard let snapshot, LandForm.tidy(snapshot.communeCode).isEmpty, let known = known(like: snapshot),
              !LandForm.tidy(known.communeCode).isEmpty else { return nil }
        var filled = known
        if LandForm.tidy(filled.province).isEmpty { filled.province = snapshot.province }
        return filled == snapshot ? nil : filled
    }
}
