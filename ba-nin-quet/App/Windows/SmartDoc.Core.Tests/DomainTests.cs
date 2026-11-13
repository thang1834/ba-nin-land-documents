using Xunit;

namespace SmartDoc.Core.Tests;

public class NamingTests
{
    [Theory]
    [InlineData("ab123456", "AB 123456")]
    [InlineData("AB 123456", "AB 123456")]
    [InlineData("AB-123456", "AB 123456")]
    [InlineData(" đb 12345678 ", "ĐB 12345678")]
    public void SerialsAreNormalised(string raw, string shown) => Assert.Equal(shown, Serial.TryParse(raw)?.ToString());

    [Theory]
    [InlineData("A 12345")]
    [InlineData("ABC 123456")]
    [InlineData("AB 123456789")]
    [InlineData("")]
    public void BadSerialsAreRefused(string raw) => Assert.Null(Serial.TryParse(raw));

    [Fact]
    public void FileNamesFollowTheStandard()
    {
        Assert.Equal("AB 123456-GCN.pdf", Naming.FileName(Serial.TryParse("ab123456")!, DocumentKind.GCN));
        Assert.True(Naming.Parse("AB 123456-GT.pdf")!.IsCanonical);
        var old = Naming.Parse("ab 123456 - gcn.PDF")!;
        Assert.False(old.IsCanonical);
        Assert.Equal(DocumentKind.GCN, old.Kind);
        Assert.Equal("AB123456", old.Serial!.Compact);
        Assert.Null(Naming.Parse("ghi chu.pdf"));
        Assert.Null(Naming.Parse("AB 123456-GT.txt"));
        var invalid = Naming.Parse("XY 12-GCN.pdf")!;
        Assert.Null(invalid.Serial);
        Assert.Equal("XY12", invalid.RawKey);
    }

    [Fact]
    public void NewLotsUseAPaddedDate()
    {
        Assert.Equal("04.11.26", Naming.BatchName(new DateOnly(2026, 11, 4)));
        Assert.Equal("31.12.26", Naming.BatchName(new DateOnly(2026, 12, 31)));
    }

    [Theory]
    [InlineData("4.11.26")]
    [InlineData("04.11.26")]
    [InlineData("4.11.26am")]
    [InlineData("4.11.26PM")]
    [InlineData("04.11.2026")]
    [InlineData("4.11.26-2")]
    [InlineData("04.11.26Am-3")]
    public void LegacyNamesKeepTheirDate(string name)
    {
        Assert.Equal(new DateOnly(2026, 11, 4), Naming.BatchDate(name));
        Assert.Equal("04.11.26", Naming.Label(name));
    }

    [Theory]
    [InlineData("31.2.26am")]
    [InlineData("6.13.26")]
    [InlineData("6.11.26pm-copy")]
    [InlineData("Tài liệu khác")]
    [InlineData("04.11.0000")]
    [InlineData("00.11.26")]
    public void OtherNamesHaveNoDate(string name)
    {
        Assert.Null(Naming.BatchDate(name));
        Assert.Equal(name, Naming.Label(name));
    }

    [Fact]
    public void SessionsAreStillRead()
    {
        Assert.Equal(BatchSession.Pm, Naming.SessionOf("5.11.26PM"));
        Assert.Null(Naming.SessionOf("5.11.26"));
    }

    [Theory]
    [InlineData("a/b:c", "a-b-c")]
    [InlineData("  ...an  ", "an")]
    [InlineData("xong.", "xong")]
    [InlineData("CON", "lo-CON")]
    [InlineData("aux", "lo-aux")]
    [InlineData("com1.txt", "lo-com1.txt")]
    [InlineData("CON.pdf", "lo-CON.pdf")]
    [InlineData("LPT1.test", "lo-LPT1.test")]
    [InlineData("LPT1 .test", "lo-LPT1 .test")]
    [InlineData("CONSOLE", "CONSOLE")]
    [InlineData("", "lo-chua-dat-ten")]
    [InlineData("a*b?c\"d<e>f|g\\h", "a-b-c-d-e-f-g-h")]
    public void LotNamesAreSafeOnWindows(string raw, string safe) => Assert.Equal(safe, Naming.SanitizedBatchName(raw));

    /// <summary>Phần trước dấu chấm đầu tiên là thứ Windows xét, nên chính phần đó không còn là tên thiết bị.</summary>
    [Theory]
    [InlineData("CON.pdf")]
    [InlineData("aux")]
    [InlineData("LPT1.test")]
    [InlineData("Nul.")]
    public void SanitizedStemIsNeverAReservedDevice(string raw)
    {
        var stem = Naming.SanitizedBatchName(raw).Split('.')[0].TrimEnd(' ').ToUpperInvariant();
        Assert.DoesNotContain(stem, new[] { "CON", "PRN", "AUX", "NUL", "COM1", "LPT1" });
    }
}

