using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using SmartDoc.Core;
using Windows.Graphics.Imaging;
using Windows.Media.Capture;
using Windows.Media.Capture.Frames;
using Windows.Media.MediaProperties;
using WpfFrame = System.Windows.Media.Imaging.BitmapFrame;

namespace SmartDoc.App;

/// <summary>
/// Xem trực tiếp camera USB (MediaCapture, chạy được không cần gói MSIX) và chụp từng trang. Camera chỉ bật khi người dùng
/// đã chọn trong danh sách, hoặc đã chọn lần trước. Đích của mỗi ảnh chốt lúc bấm chụp; ảnh chưa lưu được giữ lại để thử lại.
/// </summary>
public partial class CameraWindow : Window
{
    private readonly DeskPlan plan;
    private readonly Func<PagePayload, ScanTarget, Task<ScanCommit>> save;
    private readonly Func<Guid, Guid, CaseRecord?> record;
    private readonly string? remembered;
    private readonly Action<string> remember;
    private MediaCapture? capture;
    private MediaFrameReader? reader;
    private WriteableBitmap? bitmap;
    private bool drawing;
    private bool saving;
    private (PagePayload Page, ScanTarget Target)? pending;

    public CameraWindow(DeskPlan plan, Func<PagePayload, ScanTarget, Task<ScanCommit>> save, Func<Guid, Guid, CaseRecord?> record,
        string? rememberedCamera, Action<string> rememberCamera)
    {
        this.plan = plan;
        this.save = save;
        this.record = record;
        remembered = rememberedCamera;
        remember = rememberCamera;
        InitializeComponent();
        Loaded += async (_, _) => { ShowPlan(); await Refresh(); };
        Closing += OnClosing;
        Closed += async (_, _) => await Stop();
        PreviewKeyDown += (_, e) =>
        {
            // Phím cách chỉ thuộc về chỗ khác khi danh sách camera đang mở hoặc đang gõ chữ. Chọn camera xong, focus còn
            // nằm trên danh sách đã đóng thì phím cách vẫn chụp.
            if (e.Key != Key.Space || Devices.IsDropDownOpen || Keyboard.FocusedElement is TextBox) return;
            // Giữ phím không chụp liên tiếp. Phím lặp cũng dừng ở đây, không rơi xuống nút đang có focus thành một lần bấm nữa.
            e.Handled = true;
            if (!e.IsRepeat) OnShoot(this, new RoutedEventArgs());
        };
    }

    private CaseRecord? Current => plan.CaseId is { } id ? record(plan.BatchId, id) : null;

    private bool CanChangePlan => !saving && pending is null;

    private void ShowPlan()
    {
        var current = Current;
        CaseName.Text = current?.DisplayName ?? "Hồ sơ mới";
        PickGcn.Content = $"GCN · {current?.GcnPages.Count ?? 0}";
        PickGt.Content = $"GT · {current?.GtPages.Count ?? 0}";
        PickGcn.IsChecked = plan.Kind == DocumentKind.GCN;
        PickGt.IsChecked = plan.Kind == DocumentKind.GT;
        PickGcn.IsEnabled = PickGt.IsEnabled = CanChangePlan;
        Next.IsEnabled = current is not null && CanChangePlan;
        PendingBar.Visibility = pending is null ? Visibility.Collapsed : Visibility.Visible;
        Shoot.IsEnabled = !saving && pending is null && bitmap is not null;
        Shoot.Text = saving ? "Đang lưu…" : pending is not null ? "Lưu ảnh trước đã" : "Chụp (phím cách)";
        Empty.Visibility = bitmap is null ? Visibility.Visible : Visibility.Collapsed;
    }

    /// <summary>Focus về nút Chụp để phím cách và Enter chụp ngay. Không giật focus khi danh sách camera đang mở.</summary>
    private void FocusShoot()
    {
        if (Shoot.IsEnabled && !Devices.IsDropDownOpen) Shoot.Focus();
    }

    /// <summary>Khung đen không nói gì. Khi chưa có hình, nói rõ lý do và việc làm tiếp ngay giữa khung.</summary>
    private void ShowEmpty(string title, string text)
    {
        EmptyTitle.Text = title;
        EmptyText.Text = text;
        Status.Text = title;
        Empty.Visibility = Visibility.Visible;
    }

    // MARK: Camera

