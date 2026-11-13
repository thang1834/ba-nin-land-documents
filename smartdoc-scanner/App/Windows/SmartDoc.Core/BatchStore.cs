using System.Text.Json;
using System.Text.Json.Serialization;

namespace SmartDoc.Core;

public sealed record ScanCommit(Batch Batch, Guid CaseId, bool NeedsReading);

/// <summary>Kho lô đang làm. Mỗi lô một thư mục: `batch.json` và `pages/`. Ghi manifest là bước chốt.</summary>
public sealed class BatchStore
{
    internal static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        WriteIndented = true,
        Converters = { new JsonStringEnumConverter(JsonNamingPolicy.CamelCase) },
    };

    private readonly string root;
    private readonly Lock gate = new();

    public BatchStore(string root)
    {
        this.root = root;
        Directory.CreateDirectory(root);
    }

    private string Folder(Guid id) => Path.Combine(root, id.ToString("D"));
    private string Manifest(Guid id) => Path.Combine(Folder(id), "batch.json");
    private string PagesFolder(Guid id) => Path.Combine(Folder(id), "pages");

    public string PagePath(Guid batchId, PageRecord page) => Path.Combine(PagesFolder(batchId), page.File);

    private Batch Load(Guid id)
    {
        if (!File.Exists(Manifest(id))) throw SmartDocException.BatchNotFound();
        return JsonSerializer.Deserialize<Batch>(File.ReadAllBytes(Manifest(id)), Json) ?? throw SmartDocException.DamagedManifest();
    }

    private void Commit(Batch batch)
    {
        batch.Revision++;
        batch.UpdatedAt = DateTimeOffset.Now;
        AtomicFile.Write(JsonSerializer.SerializeToUtf8Bytes(batch, Json), Manifest(batch.Id));
    }

    /// <summary>Đọc mọi lô, dọn trang không còn trong manifest của lần chạy dở. Lô hỏng được đếm, không bị xóa.</summary>
    public (List<Batch> Batches, int Damaged) LoadAll()
    {
        lock (gate)
        {
            var batches = new List<Batch>();
            var damaged = 0;
            foreach (var dir in Directory.GetDirectories(root))
            {
                if (!Guid.TryParse(Path.GetFileName(dir), out var id)) continue;
                try
                {
                    var batch = Load(id);
                    var known = batch.Cases.SelectMany(c => c.GcnPages.Concat(c.GtPages)).Select(p => p.File).ToHashSet(StringComparer.OrdinalIgnoreCase);
                    if (Directory.Exists(PagesFolder(id)))
                        foreach (var file in Directory.GetFiles(PagesFolder(id)))
                            if (!known.Contains(Path.GetFileName(file))) AtomicFile.TryDelete(file);
                    batches.Add(batch);
                }
                catch (Exception error) when (error is JsonException or IOException or SmartDocException) { damaged++; }
            }
            return (batches.OrderByDescending(b => b.CreatedAt).ToList(), damaged);
        }
    }

    public Batch Get(Guid id) { lock (gate) return Load(id); }

    public Batch Create(string name)
    {
        lock (gate)
        {
            var batch = new Batch { Name = Naming.SanitizedBatchName(name) };
            Directory.CreateDirectory(PagesFolder(batch.Id));
            Commit(batch);
            return batch;
        }
    }

    private List<PageRecord> Stage(Batch batch, IEnumerable<PagePayload> pages)
    {
        var records = new List<PageRecord>();
        foreach (var page in pages)
        {
            var record = new PageRecord { File = $"{Guid.NewGuid():N}.{page.Extension}", Width = page.Width, Height = page.Height };
            AtomicFile.Write(page.Data, Path.Combine(PagesFolder(batch.Id), record.File));
            records.Add(record);
        }
        return records;
    }

    /// <summary>Lưu trang vào đúng đích. File được ghi trước, manifest chốt sau; hỏng giữa chừng thì lần mở sau dọn file thừa.</summary>
    public ScanCommit Commit(IReadOnlyList<PagePayload> pages, ScanTarget target)
    {
        lock (gate)
        {
            if (pages.Count == 0) throw SmartDocException.NoScanData();
            var batch = Load(target.BatchId);
            var staged = Stage(batch, pages);
            CaseRecord record;
            var needsReading = false;
            switch (target)
            {
                case ScanTarget.NewCase:
                    record = new CaseRecord { GcnPages = staged };
                    batch.Cases.Add(record);
                    needsReading = true;
                    break;
                case ScanTarget.NewCaseFromGT:
                    record = new CaseRecord { GtPages = staged, SerialStatus = SerialStatus.Missing };
                    batch.Cases.Add(record);
                    break;
                case ScanTarget.Gt gt:
                    record = Find(batch, gt.CaseId);
                    record.GtPages.AddRange(staged);
                    break;
                case ScanTarget.Gcn gcn:
                    record = Find(batch, gcn.CaseId);
                    var first = record.GcnPages.Count == 0;
                    record.GcnPages.AddRange(staged);
                    record.GcnVersion++;
                    if (first && !record.SerialStatus.IsNamed()) record.SerialStatus = SerialStatus.Pending;
                    needsReading = record.SerialStatus == SerialStatus.Pending;
                    break;
                default: throw SmartDocException.NoScanData();
            }
            Commit(batch);
            return new ScanCommit(batch, record.Id, needsReading);
        }
    }

    private static CaseRecord Find(Batch batch, Guid caseId) =>
        batch.Cases.FirstOrDefault(c => c.Id == caseId) ?? throw SmartDocException.CaseNotFound();

    public Batch SetSerial(Guid batchId, Guid caseId, Serial? serial, SerialStatus status, Serial? suggestion = null)
    {
        lock (gate)
        {
            var batch = Load(batchId);
            var record = Find(batch, caseId);
            if (serial is not null && batch.Cases.Any(c => c.Id != caseId && c.ParsedSerial == serial)) throw SmartDocException.DuplicateSerial(serial.ToString());
            record.Serial = serial?.ToString();
            record.SerialStatus = status;
            record.Suggestion = suggestion?.ToString();
            record.SerialVersion++;
            Commit(batch);
            return batch;
        }
    }

    /// <summary>Kết quả đọc seri. Trang GCN hay tên đã đổi từ lúc đọc thì bỏ, trả null.</summary>
    public Batch? ApplyReading(Guid batchId, Guid caseId, int gcnVersion, int serialVersion, Serial? suggestion)
    {
        lock (gate)
        {
            var batch = Load(batchId);
            var record = batch.Cases.FirstOrDefault(c => c.Id == caseId);
            if (record is null || record.GcnVersion != gcnVersion || record.SerialVersion != serialVersion || record.SerialStatus != SerialStatus.Pending) return null;
            record.Suggestion = suggestion?.ToString();
            record.SerialStatus = suggestion is null ? SerialStatus.Missing : SerialStatus.Suggested;
            Commit(batch);
            return batch;
        }
    }

    public Batch RotatePage(Guid batchId, Guid caseId, DocumentKind kind, Guid pageId, int degrees = 90)
    {
        lock (gate)
        {
            var batch = Load(batchId);
            var page = Find(batch, caseId).Pages(kind).FirstOrDefault(p => p.Id == pageId) ?? throw SmartDocException.PageNotFound();
            page.Rotation = ((page.Rotation + degrees) % 360 + 360) % 360;
            Commit(batch);
            return batch;
        }
    }

    public Batch DeletePage(Guid batchId, Guid caseId, DocumentKind kind, Guid pageId)
    {
        lock (gate)
        {
            var batch = Load(batchId);
            var record = Find(batch, caseId);
            var pages = record.Pages(kind);
            var page = pages.FirstOrDefault(p => p.Id == pageId) ?? throw SmartDocException.PageNotFound();
            pages.Remove(page);
            if (kind == DocumentKind.GCN)
            {
                record.GcnVersion++;
                if (record.GcnPages.Count == 0 && record.SerialStatus != SerialStatus.Confirmed)
                {
                    record.Serial = null;
                    record.Suggestion = null;
                    record.SerialStatus = SerialStatus.Missing;
                }
            }
            Commit(batch);
            AtomicFile.TryDelete(PagePath(batchId, page));
            return batch;
        }
    }

    public Batch DeleteCase(Guid batchId, Guid caseId)
    {
        lock (gate)
        {
            var batch = Load(batchId);
            var record = Find(batch, caseId);
            batch.Cases.Remove(record);
            Commit(batch);
            foreach (var page in record.GcnPages.Concat(record.GtPages)) AtomicFile.TryDelete(PagePath(batchId, page));
            return batch;
        }
    }

    public Batch Rename(Guid id, string name)
    {
        lock (gate)
        {
            var batch = Load(id);
            batch.Name = Naming.SanitizedBatchName(name);
            Commit(batch);
            return batch;
        }
    }

    /// <summary>Chốt theo revision đã đem đi xuất: sửa trong lúc xuất vẫn được báo là đã đổi.</summary>
    public Batch MarkExported(Guid id, int revision)
    {
        lock (gate)
        {
            var batch = Load(id);
            batch.ExportedAt = DateTimeOffset.Now;
            batch.ExportedRevision = revision;
            AtomicFile.Write(JsonSerializer.SerializeToUtf8Bytes(batch, Json), Manifest(id));
            return batch;
        }
    }

    public void Delete(Guid id) { lock (gate) AtomicFile.TryDelete(Folder(id)); }
}
