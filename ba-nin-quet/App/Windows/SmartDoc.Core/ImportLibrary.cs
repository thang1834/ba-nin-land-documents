using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SmartDoc.Core;

public sealed record ImportedFile(string Name, string OriginalName, string Sha256, long Size);

public sealed class ImportedLot
{
    public Guid Id { get; init; } = Guid.NewGuid();
    public string Name { get; set; } = "";
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.Now;
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.Now;
    public List<ImportedFile> Files { get; set; } = [];
}

public sealed class ImportReport
{
    public int FilesAdded, Duplicates, Renamed, Unreadable, SkippedZips, SkippedFiles, SkippedFolders, LotsAdded, LotsUpdated;
    public List<Guid> LotIds { get; } = [];
    public string? Failure;
}

/// <summary>Dữ liệu cũ đã nhập: bản chép do app quản lý. `lots/&lt;id&gt;/lot.json` và `files/`. Nơi nhập chỉ được đọc.</summary>
public sealed class ImportLibrary(string root)
{
    public const string LooseLotName = "PDF rời";

    /// <summary>Chỉ dùng trong test. Điểm: beforeManifest, renameBeforeManifest, renameAfterManifest.</summary>
    public Action<string>? Fault { get; set; }

    private readonly Lock gate = new();
    private readonly Dictionary<Guid, ImportedLot> lots = [];
    private string LotsDir => Path.Combine(root, "lots");
    private string StagingDir => Path.Combine(root, ".staging");
    private string LotDir(Guid id) => Path.Combine(LotsDir, id.ToString("D"));
    private string Manifest(Guid id) => Path.Combine(LotDir(id), "lot.json");
    public string FilesFolder(Guid id) => Path.Combine(LotDir(id), "files");

    private static string NameKey(string name) => name.Normalize(NormalizationForm.FormC).ToLowerInvariant();
    private static string LotKey(string name) => NameKey(name);
    private static string Key(string sha, string name) => sha + "|" + NameKey(name);

    /// <summary>Một file được nhận ra theo cả tên gốc lẫn tên đã sửa.</summary>
    private static IEnumerable<string> Keys(ImportedFile file) => [Key(file.Sha256, file.OriginalName), Key(file.Sha256, file.Name)];

