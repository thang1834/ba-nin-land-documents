import AppKit
import CoreGraphics
import ObjectiveC
import Foundation
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

private func repairPDF(_ url: URL, pages: Int, shade: CGFloat = 0.5) throws -> Data {
    var box = CGRect(x: 0, y: 0, width: 595, height: 842)
    let ctx = try #require(CGContext(url as CFURL, mediaBox: &box, nil))
    for _ in 0..<pages {
        ctx.beginPDFPage(nil)
        ctx.setFillColor(gray: shade, alpha: 1)
        ctx.fill(box)
        ctx.endPDFPage()
    }
    ctx.closePDF()
    return try Data(contentsOf: url)
}

@Suite struct CodexArchiveRepairCore {
    private let fm = FileManager.default

    private func fixture() throws -> (URL, URL, ImportLibrary) {
        let root = fm.temporaryDirectory.appendingPathComponent("CodexRepairCore-" + UUID().uuidString)
        let source = root.appendingPathComponent("Source/30.10.26")
        try fm.createDirectory(at: source, withIntermediateDirectories: true)
        _ = try repairPDF(source.appendingPathComponent("XY 140001 - GCN.pdf"), pages: 2)
        _ = try repairPDF(source.appendingPathComponent("XY 140001 - GT.pdf"), pages: 4, shade: 0.8)
        return (root, source, ImportLibrary(root: root.appendingPathComponent("Library")))
    }

    private func files(_ url: URL) throws -> [String: Data] {
        try Dictionary(uniqueKeysWithValues: fm.contentsOfDirectory(at: url, includingPropertiesForKeys: nil).map {
            ($0.lastPathComponent, try Data(contentsOf: $0))
        })
    }

    private func renames() -> [FileRename] {
        [.init(kind: .gcn, current: "XY 140001 - GCN.pdf", proposed: "XY 140001-GCN.pdf"),
         .init(kind: .gt, current: "XY 140001 - GT.pdf", proposed: "XY 140001-GT.pdf")]
    }

