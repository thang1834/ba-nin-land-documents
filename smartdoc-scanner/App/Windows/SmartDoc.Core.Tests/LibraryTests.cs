using System.IO.Compression;
using Xunit;

namespace SmartDoc.Core.Tests;

public class LibraryTests
{
    private static readonly FileRename[] Pair =
    [
        new(DocumentKind.GCN, "ab 123456 - gcn.pdf", "AB 123456-GCN.pdf"),
        new(DocumentKind.GT, "ab 123456 - gt.pdf", "AB 123456-GT.pdf"),
    ];

    private static string[] Names(string folder) => Directory.GetFiles(folder).Select(f => Path.GetFileName(f)!).Order(StringComparer.Ordinal).ToArray();
    private static Dictionary<string, byte[]> Snapshot(string folder) => Directory.GetFiles(folder).ToDictionary(f => Path.GetFileName(f)!, File.ReadAllBytes);
    private static void SameFiles(Dictionary<string, byte[]> a, Dictionary<string, byte[]> b)
    {
        Assert.Equal(a.Keys.Order(), b.Keys.Order());
        foreach (var key in a.Keys) Assert.Equal(a[key], b[key]);
    }

    private static ImportedLot Imported(ImportLibrary library, string folder)
    {
        var report = library.ImportFolder(folder);
        return library.LoadAll().Lots.First(l => l.Id == report.LotIds[0]);
    }

    private static ImportLibrary Library(Room room) => new(room.Sub("kho"));

