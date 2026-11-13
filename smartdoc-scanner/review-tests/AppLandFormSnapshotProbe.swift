import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chụp cột nhập đơn và các sheet của nó trong cửa sổ ẩn, để người làm tự mở ảnh xem bố cục. Chỉ chạy khi có biến môi
/// trường LANDFORM_SHOTS=<thư mục ảnh>. Dữ liệu hư cấu, bộ đọc AI giả, kho khóa giả, không mở cổng mạng.
@MainActor
@Suite(.serialized)
struct AppLandFormSnapshotProbe {
    static let folder = ProcessInfo.processInfo.environment["LANDFORM_SHOTS"]

    private func shoot<Content: View>(_ view: Content, _ name: String, width: CGFloat, height: CGFloat, wait: Double = 0.6) async throws {
        let window = try await LandFormBed.host(view, size: NSSize(width: width, height: height))
        defer { window.orderOut(nil) }
        try await Task.sleep(for: .seconds(wait))
        try await LandFormBed.settle(window, ticks: 8)
        let url = URL(fileURLWithPath: Self.folder!).appendingPathComponent("\(name).png")
        try LandFormBed.snapshot(window, to: url)
        print("ĐÃ CHỤP \(url.path)")
    }

    @Test(.enabled(if: folder != nil)) func snapshots() async throws {
        let model = try await LandFormBed.prepare()
        try FileManager.default.createDirectory(atPath: Self.folder!, withIntermediateDirectories: true)
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "chup-anh")

        // Mẫu một thửa, có chữ ký và hai mặt thẻ qua đúng đường nhận ảnh.
        let single = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let target = LandFormLink.Target(batchID: batch.id, caseID: single)
        for (item, data) in [(FormLinkItem.signature, LandFormBed.signature()), (.front, LandFormBed.cardPhoto("MAT TRUOC")),
                             (.back, LandFormBed.cardPhoto("MAT SAU", tint: 0.86))] {
            let reply = await LandFormLink.shared.receive(item, data, for: target)
            #expect(reply.ok, "\(item.title): \(reply.message)")
        }
        model.selectedCase = single
        for width in [480, 720] as [CGFloat] {
            let record = try LandFormBed.record(model, batch.id, single)
            try await shoot(LandFormEditorPanel(batchID: batch.id, record: record), "mot-thua-\(Int(width))", width: width, height: 780, wait: 1.2)
        }

        // Mẫu nhiều thửa: 8 thửa, một thửa có địa chỉ riêng, một thửa thiếu số tờ, vài thửa còn xứ đồng của đơn làm từ bản trước.
        var table = LandFormBed.tableForm(count: 8)
        table.form.parcels[1].address = "Xứ đồng Cửa Đình, " + LandFormBed.address
        table.form.parcels[2].address = "Xứ đồng Bãi Giữa, " + LandFormBed.address
        table.form.parcels[4].address = "Khu Đồng Trên, Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        table.form.parcels[4].landUse = "BHK"
        table.form.parcels[6].sheet = ""
        let multi = try await LandFormBed.addCase(model, batch: batch.id, form: table)
        model.selectedCase = multi
        for width in [480, 720] as [CGFloat] {
            let record = try LandFormBed.record(model, batch.id, multi)
            try await shoot(LandFormEditorPanel(batchID: batch.id, record: record), "nhieu-thua-\(Int(width))", width: width, height: 900)
        }
        let draft = LandFormDrafts.shared.draft(batchID: batch.id, record: try LandFormBed.record(model, batch.id, multi))
        try await shoot(LandFormParcelTable(draft: draft, addressChoices: LandFormBed.locality.addresses, expanded: [draft.rows[4].id])
            .padding(14).frame(maxHeight: .infinity, alignment: .top), "bang-thua-mo-dong-480", width: 480, height: 640)

        // Đơn chưa có thửa: bảng 10 dòng trống không chữ mờ; đã gõ thửa 1, dòng 2 mới có số thửa nên ô Tờ hiện mờ tờ trên.
        let fresh = try await LandFormBed.addCase(model, batch: batch.id,
                                                  form: LandFormRecord(form: LandForm(template: .farmMulti), locality: LandFormBed.locality))
        let typing = LandFormDrafts.shared.draft(batchID: batch.id, record: try LandFormBed.record(model, batch.id, fresh))
        for (column, text) in [(ParcelCell.Column.sheet, "73"), (.number, "187"), (.area, "101")] {
            typing.setCell(typing.rows[0].id, column, to: text)
        }
        typing.setCell(typing.rows[1].id, .number, to: "188")
        try await shoot(LandFormParcelTable(draft: typing, addressChoices: LandFormBed.locality.addresses)
            .padding(14).frame(maxHeight: .infinity, alignment: .top), "bang-thua-moi-480", width: 480, height: 640)

