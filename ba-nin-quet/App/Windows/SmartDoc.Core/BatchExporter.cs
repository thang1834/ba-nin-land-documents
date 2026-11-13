using System.IO.Compression;
using System.Text;

namespace SmartDoc.Core;

/// <summary>`KeptBackup`: bản xuất cũ chưa vào được Thùng rác, vẫn còn nguyên tại đây.</summary>
public sealed record ExportResult(string Folder, string Zip, int FileCount, string? KeptBackup = null);

public sealed class ExportCheck
{
    public List<string> Blockers { get; } = [];
    public List<string> Warnings { get; } = [];
    public HashSet<Guid> CasesToReview { get; } = [];
    public bool CanExport => Blockers.Count == 0;
}

public enum ExportConflict { Refuse, Replace }

/// <summary>PDF có sẵn của một lô đã nhập hoặc đã mở. Xuất ngày chép nguyên byte, không dựng lại.</summary>
public sealed record ExportArchive(string Id, IReadOnlyList<string> Files);

/// <summary>Trang không đọc được trong một lô của ngày. Giữ mã lô để mở đúng hồ sơ.</summary>
public sealed class UnreadableDayPage(Guid batchId, string file, int number) : Exception(SmartDocException.UnreadableExportPage(file, number).Message)
{
    public Guid BatchId { get; } = batchId;
    public string File { get; } = file;
    public int Number { get; } = number;
}

public static class BatchExporter
{
    /// <summary>Đưa file hoặc thư mục vào Thùng rác, trả true nếu xong. Lõi không tự xóa bản cũ: chưa có hàm này thì giữ lại.</summary>
    public static Func<string, bool>? Recycle { get; set; }

    /// <summary>Hồ sơ chưa có tên chặn xuất; thiếu GT chỉ cảnh báo.</summary>
    public static ExportCheck Check(Batch batch)
    {
        var result = new ExportCheck();
        void Review(IEnumerable<CaseRecord> cases, Func<int, string> message)
        {
            var list = cases.ToList();
            if (list.Count == 0) return;
            result.Blockers.Add(message(list.Count));
            result.CasesToReview.UnionWith(list.Select(c => c.Id));
        }
        if (batch.Cases.Count == 0) result.Blockers.Add("Lô chưa có hồ sơ.");
        Review(batch.Cases.Where(c => c.GcnPages.Count == 0), n => $"{n} hồ sơ cần bổ sung bìa GCN.");
        var covered = batch.Cases.Where(c => c.GcnPages.Count > 0).ToList();
        Review(covered.Where(c => c.SerialStatus == SerialStatus.Missing), n => $"{n} hồ sơ chưa có tên. Đối chiếu bìa và nhập số seri.");
        Review(covered.Where(c => c.SerialStatus == SerialStatus.Suggested), n => $"{n} hồ sơ chờ xác nhận tên. Đối chiếu số gợi ý với bìa.");
        Review(covered.Where(c => c.SerialStatus.IsNamed() && c.ParsedSerial is null), n => $"{n} hồ sơ thiếu số seri. Hãy nhập lại.");
        Review(batch.Cases.Where(c => c.ParsedSerial is not null).GroupBy(c => c.ParsedSerial!.Compact).Where(g => g.Count() > 1).SelectMany(g => g), _ => "Có số seri bị trùng.");
        // Có thể nhập tay ngay, không bắt buộc chờ; và hồ sơ được mở ra như các hồ sơ cần xem khác.
        Review(covered.Where(c => c.SerialStatus == SerialStatus.Pending), n => $"{n} hồ sơ đang đọc số seri. Chờ đọc xong, hoặc nhập số seri rồi Xác nhận.");
        var noGt = batch.Cases.Count(c => c.GtPages.Count == 0);
        if (noGt > 0) result.Warnings.Add($"{noGt} hồ sơ chưa có GT.");
        var oddGcn = batch.Cases.Count(c => c.GcnPages.Count > 0 && c.GcnPages.Count != 2);
        if (oddGcn > 0) result.Warnings.Add($"{oddGcn} hồ sơ có GCN khác 2 trang.");
        var oddGt = batch.Cases.Count(c => c.GtPages.Count % 2 != 0);
        if (oddGt > 0) result.Warnings.Add($"{oddGt} hồ sơ có GT số trang lẻ.");
        return result;
    }

    /// <summary>Dựng PDF của lô vào `folder`. Tên theo seri nên không trùng trong một lô đã qua kiểm tra.</summary>
    public static List<string> Render(Batch batch, BatchStore store, string folder)
    {
        var check = Check(batch);
        if (!check.CanExport) throw SmartDocException.ExportBlocked(string.Join(" ", check.Blockers));
        Directory.CreateDirectory(folder);
        var files = new List<string>();
        foreach (var record in batch.Cases)
        {
            if (record.ParsedSerial is not { } serial) continue;
            foreach (var kind in Enum.GetValues<DocumentKind>())
            {
                var pages = record.Pages(kind);
                if (pages.Count == 0) continue;
                var name = Naming.FileName(serial, kind);
                var target = Path.Combine(folder, name);
                PdfTools.Compose(pages.Select(p => PdfSource.Page(store.PagePath(batch.Id, p), p.Rotation)).ToList(), target,
                                 number => SmartDocException.UnreadableExportPage(name, number));
                files.Add(target);
            }
        }
        return files.OrderBy(Path.GetFileName, StringComparer.Ordinal).ToList();
    }

