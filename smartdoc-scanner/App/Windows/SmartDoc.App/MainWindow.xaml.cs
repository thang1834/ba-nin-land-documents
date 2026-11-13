using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using Microsoft.Win32;
using SmartDoc.Core;

namespace SmartDoc.App;

public sealed record DayRow(DayGroup Day, string Title, string Count, string Tip)
{
    /// <summary>Tên đọc cho Narrator: tên ngày và số trong viên thuốc, không phải tên kiểu dữ liệu.</summary>
    public string Spoken => $"{Title}, {Count}";
}

/// <summary>Một hàng hồ sơ. Số trang GCN và GT nằm ở hai cột riêng, thẳng hàng giữa hồ sơ đang làm và PDF đã nhập.</summary>
public sealed record DocumentRow(string Title, string Gcn, string Gt, string Note, Brush NoteBrush, string Tip,
    SidebarItem Source, Guid? CaseId, string? ReportId, string? File)
{
    public Visibility NoteVisibility => Note.Length == 0 ? Visibility.Collapsed : Visibility.Visible;

    /// <summary>Tên đọc cho Narrator: tên hồ sơ, số trang hai loại giấy, rồi ghi chú.</summary>
    public string Spoken => string.Join(", ", new[] { Title, Gcn.Length > 0 ? $"GCN {Gcn}" : "", Gt.Length > 0 ? $"GT {Gt}" : "", Note }.Where(p => p.Length > 0));
}

/// <summary>Một trang đang xem: file trên đĩa, số trang trong file, độ xoay, và bản ghi trang nếu thuộc lô đang làm.</summary>
public sealed record ShownPage(string Path, int Index, int Rotation, PageRecord? Record);

public partial class MainWindow : Window
{
    private const string LoosePrefix = "pdf-roi:";

    private readonly AppState state = new();
    private readonly DispatcherTimer timer = new() { Interval = TimeSpan.FromMilliseconds(800) };
    private readonly HashSet<Guid> loading = [];
    private InboxScanner? inbox;
    private bool polling;
    private bool updating;
    private bool working;
    /// <summary>Dòng chân cửa sổ khi không có việc gì đang báo: hiện chỉ là thiếu bộ đọc chữ, việc người dùng phải biết suốt phiên.</summary>
    private string standingNotice = "";
    /// <summary>Dòng chân đang nói về một file trong thư mục nhận; file đó vào được thì xóa dòng.</summary>
    private bool inboxNotice;
    /// <summary>Giấy còn lại của hồ sơ vừa tạo từ file hay thư mục nhận. Camera có đích riêng của nó.</summary>
    private ScanTarget? step;
    /// <summary>Hồ sơ đã có tên đang mở ô sửa số seri. Làm mới danh sách trong lúc đó không đóng ô, không ghi đè chữ đang gõ.</summary>
    private Guid? editingCase;
    private List<ShownPage> pages = [];
    private int pageIndex;
    private (string File, int Page)? pageAfterRepair;
    private int previewRequest;

    private Brush Brush(string key) => (Brush)FindResource(key);

    public MainWindow()
    {
        InitializeComponent();
        BatchExporter.Recycle = Native.Recycle;
        Loaded += (_, _) => Start();
        PreviewKeyDown += OnKey;
        timer.Tick += (_, _) => PollInbox();
    }

    private void Start()
    {
        state.Reload();
        state.ReloadLibrary();
        var today = DateOnly.FromDateTime(DateTime.Now);
        var batch = state.DefaultBatch(today) ?? state.Store.Create(Naming.BatchName(today));
        state.Reload();
        state.Selection = new SidebarItem.Working(batch.Id);
        FollowInbox();
        Refresh();
        if (!SerialOcr.Reader.Available) standingNotice = $"Chưa có bộ đọc chữ ở {SerialOcr.Reader.Folder}. Nhập số seri bằng tay rồi Xác nhận.";
        ClearNotice();
        ShowExportFolder();
        ResumeReading();
        timer.Start();
    }

    /// <summary>Hồ sơ còn "đang đọc" từ phiên trước (app đóng giữa lúc đọc) được đọc lại; không thì chúng chặn xuất mãi.</summary>
    private void ResumeReading()
    {
        foreach (var batch in state.Batches)
            foreach (var record in batch.Cases.Where(c => c.SerialStatus == SerialStatus.Pending && c.GcnPages.Count > 0))
                _ = ReadSerial(new ScanCommit(batch, record.Id, true));
    }

    private void ShowExportFolder() =>
        ExportFolderButton.ToolTip = $"Chọn nơi nhận file xuất. Đang dùng {state.ExportFolder}; thư mục Nhận file nằm trong đó.";

    private void FollowInbox()
    {
        Directory.CreateDirectory(state.InboxFolder);
        inbox = new InboxScanner(state.InboxFolder);
    }

    private void Say(string text) => Notice.Text = text;

    /// <summary>Xong việc thì dòng chân không giữ chữ cũ.</summary>
    private void ClearNotice()
    {
        Notice.Text = standingNotice;
        inboxNotice = false;
    }

    private void Show(Exception error, string title = "Có lỗi") => MessageBox.Show(this, error.Message, title, MessageBoxButton.OK, MessageBoxImage.Warning);

    // MARK: Phím tắt

    /// <summary>Mọi việc hay làm đều có phím. Phím mũi tên lật trang khi không đang gõ chữ hay di chuyển trong danh sách.</summary>
    private void OnKey(object sender, KeyEventArgs e)
    {
        var ctrl = Keyboard.Modifiers.HasFlag(ModifierKeys.Control);
        var typing = Keyboard.FocusedElement is TextBox;
        var inList = Keyboard.FocusedElement is ListBoxItem or ListBox;
        if (ctrl)
        {
            switch (e.Key)
            {
                case Key.F: SearchBox.Focus(); SearchBox.SelectAll(); break;
                case Key.N: OnNewLot(this, e); break;
                case Key.K: OnCamera(this, e); break;
                case Key.I: OnStepFile(this, e); break;
                case Key.O: OnOpenFolder(this, e); break;
                case Key.E: OnExport(this, e); break;
                case Key.R: OnRotate(this, e); break;
                case Key.Enter when state.CurrentCase is { } record:
                    if (IsNamed(record) && editingCase != record.Id) OnEditSerial(this, e);
                    else ConfirmSerial();
                    break;
                default: return;
            }
            e.Handled = true;
            return;
        }
        switch (e.Key)
        {
            case Key.Escape when SearchBox.IsKeyboardFocused && SearchBox.Text.Length > 0:
                SearchBox.Text = "";
                break;
            // Hai danh sách đều dọc: ←/→ không có việc gì ở đó, nên luôn lật trang. PageUp/PageDown để danh sách cuộn.
            case Key.Left when !typing && pageIndex > 0:
            case Key.PageUp when !typing && !inList && pageIndex > 0:
                pageIndex--;
                ShowPage();
                break;
            case Key.Right when !typing && pageIndex + 1 < pages.Count:
            case Key.PageDown when !typing && !inList && pageIndex + 1 < pages.Count:
                pageIndex++;
                ShowPage();
                break;
            case Key.Delete when Rows.IsKeyboardFocusWithin && !typing && state.CurrentCase is not null:
                OnDeleteCase(this, e);
                break;
            default: return;
        }
        e.Handled = true;
    }

