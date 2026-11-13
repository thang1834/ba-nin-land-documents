using Xunit;

namespace SmartDoc.Core.Tests;

public class StoreTests
{
    private static PagePayload Page(double shade = 0.5) => new(Fake.Pdf(1, shade), "pdf", 595, 842);

    [Fact]
    public void AScanOpensACaseAndWaitsForItsSerial()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var batch = store.Create("04.11.26");
        var commit = store.Commit([Page(), Page()], new ScanTarget.NewCase(batch.Id));
        Assert.True(commit.NeedsReading);
        var record = Assert.Single(commit.Batch.Cases);
        Assert.Equal(2, record.GcnPages.Count);
        Assert.Equal("Đang đọc số seri…", record.DisplayName);
        Assert.All(record.GcnPages, p => Assert.True(File.Exists(store.PagePath(batch.Id, p))));
    }

    [Fact]
    public void ScanningGTFirstWaitsForCover()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var batch = store.Create("lo");
        var commit = store.Commit([Page()], new ScanTarget.NewCaseFromGT(batch.Id));
        Assert.False(commit.NeedsReading);
        Assert.Equal("Chờ GCN", commit.Batch.Cases[0].DisplayName);
        var cover = store.Commit([Page()], new ScanTarget.Gcn(batch.Id, commit.CaseId));
        Assert.True(cover.NeedsReading);
    }

    [Fact]
    public void ASerialCannotBeUsedTwiceInALot()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var first = store.Commit([Page()], new ScanTarget.NewCase(id)).CaseId;
        var second = store.Commit([Page()], new ScanTarget.NewCase(id)).CaseId;
        store.SetSerial(id, first, Serial.TryParse("AB 123456"), SerialStatus.Confirmed);
        var error = Assert.Throws<SmartDocException>(() => store.SetSerial(id, second, Serial.TryParse("ab123456"), SerialStatus.Confirmed));
        Assert.True(error.Is(nameof(SmartDocException.DuplicateSerial)));
    }

    [Fact]
    public void AStaleReadingIsIgnored()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var commit = store.Commit([Page()], new ScanTarget.NewCase(id));
        var record = commit.Batch.Cases[0];
        store.SetSerial(id, record.Id, Serial.TryParse("AB 123456"), SerialStatus.Confirmed);
        Assert.Null(store.ApplyReading(id, record.Id, record.GcnVersion, record.SerialVersion, Serial.TryParse("CD 654321")));
        Assert.Equal("AB 123456", store.Get(id).Cases[0].Serial);
    }

    [Fact]
    public void AReadingIsOnlyASuggestion()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var record = store.Commit([Page()], new ScanTarget.NewCase(id)).Batch.Cases[0];
        var batch = store.ApplyReading(id, record.Id, record.GcnVersion, record.SerialVersion, Serial.TryParse("AB 123456"))!;
        Assert.Equal(SerialStatus.Suggested, batch.Cases[0].SerialStatus);
        Assert.Equal("AB 123456?", batch.Cases[0].DisplayName);
        Assert.False(BatchExporter.Check(batch).CanExport);
    }

    [Fact]
    public void ACaseStillReadingBlocksExportAndCanBeOpened()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var commit = store.Commit([Page()], new ScanTarget.NewCase(id));
        var check = BatchExporter.Check(commit.Batch);
        Assert.False(check.CanExport);
        Assert.Contains("1 hồ sơ đang đọc số seri. Chờ đọc xong, hoặc nhập số seri rồi Xác nhận.", check.Blockers);
        Assert.Contains(commit.CaseId, check.CasesToReview);
    }

    [Fact]
    public void LeftoverPagesAreCleanedAndRecordsSurviveReload()
    {
        using var room = new Room();
        var path = room.Sub("kho");
        var store = new BatchStore(path);
        var id = store.Create("lo").Id;
        var commit = store.Commit([Page()], new ScanTarget.NewCase(id));
        var stray = Path.Combine(path, id.ToString("D"), "pages", "thua.pdf");
        File.WriteAllBytes(stray, [1]);
        var (batches, damaged) = new BatchStore(path).LoadAll();
        Assert.Equal(0, damaged);
        Assert.Single(batches[0].Cases);
        Assert.False(File.Exists(stray));
        Assert.True(File.Exists(store.PagePath(id, commit.Batch.Cases[0].GcnPages[0])));
    }

    [Fact]
    public void ADamagedManifestIsCountedNotDeleted()
    {
        using var room = new Room();
        var path = room.Sub("kho");
        var store = new BatchStore(path);
        var id = store.Create("lo").Id;
        File.WriteAllText(Path.Combine(path, id.ToString("D"), "batch.json"), "{ hỏng");
        var (batches, damaged) = store.LoadAll();
        Assert.Empty(batches);
        Assert.Equal(1, damaged);
        Assert.True(Directory.Exists(Path.Combine(path, id.ToString("D"))));
    }

    [Fact]
    public void DeletingACoverDropsItsUnconfirmedName()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var commit = store.Commit([Page()], new ScanTarget.NewCase(id));
        var record = commit.Batch.Cases[0];
        store.SetSerial(id, record.Id, Serial.TryParse("AB 123456"), SerialStatus.Auto);
        var batch = store.DeletePage(id, record.Id, DocumentKind.GCN, record.GcnPages[0].Id);
        Assert.Null(batch.Cases[0].Serial);
        Assert.False(File.Exists(store.PagePath(id, record.GcnPages[0])));
    }

    [Fact]
    public void ExportingTracksTheRevisionThatWasExported()
    {
        using var room = new Room();
        var store = new BatchStore(room.Sub("kho"));
        var id = store.Create("lo").Id;
        var snapshot = store.Commit([Page()], new ScanTarget.NewCase(id)).Batch;
        store.Commit([Page()], new ScanTarget.NewCase(id));
        Assert.True(store.MarkExported(id, snapshot.Revision).ChangedSinceExport);
    }
}
