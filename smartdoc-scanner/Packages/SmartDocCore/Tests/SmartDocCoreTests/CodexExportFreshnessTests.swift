import Foundation
import CoreGraphics
import Testing
@testable import SmartDocCore

@Suite struct CodexExportFreshnessTests {
    @Test func editBetweenExportAndCompletionMustRemainDirty() async throws {
        let root=FileManager.default.temporaryDirectory.appendingPathComponent("Codex-Freshness-\(UUID())")
        try FileManager.default.createDirectory(at:root,withIntermediateDirectories:true)
        defer {try? FileManager.default.removeItem(at:root)}
        let data=NSMutableData()
        var box=CGRect(x:0,y:0,width:595,height:842)
        let consumer=CGDataConsumer(data:data)!
        let context=CGContext(consumer:consumer,mediaBox:&box,nil)!
        context.beginPDFPage(nil); context.endPDFPage(); context.closePDF()
        let store=try BatchStore(root:root.appendingPathComponent("store"))
        let empty=try await store.createBatch(name:"SYNTHETIC")
        let (_,id)=try await store.addPages(batchID:empty.id,caseID:nil,kind:.gcn,images:ScanImport.payloads(fromPDF:data as Data))
        let exportedSnapshot=try await store.setSerial(batchID:empty.id,caseID:id,serial:Serial("AB 123456"),status:.confirmed)
        let output=root.appendingPathComponent("output")
        _ = try await BatchExporter.export(batch:exportedSnapshot,store:store,destination:output)
        // The UI remains editable while async export completes; interleave an edit before markExported.
        _ = try await store.setSerial(batchID:empty.id,caseID:id,serial:Serial("CD 654321"),status:.confirmed)
        let current=try await store.markExported(empty.id,revision:exportedSnapshot.revision)
        #expect(FileManager.default.fileExists(atPath:output.appendingPathComponent("SYNTHETIC/AB 123456-GCN.pdf").path))
        #expect(current.cases.first?.serial == Serial("CD 654321"))
        #expect(current.changedSinceExport, "A completion timestamp must not certify edits absent from the exported files")
    }
    @Test func sameSecondEditMustRemainDirtyAfterReload() async throws {
        let root=FileManager.default.temporaryDirectory.appendingPathComponent("Codex-Reload-\(UUID())")
        defer {try? FileManager.default.removeItem(at:root)}
        let store=try BatchStore(root:root)
        let batch=try await store.createBatch(name:"SYNTHETIC-BEFORE")
        let marked=try await store.markExported(batch.id,revision:batch.revision)
        let edited=try await store.renameBatch(batch.id,name:"SYNTHETIC-AFTER")
        #expect(edited.revision > marked.revision)
        // Reproduce dates that collide after ISO-8601 persistence without racing the wall clock.
        // Preserve the actual revisions written by the store; only fixture timestamps change.
        let manifest=root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        var persisted=try #require(JSONSerialization.jsonObject(with:Data(contentsOf:manifest)) as? [String:Any])
        persisted["exportedAt"]="2024-01-02T03:04:05Z"
        persisted["updatedAt"]="2024-01-02T03:04:05Z"
        try JSONSerialization.data(withJSONObject:persisted,options:[.sortedKeys]).write(to:manifest,options:.atomic)
        let reloaded=try await store.batch(batch.id)
        #expect(reloaded.exportedAt == reloaded.updatedAt, "Control: persisted dates have equal second precision")
        #expect(reloaded.revision == edited.revision)
        #expect(reloaded.name == "SYNTHETIC-AFTER")
        #expect(reloaded.changedSinceExport, "Persisting dates must not erase same-second edits")
    }

    @Test func oldUploadCompletionMustNotCertifyNewContent() async throws {
        let root=FileManager.default.temporaryDirectory.appendingPathComponent("Codex-UploadRevision-\(UUID())")
        defer {try? FileManager.default.removeItem(at:root)}
        let store=try BatchStore(root:root)
        let batch=try await store.createBatch(name:"SYNTHETIC-BEFORE")
        _ = try await store.markExported(batch.id,revision:batch.revision)
        _ = try await store.renameBatch(batch.id,name:"SYNTHETIC-AFTER")
        let completed=try await store.markUploaded(batch.id,revision:batch.revision)
        #expect(!completed.isUploaded, "Old upload must not mark the current revision as uploaded")
        #expect(completed.changedSinceExport)
    }

}