    [Fact]
    public void TheWarningLeadsToThePairedProposal()
    {
        using var room = new Room();
        var folder = room.Source("4.11.26am", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("AB123456-gt.pdf", Fake.Pdf()));
        var item = Assert.Single(BatchValidator.Validate(folder).Cases);
        Assert.True(item.HasFileNameIssue);
        Assert.Contains(new BatchIssue.NonCanonicalName(DocumentKind.GCN), item.Issues);
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], item.FileRenames(Serial.TryParse("AB 123456")!).Select(r => r.Proposed));
        var good = room.Source("chuan", ("AB 123456-GCN.pdf", Fake.Pdf()), ("AB 123456-GT.pdf", Fake.Pdf()));
        var clean = Assert.Single(BatchValidator.Validate(good).Cases);
        Assert.False(clean.HasFileNameIssue);
        Assert.Empty(clean.FileRenames(Serial.TryParse("AB 123456")!));
    }

    [Fact]
    public void RepeatImportAddsNothing()
    {
        using var room = new Room();
        var library = Library(room);
        var folder = room.Source("4.11.26", ("AB 123456-GCN.pdf", Fake.Pdf()));
        Assert.Equal(1, library.ImportFolder(folder).FilesAdded);
        var again = library.ImportFolder(folder);
        Assert.Equal(0, again.FilesAdded);
        Assert.Equal(1, again.Duplicates);
    }

    [Fact]
    public void SameNameDifferentContentKeepsBoth()
    {
        using var room = new Room();
        var library = Library(room);
        var folder = room.Source("lo", ("AB 123456-GT.pdf", Fake.Pdf(1, 0.1)));
        var lot = Imported(library, folder);
        File.WriteAllBytes(Path.Combine(folder, "AB 123456-GT.pdf"), Fake.Pdf(3, 0.9));
        var report = library.ImportFolder(folder);
        Assert.Equal(1, report.Renamed);
        Assert.Equal(["AB 123456-GT (bản 2).pdf", "AB 123456-GT.pdf"], Names(library.FilesFolder(lot.Id)));
    }

    [Fact]
    public void AZipIsALot()
    {
        using var room = new Room();
        var library = Library(room);
        var pick = room.Sub("chon");
        using (var zip = ZipFile.Open(Path.Combine(pick, "5.11.26.zip"), ZipArchiveMode.Create))
        {
            using (var stream = zip.CreateEntry("con/AB 123456-GCN.pdf").Open()) stream.Write(Fake.Pdf());
            using (var stream = zip.CreateEntry("__MACOSX/._rac.pdf").Open()) stream.Write([1]);
            using (var stream = zip.CreateEntry("../thoat.pdf").Open()) stream.Write(Fake.Pdf());
        }
        var report = library.ImportFolder(pick);
        var lot = Assert.Single(library.LoadAll().Lots);
        Assert.Equal("5.11.26", lot.Name);
        Assert.Equal(["AB 123456-GCN.pdf"], Names(library.FilesFolder(lot.Id)));
        Assert.Equal(2, report.SkippedFiles);
    }

    private static string Zip(string folder, string name, Action<ZipArchive> fill)
    {
        var path = Path.Combine(folder, name);
        using var zip = ZipFile.Open(path, ZipArchiveMode.Create);
        fill(zip);
        return path;
    }

    [Fact]
    public void TooManyZipEntriesAreRefused()
    {
        using var room = new Room();
        var path = Zip(room.Sub("chon"), "lon.zip", zip => { for (var n = 0; n <= ImportLibrary.MaxZipEntries; n++) zip.CreateEntry($"f{n}.txt"); });
        Assert.Throws<InvalidDataException>(() => ImportLibrary.ExtractPdfs(path, room.Sub("ra")));
        var library = Library(room);
        Assert.Equal(1, library.ImportFolder(Path.GetDirectoryName(path)!).SkippedZips);
    }

    /// <summary>Số ghi trong ZIP bị sửa: đọc thật mới biết. Sửa cả CRC trong thư mục trung tâm và phần đầu mục.</summary>
    [Fact]
    public void ADamagedEntryIsRefused()
    {
        using var room = new Room();
        var pick = room.Sub("chon");
        var path = Zip(pick, "hong.zip", zip =>
        {
            using var stream = zip.CreateEntry("AB 123456-GCN.pdf", CompressionLevel.NoCompression).Open();
            stream.Write(Fake.Pdf());
        });
        var bytes = File.ReadAllBytes(path);
        bytes[60] ^= 0xff;
        File.WriteAllBytes(path, bytes);
        Assert.Throws<InvalidDataException>(() => ImportLibrary.ExtractPdfs(path, room.Sub("ra")));
        var library = Library(room);
        Assert.Equal(1, library.ImportFolder(pick).SkippedZips);
        Assert.Empty(library.LoadAll().Lots);
    }

    [Fact]
    public void LinkedFoldersAndZipsAreNotFollowed()
    {
        using var room = new Room();
        var pick = room.Sub("chon");
        var elsewhere = room.Source("noi-khac", ("AB 123456-GCN.pdf", Fake.Pdf()));
        Directory.CreateSymbolicLink(Path.Combine(pick, "lien-ket"), elsewhere);
        var zip = Zip(room.Sub("zip"), "x.zip", z => { using var stream = z.CreateEntry("AB 111111-GCN.pdf").Open(); stream.Write(Fake.Pdf()); });
        File.CreateSymbolicLink(Path.Combine(pick, "x.zip"), zip);
        var library = Library(room);
        var report = library.ImportFolder(pick);
        Assert.Equal(0, report.FilesAdded);
        Assert.Empty(library.LoadAll().Lots);
    }

    [Fact]
    public void ALotIsRenamedInPlaceKeepingBytesAndOriginalNames()
    {
        using var room = new Room();
        var library = Library(room);
        var (gcn, gt) = (Fake.Pdf(2, 0.1), Fake.Pdf(4, 0.9));
        var folder = room.Source("4.11.26", ("ab 123456 - gcn.pdf", gcn), ("ab 123456 - gt.pdf", gt), ("CD 100001-GT.pdf", Fake.Pdf(2, 0.5)));
        var lot = Imported(library, folder);
        var files = library.FilesFolder(lot.Id);
        var saved = library.RenameFiles(lot.Id, Pair);
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf", "CD 100001-GT.pdf"], Names(files));
        Assert.Equal(gcn, File.ReadAllBytes(Path.Combine(files, "AB 123456-GCN.pdf")));
        Assert.Equal(gt, File.ReadAllBytes(Path.Combine(files, "AB 123456-GT.pdf")));
        Assert.Contains(saved.Files, f => f.OriginalName == "ab 123456 - gcn.pdf" && f.Name == "AB 123456-GCN.pdf");
        var healed = BatchValidator.Validate(files).Cases.First(c => c.Key == "AB123456");
        Assert.False(healed.HasFileNameIssue);
        Assert.NotNull(healed.Gcn);
        Assert.NotNull(healed.Gt);
        // Nhập lại nguồn tên cũ không làm mất tên đã sửa.
        Assert.Equal(0, library.ImportFolder(folder).FilesAdded);
        Assert.Contains("ab 123456 - gcn.pdf", Names(folder));
    }

    [Fact]
    public void ACaseOnlyRenameWorks()
    {
        using var room = new Room();
        var library = Library(room);
        var data = Fake.Pdf();
        var lot = Imported(library, room.Source("lo", ("AB 123456-gcn.pdf", data)));
        library.RenameFiles(lot.Id, [new(DocumentKind.GCN, "AB 123456-gcn.pdf", "AB 123456-GCN.pdf")]);
        Assert.Equal(["AB 123456-GCN.pdf"], Names(library.FilesFolder(lot.Id)));
        Assert.Equal(data, File.ReadAllBytes(Path.Combine(library.FilesFolder(lot.Id), "AB 123456-GCN.pdf")));
    }

    [Fact]
    public void ACollisionChangesNothing()
    {
        using var room = new Room();
        var library = Library(room);
        var lot = Imported(library, room.Source("lo", ("ab 123456 - gcn.pdf", Fake.Pdf(2, 0.1)), ("AB 123456-GCN.pdf", Fake.Pdf(2, 0.9))));
        var files = library.FilesFolder(lot.Id);
        var before = Snapshot(files);
        var error = Assert.Throws<SmartDocException>(() => library.RenameFiles(lot.Id, [new(DocumentKind.GCN, "ab 123456 - gcn.pdf", "AB 123456-GCN.pdf")]));
        Assert.True(error.Is(nameof(SmartDocException.RenameConflict)));
        foreach (var bad in new[] { "../thoat.pdf", ".an.pdf", "khong-phai.txt" })
            Assert.Throws<SmartDocException>(() => library.RenameFiles(lot.Id, [new(DocumentKind.GCN, "ab 123456 - gcn.pdf", bad)]));
        SameFiles(before, Snapshot(files));
    }

    [Fact]
    public void AFailureBeforeTheManifestRollsBack()
    {
        using var room = new Room();
        var library = Library(room);
        var lot = Imported(library, room.Source("lo", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4))));
        var files = library.FilesFolder(lot.Id);
        var before = Snapshot(files);
        library.Fault = point => { if (point == "renameBeforeManifest") throw new IOException("giả"); };
        Assert.Throws<IOException>(() => library.RenameFiles(lot.Id, Pair));
        SameFiles(before, Snapshot(files));
        library.Fault = null;
        library.RenameFiles(lot.Id, Pair);
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], Names(files));
    }

    [Fact]
    public void InterruptedStatesRecoverOnLoad()
    {
        using var room = new Room();
        var path = room.Sub("kho");
        var library = new ImportLibrary(path);
        var (gcn, gt) = (Fake.Pdf(2, 0.1), Fake.Pdf(4, 0.9));
        var lot = Imported(library, room.Source("lo", ("ab 123456 - gcn.pdf", gcn), ("AB 123456-gt.pdf", gt)));
        var files = library.FilesFolder(lot.Id);
        // Có tên mới, chưa ghi manifest.
        AtomicFile.AddName(Path.Combine(files, "ab 123456 - gcn.pdf"), Path.Combine(files, "AB 123456-GCN.pdf"));
        var loaded = new ImportLibrary(path).LoadAll().Lots[0];
        Assert.Contains(loaded.Files, f => f.Name == "ab 123456 - gcn.pdf");
        Assert.DoesNotContain("AB 123456-GCN.pdf", Names(files));
        // Đổi chữ hoa thường xong, chưa ghi manifest: file không được bị coi là lạ rồi xóa mất.
        File.Move(Path.Combine(files, "AB 123456-gt.pdf"), Path.Combine(files, "AB 123456-GT.pdf"));
        loaded = new ImportLibrary(path).LoadAll().Lots[0];
        Assert.Equal(2, loaded.Files.Count);
        Assert.Equal(gt, File.ReadAllBytes(Path.Combine(files, "AB 123456-GT.pdf")));
        // Manifest đã ghi, chưa bỏ tên cũ.
        var fresh = new ImportLibrary(path) { Fault = point => { if (point == "renameAfterManifest") throw new IOException("giả"); } };
        Assert.Throws<IOException>(() => fresh.RenameFiles(lot.Id, [new(DocumentKind.GCN, "ab 123456 - gcn.pdf", "AB 123456-GCN.pdf")]));
        loaded = new ImportLibrary(path).LoadAll().Lots[0];
        Assert.Contains(loaded.Files, f => f.Name == "AB 123456-GCN.pdf");
        Assert.DoesNotContain("ab 123456 - gcn.pdf", Names(files));
        Assert.Equal(gcn, File.ReadAllBytes(Path.Combine(files, "AB 123456-GCN.pdf")));
    }

    [Fact]
    public void AnOpenedFolderIsCopiedAndNeverTouched()
    {
        using var room = new Room();
        var library = Library(room);
        var folder = room.Source("4.11.26am", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4)), ("ghi-chu.txt", [1, 2]));
        var before = Snapshot(folder);
        var lot = library.SaveOpenedLot(folder, "4.11.26am", Pair);
        SameFiles(before, Snapshot(folder));
        Assert.Equal("4.11.26am", lot.Name);
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], Names(library.FilesFolder(lot.Id)));
        var second = library.SaveOpenedLot(folder, "4.11.26am", Pair);
        Assert.Equal(lot.Id, second.Id);
        Assert.Equal(0, library.ImportFolder(folder).FilesAdded);
        Assert.Single(library.LoadAll().Lots);
    }

    [Theory]
    [InlineData("30.10.26")]
    [InlineData("29.10.26am")]
    public void SavingKeepsItsOwnLotName(string other)
    {
        using var room = new Room();
        var library = Library(room);
        var (gcn, gt) = (Fake.Pdf(2, 0.1), Fake.Pdf(4, 0.9));
        var first = Imported(library, room.Source(other, ("ab 123456 - gcn.pdf", gcn), ("ab 123456 - gt.pdf", gt)));
        var opened = room.Source("29.10.26", ("ab 123456 - gcn.pdf", gcn), ("ab 123456 - gt.pdf", gt));
        var saved = library.SaveOpenedLot(opened, "29.10.26", Pair);
        Assert.Equal("29.10.26", saved.Name);
        Assert.NotEqual(first.Id, saved.Id);
        Assert.Equal(["ab 123456 - gcn.pdf", "ab 123456 - gt.pdf"], Names(library.FilesFolder(first.Id)));
        Assert.Equal(2, library.LoadAll().Lots.Count);
    }

    [Fact]
    public void AnUnreadableNeighbourStopsTheSave()
    {
        using var room = new Room();
        var library = Library(room);
        var folder = room.Source("29.10.26", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4)), ("CD 100001-GT.pdf", Fake.Ascii("không phải PDF")));
        var error = Assert.Throws<SmartDocException>(() => library.SaveOpenedLot(folder, "29.10.26", Pair));
        Assert.True(error.Is(nameof(SmartDocException.RepairSourceIncomplete)));
        Assert.Empty(library.LoadAll().Lots);
    }

    [Fact]
    public void ARefusedSaveLeavesTheExistingLotExactlyAsItWas()
    {
        using var room = new Room();
        var library = Library(room);
        var lot = Imported(library, room.Source("29.10.26", ("AB 123456-GCN.pdf", Fake.Pdf(2, 0.3)), ("AB 123456-GT.pdf", Fake.Pdf(4, 0.4))));
        var files = library.FilesFolder(lot.Id);
        var before = Snapshot(files);
        var opened = room.Sub("mo", "29.10.26");
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gcn.pdf"), Fake.Pdf(2, 0.1));
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gt.pdf"), Fake.Pdf(4, 0.9));
        var error = Assert.Throws<SmartDocException>(() => library.SaveOpenedLot(opened, "29.10.26", Pair));
        Assert.True(error.Is(nameof(SmartDocException.RenameConflict)));
        SameFiles(before, Snapshot(files));
    }

    [Fact]
    public void TheSameContentAtTheRightNameIsAlreadyRepaired()
    {
        using var room = new Room();
        var library = Library(room);
        var (gcn, gt) = (Fake.Pdf(2, 0.3), Fake.Pdf(4, 0.4));
        var lot = Imported(library, room.Source("29.10.26", ("AB 123456-GCN.pdf", gcn), ("AB 123456-GT.pdf", gt)));
        var opened = room.Sub("mo", "29.10.26");
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gcn.pdf"), gcn);
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gt.pdf"), gt);
        var saved = library.SaveOpenedLot(opened, "29.10.26", Pair);
        Assert.Equal(lot.Id, saved.Id);
        Assert.Equal(2, saved.Files.Count);
    }

    [Fact]
    public void AFailedRenameLeavesNoNewLot()
    {
        using var room = new Room();
        var library = Library(room);
        var opened = room.Source("29.10.26", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4)));
        library.Fault = point => { if (point == "renameBeforeManifest") throw new IOException("giả"); };
        Assert.Throws<IOException>(() => library.SaveOpenedLot(opened, "29.10.26", Pair));
        library.Fault = null;
        Assert.Empty(library.LoadAll().Lots);
        Assert.Equal(2, library.SaveOpenedLot(opened, "29.10.26", Pair).Files.Count);
    }

    [Fact]
    public void AFailedRenameRemovesOnlyThisOperationsAdditions()
    {
        using var room = new Room();
        var library = Library(room);
        var (gcn, gt) = (Fake.Pdf(2, 0.1), Fake.Pdf(4, 0.9));
        var earlier = Imported(library, room.Source("29.10.26", ("CD 100001-GT.pdf", Fake.Pdf(2, 0.5)), ("ab 123456 - gcn.pdf", gcn)));
        var files = library.FilesFolder(earlier.Id);
        var before = Snapshot(files);
        var opened = room.Sub("mo", "29.10.26");
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gcn.pdf"), gcn);
        File.WriteAllBytes(Path.Combine(opened, "ab 123456 - gt.pdf"), gt);
        library.Fault = point => { if (point == "renameBeforeManifest") throw new IOException("giả"); };
        Assert.Throws<IOException>(() => library.SaveOpenedLot(opened, "29.10.26", Pair));
        library.Fault = null;
        SameFiles(before, Snapshot(files));
        Assert.Equal(2, library.LoadAll().Lots[0].Files.Count);
    }

    [Fact]
    public void ACommittedRenameIsKept()
    {
        using var room = new Room();
        var library = Library(room);
        var opened = room.Source("29.10.26", ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4)));
        library.Fault = point => { if (point == "renameAfterManifest") throw new IOException("giả"); };
        Assert.Throws<IOException>(() => library.SaveOpenedLot(opened, "29.10.26", Pair));
        library.Fault = null;
        var lot = library.LoadAll().Lots[0];
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], Names(library.FilesFolder(lot.Id)));
    }

    [Theory]
    [InlineData("4.11.26")]
    [InlineData("04.11.26")]
    public void ReimportingTheExportedZipAddsNothing(string lotName)
    {
        using var room = new Room();
        var library = Library(room);
        var folder = room.Source(lotName, ("ab 123456 - gcn.pdf", Fake.Pdf()), ("ab 123456 - gt.pdf", Fake.Pdf(4)));
        var lot = Imported(library, folder);
        var saved = library.RenameFiles(lot.Id, Pair);
        var files = library.FilesFolder(lot.Id);
        var store = new BatchStore(room.Sub("store"));
        var result = BatchExporter.ExportDay("04.11.26", [], [new ExportArchive("1", saved.Files.Select(f => Path.Combine(files, f.Name)).ToList())], store, room.Sub("xuat"));
        var pick = room.Sub("chon");
        File.Copy(result.Zip, Path.Combine(pick, "04.11.26.zip"));
        var report = library.ImportFolder(pick);
        Assert.Equal(0, report.FilesAdded);
        Assert.Equal(2, report.Duplicates);
        Assert.Single(library.LoadAll().Lots);
        Assert.Equal(["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], Names(files));
    }
}