    // MARK: Danh sách

    private void Refresh()
    {
        updating = true;
        var days = state.DayGroups();
        var rows = days.Select(d =>
        {
            var records = d.Sources.Where(s => s.IsWorking).Sum(s => s.Count);
            var files = d.Sources.Where(s => !s.IsWorking).Sum(s => s.Count);
            var mixed = d.Sources.Any(s => s.IsWorking) && d.Sources.Any(s => !s.IsWorking);
            var count = mixed ? $"{records} · {files}" : (d.Sources.Any(s => s.IsWorking) ? records : files).ToString();
            var tip = string.Join("\n", d.Sources.Select(s => s.Summary));
            if (mixed) tip = $"{records} hồ sơ đang làm · {files} PDF đã có\n{tip}";
            return new DayRow(d, d.Title, count, tip);
        }).ToList();
        Days.ItemsSource = rows;
        var searching = SearchBox.Text.Trim().Length > 0;
        Days.SelectedItem = searching ? null : rows.FirstOrDefault(r => r.Day.Sources.Any(s => s.Id == state.Selection));
        Damaged.Visibility = state.DamagedCount > 0 ? Visibility.Visible : Visibility.Collapsed;
        Damaged.Text = $"{state.DamagedCount} lô bị hỏng, chưa mở được";
        var day = state.SelectedDay;
        ExportButton.Text = day is { IsDated: true } ? "Xuất ngày" : "Xuất lô";
        SourceButton.Visibility = !searching && day is { Sources.Count: > 1 } ? Visibility.Visible : Visibility.Collapsed;
        SourceButton.Text = day is null ? "" : $"{day.Sources.Count} lô";
        RefreshRows(day, searching);
        updating = false;
        RefreshStep();
        ShowDetail();
    }

    private static string Issues(CaseReport item) => string.Join(" · ", item.Issues.Select(i => i.Message));

    private void RefreshRows(DayGroup? day, bool searching)
    {
        var rows = new List<DocumentRow>();
        var quiet = Brush("Muted");
        // Kết quả tìm không có số trang: hai tiêu đề cột để trống chỉ gây thắc mắc.
        HeadName.Text = searching ? "Tên file" : "Hồ sơ";
        HeadGcn.Visibility = HeadGt.Visibility = searching ? Visibility.Collapsed : Visibility.Visible;
        if (searching)
        {
            ListTitle.Text = "Kết quả tìm";
            foreach (var hit in DocumentSearch.Find(SearchBox.Text, state.DayGroups(), state.SearchEntries))
                rows.Add(new DocumentRow(hit.FileName, "", "", $"{Naming.Label(hit.SourceName)} · {hit.Source.TypeName}", quiet, $"Lô {hit.SourceName}",
                    hit.Source, hit.CaseId, hit.ReportId, hit.FileName));
        }
        else if (day is not null)
        {
            ListTitle.Text = day.Title;
            var batches = day.Sources.Select(s => s.Id).OfType<SidebarItem.Working>().SelectMany(w => state.Batches.Where(b => b.Id == w.Id)).ToList();
            // Một lần kiểm cho mỗi lô: kiểm theo từng hồ sơ làm danh sách dài thành bậc hai.
            var checks = batches.ToDictionary(b => b.Id, BatchExporter.Check);
            var records = batches.SelectMany(b => b.Cases.Select(c => (Batch: b, Record: c)));
            foreach (var (batch, record) in records.OrderByDescending(r => r.Record.CreatedAt))
            {
                var review = checks[batch.Id].CasesToReview.Contains(record.Id);
                var (note, brush) = record.SerialStatus switch
                {
                    SerialStatus.Pending => ("Đang đọc số seri…", quiet),
                    SerialStatus.Suggested => ($"Cần xác nhận · gợi ý {record.Suggestion}", Brush("Warn")),
                    SerialStatus.Missing => ("Chưa có số seri", Brush("Warn")),
                    _ => ("", quiet),
                };
                if (review && note.Length == 0) (note, brush) = ("Cần xem lại trước khi xuất", Brush("Warn"));
                rows.Add(new DocumentRow(record.DisplayName, record.GcnPages.Count.ToString(), record.GtPages.Count.ToString(), note, brush,
                    $"Lô {batch.Name}", new SidebarItem.Working(batch.Id), record.Id, null, null));
            }
            foreach (var source in day.Sources.Where(s => !s.IsWorking))
            {
                if (source.Id is SidebarItem.Imported imported) EnsureReport(imported.Id);
                if (state.Report(source.Id) is not { } report) continue;
                foreach (var item in report.Cases)
                    rows.Add(new DocumentRow(item.DisplayName, Count(item.Gcn), Count(item.Gt), Issues(item), item.HasError ? Brush("Fail") : item.HasWarning ? Brush("Warn") : quiet,
                        $"Lô {source.Name}", source.Id, null, item.Key, null));
                foreach (var name in report.OtherFiles)
                    rows.Add(new DocumentRow(name, "", "", "PDF rời, không theo mẫu GCN/GT", quiet, $"Lô {source.Name}", source.Id, null, LoosePrefix + name, name));
            }
            if (rows.Count == 0 && day.Sources.All(s => s.Count == 0))
                rows.Add(new DocumentRow("Chưa có hồ sơ", "", "", "Chụp bằng camera hoặc thêm từ file ở thanh phía trên", quiet, "", day.Sources[0].Id, null, null, null));
        }
        Rows.ItemsSource = rows;
        Rows.SelectedItem = rows.FirstOrDefault(r => r.Source == state.Selection && ((r.CaseId is not null && r.CaseId == state.SelectedCase) || (r.ReportId is not null && r.ReportId == state.SelectedReport)));
    }

    private static string Count(DocumentInfo? document) => document is null ? "–" : document.PageCount.ToString();

    private void EnsureReport(Guid id)
    {
        if (state.ImportedReports.ContainsKey(id) || !loading.Add(id)) return;
        var lot = state.ImportedLots.FirstOrDefault(l => l.Id == id);
        Task.Run(() => state.LoadReport(id)).ContinueWith(task =>
        {
            loading.Remove(id);
            // Lô có thể vừa đổi trong lúc đọc.
            if (task.IsCompletedSuccessfully && ReferenceEquals(lot, state.ImportedLots.FirstOrDefault(l => l.Id == id)))
            {
                state.ImportedReports[id] = task.Result;
                Refresh();
            }
            else if (task.IsFaulted) Say(task.Exception!.InnerException!.Message);
        }, TaskScheduler.FromCurrentSynchronizationContext());
    }

    private void OnDay(object sender, SelectionChangedEventArgs e)
    {
        if (updating || Days.SelectedItem is not DayRow row) return;
        if (!row.Day.Sources.Any(s => s.Id == state.Selection)) Select(row.Day.Sources[0].Id);
        SearchBox.Text = "";
        Refresh();
    }

    private void OnSearch(object sender, TextChangedEventArgs e)
    {
        var empty = SearchBox.Text.Length == 0;
        SearchHint.Visibility = empty ? Visibility.Visible : Visibility.Collapsed;
        SearchClear.Visibility = empty ? Visibility.Collapsed : Visibility.Visible;
        // Dựng lại danh sách thay vì đối chiếu từng hàng: từ vài hàng lên vài nghìn hàng mới không bị đứng.
        if (!updating) Refresh();
    }

