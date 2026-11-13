using System.Runtime.InteropServices;

namespace SmartDoc.Core;

/// <summary>Ghi file bền vững: xả xuống ổ rồi mới đổi tên.</summary>
public static partial class AtomicFile
{
    /// <summary>Cùng thư mục với file đích, để bước đổi tên là nguyên tử.</summary>
    public static string TemporaryFor(string path) => Path.Combine(Path.GetDirectoryName(path)!, $".{Path.GetFileName(path)}.{Guid.NewGuid():N}.tmp");

    public static void Write(byte[] data, string path)
    {
        var tmp = TemporaryFor(path);
        try
        {
            using (var stream = new FileStream(tmp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                stream.Write(data);
                stream.Flush(flushToDisk: true);
            }
            File.Move(tmp, path, overwrite: true);
        }
        catch (Exception error)
        {
            TryDelete(tmp);
            if (IsOutOfSpace(error)) throw SmartDocException.StorageFull();
            throw;
        }
    }

    public static void TryDelete(string path)
    {
        try { if (File.Exists(path)) File.Delete(path); else if (Directory.Exists(path)) Directory.Delete(path, true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    /// <summary>ERROR_DISK_FULL, ERROR_HANDLE_DISK_FULL trên Windows; ENOSPC, EDQUOT nơi khác.</summary>
    public static bool IsOutOfSpace(Exception error)
    {
        for (var item = error; item is not null; item = item.InnerException)
        {
            if (item is SmartDocException smart && smart.Is(nameof(SmartDocException.StorageFull))) return true;
            if (item is IOException)
            {
                var code = item.HResult & 0xFFFF;
                if (code is 39 or 112 or 28 or 69) return true;
            }
        }
        return false;
    }

    [LibraryImport("kernel32.dll", EntryPoint = "CreateHardLinkW", StringMarshalling = StringMarshalling.Utf16, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool CreateHardLinkWindows(string newName, string existing, IntPtr attributes);

    [LibraryImport("libc", EntryPoint = "link", StringMarshalling = StringMarshalling.Utf8, SetLastError = true)]
    private static partial int LinkUnix(string existing, string newName);

    /// <summary>Tạo thêm một tên cho cùng file. Ổ không hỗ trợ thì chép; đích đã có thì trả false.</summary>
    public static bool AddName(string existing, string newName)
    {
        if (File.Exists(newName)) return false;
        var linked = OperatingSystem.IsWindows() ? CreateHardLinkWindows(newName, existing, IntPtr.Zero) : LinkUnix(existing, newName) == 0;
        if (!linked) File.Copy(existing, newName, overwrite: false);
        return true;
    }
}
