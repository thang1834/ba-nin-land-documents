namespace SmartDoc.Core;

public abstract record SidebarItem
{
    public sealed record Working(Guid Id) : SidebarItem;
    public sealed record Imported(Guid Id) : SidebarItem;
    public sealed record Opened(string Folder) : SidebarItem;

    public string TypeName => this switch
    {
        Working => "Lô đang làm",
        Imported => "Dữ liệu đã nhập",
        _ => "Đã mở để kiểm tra",
    };

    internal string SortKey => this switch
    {
        Working w => "0" + w.Id,
        Imported i => "1" + i.Id,
        Opened o => "2" + o.Folder,
        _ => "",
    };
}

public sealed record DaySource(SidebarItem Id, string Name, int Count)
{
    public bool IsWorking => Id is SidebarItem.Working;
    public string Summary => $"{Id.TypeName} · {Name} ({Count})";
}

/// <summary>Mọi nguồn của một ngày. Lô cũ đuôi sáng/chiều nằm chung; lô không có ngày đứng riêng.</summary>
public sealed record DayGroup(DateOnly? Date, IReadOnlyList<DaySource> Sources, string Title)
{
    public bool IsDated => Date is not null;

    public string Key => Date?.ToString("yyyy-MM-dd") ?? "lo:" + Sources[0].Id.SortKey;

    public static List<DayGroup> Group(IEnumerable<DaySource> sources)
    {
        var groups = sources.GroupBy(s => Naming.BatchDate(s.Name) is { } date ? "d" + date.ToString("yyyy-MM-dd") : "u" + s.Id.SortKey).Select(group =>
        {
            var sorted = group.OrderBy(s => s.IsWorking ? 0 : 1)
                .ThenByDescending(s => s.Name, StringComparer.CurrentCulture).ThenBy(s => s.Id.SortKey, StringComparer.Ordinal).ToList();
            var date = Naming.BatchDate(sorted[0].Name);
            return new DayGroup(date, sorted, date is { } day ? Naming.BatchName(day) : sorted[0].Name);
        });
        return groups.OrderBy(g => g.IsDated ? 0 : 1).ThenByDescending(g => g.Date).ThenBy(g => g.Title, StringComparer.CurrentCulture).ToList();
    }
}
