using System.Globalization;
using System.Text;

namespace SmartDoc.Core;

/// <summary>Không phân biệt hoa thường, dấu, khoảng trắng và dấu ngăn: `ab123456`, `AB 123456-GCN.pdf` cùng một file, `dat` tìm được `đất`.</summary>
public sealed class DocumentSearchQuery
{
    /// <summary>0: khớp liền từ đầu tên. 1: khớp liền ở giữa tên. 2: đủ các từ, không liền nhau.</summary>
    public const int RankCount = 3;

    private readonly List<string> terms;
    private readonly string joined;

    private DocumentSearchQuery(List<string> terms)
    {
        this.terms = terms;
        joined = string.Concat(terms);
    }

    public static DocumentSearchQuery? Create(string text)
    {
        var terms = text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).Select(Key).Where(t => t.Length > 0).ToList();
        return terms.Count == 0 ? null : new DocumentSearchQuery(terms);
    }

    public int? Rank(string key)
    {
        if (!terms.All(t => key.Contains(t, StringComparison.Ordinal))) return null;
        if (key.StartsWith(joined, StringComparison.Ordinal)) return 0;
        return key.Contains(joined, StringComparison.Ordinal) ? 1 : 2;
    }

    public int? Rank(IEnumerable<string> keys) => keys.Select(Rank).Where(r => r is not null).Min();

    public static string Key(string text)
    {
        var builder = new StringBuilder(text.Length);
        foreach (var rune in text.Normalize(NormalizationForm.FormKD).ToLowerInvariant().EnumerateRunes())
        {
            if (Rune.GetUnicodeCategory(rune) == UnicodeCategory.NonSpacingMark) continue;
            if (rune.Value == 'đ') { builder.Append('d'); continue; }
            if (Rune.IsLetterOrDigit(rune)) builder.Append(rune.ToString());
        }
        return builder.ToString();
    }
}

public sealed record DocumentSearchResult(SidebarItem Source, string SourceName, string FileName, Guid? CaseId, string? ReportId, DocumentKind? Kind);

/// <summary>Một file để tìm: đã chuẩn hóa sẵn tên và tên gốc.</summary>
public sealed record SearchEntry(string FileName, IReadOnlyList<string> Keys, Guid? CaseId, string? ReportId, DocumentKind? Kind)
{
    public static SearchEntry Of(string fileName, string? originalName = null, Guid? caseId = null)
    {
        var parsed = Naming.Parse(fileName);
        var key = DocumentSearchQuery.Key(fileName);
        var alias = originalName is null || originalName == fileName ? key : DocumentSearchQuery.Key(originalName);
        return new SearchEntry(fileName, alias == key ? [key] : [key, alias], caseId,
                               caseId is null ? parsed?.Serial?.Compact ?? parsed?.RawKey ?? "pdf-roi:" + fileName : null, parsed?.Kind);
    }
}

public static class DocumentSearch
{
    /// <summary>Kết quả theo thứ tự thanh bên; trong mỗi hạng, mỗi nguồn theo tên file tự nhiên.</summary>
    public static List<DocumentSearchResult> Find(string text, IReadOnlyList<DayGroup> days, Func<SidebarItem, IEnumerable<SearchEntry>> entries)
    {
        if (DocumentSearchQuery.Create(text) is not { } query) return [];
        var ranked = Enumerable.Range(0, DocumentSearchQuery.RankCount).Select(_ => new List<DocumentSearchResult>()).ToList();
        foreach (var source in days.SelectMany(d => d.Sources))
        {
            var matches = entries(source.Id).Select(e => (Entry: e, Rank: query.Rank(e.Keys))).Where(m => m.Rank is not null)
                .OrderBy(m => m.Entry.FileName, NaturalComparer.Instance);
            foreach (var (entry, rank) in matches)
                ranked[rank!.Value].Add(new DocumentSearchResult(source.Id, source.Name, entry.FileName, entry.CaseId, entry.ReportId, entry.Kind));
        }
        return ranked.SelectMany(r => r).ToList();
    }
}

/// <summary>Thứ tự tự nhiên: `2` đứng trước `10`.</summary>
public sealed class NaturalComparer : IComparer<string>
{
    public static readonly NaturalComparer Instance = new();

    public int Compare(string? x, string? y)
    {
        var (a, b) = (x ?? "", y ?? "");
        int i = 0, j = 0;
        while (i < a.Length && j < b.Length)
        {
            if (char.IsAsciiDigit(a[i]) && char.IsAsciiDigit(b[j]))
            {
                int si = i, sj = j;
                while (i < a.Length && char.IsAsciiDigit(a[i])) i++;
                while (j < b.Length && char.IsAsciiDigit(b[j])) j++;
                var (na, nb) = (a[si..i].TrimStart('0'), b[sj..j].TrimStart('0'));
                var order = na.Length != nb.Length ? na.Length.CompareTo(nb.Length) : string.CompareOrdinal(na, nb);
                if (order != 0) return order;
            }
            else
            {
                var order = string.Compare(a[i].ToString(), b[j].ToString(), CultureInfo.CurrentCulture, CompareOptions.IgnoreCase);
                if (order != 0) return order;
                i++;
                j++;
            }
        }
        return (a.Length - i).CompareTo(b.Length - j);
    }
}
