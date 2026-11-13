using System.Threading;
using System.Windows;

namespace SmartDoc.App;

public partial class App : Application
{
    private Mutex? instance;

    /// <summary>Một phiên bản mỗi người dùng: hai bản cùng ghi kho lô và cùng đọc thư mục nhận sẽ nhận trùng hoặc hỏng kho.</summary>
    protected override void OnStartup(StartupEventArgs e)
    {
        instance = new Mutex(true, @"Local\SmartDocScanner.SingleInstance", out var first);
        if (!first)
        {
            MessageBox.Show("SmartDoc Scanner đang chạy. Dùng cửa sổ đã mở.", "SmartDoc Scanner", MessageBoxButton.OK, MessageBoxImage.Information);
            Shutdown();
            return;
        }
        base.OnStartup(e);
    }

    protected override void OnExit(ExitEventArgs e)
    {
        instance?.Dispose();
        base.OnExit(e);
    }
}
