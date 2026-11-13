using System.Text;

namespace SmartDoc.Core;

public enum EndMarker { Complete, Incomplete, Malformed }

/// <summary>Nhận ra file đang chép dở trong thư mục nhận. Đọc thử thôi chưa đủ: bộ giải mã vẫn mở được file thiếu.</summary>
public static class FileCompleteness
{
    public static EndMarker Jpeg(ReadOnlySpan<byte> bytes)
    {
        if (bytes.Length < 2) return EndMarker.Incomplete;
        if (bytes[0] != 0xff || bytes[1] != 0xd8) return EndMarker.Malformed;
        var next = 2;
        bool inScan = false, sawScan = false;
        while (next < bytes.Length)
        {
            var found = bytes[next..].IndexOf((byte)0xff);
            if (found < 0) return EndMarker.Incomplete;
            next += found;
            while (next < bytes.Length && bytes[next] == 0xff) next++;
            if (next >= bytes.Length) return EndMarker.Incomplete;
            var marker = bytes[next++];
            switch (marker)
            {
                case 0x00 or >= 0xd0 and <= 0xd7:
                    if (!inScan) return EndMarker.Malformed;
                    break;
                case 0xd9: return sawScan ? EndMarker.Complete : EndMarker.Malformed;
                case 0xd8: return EndMarker.Malformed;
                case 0x01: break;
                default:
                    if (bytes.Length - next < 2) return EndMarker.Incomplete;
                    var length = bytes[next] * 256 + bytes[next + 1];
                    if (length < 2) return EndMarker.Malformed;
                    if (length > bytes.Length - next) return EndMarker.Incomplete;
                    next += length;
                    if (marker == 0xda) { inScan = true; sawScan = true; }
                    else if (marker != 0xdc) inScan = false;
                    break;
            }
        }
        return EndMarker.Incomplete;
    }

    private static ReadOnlySpan<byte> PngHeader => [137, 80, 78, 71, 13, 10, 26, 10];

    public static EndMarker Png(ReadOnlySpan<byte> bytes)
    {
        if (bytes.Length < 8) return EndMarker.Incomplete;
        if (!bytes.StartsWith(PngHeader)) return EndMarker.Malformed;
        var next = 8;
        bool first = true, sawPixels = false;
        while (bytes.Length - next >= 8)
        {
            long length = bytes[next] * 16777216L + bytes[next + 1] * 65536L + bytes[next + 2] * 256L + bytes[next + 3];
            if (length > 0x7fffffff) return EndMarker.Malformed;
            if (bytes.Length - next < 12 || length > bytes.Length - next - 12) return EndMarker.Incomplete;
            var type = Encoding.ASCII.GetString(bytes.Slice(next + 4, 4));
            if (first)
            {
                if (type != "IHDR" || length != 13) return EndMarker.Malformed;
                first = false;
            }
            if (type == "IDAT") sawPixels = true;
            if (type == "IEND")
                return length == 0 && sawPixels && bytes.Slice(next + 8, 4).SequenceEqual((ReadOnlySpan<byte>)[174, 66, 96, 130]) ? EndMarker.Complete : EndMarker.Malformed;
            next += (int)length + 12;
        }
        return EndMarker.Incomplete;
    }

    private static readonly byte[] PdfEnd = "%%EOF"u8.ToArray();
    private static readonly byte[] PdfHeader = "%PDF-"u8.ToArray();
    private static bool IsBlank(byte value) => value is 0 or 9 or 10 or 12 or 13 or 32;

    /// <summary>File đang ghi chưa tới `%%EOF`, hoặc sau `%%EOF` còn dữ liệu của phần ghi tiếp theo.</summary>
    public static bool PdfAppearsIncomplete(ReadOnlySpan<byte> bytes)
    {
        var head = bytes[..Math.Min(bytes.Length, PdfHeader.Length)];
        if (!head.SequenceEqual(PdfHeader.AsSpan(0, head.Length))) return false;
        var end = bytes.LastIndexOf(PdfEnd);
        if (end < 0) return true;
        foreach (var value in bytes[(end + PdfEnd.Length)..]) if (!IsBlank(value)) return true;
        return false;
    }

    /// <summary>
    /// PDF ghi nối tiếp còn dở vẫn đọc được bản trước, thiếu các trang của bản sau. Sau `%%EOF` cuối, bản sửa mới mở đầu
    /// bằng `số số obj` hoặc `xref`, kể cả khi mới ghi được một phần. Chú thích `%` được bỏ qua; dữ liệu lạ khác vẫn được nhận.
    /// </summary>
    public static bool PdfEndsInsideNewRevision(ReadOnlySpan<byte> bytes)
    {
        var end = bytes.LastIndexOf(PdfEnd);
        if (end < 0) return false;
        var rest = bytes[(end + PdfEnd.Length)..];
        var words = new List<string>();
        while (words.Count < 3)
        {
            var index = 0;
            while (index < rest.Length && IsBlank(rest[index])) index++;
            rest = rest[index..];
            if (rest.IsEmpty) break;
            if (rest[0] == (byte)'%')
            {
                var line = rest.IndexOfAny((byte)10, (byte)13);
                rest = line < 0 ? [] : rest[line..];
                continue;
            }
            var length = 0;
            while (length < rest.Length && length < 32 && !IsBlank(rest[length]) && rest[length] != (byte)'%') length++;
            words.Add(Encoding.ASCII.GetString(rest[..length]));
            rest = rest[length..];
        }
        if (words.Count == 0) return false;
        var first = words[0];
        if (first.StartsWith("xref", StringComparison.Ordinal) || "xref".StartsWith(first, StringComparison.Ordinal)) return true;
        static bool Number(string word) => word.All(char.IsAsciiDigit);
        if (!Number(first) || (words.Count > 1 && !Number(words[1]))) return false;
        return words.Count < 3 || words[2].StartsWith("obj", StringComparison.Ordinal) || "obj".StartsWith(words[2], StringComparison.Ordinal);
    }
}
