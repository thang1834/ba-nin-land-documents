using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace SmartDoc.Core;

/// <summary>Số biến thể ảnh đọc ra ứng viên này. Mỗi biến thể góp tối đa một phiếu.</summary>
public sealed record SerialCandidate(Serial Serial, int Votes);

public sealed record SerialReading(SerialStatus Status, Serial? Suggestion, IReadOnlyList<SerialCandidate> Candidates,
    int VariantsRun, int VariantsFailed, bool IsContentPage, int ContentMarkers)
{
    public static readonly SerialReading Unread = new(SerialStatus.Missing, null, [], 0, 0, false, 0);
}

/// <summary>Nhận ra trang nội dung của GCN. Trang này có mã khác cùng dạng với số seri, nên nếu bị quét lên đầu thì không được dùng để đặt tên.</summary>
public static class CoverCheck
{
    public static readonly string[] ContentMarkers = ["thua dat", "to ban do", "dien tich", "muc dich su dung",
        "thoi han su dung", "nguon goc su dung", "so vao so", "hinh thuc su dung"];
    public const int MinMarkers = 2;

    public static string Normalized(string text)
    {
        var plain = text.Replace('Đ', 'D').Replace('đ', 'd').Normalize(NormalizationForm.FormD);
        var kept = new StringBuilder(plain.Length);
        foreach (var c in plain) if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) kept.Append(c);
        return kept.ToString().Normalize(NormalizationForm.FormC).ToLowerInvariant();
    }

    public static HashSet<string> Markers(string text)
    {
        var plain = Normalized(text);
        return ContentMarkers.Where(plain.Contains).ToHashSet();
    }
}

/// <summary>
/// Quy tắc gợi ý tên từ chữ đọc được. Bộ đọc ngoài không cho độ tin cậy, nên không bao giờ tự đặt tên:
/// chỉ gợi ý để người dùng xác nhận, và chỉ khi một ứng viên dẫn đầu rõ. Không có thì nhập tay.
/// </summary>
public static partial class SerialPolicy
{
    [GeneratedRegex(@"(?<![A-ZĐ0-9])([A-ZĐ]{1,2})[ .\-:]{0,2}([0-9]{6,8})(?![0-9])")] private static partial Regex Pattern();
    /// <summary>Số 0 đứng đầu hay bị đọc thành chữ O khi dính liền chữ cái.</summary>
    [GeneratedRegex(@"(?<![A-ZĐ0-9])([A-ZĐ]{2})O([0-9]{7})(?![0-9])")] private static partial Regex ZeroAsLetter();

    /// <summary>Các mã trong một đoạn chữ, theo thứ tự, kể cả mã lặp.</summary>
    public static List<Serial> Codes(string text)
    {
        var upper = text.Normalize(NormalizationForm.FormC).ToUpperInvariant();
        var found = new List<(int At, Serial Serial)>();
        foreach (Match match in Pattern().Matches(upper))
            if (Serial.TryParse(match.Groups[1].Value + " " + match.Groups[2].Value) is { } serial) found.Add((match.Index, serial));
        foreach (Match match in ZeroAsLetter().Matches(upper))
            if (Serial.TryParse(match.Groups[1].Value + " 0" + match.Groups[2].Value) is { } serial) found.Add((match.Index, serial));
        return found.OrderBy(f => f.At).Select(f => f.Serial).ToList();
    }

    /// <summary>`variants` là chữ đọc được của từng biến thể ảnh; null là biến thể lỗi, tính là thiếu bằng chứng.</summary>
    public static SerialReading Decide(IReadOnlyList<string?> variants)
    {
        var votes = new Dictionary<Serial, int>();
        var markers = new HashSet<string>();
        var failed = 0;
        foreach (var text in variants)
        {
            if (text is null) { failed++; continue; }
            markers.UnionWith(CoverCheck.Markers(text));
            foreach (var serial in Codes(text).Distinct()) votes[serial] = votes.GetValueOrDefault(serial) + 1;
        }
        var ranked = votes.Select(v => new SerialCandidate(v.Key, v.Value))
            .OrderByDescending(c => c.Votes).ThenBy(c => c.Serial.ToString(), StringComparer.Ordinal).ToList();
        var content = markers.Count >= CoverCheck.MinMarkers;
        // Hai ứng viên ngang phiếu thì không chọn thay người dùng.
        var leads = ranked.Count == 1 || (ranked.Count > 1 && ranked[0].Votes > ranked[1].Votes);
        var suggestion = !content && leads ? ranked[0].Serial : null;
        return new SerialReading(suggestion is null ? SerialStatus.Missing : SerialStatus.Suggested, suggestion, ranked,
            variants.Count, failed, content, markers.Count);
    }
}
