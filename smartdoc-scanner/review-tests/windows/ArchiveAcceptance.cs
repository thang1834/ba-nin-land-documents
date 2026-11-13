using System.IO.Compression;
using PdfSharp.Pdf;
using SmartDoc.Core;
using Xunit;

public sealed class ArchiveAcceptance : IDisposable
{
    private readonly string root = Directory.CreateTempSubdirectory("smartdoc-win-qa-").FullName;

    public void Dispose() => Directory.Delete(root, true);

    private static byte[] MakePdf(int pages)
    {
        using var document = new PdfDocument();
        for (int i = 0; i < pages; i++)
            document.AddPage().Size = PdfSharp.PageSize.A4;
        using var buffer = new MemoryStream();
        document.Save(buffer, false);
        return buffer.ToArray();
    }

    [Theory]
    [InlineData("4.11.26am")]
    [InlineData("04.11.26PM-2")]
    [InlineData("4.11.2026")]
    public void OldFoldersHaveOneDayLabel(string name)
    {
        Assert.Equal("04.11.26", Naming.Label(name));
    }

    [Theory]
    [InlineData("31.02.26pm")]
    [InlineData("04.11.0000")]
    [InlineData("Hồ sơ lưu")]
    public void NonDatesCanStillBeDisplayedAsFolderNames(string name)
    {
        Assert.Null(Naming.BatchDate(name));
        Assert.Equal(name, Naming.Label(name));
    }

    [Theory]
    [InlineData("CON.pdf")]
    [InlineData("aux")]
    [InlineData("LPT1.test")]
    public void ExportFolderIsUsableOnWindows(string name)
    {
        var output = Naming.SanitizedBatchName(name);
        Assert.DoesNotContain(output.Split('.')[0].ToUpperInvariant(), new[] { "CON", "AUX", "LPT1" });
    }

    [Fact]
    public void OldPdfPairShowsBothWarningsAndOriginalPageCounts()
    {
        File.WriteAllBytes(Path.Combine(root, "đq000001 - gcn.PDF"), MakePdf(2));
        File.WriteAllBytes(Path.Combine(root, "đq000001 - gt.PDF"), MakePdf(4));
        var row = Assert.Single(BatchValidator.Validate(root).Cases);
        Assert.Equal("ĐQ 000001", row.DisplayName);
        Assert.Equal(2, row.Gcn!.PageCount);
        Assert.Equal(4, row.Gt!.PageCount);
        Assert.Equal(2, row.Issues.OfType<BatchIssue.NonCanonicalName>().Count());
    }

    [Fact]
    public void LegacyZipRepairPersistsOnCopiesAndSurvivesReimport()
    {
        var inbox = Directory.CreateDirectory(Path.Combine(root, "Nguồn thử")).FullName;
        var zipPath = Path.Combine(inbox, "4.11.26am.zip");
        var originals = new Dictionary<string, byte[]>
        {
            ["đq000001 - gcn.pdf"] = MakePdf(2),
            ["đq000001 - gt.pdf"] = MakePdf(4),
        };
        using (var archive = ZipFile.Open(zipPath, ZipArchiveMode.Create))
            foreach (var file in originals)
            {
                using var stream = archive.CreateEntry(file.Key, CompressionLevel.Optimal).Open();
                stream.Write(file.Value);
            }
        byte[] originalZip = File.ReadAllBytes(zipPath);
        var path = Path.Combine(root, "Thư viện");
        var library = new ImportLibrary(path);
        var id = Assert.Single(library.ImportFolder(inbox).LotIds);
        var folder = library.FilesFolder(id);
        var row = Assert.Single(BatchValidator.Validate(folder).Cases);
        var serial = Serial.TryParse("ĐQ 000002")!;
        library.RenameFiles(id, row.FileRenames(serial));
        var reopened = new ImportLibrary(path);
        var lot = Assert.Single(reopened.LoadAll().Lots);
        Assert.Equal(id, lot.Id);
        Assert.Equal(2, lot.Files.Count);
        Assert.Equal(0, reopened.ImportFolder(inbox).FilesAdded);
        foreach (var file in lot.Files)
            Assert.Equal(originals[file.OriginalName], File.ReadAllBytes(Path.Combine(folder, file.Name)));
        Assert.Equal(originalZip, File.ReadAllBytes(zipPath));
        var fixedRow = Assert.Single(BatchValidator.Validate(folder).Cases);
        Assert.Equal("ĐQ 000002", fixedRow.DisplayName);
        Assert.False(fixedRow.HasFileNameIssue);
        Assert.Equal(4, fixedRow.Gt!.PageCount);
    }

