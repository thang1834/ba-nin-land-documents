<#
.SYNOPSIS
Cách ly máy chạy GitHub Actions (C:\actions-runner) khỏi dữ liệu thật: chạy dạng dịch vụ dưới tài khoản Windows riêng banin-ci
(BM-3 của docs/ke-hoach-cai-thien.md, người dùng chốt 29/11/2026). Cách dùng, điều kiện, rủi ro: docs/bao-tri.md mục 3b.

.DESCRIPTION
Chạy trong Windows PowerShell mở bằng "Run as administrator", từ thư mục dự án chính:
  powershell -ExecutionPolicy Bypass -File scripts\ci\cach_ly_may_chay.ps1 -WhatIf   # xem trước: in mọi việc sẽ làm, không đổi gì
  powershell -ExecutionPolicy Bypass -File scripts\ci\cach_ly_may_chay.ps1           # làm thật; chạy lại được (mỗi lần đổi mật khẩu mới)
  powershell -ExecutionPolicy Bypass -File scripts\ci\cach_ly_may_chay.ps1 -Go       # gỡ: trả máy chạy về như cũ (mở run.cmd bằng tài khoản mình)
  (thêm -WhatIf sau -Go để xem trước việc gỡ)

Làm thật:
  1. Tạo / giữ tài khoản cục bộ banin-ci (nhóm Users, không thuộc Administrators, ẩn khỏi màn hình đăng nhập), mật khẩu ngẫu nhiên sinh
     tại chỗ — không in, không ghi tệp, mỗi lần chạy đổi mật khẩu mới; cấp quyền "Log on as a service".
  2. Công cụ riêng của CI ở C:\banin-ci: bản chép Python của máy (bỏ site-packages), rustup riêng (CARGO_HOME / RUSTUP_HOME riêng, bộ
     dịch Rust tải ở lượt CI đầu), cargo 8 luồng như máy chính. Tệp C:\actions-runner\.env trỏ máy chạy vào các thư mục đó (PATH).
  3. banin-ci được sửa C:\actions-runner (cả _work, _work\_tool, thư mục dựng Rust) và là chủ sở hữu các tệp ở đó (git đòi).
  4. Chặn banin-ci (ACL Deny, kế thừa xuống mọi tệp con) ở hồ sơ người dùng (mặc định %USERPROFILE%) và thư mục dự án thật.
  5. Dịch vụ Windows của máy chạy (bin\RunnerService.exe, tên như config.cmd đặt) chạy bằng banin-ci; không đăng ký lại máy chạy.
  6. Tự kiểm: chạy lệnh dưới banin-ci — đọc hồ sơ / dự án / .secrets / data phải bị chặn, đọc C:\actions-runner và công cụ phải được;
     chờ máy chạy báo "Listening for Jobs".
Trạng thái và ACL cũ (gốc từng thư mục) lưu ở C:\ProgramData\banin-ci (chỉ quản trị viên đọc / ghi) — -Go đọc lại để trả về.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    # Gỡ: dừng / xóa dịch vụ, bỏ Deny, trả chủ sở hữu C:\actions-runner, xóa .env, tài khoản, hồ sơ của nó và C:\banin-ci
    [switch]$Go,
    [string]$TaiKhoan = 'banin-ci',
    [string]$ThuMucMayChay = 'C:\actions-runner',
    [string]$ThuMucCongCu = 'C:\banin-ci',
    # Hồ sơ người dùng cần chặn — mặc định hồ sơ của người đang chạy script (nâng quyền bằng tài khoản khác thì chỉ rõ)
    [string]$HoSoNguoiDung = $env:USERPROFILE,
    # Thư mục dự án thật (có data\, .secrets\) — mặc định thư mục dự án chứa script này (chạy từ worktree thì thư mục dự án chính)
    [string]$ThuMucDuAn = '',
    # python.exe để chép cho CI (mặc định python đầu PATH); rustup.exe để cài rustup riêng (mặc định <hồ sơ>\.cargo\bin\rustup.exe)
    [string]$Python = '',
    [string]$Rustup = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$script:Cmd = $PSCmdlet
$script:XemTruoc = [bool]$WhatIfPreference

$SID_ADMINS = 'S-1-5-32-544'
$SID_USERS = 'S-1-5-32-545'
$SID_SYSTEM = 'S-1-5-18'
$NGUON_SU_KIEN = 'ActionsRunnerService'
$THU_MUC_TRANG_THAI = Join-Path $env:ProgramData 'banin-ci'
$TEP_TRANG_THAI = Join-Path $THU_MUC_TRANG_THAI 'trang_thai.json'
$KHOA_AN = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'

function Bao([string]$s) { Write-Host "==> $s" -ForegroundColor Cyan }
function Canh([string]$s) { Write-Host "  ! $s" -ForegroundColor Yellow }

# Việc đổi máy: chỉ làm khi không -WhatIf; -WhatIf thì in "What if: <mô tả>"
function Lam([string]$MoTa, [scriptblock]$Viec) {
    if ($script:Cmd.ShouldProcess($MoTa, $MoTa, 'Xem trước')) { & $Viec }
}

