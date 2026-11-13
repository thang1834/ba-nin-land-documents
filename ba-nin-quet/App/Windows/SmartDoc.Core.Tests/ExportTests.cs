using System.IO.Compression;
using PdfSharp.Pdf.IO;
using Xunit;

namespace SmartDoc.Core.Tests;

public class ComposeTests
{
    [Fact]
    public void PagesAreA4KeepingOrientation()
    {
        using var room = new Room();
        var (tall, wide) = (Path.Combine(room.Root, "doc.pdf"), Path.Combine(room.Root, "ngang.pdf"));
        File.WriteAllBytes(tall, Fake.Pdf(1, 0.3, 300, 400));
        File.WriteAllBytes(wide, Fake.Pdf(1, 0.3, 400, 300));
        var output = Path.Combine(room.Root, "ra.pdf");
        PdfTools.Compose([new PdfSource.Pdf(tall, 0), new PdfSource.Pdf(wide, 0), new PdfSource.Pdf(wide, 90)], output);
        using var document = PdfReader.Open(output, PdfDocumentOpenMode.Import);
        Assert.Equal(3, document.PageCount);
        Assert.True(document.Pages[0].Height.Point > document.Pages[0].Width.Point);
        Assert.True(document.Pages[1].Width.Point > document.Pages[1].Height.Point);
        Assert.True(document.Pages[2].Height.Point > document.Pages[2].Width.Point, "Xoay 90° thì khổ đổi theo");
    }

    [Fact]
    public void AnUnreadablePageIsNamedAndKeepsThePreviousFile()
    {
        using var room = new Room();
        var good = Path.Combine(room.Root, "tot.pdf");
        var bad = Path.Combine(room.Root, "hong.pdf");
        File.WriteAllBytes(good, Fake.Pdf(1));
        File.WriteAllBytes(bad, Fake.Ascii("hỏng"));
        var output = Path.Combine(room.Root, "ra.pdf");
        File.WriteAllBytes(output, [9, 9]);
        var error = Assert.Throws<SmartDocException>(() => PdfTools.Compose([new PdfSource.Pdf(good, 0), new PdfSource.Pdf(bad, 0)], output, n => SmartDocException.UnreadableExportPage("x.pdf", n)));
        Assert.Equal(2, error.Number);
        Assert.Equal([9, 9], File.ReadAllBytes(output));
        Assert.Equal(3, Directory.GetFiles(room.Root).Length);
    }

    [Fact]
    public void AnOutputFailureIsNotBlamedOnAPageAndLeavesNoTemp()
    {
        using var room = new Room();
        var good = Path.Combine(room.Root, "tot.pdf");
        File.WriteAllBytes(good, Fake.Pdf(1));
        var target = room.Sub("la-thu-muc.pdf");
        File.WriteAllBytes(Path.Combine(target, "trong.txt"), [1]);
        var called = false;
        var error = Assert.Throws<SmartDocException>(() => PdfTools.Compose([new PdfSource.Pdf(good, 0)], target, _ => { called = true; return new IOException(); }));
        Assert.True(error.Is(nameof(SmartDocException.OutputNotWritten)));
        Assert.False(called);
        Assert.True(File.Exists(Path.Combine(target, "trong.txt")));
        Assert.Single(Directory.GetFiles(room.Root));
    }

    [Fact]
    public void AJpegWithoutItsEndIsAnUnreadablePage()
    {
        using var room = new Room();
        var jpeg = Path.Combine(room.Root, "a.jpg");
        var whole = Fake.JpegSkeleton(1, 2, 3);
        File.WriteAllBytes(jpeg, whole[..^4]);
        Assert.Throws<SmartDocException>(() => PdfTools.Compose([new PdfSource.Jpeg(jpeg, 0)], Path.Combine(room.Root, "ra.pdf")));
    }
}

public class DayExportTests
{
    private sealed class Lots(Room room)
    {
        public BatchStore Store { get; } = new(room.Sub("store"));

        public Batch Add(string name, params (string Serial, double Shade)[] records)
        {
            var batch = Store.Create(name);
            foreach (var (serial, shade) in records)
            {
                var page = new PagePayload(Fake.Pdf(1, shade), "pdf", 595, 842);
                var id = Store.Commit([page, page], new ScanTarget.NewCase(batch.Id)).CaseId;
                Store.Commit([page, page], new ScanTarget.Gt(batch.Id, id));
                batch = Store.SetSerial(batch.Id, id, Serial.TryParse(serial), SerialStatus.Confirmed);
            }
            return Store.Get(batch.Id);
        }
    }

