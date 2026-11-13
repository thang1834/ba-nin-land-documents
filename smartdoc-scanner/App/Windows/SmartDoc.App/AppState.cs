using System.IO;
using System.Text.Json;
using SmartDoc.Core;

namespace SmartDoc.App;

/// <summary>Lô mở để xem từ thư mục hoặc ZIP. Nơi mở chỉ được đọc.</summary>
public sealed record OpenedLot(string Folder, string Name, BatchReport Report, bool Temporary);

/// <summary>Đúng phần người dùng đã yêu cầu lúc bấm. Hộp hỏi có thể mở lâu: thay đổi sau đó thuộc lần xuất sau.</summary>
public sealed record DayExportPlan(DateOnly Date, string Title, List<Batch> Lots, List<ExportArchive> Archives, string Destination);

public sealed class Settings
{
    public string? ExportFolder { get; set; }
    public string? CameraId { get; set; }
}

/// <summary>Dữ liệu của app. Không chạm tới giao diện, nên logic chọn nguồn và lập kế hoạch xuất tách khỏi cửa sổ.</summary>
public sealed class AppState
{
    private readonly string settingsPath;
    private Settings settings = new();

    public BatchStore Store { get; }
    public ImportLibrary Library { get; }
    public List<Batch> Batches { get; private set; } = [];
    public List<ImportedLot> ImportedLots { get; private set; } = [];
    public Dictionary<Guid, BatchReport> ImportedReports { get; } = [];
    public List<OpenedLot> Opened { get; } = [];
    public int DamagedCount { get; private set; }

    public SidebarItem? Selection { get; set; }
    public Guid? SelectedCase { get; set; }
    public string? SelectedReport { get; set; }
    public DocumentKind Kind { get; set; } = DocumentKind.GCN;

    public AppState(string? root = null)
    {
        var data = root ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SmartDocScanner");
        Directory.CreateDirectory(data);
        settingsPath = Path.Combine(data, "settings.json");
        if (File.Exists(settingsPath))
        {
            try { settings = JsonSerializer.Deserialize<Settings>(File.ReadAllBytes(settingsPath)) ?? new(); }
            catch (JsonException) { settings = new(); }
        }
        Store = new BatchStore(Path.Combine(data, "batches"));
        Library = new ImportLibrary(Path.Combine(data, "library"));
    }

    private void SaveSettings() => File.WriteAllBytes(settingsPath, JsonSerializer.SerializeToUtf8Bytes(settings));