    private async Task Refresh()
    {
        List<MediaFrameSourceGroup> cameras;
        try
        {
            var groups = await MediaFrameSourceGroup.FindAllAsync();
            cameras = groups.Where(g => g.SourceInfos.Any(s => s.SourceKind == MediaFrameSourceKind.Color)).ToList();
        }
        catch (Exception error) when (error is COMException or UnauthorizedAccessException)
        {
            await Stop();
            Devices.ItemsSource = null;
            ShowEmpty("Không truy vấn được camera", $"Windows không trả về danh sách camera. Kiểm tra quyền Camera trong Cài đặt rồi bấm Làm mới. {error.Message}");
            ShowPlan();
            return;
        }
        var chosen = Devices.SelectedItem as MediaFrameSourceGroup;
        Devices.ItemsSource = cameras;
        var keep = cameras.FirstOrDefault(g => g.Id == chosen?.Id) ?? cameras.FirstOrDefault(g => g.Id == remembered);
        if (keep is not null)
        {
            if (keep != chosen) Devices.SelectedItem = keep;
        }
        else
        {
            await Stop();
            if (cameras.Count == 0) ShowEmpty("Không thấy camera", "Cắm camera USB (hoặc iPhone qua app camera của hãng) rồi bấm Làm mới danh sách. Không có camera vẫn thêm được hồ sơ từ file ở cửa sổ chính.");
            else ShowEmpty("Chưa chọn camera", $"Có {cameras.Count} camera. Chọn một ở danh sách phía trên; app không tự bật camera nào và sẽ nhớ lựa chọn cho lần sau.");
        }
        ShowPlan();
    }

    private async void OnRefresh(object sender, RoutedEventArgs e) => await Refresh();

    private async void OnDevice(object sender, SelectionChangedEventArgs e)
    {
        await Stop();
        if (Devices.SelectedItem is not MediaFrameSourceGroup group) { ShowPlan(); return; }
        ShowEmpty("Đang mở camera…", group.DisplayName);
        try
        {
            capture = new MediaCapture();
            capture.Failed += (_, args) => Dispatcher.BeginInvoke(() =>
            {
                bitmap = null;
                Preview.Source = null;
                ShowEmpty("Mất kết nối camera", $"Kiểm tra cáp rồi chọn lại camera ở danh sách phía trên. {args.Message}");
                ShowPlan();
            });
            await capture.InitializeAsync(new MediaCaptureInitializationSettings
            {
                SourceGroup = group,
                SharingMode = MediaCaptureSharingMode.ExclusiveControl,
                StreamingCaptureMode = StreamingCaptureMode.Video,
                MemoryPreference = MediaCaptureMemoryPreference.Cpu,
            });
            var source = capture.FrameSources.Values.First(s => s.Info.SourceKind == MediaFrameSourceKind.Color);
            var best = source.SupportedFormats.OrderByDescending(f => f.VideoFormat.Width * f.VideoFormat.Height).FirstOrDefault();
            if (best is not null) await source.SetFormatAsync(best);
            reader = await capture.CreateFrameReaderAsync(source, MediaEncodingSubtypes.Bgra8);
            reader.FrameArrived += OnFrame;
            await reader.StartAsync();
            Format.Text = best is null ? "" : $"{best.VideoFormat.Width} × {best.VideoFormat.Height}";
            Status.Text = $"Đang dùng {group.DisplayName}";
            remember(group.Id);
        }
        catch (Exception error) when (error is UnauthorizedAccessException or COMException or InvalidOperationException)
        {
            await Stop();
            ShowEmpty("Chưa mở được camera", $"Bật quyền Camera cho ứng dụng trong Cài đặt Windows, hoặc chọn camera khác. {error.Message}");
        }
        ShowPlan();
    }

    private void OnFrame(MediaFrameReader sender, MediaFrameArrivedEventArgs args)
    {
        using var frame = sender.TryAcquireLatestFrame();
        var source = frame?.VideoMediaFrame?.SoftwareBitmap;
        if (source is null || drawing) return;
        drawing = true;
        var converted = SoftwareBitmap.Convert(source, BitmapPixelFormat.Bgra8, BitmapAlphaMode.Ignore);
        var (width, height) = (converted.PixelWidth, converted.PixelHeight);
        var pixels = new byte[width * height * 4];
        converted.CopyToBuffer(pixels.AsBuffer());
        converted.Dispose();
        Dispatcher.BeginInvoke(() =>
        {
            // Đang lưu thì giữ nguyên khung hình lúc bấm chụp: ảnh được nén sau một nhịp vẽ, khung mới không được chen vào.
            if (saving) { drawing = false; return; }
            var first = bitmap is null;
            if (bitmap is null || bitmap.PixelWidth != width || bitmap.PixelHeight != height)
            {
                bitmap = new WriteableBitmap(width, height, 96, 96, PixelFormats.Bgra32, null);
                Preview.Source = bitmap;
            }
            bitmap.WritePixels(new Int32Rect(0, 0, width, height), pixels, width * 4, 0);
            drawing = false;
            if (first) { ShowPlan(); FocusShoot(); }
        });
    }

    private async Task Stop()
    {
        if (reader is not null)
        {
            reader.FrameArrived -= OnFrame;
            try { await reader.StopAsync(); } catch (COMException) { }
            reader.Dispose();
            reader = null;
        }
        capture?.Dispose();
        capture = null;
        bitmap = null;
        Preview.Source = null;
        Format.Text = "";
        drawing = false;
    }