    private static string[] Names(string folder) => Directory.GetFileSystemEntries(folder).Select(f => Path.GetFileName(f)!).Order(StringComparer.Ordinal).ToArray();

    private static string[] ZipNames(string zip)
    {
        using var archive = ZipFile.OpenRead(zip);
        foreach (var entry in archive.Entries)
        {
            using var stream = entry.Open();
            stream.CopyTo(Stream.Null);
        }
        return archive.Entries.Select(e => e.FullName).Order(StringComparer.Ordinal).ToArray();
    }

    private static List<string> Archive(Room room, string folder, params (string, byte[])[] files)
    {
        var path = room.Sub(folder);
        return files.Select(item =>
        {
            var file = Path.Combine(path, item.Item1);
            File.WriteAllBytes(file, item.Item2);
            return file;
        }).ToList();
    }

    [Fact]
    public void OneFolderAndOneZipForEveryKindOfSource()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var (am, pm, empty) = (lots.Add("5.11.26am", ("AB 100001", 0.1)), lots.Add("5.11.26pm", ("AB 100002", 0.9)), lots.Add("5.11.26-2"));
        var imported = Archive(room, "kho", ("CD 200001-GT.pdf", Fake.Pdf(2, 0.3)), ("tu do.pdf", Fake.Pdf(1, 0.4)));
        var opened = Archive(room, "mo", ("EF 300001-GCN.pdf", Fake.Pdf(2, 0.5)));
        var output = room.Sub("xuat");
        var result = BatchExporter.ExportDay("05.11.26", [pm, empty, am], [new("2", opened), new("1", imported)], lots.Store, output);
        string[] expected = ["AB 100001-GCN.pdf", "AB 100001-GT.pdf", "AB 100002-GCN.pdf", "AB 100002-GT.pdf", "CD 200001-GT.pdf", "EF 300001-GCN.pdf", "tu do.pdf"];
        Assert.Equal(expected, Names(result.Folder));
        Assert.Equal(7, result.FileCount);
        Assert.Equal(expected, ZipNames(result.Zip));
        Assert.Equal(["05.11.26", "05.11.26.zip"], Names(output));
        Assert.Equal(File.ReadAllBytes(imported[1]), File.ReadAllBytes(Path.Combine(result.Folder, "tu do.pdf")));
    }

    [Fact]
    public void SameNameGetsADeterministicSuffixAndIdenticalBytesCollapse()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var (am, pm) = (lots.Add("5.11.26am", ("AB 100001", 0.1)), lots.Add("5.11.26pm", ("AB 100001", 0.9)));
        var same = Fake.Pdf(2, 0.3);
        var a = Archive(room, "a", ("CD 200001-GT.pdf", same), ("x.pdf", Fake.Pdf(1, 0.2)));
        var b = Archive(room, "b", ("CD 200001-GT.pdf", same), ("X.pdf", Fake.Pdf(1, 0.7)));
        var first = BatchExporter.ExportDay("05.11.26", [pm, am], [new("2b", b), new("1a", a)], lots.Store, room.Sub("lan1"));
        var second = BatchExporter.ExportDay("05.11.26", [am, pm], [new("1a", a), new("2b", b)], lots.Store, room.Sub("lan2"));
        Assert.Equal(Names(first.Folder), Names(second.Folder));
        Assert.Contains("AB 100001-GT (bản 2).pdf", Names(first.Folder));
        Assert.Single(Names(first.Folder), n => n.StartsWith("CD 200001"));
        Assert.Equal(2, Names(first.Folder).Count(n => n.StartsWith("x", StringComparison.OrdinalIgnoreCase)));
    }

    [Fact]
    public void ArchiveOnlyAndEmptyDays()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var empty = lots.Add("5.11.26");
        var result = BatchExporter.ExportDay("05.11.26", [empty], [new("1", Archive(room, "kho", ("CD 200001-GT.pdf", Fake.Pdf())))], lots.Store, room.Sub("xuat"));
        Assert.Equal(["CD 200001-GT.pdf"], Names(result.Folder));
        var error = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("06.11.26", [empty], [new("1", [])], lots.Store, room.Sub("xuat2")));
        Assert.True(error.Is(nameof(SmartDocException.EmptyBatch)));
    }

    [Fact]
    public void ABlockedLotStopsTheWholeDayBeforeAnyFile()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var good = lots.Add("5.11.26am", ("AB 100001", 0.1));
        var blocked = lots.Add("5.11.26pm", ("AB 100002", 0.9));
        blocked = lots.Store.SetSerial(blocked.Id, blocked.Cases[0].Id, null, SerialStatus.Missing);
        var output = room.Sub("xuat");
        var error = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("05.11.26", [good, blocked], [], lots.Store, output));
        Assert.True(error.Is(nameof(SmartDocException.ExportBlocked)));
        Assert.Empty(Names(output));
    }

    [Fact]
    public void FailuresKeepThePreviousExportAndARetryWorks()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var am = lots.Add("5.11.26am", ("AB 100001", 0.1));
        var files = Archive(room, "kho", ("CD 200001-GT.pdf", Fake.Pdf()));
        var output = room.Sub("xuat");
        var first = BatchExporter.ExportDay("05.11.26", [am], [new("1", files)], lots.Store, output);
        var (zip, list) = (File.ReadAllBytes(first.Zip), Names(first.Folder));
        var exists = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("05.11.26", [am], [new("1", files)], lots.Store, output));
        Assert.True(exists.Is(nameof(SmartDocException.DestinationExists)));
        Assert.Throws<IOException>(() => BatchExporter.ExportDay("05.11.26", [am], [new("1", files)], lots.Store, output, ExportConflict.Replace, () => throw new IOException("giả")));
        Assert.Equal(zip, File.ReadAllBytes(first.Zip));
        Assert.Equal(list, Names(first.Folder));
        var gone = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("05.11.26", [am], [new("1", [.. files, Path.Combine(Path.GetDirectoryName(files[0])!, "mat.pdf")])], lots.Store, output, ExportConflict.Replace));
        Assert.True(gone.Is(nameof(SmartDocException.ExportSourceUnreadable)));
        Assert.Equal(zip, File.ReadAllBytes(first.Zip));
        Assert.Equal(["05.11.26", "05.11.26.zip"], Names(output));
        var replaced = BatchExporter.ExportDay("05.11.26", [am], [new("1", files)], lots.Store, output, ExportConflict.Replace);
        Assert.Equal(list, Names(replaced.Folder));
    }

    /// <summary>Thư mục cũ có thể chứa ghi chú của người dùng: thay bản xuất không được xóa mất.</summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void ReplacingNeverDestroysThePreviousOutput(bool recycleWorks)
    {
        using var room = new Room();
        var lots = new Lots(room);
        var files = Archive(room, "kho", ("CD 200001-GT.pdf", Fake.Pdf()));
        var output = room.Sub("xuat");
        var first = BatchExporter.ExportDay("05.11.26", [], [new("1", files)], lots.Store, output);
        File.WriteAllBytes(Path.Combine(first.Folder, "ghi-chu.txt"), [7]);
        var recycled = new List<string>();
        BatchExporter.Recycle = recycleWorks ? path =>
        {
            var bin = Path.Combine(room.Sub("rac"), Path.GetFileName(path));
            if (Directory.Exists(path)) Directory.Move(path, bin); else File.Move(path, bin);
            recycled.Add(path);
            return true;
        } : null;
        try
        {
            var result = BatchExporter.ExportDay("05.11.26", [], [new("1", files)], lots.Store, output, ExportConflict.Replace);
            Assert.False(File.Exists(Path.Combine(result.Folder, "ghi-chu.txt")));
            var note = recycleWorks ? Path.Combine(room.Root, "rac", "05.11.26", "ghi-chu.txt") : Path.Combine(result.KeptBackup!, "05.11.26", "ghi-chu.txt");
            Assert.True(File.Exists(note), "Ghi chú vẫn lấy lại được");
            Assert.Equal(recycleWorks, result.KeptBackup is null);
            if (recycleWorks) Assert.Equal(2, recycled.Count);
        }
        finally { BatchExporter.Recycle = null; }
    }

    [Theory]
    [InlineData("chu")]
    [InlineData("rong")]
    [InlineData("thu-muc")]
    public void AnArchivedFileThatIsNoLongerAPdfStopsTheDay(string kind)
    {
        using var room = new Room();
        var lots = new Lots(room);
        var good = Fake.Pdf();
        var files = Archive(room, "kho", ("CD 200001-GT.pdf", good));
        var output = room.Sub("xuat");
        var first = BatchExporter.ExportDay("05.11.26", [], [new("1", files)], lots.Store, output);
        var zip = File.ReadAllBytes(first.Zip);
        File.Delete(files[0]);
        if (kind == "chu") File.WriteAllBytes(files[0], Fake.Ascii("chỉ là chữ"));
        else if (kind == "rong") File.WriteAllBytes(files[0], []);
        else Directory.CreateDirectory(files[0]);
        var error = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("05.11.26", [], [new("1", files)], lots.Store, output, ExportConflict.Replace));
        Assert.True(error.Is(nameof(SmartDocException.ExportSourceUnreadable)));
        Assert.Equal(zip, File.ReadAllBytes(first.Zip));
        Assert.Equal(["05.11.26", "05.11.26.zip"], Names(output));
    }

    [Fact]
    public void AnOpenedSourceNeverSharesTheOutputPlace()
    {
        using var room = new Room();
        var lots = new Lots(room);
        void Refused(string source, string destination)
        {
            Directory.CreateDirectory(source);
            var file = Path.Combine(source, "EF 300001-GCN.pdf");
            File.WriteAllBytes(file, Fake.Pdf());
            File.WriteAllBytes(Path.Combine(source, "ghi-chu.txt"), [1]);
            var before = Names(source);
            foreach (var conflict in new[] { ExportConflict.Refuse, ExportConflict.Replace })
            {
                var error = Assert.Throws<SmartDocException>(() => BatchExporter.ExportDay("5.11.26", [], [new("2", [file])], lots.Store, destination, conflict));
                Assert.True(error.Is(nameof(SmartDocException.ExportOverlapsSource)));
            }
            Assert.Equal(before, Names(source));
        }
        var same = Path.Combine(room.Root, "mo");
        Refused(same, same);
        Refused(Path.Combine(room.Root, "xuat", "5.11.26"), Path.Combine(room.Root, "xuat"));
        Refused(Path.Combine(room.Root, "xuat2", "5.11.26", "con"), Path.Combine(room.Root, "xuat2"));
        var outer = Path.Combine(room.Root, "ngoai");
        Refused(outer, Path.Combine(outer, "a", "b"));
        Assert.False(Directory.Exists(Path.Combine(outer, "a")), "Không tạo thư mục trong nguồn");
        var beside = Path.Combine(room.Root, "xuat3", "5.11.26am");
        Directory.CreateDirectory(beside);
        var file = Path.Combine(beside, "EF 300001-GCN.pdf");
        File.WriteAllBytes(file, Fake.Pdf());
        var result = BatchExporter.ExportDay("5.11.26", [], [new("2", [file])], lots.Store, Path.Combine(room.Root, "xuat3"));
        Assert.Equal(["EF 300001-GCN.pdf"], Names(result.Folder));
    }

    [Fact]
    public void TheDayUsesTheLotsAsTheyWereWhenExportStarted()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var snapshot = lots.Add("5.11.26am", ("AB 100001", 0.1));
        var page = new PagePayload(Fake.Pdf(1), "pdf", 595, 842);
        var id = lots.Store.Commit([page], new ScanTarget.NewCase(snapshot.Id)).CaseId;
        lots.Store.SetSerial(snapshot.Id, id, Serial.TryParse("AB 100009"), SerialStatus.Confirmed);
        var result = BatchExporter.ExportDay("05.11.26", [snapshot], [], lots.Store, room.Sub("xuat"));
        Assert.Equal(["AB 100001-GCN.pdf", "AB 100001-GT.pdf"], Names(result.Folder));
    }

    [Fact]
    public void AnUnreadablePageNamesItsLot()
    {
        using var room = new Room();
        var lots = new Lots(room);
        var (am, pm) = (lots.Add("5.11.26am", ("AB 100001", 0.1)), lots.Add("5.11.26pm", ("AB 100002", 0.9)));
        File.WriteAllBytes(lots.Store.PagePath(pm.Id, pm.Cases[0].GtPages[1]), Fake.Ascii("hỏng"));
        var output = room.Sub("xuat");
        var error = Assert.Throws<UnreadableDayPage>(() => BatchExporter.ExportDay("05.11.26", [am, pm], [], lots.Store, output));
        Assert.Equal(pm.Id, error.BatchId);
        Assert.Equal("AB 100002-GT.pdf", error.File);
        Assert.Equal(2, error.Number);
        Assert.Empty(Names(output));
    }
}
