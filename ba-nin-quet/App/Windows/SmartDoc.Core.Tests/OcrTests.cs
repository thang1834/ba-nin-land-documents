using SmartDoc.Core;
using Xunit;

namespace SmartDoc.Core.Tests;

/// <summary>Chạy bộ đọc thật qua stdin trên ảnh dựng sẵn. Không có Tesseract trên máy thì chỉ kiểm phần không cần bộ đọc.</summary>
public class OcrTests
{
    private static string Fixture(string name) => Path.Combine(AppContext.BaseDirectory, "Fixtures", name);

    /// <summary>Thư mục `ocr` giả: bộ đọc và tessdata của máy, trỏ qua liên kết, cùng bố cục với bản phát hành.</summary>
    private static TesseractOcr? Local(Room room)
    {
        const string exe = "/opt/homebrew/bin/tesseract", data = "/opt/homebrew/share/tessdata";
        if (!File.Exists(exe) || !Directory.Exists(data)) return null;
        var folder = room.Sub("ocr");
        File.CreateSymbolicLink(Path.Combine(folder, "tesseract"), exe);
        Directory.CreateSymbolicLink(Path.Combine(folder, "tessdata"), data);
        return new TesseractOcr(folder, "tesseract");
    }

    [Fact]
    public void MissingReaderIsUnavailableAndReadsNothing()
    {
        using var room = new Room();
        var ocr = TesseractOcr.Beside(room.Root);
        Assert.False(ocr.Available);
        Assert.Null(ocr.Read([1, 2, 3]).GetAwaiter().GetResult());
        Assert.Equal(SerialStatus.Missing, SerialPolicy.Decide([null]).Status);
    }

    [Fact]
    public void ArgumentsMatchTheHelperContract()
    {
        Assert.Equal(["stdin", "stdout", "--tessdata-dir", "tessdata", "-l", "eng+vie", "--psm", "11"], TesseractOcr.Arguments);
    }

    [Fact]
    public async Task CoverReadThroughStdinSuggestsItsSerial()
    {
        using var room = new Room();
        if (Local(room) is not { } ocr) return;
        var up = await ocr.Read(await File.ReadAllBytesAsync(Fixture("cover.png")));
        var down = await ocr.Read(await File.ReadAllBytesAsync(Fixture("cover-down.png")));
        Assert.NotNull(up);
        Assert.NotNull(down);
        var reading = SerialPolicy.Decide([up, down]);
        Assert.Equal(SerialStatus.Suggested, reading.Status);
        Assert.Equal("AB 12345678", reading.Suggestion?.ToString());
        Assert.Equal(0, reading.VariantsFailed);
    }

    [Fact]
    public async Task ContentPageReadThroughStdinSuggestsNothing()
    {
        using var room = new Room();
        if (Local(room) is not { } ocr) return;
        var text = await ocr.Read(await File.ReadAllBytesAsync(Fixture("content.png")));
        Assert.NotNull(text);
        var reading = SerialPolicy.Decide([text]);
        Assert.True(reading.IsContentPage);
        Assert.Equal(SerialStatus.Missing, reading.Status);
    }

    [Fact]
    public async Task BrokenInputFailsTheVariantInsteadOfThrowing()
    {
        using var room = new Room();
        if (Local(room) is not { } ocr) return;
        Assert.Null(await ocr.Read([0x89, 0x50, 0x4E, 0x47, 0, 0, 0]));
    }

    [Fact]
    public async Task TimeoutKillsTheReaderAndFailsTheVariant()
    {
        using var room = new Room();
        if (Local(room) is not { } ocr) return;
        var png = await File.ReadAllBytesAsync(Fixture("cover.png"));
        Assert.Null(await ocr.Read(png, TimeSpan.FromMilliseconds(1)));
    }
}
