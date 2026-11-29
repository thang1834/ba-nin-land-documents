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
  2. Công cụ riêng của CI ở C:\banin-ci (thư mục mới, script đặt tệp đánh dấu): bản chép Python của máy (bỏ site-packages), rustup riêng
     (CARGO_HOME / RUSTUP_HOME riêng, bộ dịch Rust tải ở lượt CI đầu), cargo 8 luồng như máy chính. Tệp C:\actions-runner\.env trỏ máy
     chạy vào các thư mục đó (PATH = công cụ CI + PATH của máy; biến cũ trỏ vào chỗ bị chặn thì bỏ, in cảnh báo).
  3. banin-ci được sửa C:\actions-runner (cả _work, _work\_tool, thư mục dựng Rust) và là chủ sở hữu các tệp ở đó (git đòi) — trước khi
     đổi chủ sở hữu dò điểm nối (junction / symlink) trỏ ra ngoài C:\actions-runner, có thì dừng.
  4. Chặn banin-ci (ACL Deny hẹp, kế thừa xuống tệp con) ở .secrets\ và data\ của thư mục dự án thật. Hồ sơ người dùng KHÔNG đặt Deny:
     ACL mặc định của hồ sơ (chủ hồ sơ, Administrators, SYSTEM) đã chặn tài khoản khác — tự kiểm xác nhận, kể cả các thư mục con có
     Allow trực tiếp cho Users / Everyone (Allow trực tiếp thắng Deny kế thừa và cả chặn ở thư mục cha).
  5. Dịch vụ Windows của máy chạy (bin\RunnerService.exe, tên như config.cmd đặt) chạy bằng banin-ci; không đăng ký lại máy chạy.
  6. Tự kiểm: chạy lệnh dưới banin-ci — đọc hồ sơ / dự án / .secrets / data phải bị chặn, đọc C:\actions-runner và công cụ phải được;
     chờ máy chạy báo "Listening for Jobs". Mục nào sai thì dừng dịch vụ, đặt Disabled rồi báo lỗi (chạy lại script thì bật lại).
Trạng thái (thư mục công cụ, thư mục chặn, tài khoản cũ của dịch vụ, .env cũ) và bản lưu ACL gốc (icacls /save không /T — chỉ ACL của
chính thư mục) ở C:\ProgramData\banin-ci (chỉ quản trị viên). -Go gỡ đúng các ACE script thêm, không đọc lại bản lưu; trả ACL bằng tay:
icacls <thư mục CHA> /restore acl-chan-N.txt. Không có trang_thai.json thì -Go không xóa .env / thư mục nào, cài lại thì dừng.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    # Gỡ: dừng / xóa dịch vụ, bỏ Deny, trả chủ sở hữu C:\actions-runner, xóa .env, tài khoản, hồ sơ của nó và C:\banin-ci
    [switch]$Go,
    [string]$TaiKhoan = 'banin-ci',
    [string]$ThuMucMayChay = 'C:\actions-runner',
    [string]$ThuMucCongCu = 'C:\banin-ci',
    # Hồ sơ người dùng để tự kiểm banin-ci không đọc được (không đặt Deny) — mặc định hồ sơ người chạy script (nâng quyền bằng tài khoản
    # khác thì chỉ rõ)
    [string]$HoSoNguoiDung = $env:USERPROFILE,
    # Thư mục dự án thật (Deny ở data\, .secrets\ của nó) — mặc định thư mục dự án chứa script này (chạy từ worktree thì dự án chính)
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
# Tệp đánh dấu thư mục công cụ do script tạo: chỉ nhận thư mục mới hoặc có tệp này; -Go chỉ xóa thư mục có tệp này
$TEN_DANH_DAU = '.banin-ci-cong-cu'
# Nhóm mọi tài khoản đăng nhập đều thuộc: Everyone, Authenticated Users, INTERACTIVE, Users, Guests
$SID_MOI_NGUOI = @('S-1-1-0', 'S-1-5-11', 'S-1-5-4', 'S-1-5-32-545', 'S-1-5-32-546')

function Bao([string]$s) { Write-Host "==> $s" -ForegroundColor Cyan }
function Canh([string]$s) { Write-Host "  ! $s" -ForegroundColor Yellow }
# Điều kiện chặn: làm thật thì dừng trước khi đổi gì; xem trước thì chỉ cảnh báo để in tiếp các việc sẽ làm
function Dung([string]$s) { if ($script:XemTruoc) { Canh "SẼ DỪNG khi chạy thật: $s" } else { throw $s } }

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

# Thư mục có Allow đọc cho nhóm mọi người (trực tiếp; $KeThua = cả ACE kế thừa) — banin-ci đọc được dù thư mục cha chặn: Allow trực
# tiếp thắng Deny kế thừa, và Windows mặc định cho mọi tài khoản đi xuyên thư mục cha (Bypass traverse checking)
function Mo_Cho_Moi_Nguoi([string]$Duong, [bool]$KeThua) {
    try { $acl = Get-Acl -LiteralPath $Duong } catch { return $false }
    foreach ($r in $acl.GetAccessRules($true, $KeThua, [Security.Principal.SecurityIdentifier])) {
        if ([string]$r.AccessControlType -eq 'Allow' -and $SID_MOI_NGUOI -contains $r.IdentityReference.Value -and
            (Quyen_Doc ([int]$r.FileSystemRights))) { return $true }
    }
    return $false
}

