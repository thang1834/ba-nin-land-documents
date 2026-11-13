using System.Text.Json.Serialization;

namespace SmartDoc.Core;

/// <summary>Hai loại tài liệu của một hồ sơ.</summary>
public enum DocumentKind { GCN, GT }

/// <summary>Trạng thái tên của một hồ sơ.</summary>
public enum SerialStatus { Pending, Auto, Suggested, Confirmed, Missing }

public static class SerialStatusExtensions
{
    /// <summary>Hồ sơ đã có tên dùng được để xuất.</summary>
    public static bool IsNamed(this SerialStatus status) => status is SerialStatus.Auto or SerialStatus.Confirmed;
}

public sealed class PageRecord
{
    public Guid Id { get; init; } = Guid.NewGuid();
    public string File { get; set; } = "";
    public int Width { get; set; }
    public int Height { get; set; }
    /// <summary>Độ xoay theo chiều kim đồng hồ: 0, 90, 180, 270.</summary>
    public int Rotation { get; set; }
}

public sealed class CaseRecord
{
    public Guid Id { get; init; } = Guid.NewGuid();
    public string? Serial { get; set; }
    public SerialStatus SerialStatus { get; set; } = SerialStatus.Pending;
    public string? Suggestion { get; set; }
    public List<PageRecord> GcnPages { get; set; } = [];
    public List<PageRecord> GtPages { get; set; } = [];
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.Now;
    /// <summary>Tăng khi trang GCN đổi; kết quả đọc seri của bản cũ bị bỏ.</summary>
    public int GcnVersion { get; set; }
    /// <summary>Tăng khi người dùng sửa tên; kết quả đọc seri đến sau bị bỏ.</summary>
    public int SerialVersion { get; set; }

    public List<PageRecord> Pages(DocumentKind kind) => kind == DocumentKind.GCN ? GcnPages : GtPages;

    [JsonIgnore] public Serial? ParsedSerial => Core.Serial.TryParse(Serial);

    [JsonIgnore]
    public string DisplayName
    {
        get
        {
            if (ParsedSerial is { } serial && SerialStatus.IsNamed()) return serial.ToString();
            if (GcnPages.Count == 0) return "Chờ GCN";
            return SerialStatus switch
            {
                SerialStatus.Pending => "Đang đọc số seri…",
                SerialStatus.Suggested when Suggestion is not null => Suggestion + "?",
                _ => "Chưa có tên",
            };
        }
    }
}

public sealed class Batch
{
    public const int CurrentSchema = 1;

    public int SchemaVersion { get; set; } = CurrentSchema;
    public Guid Id { get; init; } = Guid.NewGuid();
    public string Name { get; set; } = "";
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.Now;
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.Now;
    public DateTimeOffset? ExportedAt { get; set; }
    /// <summary>Tăng mỗi lần nội dung lô đổi.</summary>
    public int Revision { get; set; }
    /// <summary>Revision của đúng bản đã đem đi xuất.</summary>
    public int? ExportedRevision { get; set; }
    public List<CaseRecord> Cases { get; set; } = [];

    [JsonIgnore] public bool ChangedSinceExport => ExportedAt is not null && ExportedRevision != Revision;
    [JsonIgnore] public int PageCount => Cases.Sum(c => c.GcnPages.Count + c.GtPages.Count);
}

/// <summary>Một trang đã sẵn sàng lưu: PDF một trang hoặc JPEG.</summary>
public sealed record PagePayload(byte[] Data, string Extension, int Width, int Height);

/// <summary>Trang vừa nhận vào đâu.</summary>
public abstract record ScanTarget(Guid BatchId)
{
    public sealed record NewCase(Guid BatchId) : ScanTarget(BatchId);
    public sealed record NewCaseFromGT(Guid BatchId) : ScanTarget(BatchId);
    public sealed record Gcn(Guid BatchId, Guid CaseId) : ScanTarget(BatchId);
    public sealed record Gt(Guid BatchId, Guid CaseId) : ScanTarget(BatchId);
}

/// <summary>Lỗi có thông báo tiếng Việt cho người dùng.</summary>
public sealed class SmartDocException(string code, string message, string? argument = null, int number = 0) : Exception(message)
{
    public string Code { get; } = code;
    public string? Argument { get; } = argument;
    public int Number { get; } = number;

