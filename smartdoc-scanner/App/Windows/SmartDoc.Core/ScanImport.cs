namespace SmartDoc.Core;

/// <summary>Đổi file nhận được thành các trang. Ảnh khác JPEG cần bộ giải mã của Windows nên do app truyền vào.</summary>
public static class ScanImport
{
    public static List<PagePayload> Payloads(string path, Func<byte[], PagePayload?>? decodeImage = null, bool waitingForCopy = false)
    {
        var data = File.ReadAllBytes(path);
        if (path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
        {
            try
            {
                var pages = PdfTools.Split(data);
                if (waitingForCopy && FileCompleteness.PdfEndsInsideNewRevision(data)) throw SmartDocException.IncompleteFile();
                return pages;
            }
            catch (SmartDocException error) when (waitingForCopy && error.Is(nameof(SmartDocException.NoScanData)) && FileCompleteness.PdfAppearsIncomplete(data))
            {
                throw SmartDocException.IncompleteFile();
            }
        }
        var extension = Path.GetExtension(path).ToLowerInvariant();
        if (extension is ".jpg" or ".jpeg")
        {
            var state = FileCompleteness.Jpeg(data);
            if (state == EndMarker.Incomplete) throw SmartDocException.IncompleteFile();
            if (state == EndMarker.Malformed) throw SmartDocException.InvalidImage();
            var size = JpegSize(data) ?? throw SmartDocException.InvalidImage();
            return [new PagePayload(data, "jpg", size.Width, size.Height)];
        }
        if (extension == ".png")
        {
            var state = FileCompleteness.Png(data);
            if (state == EndMarker.Incomplete) throw SmartDocException.IncompleteFile();
            if (state == EndMarker.Malformed) throw SmartDocException.InvalidImage();
        }
        return [decodeImage?.Invoke(data) ?? throw SmartDocException.InvalidImage()];
    }

    /// <summary>Kích thước ghi trong JPEG, không giải mã ảnh.</summary>
    public static (int Width, int Height)? JpegSize(ReadOnlySpan<byte> bytes)
    {
        var next = 2;
        while (next + 9 < bytes.Length)
        {
            if (bytes[next] != 0xff) { next++; continue; }
            var marker = bytes[next + 1];
            if (marker == 0xff) { next++; continue; }
            if (marker is >= 0xc0 and <= 0xcf and not 0xc4 and not 0xc8 and not 0xcc)
                return (bytes[next + 7] * 256 + bytes[next + 8], bytes[next + 5] * 256 + bytes[next + 6]);
            next += 2 + bytes[next + 2] * 256 + bytes[next + 3];
        }
        return null;
    }
}