public class DayGroupTests
{
    private static DaySource Lot(string name, int count = 1) => new(new SidebarItem.Working(Guid.NewGuid()), name, count);

    [Fact]
    public void AllLegacySessionsFallOnOneDay()
    {
        var names = new[] { "5.11.26am", "5.11.26PM", "05.11.2026Am", "5.11.26", "5.11.26pm-2", "05.11.26AM-3" };
        var groups = DayGroup.Group([.. names.Select(n => Lot(n)), Lot("Kho riêng", 2), Lot("am", 0)]);
        Assert.Equal(3, groups.Count);
        Assert.Equal("05.11.26", groups[0].Title);
        Assert.Equal(names.Length, groups[0].Sources.Count);
        Assert.All(groups.Skip(1), g => { Assert.False(g.IsDated); Assert.Single(g.Sources); });
    }

    [Fact]
    public void NewestDayFirstThenCustomLots()
    {
        var groups = DayGroup.Group([Lot("Kho"), Lot("3.11.26"), Lot("5.11.26"), Lot("4.11.26")]);
        Assert.Equal(["05.11.26", "04.11.26", "03.11.26", "Kho"], groups.Select(g => g.Title));
    }

    [Fact]
    public void WorkingLotsComeBeforeArchives()
    {
        var archive = new DaySource(new SidebarItem.Imported(Guid.NewGuid()), "5.11.26pm", 2);
        var group = Assert.Single(DayGroup.Group([archive, Lot("5.11.26am")]));
        Assert.True(group.Sources[0].IsWorking);
    }
}

public class SearchTests
{
    private static readonly SidebarItem Lot = new SidebarItem.Imported(Guid.NewGuid());
    private static List<DocumentSearchResult> Find(string text, params SearchEntry[] entries)
    {
        var days = DayGroup.Group([new DaySource(Lot, "Kho cu", entries.Length)]);
        return DocumentSearch.Find(text, days, _ => entries);
    }

    [Fact]
    public void FoldingIgnoresCaseMarksAndSeparators()
    {
        Assert.Equal("ab123456gcnpdf", DocumentSearchQuery.Key("AB 123456-GCN.pdf"));
        Assert.Equal("bandothuadat", DocumentSearchQuery.Key("Bản đồ thửa đất"));
        Assert.Equal("bandothuadat", DocumentSearchQuery.Key("Bản đồ thửa đất".Normalize(System.Text.NormalizationForm.FormD)));
        Assert.Equal("ab123", DocumentSearchQuery.Key("ＡＢ１２３"));
        Assert.Null(DocumentSearchQuery.Create(" - "));
    }

    [Fact]
    public void TheClosestNameComesFirst()
    {
        var hits = Find("B 123456", SearchEntry.Of("AB 123456-GCN.pdf"), SearchEntry.Of("BC 123456-GCN.pdf"), SearchEntry.Of("B 123456-GCN.pdf"));
        Assert.Equal(["B 123456-GCN.pdf", "AB 123456-GCN.pdf", "BC 123456-GCN.pdf"], hits.Select(h => h.FileName));
    }

    [Fact]
    public void OriginalNamesStayFindable()
    {
        var hit = Assert.Single(Find("dat thu", SearchEntry.Of("AB 111222-GCN.pdf", "Đất thử.pdf")));
        Assert.Equal("AB111222", hit.ReportId);
        Assert.Equal(DocumentKind.GCN, hit.Kind);
    }

    [Fact]
    public void NaturalOrderInsideASource()
    {
        var hits = Find("file", SearchEntry.Of("file 10.pdf"), SearchEntry.Of("file 2.pdf"));
        Assert.Equal(["file 2.pdf", "file 10.pdf"], hits.Select(h => h.FileName));
    }
}

public class CompletenessTests
{
    [Fact]
    public void JpegNeedsItsRealEnd()
    {
        var whole = Fake.JpegSkeleton(1, 2, 3, 0xff, 0x00, 4);
        Assert.Equal(EndMarker.Complete, FileCompleteness.Jpeg(whole));
        Assert.All(Enumerable.Range(1, whole.Length - 1), cut => Assert.NotEqual(EndMarker.Complete, FileCompleteness.Jpeg(whole.AsSpan(0, cut))));
        Assert.Equal(EndMarker.Malformed, FileCompleteness.Jpeg(Fake.Ascii("không phải ảnh")));
        Assert.Equal(EndMarker.Complete, FileCompleteness.Jpeg([.. whole, 9, 9, 9]));
    }

    [Fact]
    public void AnEndMarkerInsideASegmentDoesNotCount()
    {
        byte[] comment = [0xff, 0xd8, 0xff, 0xfe, 0, 6, 0xff, 0xd9, 0xff, 0xd9, 0xff, 0xda, 0, 8];
        Assert.Equal(EndMarker.Incomplete, FileCompleteness.Jpeg(comment));
    }

