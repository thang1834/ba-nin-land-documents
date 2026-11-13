using SmartDoc.Core;

namespace SmartDoc.App;

/// <summary>
/// Đọc số seri trên bìa GCN bằng bộ đọc offline trong thư mục `ocr` cạnh app. Kết quả chỉ là gợi ý: người dùng xác nhận
/// trước khi hồ sơ có tên. Không có bộ đọc thì hồ sơ chờ nhập tay.
/// </summary>
public static class SerialOcr
{
    public static readonly TesseractOcr Reader = TesseractOcr.Beside(AppContext.BaseDirectory);

    /// <summary>Đọc trang đầu của GCN theo đúng độ xoay đang xem. Lỗi của từng lượt đọc được tính là thiếu bằng chứng, không ném ra.</summary>
    public static async Task<SerialReading> Read(string coverPath, int rotation)
    {
        if (!Reader.Available) return SerialReading.Unread;
        var variants = await Native.CoverVariants(coverPath, rotation);
        var texts = new List<string?>();
        foreach (var png in variants) texts.Add(await Reader.Read(png));
        return SerialPolicy.Decide(texts);
    }
}
