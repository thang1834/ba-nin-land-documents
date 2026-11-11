import Foundation
import SmartDocCore

// Hồ sơ đơn (lô Đăng ký đất đai) đi qua cùng giao diện với hồ sơ quét. Mọi chỗ rẽ dựa vào `record.form` hay loại của lô,
// không dựa vào khu đang làm: thao tác nền (bản quét về muộn, điện thoại, đợt chụp) có thể thuộc lô của khu kia.

extension DocumentKind {
    /// Tên ô giấy tờ cho người dùng. Ô GCN của hồ sơ đơn là tờ đơn.
    func title(form: Bool) -> String { form && self == .gcn ? "Đơn" : rawValue }
}

extension CaseRecord {
    func title(of kind: DocumentKind) -> String { kind.title(form: isForm) }

    /// Ô Đơn chưa có trang quét nào: thứ để xem, in và xuất là bản app dựng từ thông tin đã gõ.
    func usesComposedForm(_ kind: DocumentKind) -> Bool { isForm && kind == .gcn && gcnPages.isEmpty }

    /// Loại giấy này có gì để xem hay in không. Hồ sơ đơn luôn có tờ đơn.
    func hasDocument(_ kind: DocumentKind) -> Bool { !pages(kind).isEmpty || usesComposedForm(kind) }

    /// Tên file khi xuất; nil khi hồ sơ chưa có tên (chưa có seri, hay đơn chưa đủ mã).
    func exportFileName(_ kind: DocumentKind) -> String? {
        if let form { return form.code.map { "\($0) - \(kind.rawValue).pdf" } }
        return serial.map { Naming.fileName(serial: $0, kind: kind) }
    }

    /// Họ tên người kê khai trên đơn, đã gọn khoảng trắng; nil khi không phải hồ sơ đơn hay chưa gõ tên.
    var formHolderName: String? {
        guard let form else { return nil }
        let name = LandForm.tidy(form.form.fullName)
        return name.isEmpty ? nil : name
    }
}

extension LandFormRecord {
    /// Những gì còn thiếu để đơn có mã và xuất được, theo thứ tự người dùng điền. Rỗng khi `isReady`.
    var missingParts: [String] {
        var parts: [String] = []
        let first = form.template.hasParcelTable ? form.filledParcels.first : form.parcel
        if locality == nil {
            parts.append("địa bàn")
        } else if LandForm.tidy(locality?.communeCode ?? "").isEmpty {
            parts.append("mã xã")
        }
        if LandForm.tidy(first?.sheet ?? "").isEmpty { parts.append("số tờ") }
        if LandForm.tidy(first?.number ?? "").isEmpty { parts.append("số thửa") }
        // Đủ cả ba mà vẫn chưa ra mã: có ô sai dạng.
        if parts.isEmpty, code == nil { parts.append("mã xã đủ 5 chữ số, số tờ và số thửa là số") }
        if tidyHamlet.isEmpty { parts.append("thôn") }
        return parts
    }

    /// Chưa gõ gì đáng kể: không tên, không số giấy tờ, không thửa nào.
    var isBlank: Bool {
        LandForm.tidy(form.fullName).isEmpty && LandForm.tidy(form.idNumber).isEmpty && form.parcel.isBlank
            && form.filledParcels.isEmpty
    }
}

extension Batch {
    /// Số đơn chưa đủ mã hay chưa chọn thôn trong một lô đơn.
    var unreadyFormCount: Int { cases.filter { $0.form?.isReady == false }.count }
}

extension AppModel {
    /// Lô đơn, tra theo mã lô.
    func isFormBatch(_ id: UUID) -> Bool { batches.first { $0.id == id }?.isLandForm == true }
}
