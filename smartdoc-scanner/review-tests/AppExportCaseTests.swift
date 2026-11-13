import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chạy từng suite AppModel trong một tiến trình với SMARTDOC_ROOT trỏ đến thư viện thử.
@MainActor @Suite(.serialized) struct AppExportCaseTests {
    private func fixture() async throws -> (AppModel, Batch) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let model = AppModel.shared
        for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        var batch = Batch(name: "Xuất thử")
        for number in 1...24 {
            var record = CaseRecord()
            let serial = Serial(String(format: "AB %08d", number))
            record.serial = number == 18 ? nil : serial
            record.serialStatus = number == 18 ? .suggested : .confirmed
            record.suggestion = number == 18 ? serial : nil
            record.gcnPages = [PageRecord(file: "GCN-\(number).pdf", width: 800, height: 600)]
            batch.cases.append(record)
        }
        model.batches = [batch]
        model.selection = .batch(batch.id)
        model.selectedCase = batch.cases[0].id
        model.alert = nil
        model.prompt = nil
        model.searchText = ""
        return (model, batch)
    }

    @Test func choosingTheActionClearsSearchAndOnlyNavigates() async throws {
        let (model, batch) = try await fixture()
        let id = batch.cases[17].id
        model.searchText = "00000001"
        model.viewedKind = .gt
        model.exportCurrent()
        let target = try #require(model.alert?.exportCase)
        #expect(target.batchID == batch.id && target.caseID == id)
        #expect(model.selectedCase == batch.cases[0].id && model.isSearching)
        model.openExportCase(batchID: target.batchID, caseID: target.caseID)
        #expect(model.selectedCase == id && model.viewedKind == .gcn && !model.isSearching)
        #expect(model.documentSelection == [.record(batch: batch.id, caseID: id)])
        #expect(model.currentBatch == batch)
        #expect(!model.isExporting && model.prompt == nil)
    }

    @Test func anOldAlertCannotOpenAnotherCaseOrBatch() async throws {
        let (model, batch) = try await fixture()
        model.exportCurrent()
        let target = try #require(model.alert?.exportCase)
        var updated = batch
        updated.cases[17].serial = updated.cases[17].suggestion
        updated.cases[17].serialStatus = .confirmed
        updated.cases[3].serialStatus = .missing
        model.batches = [updated]
        model.searchText = "00000001"
        model.openExportCase(batchID: target.batchID, caseID: target.caseID)
        #expect(model.selectedCase == batch.cases[0].id && model.isSearching)
        #expect(model.currentBatch == updated && model.rowToReveal == nil)
        let other = Batch(name: "Lô khác")
        model.batches = [batch, other]
        model.selection = .batch(other.id)
        model.openExportCase(batchID: target.batchID, caseID: target.caseID)
        #expect(model.currentBatch == other && model.selectedCase == nil)
    }
}
