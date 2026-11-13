using System.Security.Cryptography;

namespace SmartDoc.Core;

public enum InboxIntake { Accepted, Busy, WaitForChange }

/// <summary>
/// Theo dõi thư mục nhận bằng cách quét định kỳ. File được xử lý khi hai lượt liền có cùng dấu và chỉ xóa sau khi lưu xong,
/// đúng bản đã lưu: file mới vào cùng tên trong lúc đó được giữ lại.
/// </summary>
public sealed class InboxScanner(string folder)
{
    private static readonly string[] Types = [".pdf", ".jpg", ".jpeg", ".png", ".heic"];
    private readonly Dictionary<string, (long Size, DateTime Written)> seen = [];
    private readonly Dictionary<string, (long Size, DateTime Written)> settled = [];

    public string Folder { get; } = folder;

    public static string Version(string path)
    {
        using var stream = File.OpenRead(path);
        return Convert.ToHexStringLower(SHA256.HashData(stream));
    }

    /// <summary>Một lượt quét. `handler` nhận đường dẫn và phiên bản của file đã ổn định.</summary>
    public void Poll(Func<string, string, InboxIntake> handler)
    {
        if (!Directory.Exists(Folder)) return;
        var items = Directory.GetFiles(Folder).Where(p => Types.Contains(Path.GetExtension(p).ToLowerInvariant()) && !Path.GetFileName(p).StartsWith('.'))
            .Order(StringComparer.Ordinal).ToList();
        foreach (var gone in settled.Keys.Except(items).ToList()) settled.Remove(gone);
        foreach (var gone in seen.Keys.Except(items).ToList()) seen.Remove(gone);
        foreach (var path in items)
        {
            var info = new FileInfo(path);
            var stamp = (info.Length, info.LastWriteTimeUtc);
            if (settled.TryGetValue(path, out var done) && done == stamp) continue;
            if (stamp.Length == 0 || !seen.TryGetValue(path, out var last) || last != stamp)
            {
                seen[path] = stamp;
                continue;
            }
            string version;
            try { version = Version(path); }
            catch (IOException) { continue; }
            switch (handler(path, version))
            {
                case InboxIntake.Accepted or InboxIntake.WaitForChange:
                    settled[path] = stamp;
                    seen.Remove(path);
                    break;
                case InboxIntake.Busy: break;
            }
        }
    }

    /// <summary>Chỉ xóa đúng bản đã lưu. Đổi tên trước rồi mới kiểm, nên file mới vào giữa hai bước không bị mất.</summary>
    public static void RemoveIfUnchanged(string path, string version)
    {
        try
        {
            if (!File.Exists(path) || Version(path) != version) return;
            var claim = Path.Combine(Path.GetDirectoryName(path)!, $".smartdoc-{Guid.NewGuid():N}");
            File.Move(path, claim);
            if (Version(claim) == version) { File.Delete(claim); return; }
            var stem = Path.GetFileNameWithoutExtension(path);
            for (var number = 1; number < 100; number++)
            {
                var name = number == 1 ? path : Path.Combine(Path.GetDirectoryName(path)!, $"{stem} {number}{Path.GetExtension(path)}");
                if (File.Exists(name)) continue;
                File.Move(claim, name);
                return;
            }
        }
        catch (IOException) { }
    }
}