    public string ExportFolder
    {
        get => settings.ExportFolder ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "SmartDoc");
        set { settings.ExportFolder = value; SaveSettings(); }
    }

    /// <summary>Camera người dùng đã chọn lần trước. Không có thì cửa sổ camera chờ người dùng chọn, không tự bật camera nào.</summary>
    public string? CameraId
    {
        get => settings.CameraId;
        set { settings.CameraId = value; SaveSettings(); }
    }

    public string InboxFolder => Path.Combine(ExportFolder, "Nhận file");

    public void Reload()
    {
        var (batches, damaged) = Store.LoadAll();
        Batches = batches;
        DamagedCount = damaged;
    }

    public void ReloadLibrary()
    {
        var (lots, damaged) = Library.LoadAll();
        ImportedLots = lots;
        DamagedCount += damaged;
        foreach (var gone in ImportedReports.Keys.Except(lots.Select(l => l.Id)).ToList()) ImportedReports.Remove(gone);
    }

    public List<DayGroup> DayGroups()
    {
        var sources = Batches.Select(b => new DaySource(new SidebarItem.Working(b.Id), b.Name, b.Cases.Count))
            .Concat(ImportedLots.Select(l => new DaySource(new SidebarItem.Imported(l.Id), l.Name, l.Files.Count)))
            .Concat(Opened.Select(l => new DaySource(new SidebarItem.Opened(l.Folder), l.Name, l.Report.Cases.Sum(c => c.FileNames.Count()) + l.Report.OtherFiles.Count)));
        return DayGroup.Group(sources);
    }

    public DayGroup? SelectedDay => DayGroups().FirstOrDefault(d => d.Sources.Any(s => s.Id == Selection));

    public Batch? CurrentBatch => Selection is SidebarItem.Working w ? Batches.FirstOrDefault(b => b.Id == w.Id) : null;

    public CaseRecord? CurrentCase => CurrentBatch?.Cases.FirstOrDefault(c => c.Id == SelectedCase);

    public CaseRecord? Record(Guid batchId, Guid caseId) => Batches.FirstOrDefault(b => b.Id == batchId)?.Cases.FirstOrDefault(c => c.Id == caseId);

    public BatchReport? Report(SidebarItem? source) => source switch
    {
        SidebarItem.Imported i => ImportedReports.GetValueOrDefault(i.Id),
        SidebarItem.Opened o => Opened.FirstOrDefault(l => l.Folder == o.Folder)?.Report,
        _ => null,
    };

    /// <summary>Hồ sơ đang chọn của lô đã nhập hoặc đã mở.</summary>
    public CaseReport? CurrentReportCase => Report(Selection)?.Cases.FirstOrDefault(c => c.Key == SelectedReport);

    /// <summary>Đọc lại báo cáo của một lô đã nhập, chạy ngoài luồng giao diện.</summary>
    public BatchReport LoadReport(Guid lotId)
    {
        var folder = Library.FilesFolder(lotId);
        Directory.CreateDirectory(folder);
        return BatchValidator.Validate(folder);
    }

    public Batch? DefaultBatch(DateOnly date) => Lots.DefaultBatch(Batches, date);

    public string NewBatchName(DateOnly date) => Lots.NewBatchName(Batches.Select(b => b.Name), date);

    public Batch EnsureTodayBatch()
    {
        if (CurrentBatch is { } current) return current;
        var today = DateOnly.FromDateTime(DateTime.Now);
        if (DefaultBatch(today) is { } existing) return existing;
        var created = Store.Create(Naming.BatchName(today));
        Reload();
        return created;
    }

    /// <summary>Chốt lô, phiên bản, file và thư mục đích ngay lúc bấm.</summary>
    public DayExportPlan? PlanDayExport(DayGroup day)
    {
        if (day.Date is not { } date) return null;
        var lots = new List<Batch>();
        var archives = new List<ExportArchive>();
        foreach (var source in day.Sources)
        {
            switch (source.Id)
            {
                case SidebarItem.Working w:
                    lots.AddRange(Batches.Where(b => b.Id == w.Id && b.Cases.Count > 0));
                    break;
                case SidebarItem.Imported i:
                    foreach (var lot in ImportedLots.Where(l => l.Id == i.Id))
                        archives.Add(new ExportArchive($"1{lot.Name}{lot.Id}", lot.Files.Select(f => Path.Combine(Library.FilesFolder(lot.Id), f.Name)).ToList()));
                    break;
                case SidebarItem.Opened o:
                    foreach (var lot in Opened.Where(l => l.Folder == o.Folder))
                    {
                        var names = lot.Report.Cases.SelectMany(c => c.FileNames).Concat(lot.Report.OtherFiles).Distinct().Order(StringComparer.Ordinal);
                        archives.Add(new ExportArchive($"2{lot.Name}{lot.Folder}", names.Select(n => Path.Combine(lot.Folder, n)).ToList()));
                    }
                    break;
            }
        }
        return new DayExportPlan(date, day.Title, lots, archives, ExportFolder);
    }

    public IEnumerable<SearchEntry> SearchEntries(SidebarItem source)
    {
        switch (source)
        {
            case SidebarItem.Working w:
                foreach (var batch in Batches.Where(b => b.Id == w.Id))
                    foreach (var record in batch.Cases.Where(c => c.SerialStatus.IsNamed() && c.ParsedSerial is not null))
                        foreach (var kind in Enum.GetValues<DocumentKind>().Where(k => record.Pages(k).Count > 0))
                            yield return SearchEntry.Of(Naming.FileName(record.ParsedSerial!, kind), null, record.Id);
                break;
            case SidebarItem.Imported i:
                foreach (var lot in ImportedLots.Where(l => l.Id == i.Id))
                    foreach (var file in lot.Files) yield return SearchEntry.Of(file.Name, file.OriginalName);
                break;
            case SidebarItem.Opened o:
                foreach (var lot in Opened.Where(l => l.Folder == o.Folder))
                    foreach (var name in lot.Report.Cases.SelectMany(c => c.FileNames).Concat(lot.Report.OtherFiles)) yield return SearchEntry.Of(name);
                break;
        }
    }

    public void Close(OpenedLot lot)
    {
        Opened.RemoveAll(l => l.Folder == lot.Folder);
        if (lot.Temporary) AtomicFile.TryDelete(lot.Folder);
    }
}