    private void OnClearSearch(object sender, RoutedEventArgs e)
    {
        SearchBox.Text = "";
        SearchBox.Focus();
    }

    private void OnRow(object sender, SelectionChangedEventArgs e)
    {
        if (updating || Rows.SelectedItem is not DocumentRow row) return;
        state.Selection = row.Source;
        state.SelectedCase = row.CaseId;
        state.SelectedReport = row.ReportId;
        if (row.File is { } file && Naming.Parse(file) is { } parsed) state.Kind = parsed.Kind;
        else if (state.CurrentCase is { } record) state.Kind = record.GcnPages.Count == 0 && record.GtPages.Count > 0 ? DocumentKind.GT : DocumentKind.GCN;
        var day = state.SelectedDay;
        SourceButton.Visibility = SearchBox.Text.Trim().Length == 0 && day is { Sources.Count: > 1 } ? Visibility.Visible : Visibility.Collapsed;
        RefreshStep();
        ShowDetail();
    }

    private void Select(SidebarItem source, Guid? caseId = null, string? reportId = null)
    {
        state.Selection = source;
        state.SelectedCase = caseId;
        state.SelectedReport = reportId;
    }

    private static string SourceLabel(DaySource source) => $"{source.Name} · {source.Id.TypeName} · {source.Count} {(source.IsWorking ? "hồ sơ" : "PDF")}";

    private void OnSource(object sender, RoutedEventArgs e)
    {
        if (state.SelectedDay is not { } day) return;
        var menu = new ContextMenu { PlacementTarget = SourceButton };
        foreach (var source in day.Sources)
        {
            var item = new MenuItem { Header = SourceLabel(source), IsChecked = source.Id == state.Selection };
            item.Click += (_, _) => { Select(source.Id); Refresh(); };
            menu.Items.Add(item);
        }
        menu.IsOpen = true;
    }

    private void OnDayMenu(object sender, RoutedEventArgs e)
    {
        DayMenu.Items.Clear();
        if ((Days.SelectedItem as DayRow)?.Day is not { } day) return;
        foreach (var source in day.Sources)
        {
            var parent = new MenuItem { Header = SourceLabel(source) };
            var choose = new MenuItem { Header = "Chọn lô" };
            choose.Click += (_, _) => { Select(source.Id); Refresh(); };
            parent.Items.Add(choose);
            if (source.Id is SidebarItem.Working working && state.Batches.FirstOrDefault(b => b.Id == working.Id) is { } batch)
            {
                var rename = new MenuItem { Header = "Đổi tên lô…" };
                rename.Click += (_, _) =>
                {
                    if (TextPrompt.Show(this, "Đổi tên lô", batch.Name) is not { } name) return;
                    Guarded(() => { state.Store.Rename(batch.Id, name); state.Reload(); Refresh(); });
                };
                var delete = new MenuItem { Header = "Xóa lô…" };
                delete.Click += (_, _) => DeleteLot(batch, day);
                parent.Items.Add(rename);
                parent.Items.Add(delete);
            }
            if (source.Id is SidebarItem.Opened opened && state.Opened.FirstOrDefault(l => l.Folder == opened.Folder) is { } lot)
            {
                var close = new MenuItem { Header = "Đóng" };
                close.Click += (_, _) => { state.Close(lot); SelectFirst(); };
                parent.Items.Add(close);
            }
            DayMenu.Items.Add(parent);
        }
    }

    private void DeleteLot(Batch batch, DayGroup day)
    {
        var others = day.Sources.Count > 1 ? " Các lô khác cùng ngày giữ nguyên." : "";
        var text = $"{batch.Cases.Count} hồ sơ và ảnh của riêng lô {batch.Name} sẽ bị xóa.{others} File đã xuất không bị ảnh hưởng.";
        if (MessageBox.Show(this, text, $"Xóa lô {batch.Name}?", MessageBoxButton.OKCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel) != MessageBoxResult.OK) return;
        Guarded(() =>
        {
            state.Store.Delete(batch.Id);
            if (step?.BatchId == batch.Id) step = null;
            state.Reload();
            SelectFirst();
        });
    }

    private void SelectFirst()
    {
        Select(state.Batches.Select(b => (SidebarItem)new SidebarItem.Working(b.Id)).FirstOrDefault() ?? state.DayGroups().SelectMany(d => d.Sources).First().Id);
        Refresh();
    }

    // MARK: Bước nhận giấy

    private string CaseName(Guid batchId, Guid caseId) => state.Record(batchId, caseId)?.DisplayName ?? "hồ sơ";

    /// <summary>Thanh bước như trên Mac: hồ sơ mới chọn giấy đưa vào trước; sau GCN là bước 2/2 thêm GT của đúng hồ sơ đó.</summary>
    private void RefreshStep()
    {
        // Hồ sơ của bước có thể đã bị xóa.
        var stepCase = step switch { ScanTarget.Gt g => g.CaseId, ScanTarget.Gcn g => g.CaseId, _ => (Guid?)null };
        if (step is { } current && (stepCase is null || state.Record(current.BatchId, stepCase.Value) is null)) step = null;
        switch (step)
        {
            case ScanTarget.Gt gt:
                StepText.Text = $"Bước 2/2 · Thêm GT của {CaseName(gt.BatchId, gt.CaseId)}";
                StepHint.Text = "Chụp hoặc chọn file GT; chưa có GT thì bỏ qua, thêm sau được.";
                StepFile.Text = "GT từ file";
                StepSkip.Text = "Bỏ qua GT";
                break;
            case ScanTarget.Gcn gcn:
                StepText.Text = $"Bước 2/2 · Thêm GCN của {CaseName(gcn.BatchId, gcn.CaseId)}";
                StepHint.Text = "Số seri lấy từ mặt ngoài GCN, hồ sơ chỉ có tên sau bước này.";
                StepFile.Text = "GCN từ file";
                StepSkip.Text = "Bỏ qua GCN";
                break;
            default:
                // Đang xem lô cũ thì hồ sơ mới vào lô hôm nay, như EnsureTodayBatch chọn.
                var today = DateOnly.FromDateTime(DateTime.Now);
                var lot = state.CurrentBatch?.Name ?? state.DefaultBatch(today)?.Name ?? Naming.BatchName(today);
                StepText.Text = $"Hồ sơ mới vào lô {lot}";
                StepHint.Text = "GCN trước rồi tới GT. File thả vào cửa sổ hoặc để vào thư mục Nhận file cũng vào đây.";
                StepFile.Text = "GCN từ file";
                break;
        }
        StepGtFile.Visibility = step is null ? Visibility.Visible : Visibility.Collapsed;
        StepSkip.Visibility = step is null ? Visibility.Collapsed : Visibility.Visible;
        StepCamera.IsEnabled = StepFile.IsEnabled = StepGtFile.IsEnabled = StepSkip.IsEnabled = !working;
        // Xuất chỉ có nghĩa với một ngày hay một lô đang làm; lô mở từ ngoài thì nói rõ thay vì bấm không có gì xảy ra.
        var exportable = state.SelectedDay is { IsDated: true } || state.CurrentBatch is not null;
        ExportButton.IsEnabled = !working && exportable;
        ExportButton.ToolTip = exportable
            ? (state.SelectedDay is { IsDated: true } ? "Gom các lô cùng ngày thành một thư mục và một ZIP (Ctrl+E)" : "Xuất lô này thành một thư mục và một ZIP (Ctrl+E)")
            : "Chọn một ngày ở cột trái để xuất";
    }

