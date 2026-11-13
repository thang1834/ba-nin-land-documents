namespace SmartDoc.Core;

public abstract record BatchIssue
{
    public sealed record Missing(DocumentKind Kind) : BatchIssue;
    public sealed record Duplicate(DocumentKind Kind) : BatchIssue;
    public sealed record NonCanonicalName(DocumentKind Kind) : BatchIssue;
    public sealed record InvalidSerial : BatchIssue;
    public sealed record UnusualPageCount(DocumentKind Kind, int Pages) : BatchIssue;
    public sealed record NotA4(DocumentKind Kind) : BatchIssue;
    public sealed record Unreadable(string File) : BatchIssue;
    public sealed record SerialMismatch(string Read) : BatchIssue;

    public bool IsError => this is Missing or Duplicate or InvalidSerial or Unreadable;

    public string Message => this switch
    {
        Missing m => $"Thiếu file {m.Kind}",
        Duplicate d => $"Trùng file {d.Kind}",
        NonCanonicalName n => $"Tên {n.Kind} chưa đúng mẫu",
        InvalidSerial => "Số seri không đúng dạng",
        UnusualPageCount u => $"{u.Kind} có {u.Pages} trang",
        NotA4 a => $"{a.Kind} không phải A4",
        Unreadable u => $"Không đọc được {u.File}",
        SerialMismatch s => $"Trên GCN đọc được {s.Read}, khác tên file",
        _ => "",
    };
}

public sealed record DocumentInfo(string Path, ParsedFileName Parsed, int PageCount, bool AllA4);

/// <summary>Đổi tên một PDF của hồ sơ cũ. Chỉ đổi tên, không đụng nội dung.</summary>
public sealed record FileRename(DocumentKind Kind, string Current, string Proposed);

public sealed class CaseReport
{
    public required string Key { get; init; }
    public Serial? Serial { get; init; }
    public DocumentInfo? Gcn { get; set; }
    public DocumentInfo? Gt { get; set; }
    public List<BatchIssue> Issues { get; } = [];
    public List<string> DuplicateFiles { get; } = [];

    public bool HasError => Issues.Any(i => i.IsError);
    public bool HasWarning => Issues.Any(i => !i.IsError);
    public string DisplayName => Serial?.ToString() ?? Key;

    /// <summary>Tên chưa đúng mẫu, số seri không hợp lệ, hoặc khác số đọc được trên GCN.</summary>
    public bool HasFileNameIssue => Issues.Any(i => i is BatchIssue.NonCanonicalName or BatchIssue.InvalidSerial or BatchIssue.SerialMismatch);

    public string? SerialOnCover => Issues.OfType<BatchIssue.SerialMismatch>().FirstOrDefault()?.Read;

    /// <summary>Mọi PDF của hồ sơ, kể cả file trùng loại và file đọc không được.</summary>
    public IEnumerable<string> FileNames =>
        new[] { Gcn, Gt }.OfType<DocumentInfo>().Select(d => Path.GetFileName(d.Path))
            .Concat(DuplicateFiles).Concat(Issues.OfType<BatchIssue.Unreadable>().Select(u => u.File));

    /// <summary>GCN và GT đổi cùng lúc theo `serial` để luôn thành một cặp. File đã đúng tên được bỏ qua.</summary>
    public List<FileRename> FileRenames(Serial serial)
    {
        var result = new List<FileRename>();
        foreach (var (kind, document) in new[] { (DocumentKind.GCN, Gcn), (DocumentKind.GT, Gt) })
        {
            if (document is null) continue;
            var current = Path.GetFileName(document.Path);
            var proposed = Naming.FileName(serial, kind);
            if (current != proposed) result.Add(new FileRename(kind, current, proposed));
        }
        return result;
    }
}

public sealed record BatchReport(string Name, string Folder, List<CaseReport> Cases, List<string> OtherFiles);

/// <summary>Kiểm tra một lô trên ổ đĩa. Chỉ đọc, không bao giờ sửa file nguồn.</summary>
public static class BatchValidator
{
    private static bool IsA4(double width, double height)
    {
        static bool Close(double a, double b) => Math.Abs(a - b) < 6;
        return Close(Math.Min(width, height), PdfTools.A4Short) && Close(Math.Max(width, height), PdfTools.A4Long);
    }

    private static DocumentInfo? Inspect(string path, ParsedFileName parsed)
    {
        try
        {
            using var document = PdfSharp.Pdf.IO.PdfReader.Open(path, PdfSharp.Pdf.IO.PdfDocumentOpenMode.Import);
            if (document.PageCount == 0) return null;
            var allA4 = document.Pages.Cast<PdfSharp.Pdf.PdfPage>().All(p => IsA4(p.Width.Point, p.Height.Point));
            return new DocumentInfo(path, parsed, document.PageCount, allA4);
        }
        catch (Exception error) when (error is not OutOfMemoryException) { return null; }
    }

    public static BatchReport Validate(string folder)
    {
        var entries = Directory.GetFiles(folder).Where(f => f.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
            .OrderBy(Path.GetFileName, StringComparer.Ordinal).ToList();
        var grouped = new Dictionary<string, CaseReport>();
        var others = new List<string>();
        foreach (var path in entries)
        {
            var name = Path.GetFileName(path);
            if (Naming.Parse(name) is not { } parsed) { others.Add(name); continue; }
            var key = parsed.Serial?.Compact ?? parsed.RawKey;
            if (!grouped.TryGetValue(key, out var report)) grouped[key] = report = new CaseReport { Key = key, Serial = parsed.Serial };
            if (Inspect(path, parsed) is not { } info) { report.Issues.Add(new BatchIssue.Unreadable(name)); continue; }
            var existing = parsed.Kind == DocumentKind.GCN ? report.Gcn : report.Gt;
            if (existing is not null)
            {
                report.Issues.Add(new BatchIssue.Duplicate(parsed.Kind));
                report.DuplicateFiles.Add(Path.GetFileName(existing.Path));
            }
            if (parsed.Kind == DocumentKind.GCN) report.Gcn = info; else report.Gt = info;
        }
        var cases = grouped.Values.OrderBy(c => c.Key, StringComparer.Ordinal).ToList();
        foreach (var item in cases) AddIssues(item);
        return new BatchReport(Path.GetFileName(folder.TrimEnd(Path.DirectorySeparatorChar)), folder, cases, others);
    }

    private static void AddIssues(CaseReport report)
    {
        if (report.Serial is null) report.Issues.Add(new BatchIssue.InvalidSerial());
        if (!report.Issues.Any(i => i is BatchIssue.Unreadable))
        {
            if (report.Gcn is null) report.Issues.Add(new BatchIssue.Missing(DocumentKind.GCN));
            if (report.Gt is null) report.Issues.Add(new BatchIssue.Missing(DocumentKind.GT));
        }
        foreach (var (kind, document) in new[] { (DocumentKind.GCN, report.Gcn), (DocumentKind.GT, report.Gt) })
        {
            if (document is null) continue;
            if (!document.Parsed.IsCanonical) report.Issues.Add(new BatchIssue.NonCanonicalName(kind));
            if (!document.AllA4) report.Issues.Add(new BatchIssue.NotA4(kind));
            var usual = kind == DocumentKind.GCN ? document.PageCount == 2 : document.PageCount is 2 or 4;
            if (!usual) report.Issues.Add(new BatchIssue.UnusualPageCount(kind, document.PageCount));
        }
    }
}