    // MARK: Chụp và lưu

    private async void OnShoot(object sender, RoutedEventArgs e)
    {
        if (saving || pending is not null) return;
        if (bitmap is not { } frame) { Status.Text = "Chưa có hình từ camera."; return; }
        // Chốt đích và khung hình lúc bấm chụp: đổi loại giấy hay camera trong lúc lưu không chuyển hướng ảnh này.
        await Store(() => Encode(frame), plan.Target);
    }

    /// <summary>JPEG cỡ đầy đủ của khung hình. Chạy trên luồng giao diện vì WriteableBitmap đang hiển thị thuộc luồng này.</summary>
    private static PagePayload Encode(WriteableBitmap frame)
    {
        var encoder = new JpegBitmapEncoder { QualityLevel = 92 };
        encoder.Frames.Add(WpfFrame.Create(new FormatConvertedBitmap(frame, PixelFormats.Bgr24, null, 0)));
        using var output = new MemoryStream();
        encoder.Save(output);
        return new PagePayload(output.ToArray(), "jpg", frame.PixelWidth, frame.PixelHeight);
    }

    /// <summary>
    /// Nén JPEG và ghi file đều chặn luồng giao diện. Bật "Đang lưu…" rồi nhường một nhịp cho cửa sổ vẽ lại trước khi
    /// vào phần việc đó; trong lúc này cửa sổ không đóng được và khung xem đứng yên ở hình vừa chụp.
    /// </summary>
    private async Task Store(Func<PagePayload> shot, ScanTarget target)
    {
        // Nút Chụp bị khóa trong lúc lưu nên mất focus; lưu xong trả focus lại cho nó.
        var refocus = Shoot.IsKeyboardFocused;
        saving = true;
        ShowPlan();
        PagePayload? page = null;
        try
        {
            await Dispatcher.Yield(DispatcherPriority.Background);
            page = shot();
            var commit = await save(page, target);
            pending = null;
            plan.DidSave(commit.CaseId);
            var kind = target is ScanTarget.Gt or ScanTarget.NewCaseFromGT ? DocumentKind.GT : DocumentKind.GCN;
            var count = commit.Batch.Cases.FirstOrDefault(c => c.Id == commit.CaseId)?.Pages(kind).Count ?? 0;
            Notice.Text = $"Đã lưu trang {count} của {kind}." + (commit.NeedsReading ? " Đang đọc số seri trên bìa." : "");
        }
        catch (Exception error) when (page is not null && error is SmartDocException or IOException or UnauthorizedAccessException)
        {
            pending = (page, target);
            Notice.Text = $"Chưa lưu được trang vừa chụp. {error.Message}";
        }
        finally
        {
            saving = false;
            ShowPlan();
            if (refocus) FocusShoot();
        }
    }

    private async void OnRetry(object sender, RoutedEventArgs e)
    {
        if (pending is { } shot && !saving) await Store(() => shot.Page, shot.Target);
    }

    /// <summary>Chỉ khi người dùng chủ động bỏ ảnh.</summary>
    private void OnDiscard(object sender, RoutedEventArgs e)
    {
        if (saving) return;
        pending = null;
        Notice.Text = "Đã bỏ ảnh chưa lưu.";
        ShowPlan();
    }

    private void OnKind(object sender, RoutedEventArgs e)
    {
        if (!IsLoaded || !CanChangePlan) return;
        var kind = PickGt.IsChecked == true ? DocumentKind.GT : DocumentKind.GCN;
        if (kind != plan.Kind) plan.Show(kind);
        ShowPlan();
    }

    private void OnNextCase(object sender, RoutedEventArgs e)
    {
        if (!CanChangePlan) return;
        plan.NextCase();
        Notice.Text = "";
        ShowPlan();
    }

    /// <summary>
    /// Mọi đường đóng cửa sổ đều qua đây: nút Kết thúc, Esc, nút X trên thanh tiêu đề, Alt+F4.
    /// Đang lưu thì chưa đóng; còn ảnh chưa lưu được thì hỏi trước khi bỏ.
    /// </summary>
    private void OnClosing(object? sender, CancelEventArgs e)
    {
        if (saving) { e.Cancel = true; return; }
        if (pending is not null && MessageBox.Show(this, "Ảnh vừa chụp chưa lưu được sẽ bị bỏ.", "Kết thúc đợt chụp?",
                MessageBoxButton.OKCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel) != MessageBoxResult.OK) e.Cancel = true;
    }

    /// <summary>
    /// Nút Kết thúc ở khung giữa. Nút Kết thúc bên phải là IsCancel: WPF tự đóng hộp thoại sau khi bấm hoặc nhấn Esc,
    /// nên không gắn hàm này vào đó, kẻo câu hỏi bỏ ảnh hiện hai lần khi người dùng chọn giữ lại.
    /// </summary>
    private void OnFinish(object sender, RoutedEventArgs e) => Close();
}