    @Test func repairKeepsBytesAndBothReimportSpellingsAcrossReopen() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let original = try files(source)
        let imported = try await library.importFolder(source)
        let id = try #require(imported.lotIDs.first)
        let fixed = try await library.renameFiles(lotID: id, renames: renames())
        let target = await library.filesFolder(lotID: id)
        #expect(fixed.id == id && fixed.files.count == 2)
        for change in renames() {
            #expect(try Data(contentsOf: target.appendingPathComponent(change.proposed)) == original[change.current])
        }
        #expect(try files(source) == original)
        #expect(try BatchValidator.validate(folder: target).cases.first?.hasFileNameIssue == false)
        #expect(try await library.importFolder(source).filesAdded == 0)
        let canonical = root.appendingPathComponent("Export/30.10.26")
        try fm.createDirectory(at: canonical, withIntermediateDirectories: true)
        for change in renames() { try original[change.current]?.write(to: canonical.appendingPathComponent(change.proposed)) }
        #expect(try await library.importFolder(canonical).filesAdded == 0)
        let restarted = ImportLibrary(root: root.appendingPathComponent("Library"))
        let reloaded = await restarted.loadAll()
        #expect(reloaded.damaged.isEmpty && reloaded.lots.count == 1)
        #expect(reloaded.lots.first?.files.count == 2)
    }

    @Test(arguments: ["renameBeforeManifest", "renameAfterManifest"])
    func interruptedRepairRecoversOneCompletePair(point: String) async throws {
        struct Interrupted: Error {}
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let old = try files(source)
        let imported = try await library.importFolder(source)
        let id = try #require(imported.lotIDs.first)
        await library.setFaultInjector { if $0 == point { throw Interrupted() } }
        do {
            _ = try await library.renameFiles(lotID: id, renames: renames())
            Issue.record("Fault point did not interrupt")
        } catch is Interrupted {}
        let restarted = ImportLibrary(root: root.appendingPathComponent("Library"))
        let state = await restarted.loadAll()
        let lot = try #require(state.lots.first)
        let folder = await restarted.filesFolder(lotID: id)
        let expected = point == "renameBeforeManifest" ? old : Dictionary(uniqueKeysWithValues: renames().map { ($0.proposed, old[$0.current]!) })
        #expect(try files(folder) == expected && lot.files.count == 2 && state.damaged.isEmpty)
        #expect(try files(source) == old)
    }

    @Test func collisionRefusesBothRenames() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        _ = try repairPDF(source.appendingPathComponent("XY 140001-GT.pdf"), pages: 2, shade: 0.1)
        let old = try files(source)
        let imported = try await library.importFolder(source)
        let id = try #require(imported.lotIDs.first)
        do {
            _ = try await library.renameFiles(lotID: id, renames: renames())
            Issue.record("Collision overwrote a distinct file")
        } catch SmartDocError.renameConflict {}
        let folder = await library.filesFolder(lotID: id)
        #expect(try files(folder) == old)
        #expect(try files(source) == old)
    }

    @Test func caseOnlyRenameAndInterruptedCaseOnlyRenameKeepFiles() async throws {
        struct Interrupted: Error {}
        for point in ["none", "renameBeforeManifest", "renameAfterManifest"] {
            let (root, source, library) = try fixture()
            defer { try? fm.removeItem(at: root) }
            let lower = "xy 140002-gcn.PDF"
            let bytes = try repairPDF(source.appendingPathComponent(lower), pages: 2)
            let imported = try await library.importFolder(source)
            let id = try #require(imported.lotIDs.first)
            await library.setFaultInjector { if $0 == point { throw Interrupted() } }
            do {
                _ = try await library.renameFiles(lotID: id, renames: [.init(kind: .gcn, current: lower, proposed: "XY 140002-GCN.pdf")])
                #expect(point == "none")
            } catch is Interrupted {}
            let restarted = ImportLibrary(root: root.appendingPathComponent("Library"))
            let state = await restarted.loadAll()
            let lot = try #require(state.lots.first)
            let current = try #require(lot.files.first { $0.originalName == lower })
            let folder = await restarted.filesFolder(lotID: id)
            #expect(try Data(contentsOf: folder.appendingPathComponent(current.name)) == bytes)
            #expect(lot.files.count == 3 && state.damaged.isEmpty)
        }
    }

    @Test func openedArchiveProducesManagedCopyAndRepeatingIsIdempotent() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let original = try files(source)
        let first = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
        let second = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
        #expect(first.id == second.id && second.files.count == 2)
        #expect(try files(source) == original)
        let target = await library.filesFolder(lotID: first.id)
        #expect(try BatchValidator.validate(folder: target).cases.first?.hasFileNameIssue == false)
    }

    @Test func openedRepairMustNotDropAnUnreadableNeighborWhenReplacingItsSource() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let badName = "XY 140099-GCN.pdf"
        let bad = Data("A synthetic PDF that became unreadable".utf8)
        try bad.write(to: source.appendingPathComponent(badName))
        do {
            let saved = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
            #expect(saved.files.contains { $0.name == badName },
                    "A successful save must not silently omit another record when the opened source is closed")
        } catch SmartDocError.repairSourceIncomplete { }
        #expect(try Data(contentsOf: source.appendingPathComponent(badName)) == bad)
        #expect(await library.loadAll().lots.isEmpty, "A refused opened repair must not leave a partial imported lot")
    }

    @Test func failedOpenedRepairLeavesExistingLibraryExactlyAsBefore() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let already = root.appendingPathComponent("Existing/30.10.26")
        try fm.createDirectory(at: already, withIntermediateDirectories: true)
        _ = try repairPDF(already.appendingPathComponent("XY 140001-GCN.pdf"), pages: 2, shade: 0.1)
        _ = try repairPDF(already.appendingPathComponent("XY 140001-GT.pdf"), pages: 4, shade: 0.2)
        let imported = try await library.importFolder(already)
        let id = try #require(imported.lotIDs.first)
        let target = await library.filesFolder(lotID: id)
        let before = try files(target)
        do {
            _ = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
            Issue.record("A conflicting correction unexpectedly succeeded")
        } catch SmartDocError.renameConflict { }
        let after = await library.loadAll()
        #expect(after.lots.count == 1 && after.lots.first?.files.count == 2,
                "Failed correction must not leave extra uncorrected imports")
        #expect(try files(target) == before)
    }

    @Test(arguments: [false, true])
    func interruptedOpenedRepairDoesNotLeaveAPartialNewLot(existing: Bool) async throws {
        struct Interrupted: Error {}
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        let old = try files(source)
        if existing {
            let existingFolder = root.appendingPathComponent("Existing/30.10.26")
            try fm.createDirectory(at: existingFolder, withIntermediateDirectories: true)
            _ = try repairPDF(existingFolder.appendingPathComponent("XY 149999-GCN.pdf"), pages: 2)
            _ = try await library.importFolder(existingFolder)
        }
        let before = await library.loadAll().lots
        await library.setFaultInjector { if $0 == "renameBeforeManifest" { throw Interrupted() } }
        do {
            _ = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
            Issue.record("Fault was not exercised")
        } catch is Interrupted { }
        let after = await library.loadAll()
        #expect(after.lots == before, "Failed opened repair must not add an uncorrected copy alongside the opened source")
        #expect(try files(source) == old)
        await library.setFaultInjector(nil)
        let retry = try await library.saveOpenedLot(folder: source, name: "30.10.26", renames: renames())
        #expect(retry.files.count == (existing ? 3 : 2))
        let target = await library.filesFolder(lotID: retry.id)
        #expect(try BatchValidator.validate(folder: target).cases.first { $0.id == "XY140001" }?.hasFileNameIssue == false)
    }

    @Test func openedNameMustNotSilentlyRepairAnUnrelatedIdenticalLot() async throws {
        let (root, source, library) = try fixture()
        defer { try? fm.removeItem(at: root) }
        _ = try await library.importFolder(source)
        let different = root.appendingPathComponent("Other/29.10.26")
        try fm.createDirectory(at: different, withIntermediateDirectories: true)
        for (name, bytes) in try files(source) { try bytes.write(to: different.appendingPathComponent(name)) }
        let saved = try await library.saveOpenedLot(folder: different, name: "29.10.26", renames: renames())
        #expect(saved.name == "29.10.26")
        let lots = await library.loadAll().lots
        let original = try #require(lots.first { $0.name == "30.10.26" })
        #expect(original.files.allSatisfy { $0.name == $0.originalName })
    }
}

