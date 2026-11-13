import Foundation
import SmartDocCore
import Testing

@Suite struct CodexCropSchemaTests {
    /// Build 26 opens schema 1 and deletes any page file not referenced by PageRecord.file.
    /// A batch created before the upgrade must move beyond that schema when it gains an original.
    @Test(arguments: [true, false]) func oldBatchWithNewOriginalBlocksLegacyCleanup(recrop: Bool) async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-CropSchema-\(UUID())")
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "SYNTHETIC")
        let url = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        let source = URL(fileURLWithPath: ProcessInfo.processInfo.environment["SMARTDOC_CROP_FIXTURES"] ?? URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures").path)
            .appendingPathComponent("desk-card-left.jpg")
        let input = try Data(contentsOf: source)
        let full = try ScanImport.payload(fromImage: input, crop: false)
        let existing = try await store.commit(pages: [full], to: .newCaseFromGT(batchID: batch.id))
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json["schemaVersion"] = 1
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        try #require(await reopened.loadAll().batches.count == 1, "Existing schema-1 batches can still open")

        let cropped = try ScanImport.payload(fromImage: input, crop: true)
        try #require(cropped.original != nil)
        let selected = try #require(existing.batch.cases.first?.gtPages.first)
        let result: ScanCommit
        if recrop {
            let replacement = PagePayload(jpeg: cropped.data, width: cropped.width, height: cropped.height)
            result = try await reopened.recropPage(batchID: batch.id, caseID: existing.caseID, kind: .gt,
                pageID: selected.id, basedOn: selected.file, image: replacement)
        } else {
            result = try await reopened.commit(pages: [cropped], to: .gt(batchID: batch.id, caseID: existing.caseID))
        }
        let recorded = try #require(result.batch.cases.first?.gtPages.last)
        let original = try #require(recorded.originalFile)
        let expected = recrop ? full.data : try #require(cropped.original)
        let bytes = try Data(contentsOf: url.deletingLastPathComponent().appendingPathComponent("pages").appendingPathComponent(original))
        #expect(bytes == expected)
        let persisted = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        let schema = try #require(persisted["schemaVersion"] as? Int)
        #expect(schema > 1, "Build 26 must reject this manifest before it can clean the original as an orphan")
    }
}