    private void OnSkipStep(object sender, RoutedEventArgs e) { step = null; RefreshStep(); }

    private void OnStepFile(object sender, RoutedEventArgs e)
    {
        if (!StepFile.IsEnabled) return;
        if (PickFiles() is { } files) ReceiveFiles(files, step ?? new ScanTarget.NewCase(state.EnsureTodayBatch().Id));
    }

    private void OnStepGtFile(object sender, RoutedEventArgs e)
    {
        if (!StepGtFile.IsEnabled) return;
        if (PickFiles() is { } files) ReceiveFiles(files, new ScanTarget.NewCaseFromGT(state.EnsureTodayBatch().Id));
    }

    // MARK: Xem

    private void ShowStatus(string text, string brush, string soft)
    {
        StatusPill.Visibility = text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        StatusBadge.Text = text;
        StatusBadge.Foreground = Brush(brush);
        StatusPill.Background = Brush(soft);
    }

    private void ShowDetail()
    {
        pages = [];
        var record = state.CurrentCase;
        var item = state.CurrentReportCase;
        var loose = state.SelectedReport is { } id && id.StartsWith(LoosePrefix, StringComparison.Ordinal) && state.Report(state.Selection) is { } lot
            ? Path.Combine(lot.Folder, id[LoosePrefix.Length..]) : null;
        KindBar.Visibility = record is not null || item is not null ? Visibility.Visible : Visibility.Collapsed;
        updating = true;
        ShowGcn.IsChecked = state.Kind == DocumentKind.GCN;
        ShowGt.IsChecked = state.Kind == DocumentKind.GT;
        ShowGcn.Content = record is not null ? $"GCN · {record.GcnPages.Count}" : item is not null ? $"GCN · {Count(item.Gcn)}" : "GCN";
        ShowGt.Content = record is not null ? $"GT · {record.GtPages.Count}" : item is not null ? $"GT · {Count(item.Gt)}" : "GT";
        updating = false;
        SerialBar.Visibility = record is not null ? Visibility.Visible : Visibility.Collapsed;
        RepairBar.Visibility = item is { HasFileNameIssue: true } ? Visibility.Visible : Visibility.Collapsed;
        RepairText.Text = item?.SerialOnCover is null ? "Tên file chưa đúng mẫu" : "Số seri trong tên khác trên GCN";
        DetailTitle.Text = record?.DisplayName ?? item?.DisplayName ?? (loose is null ? "" : Path.GetFileName(loose));
        if (record is not null)
        {
            var lotId = state.CurrentBatch!.Id;
            pages = record.Pages(state.Kind).Select(p => new ShownPage(state.Store.PagePath(lotId, p), 0, p.Rotation, p)).ToList();
            var named = IsNamed(record);
            // Ô sửa thuộc đúng một hồ sơ: chuyển sang hồ sơ khác là bỏ sửa.
            if (!named || editingCase != record.Id) editingCase = null;
            var editing = editingCase == record.Id;
            SerialCompact.Visibility = named && !editing ? Visibility.Visible : Visibility.Collapsed;
            SerialEditor.Visibility = named && !editing ? Visibility.Collapsed : Visibility.Visible;
            SerialValue.Text = record.ParsedSerial?.ToString() ?? "";
            if (!editing) SerialText.Text = record.ParsedSerial?.ToString() ?? record.Suggestion ?? "";
            ConfirmButton.Text = named ? "Lưu" : "Xác nhận";
            SerialHint.ClearValue(TextBlock.ForegroundProperty);
            CancelEdit.Visibility = editing ? Visibility.Visible : Visibility.Collapsed;
            switch (record.SerialStatus)
            {
                case SerialStatus.Pending: ShowStatus("Đang đọc bìa", "Muted", "NeutralSoft"); SerialHint.Text = ""; break;
                case SerialStatus.Suggested: ShowStatus("Cần xác nhận", "Warn", "WarnSoft"); SerialHint.Text = "Đối chiếu với bìa"; break;
                case SerialStatus.Missing:
                    ShowStatus("Chưa có số seri", "Warn", "WarnSoft");
                    SerialHint.Text = record.GcnPages.Count == 0 ? "Thêm GCN trước" : "Nhập số trên bìa";
                    break;
                default: ShowStatus("Đã xác nhận", "Ok", "OkSoft"); SerialHint.Text = ""; break;
            }
            pageIndex = 0;
            ShowPage();
            return;
        }
        editingCase = null;
        if (item is not null) ShowStatus(item.HasError ? "Có lỗi" : item.HasWarning ? "Cần xem" : "Đủ", item.HasError ? "Fail" : item.HasWarning ? "Warn" : "Ok", item.HasError ? "FailSoft" : item.HasWarning ? "WarnSoft" : "OkSoft");
        else ShowStatus("", "Muted", "NeutralSoft");
        _ = ShowFile(loose ?? (state.Kind == DocumentKind.GCN ? item?.Gcn?.Path : item?.Gt?.Path));
    }

    private void ShowEmptyPreview(string text)
    {
        Preview.Source = null;
        Page.Visibility = Visibility.Collapsed;
        PreviewText.Text = text;
        PreviewText.Visibility = Visibility.Visible;
    }

    private async Task ShowFile(string? file)
    {
        var request = ++previewRequest;
        if (file is null) { pageIndex = 0; ShowPage(); return; }
        try
        {
            var count = await Native.PdfPageCount(file);
            if (request != previewRequest) return;
            pages = Enumerable.Range(0, count).Select(i => new ShownPage(file, i, 0, null)).ToList();
            // Sau khi sửa tên, PDF mở lại dưới tên mới vẫn là tài liệu đang đọc. Chỉ dùng một lần, cho đúng file trong đúng lô.
            var restored = pageAfterRepair is { } saved && string.Equals(saved.File, file, StringComparison.OrdinalIgnoreCase) ? saved.Page : 0;
            pageAfterRepair = null;
            pageIndex = Math.Min(restored, Math.Max(count - 1, 0));
            ShowPage();
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Runtime.InteropServices.COMException)
        {
            if (request != previewRequest) return;
            ShowEmptyPreview("Không mở được PDF này");
        }
    }

    private async void ShowPage()
    {
        var request = ++previewRequest;
        Pager.Visibility = pages.Count > 1 ? Visibility.Visible : Visibility.Collapsed;
        PageText.Text = $"Trang {pageIndex + 1} / {pages.Count}";
        PagePrevious.IsEnabled = pageIndex > 0;
        PageNext.IsEnabled = pageIndex + 1 < pages.Count;
        if (pages.Count == 0)
        {
            ShowEmptyPreview(state.CurrentCase is not null || state.CurrentReportCase is not null ? $"Chưa có trang {state.Kind}" : "Chọn một hồ sơ để xem trang");
            return;
        }
        var page = pages[pageIndex];
        try
        {
            var image = await Native.RenderPage(page.Path, page.Index, page.Rotation);
            if (request != previewRequest) return;
            Preview.Source = image;
            Page.Visibility = Visibility.Visible;
            PreviewText.Visibility = Visibility.Collapsed;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or NotSupportedException or System.Runtime.InteropServices.COMException)
        {
            if (request != previewRequest) return;
            ShowEmptyPreview("Không mở được trang này");
        }
    }