    /// <summary>Một lô không có ngày: thư mục và ZIP mang tên lô.</summary>
    public static ExportResult Export(Batch batch, BatchStore store, string destination, ExportConflict conflict = ExportConflict.Refuse, Action? publishFault = null)
    {
        var check = Check(batch);
        if (!check.CanExport) throw SmartDocException.ExportBlocked(string.Join(" ", check.Blockers));
        return Assemble(batch.Name, destination, conflict, publishFault, (staged, _) => Render(batch, store, staged));
    }

    /// <summary>
    /// Một thư mục và một ZIP mang tên ngày, gồm mọi lô còn hồ sơ và mọi PDF có sẵn của ngày đó. `batches` là bản chụp lúc
    /// bấm xuất. Công bố như Export, nên lỗi ở bất kỳ bước nào đều giữ nguyên bản xuất trước.
    /// </summary>
    public static ExportResult ExportDay(string name, IEnumerable<Batch> batches, IEnumerable<ExportArchive> archives, BatchStore store, string destination,
                                         ExportConflict conflict = ExportConflict.Refuse, Action? publishFault = null)
    {
        var lots = batches.Where(b => b.Cases.Count > 0).OrderBy(b => b.Name, StringComparer.Ordinal).ThenBy(b => b.Id).ToList();
        var sources = archives.Where(a => a.Files.Count > 0).OrderBy(a => a.Id, StringComparer.Ordinal).ToList();
        if (lots.Count == 0 && sources.Count == 0) throw SmartDocException.EmptyBatch();
        RefuseOverlap(name, sources, destination);
        foreach (var lot in lots)
        {
            var check = Check(lot);
            if (!check.CanExport) throw SmartDocException.ExportBlocked(string.Join(" ", check.Blockers));
        }
        return Assemble(name, destination, conflict, publishFault, (staged, working) =>
        {
            var folder = new FlatFolder(staged);
            for (var index = 0; index < lots.Count; index++)
            {
                try
                {
                    foreach (var file in Render(lots[index], store, Path.Combine(working, $"lot-{index}"))) folder.Add(file, moving: true);
                }
                catch (SmartDocException error) when (error.Is(nameof(SmartDocException.UnreadableExportPage)))
                {
                    throw new UnreadableDayPage(lots[index].Id, error.Argument!, error.Number);
                }
            }
            foreach (var source in sources)
                foreach (var file in source.Files.OrderBy(Path.GetFileName, StringComparer.Ordinal)) folder.Add(file);
            return folder.Files;
        });
    }

