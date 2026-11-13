using PdfSharp.Drawing;
using PdfSharp.Pdf;
using PdfSharp.Pdf.IO;

namespace SmartDoc.Core;

public abstract record PdfSource
{
    public sealed record Jpeg(string Path, int Rotation) : PdfSource;
    public sealed record Pdf(string Path, int Rotation) : PdfSource;

    public static PdfSource Page(string path, int rotation) =>
        path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) ? new Pdf(path, rotation) : new Jpeg(path, rotation);
}

public static class PdfTools
{
    public const double A4Short = 595.28, A4Long = 841.89, Margin = 3 / 25.4 * 72;

    /// <summary>Mở được, không khóa, có ít nhất một trang.</summary>
    public static bool IsViewable(string path) => PageCount(path) > 0;

    /// <summary>Số trang, 0 nếu không mở được hoặc cần mật khẩu.</summary>
    public static int PageCount(string path)
    {
        try
        {
            using var document = PdfReader.Open(path, PdfDocumentOpenMode.Import);
            return document.PageCount;
        }
        catch (Exception error) when (error is not OutOfMemoryException) { return 0; }
    }

    /// <summary>Tách PDF thành từng trang, giữ nguyên dữ liệu ảnh.</summary>
    public static List<PagePayload> Split(byte[] data)
    {
        PdfDocument source;
        try { source = PdfReader.Open(new MemoryStream(data), PdfDocumentOpenMode.Import); }
        catch (PdfReaderException error) when (error.Message.Contains("password", StringComparison.OrdinalIgnoreCase)) { throw SmartDocException.LockedPdf(); }
        catch (Exception error) when (error is not OutOfMemoryException) { throw SmartDocException.NoScanData(); }
        using (source)
        {
            if (source.PageCount == 0) throw SmartDocException.NoScanData();
            var result = new List<PagePayload>();
            foreach (var page in source.Pages)
            {
                using var single = new PdfDocument();
                single.AddPage(page);
                using var stream = new MemoryStream();
                single.Save(stream, false);
                result.Add(new PagePayload(stream.ToArray(), "pdf", Math.Max((int)page.Width.Point, 1), Math.Max((int)page.Height.Point, 1)));
            }
            return result;
        }
    }

    /// <summary>Khổ trang và khung ảnh: ảnh ngang ra A4 ngang, ảnh dọc ra A4 dọc, giữ tỷ lệ, lề trắng 3 mm.</summary>
    public static (double Width, double Height, XRect Frame) Layout(double width, double height)
    {
        var landscape = width >= height;
        var (pageWidth, pageHeight) = landscape ? (A4Long, A4Short) : (A4Short, A4Long);
        var scale = Math.Min((pageWidth - 2 * Margin) / width, (pageHeight - 2 * Margin) / height);
        var (drawnWidth, drawnHeight) = (width * scale, height * scale);
        return (pageWidth, pageHeight, new XRect((pageWidth - drawnWidth) / 2, (pageHeight - drawnHeight) / 2, drawnWidth, drawnHeight));
    }

    /// <summary>
    /// Dựng hết rồi ghi ra file tạm cạnh đích, xả xuống ổ rồi mới đổi tên, nên file cũ chỉ bị thay khi bản mới đã đủ.
    /// Trang hỏng được báo trước lỗi ghi. Lỗi ghi là OutputNotWritten hoặc StorageFull, không đổ cho trang nguồn.
    /// </summary>
    public static void Compose(IReadOnlyList<PdfSource> sources, string target, Func<int, Exception>? unreadablePage = null)
    {
        if (sources.Count == 0) throw SmartDocException.EmptyBatch();
        using var document = new PdfDocument();
        for (var index = 0; index < sources.Count; index++)
        {
            try { Draw(document, sources[index]); }
            catch (Exception error) when (error is not OutOfMemoryException and not SmartDocException)
            {
                throw unreadablePage?.Invoke(index + 1) ?? SmartDocException.InvalidImage();
            }
        }
        var tmp = AtomicFile.TemporaryFor(target);
        var name = Path.GetFileName(target);
        try
        {
            using (var stream = new FileStream(tmp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                document.Save(stream, false);
                stream.Flush(flushToDisk: true);
            }
            File.Move(tmp, target, overwrite: true);
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            AtomicFile.TryDelete(tmp);
            throw AtomicFile.IsOutOfSpace(error) ? SmartDocException.StorageFull() : SmartDocException.OutputNotWritten(name);
        }
    }

    private static void Draw(PdfDocument document, PdfSource source)
    {
        switch (source)
        {
            case PdfSource.Jpeg jpeg:
                var bytes = File.ReadAllBytes(jpeg.Path);
                if (FileCompleteness.Jpeg(bytes) != EndMarker.Complete) throw new InvalidDataException();
                using (var image = XImage.FromStream(new MemoryStream(bytes)))
                    Place(document, image, image.PixelWidth, image.PixelHeight, jpeg.Rotation);
                break;
            case PdfSource.Pdf pdf:
                using (var form = XPdfForm.FromFile(pdf.Path))
                {
                    if (form.PageCount < 1) throw new InvalidDataException();
                    form.PageNumber = 1;
                    Place(document, form, form.PointWidth, form.PointHeight, pdf.Rotation);
                }
                break;
        }
    }

    private static void Place(PdfDocument document, XImage content, double width, double height, int rotation)
    {
        var turned = rotation % 180 != 0;
        var (pageWidth, pageHeight, frame) = turned ? Layout(height, width) : Layout(width, height);
        var page = document.AddPage();
        page.Width = XUnit.FromPoint(pageWidth);
        page.Height = XUnit.FromPoint(pageHeight);
        using var graphics = XGraphics.FromPdfPage(page);
        if (rotation % 360 != 0)
        {
            graphics.RotateAtTransform(rotation, new XPoint(frame.X + frame.Width / 2, frame.Y + frame.Height / 2));
            if (turned) frame = new XRect(frame.X + (frame.Width - frame.Height) / 2, frame.Y + (frame.Height - frame.Width) / 2, frame.Height, frame.Width);
        }
        graphics.DrawImage(content, frame);
    }
}