    [Fact]
    public void OneDayZipKeepsBothDifferentVariantsAndDeduplicatesIdenticalPdfs()
    {
        var morning = Directory.CreateDirectory(Path.Combine(root, "4.11.26am"));
        var afternoon = Directory.CreateDirectory(Path.Combine(root, "4.11.26pm"));
        var day = Assert.Single(DayGroup.Group(new[] { morning, afternoon }.Select(
            d => new DaySource(new SidebarItem.Opened(d.FullName), d.Name, 1))));
        Assert.Equal("04.11.26", day.Title);
        var first = MakePdf(2);
        var second = MakePdf(4);
        var same = MakePdf(1);
        const string name = "ĐQ 000001-GCN.pdf", gt = "ĐQ 000001-GT.pdf";
        File.WriteAllBytes(Path.Combine(morning.FullName, name), first);
        File.WriteAllBytes(Path.Combine(afternoon.FullName, name), second);
        foreach (var dir in new[] { morning, afternoon })
            File.WriteAllBytes(Path.Combine(dir.FullName, gt), same);
        var sources = new[] { morning, afternoon }.Select(d =>
            new ExportArchive(d.Name, Directory.GetFiles(d.FullName))).ToList();
        var store = new BatchStore(Path.Combine(root, "Batches"));
        var dest = Path.Combine(root, "Xuất");
        var output = BatchExporter.ExportDay(day.Title, [], sources, store, dest);
        Assert.Equal("04.11.26.zip", Path.GetFileName(output.Zip));
        var previous = File.ReadAllBytes(output.Zip);
        using (var archive = ZipFile.OpenRead(output.Zip))
        {
            Assert.Equal(3, archive.Entries.Count);
            var variants = new List<byte[]>();
            foreach (var entry in archive.Entries)
            {
                Assert.Equal(entry.Name, entry.FullName);
                using var stream = entry.Open();
                using var buffer = new MemoryStream();
                stream.CopyTo(buffer);
                if (entry.Name == gt)
                    Assert.Equal(same, buffer.ToArray());
                else
                {
                    Assert.Contains(entry.Name, new[] { name, "ĐQ 000001-GCN (bản 2).pdf" });
                    variants.Add(buffer.ToArray());
                }
            }
            Assert.Contains(variants, bytes => bytes.SequenceEqual(first));
            Assert.Contains(variants, bytes => bytes.SequenceEqual(second));
        }
        File.WriteAllText(Path.Combine(afternoon.FullName, name), "synthetic interrupted copy");
        Assert.Throws<SmartDocException>(() =>
            BatchExporter.ExportDay(day.Title, [], sources, store, dest, ExportConflict.Replace));
        Assert.Equal(previous, File.ReadAllBytes(output.Zip));
    }

    [Fact]
    public void NewCaseCanReopenAddGtAndExportAfterConfirmingTheSerial()
    {
        var path = Path.Combine(root, "Lô làm việc");
        var store = new BatchStore(path);
        var batch = store.Create("04.11.26");
        var gcn = Path.Combine(root, "gcn.pdf");
        var gt = Path.Combine(root, "gt.pdf");
        File.WriteAllBytes(gcn, MakePdf(2));
        File.WriteAllBytes(gt, MakePdf(4));
        var scan = store.Commit(ScanImport.Payloads(gcn), new ScanTarget.NewCase(batch.Id));
        store = new BatchStore(path);
        var updated = store.Commit(ScanImport.Payloads(gt), new ScanTarget.Gt(batch.Id, scan.CaseId));
        Assert.False(BatchExporter.Check(updated.Batch).CanExport);
        var named = store.SetSerial(batch.Id, scan.CaseId, Serial.TryParse("ĐQ 000003"), SerialStatus.Confirmed);
        var result = BatchExporter.Export(named, store, Path.Combine(root, "Kết quả"));
        Assert.Equal(2, PdfTools.PageCount(Path.Combine(result.Folder, "ĐQ 000003-GCN.pdf")));
        Assert.Equal(4, PdfTools.PageCount(Path.Combine(result.Folder, "ĐQ 000003-GT.pdf")));
    }
}
