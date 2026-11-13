using System.Text;
using PdfSharp.Drawing;
using PdfSharp.Pdf;

namespace SmartDoc.Core.Tests;

/// <summary>Chỉ dữ liệu giả, trong thư mục tạm riêng của từng test.</summary>
public sealed class Room : IDisposable
{
    public string Root { get; } = Path.Combine(Path.GetTempPath(), "SmartDocWin-" + Guid.NewGuid().ToString("N"));
    public Room() => Directory.CreateDirectory(Root);
    public void Dispose() { try { Directory.Delete(Root, true); } catch (IOException) { } }

    public string Sub(params string[] parts)
    {
        var path = Path.Combine([Root, .. parts]);
        Directory.CreateDirectory(path);
        return path;
    }

    public string Source(string name, params (string File, byte[] Data)[] files)
    {
        var folder = Sub("nguon", name);
        foreach (var (file, data) in files) File.WriteAllBytes(Path.Combine(folder, file), data);
        return folder;
    }
}

public static class Fake
{
    /// <summary>PDF giả, mỗi trang một màu xám, mỗi `seed` một nội dung.</summary>
    public static byte[] Pdf(int pages = 2, double shade = 0.5, double width = 595.28, double height = 841.89)
    {
        using var document = new PdfDocument();
        for (var index = 0; index < pages; index++)
        {
            var page = document.AddPage();
            page.Width = XUnit.FromPoint(width);
            page.Height = XUnit.FromPoint(height);
            using var graphics = XGraphics.FromPdfPage(page);
            var level = (int)(255 * shade);
            graphics.DrawRectangle(new XSolidBrush(XColor.FromArgb(level, level, (index * 37 + level) % 256)), 10, 10, 200, 300);
        }
        using var stream = new MemoryStream();
        document.Save(stream, false);
        return stream.ToArray();
    }

    /// <summary>JPEG nhỏ nhất hợp lệ về cấu trúc: đủ SOI, SOF, SOS, EOI.</summary>
    public static byte[] JpegSkeleton(params byte[] scan) =>
        [0xff, 0xd8, 0xff, 0xc0, 0, 11, 8, 0, 16, 0, 32, 1, 1, 0x11, 0, 0xff, 0xda, 0, 8, 1, 1, 0, 0, 63, 0, .. scan, 0xff, 0xd9];

    public static byte[] Ascii(string text) => Encoding.ASCII.GetBytes(text);
}
