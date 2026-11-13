import Foundation
import Testing
@testable import SmartDocCore

/// Cách viết số trên đơn (Nghị định 30/2020/NĐ-CP): diện tích dấu phẩy thập phân, dấu chấm ngăn nghìn; số điện thoại nhóm
/// bằng dấu chấm. Người dùng 12/11/2026: "670.1 hay 670,1", "xem tự format phần diện tích nhé", "format số điện thoại nữa".
@Suite struct LandFormNumbersTests {
    @Test(arguments: [
        // Gõ kiểu Anh hay số trần → kiểu Việt Nam.
        ("670.1", "670,1"), ("670", "670"), ("1500", "1.500"), ("1250.5", "1.250,5"), ("12345678.25", "12.345.678,25"),
        // Đã đúng kiểu Việt Nam thì giữ nguyên, gọn khoảng trắng.
        ("670,1", "670,1"), (" 1.250,5 ", "1.250,5"), ("1.500", "1.500"), ("12.345.678", "12.345.678"), ("300,0", "300,0"),
        // Có cả hai dấu: dấu đứng sau là dấu thập phân.
        ("1,250.5", "1.250,5"), ("3,863.8", "3.863,8"), ("1.751,1", "1.751,1"),
        // Phần lẻ giữ đủ chữ số đã gõ; số 0 đứng đầu bỏ.
        ("0.5", "0,5"), ("0,05", "0,05"), ("0.500", "0,500"), ("0670.10", "670,10"), ("0", "0"),
        // Nhiều dấu phẩy ngăn nghìn kiểu Anh.
        ("1,250,000", "1.250.000"),
        // Đơn vị gõ kèm bỏ đi (mẫu đã in "m²").
        ("670.1 m2", "670,1"), ("1250m²", "1.250"), ("86,3 M2", "86,3"),
    ])
    func areasAreWrittenTheVietnameseWay(typed: String, printed: String) {
        #expect(LandForm.areaText(typed) == printed)
        // Viết lại lần nữa không đổi gì: rời ô nhiều lần không làm hỏng số.
        #expect(LandForm.areaText(printed) == printed)
    }

    @Test(arguments: ["", "khoảng 500", "1.2.3", "12,34,5", "1.250,5,6", "1,25.0.5", ".5", "5.", "250,5 / 300", "1 250"])
    func ambiguousOrWordyAreasAreOnlyTidied(typed: String) {
        #expect(LandForm.areaText(typed) == LandForm.tidy(typed))
    }

    @Test(arguments: [
        // Di động mười số: 4-3-3.
        ("0912345678", "0912.345.678"), ("0912 345 678", "0912.345.678"), ("0912-345-678", "0912.345.678"),
        ("091.234.5678", "0912.345.678"), ("0912.345.678", "0912.345.678"), (" 0362 123 456 ", "0362.123.456"),
        // Đầu số quốc tế về số 0.
        ("+84 912 345 678", "0912.345.678"), ("+84912345678", "0912.345.678"), ("84912345678", "0912.345.678"),
        // Máy bàn mười một số có mã vùng: 3-4-4.
        ("02438251234", "024.3825.1234"), ("(024) 3825 1234", "024.3825.1234"), ("+84 24 3825 1234", "024.3825.1234"),
        ("0204.3855.123", "020.4385.5123"),
    ])
    func phoneNumbersAreGroupedWithDots(typed: String, printed: String) {
        #expect(LandForm.phoneText(typed) == printed)
        #expect(LandForm.phoneText(printed) == printed)
    }

    @Test(arguments: ["", "1900 1234", "091234567", "09123456789", "0912345678 - 0987654321", "0912 345 678 (con trai)",
                      "+1 650 555 0100", "0243825123", "12345678901"])
    func otherPhoneTextIsOnlyTidied(typed: String) {
        #expect(LandForm.phoneText(typed) == LandForm.tidy(typed))
    }

    @Test func theFormPrintsTheFormattedAreaAndPhone() throws {
        var single = LandFormSample.form(.farmSingle)
        single.phone = "0912345678"
        single.parcel.area = "1250.5"
        let values = single.placeholders()
        #expect(values["{{DIEN_THOAI}}"] == "0912.345.678")
        #expect(values["{{DIEN_TICH}}"] == "1.250,5")

        // Bảng thửa của mẫu nhiều thửa cũng in diện tích kiểu Việt Nam.
        var multi = LandFormSample.form(.farmMulti)
        multi.parcels = [LandParcel(number: "1", sheet: "7", area: "670.1"), LandParcel(number: "2", sheet: "7", area: "1500")]
        let text = LandFormDocument.text(try LandFormDocument(try LandFormDocx.fill(multi)).body)
        #expect(text.contains("670,1") && text.contains("1.500"))
        #expect(!text.contains("670.1"))
    }
}
