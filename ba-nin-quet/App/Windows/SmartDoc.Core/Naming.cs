using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace SmartDoc.Core;

/// <summary>Số seri GCN: 1–2 chữ cái (có thể là Đ) + 6–8 chữ số.</summary>
public sealed partial record Serial(string Letters, string Digits)
{
    [GeneratedRegex(@"^([A-ZĐ]{1,2})[ .\-:]*([0-9]{6,8})$")] private static partial Regex Pattern();

    /// <summary>Chuẩn hóa về chữ HOA; nhận `ab123456`, `AB 123456`, `AB-123456`.</summary>
    public static Serial? TryParse(string? raw)
    {
        if (raw is null) return null;
        var match = Pattern().Match(raw.Normalize(NormalizationForm.FormC).Trim().ToUpperInvariant());
        return match.Success ? new Serial(match.Groups[1].Value, match.Groups[2].Value) : null;
    }

    public override string ToString() => $"{Letters} {Digits}";
    public string Compact => Letters + Digits;
}

public sealed record ParsedFileName(Serial? Serial, string RawKey, DocumentKind Kind, bool IsCanonical);

public enum BatchSession { Am, Pm }

public static partial class Naming
{
    [GeneratedRegex(@"^(.*?)\s*-\s*(GCN|GT)$", RegexOptions.IgnoreCase)] private static partial Regex NamePattern();
    [GeneratedRegex(@"^([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{2}|[0-9]{4})(am|pm)?(?:-[0-9]+)?$", RegexOptions.IgnoreCase)]
    private static partial Regex DatePattern();

    public static string FileName(Serial serial, DocumentKind kind) => $"{serial}-{kind}.pdf";

    /// <summary>Đọc tên file theo cả kiểu chuẩn lẫn kiểu cũ ` - `. Trả null nếu không phải GCN/GT.</summary>
    public static ParsedFileName? Parse(string fileName)
    {
        var name = fileName.Normalize(NormalizationForm.FormC);
        if (!name.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase)) return null;
        var match = NamePattern().Match(name[..^4]);
        if (!match.Success) return null;
        var kind = Enum.Parse<DocumentKind>(match.Groups[2].Value.ToUpperInvariant());
        var raw = match.Groups[1].Value.Trim();
        var serial = Serial.TryParse(raw);
        return new ParsedFileName(serial, raw.ToUpperInvariant().Replace(" ", ""), kind, serial is not null && FileName(serial, kind) == name);
    }

    /// <summary>Lô tự động dùng chung một tên trong cả ngày, dạng `04.11.26`. Lô cũ `4.11.26` vẫn đọc được qua BatchDate.</summary>
    public static string BatchName(DateOnly date) => date.ToString("dd.MM.yy", CultureInfo.InvariantCulture);

    public static BatchSession? SessionOf(string name)
    {
        var match = DatePattern().Match(name.Trim());
        if (!match.Success || !match.Groups[4].Success) return null;
        return match.Groups[4].Value.Equals("am", StringComparison.OrdinalIgnoreCase) ? BatchSession.Am : BatchSession.Pm;
    }

    /// <summary>Đọc ngày ghi trong tên lô, kể cả lô sáng/chiều và lô đánh số từ bản cũ.</summary>
    public static DateOnly? BatchDate(string name)
    {
        var match = DatePattern().Match(name.Trim());
        if (!match.Success) return null;
        var year = int.Parse(match.Groups[3].Value, CultureInfo.InvariantCulture);
        if (match.Groups[3].Length == 2) year += 2000;
        var (month, day) = (int.Parse(match.Groups[2].Value, CultureInfo.InvariantCulture), int.Parse(match.Groups[1].Value, CultureInfo.InvariantCulture));
        // Năm 0000 trong tên thư mục không phải ngày: trả null, không ném, vì tên này tới từ đĩa của người dùng.
        if (year is < 1 or > 9999 || month is < 1 or > 12 || day < 1 || day > DateTime.DaysInMonth(year, month)) return null;
        return new DateOnly(year, month, day);
    }

    /// <summary>Ngày hiển thị của lô. Lô không có ngày giữ nguyên tên.</summary>
    public static string Label(string name) => BatchDate(name) is { } date ? BatchName(date) : name;

    private static readonly string[] Reserved = ["CON", "PRN", "AUX", "NUL", .. Enumerable.Range(1, 9).SelectMany(n => new[] { $"COM{n}", $"LPT{n}" })];

    /// <summary>
    /// Bỏ ký tự làm tên lô không dùng được làm tên thư mục trên Windows. Windows coi `CON.pdf` hay `LPT1.test` là thiết bị
    /// vì phần trước dấu chấm đầu tiên là tên dành riêng, nên phần đó phải đổi, không chỉ thêm đuôi.
    /// </summary>
    public static string SanitizedBatchName(string raw)
    {
        var text = raw.Normalize(NormalizationForm.FormC).Trim();
        foreach (var bad in "/:\\*?\"<>|") text = text.Replace(bad, '-');
        text = new string(text.Where(c => !char.IsControl(c)).ToArray()).TrimStart('.').TrimEnd('.', ' ');
        if (text.Length == 0) return "lo-chua-dat-ten";
        return Reserved.Contains(text.Split('.')[0].TrimEnd(' '), StringComparer.OrdinalIgnoreCase) ? "lo-" + text : text;
    }
}