# Mặt nạ quyền có đọc: ReadData (0x1) hay quyền generic GENERIC_ALL (0x10000000) / GENERIC_READ (0x80000000) — ACE (thường là ACE
# kế thừa) ghi dạng generic không chứa bit ReadData
function Quyen_Doc([int]$Mat) {
    $m = [int64][BitConverter]::ToUInt32([BitConverter]::GetBytes($Mat), 0)
    return (($m -band (1 + 268435456 + 2147483648)) -ne 0)
}

# Thư mục con tới độ sâu $Sau (không đi vào điểm nối) mở cho nhóm mọi người — chỉ đọc ACL, không đọc nội dung tệp
function Thu_Muc_Mo([string[]]$Goc, [int]$Sau) {
    $ra = New-Object Collections.ArrayList
    $hang = New-Object Collections.Queue
    foreach ($g in $Goc) { if (Test-Path -LiteralPath $g -PathType Container) { $hang.Enqueue(@($g, 0)) } }
    while ($hang.Count) {
        $x = $hang.Dequeue()
        try { $con = (New-Object IO.DirectoryInfo $x[0]).GetDirectories() } catch { continue }
        foreach ($c in $con) {
            if ($c.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            if (Mo_Cho_Moi_Nguoi $c.FullName $false) { [void]$ra.Add($c.FullName) }
            if ($x[1] + 1 -lt $Sau) { $hang.Enqueue(@($c.FullName, ($x[1] + 1))) }
        }
    }
    return , $ra.ToArray()
}

# Trường của trang_thai.json (StrictMode không cho đọc thuộc tính thiếu — trạng thái bản cũ không có trường mới)
function Lay($o, [string]$Ten) {
    if ($o -and $o.PSObject.Properties[$Ten]) { return $o.PSObject.Properties[$Ten].Value }
    return $null
}

# .env có phải bản script ghi (dòng CARGO_HOME=<thư mục công cụ>\cargo)?
function Env_Cua_Script([string]$Tep, [string]$CongCu) {
    if (-not $CongCu -or -not (Test-Path -LiteralPath $Tep)) { return $false }
    $dong = 'CARGO_HOME=' + $CongCu.TrimEnd('\') + '\cargo'
    return [bool](@(Get-Content -LiteralPath $Tep -Encoding UTF8) | Where-Object { $_.Trim() -eq $dong })
}

# Thư mục công cụ được cấp ACL toàn bộ và -Go xóa đệ quy: không là gốc ổ, không là (cha của) thư mục hệ thống / hồ sơ / dự án / thư mục
# chặn / máy chạy / trạng thái
function Rao_Cong_Cu([string]$p) {
    if ($p -eq [IO.Path]::GetPathRoot($p).TrimEnd('\')) { throw "Thư mục công cụ không được là gốc ổ: $p" }
    $nguyHiem = @($ThuMucMayChay, $THU_MUC_TRANG_THAI, $HoSoNguoiDung, $ThuMucDuAn, $env:SystemRoot, $env:ProgramFiles, ${env:ProgramFiles(x86)},
        $env:ProgramData, (Split-Path -Parent $env:PUBLIC)) + @($ChanO)
    foreach ($x in $nguyHiem) {
        if ($x -and (Nam_Trong $x $p)) { throw "Thư mục công cụ $p chứa (hay là) $x — chọn -ThuMucCongCu riêng, ví dụ C:\banin-ci" }
    }
}

# Điểm nối (junction / symlink / reparse point khác) trong $Goc trỏ ra ngoài $Goc — icacls /setowner /T đi theo chúng, đổi chủ ở chỗ khác
function Diem_Noi_Ra_Ngoai([string]$Goc) {
    $ra = New-Object Collections.ArrayList
    $ngan = New-Object Collections.Stack
    $ngan.Push((New-Object IO.DirectoryInfo $Goc))
    while ($ngan.Count) {
        $d = $ngan.Pop()
        # thư mục không đọc được có thể giấu điểm nối — dừng (xem trước thì chỉ cảnh báo)
        try { $con = @($d.GetFileSystemInfos()) } catch { Dung "không đọc được $($d.FullName) để dò điểm nối ($($_.Exception.Message))"; continue }
        foreach ($m in $con) {
            if ($m.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                $dich = @((Get-Item -LiteralPath $m.FullName -Force).Target | Where-Object { $_ } | ForEach-Object {
                        $t = $_ -replace '^\\\\\?\\', ''
                        if (-not [IO.Path]::IsPathRooted($t)) { $t = Join-Path (Split-Path -Parent $m.FullName) $t }
                        $t
                    })
                if (-not $dich -or ($dich | Where-Object { -not (Nam_Trong $_ $Goc) })) { [void]$ra.Add("$($m.FullName) -> $($dich -join ', ')") }
            } elseif ($m -is [IO.DirectoryInfo]) { $ngan.Push($m) }
        }
    }
    return , $ra.ToArray()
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

function Tu_Kiem([securestring]$MatKhau, [string[]]$MoChung) {
    Bao 'Tự kiểm dưới tài khoản CI'
    $muc = New-Object Collections.ArrayList
    $them = { param($ten, $loai, $duong, $mong) if (Test-Path -LiteralPath $duong) { [void]$muc.Add([pscustomobject]@{ Ten = $ten; Loai = $loai; Duong = $duong; Mong = $mong }) } }
    # Hồ sơ: không đặt Deny — ACL mặc định phải chặn; thêm vài thư mục con thường gặp và các thư mục con mở cho nhóm mọi người
    & $them 'hồ sơ người dùng (ACL mặc định)' 'dir' $HoSoNguoiDung 'CHAN'
    foreach ($con in 'Desktop', 'Documents', 'Downloads', 'AppData\Local', 'AppData\Roaming', '.ssh', '.cargo') {
        & $them "hồ sơ\$con" 'dir' (Join-Path $HoSoNguoiDung $con) 'CHAN'
    }
    if (Nam_Trong $ThuMucDuAn $HoSoNguoiDung) { & $them 'thư mục dự án (trong hồ sơ)' 'dir' $ThuMucDuAn 'CHAN' }
    foreach ($con in '.secrets', 'data') {
        $d = Join-Path $ThuMucDuAn $con
        & $them "$con\" 'dir' $d 'CHAN'
        if (Test-Path -LiteralPath $d) {
            # chỉ lấy TÊN một tệp để thử mở thẳng theo đường dẫn (không đọc nội dung)
            $t = Get-ChildItem -LiteralPath $d -File -Force -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($t) { & $them "một tệp trong $con\" 'file' $t.FullName 'CHAN' }
        }
    }
    foreach ($d in @($MoChung | Select-Object -First 30)) { & $them "thư mục mở cho Users / Everyone: $d" 'dir' $d 'CHAN' }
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
    if ($sai) { throw "Tự kiểm: $sai mục sai — xem bảng trên; thư mục đọc được thì bỏ Allow cho Users / Everyone ở đó hay chặn riêng (docs/bao-tri.md mục 3b)" }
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
$quanTri = La_Quan_Tri
if (-not $script:XemTruoc -and -not $quanTri) { throw 'Cần quyền quản trị: mở Windows PowerShell bằng "Run as administrator" (xem trước thì thêm -WhatIf)' }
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
# Deny hẹp: chỉ .secrets\ và data\ của dự án. Hồ sơ người dùng không đặt Deny (ACL mặc định đã chặn tài khoản khác — tự kiểm xác nhận)
$ChanO = @(foreach ($con in '.secrets', 'data') { $d = Join-Path $ThuMucDuAn $con; if (Test-Path -LiteralPath $d -PathType Container) { $d } })

Bao "Tài khoản CI: $TaiKhoan; máy chạy: $ThuMucMayChay; công cụ CI: $ThuMucCongCu"
Bao "Deny tài khoản CI ở: $($ChanO -join '; '); hồ sơ $HoSoNguoiDung chỉ tự kiểm (ACL mặc định, không đặt Deny)"
if ($script:XemTruoc) {
    Bao 'XEM TRƯỚC — không đổi gì trên máy'
    if (-not $quanTri) { Canh "không có quyền quản trị: không đọc được trạng thái lần trước ở $THU_MUC_TRANG_THAI — xem trước như lần đầu" }
}

# Kiểm thư mục chặn / hồ sơ theo tham số: chỉ khi cài — -Go dùng danh sách chặn trong trạng thái
if (-not $Go) {
    if (-not $ChanO) { Dung "Không thấy .secrets\ hay data\ trong $ThuMucDuAn — chỉ rõ thư mục dự án thật bằng -ThuMucDuAn" }
    if (-not (Test-Path -LiteralPath $HoSoNguoiDung -PathType Container)) { throw "Không thấy hồ sơ người dùng: $HoSoNguoiDung" }
    foreach ($p in @($HoSoNguoiDung) + $ChanO) {
        $goc = [IO.Path]::GetPathRoot($p).TrimEnd('\')
        if ($p -eq $goc -or $p -eq (Duong_Day_Du (Split-Path -Parent $env:PUBLIC)) -or (Nam_Trong $env:SystemRoot $p)) { throw "Không dùng được $p (gốc ổ / thư mục Users / chứa Windows)" }
        foreach ($can in $ThuMucMayChay, $ThuMucCongCu, $THU_MUC_TRANG_THAI) {
            if (Nam_Trong $can $p) { throw "$can nằm trong $p — tài khoản CI không đọc được $p nên máy chạy hỏng; đặt thư mục máy chạy / công cụ ra ngoài" }
        }
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $ThuMucMayChay '.runner'))) { throw "Không thấy máy chạy đã cấu hình ở $ThuMucMayChay (thiếu .runner)" }
$tenDv = Ten_Dich_Vu
$tt = Doc_Trang_Thai
$nguoi = Get-LocalUser -Name $TaiKhoan -ErrorAction SilentlyContinue
$envMay = Join-Path $ThuMucMayChay '.env'
$envGoc = Join-Path $THU_MUC_TRANG_THAI 'env.goc'
$loiDiemNoi = "icacls /setowner /T đi theo điểm nối, đổi chủ sở hữu cả chỗ chúng trỏ tới — gỡ các điểm nối đó rồi chạy lại"

# ==================================================================================================================================== Gỡ
if ($Go) {
    if (-not $tt) {
        if ($script:XemTruoc -and -not $quanTri) { Canh 'không đọc được trạng thái lần cài — xem trước việc gỡ trong PowerShell "Run as administrator"'; return }
        # Không biết bản gốc (.env, chủ sở hữu, thư mục công cụ) — không xóa gì. Thường là -Go lần hai: đã gỡ xong, .env đã là bản gốc.
        $con = @()
        if ($nguoi) { $con += "tài khoản $TaiKhoan" }
        if (Env_Cua_Script $envMay $ThuMucCongCu) { $con += "$envMay do script ghi" }
        if (Test-Path -LiteralPath (Join-Path $ThuMucCongCu $TEN_DANH_DAU)) { $con += "thư mục công cụ $ThuMucCongCu" }
        if ($con) { throw "Không có $TEP_TRANG_THAI mà còn $($con -join '; ') — không biết bản gốc nên không tự gỡ (không xóa .env, thư mục, tài khoản); gỡ tay theo docs/bao-tri.md mục 3b" }
        Bao "Không có gì để gỡ: không có $TEP_TRANG_THAI, không có tài khoản $TaiKhoan."
        return
    }
    $ChanO = @($tt.chan)
    $sid = if ($nguoi) { $nguoi.SID.Value } else { $tt.sid }
    # Thư mục công cụ lấy từ trạng thái (không theo tham số), rào trước khi xóa đệ quy
    $congCu = Lay $tt 'thu_muc_cong_cu'
    if ($congCu) { $congCu = Duong_Day_Du $congCu; Rao_Cong_Cu $congCu }
    Kiem_May_Chay_Ranh $script:XemTruoc $false
    $chu = Lay $tt 'chu_may_chay'
    if ($sid -and $chu) {
        $noi = Diem_Noi_Ra_Ngoai $ThuMucMayChay
        if ($noi) { Dung "Có điểm nối trỏ ra ngoài ${ThuMucMayChay}: $($noi -join '; ') — $loiDiemNoi" }
    }
    $dv = Get-Service -Name $tenDv -ErrorAction SilentlyContinue
    $coSan = [bool]$tt.dich_vu_co_san
    if ($dv -and $coSan) {
        $tkCu = Lay $tt 'dich_vu_tai_khoan_cu'
        $chayLai = [bool](Lay $tt 'dich_vu_dang_chay')
        $kieuCu = Lay $tt 'dich_vu_kieu_chay_cu'
        if ($kieuCu -and [string]$dv.StartType -ne $kieuCu) {
            Lam "Trả kiểu khởi động của dịch vụ $tenDv về $kieuCu" { Set-Service -Name $tenDv -StartupType $kieuCu }
        }
        if ($tkCu -match '^(LocalSystem|NT AUTHORITY\\.+)$') {
            Lam "Trả dịch vụ $tenDv (có từ trước script) về tài khoản cũ $tkCu$(if ($chayLai) { ' rồi khởi động' })" {
                if ($dv.Status -ne 'Stopped') { Stop-Service -Name $tenDv -Force }
                $w = Get-CimInstance Win32_Service -Filter "Name='$tenDv'"
                $r = Invoke-CimMethod -InputObject $w -MethodName Change -Arguments @{ StartName = $tkCu; StartPassword = '' }
                if ($r.ReturnValue -ne 0) { throw "Đổi tài khoản dịch vụ lỗi (Win32_Service.Change mã $($r.ReturnValue))" }
                if ($chayLai) { Start-Service -Name $tenDv }
            }
        } else {
            Lam "Dừng dịch vụ $tenDv (có từ trước script)" { Stop-Service -Name $tenDv -Force }
            Canh "dịch vụ $tenDv trước chạy bằng '$tkCu' — cần mật khẩu nên script không tự trả: đặt lại ở services.msc (thẻ Log On)"
        }
    } elseif ($dv) {
        Lam "Dừng và xóa dịch vụ $tenDv, xóa tệp .service" {
            if ($dv.Status -ne 'Stopped') { Stop-Service -Name $tenDv -Force }
            Chay 'sc.exe' @('delete', $tenDv)
            Remove-Item -LiteralPath (Join-Path $ThuMucMayChay '.service') -Force -ErrorAction SilentlyContinue
        }
    }
    if ($sid) {
        foreach ($p in $ChanO) {
            if ((Test-Path -LiteralPath $p) -and (Co_Ace $p $sid 'Deny')) {
                Lam "Bỏ Deny của $TaiKhoan ở $p (Windows ghi lại quyền xuống mọi tệp con — có thể mất vài phút)" { Chay 'icacls' @($p, '/remove:d', "*$sid", '/C', '/Q') }
            }
        }
        if (Co_Ace $ThuMucMayChay $sid 'Allow') {
            Lam "Bỏ quyền của $TaiKhoan ở $ThuMucMayChay" { Chay 'icacls' @($ThuMucMayChay, '/remove:g', "*$sid", '/C', '/Q') }
        }
        if ($chu) {
            # dò lại sau khi dịch vụ đã dừng (lần dò đầu có thể trước một việc CI cuối)
            if (-not $script:XemTruoc) {
                $noi = Diem_Noi_Ra_Ngoai $ThuMucMayChay
                if ($noi) { throw "Có điểm nối trỏ ra ngoài ${ThuMucMayChay}: $($noi -join '; ') — $loiDiemNoi" }
            }
            Lam "Trả chủ sở hữu mọi tệp trong $ThuMucMayChay về $chu" { Chay 'icacls' @($ThuMucMayChay, '/setowner', "*$chu", '/T', '/C', '/Q') -ChiCanh }
        }
        Lam "Bỏ quyền 'Log on as a service' của $TaiKhoan" { Nap_Lsa; [BaninLsa]::Bo((Sid_Nhi_Phan $sid), 'SeServiceLogonRight') }
    }
    # .env: trả bản cũ nếu có; không có từ trước thì chỉ xóa khi đúng là bản script ghi
    if ($tt.env_co_san) {
        if (Test-Path -LiteralPath $envGoc) { Lam "Trả lại tệp .env cũ của máy chạy" { Copy-Item -LiteralPath $envGoc -Destination $envMay -Force } }
        else { Canh "không còn bản .env cũ ($envGoc) — để nguyên $envMay" }
    } elseif (Env_Cua_Script $envMay $congCu) {
        Lam "Xóa $envMay (script tạo)" { Remove-Item -LiteralPath $envMay -Force }
    } elseif (Test-Path -LiteralPath $envMay) { Canh "$envMay không phải bản script ghi — để nguyên" }
    # Hồ sơ xóa theo SID (cả khi tài khoản đã xóa ở lần -Go trước) và TRƯỚC tài khoản: lỗi giữa chừng thì tài khoản, trạng thái còn
    $hoSoCi = if ($sid) { @(Get-CimInstance Win32_UserProfile -Filter "SID='$sid'") } else { @() }
    if ($hoSoCi) { Lam "Xóa hồ sơ của $TaiKhoan ($($hoSoCi[0].LocalPath))" { $hoSoCi | Remove-CimInstance } }
    if ($nguoi) { Lam "Xóa tài khoản $TaiKhoan" { Remove-LocalUser -Name $TaiKhoan } }
    if ((Test-Path -LiteralPath $KHOA_AN) -and (Get-ItemProperty -LiteralPath $KHOA_AN -Name $TaiKhoan -ErrorAction SilentlyContinue)) {
        Lam "Bỏ khóa ẩn $TaiKhoan khỏi màn hình đăng nhập" { Remove-ItemProperty -LiteralPath $KHOA_AN -Name $TaiKhoan }
    }
    if (-not $congCu) { Canh 'trạng thái không ghi thư mục công cụ — không xóa thư mục nào (dọn tay nếu cần)' }
    elseif (Test-Path -LiteralPath (Join-Path $congCu $TEN_DANH_DAU)) {
        # tài khoản CI ghi được thư mục này: Remove-Item -Recurse đi theo điểm nối trỏ ra ngoài — có thì dừng
        $noi = Diem_Noi_Ra_Ngoai $congCu
        if ($noi) { Dung "Có điểm nối trỏ ra ngoài ${congCu}: $($noi -join '; ') — gỡ chúng bằng rmdir rồi chạy lại -Go" }
        Lam "Xóa $congCu (Python / rustup / bộ dịch Rust riêng của CI)" { Remove-Item -LiteralPath $congCu -Recurse -Force }
    } elseif (Test-Path -LiteralPath $congCu) { Canh "$congCu không có tệp đánh dấu $TEN_DANH_DAU — không xóa" }
    # Trạng thái (giữ SID) chỉ bỏ khi hồ sơ của tài khoản CI đã hết — còn thì lần -Go sau xóa tiếp được
    $conHoSo = $sid -and -not $script:XemTruoc -and @(Get-CimInstance Win32_UserProfile -Filter "SID='$sid'").Count
    if ($conHoSo) { Canh "hồ sơ của $TaiKhoan chưa xóa được — giữ $TEP_TRANG_THAI, chạy lại -Go sau (khởi động lại máy nếu hồ sơ đang bị giữ)" }
    elseif (Test-Path -LiteralPath $TEP_TRANG_THAI) { Lam "Xóa $TEP_TRANG_THAI (giữ bản ACL cũ acl-*.txt bên cạnh)" { Remove-Item -LiteralPath $TEP_TRANG_THAI -Force } }
    if ($coSan) { Bao "Xong. Dịch vụ $tenDv có từ trước script — xem dòng cảnh báo trên (nếu có) về tài khoản của nó." }
    else { Bao "Xong. Muốn máy chạy nhận việc như trước: mở $ThuMucMayChay\run.cmd bằng tài khoản của mình." }
    return
}

# ==================================================================================================================================== Cài
Kiem_May_Chay_Ranh $script:XemTruoc $true
if (-not (Test-Path -LiteralPath (Join-Path $ThuMucMayChay 'bin\RunnerService.exe'))) { throw "Không thấy $ThuMucMayChay\bin\RunnerService.exe" }

# Kiểm trước khi đổi gì: thư mục công cụ, trạng thái mất, hồ sơ mở, điểm nối
$danhDau = Join-Path $ThuMucCongCu $TEN_DANH_DAU
$congCuCu = Lay $tt 'thu_muc_cong_cu'
if ($congCuCu -and (Duong_Day_Du $congCuCu) -ne $ThuMucCongCu) { throw "Lần cài trước dùng thư mục công cụ $congCuCu — gỡ (-Go) trước khi đổi -ThuMucCongCu" }
Rao_Cong_Cu $ThuMucCongCu
if ((Test-Path -LiteralPath $ThuMucCongCu) -and -not (Test-Path -LiteralPath $danhDau)) {
    Dung "$ThuMucCongCu đã có mà không do script tạo (thiếu tệp đánh dấu $TEN_DANH_DAU) — chọn -ThuMucCongCu khác hay dọn tay"
}
if (-not $tt) {
    $dau = @()
    if ($nguoi) { $dau += "tài khoản $TaiKhoan đã có" }
    if (Env_Cua_Script $envMay $ThuMucCongCu) { $dau += "$envMay trỏ vào $ThuMucCongCu" }
    if (Test-Path -LiteralPath $danhDau) { $dau += "$ThuMucCongCu do script tạo" }
    if ($dau) {
        $s = "Không có $TEP_TRANG_THAI mà $($dau -join '; ') — trạng thái lần cài trước đã mất, bản gốc (chủ sở hữu $ThuMucMayChay, .env, tài khoản dịch vụ) không còn biết đúng; gỡ tay theo docs/bao-tri.md mục 3b rồi chạy lại"
        if ($script:XemTruoc -and -not $quanTri) { Canh "(không quyền quản trị nên chưa đọc được trạng thái — có thể chỉ là lần chạy lại) $s" } else { Dung $s }
    }
}
if (Mo_Cho_Moi_Nguoi $HoSoNguoiDung $true) { Dung "Hồ sơ $HoSoNguoiDung cho Users / Everyone đọc — tài khoản CI đọc được cả hồ sơ; bỏ quyền đó (Properties > Security) rồi chạy lại" }
$moChung = Thu_Muc_Mo (@($HoSoNguoiDung) + $ChanO) 2
foreach ($d in $moChung) { Canh "thư mục mở cho Users / Everyone (tài khoản CI đọc được dù hồ sơ / Deny chặn — tự kiểm sẽ báo SAI): $d" }
# Dừng dịch vụ (lần cài trước đang chạy dưới tài khoản CI) TRƯỚC khi dò điểm nối: việc CI chạy giữa lúc dò và lúc đổi chủ sở hữu có thể
# cắm junction trỏ vào hồ sơ. Bước 4 dò lại ngay trước icacls /grant, /setowner.
$dvCo = Get-Service -Name $tenDv -ErrorAction SilentlyContinue
$dvTkCu = $null; $dvChay = $false; $dvKieu = $null
if ($dvCo) {
    $dvTkCu = (Get-CimInstance Win32_Service -Filter "Name='$tenDv'").StartName
    $dvChay = ($dvCo.Status -eq 'Running')
    $dvKieu = [string]$dvCo.StartType
    Bao "Dịch vụ $tenDv đã có, chạy bằng $dvTkCu"
}
if ($dvCo -and $dvCo.Status -ne 'Stopped') { Lam "Dừng dịch vụ $tenDv trong lúc đổi (cuối lượt khởi động lại)" { Stop-Service -Name $tenDv -Force } }
Kiem_May_Chay_Ranh $script:XemTruoc $false
$noi = Diem_Noi_Ra_Ngoai $ThuMucMayChay
if ($noi) { Dung "Có điểm nối trỏ ra ngoài ${ThuMucMayChay}: $($noi -join '; ') — $loiDiemNoi" }

$pyGoc = Python_Goc
$rustupGoc = Rustup_Goc
Bao "Python chép cho CI: $pyGoc; rustup: $rustupGoc"
$pyCi = Join-Path $ThuMucCongCu 'python'
$cargoCi = Join-Path $ThuMucCongCu 'cargo'
$rustupCi = Join-Path $ThuMucCongCu 'rustup'

# PATH của CI = công cụ CI + PATH của máy (bỏ mục tài khoản CI không đọc được); PATH riêng của người dùng không sang
$khongDoc = @($HoSoNguoiDung) + $ChanO
$pathMay = @()
foreach ($m in [Environment]::GetEnvironmentVariable('Path', 'Machine').Split(';')) {
    $m = $m.Trim()
    if (-not $m) { continue }
    if ($khongDoc | Where-Object { Nam_Trong $m $_ }) { Canh "PATH của máy có mục tài khoản CI không đọc được (bỏ khỏi PATH của CI): $m"; continue }
    $pathMay += $m
}
foreach ($m in @([string][Environment]::GetEnvironmentVariable('Path', 'User') -split ';')) {
    $m = $m.Trim()
    if ($m -and $pathMay -notcontains $m) { Canh "PATH riêng của người dùng không sang CI (máy chạy chỉ thấy PATH của máy): $m" }
}
foreach ($ct in 'git.exe', 'node.exe', 'npm.cmd') {
    # mục PATH hỏng (ổ không có, ký tự lạ) làm Join-Path / Test-Path ném lỗi khi ErrorActionPreference = Stop — coi như không có
    if (-not ($pathMay | Where-Object { try { Test-Path -LiteralPath ($_.TrimEnd('\') + '\' + $ct) } catch { $false } })) {
        Canh "không thấy $ct trong PATH của máy — CI dưới tài khoản mới không chạy được; cài bản cho cả máy (Program Files) rồi chạy lại script"
    }
}
if (-not (@("$env:ProgramFiles\LibreOffice\program\soffice.exe", "${env:ProgramFiles(x86)}\LibreOffice\program\soffice.exe") | Where-Object { Test-Path -LiteralPath $_ })) {
    Canh 'không thấy LibreOffice trong Program Files — test cần LibreOffice sẽ hỏng dưới tài khoản CI'
}
$pathCi = @((Join-Path $cargoCi 'bin'), $pyCi) + $pathMay
# Dòng giữ lại của .env cũ: bỏ CARGO_HOME / RUSTUP_HOME / PATH (script ghi) và biến trỏ vào chỗ tài khoản CI không đọc được (vd RUNNER_TOOL_CACHE)
$nguonEnv = $null
if (Test-Path -LiteralPath $envGoc) { $nguonEnv = $envGoc } elseif (-not $tt -and (Test-Path -LiteralPath $envMay)) { $nguonEnv = $envMay }
$giu = @()
if ($nguonEnv) {
    foreach ($d in @(Get-Content -LiteralPath $nguonEnv -Encoding UTF8)) {
        if ($d -match '^(CARGO_HOME|RUSTUP_HOME|PATH)=') { continue }
        $gt = ($d -split '=', 2)[-1]
        if ($d -match '=' -and ($khongDoc | Where-Object { $gt.IndexOf($_, [StringComparison]::OrdinalIgnoreCase) -ge 0 })) {
            Canh "bỏ biến của .env cũ trỏ vào chỗ tài khoản CI không đọc được: $(($d -split '=', 2)[0])"; continue
        }
        $giu += $d
    }
}
$tepPath = Join-Path $ThuMucMayChay '.path'
if (Test-Path -LiteralPath $tepPath) {
    $hong = @([string](Get-Content -LiteralPath $tepPath -Raw) -split ';' | ForEach-Object { $_.Trim() } | Where-Object { $m = $_; $m -and ($khongDoc | Where-Object { Nam_Trong $m $_ }) })
    Canh "có $tepPath (PATH lúc cài máy chạy; máy chạy Windows chỉ nạp .env nhưng công cụ đọc tệp này thấy PATH cũ) — $($hong.Count) mục tài khoản CI không đọc được; CI báo thiếu công cụ thì sửa / xóa tay tệp đó"
}

# 1. Trạng thái + ACL cũ (lần cài đầu — chưa có trang_thai.json); chạy lại với thư mục chặn mới thì gộp vào trạng thái
if (-not $tt) {
    Lam "Tạo $THU_MUC_TRANG_THAI (chỉ Administrators + SYSTEM), lưu ACL gốc của $ThuMucMayChay và các thư mục chặn, ghi trang_thai.json" {
        New-Item -ItemType Directory -Force -Path $THU_MUC_TRANG_THAI | Out-Null
        Chay 'icacls' @($THU_MUC_TRANG_THAI, '/inheritance:r', '/grant:r', "*${SID_ADMINS}:(OI)(CI)F", "*${SID_SYSTEM}:(OI)(CI)F", '/Q')
        Chay 'icacls' @($ThuMucMayChay, '/save', (Join-Path $THU_MUC_TRANG_THAI 'acl-may-chay.txt'), '/C', '/Q')
        for ($i = 0; $i -lt $ChanO.Count; $i++) { Chay 'icacls' @($ChanO[$i], '/save', (Join-Path $THU_MUC_TRANG_THAI "acl-chan-$i.txt"), '/C', '/Q') }
        $coEnv = Test-Path -LiteralPath $envMay
        if ($coEnv) { Copy-Item -LiteralPath $envMay -Destination $envGoc -Force }
        $o = [ordered]@{
            ngay = (Get-Date -Format 'yyyy-MM-dd HH:mm')
            tai_khoan = $TaiKhoan
            sid = $null
            chu_may_chay = (Get-Acl -LiteralPath $ThuMucMayChay).GetOwner([Security.Principal.SecurityIdentifier]).Value
            dich_vu = $tenDv
            dich_vu_co_san = [bool]$dvCo
            dich_vu_tai_khoan_cu = $dvTkCu
            dich_vu_dang_chay = $dvChay
            dich_vu_kieu_chay_cu = $dvKieu
            env_co_san = $coEnv
            thu_muc_cong_cu = $ThuMucCongCu
            chan = $ChanO
        }
        Ghi_Tep $TEP_TRANG_THAI ($o | ConvertTo-Json)
        $script:tt = Doc_Trang_Thai
    }
} else {
    $chanCu = @($tt.chan)
    $chanMoi = @($ChanO | Where-Object { $chanCu -notcontains $_ })
    if ($chanMoi) {
        Lam "Thêm $($chanMoi -join '; ') vào thư mục chặn của trang_thai.json (-Go gỡ đủ), lưu ACL gốc của chúng" {
            for ($j = 0; $j -lt $chanMoi.Count; $j++) {
                Chay 'icacls' @($chanMoi[$j], '/save', (Join-Path $THU_MUC_TRANG_THAI "acl-chan-$($chanCu.Count + $j).txt"), '/C', '/Q')
            }
            $tt.chan = @($chanCu + $chanMoi)
            Ghi_Tep $TEP_TRANG_THAI ($tt | ConvertTo-Json)
        }
    }
    $ChanO = @($chanCu + $chanMoi)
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

# Bước 3–7 đổi .env, quyền, dịch vụ: lỗi giữa chừng thì máy chạy ở trạng thái lửng — báo cách trả lại
try {
    # 3. Công cụ riêng của CI
    Lam "Tạo ${ThuMucCongCu} (tệp đánh dấu $TEN_DANH_DAU): chỉ Administrators, SYSTEM và $TaiKhoan (sửa)" {
        New-Item -ItemType Directory -Force -Path $ThuMucCongCu | Out-Null
        Ghi_Tep $danhDau "Thư mục công cụ CI do scripts/ci/cach_ly_may_chay.ps1 tạo — chạy script với -Go thì xóa cả thư mục.`n"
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

    # 4. Thư mục máy chạy: quyền sửa + chủ sở hữu (git không làm việc trong thư mục của người khác). Dò lại điểm nối ngay trước
    #    (dịch vụ đã dừng từ trước lần dò đầu — không còn việc CI nào cắm thêm được)
    if (-not $script:XemTruoc) {
        $noi = Diem_Noi_Ra_Ngoai $ThuMucMayChay
        if ($noi) { throw "Có điểm nối trỏ ra ngoài ${ThuMucMayChay}: $($noi -join '; ') — $loiDiemNoi" }
    }
    Lam "Cấp $TaiKhoan quyền sửa $ThuMucMayChay (kế thừa xuống _work, _work\_tool, thư mục dựng Rust)" {
        Chay 'icacls' @($ThuMucMayChay, '/grant', "*${sid}:(OI)(CI)M", '/C', '/Q')
    }
    Lam "Đặt $TaiKhoan làm chủ sở hữu mọi tệp trong $ThuMucMayChay (thư mục dựng lớn thì vài phút)" {
        Chay 'icacls' @($ThuMucMayChay, '/setowner', "*$sid", '/T', '/C', '/Q') -ChiCanh
    }

    # 5. .env của máy chạy (máy chạy nạp tệp này lúc khởi động)
    $envMoi = @("CARGO_HOME=$cargoCi", "RUSTUP_HOME=$rustupCi", ('PATH=' + ($pathCi -join ';')))
    Lam "Ghi ${envMay}: CARGO_HOME, RUSTUP_HOME, PATH (công cụ CI trước, rồi PATH của máy); giữ $($giu.Count) dòng của .env cũ" {
        Ghi_Tep $envMay ((($giu + $envMoi) -join "`n") + "`n")
    }

    # 6. Chặn .secrets\ và data\ của dự án (Deny hẹp; hồ sơ người dùng dựa vào ACL mặc định — tự kiểm ở bước 8)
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
            # lần trước tự kiểm sai thì script đã đặt Disabled
            if ((Get-Service -Name $tenDv).StartType -eq 'Disabled') { Set-Service -Name $tenDv -StartupType Automatic }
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
} catch {
    Canh "Lỗi giữa bước 3 và 7: $($_.Exception.Message)"
    Canh ".env của máy chạy có thể đã trỏ $ThuMucCongCu và dịch vụ $tenDv đang dừng — run.cmd bằng tài khoản mình cũng không chạy đúng. Sửa lỗi rồi chạy lại script, hoặc chạy script với -Go để trả máy chạy về như cũ (docs/bao-tri.md mục 3b)."
    throw
}

# 8. Tự kiểm
if ($script:XemTruoc) {
    Bao 'Xem trước xong. Làm thật: chạy lại không -WhatIf trong PowerShell "Run as administrator"; cuối lượt script tự kiểm dưới tài khoản CI.'
    return
}
Cho_May_Chay_Nghe $batDau
try { Tu_Kiem $matKhau $moChung }
catch {
    $loiGoc = $_
    # Cách ly còn hở mà dịch vụ đang chạy dưới tài khoản CI và nhận việc: dừng, đặt Disabled trước khi báo lỗi; lỗi tắt dịch vụ chỉ
    # cảnh báo — vẫn ném lỗi tự kiểm
    try {
        Lam "Dừng dịch vụ $tenDv và đặt Disabled (tự kiểm sai — không nhận việc CI khi cách ly còn hở)" {
            Stop-Service -Name $tenDv -Force -ErrorAction SilentlyContinue
            Set-Service -Name $tenDv -StartupType Disabled
        }
        Canh "Dịch vụ $tenDv đã dừng và tắt. Sửa các mục SAI trong bảng trên rồi chạy lại script (tự bật lại dịch vụ), hay chạy với -Go để trả máy chạy về như cũ."
    } catch {
        Canh "KHÔNG tắt được dịch vụ $tenDv ($($_.Exception.Message)) — tắt tay ngay: services.msc > $tenDv > Stop, Startup type Disabled."
    }
    throw $loiGoc
}
Bao "Xong. Máy chạy là dịch vụ $tenDv dưới $TaiKhoan — không mở run.cmd nữa. Chạy một lượt CI để kiểm (docs/bao-tri.md mục 3b)."
