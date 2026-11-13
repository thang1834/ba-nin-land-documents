import Foundation
import Testing
@testable import SmartDocCore

/// Mã xã đã biết của địa bàn đang làm: đơn nhập từ file chỉ mang tên xã vẫn có mã hồ sơ ngay.
@Suite struct LandLocalityCodeTests {
    @Test func aKnownCommuneGetsItsCodeOnlyWhenTheFieldIsEmpty() {
        let read = LandLocality(level: .commune, name: "Cẩm Lý", province: "Tỉnh Bắc Ninh")
        #expect(read.knownCommuneCode == "07519")
        #expect(read.withKnownCommuneCode.communeCode == "07519")
        // Chỉ có tên xã (dòng Kính gửi không ghi tỉnh), chữ hoa, dạng tách dấu: vẫn là xã đó.
        #expect(LandLocality(name: " CẨM LÝ ").knownCommuneCode == "07519")
        #expect(LandLocality(name: "Cẩm Lý".decomposedStringWithCanonicalMapping, province: "bắc ninh").knownCommuneCode == "07519")
        // Xã cùng tên ở tỉnh khác, xã lạ, tên trống: không đoán.
        #expect(LandLocality(name: "Cẩm Lý", province: "Tỉnh Mẫu").knownCommuneCode == nil)
        #expect(LandLocality(name: "Mẫu Sơn", province: "Tỉnh Bắc Ninh").knownCommuneCode == nil)
        #expect(LandLocality().knownCommuneCode == nil)
        // Mã người dùng tự khai luôn thắng.
        let declared = LandLocality(name: "Cẩm Lý", province: "Tỉnh Bắc Ninh", communeCode: "12345")
        #expect(declared.withKnownCommuneCode == declared)
    }

    @Test func theCaseCodeOfAFormInThatCommuneCarriesTheCode() {
        var form = LandForm(template: .residential)
        form.fullName = "Trần Thị Mẫu"
        form.parcel = LandParcel(number: "67", sheet: "23")
        let locality = LandLocality(level: .commune, name: "Cẩm Lý", province: "Tỉnh Bắc Ninh").withKnownCommuneCode
        let record = LandFormRecord(form: form, locality: locality, hamlet: "Thôn Mẫu")
        #expect(record.code == "CHUACOGIAY_07519_23_67")
        #expect(LandFormCase.fileName(code: "CHUACOGIAY_07519_23_67", kind: .gcn) == "CHUACOGIAY_07519_23_67_GCN.pdf")
        #expect(LandFormCase.fileName(code: "CHUACOGIAY_07519_23_67", kind: .gt) == "CHUACOGIAY_07519_23_67_GT.pdf")
        // Bộ đọc tên file nhận tên mới, tên của 1.0.71 và không nhận tên lạ có đuôi "_GCN".
        #expect(Naming.parse(fileName: "CHUACOGIAY_07519_23_67_GCN.pdf")?.rawKey == "CHUACOGIAY_07519_23_67")
        #expect(Naming.parse(fileName: "chuacogiay_07519_23_67_gt.pdf")?.kind == .gt)
        #expect(Naming.parse(fileName: "CHUACOGIAY_07519_23_67 - GCN.pdf")?.rawKey == "CHUACOGIAY_07519_23_67")
        #expect(Naming.parse(fileName: "ban-nhap_GCN.pdf") == nil)
        #expect(Naming.parse(fileName: "CHUACOGIAY_7519_23_67_GCN.pdf") == nil)
    }
}
