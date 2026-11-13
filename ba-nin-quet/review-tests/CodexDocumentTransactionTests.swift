import Foundation
import Testing
@testable import SmartDocCore

/// A scan reported as failed must not already have been partially committed,
/// because AppModel retains it and retry submits the complete payload again.
@Suite struct CodexDocumentTransactionTests {
    enum Injected: Error { case failure }
    final class ManifestFault: @unchecked Sendable {
        let lock = NSLock()
        var count = 0
        func check(_ phase: String) throws {
            guard phase == "beforeManifest" else { return }
            lock.lock()
            count += 1
            let shouldFail = count == 2
            lock.unlock()
            if shouldFail { throw Injected.failure }
        }
    }
    private func payload() -> PagePayload {
        // Storage-level fixture: never passed to OCR or the real app.
        PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 30, height: 40)
    }

    @Test func gtFirstMustNotPartiallyCommitThenReportFailure() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexGTTransaction-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "synthetic-GT-first")
        let fault = ManifestFault()
        await store.setFaultInjector { try fault.check($0) }
        var failed = false
        do { _ = try await store.commit(pages: [payload()], to: .newCaseFromGT(batchID: batch.id)) }
        catch Injected.failure { failed = true }
        let reopened = try BatchStore(root: root)
        let persisted = try await reopened.batch(batch.id)
        if failed {
            #expect(persisted.cases.isEmpty, "A failed new GT scan must not leave a hidden committed case before retry")
            await store.setFaultInjector(nil)
            _ = try await store.commit(pages: [payload()], to: .newCaseFromGT(batchID: batch.id))
        } else {
            #expect(persisted.cases.count == 1)
            #expect(persisted.cases.first?.serialStatus == .missing)
        }
        let final = try await store.batch(batch.id)
        #expect(final.cases.count == 1, "One original scan plus an error retry must create exactly one case")
    }

    @Test func addingGCNMustNotPartiallyAppendThenDuplicateOnRetry() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexGCNTransaction-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "synthetic-GCN-later")
        let initial = try await store.commit(pages: [payload()], to: .newCaseFromGT(batchID: batch.id))
        let fault = ManifestFault()
        await store.setFaultInjector { try fault.check($0) }
        var failed = false
        do { _ = try await store.commit(pages: [payload()], to: .gcn(batchID: batch.id, caseID: initial.caseID)) }
        catch Injected.failure { failed = true }
        let reopened = try BatchStore(root: root)
        let persisted = try #require(try await reopened.batch(batch.id).cases.first)
        if failed {
            #expect(persisted.gcnPages.isEmpty, "A failed append must leave the original GT-only case intact")
            await store.setFaultInjector(nil)
            _ = try await store.commit(pages: [payload()], to: .gcn(batchID: batch.id, caseID: initial.caseID))
        } else {
            #expect(persisted.gcnPages.count == 1 && persisted.serialStatus == .pending)
        }
        let final = try #require(try await store.batch(batch.id).cases.first)
        #expect(final.gcnPages.count == 1, "Recovery must not append the same GCN scan twice")
        #expect(final.gtPages.count == 1)
    }
}
