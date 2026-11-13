using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using SmartDoc.Core;
using Windows.Data.Pdf;
using Windows.Storage;
using Windows.Storage.Streams;

namespace SmartDoc.App;

/// <summary>Các phần chỉ có trên Windows: giải mã ảnh, xem PDF, dựng ảnh bìa cho bộ đọc, Thùng rác.</summary>
public static class Native
{
    /// <summary>Cạnh dài nhất của ảnh đưa cho bộ đọc chữ, như trên Mac.</summary>
    public const int ReadingEdge = 3400;

    /// <summary>PNG, HEIC, TIFF, BMP thành JPEG. HEIC cần codec của Microsoft Store.</summary>
    public static PagePayload? DecodeImage(byte[] data)
    {
        try
        {
            var frame = BitmapDecoder.Create(new MemoryStream(data), BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad).Frames[0];
            var encoder = new JpegBitmapEncoder { QualityLevel = 88 };
            encoder.Frames.Add(BitmapFrame.Create(new FormatConvertedBitmap(frame, PixelFormats.Bgr24, null, 0)));
            using var output = new MemoryStream();
            encoder.Save(output);
            return new PagePayload(output.ToArray(), "jpg", frame.PixelWidth, frame.PixelHeight);
        }
        catch (Exception error) when (error is NotSupportedException or FileFormatException or InvalidOperationException) { return null; }
    }

    private static async Task<PdfDocument> OpenPdf(string path)
    {
        var file = await StorageFile.GetFileFromPathAsync(path);
        using var stream = await file.OpenReadAsync();
        return await PdfDocument.LoadFromStreamAsync(stream);
    }

    public static async Task<int> PdfPageCount(string path) => (int)(await OpenPdf(path)).PageCount;

    private static async Task<byte[]> RenderPng(string path, int index, uint height)
    {
        var document = await OpenPdf(path);
        using var page = document.GetPage((uint)Math.Min(index, (int)document.PageCount - 1));
        using var memory = new InMemoryRandomAccessStream();
        await page.RenderToStreamAsync(memory, new PdfPageRenderOptions { DestinationHeight = height });
        memory.Seek(0);
        using var reader = new DataReader(memory);
        await reader.LoadAsync((uint)memory.Size);
        var bytes = new byte[memory.Size];
        reader.ReadBytes(bytes);
        return bytes;
    }

    private static BitmapSource Decode(byte[] bytes, int rotation)
    {
        var image = new BitmapImage();
        image.BeginInit();
        image.CacheOption = BitmapCacheOption.OnLoad;
        image.StreamSource = new MemoryStream(bytes);
        image.EndInit();
        image.Freeze();
        return Rotated(image, rotation);
    }

    private static BitmapSource Rotated(BitmapSource image, int rotation)
    {
        if (rotation % 360 == 0) return image;
        var turned = new TransformedBitmap(image, new RotateTransform(rotation));
        turned.Freeze();
        return turned;
    }

    private static bool IsPdf(string path) => path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);

    /// <summary>Ảnh một trang để xem. Trang PDF hay JPEG đều qua đây.</summary>
    public static async Task<BitmapSource> RenderPage(string path, int index, int rotation)
    {
        var bytes = IsPdf(path) ? await RenderPng(path, index, 1600) : await File.ReadAllBytesAsync(path);
        return Decode(bytes, rotation);
    }

    private static byte[] Png(BitmapSource image)
    {
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(image));
        using var output = new MemoryStream();
        encoder.Save(output);
        return output.ToArray();
    }

    /// <summary>Lấy kênh đỏ: chữ tối trên bìa đỏ trở thành chữ tối trên nền sáng.</summary>
    private static BitmapSource RedChannel(BitmapSource image)
    {
        var source = new FormatConvertedBitmap(image, PixelFormats.Bgra32, null, 0);
        var stride = source.PixelWidth * 4;
        var pixels = new byte[stride * source.PixelHeight];
        source.CopyPixels(pixels, stride, 0);
        for (var i = 0; i < pixels.Length; i += 4) pixels[i] = pixels[i + 1] = pixels[i + 2];
        var red = BitmapSource.Create(source.PixelWidth, source.PixelHeight, 96, 96, PixelFormats.Bgra32, null, pixels, stride);
        red.Freeze();
        return red;
    }

    /// <summary>
    /// Ba ảnh PNG của bìa cho bộ đọc chữ: như đang xem, lộn ngược, và kênh đỏ. Bộ đọc chỉ nhận PNG và không tự tìm chiều,
    /// nên mỗi chiều là một lượt đọc riêng; số phiếu đến từ các lượt độc lập.
    /// </summary>
    public static async Task<List<byte[]>> CoverVariants(string path, int rotation)
    {
        BitmapSource image;
        if (IsPdf(path)) image = Decode(await RenderPng(path, 0, ReadingEdge), rotation);
        else
        {
            var frame = Decode(await File.ReadAllBytesAsync(path), 0);
            var longest = Math.Max(frame.PixelWidth, frame.PixelHeight);
            if (longest > ReadingEdge)
            {
                var scale = (double)ReadingEdge / longest;
                var smaller = new TransformedBitmap(frame, new ScaleTransform(scale, scale));
                smaller.Freeze();
                frame = smaller;
            }
            image = Rotated(frame, rotation);
        }
        return [Png(image), Png(Rotated(image, 180)), Png(RedChannel(image))];
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct ShFileOperation
    {
        public IntPtr Window;
        public uint Function;
        public string From;
        public string? To;
        public ushort Flags;
        [MarshalAs(UnmanagedType.Bool)] public bool Aborted;
        public IntPtr Mappings;
        public string? Title;
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, EntryPoint = "SHFileOperationW")]
    private static extern int SHFileOperation(ref ShFileOperation operation);

    /// <summary>Đưa vào Thùng rác. Không được thì trả false: bản cũ được giữ lại, không bị xóa.</summary>
    public static bool Recycle(string path)
    {
        const uint delete = 3;
        const ushort allowUndo = 0x40, noConfirmation = 0x10, silent = 0x4, noErrorUi = 0x400;
        var operation = new ShFileOperation { Function = delete, From = path + "\0\0", Flags = allowUndo | noConfirmation | silent | noErrorUi };
        return SHFileOperation(ref operation) == 0 && !operation.Aborted && !Path.Exists(path);
    }
}
