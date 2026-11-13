namespace SmartDoc.Core;

/// <summary>Đích của đợt chụp: hồ sơ mới của lô, hoặc chụp tiếp cho hồ sơ đã có. Đổi đích chỉ khi không có ảnh đang lưu.</summary>
public sealed class DeskPlan
{
    public Guid BatchId { get; }
    public Guid? CaseId { get; private set; }
    public DocumentKind Kind { get; private set; }
    /// <summary>Loại giấy mở đầu của mỗi hồ sơ mới, gồm cả GT trước.</summary>
    public DocumentKind FirstKind { get; private set; }

    public DeskPlan(Guid batchId, DocumentKind first = DocumentKind.GCN)
    {
        BatchId = batchId;
        Kind = first;
        FirstKind = first;
    }

    /// <summary>Chụp tiếp cho hồ sơ đã có, ví dụ hồ sơ đang chờ GCN.</summary>
    public DeskPlan(Guid batchId, Guid caseId, DocumentKind kind)
    {
        BatchId = batchId;
        CaseId = caseId;
        Kind = kind;
        FirstKind = DocumentKind.GCN;
    }

    public ScanTarget Target => CaseId is { } id
        ? Kind == DocumentKind.GCN ? new ScanTarget.Gcn(BatchId, id) : new ScanTarget.Gt(BatchId, id)
        : Kind == DocumentKind.GCN ? new ScanTarget.NewCase(BatchId) : new ScanTarget.NewCaseFromGT(BatchId);

    public void DidSave(Guid caseId) => CaseId = caseId;

    /// <summary>Đổi trước trang đầu là chọn lại giấy mở đầu, hồ sơ sau cũng theo đó.</summary>
    public void Show(DocumentKind kind)
    {
        Kind = kind;
        if (CaseId is null) FirstKind = kind;
    }

    /// <summary>Kết thúc hồ sơ này. Trang sau mở hồ sơ mới.</summary>
    public void NextCase()
    {
        CaseId = null;
        Kind = FirstKind;
    }
}
