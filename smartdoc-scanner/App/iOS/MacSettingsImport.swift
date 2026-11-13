import CryptoKit
import Foundation
import SmartDocCore

/// Địa bàn, mẫu đơn và dòng mẫu thửa đang dùng trên app Mac, do `scripts/iphone-install.sh` chép vào bản dựng
/// (`MacLandSettings.plist`, không có trong repo). Nhập vào cùng các khóa `UserDefaults` mà khu Đơn đọc, trước khi
/// `FormMemory` mở ra.
///
/// Địa bàn gộp theo mã: địa bàn mới trên Mac được thêm; địa bàn đã sửa trên Mac được cập nhật khi trên máy chưa sửa nó
/// kể từ lần nhập trước; địa bàn sửa hay xóa trên máy thì giữ như trên máy. Địa bàn đang chọn, mẫu đơn, thôn đã nhớ và
/// dòng mẫu thửa chỉ lấy khi máy chưa có. Cùng một bản chép chỉ nhập một lần.
enum MacSettingsImport {
    static let resource = "MacLandSettings"
    /// Dấu của bản chép đã nhập, để mỗi lần mở app không nhập lại.
    static let stampKey = "macLandSettingsStamp"
    /// Địa bàn của Mac ở lần nhập trước, để biết địa bàn nào trên máy chưa bị sửa.
    static let previousKey = "macLandSettingsLocalities"

    private static let localitiesKey = "landFormLocalities"
    private static let keptIfMissing = ["landFormLocality", "landFormTemplate", "landFormParcelDefaults", "landFormHamlets"]

    static func run(bundle: Bundle = .main, defaults: UserDefaults = .standard) {
        guard let url = bundle.url(forResource: resource, withExtension: "plist"),
              let data = try? Data(contentsOf: url) else { return }
        apply(data, defaults: defaults)
    }

    static func apply(_ data: Data, defaults: UserDefaults) {
        let stamp = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        guard defaults.string(forKey: stampKey) != stamp,
              let seed = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String: Any] else { return }
        if let macData = seed[localitiesKey] as? Data, let mac = decode(macData) {
            let previous = defaults.data(forKey: previousKey).flatMap(decode) ?? []
            var phone = defaults.data(forKey: localitiesKey).flatMap(decode) ?? []
            for locality in mac {
                if let index = phone.firstIndex(where: { $0.id == locality.id }) {
                    if previous.first(where: { $0.id == locality.id }) == phone[index] { phone[index] = locality }
                } else if !previous.contains(where: { $0.id == locality.id }) {
                    phone.append(locality)
                }
            }
            if let encoded = try? JSONEncoder().encode(phone) { defaults.set(encoded, forKey: localitiesKey) }
            defaults.set(macData, forKey: previousKey)
        }
        for key in keptIfMissing where defaults.object(forKey: key) == nil {
            if let value = seed[key] { defaults.set(value, forKey: key) }
        }
        defaults.set(stamp, forKey: stampKey)
    }

    private static func decode(_ data: Data) -> [LandLocality]? {
        try? JSONDecoder().decode([LandLocality].self, from: data)
    }
}
