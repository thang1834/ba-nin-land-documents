using System.ComponentModel;
using System.Diagnostics;
using System.Text;

namespace SmartDoc.Core;

/// <summary>
/// Bộ đọc chữ chạy ngoài tiến trình, nằm trong thư mục `ocr` cạnh app, chỉ nhận PNG. Ảnh đi qua stdin và thư mục làm việc
/// là chính thư mục `ocr`, nên đường dẫn có dấu của người dùng không bao giờ phải đi qua dòng lệnh.
/// </summary>
public sealed class TesseractOcr(string folder, string executable = "tesseract.exe")
{
    public static readonly TimeSpan DefaultTimeout = TimeSpan.FromSeconds(40);
    public static readonly string[] Arguments = ["stdin", "stdout", "--tessdata-dir", "tessdata", "-l", "eng+vie", "--psm", "11"];

    public string Folder { get; } = folder;
    public string Executable => Path.Combine(Folder, executable);
    public bool Available => File.Exists(Executable) && Directory.Exists(Path.Combine(Folder, "tessdata"));

    public static TesseractOcr Beside(string baseDirectory) => new(Path.Combine(baseDirectory, "ocr"));

    /// <summary>Chữ đọc được, hoặc null khi bộ đọc không có, lỗi hay quá giờ: biến thể đó tính là thiếu bằng chứng.</summary>
    public async Task<string?> Read(byte[] png, TimeSpan? timeout = null, CancellationToken cancel = default)
    {
        if (!Available) return null;
        var info = new ProcessStartInfo
        {
            FileName = Executable, WorkingDirectory = Folder, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        foreach (var argument in Arguments) info.ArgumentList.Add(argument);
        using var process = new Process { StartInfo = info };
        try { if (!process.Start()) return null; }
        catch (Exception error) when (error is Win32Exception or InvalidOperationException) { return null; }
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(timeout ?? DefaultTimeout);
        try
        {
            var output = process.StandardOutput.ReadToEndAsync(limit.Token);
            var errors = process.StandardError.ReadToEndAsync(limit.Token);
            await process.StandardInput.BaseStream.WriteAsync(png, limit.Token);
            process.StandardInput.Close();
            await process.WaitForExitAsync(limit.Token);
            var text = await output;
            await errors;
            return process.ExitCode == 0 ? text : null;
        }
        catch (Exception error) when (error is OperationCanceledException or IOException)
        {
            Stop(process);
            return null;
        }
    }

    private static void Stop(Process process)
    {
        try { process.Kill(true); }
        catch (Exception error) when (error is InvalidOperationException or Win32Exception) { }
    }
}