        // Đơn mới chưa gõ gì, chưa khai địa bàn nào.
        LandFormBed.freshSettings()
        let blank = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormDraft.blank(memory: .shared))
        model.selectedCase = blank
        try await shoot(LandFormEditorPanel(batchID: batch.id, record: try LandFormBed.record(model, batch.id, blank)), "don-moi-480",
                        width: 480, height: 700)
        LandFormMemory.shared.upsert(LandFormBed.locality)

        // Gõ nhanh qua bộ tách dòng thật của lõi.
        try await shoot(LandFormQuickEntrySheet(draft: draft, text: "7 12 300,5 Đồng Cửa\n7 15 250\n9 3 1.120,4 Bãi Mẫu\n9 8"),
                        "go-nhanh", width: 620, height: 420)
        let other = LandLocality(level: .ward, name: "Bãi Mẫu", province: "Tỉnh Mẫu", communeCode: "0123",
                                 hamlets: ["Tổ dân phố 1", "Tổ dân phố 2"])
        LandFormMemory.shared.upsert(other, choosing: false)
        let places = LandLocalitySettingsModel(memory: .shared, forms: { [table] }, spread: { _ in })
        try await shoot(LandLocalitySettings(memory: .shared, model: places), "dia-ban", width: 720, height: 500)
        places.select(other.id)
        try await shoot(LandLocalitySettings(memory: .shared, model: places), "dia-ban-phuong", width: 720, height: 500)
        LandFormMemory.shared.remove(locality: other.id)

        // Sheet Đọc phiếu bằng AI: chưa có khóa, có khóa chờ đọc, đã đọc xong có dòng chưa chắc.
        let reading = ParcelSlipReading(rows: [
            ParcelSlipRow(sheet: "7", number: "12", area: "300,5"),
            ParcelSlipRow(sheet: "7", number: "15", area: "250"),
            ParcelSlipRow(sheet: "9", number: "3", area: "1.120,4", note: "Diện tích có thể là 1.126,4", unsure: true),
            ParcelSlipRow(sheet: "9", number: "8", area: "415", note: "Số thửa bị tẩy xóa", unsure: true),
        ], holderName: "Trần Thị Mẫu", remarks: "Dòng cuối của phiếu bị mép giấy che một phần.")
        let photo = LandFormBed.slipPhoto()
        let noKey = LandFormSlipModel(reader: { _, _, _, _ in reading })
        noKey.load(image: photo)
        try await shoot(LandFormSlipSheet(draft: draft, model: noKey), "ai-chua-co-khoa", width: 900, height: 600)
        LandFormBed.vaults[.claude]?.clear()
        try LandFormAIKeys.save("khoa-gia-chi-de-chup-anh", for: .claude)
        let waiting = LandFormSlipModel(reader: { _, _, _, _ in reading })
        waiting.load(image: photo)
        try await shoot(LandFormSlipSheet(draft: draft, model: waiting), "ai-cho-doc", width: 900, height: 600)
        let done = LandFormSlipModel(reader: { _, _, _, _ in reading })
        done.load(image: photo)
        done.read()
        try await LandFormBed.wait("đọc xong") { done.phase == .done }
        try await shoot(LandFormSlipSheet(draft: draft, model: done), "ai-ket-qua", width: 900, height: 600)
        let custom = LandFormSlipModel(reader: { _, _, _, _ in reading })
        custom.load(image: photo)
        custom.modelChoice = .other
        custom.customModel = "claude-ten-moi-1"
        try await shoot(LandFormSlipSheet(draft: draft, model: custom), "ai-tuy-chon", width: 900, height: 600)
        let rekey = LandFormSlipModel(reader: { _, _, _, _ in reading })
        rekey.load(image: photo)
        rekey.modelChoice = .stronger
        rekey.editsKey = true
        try await shoot(LandFormSlipSheet(draft: draft, model: rekey), "ai-doi-khoa", width: 900, height: 600)
        LandFormAISettings.setModel("", for: .claude)
        let empty = LandFormSlipModel(reader: { _, _, _, _ in reading })
        empty.provider = .openAI
        try await shoot(LandFormSlipSheet(draft: draft, model: empty), "ai-chatgpt-chua-co-anh", width: 900, height: 600)
        LandFormAISettings.provider = .claude
    }
}
