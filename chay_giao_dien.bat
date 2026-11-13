<# : chay_giao_dien.bat — phần cmd ở trên, phần PowerShell (ẩn vào khay) ở dưới; PowerShell coi cả khối cmd này là chú thích
@echo off
setlocal
rem Khởi động giao diện web cục bộ (chỉ máy này truy cập được: http://127.0.0.1:8501). Menu: 1 mở trình duyệt (giữ cửa sổ đen),
rem 2 ẩn vào khay hệ thống (cmd gọi powershell đọc lại chính file này — phần PowerShell ở dưới), 3 thoát.
rem Cả hai chế độ chạy kèm máy chủ tiếp nhận hồ sơ từ điện thoại trong mạng LAN (scripts\may_chu_tiep_nhan.py, cổng 8510 =
rem config.MAY_CHU_CONG, nhật ký data\_he_thong\log_giao_dien\tiep_nhan.log); điện thoại vào được cần mở cổng trên tường lửa một lần:
rem chạy mo_cong_tiep_nhan.ps1 (hỏi quyền quản trị).
rem Tham số "khay" (chay_giao_dien.bat khay — shortcut "Khởi động cùng Windows" trong shell:startup gọi qua conhost --headless, 09/11/2026):
rem vào thẳng chế độ khay, không menu, không tự mở trình duyệt, không cửa sổ nào; lỗi kiểm tra hiện hộp thoại thay cho pause.
rem File lưu UTF-8 KHÔNG BOM (BOM làm hỏng dòng đầu file), xuống dòng CRLF (.gitattributes). Phần cmd không được chứa
rem hai ký tự đóng chú thích khối của PowerShell (dấu thăng + dấu lớn hơn).
chcp 65001 >nul
cd /d "%~dp0"
if /i "%~1"=="khay" set "GTDD_KHAY_THANG=1"
set PYTHONUTF8=1
rem Ban dong goi (dong_goi\dong_goi.py) co Python rieng trong python\: dung no, khong lan thu vien cai tren may
set "PY=python"
if exist "%~dp0python\python.exe" (
  set "PY=%~dp0python\python.exe"
  set PYTHONNOUSERSITE=1
  set PYTHONHOME=
  set PYTHONPATH=
)
"%PY%" -c "import fastapi, uvicorn, python_multipart" 2>nul
if errorlevel 1 (
  call :bao "Chua cai thu vien giao dien: fastapi, uvicorn, python-multipart. Chay:  pip install -r requirements.txt -c constraints.txt"
  exit /b 1
)
rem Ban dung giao dien web (Vue) nam san trong ui\web\dist: goi dong san va ma nguon nhanh chinh deu co; thieu thi may chu tu choi chay
if not exist "%~dp0ui\web\dist\index.html" (
  call :bao "Chua co ban dung giao dien web ui\web\dist. Lay lai ma nguon: git pull, hoac dung:  cd ui\web ; npm ci ; npm run build"
  exit /b 1
)
set "GTDD_BAT=%~f0"
set "GTDD_GOC=%~dp0"
set "GTDD_PY=%PY%"
rem Tham so khay: chay thang phan khay (khong start — powershell o lai console an cua conhost --headless, cmd cho toi khi Thoat;
rem khong -WindowStyle Hidden de go tay trong terminal khong bi an cua so)
if defined GTDD_KHAY_THANG (
  set "GTDD_CHE_DO=khay"
  powershell -NoProfile -ExecutionPolicy Bypass -Command "iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)"
  exit /b 0
)
rem Menu mui ten (len/xuong + Enter, hoac phim 1-3, Esc = thoat): phan PowerShell cuoi file ve menu khi GTDD_CHE_DO=menu, tra ma 1-3
set "GTDD_CHE_DO=menu"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)"
if errorlevel 3 exit /b 0
if errorlevel 2 (
  set "GTDD_CHE_DO=khay"
  start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)"
  exit /b 0
)
echo Mo trinh duyet tai http://127.0.0.1:8501  (dong cua so nay de tat giao dien)
rem Tu mo trinh duyet khi may chu giao dien tra loi dung dau cua ung dung nay (gtdd-giao-dien), toi da 90 giay
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 90; $i++) { try { $r = Invoke-WebRequest http://127.0.0.1:8501/api/he-thong/suc-khoe -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop; if ($r.Content -match 'gtdd-giao-dien') { Start-Process http://127.0.0.1:8501; break } } catch { }; Start-Sleep 1 }"
rem May chu tiep nhan ho so (cong 8510) chay cung console (start /b): dong cua so nay la tat ca hai; stdout/stderr ghi tiep_nhan.log
if not exist "data\_he_thong\log_giao_dien" mkdir "data\_he_thong\log_giao_dien"
start /b "" "%PY%" -X utf8 scripts\may_chu_tiep_nhan.py > "data\_he_thong\log_giao_dien\tiep_nhan.log" 2>&1
"%PY%" -X utf8 scripts\may_chu_giao_dien.py --cong 8501
pause
exit /b
:bao
rem In cau bao loi; chay cung Windows (khong co cua so) thi hop thoai thay cho pause
echo %~1
if defined GTDD_KHAY_THANG (
  set "GTDD_BAO=%~1"
  powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show($env:GTDD_BAO, 'Ba Nin Land Documents')"
) else pause
exit /b
#>
# ---------------------------------------------------------------------------------------------------------------------
# Phần PowerShell (5.1 + .NET có sẵn của Windows, không thêm thư viện), cmd ở trên gọi với GTDD_CHE_DO = menu hoặc khay.
# menu: vẽ menu chọn bằng mũi tên ↑↓ + Enter (hoặc phím 1–3, Esc = thoát) ngay trong cửa sổ cmd, thoát với mã 1–3.
# khay: ẩn vào khay hệ thống. cmd đã chọn Python, kiểm thư viện và bản dựng web, truyền sang bằng GTDD_PY / GTDD_GOC (PYTHONUTF8,
# PYTHONNOUSERSITE… được kế thừa). Máy chủ giao diện (scripts\may_chu_giao_dien.py, FastAPI + Vue) chạy ngầm, stdout/stderr ghi
# data\_he_thong\log_giao_dien\khay.log thay cho
# cửa sổ đen (mỗi lần chạy một file mới; hai lần chạy trước giữ ở khay.1.log, khay.2.log — tắt rồi mở lại không mất nhật ký của lần
# vừa hỏng). Lỗi không lường trước của một yêu cầu còn được máy chủ ghi nối kèm mã lỗi vào loi_giao_dien.log cùng thư mục, ở cả hai
# chế độ (ui\api\loi.py); biểu tượng ở khay có menu Mở giao diện / Mở nhật ký / Mở nhật ký tiếp nhận / Khởi động cùng Windows (dấu tích) / Thoát
# (Thoát = taskkill cả cây, tắt luôn việc đang chạy như đóng cửa sổ đen; không bỏ đăng ký khởi động); server lên thì tự mở trình
# duyệt, tắt (cổng bận, lỗi…) thì hộp thoại báo rồi thoát. Bấm đúp file lần hai khi đang chạy thì chỉ mở trình duyệt.
# Máy chủ tiếp nhận (scripts\may_chu_tiep_nhan.py, cổng 8510, 09/11/2026) chạy ngầm cùng lúc, ghi tiep_nhan.log cạnh khay.log; nó tắt
# thì chỉ balloon cảnh báo (khay vẫn chạy); Thoát tắt cả hai. Bấm đúp lần hai mà máy chủ tiếp nhận không trả lời thì khởi động lại nó.
# Khởi động cùng Windows (09/11/2026): shortcut "<tên>.lnk" trong thư mục Startup của người dùng (shell:startup, không cần quyền
# quản trị) chạy conhost --headless "<file .bat này>" khay → không cửa sổ, không tự mở trình duyệt (GTDD_KHAY_THANG=1). Chọn menu 2
# mà chưa có shortcut và chưa từng tắt → tự tạo, báo một dòng; bỏ tích trong menu → xóa shortcut + ghi file đánh dấu
# data\_he_thong\khay_khong_khoi_dong_cung_windows.txt để lần sau không tự bật lại; tích lại → tạo shortcut, xóa file đánh dấu.
$ErrorActionPreference = 'Stop'

if ($env:GTDD_CHE_DO -eq 'menu') {
    $muc = @('Mo trinh duyet          (giu cua so nay; dong cua so = tat giao dien)',
             'An vao khay he thong    (khong cua so; chuot phai bieu tuong o khay -> Thoat)',
             'Thoat')
    Write-Host ''
    Write-Host '  Ba Nin Land Documents - giao dien web  http://127.0.0.1:8501'
    Write-Host '  Mui ten len / xuong roi Enter (hoac phim 1-3, Esc = thoat)'
    Write-Host ''
    $chon = 0
    $y0 = [Console]::CursorTop
    [Console]::CursorVisible = $false
    try {
        while ($true) {
            [Console]::SetCursorPosition(0, $y0)
            for ($i = 0; $i -lt $muc.Count; $i++) {
                $dong = '  {0} {1}  {2}' -f $(if ($i -eq $chon) { '>' } else { ' ' }), ($i + 1), $muc[$i]
                if ($i -eq $chon) { Write-Host $dong -ForegroundColor Black -BackgroundColor White }
                else { Write-Host $dong }
            }
            $phim = [Console]::ReadKey($true)
            switch ($phim.Key) {
                'UpArrow'   { $chon = ($chon + $muc.Count - 1) % $muc.Count }
                'DownArrow' { $chon = ($chon + 1) % $muc.Count }
                'Enter'     { Write-Host ''; exit ($chon + 1) }
                'Escape'    { Write-Host ''; exit 3 }
                default     { if ($phim.KeyChar -match '^[1-3]$') { Write-Host ''; exit [int]$phim.KeyChar.ToString() } }
            }
        }
    } finally { [Console]::CursorVisible = $true }
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$goc = $env:GTDD_GOC
$py = $env:GTDD_PY
$url = 'http://127.0.0.1:8501'
$ten = 'Bá Nin Land Documents'
$log = Join-Path $goc 'data\_he_thong\log_giao_dien\khay.log'
$cong_tn = 8510                                             # cổng máy chủ tiếp nhận hồ sơ (config.MAY_CHU_CONG)
$log_tn = Join-Path $goc 'data\_he_thong\log_giao_dien\tiep_nhan.log'
$bat = $env:GTDD_BAT
$tu_khoi_dong = $env:GTDD_KHAY_THANG -eq '1'                 # chạy cùng Windows / `chay_giao_dien.bat khay`: không tự mở trình duyệt
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) "$ten.lnk"
$da_tat = Join-Path $goc 'data\_he_thong\khay_khong_khoi_dong_cung_windows.txt'   # có file = người dùng đã bỏ tích trong menu khay

function Bao([string]$loi) { [System.Windows.Forms.MessageBox]::Show($loi, $ten, 'OK', 'Error') | Out-Null }
function Chay-An([string]$exe, [string]$doi_so) {               # chạy không cửa sổ, chờ xong, trả mã thoát
    (Start-Process -FilePath $exe -ArgumentList $doi_so -WindowStyle Hidden -Wait -PassThru).ExitCode
}
function Dang-Song {                                           # máy chủ giao diện CỦA ỨNG DỤNG NÀY trả lời (không nhầm ứng dụng khác chiếm cổng)
    try { (Invoke-WebRequest -Uri "$url/api/he-thong/suc-khoe" -UseBasicParsing -TimeoutSec 2).Content -match 'gtdd-giao-dien' } catch { $false }
}
function Tiep-Nhan-Song {                                      # có tiến trình nghe cổng tiếp nhận. Máy chủ nay chạy HTTPS chứng chỉ tự ký (chế độ tripod)
    $c = New-Object Net.Sockets.TcpClient                      # nên Invoke-WebRequest không tin chứng chỉ - chỉ thử nối TCP
    try { $c.Connect('127.0.0.1', $cong_tn); $true } catch { $false } finally { $c.Close() }
}
function Chay-Tiep-Nhan {                                      # máy chủ tiếp nhận chạy ngầm, stdout/stderr vào tiep_nhan.log, trả Process
    New-Item -ItemType Directory -Force (Split-Path $log_tn) | Out-Null
    $lenh_tn = "`"$py`" -X utf8 -u scripts\may_chu_tiep_nhan.py > `"$log_tn`" 2>&1"
    Start-Process -FilePath 'cmd.exe' -ArgumentList "/c `"$lenh_tn`"" -WorkingDirectory $goc -WindowStyle Hidden -PassThru
}
function Dang-Ky-Khoi-Dong {                                   # tạo / ghi lại shortcut Startup (đường dẫn có dấu + khoảng trắng: bao ngoặc kép)
    # WScript.Shell ghi chuỗi theo bảng mã ANSI (ử, ấ… thành ?) nên chỉ dùng nó tạo file tạm tên ASCII ở đường dẫn ngắn 8.3 của thư mục
    # Startup (tên tài khoản Windows có dấu); đối số, thư mục đặt qua Shell.Application (Unicode) rồi lưu lại
    $tam = Join-Path ((New-Object -ComObject Scripting.FileSystemObject).GetFolder((Split-Path $lnk)).ShortPath) 'BaNinLandDocuments.lnk'
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($tam)
    $s.TargetPath = Join-Path $env:SystemRoot 'System32\conhost.exe'
    $s.Save()
    Move-Item -LiteralPath $tam -Destination $lnk -Force
    $l = (New-Object -ComObject Shell.Application).NameSpace((Split-Path $lnk)).ParseName((Split-Path $lnk -Leaf)).GetLink
    $l.Arguments = "--headless `"$bat`" khay"
    $l.WorkingDirectory = $goc
    $l.Description = "$ten — giao diện web ở khay hệ thống, chạy cùng Windows"
    $l.SetIconLocation($exe, 0)
    $l.Save()
}
function Doi-So-Shortcut {                                     # đối số của shortcut Startup đang có ('' nếu chưa có)
    if (-not (Test-Path -LiteralPath $lnk)) { return '' }
    (New-Object -ComObject Shell.Application).NameSpace((Split-Path $lnk)).ParseName((Split-Path $lnk -Leaf)).GetLink.Arguments
}

try {
    Set-Location $goc
    if (Dang-Song) {                                             # giao diện đang chạy sẵn: không chạy thêm, chỉ mở trình duyệt (chạy cùng Windows: không)
        if (-not (Tiep-Nhan-Song)) { Chay-Tiep-Nhan | Out-Null }   # máy chủ tiếp nhận tắt (lỗi, bản cũ) thì khởi động lại nó
        if (-not $tu_khoi_dong) { Start-Process $url }
        exit 0
    }
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    try {                                                        # giữ nhật ký hai lần chạy trước: khay.log -> khay.1.log -> khay.2.log
        $log1 = $log -replace '\.log$', '.1.log'
        if (Test-Path -LiteralPath $log1) { Move-Item -LiteralPath $log1 -Destination ($log -replace '\.log$', '.2.log') -Force }
        if (Test-Path -LiteralPath $log) { Move-Item -LiteralPath $log -Destination $log1 -Force }
    } catch { }                                                  # file đang mở ở chương trình khác: bỏ qua, ghi đè như trước
    $lenh = "`"$py`" -X utf8 -u scripts\may_chu_giao_dien.py --cong 8501 > `"$log`" 2>&1"
    $proc = Start-Process -FilePath 'cmd.exe' -ArgumentList "/c `"$lenh`"" -WorkingDirectory $goc -WindowStyle Hidden -PassThru
    $proc_tn = Chay-Tiep-Nhan

    $khay = New-Object System.Windows.Forms.NotifyIcon
    $exe = if (Test-Path $py) { $py } else { (Get-Command $py).Source }
    $ico = Join-Path $goc 'ui\web\dist\favicon.ico'              # logo chữ T của app; thiếu file (bản dựng cũ) thì lấy biểu tượng Python
    try {
        $khay.Icon = if (Test-Path -LiteralPath $ico) { New-Object System.Drawing.Icon($ico, [System.Windows.Forms.SystemInformation]::SmallIconSize) }
                     else { [System.Drawing.Icon]::ExtractAssociatedIcon($exe) }
    } catch { $khay.Icon = [System.Drawing.SystemIcons]::Application }
    $khay.Text = "$ten — $url"
    $menu = New-Object System.Windows.Forms.ContextMenuStrip
    $mo = $menu.Items.Add('Mở giao diện')
    $mo.Font = New-Object System.Drawing.Font($mo.Font, [System.Drawing.FontStyle]::Bold)
    $mo.add_Click({ Start-Process $url })
    $menu.Items.Add('Mở nhật ký').add_Click({ Start-Process notepad.exe "`"$log`"" })
    $menu.Items.Add('Mở nhật ký tiếp nhận').add_Click({ Start-Process notepad.exe "`"$log_tn`"" })
    $menu.Items.Add('-') | Out-Null
    # Khởi động cùng Windows: chưa có shortcut và chưa từng bỏ tích → tự tạo (mặc định bật); đã có mà trỏ bản .bat khác (dự án dời chỗ,
    # bản chép khác) → ghi lại theo bản này và báo; lỗi đăng ký nói trong balloon lúc server lên
    $cau_dk = ''
    if (-not (Test-Path -LiteralPath $da_tat)) {
        try {
            $cu = Doi-So-Shortcut
            if ($cu -eq '') { Dang-Ky-Khoi-Dong; $cau_dk = ' Đã bật Khởi động cùng Windows (bỏ tích trong menu để tắt).' }
            elseif ($cu -ne "--headless `"$bat`" khay") { Dang-Ky-Khoi-Dong; $cau_dk = ' Khởi động cùng Windows nay trỏ sang bản ở thư mục này.' }
        } catch { $cau_dk = " Không đăng ký được Khởi động cùng Windows: $_" }
    }
    $kd = $menu.Items.Add('Khởi động cùng Windows')
    $kd.Checked = Test-Path -LiteralPath $lnk
    $kd.add_Click({
        try {
            if (Test-Path -LiteralPath $lnk) {
                Remove-Item -LiteralPath $lnk
                Set-Content -LiteralPath $da_tat -Encoding UTF8 -Value 'Đã bỏ tích "Khởi động cùng Windows" trong menu khay. Xóa file này (hoặc tích lại trong menu) thì chọn chế độ khay sẽ tự đăng ký lại.'
            } else {
                Dang-Ky-Khoi-Dong
                Remove-Item -LiteralPath $da_tat -ErrorAction SilentlyContinue
            }
        } catch { Bao "Không đổi được Khởi động cùng Windows: $_" }
        $kd.Checked = Test-Path -LiteralPath $lnk
    })
    $menu.Items.Add('-') | Out-Null
    $menu.Items.Add('Thoát').add_Click({
        $khay.Visible = $false
        Chay-An 'taskkill.exe' "/PID $($proc.Id) /T /F" | Out-Null   # tắt cmd + python + việc đang chạy (như đóng cửa sổ đen)
        Chay-An 'taskkill.exe' "/PID $($proc_tn.Id) /T /F" | Out-Null   # tắt máy chủ tiếp nhận
        [System.Windows.Forms.Application]::Exit()
    })
    $khay.ContextMenuStrip = $menu
    $khay.add_DoubleClick({ Start-Process $url })
    $khay.Visible = $true
    if ($tu_khoi_dong) { $khay.ShowBalloonTip(3000, $ten, 'Đang khởi động giao diện ở khay (bấm đúp biểu tượng để mở)…', 'Info') }
    else { $khay.ShowBalloonTip(3000, $ten, 'Đang khởi động giao diện, trình duyệt sẽ tự mở…', 'Info') }

    # Mỗi giây: server lên thì mở trình duyệt một lần (chạy cùng Windows thì chỉ báo); server tắt (lỗi, cổng bận…) thì báo và thoát
    $da_mo = $false
    $dem = 0
    $da_bao_tn = $false
    $timer = New-Object System.Windows.Forms.Timer
    $timer.Interval = 1000
    $timer.add_Tick({
        if ($proc.HasExited) {
            $timer.Stop(); $khay.Visible = $false
            Chay-An 'taskkill.exe' "/PID $($proc_tn.Id) /T /F" | Out-Null
            Bao "Giao diện đã tắt. Xem nhật ký:`n$log"
            [System.Windows.Forms.Application]::Exit()
            return
        }
        if ($proc_tn.HasExited -and -not $da_bao_tn) {              # máy chủ tiếp nhận tắt (cổng 8510 bận, thiếu fastapi…): chỉ cảnh báo
            $script:da_bao_tn = $true
            $khay.ShowBalloonTip(5000, $ten, 'Máy chủ tiếp nhận đã tắt — xem tiep_nhan.log (chuột phải → Mở nhật ký tiếp nhận).', 'Warning')
        }
        if ($da_mo) { return }
        $script:dem++
        if (Dang-Song) {
            $script:da_mo = $true
            if ($tu_khoi_dong) { $khay.ShowBalloonTip(5000, $ten, 'Giao diện đã sẵn sàng ở khay — bấm đúp biểu tượng để mở.', 'Info'); return }
            Start-Process $url
            $cau = 'Giao diện đang chạy ở khay. Chuột phải biểu tượng này → Thoát để tắt.'
            $khay.ShowBalloonTip(5000, $ten, $cau + $cau_dk, 'Info')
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