private final class RepairGate: @unchecked Sendable {
    let entered = DispatchSemaphore(value: 0)
    let proceed = DispatchSemaphore(value: 0)
}

private final class RepairFinder: NSObject {
    @objc func discardReveal(_ urls: [URL]) {}
    static let installed: Void = {
        let original = class_getInstanceMethod(NSWorkspace.self, #selector(NSWorkspace.activateFileViewerSelecting(_:)))!
        let substitute = class_getInstanceMethod(RepairFinder.self, #selector(RepairFinder.discardReveal(_:)))!
        method_setImplementation(original, method_getImplementation(substitute))
    }()
}

@Suite(.serialized) @MainActor struct CodexArchiveRepairApp {
    private func wait(_ ready: () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(12)
        while !ready() {
            try #require(ContinuousClock.now < deadline, "Operation did not settle")
            try await Task.sleep(for: .milliseconds(10))
        }
    }

    private func prepare(_ name: String) async throws -> (URL, AppModel, CaseReport, Data) {
        _ = RepairFinder.installed
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        let root = URL(fileURLWithPath: path)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("output").path], forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await wait { !model.batches.isEmpty }
        let source = root.appendingPathComponent("source/"+name)
        try FileManager.default.createDirectory(at: source, withIntermediateDirectories: true)
        let gcn = try repairPDF(source.appendingPathComponent("XY 140010 - GCN.pdf"), pages: 2)
        _ = try repairPDF(source.appendingPathComponent("XY 140010 - GT.pdf"), pages: 4)
        model.open([source])
        try await wait { model.currentLot?.folder == source }
        model.selectedReportCase = "XY140010"
        let item = try #require(model.currentLot?.report.cases.first)
        return (source, model, item, gcn)
    }

    @Test func openedRepairReplacesOnlyItsSourceAndRefreshesSearchAndWarnings() async throws {
        let (source, model, item, bytes) = try await prepare("30.10.31")
        let before = model.dayGroups.first { $0.sources.contains { $0.id == .report(source) } }
        #expect(before?.sources.count == 1)
        #expect(await model.repairFileNames(of: item, serial: Serial("XY 140010")!))
        guard case .imported(let id) = model.selection else { Issue.record("Wrong selection"); return }
        try await wait { model.importedReports[id] != nil }
        #expect(model.selectedReportCase == "XY140010")
        #expect(model.currentLot?.report.cases.first?.hasFileNameIssue == false)
        #expect(!model.lots.contains { $0.folder == source })
        #expect(model.selectedDay?.sources.count == 1)
        #expect(try Data(contentsOf: source.appendingPathComponent("XY 140010 - GCN.pdf")) == bytes)
        let results = model.documentSearchResults(for: "XY 140010")
        let importedNames = results.filter { $0.source == .imported(id) }.map(\.filename)
        #expect(Set(importedNames) == ["XY 140010-GCN.pdf", "XY 140010-GT.pdf"])
        #expect(!results.contains { $0.source == .report(source) })
        let folder = await model.library.filesFolder(lotID: id)
        let exportSources = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        #expect(Set(exportSources.map(\.lastPathComponent)) == Set(importedNames))
        model.alert = nil
        model.exportCurrent()
        try await wait { !model.isExporting }
        #expect(model.alert == nil)
        let zip = model.exportFolder.appendingPathComponent("30.10.31.zip")
        let result = try ZipReader.extractPDFs(zip: zip, into: source.deletingLastPathComponent().appendingPathComponent("unpacked"))
        #expect(Set(result.pdfFiles.map(\.lastPathComponent)) == Set(importedNames))
        let gcn = try #require(result.pdfFiles.first { $0.lastPathComponent.hasSuffix("-GCN.pdf") })
        #expect(try Data(contentsOf: gcn) == bytes)

    }

    @Test func repairingOpenedZIPKeepsTheZIPAndSelectsTheCorrectedSerial() async throws {
        let (source, model, _, bytes) = try await prepare("28.10.31")
        let folderLot = try #require(model.currentLot)
        let zip = source.deletingLastPathComponent().appendingPathComponent("28.10.31.zip")
        try ZipWriter.write(files: [
            source.appendingPathComponent("XY 140010 - GCN.pdf"),
            source.appendingPathComponent("XY 140010 - GT.pdf")
        ], to: zip)
        let before = try Data(contentsOf: zip)
        model.close(lot: folderLot)
        model.open([zip])
        try await wait { model.currentLot?.name == "28.10.31" && model.currentLot?.temporary == true }
        let opened = try #require(model.currentLot)
        model.selectedReportCase = "XY140010"
        let item = try #require(opened.report.cases.first)
        model.reportKind = .gt
        #expect(await model.repairFileNames(of: item, serial: Serial("XY 140011")!, page: 3))
        guard case .imported(let id) = model.selection else { Issue.record("Missing saved ZIP lot"); return }
        try await wait { model.importedReports[id] != nil }
        #expect(model.currentLot?.name == "28.10.31")
        #expect(model.selectedReportCase == "XY140011")
        #expect(model.currentLot?.report.cases.first?.id == "XY140011")
        #expect(model.currentLot?.report.cases.first?.hasFileNameIssue == false)
        #expect(model.selectedDay?.sources.count == 1)
        let corrected = try #require(model.currentLot?.report.cases.first?.gcn?.url)
        #expect(try Data(contentsOf: corrected) == bytes)
        #expect(try Data(contentsOf: zip) == before)
        let correctedGT = try #require(model.currentLot?.report.cases.first?.gt?.url)
        #expect(model.takePageAfterRepair(for: correctedGT) == 3)
        #expect(model.takePageAfterRepair(for: correctedGT) == 0)

    }

    @Test func sameFilenameInAnotherLotStartsOnItsFirstPageAfterRepair() async throws {
        let (source, model, item, _) = try await prepare("27.10.31")
        let otherFolder = source.deletingLastPathComponent().appendingPathComponent("26.10.31")
        try FileManager.default.createDirectory(at: otherFolder, withIntermediateDirectories: true)
        let otherGT = otherFolder.appendingPathComponent("XY 140010-GT.pdf")
        _ = try repairPDF(otherGT, pages: 4, shade: 0.3)
        model.reportKind = .gt
        #expect(await model.repairFileNames(of: item, serial: Serial("XY 140010")!, page: 3))
        #expect(model.takePageAfterRepair(for: otherGT) == 0)
    }

    @Test func busyStateCoversTheWholeOpenedCopyAndRepairOperation() async throws {
        let (_, model, item, _) = try await prepare("29.10.31")
        let gate = RepairGate()
        await model.library.setFaultInjector { point in
            if point == "stage" {
                gate.entered.signal()
                _ = gate.proceed.wait(timeout: .now() + 8)
            }
        }
        let operation = Task { await model.repairFileNames(of: item, serial: Serial("XY 140010")!) }
        let entered = await Task.detached { gate.entered.wait(timeout: .now() + 8) == .success }.value
        #expect(entered)
        #expect(model.isBusy, "Updating or exporting must wait while an archive repair is being copied")
        // The opened source has two PDFs; allow both stages to finish.
        gate.proceed.signal()
        gate.proceed.signal()
        let success = await operation.value
        await model.library.setFaultInjector(nil)
        #expect(success)
        #expect(!model.isImporting)
    }
}