    private static byte[] Png()
    {
        byte[] Chunk(string type, byte[] body, params byte[] crc) => [.. new byte[] { 0, 0, 0, (byte)body.Length }, .. Fake.Ascii(type), .. body, .. crc];
        return [137, 80, 78, 71, 13, 10, 26, 10, .. Chunk("IHDR", new byte[13], 1, 2, 3, 4), .. Chunk("IDAT", [1, 2], 1, 2, 3, 4), .. Chunk("IEND", [], 174, 66, 96, 130)];
    }

    [Fact]
    public void PngNeedsIEND()
    {
        var whole = Png();
        Assert.Equal(EndMarker.Complete, FileCompleteness.Png(whole));
        Assert.All(Enumerable.Range(1, whole.Length - 1), cut => Assert.NotEqual(EndMarker.Complete, FileCompleteness.Png(whole.AsSpan(0, cut))));
    }

    [Theory]
    [InlineData("%PD", true)]
    [InlineData("%PDF-1.7\n1 0 obj", true)]
    [InlineData("malformed bytes", false)]
    [InlineData("%PDF-1.7\nmalformed\n%%EOF\n", false)]
    [InlineData("%PDF-1.7\n%%EOF\n2 0 obj", true)]
    public void PdfTail(string text, bool incomplete) => Assert.Equal(incomplete, FileCompleteness.PdfAppearsIncomplete(Fake.Ascii(text)));

    [Theory]
    [InlineData("2 0 obj\n", true)]
    [InlineData("2", true)]
    [InlineData("2 0", true)]
    [InlineData("2 0 o", true)]
    [InlineData("xr", true)]
    [InlineData("xref\n0 1\n", true)]
    [InlineData("% scanner revision\n2 0 obj\n", true)]
    [InlineData("%a\r2 0 obj", true)]
    [InlineData("% a\n% b\n\n2 0 obj", true)]
    [InlineData("2 % c\n0 obj", true)]
    [InlineData("\n", false)]
    [InlineData("% vendor note", false)]
    [InlineData("% vendor note\n", false)]
    [InlineData("footer", false)]
    [InlineData("2 x", false)]
    [InlineData("a 0 obj", false)]
    [InlineData("startxref", false)]
    public void UnfinishedRevisionsAreRecognised(string tail, bool waits) =>
        Assert.Equal(waits, FileCompleteness.PdfEndsInsideNewRevision(Fake.Ascii("%PDF-1.7\n1 0 obj\nendobj\n%%EOF\n" + tail)));

    [Fact]
    public void JpegSizeIsReadFromTheHeader() => Assert.Equal((32, 16), ScanImport.JpegSize(Fake.JpegSkeleton(1)));
}

public class InboxTests
{
    [Fact]
    public void AFileIsHandledOnlyOnceStable()
    {
        using var room = new Room();
        var folder = room.Sub("nhan");
        var file = Path.Combine(folder, "a.pdf");
        File.WriteAllBytes(file, [1, 2]);
        var inbox = new InboxScanner(folder);
        var handled = 0;
        InboxIntake Handler(string _, string __) { handled++; return InboxIntake.WaitForChange; }
        inbox.Poll(Handler);
        Assert.Equal(0, handled);
        inbox.Poll(Handler);
        Assert.Equal(1, handled);
        inbox.Poll(Handler);
        Assert.Equal(1, handled);
        File.WriteAllBytes(file, [1, 2, 3]);
        inbox.Poll(Handler);
        inbox.Poll(Handler);
        Assert.Equal(2, handled);
    }

    [Fact]
    public void BusyIsRetried()
    {
        using var room = new Room();
        var folder = room.Sub("nhan");
        File.WriteAllBytes(Path.Combine(folder, "a.pdf"), [1]);
        var inbox = new InboxScanner(folder);
        var calls = 0;
        inbox.Poll((_, _) => InboxIntake.Busy);
        for (var round = 0; round < 3; round++) inbox.Poll((_, _) => { calls++; return InboxIntake.Busy; });
        Assert.Equal(3, calls);
    }

    [Fact]
    public void OnlyTheSavedVersionIsRemoved()
    {
        using var room = new Room();
        var file = Path.Combine(room.Root, "a.pdf");
        File.WriteAllBytes(file, [1]);
        var version = InboxScanner.Version(file);
        File.WriteAllBytes(file, [2]);
        InboxScanner.RemoveIfUnchanged(file, version);
        Assert.Equal([2], File.ReadAllBytes(file));
        InboxScanner.RemoveIfUnchanged(file, InboxScanner.Version(file));
        Assert.False(File.Exists(file));
        Assert.Empty(Directory.GetFiles(room.Root));
    }
}