    private void OnPreviousPage(object sender, RoutedEventArgs e) { if (pageIndex > 0) { pageIndex--; ShowPage(); } }
    private void OnNextPage(object sender, RoutedEventArgs e) { if (pageIndex + 1 < pages.Count) { pageIndex++; ShowPage(); } }

    private void OnKind(object sender, RoutedEventArgs e)
    {
        if (updating) return;
        state.Kind = ShowGt.IsChecked == true ? DocumentKind.GT : DocumentKind.GCN;
        ShowDetail();
    }

    // MARK: Hồ sơ đang làm

    private void Guarded(Action action)
    {
        try { action(); }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException) { Show(error); }
    }

    private static bool IsNamed(CaseRecord record) => record.SerialStatus is SerialStatus.Confirmed or SerialStatus.Auto;

    /// <summary>Lưu số trong ô sửa, cho cả hồ sơ chưa có tên lẫn hồ sơ đổi tên. Số không đúng dạng thì ô sửa vẫn mở.</summary>
    private void ConfirmSerial()
    {
        if (state.CurrentBatch is not { } batch || state.CurrentCase is not { } record) return;
        if (Serial.TryParse(SerialText.Text) is not { } serial)
        {
            SerialProblem("Chưa đúng dạng, ví dụ AB 12345678");
            return;
        }
        if (record.ParsedSerial == serial && IsNamed(record))
        {
            editingCase = null;
            ShowDetail();
            FocusSelectedRow();
            return;
        }
        try
        {
            state.Store.SetSerial(batch.Id, record.Id, serial, SerialStatus.Confirmed);
        }
        catch (SmartDocException error)
        {
            // Trùng seri hay hồ sơ đã đổi: sửa ngay trong ô, không cần hộp thoại.
            SerialProblem(error.Message);
            return;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { Show(error); return; }
        editingCase = null;
        state.Reload();
        Refresh();
        // Lời nhắc "trang nội dung, nhập từ bìa" đã xong việc.
        ClearNotice();
        // Ô sửa vừa đóng; đưa phím về hàng của hồ sơ để ↓ sang hồ sơ sau, ←/→ lật trang.
        FocusSelectedRow();
    }

    private void SerialProblem(string text)
    {
        SerialHint.Text = text;
        SerialHint.Foreground = Brush("Warn");
        SerialText.Focus();
        SerialText.SelectAll();
    }

    private void FocusSelectedRow()
    {
        if (Rows.SelectedItem is null) return;
        Rows.UpdateLayout();
        if (Rows.ItemContainerGenerator.ContainerFromItem(Rows.SelectedItem) is ListBoxItem item) item.Focus();
    }

    /// <summary>Chọn hàng ở vị trí cũ sau khi xóa, để không phải bấm lại mới thấy hồ sơ kế tiếp.</summary>
    private void SelectRowNear(int index)
    {
        if (Rows.ItemsSource is not List<DocumentRow> rows || rows.Count == 0 || index < 0) return;
        var row = rows[Math.Min(index, rows.Count - 1)];
        if (row.CaseId is null && row.ReportId is null) return;
        Rows.SelectedItem = row;
        FocusSelectedRow();
    }

    private void OnConfirmSerial(object sender, RoutedEventArgs e) => ConfirmSerial();

    private void OnEditSerial(object sender, RoutedEventArgs e)
    {
        if (state.CurrentCase is not { } record) return;
        editingCase = record.Id;
        ShowDetail();
        SerialText.Focus();
        SerialText.SelectAll();
    }

    private void OnCancelEdit(object sender, RoutedEventArgs e)
    {
        editingCase = null;
        ShowDetail();
        EditSerial.Focus();
    }

    private void OnSerialKey(object sender, KeyEventArgs e)
    {
        switch (e.Key)
        {
            case Key.Enter: ConfirmSerial(); e.Handled = true; break;
            case Key.Escape when editingCase is not null: OnCancelEdit(sender, e); e.Handled = true; break;
        }
    }

    /// <summary>Việc xóa nằm trong một menu có nhãn, không phải nút đỏ trên thanh. Mỗi việc vẫn hỏi lại trước khi xóa.</summary>
    private void OnMore(object sender, RoutedEventArgs e)
    {
        if (state.CurrentCase is not { } record) return;
        var menu = new ContextMenu { PlacementTarget = MoreButton, Placement = System.Windows.Controls.Primitives.PlacementMode.Bottom };
        var page = new MenuItem { Header = pages.Count == 0 ? "Xóa trang…" : $"Xóa trang {pageIndex + 1} của {state.Kind}…", IsEnabled = pageIndex < pages.Count && pages[pageIndex].Record is not null };
        page.Click += (_, _) => OnDeletePage(this, new RoutedEventArgs());
        var whole = new MenuItem { Header = $"Xóa hồ sơ {record.DisplayName}…", InputGestureText = "Delete", Foreground = Brush("Fail") };
        whole.Click += (_, _) => OnDeleteCase(this, new RoutedEventArgs());
        menu.Items.Add(page);
        menu.Items.Add(whole);
        menu.IsOpen = true;
    }

    private void OnRotate(object sender, RoutedEventArgs e)
    {
        if (state.CurrentBatch is not { } batch || state.CurrentCase is not { } record || pageIndex >= pages.Count || pages[pageIndex].Record is not { } page) return;
        var keep = pageIndex;
        Guarded(() =>
        {
            state.Store.RotatePage(batch.Id, record.Id, state.Kind, page.Id);
            state.Reload();
            Refresh();
            pageIndex = Math.Min(keep, Math.Max(pages.Count - 1, 0));
            ShowPage();
        });
    }

    private void OnDeletePage(object sender, RoutedEventArgs e)
    {
        if (state.CurrentBatch is not { } batch || state.CurrentCase is not { } record || pageIndex >= pages.Count || pages[pageIndex].Record is not { } page) return;
        var text = $"Trang {pageIndex + 1}/{pages.Count} của {state.Kind} trong hồ sơ {record.DisplayName} sẽ bị xóa, không hoàn tác được.";
        if (MessageBox.Show(this, text, $"Xóa trang {pageIndex + 1} của {state.Kind}?", MessageBoxButton.OKCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel) != MessageBoxResult.OK) return;
        Guarded(() =>
        {
            state.Store.DeletePage(batch.Id, record.Id, state.Kind, page.Id);
            state.Reload();
            Refresh();
        });
    }

    private void OnDeleteCase(object sender, RoutedEventArgs e)
    {
        if (state.CurrentBatch is not { } batch || state.CurrentCase is not { } record) return;
        var text = $"{record.GcnPages.Count} trang GCN và {record.GtPages.Count} trang GT của hồ sơ này trong lô {batch.Name} sẽ bị xóa, không hoàn tác được. File đã xuất và hồ sơ ở lô khác giữ nguyên.";
        if (MessageBox.Show(this, text, $"Xóa hồ sơ {record.DisplayName}?", MessageBoxButton.OKCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel) != MessageBoxResult.OK) return;
        var index = Rows.SelectedIndex;
        Guarded(() =>
        {
            state.Store.DeleteCase(batch.Id, record.Id);
            state.SelectedCase = null;
            state.Reload();
            Refresh();
            SelectRowNear(index);
        });
    }

    // MARK: Nhận trang

    private ScanTarget NextTarget() => step ?? new ScanTarget.NewCase(state.EnsureTodayBatch().Id);

    private static DocumentKind KindOf(ScanTarget target) => target is ScanTarget.Gt or ScanTarget.NewCaseFromGT ? DocumentKind.GT : DocumentKind.GCN;

    /// <summary>Lưu rồi dọn bước: giấy đầu của hồ sơ mới mở bước 2/2 cho giấy còn lại; giấy của bước thì kết thúc bước. Camera không mở bước.</summary>
    private ScanCommit Commit(IReadOnlyList<PagePayload> payloads, ScanTarget target, bool fromDesk = false, bool refresh = true)
    {
        var commit = state.Store.Commit(payloads, target);
        state.Reload();
        if (step == target) step = null;
        if (!fromDesk)
        {
            step = target switch
            {
                ScanTarget.NewCase => new ScanTarget.Gt(commit.Batch.Id, commit.CaseId),
                ScanTarget.NewCaseFromGT => new ScanTarget.Gcn(commit.Batch.Id, commit.CaseId),
                _ => step,
            };
        }
        // Người dùng đang xem nơi khác thì không kéo màn hình đi.
        if ((state.Selection is SidebarItem.Working w && w.Id == commit.Batch.Id) || state.Selection is null)
        {
            Select(new SidebarItem.Working(commit.Batch.Id), commit.CaseId);
            state.Kind = KindOf(target);
        }
        if (SearchBox.Text.Length > 0) SearchBox.Text = "";
        if (refresh) Refresh();
        if (commit.NeedsReading) _ = ReadSerial(commit);
        return commit;
    }

    /// <summary>Đọc bìa bằng bộ đọc offline ngoài tiến trình. Kết quả cũ bị lõi bỏ qua nếu trang hay tên đã đổi trong lúc đọc.</summary>
    private async Task ReadSerial(ScanCommit commit)
    {
        var record = commit.Batch.Cases.First(c => c.Id == commit.CaseId);
        if (record.GcnPages.Count == 0) return;
        var reading = SerialReading.Unread;
        if (SerialOcr.Reader.Available)
        {
            // Lỗi nào của bộ đọc cũng chỉ là "không đọc được": hồ sơ sang Chưa có số seri, không kẹt ở Đang đọc và chặn xuất.
            try { reading = await SerialOcr.Read(state.Store.PagePath(commit.Batch.Id, record.GcnPages[0]), record.GcnPages[0].Rotation); }
            catch (Exception error) when (error is not OutOfMemoryException) { }
        }
        if (state.Store.ApplyReading(commit.Batch.Id, record.Id, record.GcnVersion, record.SerialVersion, reading.Suggestion) is null) return;
        state.Reload();
        Refresh();
        if (reading.IsContentPage) Say($"Trang đầu GCN của {CaseName(commit.Batch.Id, record.Id)} là trang nội dung, không phải bìa. Nhập số seri từ bìa.");
    }

    /// <summary>
    /// Đọc và tách file (thuần, không đụng kho) chạy nền; ghi vào kho vẫn trên luồng giao diện. Trong lúc nhận, `working` khóa
    /// các nút nhận giấy, camera, xuất, nhập và thư mục nhận, nên không có lượt ghi kho nào khác chen vào giữa hai file.
    /// </summary>
    private async void ReceiveFiles(IEnumerable<string> files, ScanTarget target)
    {
        if (working) return;
        var list = files.ToList();
        if (list.Count == 0) return;
        working = true;
        RefreshStep();
        var failures = new List<string>();
        var next = target;
        try
        {
            for (var i = 0; i < list.Count; i++)
            {
                var file = list[i];
                Say(list.Count > 1 ? $"Đang nhận file {i + 1}/{list.Count}…" : $"Đang nhận {Path.GetFileName(file)}…");
                try
                {
                    var payloads = await Task.Run(() => ScanImport.Payloads(file, Native.DecodeImage));
                    var commit = Commit(payloads, next, refresh: false);
                    // Nhiều file một lượt: file đầu mở hồ sơ, các file sau vào bước tiếp của chính hồ sơ đó rồi mới sang hồ sơ mới.
                    next = step ?? (target is ScanTarget.Gt or ScanTarget.Gcn ? target : new ScanTarget.NewCase(commit.Batch.Id));
                }
                catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException) { failures.Add($"{Path.GetFileName(file)}: {error.Message}"); }
            }
        }
        finally
        {
            working = false;
            ClearNotice();
            Refresh();
        }
        if (failures.Count > 0) MessageBox.Show(this, string.Join("\n", failures), "Có file chưa nhận được", MessageBoxButton.OK, MessageBoxImage.Warning);
    }

    private static string[]? PickFiles()
    {
        var dialog = new OpenFileDialog { Multiselect = true, Filter = "PDF và ảnh|*.pdf;*.jpg;*.jpeg;*.png;*.heic;*.tif;*.tiff;*.bmp|Mọi file|*.*" };
        return dialog.ShowDialog() == true ? dialog.FileNames : null;
    }

    private void OnAddPages(object sender, RoutedEventArgs e)
    {
        if (state.CurrentBatch is not { } batch || state.CurrentCase is not { } record || PickFiles() is not { } files) return;
        ReceiveFiles(files, state.Kind == DocumentKind.GT ? new ScanTarget.Gt(batch.Id, record.Id) : new ScanTarget.Gcn(batch.Id, record.Id));
    }

    private void OnDrop(object sender, DragEventArgs e)
    {
        if (e.Data.GetData(DataFormats.FileDrop) is string[] files) ReceiveFiles(files, NextTarget());
    }

    // MARK: Camera trên bàn

    /// <summary>Đích theo bước đang làm, hoặc hồ sơ mới của lô đang chọn, chốt lúc mở camera.</summary>
    private void OpenCamera(DeskPlan plan)
    {
        if (working) return;
        // Lưu vẫn trên luồng giao diện (kho không chạy song song), nhưng nhường một nhịp để camera kịp vẽ "Đang lưu…".
        // Danh sách chính dựng lại một lần khi đóng camera, không phải sau mỗi ảnh.
        var window = new CameraWindow(plan, async (page, target) =>
            {
                await Dispatcher.Yield(DispatcherPriority.Background);
                return Commit([page], target, fromDesk: true, refresh: false);
            },
            state.Record, state.CameraId, id => state.CameraId = id) { Owner = this };
        window.ShowDialog();
        Refresh();
    }

    private void OnCamera(object sender, RoutedEventArgs e)
    {
        if (!StepCamera.IsEnabled) return;
        var plan = step switch
        {
            ScanTarget.Gt gt => new DeskPlan(gt.BatchId, gt.CaseId, DocumentKind.GT),
            ScanTarget.Gcn gcn => new DeskPlan(gcn.BatchId, gcn.CaseId, DocumentKind.GCN),
            _ => new DeskPlan(state.EnsureTodayBatch().Id),
        };
        OpenCamera(plan);
    }

    private void OnCameraHere(object sender, RoutedEventArgs e)
    {
        if (state.CurrentBatch is { } batch && state.CurrentCase is { } record) OpenCamera(new DeskPlan(batch.Id, record.Id, state.Kind));
    }

    // MARK: Thư mục nhận

    private void PollInbox()
    {
        if (polling || working || inbox is null) return;
        polling = true;
        var scanner = inbox;
        Task.Run(() => scanner.Poll(ReceiveInbox))
            .ContinueWith(task =>
            {
                polling = false;
                if (task.IsFaulted) Say(task.Exception!.InnerException!.Message);
            }, TaskScheduler.FromCurrentSynchronizationContext());
    }

    /// <summary>
    /// Chạy trên luồng của lượt quét thư mục nhận. Đọc và tách file ở đây (thuần, không đụng kho); lưu vào kho thì về luồng giao diện.
    /// File chưa đọc được thì để nguyên trong thư mục nhận và chờ nó đổi, không lưu phần đã có.
    /// </summary>
    private InboxIntake ReceiveInbox(string path, string version)
    {
        if (Dispatcher.Invoke(() => working)) return InboxIntake.Busy;
        List<PagePayload> payloads;
        try
        {
            payloads = ScanImport.Payloads(path, Native.DecodeImage, waitingForCopy: true);
        }
        catch (SmartDocException error) when (error.Is(nameof(SmartDocException.IncompleteFile)))
        {
            Dispatcher.Invoke(() => SayInbox($"{Path.GetFileName(path)} đang chép dở vào thư mục nhận. App sẽ nhận khi chép xong."));
            return InboxIntake.WaitForChange;
        }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException)
        {
            Dispatcher.Invoke(() => SayInbox($"{Path.GetFileName(path)} trong thư mục nhận: {error.Message}"));
            return InboxIntake.WaitForChange;
        }
        return Dispatcher.Invoke(() => CommitInbox(path, version, payloads));
    }

    private InboxIntake CommitInbox(string path, string version, List<PagePayload> payloads)
    {
        if (working) return InboxIntake.Busy;
        try
        {
            if (InboxScanner.Version(path) != version) return InboxIntake.Busy;
            Commit(payloads, NextTarget());
            InboxScanner.RemoveIfUnchanged(path, version);
            if (inboxNotice) ClearNotice();
            return InboxIntake.Accepted;
        }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException)
        {
            SayInbox($"{Path.GetFileName(path)} trong thư mục nhận: {error.Message}");
            return InboxIntake.WaitForChange;
        }
    }

    private void SayInbox(string text)
    {
        Say(text);
        inboxNotice = true;
    }

    // MARK: Lô

    private void OnNewLot(object sender, RoutedEventArgs e)
    {
        Guarded(() =>
        {
            var batch = state.Store.Create(state.NewBatchName(DateOnly.FromDateTime(DateTime.Now)));
            state.Reload();
            Select(new SidebarItem.Working(batch.Id));
            step = null;
            Refresh();
        });
    }

    private async Task OpenLot(string folder, string name, bool temporary)
    {
        var report = await Task.Run(() => BatchValidator.Validate(folder));
        if (report.Cases.Count == 0 && report.OtherFiles.Count == 0)
        {
            MessageBox.Show(this, $"Trong {name} không có file PDF.", "Không có hồ sơ", MessageBoxButton.OK, MessageBoxImage.Information);
            if (temporary) AtomicFile.TryDelete(folder);
            return;
        }
        state.Opened.RemoveAll(l => l.Folder == folder);
        state.Opened.Insert(0, new OpenedLot(folder, name, report, temporary));
        Select(new SidebarItem.Opened(folder));
        SearchBox.Text = "";
        Refresh();
    }

    private async void OnOpenFolder(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog { Title = "Mở thư mục lô" };
        if (dialog.ShowDialog() != true) return;
        try { await OpenLot(dialog.FolderName, Path.GetFileName(dialog.FolderName.TrimEnd('\\')), false); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { Show(error); }
    }

    private async void OnOpenZip(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "ZIP|*.zip" };
        if (dialog.ShowDialog() != true) return;
        var folder = Path.Combine(Path.GetTempPath(), "SmartDocOpened", Guid.NewGuid().ToString("N"));
        try
        {
            await Task.Run(() => ImportLibrary.ExtractPdfs(dialog.FileName, folder));
            await OpenLot(folder, Path.GetFileNameWithoutExtension(dialog.FileName), true);
        }
        catch (Exception error) when (error is IOException or InvalidDataException or UnauthorizedAccessException or SmartDocException)
        {
            AtomicFile.TryDelete(folder);
            Show(error);
        }
    }

    private async void OnImport(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog { Title = "Chọn thư mục lô, hoặc thư mục chứa nhiều lô" };
        if (dialog.ShowDialog() != true || working) return;
        working = true;
        RefreshStep();
        Say("Đang nhập dữ liệu cũ…");
        try
        {
            var report = await Task.Run(() => state.Library.ImportFolder(dialog.FolderName));
            ClearNotice();
            state.ReloadLibrary();
            foreach (var id in report.LotIds) state.ImportedReports.Remove(id);
            if (report.LotIds.Count > 0) Select(new SidebarItem.Imported(report.LotIds[0]));
            SearchBox.Text = "";
            Refresh();
            var lines = new List<string> { $"Nhập mới {report.FilesAdded} PDF vào {report.LotsAdded + report.LotsUpdated} lô." };
            if (report.Duplicates > 0) lines.Add($"{report.Duplicates} PDF đã có, không chép lại.");
            if (report.Renamed > 0) lines.Add($"{report.Renamed} PDF trùng tên nhưng khác nội dung, giữ cả hai và đặt tên mới.");
            if (report.Unreadable > 0) lines.Add($"{report.Unreadable} PDF không mở được, đã bỏ qua.");
            if (report.SkippedZips > 0) lines.Add($"{report.SkippedZips} ZIP không dùng được, đã bỏ qua.");
            if (report.Failure is { } failure) lines.Add(failure);
            MessageBox.Show(this, string.Join("\n", lines), report.Failure is not null ? "Nhập dữ liệu dừng giữa chừng" : report.FilesAdded > 0 ? "Đã nhập dữ liệu cũ" : "Không có dữ liệu mới");
        }
        catch (Exception error) when (error is IOException or SmartDocException or UnauthorizedAccessException) { ClearNotice(); Show(error, "Chưa nhập được dữ liệu cũ"); }
        finally { working = false; ClearNotice(); RefreshStep(); }
    }

    private void OnRepair(object sender, RoutedEventArgs e)
    {
        if (state.CurrentReportCase is not { } item || state.Report(state.Selection) is not { } report || state.Selection is not { } source) return;
        var imported = source is SidebarItem.Imported;
        var opened = source is SidebarItem.Opened o ? state.Opened.FirstOrDefault(l => l.Folder == o.Folder) : null;
        new RepairWindow(item, report, imported, opened?.Name ?? report.Name, serial => Repair(item, serial, source, opened)) { Owner = this }.ShowDialog();
    }

    /// <summary>Lô đã nhập đổi tên trong thư viện. Lô mở từ ngoài được lưu một bản rồi mới đổi, nơi mở không bị đụng tới.</summary>
    private async Task<bool> Repair(CaseReport item, Serial serial, SidebarItem source, OpenedLot? opened)
    {
        if (working) return false;
        var renames = item.FileRenames(serial);
        if (renames.Count == 0) return true;
        var page = pageIndex;
        working = true;
        try
        {
            var saved = await Task.Run(() => source is SidebarItem.Imported imported
                ? state.Library.RenameFiles(imported.Id, renames)
                : state.Library.SaveOpenedLot(opened!.Folder, opened.Name, renames));
            state.ReloadLibrary();
            state.ImportedReports.Remove(saved.Id);
            pageAfterRepair = (Path.Combine(state.Library.FilesFolder(saved.Id), Naming.FileName(serial, state.Kind)), page);
            if (opened is not null) state.Close(opened);
            SearchBox.Text = "";
            Select(new SidebarItem.Imported(saved.Id), null, serial.Compact);
            Refresh();
            return true;
        }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException)
        {
            state.ReloadLibrary();
            Show(error);
            return false;
        }
        finally { working = false; }
    }

    // MARK: Xuất

    private void OnExportFolder(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog { Title = "Chọn thư mục xuất", InitialDirectory = state.ExportFolder };
        if (dialog.ShowDialog() != true) return;
        state.ExportFolder = dialog.FolderName;
        FollowInbox();
        ShowExportFolder();
    }

    private void OnExport(object sender, RoutedEventArgs e)
    {
        if (!ExportButton.IsEnabled) return;
        if (state.SelectedDay is { IsDated: true } day)
        {
            if (state.PlanDayExport(day) is { } plan) ExportDay(plan);
        }
        else if (state.CurrentBatch is { } batch) ExportLot(batch);
    }

    private void OpenExportCase(Batch batch, ExportCheck check)
    {
        var target = batch.Cases.LastOrDefault(c => check.CasesToReview.Contains(c.Id));
        if (target is null) return;
        Select(new SidebarItem.Working(batch.Id), target.Id);
        state.Kind = DocumentKind.GCN;
        Refresh();
    }

    private void ExportDay(DayExportPlan plan)
    {
        if (plan.Lots.Count == 0 && plan.Archives.All(a => a.Files.Count == 0)) { Show(SmartDocException.EmptyBatch()); return; }
        foreach (var lot in plan.Lots)
        {
            var check = BatchExporter.Check(lot);
            if (check.CanExport) continue;
            MessageBox.Show(this, string.Join("\n", check.Blockers), $"Chưa xuất được ngày {plan.Title}", MessageBoxButton.OK, MessageBoxImage.Warning);
            OpenExportCase(lot, check);
            return;
        }
        var warnings = plan.Lots.SelectMany(l => BatchExporter.Check(l).Warnings).ToList();
        if (warnings.Count > 0 && MessageBox.Show(this, string.Join("\n", warnings), $"Xuất ngày {plan.Title}?", MessageBoxButton.OKCancel, MessageBoxImage.Question) != MessageBoxResult.OK) return;
        _ = Publish(plan, ExportConflict.Refuse);
    }

    private async Task Publish(DayExportPlan plan, ExportConflict conflict)
    {
        working = true;
        RefreshStep();
        Say("Đang xuất…");
        try
        {
            var result = await Task.Run(() => BatchExporter.ExportDay(Naming.BatchName(plan.Date), plan.Lots, plan.Archives, state.Store, plan.Destination, conflict));
            foreach (var lot in plan.Lots) state.Store.MarkExported(lot.Id, lot.Revision);
            state.Reload();
            Refresh();
            ClearNotice();
            Finished(result);
        }
        catch (SmartDocException error) when (error.Is(nameof(SmartDocException.DestinationExists)))
        {
            working = false;
            ClearNotice();
            if (MessageBox.Show(this, "Thay bằng bản mới? Bản cũ sẽ được chuyển vào Thùng rác.", $"Đã có ngày {plan.Title} ở thư mục xuất", MessageBoxButton.OKCancel, MessageBoxImage.Question) == MessageBoxResult.OK)
                await Publish(plan, ExportConflict.Replace);
        }
        catch (UnreadableDayPage error)
        {
            ClearNotice();
            Show(error, $"Chưa xuất được ngày {plan.Title}");
            var lot = plan.Lots.First(l => l.Id == error.BatchId);
            var record = lot.Cases.FirstOrDefault(c => c.ParsedSerial is { } s && Enum.GetValues<DocumentKind>().Any(k => Naming.FileName(s, k) == error.File));
            Select(new SidebarItem.Working(error.BatchId), record?.Id);
            Refresh();
        }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException) { ClearNotice(); Show(error, $"Chưa xuất được ngày {plan.Title}"); }
        finally { working = false; ClearNotice(); RefreshStep(); }
    }

    private void ExportLot(Batch batch)
    {
        var check = BatchExporter.Check(batch);
        if (!check.CanExport)
        {
            MessageBox.Show(this, string.Join("\n", check.Blockers), $"Chưa xuất được lô {batch.Name}", MessageBoxButton.OK, MessageBoxImage.Warning);
            OpenExportCase(batch, check);
            return;
        }
        if (check.Warnings.Count > 0 && MessageBox.Show(this, string.Join("\n", check.Warnings), $"Xuất lô {batch.Name}?", MessageBoxButton.OKCancel, MessageBoxImage.Question) != MessageBoxResult.OK) return;
        _ = PublishLot(batch, ExportConflict.Refuse);
    }

    private async Task PublishLot(Batch batch, ExportConflict conflict)
    {
        working = true;
        RefreshStep();
        Say("Đang xuất…");
        var destination = state.ExportFolder;
        try
        {
            var result = await Task.Run(() => BatchExporter.Export(batch, state.Store, destination, conflict));
            state.Store.MarkExported(batch.Id, batch.Revision);
            state.Reload();
            Refresh();
            ClearNotice();
            Finished(result);
        }
        catch (SmartDocException error) when (error.Is(nameof(SmartDocException.DestinationExists)))
        {
            working = false;
            ClearNotice();
            if (MessageBox.Show(this, "Thay bằng bản mới? Bản cũ sẽ được chuyển vào Thùng rác.", $"Đã có lô {batch.Name} ở thư mục xuất", MessageBoxButton.OKCancel, MessageBoxImage.Question) == MessageBoxResult.OK)
                await PublishLot(batch, ExportConflict.Replace);
        }
        catch (Exception error) when (error is SmartDocException or IOException or UnauthorizedAccessException) { ClearNotice(); Show(error, $"Chưa xuất được lô {batch.Name}"); }
        finally { working = false; ClearNotice(); RefreshStep(); }
    }

    /// <summary>Explorer mở ngay trên file ZIP là lời báo xong; không thêm dòng "Đã xuất".</summary>
    private void Finished(ExportResult result)
    {
        if (result.KeptBackup is { } backup) MessageBox.Show(this, $"Bản cũ vẫn được giữ tại:\n{backup}", "Bản xuất cũ chưa vào được Thùng rác");
        System.Diagnostics.Process.Start("explorer.exe", $"/select,\"{result.Zip}\"");
    }
}