    private static string Resolve(string path)
    {
        var full = Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar);
        var info = new DirectoryInfo(full);
        return info.Exists && info.ResolveLinkTarget(true) is { } target ? target.FullName.TrimEnd(Path.DirectorySeparatorChar) : full;
    }

    private static bool Contains(string parent, string child) =>
        NameKey(child) == NameKey(parent) || NameKey(child).StartsWith(NameKey(parent) + Path.DirectorySeparatorChar, StringComparison.Ordinal);

    private static string NameKey(string name) => name.Normalize(NormalizationForm.FormC).ToLowerInvariant();

    /// <summary>Nguồn không được nằm chung với nơi sắp ghi: bản xuất sẽ lẫn vào nguồn, còn thay bản cũ sẽ đưa cả nguồn đi.</summary>
    private static void RefuseOverlap(string name, IEnumerable<ExportArchive> sources, string destination)
    {
        var output = Path.Combine(Resolve(destination), Naming.SanitizedBatchName(name));
        foreach (var folder in sources.SelectMany(s => s.Files).Select(f => Path.GetDirectoryName(f)!).Distinct().Order(StringComparer.Ordinal))
        {
            var source = Resolve(folder);
            if (Contains(source, Resolve(destination)) || Contains(output, source)) throw SmartDocException.ExportOverlapsSource(Path.GetFileName(source));
        }
    }

    /// <summary>Dựng ở thư mục tạm cạnh đích, nén, rồi mới công bố.</summary>
    private static ExportResult Assemble(string rawName, string destination, ExportConflict conflict, Action? fault, Func<string, string, List<string>> build)
    {
        Directory.CreateDirectory(destination);
        var name = Naming.SanitizedBatchName(rawName);
        var folder = Path.Combine(destination, name);
        var zip = Path.Combine(destination, name + ".zip");
        if (conflict == ExportConflict.Refuse) RefuseExisting(folder, zip);
        var working = Path.Combine(destination, $".export-{Guid.NewGuid():N}");
        var staged = Path.Combine(working, "output");
        Directory.CreateDirectory(staged);
        try
        {
            var files = build(staged, working);
            var zipTmp = Path.Combine(working, "out.zip.part");
            WriteZip(files, zipTmp, Path.GetFileName(zip));
            var kept = Publish(staged, zipTmp, folder, zip, destination, conflict, fault);
            return new ExportResult(folder, zip, files.Count, kept);
        }
        finally { AtomicFile.TryDelete(working); }
    }

    private static void RefuseExisting(string folder, string zip)
    {
        foreach (var target in new[] { folder, zip })
            if (Path.Exists(target)) throw SmartDocException.DestinationExists(Path.GetFileName(target));
    }

    private static void WriteZip(List<string> files, string target, string shownName)
    {
        try
        {
            using var stream = new FileStream(target, FileMode.CreateNew, FileAccess.Write, FileShare.None);
            using (var archive = new ZipArchive(stream, ZipArchiveMode.Create, leaveOpen: true, Encoding.UTF8))
                foreach (var file in files) archive.CreateEntryFromFile(file, Path.GetFileName(file).Normalize(NormalizationForm.FormC), CompressionLevel.NoCompression);
            stream.Flush(flushToDisk: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw AtomicFile.IsOutOfSpace(error) ? SmartDocException.StorageFull() : SmartDocException.OutputNotWritten(shownName);
        }
    }

    /// <summary>
    /// Công bố thư mục rồi ZIP. Lỗi ở bất kỳ bước nào: gỡ phần mới đã đặt và trả bản cũ về chỗ. Bản cũ có thể chứa file
    /// không do app tạo, nên chỉ rời đi khi đã vào Thùng rác; không thì giữ thư mục sao lưu và báo đường dẫn.
    /// </summary>
    private static string? Publish(string staged, string zipTmp, string folder, string zip, string destination, ExportConflict conflict, Action? fault)
    {
        var moved = new List<(string From, string Backup)>();
        var placed = new List<string>();
        var holding = Path.Combine(destination, $".old-{Guid.NewGuid():N}");
        static void Move(string from, string to)
        {
            if (Directory.Exists(from)) Directory.Move(from, to); else File.Move(from, to);
        }
        try
        {
            if (conflict == ExportConflict.Refuse) RefuseExisting(folder, zip);
            else
                foreach (var target in new[] { folder, zip })
                {
                    if (!Path.Exists(target)) continue;
                    Directory.CreateDirectory(holding);
                    var backup = Path.Combine(holding, Path.GetFileName(target));
                    Move(target, backup);
                    moved.Add((target, backup));
                }
            Directory.Move(staged, folder);
            placed.Add(folder);
            fault?.Invoke();
            File.Move(zipTmp, zip);
            placed.Add(zip);
        }
        catch
        {
            foreach (var path in placed) AtomicFile.TryDelete(path);
            var restored = true;
            foreach (var item in Enumerable.Reverse(moved))
            {
                try { Move(item.Backup, item.From); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException) { restored = false; }
            }
            if (!restored) throw SmartDocException.RollbackIncomplete(holding);
            if (moved.Count > 0) AtomicFile.TryDelete(holding);
            throw;
        }
        if (moved.Count == 0) return null;
        var recycled = true;
        foreach (var item in moved)
        {
            try { recycled &= Recycle?.Invoke(item.Backup) == true; }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { recycled = false; }
        }
        if (!recycled) return holding;
        AtomicFile.TryDelete(holding);
        return null;
    }

    /// <summary>Mọi PDF của ngày nằm phẳng trong một thư mục, kể cả khi chúng đến từ nhiều lô.</summary>
    private sealed class FlatFolder(string folder)
    {
        private readonly Dictionary<string, string> taken = [];

        public List<string> Files => taken.Values.OrderBy(Path.GetFileName, StringComparer.Ordinal).ToList();

        /// <summary>Cùng tên khác nội dung thì thêm ` (bản 2)`. Cùng cả nội dung thì giữ một bản. Bản đã chép được kiểm lại.</summary>
        public void Add(string source, bool moving = false)
        {
            var original = Path.GetFileName(source).Normalize(NormalizationForm.FormC);
            var info = new FileInfo(source);
            if (!info.Exists || info.LinkTarget is not null) throw SmartDocException.ExportSourceUnreadable(original);
            var name = original;
            var number = 1;
            while (taken.TryGetValue(NameKey(name), out var existing))
            {
                if (SameContent(existing, source)) return;
                number++;
                name = $"{Path.GetFileNameWithoutExtension(original)} (bản {number}){Path.GetExtension(original)}";
            }
            var target = Path.Combine(folder, name);
            try
            {
                if (moving) File.Move(source, target); else File.Copy(source, target);
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                throw AtomicFile.IsOutOfSpace(error) ? SmartDocException.StorageFull() : SmartDocException.OutputNotWritten(name);
            }
            if (!moving && !PdfTools.IsViewable(target))
            {
                AtomicFile.TryDelete(target);
                throw SmartDocException.ExportSourceUnreadable(original);
            }
            taken[NameKey(name)] = target;
        }

        private static bool SameContent(string first, string second) =>
            new FileInfo(first).Length == new FileInfo(second).Length && File.ReadAllBytes(first).AsSpan().SequenceEqual(File.ReadAllBytes(second));
    }
}
