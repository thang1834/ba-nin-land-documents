namespace SmartDoc.Core;

/// <summary>Chọn và đặt tên lô theo ngày. Lô cũ kiểu `4.11.26`, `4.11.26am` vẫn được tính là cùng ngày.</summary>
public static class Lots
{
    /// <summary>Lô tự động của ngày: đúng tên, rồi lô chỉ có ngày như `4.11.26`, rồi bất kỳ lô nào cùng ngày.</summary>
    public static Batch? DefaultBatch(IEnumerable<Batch> batches, DateOnly date)
    {
        var name = Naming.BatchName(date);
        var list = batches.ToList();
        if (list.FirstOrDefault(b => b.Name == name) is { } exact) return exact;
        var sameDay = list.Where(b => Naming.BatchDate(b.Name) == date).ToList();
        return sameDay.FirstOrDefault(b => Naming.SessionOf(b.Name) is null && !b.Name.Contains('-')) ?? sameDay.FirstOrDefault();
    }

    /// <summary>Tên cho lô mới cùng ngày: `04.11.26`, rồi `-2`, `-3`… Lô cũ `4.11.26` đã chiếm tên ngày, `4.11.26-2` đã chiếm số 2.</summary>
    public static string NewBatchName(IEnumerable<string> existing, DateOnly date)
    {
        var name = Naming.BatchName(date);
        var sameDay = existing.Where(n => Naming.BatchDate(n) == date).ToList();
        if (sameDay.Count == 0) return name;
        var number = 2;
        while (sameDay.Any(n => n.EndsWith($"-{number}", StringComparison.Ordinal))) number++;
        return $"{name}-{number}";
    }
}