    public bool Is(string code) => Code == code;

    public static SmartDocException BatchNotFound() => new(nameof(BatchNotFound), "Không tìm thấy lô.");
    public static SmartDocException CaseNotFound() => new(nameof(CaseNotFound), "Không tìm thấy hồ sơ.");
    public static SmartDocException PageNotFound() => new(nameof(PageNotFound), "Không tìm thấy trang.");
    public static SmartDocException DuplicateSerial(string serial) => new(nameof(DuplicateSerial), $"Số seri {serial} đã có trong lô này.", serial);
    public static SmartDocException ExportBlocked(string reason) => new(nameof(ExportBlocked), reason);
    public static SmartDocException EmptyBatch() => new(nameof(EmptyBatch), "Lô chưa có hồ sơ.");
    public static SmartDocException InvalidImage() => new(nameof(InvalidImage), "Ảnh không hợp lệ.");
    public static SmartDocException IncompleteFile() => new(nameof(IncompleteFile), "File chưa đủ dữ liệu. App sẽ thử lại khi file thay đổi.");
    public static SmartDocException UnreadableExportPage(string file, int page) => new(nameof(UnreadableExportPage), $"Không đọc được trang {page} của {file}.", file, page);
    public static SmartDocException OutputNotWritten(string file) => new(nameof(OutputNotWritten), $"Chưa ghi được {file}. File cũ, nếu có, vẫn còn nguyên. Hãy kiểm tra chỗ trống và quyền ghi của thư mục rồi thử lại.", file);
    public static SmartDocException ExportSourceUnreadable(string file) => new(nameof(ExportSourceUnreadable), $"{file} của lô đã nhập hoặc đã mở không còn là PDF đọc được: file đã mất, đã đổi nội dung hoặc cần mật khẩu. Bản xuất cũ vẫn còn nguyên. Hãy mở lại lô đó rồi thử lại.", file);
    public static SmartDocException ExportOverlapsSource(string folder) => new(nameof(ExportOverlapsSource), $"Thư mục xuất đang trùng với lô đã mở {folder}, nên chưa xuất để giữ nguyên file trong lô đó. Hãy chọn thư mục xuất khác, hoặc đóng lô rồi xuất lại.", folder);
    public static SmartDocException RenameConflict(string name) => new(nameof(RenameConflict), $"Trong lô đã có {name}. Chưa đổi tên file nào. Hãy sửa số seri hoặc xử lý file đó trước.", name);
    public static SmartDocException RenameSourceMissing(string name) => new(nameof(RenameSourceMissing), $"Không còn thấy {name} trong lô. Chưa đổi tên file nào. Hãy mở lại lô rồi thử lại.", name);
    public static SmartDocException RepairSourceIncomplete(string name) => new(nameof(RepairSourceIncomplete), $"{name} trong lô không đọc được nên chưa lưu bản sửa. Lô đang mở giữ nguyên, chưa có gì được lưu. Hãy xử lý file đó rồi thử lại.", name);
    public static SmartDocException StorageFull() => new(nameof(StorageFull), "Bộ nhớ đã đầy.");
    public static SmartDocException NoScanData() => new(nameof(NoScanData), "Không nhận được dữ liệu quét.");
    public static SmartDocException LockedPdf() => new(nameof(LockedPdf), "PDF cần mật khẩu. Hãy chọn bản PDF đã mở khóa.");
    public static SmartDocException DestinationExists(string name) => new(nameof(DestinationExists), $"Đã có {name} ở thư mục đích.", name);
    public static SmartDocException RollbackIncomplete(string path) => new(nameof(RollbackIncomplete), $"Xuất lô lỗi và chưa trả được bản cũ về chỗ. Bản cũ vẫn còn tại {path}.", path);
    public static SmartDocException DamagedManifest() => new(nameof(DamagedManifest), "Dữ liệu của lô bị hỏng.");
    public static SmartDocException LibraryUnavailable() => new(nameof(LibraryUnavailable), "Chưa dùng được thư viện dữ liệu cũ. Lô đang quét không bị ảnh hưởng.");
}
