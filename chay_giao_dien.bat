<# : chay_giao_dien.bat — phần cmd ở trên, phần PowerShell (ẩn vào khay) ở dưới; PowerShell coi cả khối cmd này là chú thích
@echo off
rem Khởi động giao diện web cục bộ (chỉ máy này truy cập được: http://127.0.0.1:8501). Menu: 1 mở trình duyệt (giữ cửa sổ đen),
rem 2 ẩn vào khay hệ thống (cmd gọi powershell đọc lại chính file này — phần PowerShell ở dưới), 3 thoát.
rem File lưu UTF-8 KHÔNG BOM (BOM làm hỏng dòng đầu file), xuống dòng CRLF (.gitattributes). Phần cmd không được chứa
rem hai ký tự đóng chú thích khối của PowerShell (dấu thăng + dấu lớn hơn).
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
rem Ban dong goi (dong_goi\dong_goi.py) co Python rieng trong python\: dung no, khong lan thu vien cai tren may
set "PY=python"
if exist "%~dp0python\python.exe" (
  set "PY=%~dp0python\python.exe"
  set PYTHONNOUSERSITE=1
  set PYTHONHOME=
  set PYTHONPATH=
)
"%PY%" -c "import streamlit" 2>nul
if errorlevel 1 (
  echo Chua cai streamlit. Chay:  pip install -r requirements.txt
  pause
  exit /b 1
)
rem Ban streamlit cu hon muc requirements.txt doi (pip khong tu nang khi da co ban cu) thi trang vo TypeError
"%PY%" -c "import sys, streamlit; sys.exit(tuple(int(x) for x in streamlit.__version__.split('.')[:2]) < (1, 52))" 2>nul
if errorlevel 1 (
  echo Streamlit qua cu, can ban 1.52 tro len. Chay:  pip install -r requirements.txt --upgrade
  pause
  exit /b 1
)
echo.
echo   Ba Nin Land Documents - giao dien web  http://127.0.0.1:8501
echo.
echo   1  Mo trinh duyet          (giu cua so nay; dong cua so = tat giao dien)
echo   2  An vao khay he thong    (khong cua so; chuot phai bieu tuong o khay -^> Thoat)
echo   3  Thoat
echo.
choice /c 123 /n /m "  Chon [1-3]: "
if errorlevel 3 exit /b 0
if errorlevel 2 (
  set "GTDD_BAT=%~f0"
  set "GTDD_GOC=%~dp0"
  set "GTDD_PY=%PY%"
  start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)"
  exit /b 0
)
echo Mo trinh duyet tai http://127.0.0.1:8501  (dong cua so nay de tat giao dien)
rem Tu mo trinh duyet khi server tra loi (toi da 90 giay); khong dung --server.headless false vi streamlit se hoi email lan dau
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 90; $i++) { try { Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop | Out-Null; Start-Process http://127.0.0.1:8501; break } catch { Start-Sleep 1 } }"
"%PY%" -X utf8 -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
pause
exit /b
#>
# ---------------------------------------------------------------------------------------------------------------------
# Ẩn vào khay hệ thống (menu 2). Chạy bằng PowerShell 5.1 + WinForms có sẵn của Windows, không thêm thư viện. cmd ở trên đã
# chọn Python và kiểm streamlit rồi, truyền sang bằng GTDD_PY / GTDD_GOC (PYTHONUTF8, PYTHONNOUSERSITE… được kế thừa).
# Streamlit chạy ngầm, stdout/stderr ghi data\_he_thong\log_giao_dien\khay.log thay cho cửa sổ đen; biểu tượng ở khay có menu
# Mở giao diện / Mở nhật ký / Thoát (Thoát = taskkill cả cây, tắt luôn việc đang chạy như đóng cửa sổ đen); server lên thì tự
# mở trình duyệt, tắt (cổng bận, lỗi…) thì hộp thoại báo rồi thoát. Bấm đúp file lần hai khi đang chạy thì chỉ mở trình duyệt.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$goc = $env:GTDD_GOC
$py = $env:GTDD_PY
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
    if (Dang-Song) {                                             # giao diện đang chạy sẵn: không chạy thêm, chỉ mở trình duyệt
        Start-Process $url
        exit 0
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
