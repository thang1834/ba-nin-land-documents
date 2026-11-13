import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Cài đặt › Địa bàn: sửa tới đâu ghi tới đó mà không đổi địa bàn đơn mới đang dùng, địa bàn mới chưa khai gì không lọt
/// vào ô chọn của đơn, mã xã chỉ điền vào đơn khi đủ 5 số, bảng thôn (dán, đổi thứ tự, trùng tên, đếm đơn). Không cần kho:
/// danh sách đơn và việc điền mã thay bằng bản giả. Mọi tên, mã đều hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandLocalitySettingsTests {
    /// Đếm các lần điền mã xã vào đơn và địa bàn được điền.
    final class SpreadLog {
        var calls: [LandLocality] = []
    }

    private let first = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "01234",
                                     hamlets: ["Đồng Mẫu", "Bãi Mẫu"])
    private let second = LandLocality(level: .ward, name: "Bến Mẫu", province: "Tỉnh Mẫu", hamlets: ["Tổ dân phố 1"])

    private func bed(forms: [LandFormRecord] = []) -> (LandLocalitySettingsModel, SpreadLog) {
        LandFormBed.freshSettings()
        LandLocalitySettingsModel.spreadDelay = .milliseconds(30)
        let memory = LandFormMemory.shared
        memory.upsert(first)
        memory.upsert(second, choosing: false)
        let log = SpreadLog()
        let model = LandLocalitySettingsModel(memory: memory, forms: { forms }, spread: { log.calls.append($0) })
        return (model, log)
    }

    private func stored(_ id: UUID) -> LandLocality? { LandFormMemory.shared.localities.first { $0.id == id } }

    @Test func upsertCanKeepTheChosenLocality() {
        LandFormBed.freshSettings()
        let memory = LandFormMemory.shared
        memory.upsert(second, choosing: false)
        #expect(memory.localityID == second.id, "Chưa có địa bàn nào được chọn thì địa bàn đầu tiên được chọn")
        memory.upsert(first, choosing: false)
        #expect(memory.localityID == second.id)
        memory.upsert(first)
        #expect(memory.localityID == first.id)
    }

    @Test func opensOnTheLocalityNewFormsUse() {
        let (model, _) = bed()
        model.appear()
        #expect(model.selectedID == first.id)
        #expect(model.rows.map(\.name) == ["Đồng Mẫu", "Bãi Mẫu"])
    }

    @Test func opensOnTheLocalityTheFormAskedFor() {
        let (model, _) = bed()
        LandFormMemory.shared.settingsFocus = second.id
        model.appear()
        #expect(model.selectedID == second.id)
        #expect(LandFormMemory.shared.settingsFocus == nil, "Đã nhận thì xóa lời xin, lần mở sau không bị kéo về")
        // Tab đang hiện mà đơn khác xin tới địa bàn khác.
        model.focus(first.id)
        #expect(model.selectedID == first.id)
    }

    @Test func typingSavesRightAwayWithoutChangingTheChosenLocality() {
        let (model, _) = bed()
        model.appear()
        model.select(second.id)
        model.draft.name = "Bến  Mẫu Mới "
        #expect(model.draft.name == "Bến  Mẫu Mới ", "Ô đang gõ giữ nguyên chữ, kể cả dấu cách cuối")
        #expect(stored(second.id)?.name == "Bến Mẫu Mới")
        #expect(LandFormMemory.shared.localityID == first.id, "Sửa trong Cài đặt không đổi địa bàn của đơn mới")
        model.draft.communeCode = "0a9 8"
        #expect(stored(second.id)?.communeCode == "098")
    }

    @Test func knownCommuneCodeShowsUpInTheField() throws {
        let (model, _) = bed()
        model.appear()
        model.addLocality()
        model.draft.province = "Tỉnh Bắc Ninh"
        model.draft.name = "Cẩm Lý"
        #expect(model.draft.communeCode == "07519")
        #expect(stored(try #require(model.selectedID))?.communeCode == "07519")
    }

    @Test func newLocalityStaysOutOfTheFormsUntilItHasSomething() throws {
        let (model, _) = bed()
        model.appear()
        model.addLocality()
        let id = try #require(model.selectedID)
        #expect(model.pending?.id == id)
        #expect(model.pending?.province == "Tỉnh Mẫu", "Địa bàn mới cùng tỉnh với địa bàn đang chọn")
        #expect(stored(id) == nil)
        #expect(model.listed.count == 3)
        model.draft.name = "Mẫu Mới"
        #expect(model.pending == nil)
        #expect(stored(id)?.title == "Xã Mẫu Mới")

        // Thêm rồi bỏ đi chỗ khác mà chưa gõ gì: không để lại địa bàn trống.
        model.addLocality()
        let blank = try #require(model.selectedID)
        model.select(first.id)
        #expect(!model.listed.contains { $0.id == blank })
        #expect(stored(blank) == nil)
        #expect(LandFormMemory.shared.localities.count == 3)
    }

    @Test func emptiedLocalityIsDroppedOnlyWhenNoFormUsesIt() {
        let used = LandFormRecord(locality: second, hamlet: "Tổ dân phố 1")
        let (model, _) = bed(forms: [used])
        model.appear()
        model.select(first.id)
        model.draft.name = ""
        model.draft.communeCode = ""
        model.removeHamlets(Set(model.rows.map(\.id)))
        model.select(second.id)
        #expect(stored(first.id) == nil, "Xóa trắng mà chưa đơn nào dùng thì bỏ")

        model.draft.name = ""
        model.removeHamlets(Set(model.rows.map(\.id)))
        model.disappear()
        #expect(stored(second.id) != nil, "Có đơn đang dùng thì giữ")
    }

    @Test func removingSelectsAnotherLocality() {
        let (model, _) = bed()
        model.appear()
        model.removeLocality(first.id)
        #expect(stored(first.id) == nil)
        #expect(model.selectedID == second.id)
        model.removeLocality(second.id)
        #expect(model.selectedID == nil)
        #expect(model.listed.isEmpty)
        model.appear()
        #expect(model.pending != nil, "Mở lại khi chưa có địa bàn nào: có sẵn một địa bàn mới để khai")
    }

    @Test func useForNewForms() throws {
        let (model, _) = bed()
        model.appear()
        model.useForNewForms(second.id)
        #expect(LandFormMemory.shared.localityID == second.id)
        model.addLocality()
        model.useForNewForms(try #require(model.selectedID))
        #expect(LandFormMemory.shared.localityID == second.id, "Địa bàn mới chưa khai gì chưa dùng cho đơn được")
    }

    @Test func communeCodeReachesFormsOnlyWhenComplete() async throws {
        let (model, log) = bed()
        model.appear()
        model.select(second.id)
        model.draft.communeCode = "075"
        try await Task.sleep(for: .milliseconds(150))
        #expect(log.calls.isEmpty, "Mã chưa đủ 5 số chưa điền vào đơn")
        model.draft.communeCode = "0751"
        model.draft.communeCode = "07519"
        model.draft.province = "Tỉnh Mẫu Mới"
        try await LandFormBed.wait("điền mã xã vào đơn") { !log.calls.isEmpty }
        try await Task.sleep(for: .milliseconds(100))
        #expect(log.calls.count == 1, "Gõ liền nhau chỉ điền một lần, sau chữ gõ cuối")
        #expect(log.calls.first?.communeCode == "07519")
        #expect(log.calls.first?.province == "Tỉnh Mẫu Mới")
    }

    @Test func closingSpreadsAtOnce() async throws {
        let (model, log) = bed()
        LandLocalitySettingsModel.spreadDelay = .seconds(30)
        model.appear()
        model.select(second.id)
        model.draft.communeCode = "07519"
        model.disappear()
        try await LandFormBed.wait("điền mã xã khi đóng Cài đặt") { !log.calls.isEmpty }
        #expect(log.calls.count == 1)
    }

    @Test func pastingAListFromASpreadsheet() {
        let (model, _) = bed()
        model.appear()
        let added = model.pasteHamlets("STT\tThôn\n1\tAn Mẫu\n2\tThôn Chợ Mẫu\n\n3\tđồng mẫu\nTứ Mẫu\n")
        #expect(added.count == 3)
        #expect(model.rows.map(\.name) == ["Đồng Mẫu", "Bãi Mẫu", "An Mẫu", "Chợ Mẫu", "Tứ Mẫu"])
        #expect(stored(first.id)?.hamlets == ["Đồng Mẫu", "Bãi Mẫu", "An Mẫu", "Chợ Mẫu", "Tứ Mẫu"])

        // Phường: tổ dân phố đánh số, dán một cột chỉ có số vẫn nhận.
        model.select(second.id)
        model.pasteHamlets("2\n3\nTổ dân phố 4")
        #expect(model.rows.map(\.name) == ["Tổ dân phố 1", "2", "3", "4"])
    }

    @Test func addingRemovingAndReorderingRows() {
        let (model, _) = bed()
        model.appear()
        let blank = model.addHamlet(after: [model.rows[0].id])
        #expect(model.rows.map(\.name) == ["Đồng Mẫu", "", "Bãi Mẫu"])
        #expect(stored(first.id)?.hamlets == ["Đồng Mẫu", "Bãi Mẫu"], "Dòng trống chưa được lưu")
        model.binding(blank).wrappedValue = "Giữa Mẫu "
        #expect(stored(first.id)?.hamlets == ["Đồng Mẫu", "Giữa Mẫu", "Bãi Mẫu"])

        let last = model.rows[2].id
        #expect(!model.canMove([last], by: 1))
        model.moveHamlets([blank, last], by: -1)
        #expect(model.rows.map(\.name) == ["Giữa Mẫu ", "Bãi Mẫu", "Đồng Mẫu"])
        #expect(!model.canMove([blank], by: -1))
        model.removeHamlets([last])
        #expect(stored(first.id)?.hamlets == ["Giữa Mẫu", "Đồng Mẫu"])
    }

    @Test func rowProblems() throws {
        let forms = [LandFormRecord(locality: first, hamlet: "Đồng Mẫu"), LandFormRecord(locality: first, hamlet: "đồng mẫu"),
                     LandFormRecord(locality: second, hamlet: "Đồng Mẫu")]
        let (model, _) = bed(forms: forms)
        model.appear()
        #expect(model.formCount(model.rows[0]) == 2, "Chỉ đếm đơn của đúng địa bàn, không phân biệt hoa thường")
        #expect(model.formCount(model.rows[1]) == 0)
        #expect(model.problem(model.rows[0]) == nil)

        model.binding(model.rows[0].id).wrappedValue = "Đồng Mẫu Mới"
        let renamed = try #require(model.problem(model.rows[0]))
        #expect(!renamed.blocking && renamed.text.contains("2 đơn"))
        #expect(model.formCount(model.rows[0]) == 2, "Đổi tên dòng vẫn thấy đơn của tên cũ")

        model.binding(model.rows[1].id).wrappedValue = "đồng mẫu mới"
        #expect(model.problem(model.rows[1])?.blocking == false)
        #expect(stored(first.id)?.hamlets == ["Đồng Mẫu Mới"], "Dòng trùng tên không được lưu")

        model.binding(model.rows[1].id).wrappedValue = "Bãi/Mẫu"
        #expect(model.problem(model.rows[1])?.blocking == true, "Tên không làm tên thư mục xuất được")
    }

    /// Dựng tab trong cửa sổ ẩn: hiện đủ hai cột, bảng thôn có cột Thôn và cột Đơn, ô Địa bàn của đơn không còn nút bút.
    @Test func rendersInAHiddenWindow() async throws {
        let (model, _) = bed(forms: [LandFormRecord(locality: first, hamlet: "Đồng Mẫu")])
        let window = try await LandFormBed.host(LandLocalitySettings(memory: .shared, model: model), size: NSSize(width: 720, height: 500))
        defer { window.orderOut(nil) }
        try await LandFormBed.settle(window, ticks: 8)
        #expect(model.selectedID == first.id)
        let tables = LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSTableView }
        let headers = tables.flatMap { $0.tableColumns.map(\.title) }
        #expect(headers.contains("Thôn") && headers.contains("Đơn"), "Cột: \(headers)")
    }
}