# Chạy lệnh ngoài, mã thoát khác 0 thì dừng (DuocLoi = các mã chấp nhận thêm; ChiCanh = chỉ cảnh báo — icacls /T gặp tệp đang mở)
function Chay([string]$Exe, [string[]]$ThamSo, [int[]]$DuocLoi = @(), [switch]$ChiCanh) {
    & $Exe @ThamSo
    if ($LASTEXITCODE -ne 0 -and $DuocLoi -notcontains $LASTEXITCODE) {
        if ($ChiCanh) { Canh "$Exe thoát mã $LASTEXITCODE (có tệp không đổi được — xem dòng báo trên)" } else { throw "$Exe thoát mã $LASTEXITCODE" }
    }
}

function La_Quan_Tri {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Duong_Day_Du([string]$p) { return [IO.Path]::GetFullPath($p).TrimEnd('\') }

function Nam_Trong([string]$con, [string]$cha) {
    try { $a = (Duong_Day_Du $con) + '\'; $b = (Duong_Day_Du $cha) + '\' }
    catch { return $false }   # mục PATH hỏng (ký tự lạ) — không coi là nằm trong
    return $a.StartsWith($b, [StringComparison]::OrdinalIgnoreCase)
}

# Có ACE trực tiếp (không kế thừa) loại Allow / Deny cho SID ở thư mục?
function Co_Ace([string]$Duong, [string]$Sid, [string]$Loai) {
    $acl = Get-Acl -LiteralPath $Duong
    foreach ($r in $acl.GetAccessRules($true, $false, [Security.Principal.SecurityIdentifier])) {
        if ($r.IdentityReference.Value -eq $Sid -and [string]$r.AccessControlType -eq $Loai) { return $true }
    }
    return $false
}

# Mật khẩu ngẫu nhiên thẳng vào SecureString (không qua chuỗi thường), đủ chữ hoa / thường / số / ký hiệu
function Mat_Khau_Moi {
    $bang = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789#%+=-_.'
    $byte = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($byte)
    $rng.Dispose()
    $s = New-Object Security.SecureString
    foreach ($b in $byte) { $s.AppendChar($bang[$b % $bang.Length]) }
    foreach ($c in 'Aa7!'.ToCharArray()) { $s.AppendChar($c) }
    [Array]::Clear($byte, 0, $byte.Length)
    $s.MakeReadOnly()
    return $s
}

# Quyền "Log on as a service" (SeServiceLogonRight) qua LSA — New-Service / sc.exe không tự cấp
function Nap_Lsa {
    if ('BaninLsa' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BaninLsa {
    [StructLayout(LayoutKind.Sequential)] struct LSA_UNICODE_STRING { public ushort Length; public ushort MaximumLength; public IntPtr Buffer; }
    [StructLayout(LayoutKind.Sequential)] struct LSA_OBJECT_ATTRIBUTES { public int Length; public IntPtr RootDirectory; public IntPtr ObjectName; public uint Attributes; public IntPtr SecurityDescriptor; public IntPtr SecurityQualityOfService; }
    [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr SystemName, ref LSA_OBJECT_ATTRIBUTES ObjectAttributes, uint DesiredAccess, out IntPtr PolicyHandle);
    [DllImport("advapi32.dll")] static extern uint LsaAddAccountRights(IntPtr PolicyHandle, byte[] AccountSid, LSA_UNICODE_STRING[] UserRights, uint CountOfRights);
    [DllImport("advapi32.dll")] static extern uint LsaRemoveAccountRights(IntPtr PolicyHandle, byte[] AccountSid, bool AllRights, LSA_UNICODE_STRING[] UserRights, uint CountOfRights);
    [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr PolicyHandle);
    [DllImport("advapi32.dll")] static extern int LsaNtStatusToWinError(uint Status);
    static void Lam(byte[] sid, string right, bool them) {
        var oa = new LSA_OBJECT_ATTRIBUTES(); oa.Length = Marshal.SizeOf(typeof(LSA_OBJECT_ATTRIBUTES));
        IntPtr h;
        uint st = LsaOpenPolicy(IntPtr.Zero, ref oa, 0x000F0FFF, out h);
        if (st != 0) throw new System.ComponentModel.Win32Exception(LsaNtStatusToWinError(st));
        var s = new LSA_UNICODE_STRING[1];
        s[0].Buffer = Marshal.StringToHGlobalUni(right); s[0].Length = (ushort)(right.Length * 2); s[0].MaximumLength = (ushort)(right.Length * 2 + 2);
        try {
            st = them ? LsaAddAccountRights(h, sid, s, 1) : LsaRemoveAccountRights(h, sid, false, s, 1);
            if (st != 0 && st != 0xC0000034) throw new System.ComponentModel.Win32Exception(LsaNtStatusToWinError(st));
        } finally { Marshal.FreeHGlobal(s[0].Buffer); LsaClose(h); }
    }
    public static void Them(byte[] sid, string right) { Lam(sid, right, true); }
    public static void Bo(byte[] sid, string right) { Lam(sid, right, false); }
}
'@
}

function Sid_Nhi_Phan([string]$Sid) {
    $o = New-Object Security.Principal.SecurityIdentifier($Sid)
    $b = New-Object byte[] $o.BinaryLength
    $o.GetBinaryForm($b, 0)
    return , $b
}

function Doc_Trang_Thai {
    if (-not (Test-Path -LiteralPath $TEP_TRANG_THAI)) { return $null }
    try { return Get-Content -LiteralPath $TEP_TRANG_THAI -Raw -Encoding UTF8 | ConvertFrom-Json }
    catch { Canh "không đọc được $TEP_TRANG_THAI ($($_.Exception.Message))"; return $null }
}

function Ghi_Tep([string]$Duong, [string]$NoiDung) {
    [IO.File]::WriteAllText($Duong, $NoiDung, (New-Object Text.UTF8Encoding $false))
}

# Tên dịch vụ như config.cmd đặt: actions.runner.<chủ>-<kho>.<tên máy chạy> (tệp .service có sẵn thì lấy tên trong đó)
function Ten_Dich_Vu {
    $tepDv = Join-Path $ThuMucMayChay '.service'
    if (Test-Path -LiteralPath $tepDv) { return (Get-Content -LiteralPath $tepDv -Raw).Trim() }
    $r = Get-Content -LiteralPath (Join-Path $ThuMucMayChay '.runner') -Raw -Encoding UTF8 | ConvertFrom-Json
    $pham = (([Uri]$r.gitHubUrl).AbsolutePath.Split('/') | Where-Object { $_ }) -join '-'
    $ten = "actions.runner.$pham.$($r.agentName)"
    if ($ten.Length -gt 80) { $ten = $ten.Substring(0, 80) }
    return $ten
}

function Python_Goc {
    $exe = $Python
    if (-not $exe) {
        $c = Get-Command python -ErrorAction SilentlyContinue
        if (-not $c) { throw 'Không thấy python trên PATH — chỉ rõ bằng -Python <đường dẫn python.exe>' }
        $exe = $c.Source
    }
    if ($exe -match '\\WindowsApps\\') { throw "python ở $exe là lối tắt Microsoft Store — chỉ rõ bản cài thật bằng -Python" }
    $goc = (& $exe -c 'import sys; print(sys.base_prefix)').Trim()
    $ban = (& $exe -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
    if (-not (Test-Path -LiteralPath (Join-Path $goc 'python.exe'))) { throw "Không thấy python.exe trong $goc" }
    if ($ban -ne '3.13') { Canh "Python $ban (CI dựng theo constraints.txt cho 3.13)" }
    return $goc
}

function Rustup_Goc {
    $exe = $Rustup
    if (-not $exe) { $exe = Join-Path $HoSoNguoiDung '.cargo\bin\rustup.exe' }
    if (-not (Test-Path -LiteralPath $exe)) {
        $c = Get-Command rustup -ErrorAction SilentlyContinue
        if (-not $c) { throw 'Không thấy rustup.exe — chỉ rõ bằng -Rustup <đường dẫn rustup.exe>' }
        $exe = $c.Source
    }
    return $exe
}

function Kiem_May_Chay_Ranh([bool]$ChiCanh, [bool]$KiemRunCmd) {
    $loi = @()
    if (Get-Process -Name 'Runner.Worker' -ErrorAction SilentlyContinue) { $loi += 'máy chạy đang làm một việc CI — đợi việc xong rồi chạy lại' }
    $nghe = Get-Process -Name 'Runner.Listener' -ErrorAction SilentlyContinue
    $dv = Get-Service -Name (Ten_Dich_Vu) -ErrorAction SilentlyContinue
    if ($KiemRunCmd -and $nghe -and -not ($dv -and $dv.Status -eq 'Running')) { $loi += 'máy chạy đang chạy bằng run.cmd — đóng cửa sổ đó (Ctrl+C) rồi chạy lại' }
    foreach ($l in $loi) { if ($ChiCanh) { Canh $l } else { throw $l } }
}

# Lệnh chạy dưới tài khoản CI: mỗi mục thử mở thư mục / tệp / chạy exe, in "DUOC i" / "CHAN i" / "LOI i"
function Chay_Duoi_Tai_Khoan([securestring]$MatKhau, [object[]]$Muc) {
    $q = { param($s) "'" + ($s -replace "'", "''") + "'" }
    # Continue: lỗi của phương thức .NET vẫn bắt được; Stop thì dòng stderr của rustup --version thành lỗi
    $dong = @(
        '$ErrorActionPreference = ''Continue''',
        ('$env:CARGO_HOME = ' + (& $q (Join-Path $ThuMucCongCu 'cargo'))),
        ('$env:RUSTUP_HOME = ' + (& $q (Join-Path $ThuMucCongCu 'rustup'))),
        'function T($i, $k, $p) { try { if ($k -eq ''dir'') { [void][IO.Directory]::GetFileSystemEntries($p) } elseif ($k -eq ''file'') { ([IO.File]::OpenRead($p)).Dispose() } else { $null = & $p --version 2>$null; if ($LASTEXITCODE -ne 0) { throw ''ma'' } }; "DUOC $i" } catch [UnauthorizedAccessException] { "CHAN $i" } catch { "LOI $i" } }'
    )
    for ($i = 0; $i -lt $Muc.Count; $i++) { $dong += "T $i '$($Muc[$i].Loai)' $(& $q $Muc[$i].Duong)" }
    $ma = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($dong -join "`n"))
    $si = New-Object Diagnostics.ProcessStartInfo
    $si.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $si.Arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $ma"
    $si.UserName = $TaiKhoan
    $si.Domain = $env:COMPUTERNAME
    $si.Password = $MatKhau
    $si.LoadUserProfile = $true
    $si.UseShellExecute = $false
    $si.RedirectStandardOutput = $true
    $si.RedirectStandardError = $true
    $si.WorkingDirectory = $ThuMucMayChay
    $p = [Diagnostics.Process]::Start($si)
    $ra = $p.StandardOutput.ReadToEnd()
    $null = $p.StandardError.ReadToEnd()
    $p.WaitForExit()
    $kq = @{}
    foreach ($l in ($ra -split "`r?`n")) { if ($l -match '^(DUOC|CHAN|LOI) (\d+)$') { $kq[[int]$Matches[2]] = $Matches[1] } }
    return $kq
}

function Tu_Kiem([securestring]$MatKhau) {
    Bao 'Tự kiểm dưới tài khoản CI'
    $muc = New-Object Collections.ArrayList
    $them = { param($ten, $loai, $duong, $mong) if (Test-Path -LiteralPath $duong) { [void]$muc.Add([pscustomobject]@{ Ten = $ten; Loai = $loai; Duong = $duong; Mong = $mong }) } }
    & $them 'hồ sơ người dùng' 'dir' $HoSoNguoiDung 'CHAN'
    & $them 'thư mục dự án' 'dir' $ThuMucDuAn 'CHAN'
    foreach ($con in '.secrets', 'data') {
        $d = Join-Path $ThuMucDuAn $con
        & $them "$con\" 'dir' $d 'CHAN'
        if (Test-Path -LiteralPath $d) {
            # chỉ lấy TÊN một tệp để thử mở thẳng theo đường dẫn (không đọc nội dung)
            $t = Get-ChildItem -LiteralPath $d -File -Force -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($t) { & $them "một tệp trong $con\" 'file' $t.FullName 'CHAN' }
        }
    }
    & $them 'thư mục máy chạy' 'dir' $ThuMucMayChay 'DUOC'
    & $them 'tệp .runner của máy chạy' 'file' (Join-Path $ThuMucMayChay '.runner') 'DUOC'
    & $them '_work của máy chạy' 'dir' (Join-Path $ThuMucMayChay '_work') 'DUOC'
    & $them 'python của CI' 'exe' (Join-Path $ThuMucCongCu 'python\python.exe') 'DUOC'
    & $them 'rustup của CI' 'exe' (Join-Path $ThuMucCongCu 'cargo\bin\rustup.exe') 'DUOC'
    $kq = Chay_Duoi_Tai_Khoan $MatKhau $muc.ToArray()
    $sai = 0
    for ($i = 0; $i -lt $muc.Count; $i++) {
        $that = $kq[$i]
        if (-not $that) { $that = 'KHÔNG CHẠY' }
        $dung = ($that -eq $muc[$i].Mong)
        if (-not $dung) { $sai++ }
        $dau = if ($dung) { 'đúng' } else { 'SAI ' }
        $mong = if ($muc[$i].Mong -eq 'CHAN') { 'phải bị chặn' } else { 'phải đọc được' }
        Write-Host ("  [{0}] {1} — {2}, thấy {3}" -f $dau, $muc[$i].Ten, $mong, $that)
    }
    if ($sai) { throw "Tự kiểm: $sai mục sai — xem bảng trên (docs/bao-tri.md mục 3b)" }
}

function Cho_May_Chay_Nghe([datetime]$TuLuc) {
    $diag = Join-Path $ThuMucMayChay '_diag'
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 3
        $log = Get-ChildItem -LiteralPath $diag -Filter 'Runner_*.log' -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -ge $TuLuc } | Sort-Object LastWriteTime | Select-Object -Last 1
        if ($log -and (Select-String -LiteralPath $log.FullName -Pattern 'Listening for Jobs' -SimpleMatch -Quiet)) {
            Write-Host '  máy chạy đã nối GitHub (Listening for Jobs)'
            return
        }
    }
    $url = (Get-Content -LiteralPath (Join-Path $ThuMucMayChay '.runner') -Raw -Encoding UTF8 | ConvertFrom-Json).gitHubUrl
    Canh "90 giây chưa thấy 'Listening for Jobs' trong $diag\Runner_*.log. Đọc log đó; máy chạy không nối được bằng tài khoản mới thì"
    Canh "đăng ký lại (mã lấy ở GitHub > Settings > Actions > Runners): chạy script với -Go, rồi trong $ThuMucMayChay"
    Canh "  .\config.cmd remove --token <mã gỡ>"
    Canh "  .\config.cmd --url $url --token <mã đăng ký>   (hỏi chạy dạng dịch vụ thì trả lời N)"
    Canh 'rồi chạy lại script này (không -Go).'
}

# ------------------------------------------------------------------------------------------------------------------------------------
if ($env:OS -ne 'Windows_NT') { throw 'Script chỉ chạy trên Windows' }
if (-not $script:XemTruoc -and -not (La_Quan_Tri)) { throw 'Cần quyền quản trị: mở Windows PowerShell bằng "Run as administrator" (xem trước thì thêm -WhatIf)' }
if (-not $ThuMucDuAn) {
    $ThuMucDuAn = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    $cha = Split-Path -Parent $ThuMucDuAn
    if ((Split-Path -Leaf $cha) -eq 'worktrees' -and (Split-Path -Leaf (Split-Path -Parent $cha)) -eq '.claude') {
        $ThuMucDuAn = Split-Path -Parent (Split-Path -Parent $cha)
    }
}
$ThuMucMayChay = Duong_Day_Du $ThuMucMayChay
$ThuMucCongCu = Duong_Day_Du $ThuMucCongCu
$HoSoNguoiDung = Duong_Day_Du $HoSoNguoiDung
$ThuMucDuAn = Duong_Day_Du $ThuMucDuAn
# Dự án chặn riêng cả khi nằm trong hồ sơ: Deny đặt thẳng ở gốc dự án vẫn giữ nếu thư mục đó bị tắt kế thừa
$ChanO = @(@($HoSoNguoiDung, $ThuMucDuAn) | Select-Object -Unique)

Bao "Tài khoản CI: $TaiKhoan; máy chạy: $ThuMucMayChay; công cụ CI: $ThuMucCongCu"
Bao "Chặn tài khoản CI ở: $($ChanO -join '; ')"
if ($script:XemTruoc) {
    Bao 'XEM TRƯỚC — không đổi gì trên máy'
    if (-not (La_Quan_Tri)) { Canh "không có quyền quản trị: không đọc được trạng thái lần trước ở $THU_MUC_TRANG_THAI — xem trước như lần đầu" }
}

foreach ($p in $ChanO) {
    if (-not (Test-Path -LiteralPath $p -PathType Container)) { throw "Không thấy thư mục cần chặn: $p" }
    $goc = [IO.Path]::GetPathRoot($p).TrimEnd('\')
    if ($p -eq $goc -or $p -eq (Duong_Day_Du (Split-Path -Parent $env:PUBLIC)) -or (Nam_Trong $env:SystemRoot $p)) { throw "Không chặn cả $p" }
    foreach ($can in $ThuMucMayChay, $ThuMucCongCu, $THU_MUC_TRANG_THAI) {
        if (Nam_Trong $can $p) { throw "$can nằm trong $p — chặn $p thì máy chạy hỏng; đặt thư mục máy chạy / công cụ ra ngoài" }
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $ThuMucMayChay '.runner'))) { throw "Không thấy máy chạy đã cấu hình ở $ThuMucMayChay (thiếu .runner)" }
$tenDv = Ten_Dich_Vu
$tt = Doc_Trang_Thai
$nguoi = Get-LocalUser -Name $TaiKhoan -ErrorAction SilentlyContinue

# ==================================================================================================================================== Gỡ
if ($Go) {
    if ($tt -and $tt.chan) { $ChanO = @($tt.chan) }
    $sid = $null
    if ($nguoi) { $sid = $nguoi.SID.Value } elseif ($tt) { $sid = $tt.sid }
    Kiem_May_Chay_Ranh $script:XemTruoc $false
    $dv = Get-Service -Name $tenDv -ErrorAction SilentlyContinue
    if ($dv) {
        $coSan = ($tt -and $tt.dich_vu_co_san)
        if ($coSan) {
            Lam "Dừng dịch vụ $tenDv (có từ trước script — đặt lại tài khoản cũ của nó trong services.msc)" { Stop-Service -Name $tenDv -Force }
        } else {
            Lam "Dừng và xóa dịch vụ $tenDv, xóa tệp .service" {
                if ($dv.Status -ne 'Stopped') { Stop-Service -Name $tenDv -Force }
                Chay 'sc.exe' @('delete', $tenDv)
                Remove-Item -LiteralPath (Join-Path $ThuMucMayChay '.service') -Force -ErrorAction SilentlyContinue
            }
        }
    }
    if ($sid) {
        foreach ($p in $ChanO) {
            if (Co_Ace $p $sid 'Deny') {
                Lam "Bỏ Deny của $TaiKhoan ở $p (Windows ghi lại quyền xuống mọi tệp con — có thể mất vài phút)" { Chay 'icacls' @($p, '/remove:d', "*$sid", '/C', '/Q') }
            }
        }
        if (Co_Ace $ThuMucMayChay $sid 'Allow') {
            Lam "Bỏ quyền của $TaiKhoan ở $ThuMucMayChay" { Chay 'icacls' @($ThuMucMayChay, '/remove:g', "*$sid", '/C', '/Q') }
        }
        if ($tt -and $tt.chu_may_chay) {
            $chu = $tt.chu_may_chay
            Lam "Trả chủ sở hữu mọi tệp trong $ThuMucMayChay về $chu" { Chay 'icacls' @($ThuMucMayChay, '/setowner', "*$chu", '/T', '/C', '/Q') -ChiCanh }
        }
        Lam "Bỏ quyền 'Log on as a service' của $TaiKhoan" { Nap_Lsa; [BaninLsa]::Bo((Sid_Nhi_Phan $sid), 'SeServiceLogonRight') }
    }
    $env_ = Join-Path $ThuMucMayChay '.env'
    $envCu = Join-Path $THU_MUC_TRANG_THAI 'env.goc'
    if ($tt -and $tt.env_co_san -and (Test-Path -LiteralPath $envCu)) {
        Lam "Trả lại tệp .env cũ của máy chạy" { Copy-Item -LiteralPath $envCu -Destination $env_ -Force }
    } elseif (Test-Path -LiteralPath $env_) {
        Lam "Xóa $env_ (script tạo)" { Remove-Item -LiteralPath $env_ -Force }
    }
    if ($nguoi) {
        Lam "Xóa tài khoản $TaiKhoan và hồ sơ của nó" {
            Remove-LocalUser -Name $TaiKhoan
            Get-CimInstance Win32_UserProfile -Filter "SID='$sid'" | Remove-CimInstance
        }
    }
    if ((Test-Path -LiteralPath $KHOA_AN) -and (Get-ItemProperty -LiteralPath $KHOA_AN -Name $TaiKhoan -ErrorAction SilentlyContinue)) {
        Lam "Bỏ khóa ẩn $TaiKhoan khỏi màn hình đăng nhập" { Remove-ItemProperty -LiteralPath $KHOA_AN -Name $TaiKhoan }
    }
    if (Test-Path -LiteralPath $ThuMucCongCu) { Lam "Xóa $ThuMucCongCu (Python / rustup / bộ dịch Rust riêng của CI)" { Remove-Item -LiteralPath $ThuMucCongCu -Recurse -Force } }
    if (Test-Path -LiteralPath $TEP_TRANG_THAI) { Lam "Xóa $TEP_TRANG_THAI (giữ bản ACL cũ acl-*.txt bên cạnh)" { Remove-Item -LiteralPath $TEP_TRANG_THAI -Force } }
    Bao "Xong. Muốn máy chạy nhận việc như trước: mở $ThuMucMayChay\run.cmd bằng tài khoản của mình."
    return
}

# ==================================================================================================================================== Cài
Kiem_May_Chay_Ranh $script:XemTruoc $true
if (-not (Test-Path -LiteralPath (Join-Path $ThuMucMayChay 'bin\RunnerService.exe'))) { throw "Không thấy $ThuMucMayChay\bin\RunnerService.exe" }
$pyGoc = Python_Goc
$rustupGoc = Rustup_Goc
Bao "Python chép cho CI: $pyGoc; rustup: $rustupGoc"
$dvCo = Get-Service -Name $tenDv -ErrorAction SilentlyContinue
if ($dvCo -and $dvCo.Status -ne 'Stopped') { Lam "Dừng dịch vụ $tenDv trong lúc đổi (cuối lượt khởi động lại)" { Stop-Service -Name $tenDv -Force } }

# 1. Trạng thái + ACL cũ (lần cài đầu — chưa có trang_thai.json)
if (-not $tt) {
    Lam "Tạo $THU_MUC_TRANG_THAI (chỉ Administrators + SYSTEM), lưu ACL gốc của $ThuMucMayChay và các thư mục chặn, ghi trang_thai.json" {
        New-Item -ItemType Directory -Force -Path $THU_MUC_TRANG_THAI | Out-Null
        Chay 'icacls' @($THU_MUC_TRANG_THAI, '/inheritance:r', '/grant:r', "*${SID_ADMINS}:(OI)(CI)F", "*${SID_SYSTEM}:(OI)(CI)F", '/Q')
        Chay 'icacls' @($ThuMucMayChay, '/save', (Join-Path $THU_MUC_TRANG_THAI 'acl-may-chay.txt'), '/C', '/Q')
        for ($i = 0; $i -lt $ChanO.Count; $i++) { Chay 'icacls' @($ChanO[$i], '/save', (Join-Path $THU_MUC_TRANG_THAI "acl-chan-$i.txt"), '/C', '/Q') }
        $env_ = Join-Path $ThuMucMayChay '.env'
        $coEnv = Test-Path -LiteralPath $env_
        if ($coEnv) { Copy-Item -LiteralPath $env_ -Destination (Join-Path $THU_MUC_TRANG_THAI 'env.goc') -Force }
        $o = [ordered]@{
            ngay = (Get-Date -Format 'yyyy-MM-dd HH:mm')
            tai_khoan = $TaiKhoan
            sid = $null
            chu_may_chay = (Get-Acl -LiteralPath $ThuMucMayChay).GetOwner([Security.Principal.SecurityIdentifier]).Value
            dich_vu = $tenDv
            dich_vu_co_san = [bool]$dvCo
            env_co_san = $coEnv
            chan = $ChanO
        }
        Ghi_Tep $TEP_TRANG_THAI ($o | ConvertTo-Json)
        $script:tt = Doc_Trang_Thai
    }
}

# 2. Tài khoản + mật khẩu mới (chỉ trong bộ nhớ)
$matKhau = Mat_Khau_Moi
if ($nguoi) {
    Lam "Đặt mật khẩu ngẫu nhiên mới cho tài khoản $TaiKhoan (không in, không ghi tệp)" { Set-LocalUser -Name $TaiKhoan -Password $matKhau -PasswordNeverExpires $true -UserMayChangePassword $false }
} else {
    Lam "Tạo tài khoản cục bộ $TaiKhoan, mật khẩu ngẫu nhiên (không in, không ghi tệp), không hết hạn" {
        New-LocalUser -Name $TaiKhoan -Password $matKhau -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires -Description 'Máy chạy GitHub Actions (BM-3)' | Out-Null
    }
}
$nguoi = Get-LocalUser -Name $TaiKhoan -ErrorAction SilentlyContinue
$sid = if ($nguoi) { $nguoi.SID.Value } else { '<SID của tài khoản mới>' }
if ($nguoi -and $tt -and -not $tt.sid) {
    Lam "Ghi SID của $TaiKhoan vào trang_thai.json" { $tt.sid = $sid; Ghi_Tep $TEP_TRANG_THAI ($tt | ConvertTo-Json) }
}
$laAdmin = $false
if ($nguoi) {
    try { $laAdmin = [bool](Get-LocalGroupMember -SID $SID_ADMINS -ErrorAction Stop | Where-Object { $_.SID.Value -eq $sid }) }
    catch { $laAdmin = $true }   # Get-LocalGroupMember hỏng khi nhóm có SID mồ côi — cứ thử bỏ
}
if ($laAdmin -or -not $nguoi) {
    Lam "Bảo đảm $TaiKhoan KHÔNG thuộc nhóm Administrators" { Remove-LocalGroupMember -SID $SID_ADMINS -Member $TaiKhoan -ErrorAction SilentlyContinue }
}
Lam "Bảo đảm $TaiKhoan thuộc nhóm Users" { Add-LocalGroupMember -SID $SID_USERS -Member $TaiKhoan -ErrorAction SilentlyContinue }
Lam "Ẩn $TaiKhoan khỏi màn hình đăng nhập" {
    if (-not (Test-Path -LiteralPath $KHOA_AN)) { New-Item -Path $KHOA_AN -Force | Out-Null }
    New-ItemProperty -LiteralPath $KHOA_AN -Name $TaiKhoan -PropertyType DWord -Value 0 -Force | Out-Null
}
Lam "Cấp quyền 'Log on as a service' cho $TaiKhoan" { Nap_Lsa; [BaninLsa]::Them((Sid_Nhi_Phan $sid), 'SeServiceLogonRight') }

# 3. Công cụ riêng của CI
$pyCi = Join-Path $ThuMucCongCu 'python'
$cargoCi = Join-Path $ThuMucCongCu 'cargo'
$rustupCi = Join-Path $ThuMucCongCu 'rustup'
Lam "Tạo ${ThuMucCongCu}: chỉ Administrators, SYSTEM và $TaiKhoan (sửa)" {
    New-Item -ItemType Directory -Force -Path $ThuMucCongCu | Out-Null
    Chay 'icacls' @($ThuMucCongCu, '/inheritance:r', '/grant:r', "*${SID_ADMINS}:(OI)(CI)F", "*${SID_SYSTEM}:(OI)(CI)F", "*${sid}:(OI)(CI)M", '/C', '/Q')
}
Lam "Chép Python $pyGoc -> $pyCi (bỏ Lib\site-packages, Scripts; chạy lại thì chép phần đổi)" {
    Chay 'robocopy' @($pyGoc, $pyCi, '/MIR', '/XD', (Join-Path $pyGoc 'Lib\site-packages'), (Join-Path $pyGoc 'Scripts'), '__pycache__',
        '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1') @(1, 2, 3, 4, 5, 6, 7)
    New-Item -ItemType Directory -Force -Path (Join-Path $pyCi 'Lib\site-packages') | Out-Null
}
if (-not (Test-Path -LiteralPath (Join-Path $cargoCi 'bin\rustup.exe'))) {
    Lam "Cài rustup riêng cho CI (CARGO_HOME=$cargoCi, RUSTUP_HOME=$rustupCi, chưa tải bộ dịch — lượt CI đầu tự tải)" {
        $init = Join-Path $ThuMucCongCu 'rustup-init.exe'
        Copy-Item -LiteralPath $rustupGoc -Destination $init -Force
        $cu = @($env:CARGO_HOME, $env:RUSTUP_HOME)
        $env:CARGO_HOME = $cargoCi; $env:RUSTUP_HOME = $rustupCi
        try { Chay $init @('-y', '--no-modify-path', '--default-toolchain', 'none', '--profile', 'minimal') }
        finally { $env:CARGO_HOME = $cu[0]; $env:RUSTUP_HOME = $cu[1]; Remove-Item -LiteralPath $init -Force -ErrorAction SilentlyContinue }
    }
}
$cauHinhCargo = Join-Path $cargoCi 'config.toml'
if (-not (Test-Path -LiteralPath $cauHinhCargo)) {
    Lam "Ghi $cauHinhCargo (dựng 8 luồng như máy chính — giữ CPU dưới 100 %)" { Ghi_Tep $cauHinhCargo "[build]`njobs = 8`n" }
}

# 4. Thư mục máy chạy: quyền sửa + chủ sở hữu (git không làm việc trong thư mục của người khác)
Lam "Cấp $TaiKhoan quyền sửa $ThuMucMayChay (kế thừa xuống _work, _work\_tool, thư mục dựng Rust)" {
    Chay 'icacls' @($ThuMucMayChay, '/grant', "*${sid}:(OI)(CI)M", '/C', '/Q')
}
Lam "Đặt $TaiKhoan làm chủ sở hữu mọi tệp trong $ThuMucMayChay (thư mục dựng lớn thì vài phút)" {
    Chay 'icacls' @($ThuMucMayChay, '/setowner', "*$sid", '/T', '/C', '/Q') -ChiCanh
}

# 5. .env của máy chạy: PATH = công cụ CI + PATH của máy (bỏ mục trong thư mục bị chặn); máy chạy nạp tệp này lúc khởi động
$pathMay = @([Environment]::GetEnvironmentVariable('Path', 'Machine').Split(';') | Where-Object {
        $m = $_.Trim()
        $m -and -not ($ChanO | Where-Object { Nam_Trong $m $_ })
    })
$envMoi = @("CARGO_HOME=$cargoCi", "RUSTUP_HOME=$rustupCi", ('PATH=' + ((@((Join-Path $cargoCi 'bin'), $pyCi) + $pathMay) -join ';')))
$envGoc = Join-Path $THU_MUC_TRANG_THAI 'env.goc'
Lam "Ghi $ThuMucMayChay\.env: CARGO_HOME, RUSTUP_HOME, PATH (công cụ CI trước, rồi PATH của máy)" {
    $giu = @()
    if (Test-Path -LiteralPath $envGoc) { $giu = @(Get-Content -LiteralPath $envGoc -Encoding UTF8 | Where-Object { $_ -notmatch '^(CARGO_HOME|RUSTUP_HOME|PATH)=' }) }
    Ghi_Tep (Join-Path $ThuMucMayChay '.env') ((($giu + $envMoi) -join "`n") + "`n")
}

# 6. Chặn hồ sơ người dùng + thư mục dự án
foreach ($p in $ChanO) {
    if ($nguoi -and (Co_Ace $p $sid 'Deny')) { Write-Host "  đã chặn sẵn: $p"; continue }
    Lam "Chặn $TaiKhoan ở $p (Deny toàn quyền, kế thừa xuống mọi tệp con — Windows ghi quyền xuống từng tệp, có thể mất vài phút)" {
        Chay 'icacls' @($p, '/deny', "*${sid}:(OI)(CI)F", '/C', '/Q') -ChiCanh
        if (-not (Co_Ace $p $sid 'Deny')) { throw "Không đặt được Deny ở $p" }
    }
}

# 7. Dịch vụ của máy chạy
$batDau = Get-Date
if ($dvCo) {
    Lam "Đổi dịch vụ $tenDv sang chạy bằng .\$TaiKhoan rồi khởi động" {
        $tk = New-Object Management.Automation.PSCredential(".\$TaiKhoan", $matKhau)
        $w = Get-CimInstance Win32_Service -Filter "Name='$tenDv'"
        $r = Invoke-CimMethod -InputObject $w -MethodName Change -Arguments @{ StartName = ".\$TaiKhoan"; StartPassword = $tk.GetNetworkCredential().Password }
        if ($r.ReturnValue -ne 0) { throw "Đổi tài khoản dịch vụ lỗi (Win32_Service.Change mã $($r.ReturnValue))" }
        Start-Service -Name $tenDv
    }
} else {
    Lam "Tạo dịch vụ $tenDv ($ThuMucMayChay\bin\RunnerService.exe, tự chạy khi bật máy, chạy bằng .\$TaiKhoan), ghi .service, khởi động" {
        if (-not [Diagnostics.EventLog]::SourceExists($NGUON_SU_KIEN)) { [Diagnostics.EventLog]::CreateEventSource($NGUON_SU_KIEN, 'Application') }
        $tk = New-Object Management.Automation.PSCredential(".\$TaiKhoan", $matKhau)
        $ten = $tenDv -replace '^actions\.runner\.', ''
        New-Service -Name $tenDv -BinaryPathName ('"' + (Join-Path $ThuMucMayChay 'bin\RunnerService.exe') + '"') -DisplayName "GitHub Actions Runner ($ten)" `
            -Description 'Máy chạy GitHub Actions của kho, tài khoản riêng (BM-3, scripts/ci/cach_ly_may_chay.ps1)' -StartupType Automatic -Credential $tk | Out-Null
        Chay 'sc.exe' @('failure', $tenDv, 'reset=', '86400', 'actions=', 'restart/60000/restart/60000/restart/60000') | Out-Null
        Ghi_Tep (Join-Path $ThuMucMayChay '.service') $tenDv
        Start-Service -Name $tenDv
    }
}

# 8. Tự kiểm
if ($script:XemTruoc) {
    Bao 'Xem trước xong. Làm thật: chạy lại không -WhatIf trong PowerShell "Run as administrator"; cuối lượt script tự kiểm dưới tài khoản CI.'
    return
}
Cho_May_Chay_Nghe $batDau
Tu_Kiem $matKhau
Bao "Xong. Máy chạy là dịch vụ $tenDv dưới $TaiKhoan — không mở run.cmd nữa. Chạy một lượt CI để kiểm (docs/bao-tri.md mục 3b)."
