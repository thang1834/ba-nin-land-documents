import Testing
@testable import SmartDocCore

struct ExportCaseReviewTests {
    private func record(_ status: SerialStatus, _ serial: String? = nil) -> CaseRecord {
        var record = CaseRecord()
        record.serialStatus = status
        record.serial = serial.flatMap(Serial.init)
        record.gcnPages = [PageRecord(file: "sample.pdf", width: 800, height: 600)]
        return record
    }

    @Test func actionableCasesMatchTheBlockingReasons() {
        let pending = record(.pending)
        let suggested = record(.suggested)
        let missing = record(.missing)
        let broken = record(.auto)
        let first = record(.confirmed, "AB 00000012")
        let duplicate = record(.auto, "AB 00000012")
        var noCover = record(.pending)
        noCover.gcnPages = []
        let good = record(.confirmed, "AB 00000013")
        var batch = Batch(name: "Lô thử")
        batch.cases = [pending, good, suggested, first, noCover, missing, duplicate, broken]
        let result = BatchExporter.check(batch)
        #expect(result.casesToReview == [suggested.id, missing.id, broken.id, first.id, duplicate.id, noCover.id])
        #expect(result.missingCoverCount == 1 && result.readingSerialCount == 1 && result.nameReviewCount == 5)
        #expect(result.blockers == ["1 hồ sơ cần bổ sung bìa GCN.", "1 hồ sơ chưa có tên. Đối chiếu bìa và nhập số seri.",
                                    "1 hồ sơ chờ xác nhận tên. Đối chiếu số gợi ý với bìa GCN.",
                                    "1 hồ sơ thiếu số seri. Hãy nhập lại số.", "Số seri bị trùng: AB 00000012.",
                                    "1 hồ sơ đang đọc số seri. Chờ đọc xong rồi thử lại."])
    }

    @Test func aGTFirstCaseNeedsItsCoverBeforeAName() {
        var gtFirst = record(.missing)
        gtFirst.gcnPages = []
        gtFirst.gtPages = [PageRecord(file: "gt.pdf", width: 900, height: 600)]
        var batch = Batch(name: "Lô thử")
        let needsName = record(.missing)
        batch.cases = [gtFirst, needsName]
        let missing = BatchExporter.check(batch)
        #expect(missing.casesToReview == [gtFirst.id, needsName.id])
        #expect(missing.blockers == ["1 hồ sơ cần bổ sung bìa GCN.", "1 hồ sơ chưa có tên. Đối chiếu bìa và nhập số seri."])
        batch.cases[1].serialStatus = .pending
        let reading = BatchExporter.check(batch)
        #expect(reading.casesToReview == [gtFirst.id])
        #expect(reading.missingCoverCount == 1 && reading.readingSerialCount == 1 && reading.nameReviewCount == 0)
        #expect(reading.blockers == ["1 hồ sơ cần bổ sung bìa GCN.", "1 hồ sơ đang đọc số seri. Chờ đọc xong rồi thử lại."])
        #expect(reading.warnings == missing.warnings)
    }

    @Test func aDuplicateAcrossCasesWithAndWithoutCoversStillBlocksBoth() {
        var noCover = record(.confirmed, "AB 00000010")
        noCover.gcnPages = []
        let second = record(.confirmed, "AB 00000010")
        var batch = Batch(name: "Lô thử")
        batch.cases = [noCover, second]
        let result = BatchExporter.check(batch)
        #expect(!result.canExport && result.casesToReview == [noCover.id, second.id])
        #expect(result.missingCoverCount == 1 && result.nameReviewCount == 1)
        #expect(result.blockers == ["1 hồ sơ cần bổ sung bìa GCN.", "Số seri bị trùng: AB 00000010."])
    }

    @Test func anEmptyBatchWaitingForOCROrWarningsOfferNoCaseToFix() {
        var batch = Batch(name: "Lô thử")
        #expect(!BatchExporter.check(batch).canExport)
        #expect(BatchExporter.check(batch).casesToReview.isEmpty)
        batch.cases = [record(.pending)]
        #expect(!BatchExporter.check(batch).canExport)
        #expect(BatchExporter.check(batch).casesToReview.isEmpty)
        batch.cases = [record(.confirmed, "AB 00000010")]
        let warningsOnly = BatchExporter.check(batch)
        #expect(warningsOnly.canExport)
        #expect(!warningsOnly.warnings.isEmpty)
        #expect(warningsOnly.casesToReview.isEmpty)
    }
}