    private static bool IsSafeName(string name) =>
        name.Length > 0 && !name.StartsWith('.') && name.IndexOfAny(['/', '\\', ':', '\0']) < 0 && name.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);

    private static string Sha(string path)
    {
        using var stream = File.OpenRead(path);
        return Convert.ToHexStringLower(SHA256.HashData(stream));
    }

    private void Save(ImportedLot lot) => AtomicFile.Write(JsonSerializer.SerializeToUtf8Bytes(lot, BatchStore.Json), Manifest(lot.Id));

    /// <summary>Đọc thư viện, dọn phần dở của lần chạy trước. Tên không có trong manifest bị bỏ, file vẫn còn ở tên kia.</summary>
    public (List<ImportedLot> Lots, int Damaged) LoadAll()
    {
        lock (gate)
        {
            lots.Clear();
            var damaged = 0;
            Directory.CreateDirectory(LotsDir);
            Directory.CreateDirectory(StagingDir);
            foreach (var item in Directory.GetFileSystemEntries(StagingDir)) AtomicFile.TryDelete(item);
            foreach (var dir in Directory.GetDirectories(LotsDir))
            {
                if (!Guid.TryParse(Path.GetFileName(dir), out var id)) continue;
                if (!File.Exists(Manifest(id))) { AtomicFile.TryDelete(dir); continue; }
                ImportedLot? lot;
                try { lot = JsonSerializer.Deserialize<ImportedLot>(File.ReadAllBytes(Manifest(id)), BatchStore.Json); }
                catch (JsonException) { lot = null; }
                if (lot is null || lot.Id != id || !lot.Files.All(f => IsSafeName(f.Name)) || lot.Files.Select(f => NameKey(f.Name)).Distinct().Count() != lot.Files.Count)
                {
                    damaged++;
                    continue;
                }
                var folder = FilesFolder(id);
                var listed = lot.Files.Select(f => NameKey(f.Name)).ToHashSet();
                if (Directory.Exists(folder))
                    foreach (var file in Directory.GetFiles(folder))
                        if (!listed.Contains(NameKey(Path.GetFileName(file)))) AtomicFile.TryDelete(file);
                lot.Files.RemoveAll(f => !File.Exists(Path.Combine(folder, f.Name)));
                lots[id] = lot;
            }
            return (Sorted, damaged);
        }
    }

    private List<ImportedLot> Sorted => lots.Values.OrderBy(l => l.Name, StringComparer.CurrentCulture).ToList();

    private sealed record Staged(string Path, string OriginalName, string Sha256, long Size);
    private sealed record Source(string LotName, List<string> Files);

    /// <summary>Trùng xét trong từng lô: hai lô khác tên có thể cùng một GT, mỗi lô phải mở được bản của mình.</summary>
    private Dictionary<string, HashSet<string>> KnownKeys()
    {
        var known = new Dictionary<string, HashSet<string>>();
        foreach (var lot in lots.Values)
        {
            if (!known.TryGetValue(LotKey(lot.Name), out var set)) known[LotKey(lot.Name)] = set = [];
            set.UnionWith(lot.Files.SelectMany(Keys));
        }
        return known;
    }

    private bool IsRenamedSource(List<Staged> staged, string lotName, HashSet<string> planned)
    {
        if (lots.Values.Any(l => LotKey(l.Name) == LotKey(lotName))) return false;
        var others = lots.Values.Where(l => !planned.Contains(LotKey(l.Name))).ToList();
        var incoming = staged.Select(s => Key(s.Sha256, s.OriginalName)).ToHashSet();
        if (others.Any(l => l.Files.Count == incoming.Count && incoming.IsSubsetOf(l.Files.SelectMany(Keys)))) return true;
        // Bản xuất cả ngày gộp nhiều lô và có thể thêm ` (bản 2)`, nên chỉ nội dung mới so được.
        if (Naming.BatchDate(lotName) is not { } date) return false;
        var sameDay = others.Where(l => Naming.BatchDate(l.Name) == date).SelectMany(l => l.Files).Select(f => f.Sha256).ToHashSet();
        return sameDay.Count > 0 && staged.All(s => sameDay.Contains(s.Sha256));
    }

    private void Commit(List<Staged> staged, string lotName, ImportReport report)
    {
        var existing = lots.Values.FirstOrDefault(l => LotKey(l.Name) == LotKey(lotName));
        var lot = existing ?? new ImportedLot { Name = lotName };
        var folder = FilesFolder(lot.Id);
        var taken = lot.Files.Select(f => NameKey(f.Name)).ToHashSet();
        var files = lot.Files.ToList();
        var moved = new List<string>();
        var renamed = 0;
        try
        {
            Directory.CreateDirectory(folder);
            foreach (var item in staged)
            {
                var name = item.OriginalName;
                var suffix = 2;
                while (taken.Contains(NameKey(name)))
                    name = $"{Path.GetFileNameWithoutExtension(item.OriginalName)} (bản {suffix++}){Path.GetExtension(item.OriginalName)}";
                if (name != item.OriginalName) renamed++;
                taken.Add(NameKey(name));
                var target = Path.Combine(folder, name);
                File.Move(item.Path, target);
                moved.Add(target);
                files.Add(new ImportedFile(name, item.OriginalName, item.Sha256, item.Size));
            }
            Fault?.Invoke("beforeManifest");
            lot.Files = files;
            lot.UpdatedAt = DateTimeOffset.Now;
            Save(lot);
        }
        catch
        {
            foreach (var path in moved) AtomicFile.TryDelete(path);
            if (existing is null) AtomicFile.TryDelete(LotDir(lot.Id));
            else lot.Files = existing.Files;
            throw;
        }
        lots[lot.Id] = lot;
        report.FilesAdded += staged.Count;
        report.Renamed += renamed;
        if (!report.LotIds.Contains(lot.Id))
        {
            report.LotIds.Add(lot.Id);
            if (existing is null) report.LotsAdded++; else report.LotsUpdated++;
        }
    }

    /// <summary>`keepName`: người dùng đã chọn đúng lô này, nên giữ tên đó, và cả lô phải vào được: PDF nào không đọc được thì không chốt gì.</summary>
    private void ImportSource(Source source, HashSet<string> planned, Dictionary<string, HashSet<string>> known, ImportReport report, bool keepName = false)
    {
        var work = Path.Combine(StagingDir, Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(work);
        try
        {
            var lotKey = LotKey(source.LotName);
            if (!known.TryGetValue(lotKey, out var seen)) known[lotKey] = seen = [];
            var staged = new List<Staged>();
            foreach (var path in source.Files)
            {
                var target = Path.Combine(work, Guid.NewGuid().ToString("N") + ".pdf");
                var name = Path.GetFileName(path).Normalize(NormalizationForm.FormC);
                try { File.Copy(path, target); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    if (AtomicFile.IsOutOfSpace(error)) throw SmartDocException.StorageFull();
                    report.Unreadable++;
                    if (keepName) throw SmartDocException.RepairSourceIncomplete(name);
                    continue;
                }
                var sha = Sha(target);
                if (seen.Contains(Key(sha, name))) { report.Duplicates++; File.Delete(target); }
                else if (PdfTools.IsViewable(target))
                {
                    seen.Add(Key(sha, name));
                    staged.Add(new Staged(target, name, sha, new FileInfo(target).Length));
                }
                else
                {
                    report.Unreadable++;
                    File.Delete(target);
                    if (keepName) throw SmartDocException.RepairSourceIncomplete(name);
                }
            }
            if (staged.Count == 0) return;
            if (!keepName && IsRenamedSource(staged, source.LotName, planned)) { report.Duplicates += staged.Count; return; }
            try { Commit(staged, source.LotName, report); }
            catch
            {
                foreach (var item in staged) seen.Remove(Key(item.Sha256, item.OriginalName));
                throw;
            }
        }
        finally { AtomicFile.TryDelete(work); }
    }

    private static bool IsPdf(string path) => path.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);
    /// <summary>Liên kết tượng trưng hoặc junction. File chỉ-trên-đám-mây của OneDrive không tính.</summary>
    private static bool IsLink(string path) => new FileInfo(path).LinkTarget is not null;
    private static bool IsHidden(string path) => Path.GetFileName(path).StartsWith('.');

    public const int MaxZipEntries = 2_000;
    public const long MaxZipEntryBytes = 200L * 1024 * 1024;
    public const long MaxZipTotalBytes = 8L * 1024 * 1024 * 1024;

    /// <summary>Chép theo số byte đọc được thật và kiểm CRC: số ghi trong ZIP có thể sai.</summary>
    private static long CopyChecked(ZipArchiveEntry entry, string target, long remaining)
    {
        using var input = entry.Open();
        using var output = new FileStream(target, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        var buffer = new byte[1 << 16];
        long total = 0;
        var crc = 0xFFFF_FFFFu;
        for (int count; (count = input.Read(buffer)) > 0;)
        {
            total += count;
            if (total > MaxZipEntryBytes) throw new InvalidDataException("PDF trong ZIP quá lớn.");
            if (total > remaining) throw new InvalidDataException("ZIP giải nén ra quá lớn.");
            crc = Crc32(crc, buffer.AsSpan(0, count));
            output.Write(buffer, 0, count);
        }
        if (total != entry.Length) throw new InvalidDataException("Kích thước dữ liệu trong ZIP không khớp.");
        if ((crc ^ 0xFFFF_FFFFu) != entry.Crc32) throw new InvalidDataException("Dữ liệu trong ZIP bị hỏng.");
        return total;
    }

    private static readonly uint[] CrcTable = Enumerable.Range(0, 256).Select(n =>
    {
        var value = (uint)n;
        for (var bit = 0; bit < 8; bit++) value = (value & 1) != 0 ? 0xEDB88320u ^ (value >> 1) : value >> 1;
        return value;
    }).ToArray();

    private static uint Crc32(uint crc, ReadOnlySpan<byte> data)
    {
        foreach (var value in data) crc = CrcTable[(crc ^ value) & 0xff] ^ (crc >> 8);
        return crc;
    }

    /// <summary>Giải nén PDF của ZIP vào thư mục làm việc. Bỏ đường dẫn không an toàn và file rác, phẳng hóa theo tên.</summary>
    public static List<string> ExtractPdfs(string zip, string folder, ImportReport? report = null)
    {
        Directory.CreateDirectory(folder);
        var files = new List<string>();
        var taken = new HashSet<string>();
        using var archive = ZipFile.OpenRead(zip);
        if (archive.Entries.Count > MaxZipEntries) throw new InvalidDataException("ZIP có quá nhiều file.");
        var remaining = MaxZipTotalBytes;
        foreach (var entry in archive.Entries)
        {
            var path = entry.FullName.Replace('\\', '/');
            if (path.EndsWith('/')) continue;
            var name = path.Split('/').Last();
            if (path.Split('/').Contains("..") || path.StartsWith('/') || path.StartsWith("__MACOSX/", StringComparison.Ordinal) || name.StartsWith('.') || !IsPdf(name) || !IsSafeName(name))
            {
                if (report is not null) report.SkippedFiles++;
                continue;
            }
            if (!taken.Add(NameKey(name))) throw new InvalidDataException("ZIP có hai file trùng tên.");
            // Zip Slip guard tường minh (CodeQL): đích chuẩn hóa phải nằm ngay trong thư mục giải nén,
            // kể cả khi tên đã phẳng hóa/IsSafeName ở trên thay đổi sau này.
            var folderFull = Path.GetFullPath(folder);
            var target = Path.GetFullPath(Path.Combine(folderFull, name));
            if (!target.StartsWith(folderFull.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            {
                if (report is not null) report.SkippedFiles++;
                continue;
            }
            remaining -= CopyChecked(entry, target, remaining);
            files.Add(target);
        }
        return files;
    }

    /// <summary>Nhập một thư mục: mỗi thư mục con và ZIP là một lô; PDF nằm thẳng trong thư mục cũng thành lô.</summary>
    public ImportReport ImportFolder(string folder)
    {
        lock (gate)
        {
            LoadAll();
            var report = new ImportReport();
            var work = Path.Combine(StagingDir, Guid.NewGuid().ToString("N") + "-zip");
            try
            {
                var sources = new List<Source>();
                foreach (var sub in Directory.GetDirectories(folder).OrderBy(p => p, StringComparer.CurrentCulture))
                {
                    if (IsHidden(sub) || IsLink(sub)) continue;
                    var pdfs = Directory.GetFiles(sub).Where(p => IsPdf(p) && !IsLink(p) && !IsHidden(p)).ToList();
                    if (pdfs.Count == 0) report.SkippedFolders++;
                    else sources.Add(new Source(Naming.SanitizedBatchName(Path.GetFileName(sub)), pdfs));
                }
                var zips = Directory.GetFiles(folder).Where(p => p.EndsWith(".zip", StringComparison.OrdinalIgnoreCase) && !IsHidden(p) && !IsLink(p)).Order(StringComparer.CurrentCulture).ToList();
                var top = Directory.GetFiles(folder).Where(p => IsPdf(p) && !IsLink(p) && !IsHidden(p)).ToList();
                foreach (var zip in zips)
                {
                    try
                    {
                        var files = ExtractPdfs(zip, Path.Combine(work, Guid.NewGuid().ToString("N")), report);
                        if (files.Count == 0) report.SkippedZips++;
                        else sources.Add(new Source(Naming.SanitizedBatchName(Path.GetFileNameWithoutExtension(zip)), files));
                    }
                    catch (Exception error) when (error is InvalidDataException or IOException) { report.SkippedZips++; }
                }
                if (top.Count > 0)
                    sources.Add(new Source(sources.Count == 0 ? Naming.SanitizedBatchName(Path.GetFileName(folder.TrimEnd(Path.DirectorySeparatorChar))) : LooseLotName, top));
                var known = KnownKeys();
                var planned = sources.Select(s => LotKey(s.LotName)).ToHashSet();
                foreach (var source in sources)
                {
                    try { ImportSource(source, planned, known, report); }
                    catch (Exception error) when (error is IOException or SmartDocException or UnauthorizedAccessException)
                    {
                        report.Failure = AtomicFile.IsOutOfSpace(error) ? SmartDocException.StorageFull().Message : error.Message;
                        break;
                    }
                }
                return report;
            }
            finally { AtomicFile.TryDelete(work); }
        }
    }

    /// <summary>
    /// Đổi tên trong một lô đã nhập. Nội dung và tên gốc giữ nguyên, nên nhập lại nguồn cũ vẫn nhận ra file đã có.
    /// Tạo tên mới, chốt manifest, rồi mới bỏ tên cũ: dừng ở bước nào `LoadAll` cũng đưa về đúng manifest đang ghi.
    /// </summary>
    public ImportedLot RenameFiles(Guid lotId, IReadOnlyList<FileRename> renames)
    {
        lock (gate)
        {
            LoadAll();
            if (!lots.TryGetValue(lotId, out var lot)) throw SmartDocException.DamagedManifest();
            var taken = lot.Files.Select(f => NameKey(f.Name)).ToHashSet();
            taken.ExceptWith(renames.Select(r => NameKey(r.Current)));
            foreach (var rename in renames)
            {
                if (lot.Files.All(f => f.Name != rename.Current)) throw SmartDocException.RenameSourceMissing(rename.Current);
                if (!IsSafeName(rename.Proposed) || !taken.Add(NameKey(rename.Proposed))) throw SmartDocException.RenameConflict(rename.Proposed);
            }
            var folder = FilesFolder(lotId);
            var linked = new List<(string Old, string New)>();
            var recased = new List<(string Old, string New)>();
            var before = lot.Files;
            try
            {
                foreach (var rename in renames)
                {
                    var (old, fresh) = (Path.Combine(folder, rename.Current), Path.Combine(folder, rename.Proposed));
                    if (NameKey(rename.Current) == NameKey(rename.Proposed) && File.Exists(fresh))
                    {
                        // Ổ không phân biệt hoa thường: hai tên là một file, không tạo được tên thứ hai.
                        File.Move(old, fresh, overwrite: false);
                        recased.Add((old, fresh));
                    }
                    else if (AtomicFile.AddName(old, fresh)) linked.Add((old, fresh));
                    else throw SmartDocException.RenameConflict(rename.Proposed);
                }
                Fault?.Invoke("renameBeforeManifest");
                var names = renames.ToDictionary(r => r.Current, r => r.Proposed);
                lot.Files = lot.Files.Select(f => names.TryGetValue(f.Name, out var name) ? f with { Name = name } : f).ToList();
                lot.UpdatedAt = DateTimeOffset.Now;
                Save(lot);
            }
            catch
            {
                lot.Files = before;
                foreach (var item in linked) AtomicFile.TryDelete(item.New);
                foreach (var item in recased) { try { File.Move(item.New, item.Old); } catch (IOException) { } }
                throw;
            }
            Fault?.Invoke("renameAfterManifest");
            foreach (var item in linked) AtomicFile.TryDelete(item.Old);
            return lot;
        }
    }

    /// <summary>
    /// Lưu lô đang mở từ thư mục hoặc ZIP vào thư viện rồi đổi tên trên bản đó. Nơi mở chỉ được đọc. Tên đích được kiểm
    /// trước khi chép. Đổi tên lỗi thì bỏ đúng phần vừa chép; tên đã chốt thì giữ.
    /// </summary>
    public ImportedLot SaveOpenedLot(string folder, string name, IReadOnlyList<FileRename> renames)
    {
        lock (gate)
        {
            LoadAll();
            var lotName = Naming.SanitizedBatchName(name);
            var key = LotKey(lotName);
            var shown = Directory.GetFiles(folder).Where(IsPdf).ToList();
            var usable = shown.Where(p => !IsLink(p) && !IsHidden(p)).ToList();
            if (shown.Except(usable).FirstOrDefault() is { } left) throw SmartDocException.RepairSourceIncomplete(Path.GetFileName(left));
            var known = KnownKeys();
            var wanted = renames.Select(rename =>
            {
                var file = Path.Combine(folder, rename.Current);
                if (!File.Exists(file)) throw SmartDocException.RenameSourceMissing(rename.Current);
                return (Rename: rename, Current: NameKey(rename.Current), Proposed: NameKey(rename.Proposed), Sha: Sha(file));
            }).ToList();
            var existing = lots.Values.FirstOrDefault(l => LotKey(l.Name) == key);
            var earlier = existing?.Files.ToList();
            var neighbours = usable.Select(p => NameKey(Path.GetFileName(p))).ToHashSet();
            foreach (var item in wanted)
            {
                if (item.Proposed != item.Current && neighbours.Contains(item.Proposed)) throw SmartDocException.RenameConflict(item.Rename.Proposed);
                var held = existing?.Files.FirstOrDefault(f => NameKey(f.Name) == item.Proposed);
                if (held is null) continue;
                if (held.Sha256 != item.Sha) throw SmartDocException.RenameConflict(item.Rename.Proposed);
                if (!known.TryGetValue(key, out var set)) known[key] = set = [];
                set.Add(Key(item.Sha, item.Rename.Current));
            }
            ImportSource(new Source(lotName, usable), [key], known, new ImportReport(), keepName: true);
            ImportedFile? Match((FileRename Rename, string Current, string Proposed, string Sha) item, ImportedLot lot) =>
                lot.Files.FirstOrDefault(f => f.Sha256 == item.Sha && new[] { NameKey(f.OriginalName), NameKey(f.Name) }.Any(n => n == item.Current || n == item.Proposed));
            var saved = lots.Values.FirstOrDefault(l => LotKey(l.Name) == key);
            if (saved is null || wanted.Any(item => Match(item, saved) is null)) throw SmartDocException.RenameSourceMissing(renames.FirstOrDefault()?.Current ?? name);
            var pending = wanted.Where(item => Match(item, saved)!.Name != item.Rename.Proposed)
                .Select(item => item.Rename with { Current = Match(item, saved)!.Name }).ToList();
            if (pending.Count == 0) return saved;
            var snapshot = saved.Files.ToList();
            try { return RenameFiles(saved.Id, pending); }
            catch
            {
                if (lots.TryGetValue(saved.Id, out var now) && now.Files.SequenceEqual(snapshot)) UndoAdditions(now, snapshot, earlier);
                throw;
            }
        }
    }

    /// <summary>Ghi manifest trước rồi mới xóa: dừng giữa chừng thì `LoadAll` dọn nốt.</summary>
    private void UndoAdditions(ImportedLot lot, List<ImportedFile> current, List<ImportedFile>? earlier)
    {
        if (earlier is null)
        {
            AtomicFile.TryDelete(LotDir(lot.Id));
            lots.Remove(lot.Id);
            return;
        }
        lot.Files = earlier;
        try { Save(lot); }
        catch (IOException) { lot.Files = current; return; }
        var kept = earlier.Select(f => NameKey(f.Name)).ToHashSet();
        foreach (var file in current)
            if (!kept.Contains(NameKey(file.Name))) AtomicFile.TryDelete(Path.Combine(FilesFolder(lot.Id), file.Name));
    }
}
