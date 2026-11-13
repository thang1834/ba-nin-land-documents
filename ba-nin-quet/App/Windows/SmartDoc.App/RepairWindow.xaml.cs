using System.IO;
using System.Text;
using System.Windows;
using SmartDoc.Core;

namespace SmartDoc.App;

public sealed record RenameRow(string Current, string Proposed);

/// <summary>Luôn cho xem tên hiện tại và tên mới trước khi đổi. GCN và GT đổi cùng lúc để giữ thành một cặp.</summary>
public partial class RepairWindow : Window
{
    private readonly CaseReport item;
    private readonly BatchReport report;
    private readonly Func<Serial, Task<bool>> repair;
    private bool renaming;

    public RepairWindow(CaseReport item, BatchReport report, bool imported, string lotName, Func<Serial, Task<bool>> repair)
    {
        this.item = item;
        this.report = report;
        this.repair = repair;
        InitializeComponent();
        Apply.Text = imported ? "Sửa tên" : "Lưu bản đã sửa";
        Note.Text = imported
            ? "Nội dung PDF giữ nguyên, chỉ đổi tên trong Dữ liệu đã nhập."
            : $"Bản gốc ở {lotName} giữ nguyên. App lưu một bản vào Dữ liệu đã nhập, sửa tên trên bản đó và đóng lô đang mở.";
        if (item.SerialOnCover is { } read)
        {
            CoverHint.Text = $"Trên GCN đọc được {read}. Đối chiếu với bìa trước khi đổi tên.";
            CoverHint.Visibility = Visibility.Visible;
        }
        SerialBox.Text = item.SerialOnCover ?? item.Serial?.ToString() ?? item.Key;
        Loaded += (_, _) => { SerialBox.Focus(); SerialBox.SelectAll(); };
        // Đang đổi tên thì nút X và Alt+F4 cũng chờ như nút Hủy: đóng giữa chừng, kết quả không còn cửa sổ để trả về.
        Closing += (_, e) => { if (renaming) e.Cancel = true; };
    }

    private void OnSerial(object sender, System.Windows.Controls.TextChangedEventArgs e)
    {
        var serial = Serial.TryParse(SerialBox.Text);
        var renames = serial is null ? [] : item.FileRenames(serial);
        Rows.ItemsSource = renames.Select(r => new RenameRow(r.Current, r.Proposed)).ToList();
        static string Key(string name) => name.Normalize(NormalizationForm.FormC).ToLowerInvariant();
        var own = new[] { item.Gcn, item.Gt }.OfType<DocumentInfo>().Select(d => Key(Path.GetFileName(d.Path))).ToHashSet();
        var others = report.Cases.SelectMany(c => c.FileNames).Concat(report.OtherFiles).Select(Key).Where(n => !own.Contains(n)).ToHashSet();
        var conflict = renames.FirstOrDefault(r => others.Contains(Key(r.Proposed)));
        Problem.Text = serial is null ? "Số seri chưa đúng dạng, ví dụ AB 12345678."
            : conflict is not null ? $"Trong lô đã có {conflict.Proposed}."
            : renames.Count == 0 ? "Tên file đã đúng." : "";
        Problem.Visibility = Problem.Text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        Apply.IsEnabled = !renaming && Problem.Text.Length == 0;
    }

    private async void OnApply(object sender, RoutedEventArgs e)
    {
        if (renaming || Serial.TryParse(SerialBox.Text) is not { } serial) return;
        renaming = true;
        Apply.IsEnabled = false;
        Cancel.IsEnabled = false;
        bool done;
        try
        {
            done = await repair(serial);
        }
        finally
        {
            renaming = false;
            Cancel.IsEnabled = true;
            // Số seri có thể đã được gõ lại trong lúc chờ: nút theo đúng kết quả kiểm tra hiện tại.
            Apply.IsEnabled = Problem.Text.Length == 0;
        }
        if (done) DialogResult = true;
    }
}
