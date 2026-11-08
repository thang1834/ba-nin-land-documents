# Giao diện web ở khay hệ thống (gọi từ chay_giao_dien_khay.bat). Cùng Python, cùng kiểm tra và cùng lệnh streamlit như
# chay_giao_dien.bat, khác ở chỗ không có cửa sổ đen: stdout/stderr của Streamlit ghi data\_he_thong\log_giao_dien\khay.log,
# lỗi khi khởi động báo bằng hộp thoại, biểu tượng ở khay có menu Mở giao diện / Mở nhật ký / Thoát (Thoát tắt luôn việc đang chạy,
# như đóng cửa sổ đen). Chỉ dùng PowerShell + .NET có sẵn của Windows, không cần thư viện thêm. File này phải lưu UTF-8 có BOM
# (PowerShell 5.1 đọc file không BOM theo bảng mã ANSI → chữ có dấu vỡ).
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$goc = $PSScriptRoot
$url = 'http://127.0.0.1:8501'
$ten = 'Bá Nin Land Documents'
$log = Join-Path $goc 'data\_he_thong\log_giao_dien\khay.log'

function Bao([string]$loi) { [System.Windows.Forms.MessageBox]::Show($loi, $ten, 'OK', 'Error') | Out-Null }
function Chay-An([string]$exe, [string]$doi_so) {               # chạy không cửa sổ, chờ xong, trả mã thoát
    (Start-Process -FilePath $exe -ArgumentList $doi_so -WindowStyle Hidden -Wait -PassThru).ExitCode
}
function Dang-Song {
    try { (Invoke-WebRequest -Uri "$url/_stcore/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $false }
}

try {
    Set-Location $goc
    $env:PYTHONUTF8 = '1'
    $py = 'python'
    if (Test-Path (Join-Path $goc 'python\python.exe')) {      # bản đóng gói có Python riêng, không lẫn thư viện cài trên máy
        $py = Join-Path $goc 'python\python.exe'
        $env:PYTHONNOUSERSITE = '1'
        Remove-Item Env:PYTHONHOME, Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    if (Dang-Song) {                                             # bấm đúp lần hai: không chạy thêm bản nữa, chỉ mở trình duyệt
        Start-Process $url
        exit 0
    }
    if (Chay-An $py '-c "import streamlit"') { Bao "Chua cai streamlit. Chay:  pip install -r requirements.txt"; exit 1 }
    # Bản streamlit cũ hơn mức requirements.txt đòi (pip không tự nâng khi đã có bản cũ) thì trang vỡ TypeError
    if (Chay-An $py '-c "import sys, streamlit; sys.exit(tuple(int(x) for x in streamlit.__version__.split(''.'')[:2]) < (1, 52))"') {
        Bao "Streamlit qua cu, can ban 1.52 tro len. Chay:  pip install -r requirements.txt --upgrade"; exit 1
    }

    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    $lenh = "`"$py`" -X utf8 -u -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false > `"$log`" 2>&1"
    $proc = Start-Process -FilePath 'cmd.exe' -ArgumentList "/c `"$lenh`"" -WorkingDirectory $goc -WindowStyle Hidden -PassThru

    $khay = New-Object System.Windows.Forms.NotifyIcon
    $exe = if (Test-Path $py) { $py } else { (Get-Command $py).Source }
    try { $khay.Icon = [System.Drawing.Icon]::ExtractAssociatedIcon($exe) } catch { $khay.Icon = [System.Drawing.SystemIcons]::Application }
    $khay.Text = "$ten — $url"
    $menu = New-Object System.Windows.Forms.ContextMenuStrip
    $mo = $menu.Items.Add('Mở giao diện')
    $mo.Font = New-Object System.Drawing.Font($mo.Font, [System.Drawing.FontStyle]::Bold)
    $mo.add_Click({ Start-Process $url })
    $menu.Items.Add('Mở nhật ký').add_Click({ Start-Process notepad.exe "`"$log`"" })
    $menu.Items.Add('-') | Out-Null
    $menu.Items.Add('Thoát').add_Click({
        $khay.Visible = $false
        Chay-An 'taskkill.exe' "/PID $($proc.Id) /T /F" | Out-Null   # tắt cmd + python + việc đang chạy (như đóng cửa sổ đen)
        [System.Windows.Forms.Application]::Exit()
    })
    $khay.ContextMenuStrip = $menu
    $khay.add_DoubleClick({ Start-Process $url })
    $khay.Visible = $true
    $khay.ShowBalloonTip(3000, $ten, 'Đang khởi động giao diện, trình duyệt sẽ tự mở…', 'Info')

    # Mỗi giây: server lên thì mở trình duyệt một lần; server tắt (lỗi, cổng bận…) thì báo và thoát
    $da_mo = $false
    $dem = 0
    $timer = New-Object System.Windows.Forms.Timer
    $timer.Interval = 1000
    $timer.add_Tick({
        if ($proc.HasExited) {
            $timer.Stop(); $khay.Visible = $false
            Bao "Giao diện đã tắt. Xem nhật ký:`n$log"
            [System.Windows.Forms.Application]::Exit()
            return
        }
        if ($da_mo) { return }
        $script:dem++
        if (Dang-Song) {
            $script:da_mo = $true
            Start-Process $url
            $khay.ShowBalloonTip(5000, $ten, 'Giao diện đang chạy ở khay. Chuột phải biểu tượng này → Thoát để tắt.', 'Info')
        } elseif ($dem -ge 90) {
            $script:da_mo = $true
            $khay.ShowBalloonTip(5000, $ten, 'Giao diện chưa lên sau 90 giây — xem nhật ký (chuột phải → Mở nhật ký).', 'Warning')
        }
    })
    $timer.Start()
    [System.Windows.Forms.Application]::Run()
    $khay.Dispose()
} catch {
    Bao "Không khởi động được giao diện: $_"
    exit 1
}
