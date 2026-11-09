# mo_cong_tiep_nhan.ps1 — mở cổng 8510 (config.MAY_CHU_CONG) trên tường lửa Windows cho máy chủ tiếp nhận hồ sơ từ điện thoại
# (scripts\may_chu_tiep_nhan.py, chay_giao_dien.bat chạy kèm). Chạy một lần, cần quyền quản trị (tự hỏi nâng quyền). Chỉ mở cho
# máy cùng mạng nội bộ (LocalSubnet), hồ sơ mạng Riêng tư / Miền — mạng Công cộng không mở.
# File lưu UTF-8 KHÔNG BOM như chay_giao_dien.bat; PowerShell 5.1 đọc file không BOM theo ANSI nên câu in ra viết không dấu.
param([switch]$TuDong)   # -TuDong: trang Tiep nhan ho so goi (nut Mo nhan ho so): khong pause, cua so tu dong, cho xong (-Wait)
$ErrorActionPreference = 'Stop'
$ten = 'GTDD tiep nhan ho so (8510)'
$cong = 8510

$la_quan_tri = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $la_quan_tri) {
    Write-Host 'Mo cong tren tuong lua can quyen quan tri - dang hoi nang quyen (bam Yes o hop thoai)...'
    try {
        $them = if ($TuDong) { ' -TuDong' } else { '' }
        Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"$them" -Wait
    } catch {
        Write-Host "Khong nang duoc quyen (da tu choi?): $_"
        if (-not $TuDong) { pause }
        exit 2
    }
    exit
}

try {
    Get-NetFirewallRule -DisplayName $ten -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $ten -Direction Inbound -Protocol TCP -LocalPort $cong -RemoteAddress LocalSubnet `
        -Profile Private,Domain -Action Allow | Out-Null
    Write-Host "Da mo cong $cong (TCP, chieu vao) cho may cung mang noi bo - luat tuong lua '$ten'."
    Write-Host 'Dien thoai cung Wi-Fi vao duoc dia chi / ma QR ma chay_giao_dien.bat hien ra.'
    Write-Host 'Neu Wi-Fi dang la mang "Cong cong" (Public) thi doi sang "Rieng tu" (Private) trong Cai dat > Mang, luat moi co tac dung.'
} catch {
    Write-Host "Khong mo duoc cong ${cong}: $_"
    if (-not $TuDong) { pause }
    exit 1
}
if (-not $TuDong) { pause }
