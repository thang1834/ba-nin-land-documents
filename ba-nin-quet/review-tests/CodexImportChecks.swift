import Foundation
import PDFKit
import Testing
@testable import SmartDocCore

@Suite struct CodexImportChecks {
    let fm = FileManager.default

    private func setup() throws -> (testDir: URL, inputs: URL, library: ImportLibrary) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_LIBRARY_TEST_ROOT"])
        try #require(root.contains("CodexDeskApp-library"))
        let fixture = try #require(ProcessInfo.processInfo.environment["SMARTDOC_LIBRARY_INPUTS"])
        let owned = URL(fileURLWithPath:root).appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at: owned, withIntermediateDirectories:true)
        return try (owned, URL(fileURLWithPath:fixture), ImportLibrary(root:owned.appendingPathComponent("Library")))
    }

    @Test func sharedGTBelongsToBothLots() async throws {
        let (dir, inputs, store) = try setup()
        let source = dir.appendingPathComponent("Shared")
        let a = source.appendingPathComponent("A"), b = source.appendingPathComponent("B")
        for lot in [a,b] {
            try fm.createDirectory(at:lot, withIntermediateDirectories:true)
            try fm.copyItem(at:inputs.appendingPathComponent("Kho cũ/Lô A/AB 00001234-GT.pdf"), to:lot.appendingPathComponent("AB 00001234-GT.pdf"))
        }
        try fm.copyItem(at:inputs.appendingPathComponent("Kho cũ/Lô A/AB 00001234-GCN.pdf"),to:a.appendingPathComponent("AB 00001234-GCN.pdf"))
        try fm.copyItem(at:inputs.appendingPathComponent("Different/Lô A/AB 00001234-GCN.pdf"),to:b.appendingPathComponent("AB 00001234-GCN.pdf"))
        _ = try await store.importFolder(source)
        let list = await store.loadAll()
        try #require(list.lots.count == 2)
        for lot in list.lots {
            let files = await store.filesFolder(lotID:lot.id)
            let report = try BatchValidator.validate(folder:files)
            let item = try #require(report.cases.first)
            #expect(item.gcn != nil && item.gt != nil, "The original pair must remain viewable in each named lot")
            #expect(lot.files.count == 2)
        }
        let repeatReport = try await store.importFolder(source)
        #expect(repeatReport.filesAdded == 0)
        let again = await store.loadAll()
        let beforeIDs = Set(list.lots.map(\.id))
        let afterIDs = Set(again.lots.map(\.id))
        #expect(beforeIDs == afterIDs)
    }

    @Test func changedDocumentsDoNotReplaceEarlierPDFs() async throws {
        let (_, inputs, store) = try setup()
        let first = inputs.appendingPathComponent("Kho cũ/Lô A")
        let second = inputs.appendingPathComponent("Different/Lô A")
        let old = try await store.importFolder(first)
        let newer = try await store.importFolder(second)
        let again = try await store.importFolder(second)
        #expect(old.filesAdded == 2 && newer.filesAdded == 2 && newer.renamed == 2 && again.filesAdded == 0)
        let list = await store.loadAll()
        try #require(list.lots.count == 1)
        let lot = try #require(list.lots.first)
        #expect(lot.files.count == 4)
        let dest = await store.filesFolder(lotID:lot.id)
        for filename in ["AB 00001234-GCN.pdf","AB 00001234-GT.pdf"] {
            let variants = lot.files.filter { $0.originalName == filename }
            #expect(variants.count == 2)
            #expect(try Data(contentsOf:dest.appendingPathComponent(filename)) == Data(contentsOf:first.appendingPathComponent(filename)))
            let changed = try #require(variants.first { $0.name != filename })
            #expect(try Data(contentsOf:dest.appendingPathComponent(changed.name)) == Data(contentsOf:second.appendingPathComponent(filename)))
        }
    }

    @Test func failedCommitCanBeRetriedAfterRestart() async throws {
        for point in ["stage","beforeMove","beforeManifest","afterManifest"] {
            let (dir, inputs, store) = try setup()
            let source = inputs.appendingPathComponent("Kho cũ/Lô A")
            await store.setFaultInjector { stage in
                if stage == point { throw NSError(domain:"simulated-write-error",code:99) }
            }
            _ = try? await store.importFolder(source)
            let reopened = try ImportLibrary(root:dir.appendingPathComponent("Library"))
            let recovered = await reopened.loadAll()
            #expect(recovered.damaged.isEmpty)
            #expect(recovered.lots.allSatisfy { $0.files.count == 2 })
            let retry = try await reopened.importFolder(source)
            #expect(retry.failure == nil)
            let done = await reopened.loadAll()
            try #require(done.lots.count == 1 && done.lots[0].files.count == 2)
            let dest = await reopened.filesFolder(lotID:done.lots[0].id)
            for file in done.lots[0].files {
                #expect(try Data(contentsOf:dest.appendingPathComponent(file.name)) == Data(contentsOf:source.appendingPathComponent(file.originalName)))
            }
        }
    }

    @Test func skipsUnsafeInputsWithoutDroppingValidNeighbors() async throws {
        let (dir, inputs, store) = try setup()
        let selection = dir.appendingPathComponent("Test")
        try fm.createDirectory(at:selection, withIntermediateDirectories:true)
        let okay = inputs.appendingPathComponent("Links/sample.pdf")
        try fm.copyItem(at:okay, to:selection.appendingPathComponent("good.pdf"))
        try fm.copyItem(at:inputs.appendingPathComponent("unsafe.zip"),to:selection.appendingPathComponent("unsafe.zip"))
        try fm.createSymbolicLink(at:selection.appendingPathComponent("linked.pdf"),withDestinationURL:inputs.appendingPathComponent("private-other.pdf"))
        try Data("fake document".utf8).write(to:selection.appendingPathComponent("broken.pdf"))
        let result = try await store.importFolder(selection)
        #expect(result.failure == nil && result.filesAdded == 1 && result.skippedZips >= 1 && result.unreadable >= 1)
        let loaded = await store.loadAll()
        #expect(loaded.lots.flatMap(\.files).map(\.originalName) == ["good.pdf"])
        let noSpace = try ImportLibrary(root:dir.appendingPathComponent("Small"))
        await noSpace.setAvailableCapacity { 0 }
        let low = try await noSpace.importFolder(selection)
        #expect(low.stoppedByStorage)
        let initial = await noSpace.loadAll()
        #expect(initial.lots.isEmpty && initial.damaged.isEmpty)
        await noSpace.setAvailableCapacity(nil)
        let retry = try await noSpace.importFolder(selection)
        #expect(retry.filesAdded == 1 && retry.failure == nil)
    }
    @Test func corruptedIndexDoesNotDeleteTheOnlyCopy() async throws {
        let (dir, inputs, store) = try setup()
        let source = inputs.appendingPathComponent("Kho cũ/Lô A")
        _ = try await store.importFolder(source)
        let batch = try #require(await store.loadAll().lots.first)
        let documents = await store.filesFolder(lotID: batch.id)
        let record = documents.deletingLastPathComponent().appendingPathComponent("lot.json")
        let held = try #require(batch.files.first)
        let retainedFile = documents.appendingPathComponent(held.name)
        let bytes = try Data(contentsOf: retainedFile)
        let mystery = documents.appendingPathComponent("unindexed.pdf")
        try bytes.write(to: mystery)
        var manifest = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: record)) as? [String: Any])
        manifest["id"] = UUID().uuidString
        try JSONSerialization.data(withJSONObject:manifest).write(to:record, options:.atomic)
        let restarted = try ImportLibrary(root:dir.appendingPathComponent("Library"))
        let result = await restarted.loadAll()
        #expect(result.lots.isEmpty && result.damaged.count == 1)
        #expect(try Data(contentsOf:retainedFile) == bytes)
        #expect(try Data(contentsOf:mystery) == bytes)
    }

    @Test func recoveringNeverCleansThroughSymlinkOutsideTheLibrary() async throws {
        let (dir, inputs, store) = try setup()
        _ = try await store.importFolder(inputs.appendingPathComponent("Kho cũ/Lô A"))
        let lot = try #require(await store.loadAll().lots.first)
        let files = await store.filesFolder(lotID: lot.id)
        let outside = dir.appendingPathComponent("External")
        try fm.moveItem(at:files, to:outside)
        let unrelated = outside.appendingPathComponent("outside-original.pdf")
        try Data("must survive".utf8).write(to:unrelated)
        try fm.createSymbolicLink(at:files, withDestinationURL:outside)
        let restarted = try ImportLibrary(root: dir.appendingPathComponent("Library"))
        _ = await restarted.loadAll()
        #expect(fm.fileExists(atPath: unrelated.path))
    }

    @Test func namedPipeIsNotASelectablePDF() throws {
        let (dir, _, _) = try setup()
        let namedPipe = dir.appendingPathComponent("fifo.pdf")
        try #require(mkfifo(namedPipe.path, 0o600) == 0)
        let plan = try ImportScanner.plan(folder: dir)
        let entries = plan.sources.flatMap(\.files).map(\.lastPathComponent)
        #expect(!entries.contains(namedPipe.lastPathComponent))
    }

    @Test func symlinkForALotMustNotRemoveOutsideFiles() async throws {
        let (dir, inputs, store) = try setup()
        _ = try await store.importFolder(inputs.appendingPathComponent("Kho cũ/Lô A"))
        let lot = try #require(await store.loadAll().lots.first)
        let lotDirectory = await store.filesFolder(lotID: lot.id).deletingLastPathComponent()
        let outside = dir.appendingPathComponent("ExternalLot")
        try fm.moveItem(at:lotDirectory, to:outside)
        let original = outside.appendingPathComponent("files/outside-original.pdf")
        try Data("must survive".utf8).write(to:original)
        try fm.createSymbolicLink(at:lotDirectory, withDestinationURL:outside)
        let reopened = try ImportLibrary(root:dir.appendingPathComponent("Library"))
        _ = await reopened.loadAll()
        #expect(fm.fileExists(atPath: original.path))
    }

}
