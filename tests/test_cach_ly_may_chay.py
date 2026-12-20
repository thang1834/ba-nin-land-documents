"""Script cách ly máy chạy CI (scripts/ci/cach_ly_may_chay.ps1 — BM-3, 29/11/2026; docs/bao-tri.md mục 3b): chỉ kiểm tĩnh, không chạy
script (cần quyền quản trị, đổi tài khoản / ACL / dịch vụ của máy thật). Cú pháp, -WhatIf không đổi gì (mọi lệnh đổi máy nằm trong khối
Lam — ShouldProcess), không in / ghi mật khẩu; workflow tự dựng lại venv khi Python gốc đổi chỗ."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PS1 = ROOT / 'scripts' / 'ci' / 'cach_ly_may_chay.ps1'

# Lệnh đổi trạng thái máy: phải nằm trong khối `Lam "<mô tả>" { … }` (không chạy khi -WhatIf)
LENH_DOI = ('New-LocalUser', 'Set-LocalUser', 'Remove-LocalUser', 'Add-LocalGroupMember', 'Remove-LocalGroupMember', 'New-Service',
            'Start-Service', 'Stop-Service', 'Remove-Item', 'Copy-Item', 'New-Item', 'New-ItemProperty', 'Remove-ItemProperty',
            'Remove-CimInstance', 'Invoke-CimMethod', 'Set-Service', 'Chay', 'Ghi_Tep')

KIEM_AST = r'''
$t = $null; $e = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:BANIN_PS1, [ref]$t, [ref]$e)
foreach ($x in $e) { "CU_PHAP $($x.Extent.StartLineNumber) $($x.Message)" }
$doi = $env:BANIN_LENH_DOI -split ','
$ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.CommandAst] }, $true) | ForEach-Object {
    $ten = $_.GetCommandName()
    if ($doi -notcontains $ten) { return }
    $p = $_.Parent; $trong = $false
    while ($p) {
        if ($p -is [System.Management.Automation.Language.CommandAst] -and $p.GetCommandName() -eq 'Lam') { $trong = $true; break }
        $p = $p.Parent
    }
    if (-not $trong) { "NGOAI_LAM $($_.Extent.StartLineNumber) $ten" }
}
"XONG"
'''


def _doc():
    return PS1.read_text(encoding='utf-8-sig')


def test_script_utf8_co_bom():
    # Windows PowerShell 5.1 đọc .ps1 không BOM theo bảng mã ANSI — chữ có dấu trong thông báo / tên dự án vỡ
    assert PS1.read_bytes().startswith(b'\xef\xbb\xbf'), 'scripts/ci/cach_ly_may_chay.ps1 phải lưu UTF-8 có BOM'


def test_co_xem_truoc_va_go():
    t = _doc()
    assert 'SupportsShouldProcess = $true' in t, 'cần -WhatIf (CmdletBinding SupportsShouldProcess)'
    assert re.search(r'\[switch\]\$Go\b', t), 'cần chế độ gỡ -Go'
    assert '$script:Cmd.ShouldProcess(' in t
    # tự kiểm dưới tài khoản CI có cả hai chiều: bị chặn và đọc được
    assert "'CHAN'" in t and "'DUOC'" in t and "'.secrets', 'data'" in t


@pytest.mark.skipif(not shutil.which('powershell'), reason='không có Windows PowerShell (chỉ chạy trên Windows)')
def test_cu_phap_va_moi_lenh_doi_may_trong_khoi_lam():
    env = {**os.environ, 'BANIN_PS1': str(PS1), 'BANIN_LENH_DOI': ','.join(LENH_DOI)}
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', KIEM_AST], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env, timeout=120)
    ra = r.stdout.splitlines()
    assert 'XONG' in ra, r.stdout + r.stderr
    loi = [d for d in ra if d.startswith(('CU_PHAP', 'NGOAI_LAM'))]
    assert not loi, 'Lỗi cú pháp / lệnh đổi máy nằm ngoài khối Lam (chạy cả khi -WhatIf):\n' + '\n'.join(loi)


def test_khong_in_khong_ghi_mat_khau():
    la = []
    for i, d in enumerate(_doc().splitlines(), 1):
        if re.search(r'ConvertFrom-SecureString|SecureStringToBSTR|PtrToString|password=|windowslogonpassword', d, re.I):
            la.append(f'{i}: {d.strip()[:120]}')
        if re.search(r'\$matkhau|\$tk\b', d, re.I) and re.search(r'Write-|Out-File|Set-Content|Add-Content|Tee-Object|\becho\b|Ghi_Tep', d, re.I):
            la.append(f'{i}: {d.strip()[:120]}')
        if 'GetNetworkCredential()' in d and 'Invoke-CimMethod' not in d:
            la.append(f'{i}: chuỗi mật khẩu chỉ được dùng ngay trong Invoke-CimMethod — {d.strip()[:100]}')
    assert not la, 'Mật khẩu tài khoản CI không được in / ghi tệp / đưa lên dòng lệnh:\n' + '\n'.join(la)


def _phan(ten):
    # Phần '# ====… Gỡ' / '# ====… Cài' của thân script
    t = _doc()
    dau = {m.group(1): m.end() for m in re.finditer(r'^# =+ (Gỡ|Cài)$', t, re.M)}
    if ten == 'Gỡ':
        return t[dau['Gỡ']:t.index('# ====', dau['Gỡ'])]
    return t[dau['Cài']:]


def _khoi(t, dau):
    # Khối { … } bắt đầu ở dòng chứa `dau` (đếm ngoặc nhọn)
    i = t.index(dau)
    j = t.index('{', i)
    sau = 0
    for k in range(j, len(t)):
        sau += {'{': 1, '}': -1}.get(t[k], 0)
        if sau == 0:
            return i, t[j:k + 1]
    raise AssertionError(f'khối {dau!r} không đóng ngoặc')


def test_go_khong_trang_thai_khong_xoa_env_hay_thu_muc():
    # -Go lần hai (trang_thai.json đã xóa) từng xóa mất .env gốc vừa trả lại: không có trạng thái thì không xóa gì, dừng / thoát
    go = _phan('Gỡ')
    assert re.search(r'^if \(\$Go\) \{\s*if \(-not \$tt\) \{', go, re.M), 'nhánh không có trạng thái phải là việc đầu tiên của -Go'
    _, khoi = _khoi(go, 'if (-not $tt) {')
    for lenh in ('Remove-Item', 'Copy-Item', 'Remove-LocalUser', 'Lam '):
        assert lenh not in khoi, f'-Go không có trạng thái không được gọi {lenh}'
    assert 'throw' in khoi and 'return' in khoi
    # .env chỉ xóa khi không có từ trước VÀ đúng là bản script ghi
    assert len(re.findall(r'Remove-Item -LiteralPath \$envMay', go)) == 1
    assert re.search(r'elseif \(Env_Cua_Script \$envMay \$congCu\) \{\s*Lam "Xóa \$envMay[^"]*" \{ Remove-Item -LiteralPath \$envMay', go)


def test_thu_muc_cong_cu_lay_tu_trang_thai_va_bi_rao():
    go, cai = _phan('Gỡ'), _phan('Cài')
    # -Go xóa đệ quy thư mục ghi trong trạng thái (không theo tham số), đã rào, chỉ khi có tệp đánh dấu
    assert '$ThuMucCongCu -Recurse' not in go and 'Remove-Item -LiteralPath $ThuMucCongCu' not in go
    assert "$congCu = Lay $tt 'thu_muc_cong_cu'" in go
    assert go.index('Rao_Cong_Cu $congCu') < go.index('Remove-Item -LiteralPath $congCu -Recurse')
    _, khoi_xoa = _khoi(go, 'elseif (Test-Path -LiteralPath (Join-Path $congCu $TEN_DANH_DAU)) {')
    assert 'Lam "Xóa $congCu' in khoi_xoa
    # Cài: ghi vào trạng thái, rào, thư mục có sẵn mà không có tệp đánh dấu thì dừng — tất cả trước việc đổi máy đầu tiên
    assert 'thu_muc_cong_cu = $ThuMucCongCu' in cai
    lam_dau = cai.index('Lam "')
    assert cai.index('Rao_Cong_Cu $ThuMucCongCu') < lam_dau
    assert cai.index('-not (Test-Path -LiteralPath $danhDau)') < lam_dau
    assert 'Ghi_Tep $danhDau' in cai


def test_mat_trang_thai_thi_cai_lai_dung():
    # Mất trang_thai.json mà tài khoản / .env / thư mục công cụ của lần trước còn: "bản gốc" sẽ sai (chủ = banin-ci, .env = bản script)
    cai = _phan('Cài')
    i, khoi = _khoi(cai, 'if (-not $tt) {')
    assert i < cai.index('Lam "'), 'kiểm mất trạng thái phải trước việc đổi máy đầu tiên'
    for can in ('$nguoi', 'Env_Cua_Script $envMay $ThuMucCongCu', 'Test-Path -LiteralPath $danhDau', 'Dung $s'):
        assert can in khoi, can


def test_khong_deny_ho_so_nguoi_dung():
    t = _doc()
    # Deny cả %USERPROFILE% làm Windows ghi ACL xuống mọi tệp của hồ sơ — bỏ; hồ sơ dựa vào ACL mặc định (tự kiểm), Deny hẹp ở dự án
    assert not re.search(r'\$ChanO\s*=.*HoSoNguoiDung', t)
    assert "$ChanO = @(foreach ($con in '.secrets', 'data')" in t
    deny = [m.start() for m in re.finditer(r"'/deny'", t)]
    assert len(deny) == 1
    _, khoi = _khoi(t, "# 6. Chặn .secrets\\ và data\\")
    assert "'/deny'" in khoi and 'foreach ($p in $ChanO)' in t[t.index('# 6. Chặn'):deny[0]]
    # tự kiểm: hồ sơ (ACL mặc định) và thư mục con mở cho Users / Everyone phải bị chặn
    assert "'hồ sơ người dùng (ACL mặc định)' 'dir' $HoSoNguoiDung 'CHAN'" in t
    assert 'Thu_Muc_Mo' in _phan('Cài') and '$MoChung' in t


def test_kiem_thu_muc_chan_theo_tham_so_chi_khi_cai():
    # -Go dùng tt.chan: thiếu data\ / .secrets\ hay hồ sơ theo tham số không được chặn việc gỡ
    t = _doc()
    _, khoi = _khoi(t, 'if (-not $Go) {')
    assert 'if (-not $ChanO) { Dung' in khoi and 'Test-Path -LiteralPath $HoSoNguoiDung -PathType Container' in khoi
    assert t.index('if (-not $Go) {') < t.index('if ($Go) {')
    assert t.count('if (-not $ChanO) { Dung') == 1


def test_tu_kiem_sai_thi_dung_va_tat_dich_vu():
    # Tự kiểm sai lúc dịch vụ đã chạy dưới tài khoản CI: dừng + Disabled trước khi báo lỗi; chạy lại thì bật lại
    cai = _phan('Cài')
    _, khoi = _khoi(cai, 'catch {\n    $loiGoc = $_')
    assert re.search(r'try \{ Tu_Kiem \$matKhau \$moChung \}\s*catch \{', cai)
    assert 'Stop-Service -Name $tenDv' in khoi and 'Set-Service -Name $tenDv -StartupType Disabled' in khoi
    # lỗi tắt dịch vụ bọc riêng (chỉ cảnh báo), cuối cùng vẫn ném lỗi gốc của tự kiểm
    _, tat = _khoi(khoi, 'try {')
    assert 'Set-Service -Name $tenDv -StartupType Disabled' in tat
    assert khoi.rstrip('}').rstrip().endswith('throw $loiGoc')
    assert "StartType -eq 'Disabled') { Set-Service -Name $tenDv -StartupType Automatic }" in cai
    # bước 3–7 bọc try: lỗi giữa chừng thì in cách trả lại (-Go)
    i, khoi37 = _khoi(cai, 'try {\n    # 3. Công cụ riêng của CI')
    assert '# 7. Dịch vụ của máy chạy' in khoi37
    sau = cai[i + len(khoi37):][:800]
    assert 'catch {' in sau and '-Go' in sau and 'throw' in sau


def test_dung_dich_vu_truoc_khi_do_diem_noi_va_do_lai_truoc_setowner():
    # Chạy lại: dịch vụ lần trước còn nhận việc CI giữa lúc dò điểm nối và icacls /setowner /T — dừng trước, dò lại ngay trước
    cai, go = _phan('Cài'), _phan('Gỡ')
    dung = cai.index('Stop-Service -Name $tenDv -Force')
    do = [m.start() for m in re.finditer(r'\$noi = Diem_Noi_Ra_Ngoai \$ThuMucMayChay', cai)]
    setowner = cai.index("'/setowner'")
    grant = cai.index("Chay 'icacls' @($ThuMucMayChay, '/grant'")
    assert len(do) == 2 and dung < do[0], 'dừng dịch vụ phải trước lần dò đầu'
    assert do[1] < grant < setowner and '# 5.' not in cai[do[1]:setowner], 'phải dò lại ngay trước /grant, /setowner'
    # -Go: dò lại sau khi dừng / xóa dịch vụ, ngay trước trả chủ sở hữu; thư mục công cụ dò trước khi xóa đệ quy
    do_go = [m.start() for m in re.finditer(r'\$noi = Diem_Noi_Ra_Ngoai \$ThuMucMayChay', go)]
    assert len(do_go) == 2
    assert go.index('Stop-Service') < do_go[1] < go.index("'/setowner'")
    assert go.index('Diem_Noi_Ra_Ngoai $congCu') < go.index('Remove-Item -LiteralPath $congCu -Recurse')


def test_go_xoa_ho_so_theo_sid_truoc_tai_khoan_va_giu_trang_thai():
    go = _phan('Gỡ')
    # hồ sơ theo SID (không phụ thuộc tài khoản còn), xóa trước tài khoản; còn hồ sơ thì giữ trang_thai.json (SID)
    assert '$hoSoCi = if ($sid) { @(Get-CimInstance Win32_UserProfile -Filter "SID=\'$sid\'") }' in go
    assert go.index('$hoSoCi | Remove-CimInstance') < go.index('Remove-LocalUser -Name $TaiKhoan')
    assert not re.search(r'if \(\$nguoi\) \{[^}]*Remove-CimInstance', go)
    assert go.index('$conHoSo') < go.index('Remove-Item -LiteralPath $TEP_TRANG_THAI')
    assert re.search(r'elseif \(Test-Path -LiteralPath \$TEP_TRANG_THAI\)', go)


KIEM_HAM = r'''
$t = $null; $e = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:BANIN_PS1, [ref]$t, [ref]$e)
foreach ($f in $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true)) { . ([scriptblock]::Create($f.Extent.Text)) }
$ThuMucMayChay = 'C:\actions-runner'; $THU_MUC_TRANG_THAI = 'C:\ProgramData\banin-ci'; $HoSoNguoiDung = 'C:\Users\ai'
$ThuMucDuAn = 'C:\Users\ai\du-an'; $ChanO = @('C:\Users\ai\du-an\.secrets', 'D:\du-an-khac\data')
foreach ($p in 'C:', 'D:', 'C:\Users', 'C:\Users\ai', 'C:\ProgramData', 'D:\du-an-khac', 'C:\banin-ci', 'E:\cong-cu\ci') {
    try { Rao_Cong_Cu $p; "RAO $p nhan" } catch { "RAO $p chan" }
}
$tep = Join-Path $env:BANIN_TAM 'env.txt'
[IO.File]::WriteAllText($tep, "A=1`nCARGO_HOME=C:\banin-ci\cargo`n")
"ENV $(Env_Cua_Script $tep 'C:\banin-ci') $(Env_Cua_Script $tep 'E:\khac') $(Env_Cua_Script $tep '') $(Env_Cua_Script (Join-Path $env:BANIN_TAM 'khong-co') 'C:\banin-ci')"
# ReadData, GENERIC_ALL, GENERIC_READ, FullControl | GENERIC_READ (âm khi ép int) là đọc; READ_CONTROL, SYNCHRONIZE, ghi thì không
"DOC $(Quyen_Doc 1) $(Quyen_Doc 0x10000000) $(Quyen_Doc ([int]-2147483648)) $(Quyen_Doc 0x00020000) $(Quyen_Doc 0x00100000) $(Quyen_Doc 0x2)"
'''


@pytest.mark.skipif(not shutil.which('powershell'), reason='không có Windows PowerShell (chỉ chạy trên Windows)')
def test_rao_thu_muc_cong_cu_va_nhan_env_cua_script(tmp_path):
    env = {**os.environ, 'BANIN_PS1': str(PS1), 'BANIN_TAM': str(tmp_path)}
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', KIEM_HAM], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env, timeout=120)
    ra = dict(d.split(' ', 1)[1].rsplit(' ', 1) for d in r.stdout.splitlines() if d.startswith('RAO '))
    assert ra == {'C:': 'chan', 'D:': 'chan', 'C:\\Users': 'chan', 'C:\\Users\\ai': 'chan', 'C:\\ProgramData': 'chan',
                  'D:\\du-an-khac': 'chan', 'C:\\banin-ci': 'nhan', 'E:\\cong-cu\\ci': 'nhan'}, r.stdout + r.stderr
    assert 'ENV True False False False' in r.stdout, r.stdout + r.stderr
    assert 'DOC True True True False False False' in r.stdout, r.stdout + r.stderr


def test_workflow_dung_lai_venv_khi_python_goc_doi_cho():
    # Sau khi cách ly, Python của CI chuyển sang C:\banin-ci\python: venv cũ trỏ Python trong hồ sơ người dùng (bị chặn) phải tự dựng lại.
    # 20/12/2026 (#1185): pip-audit sang ubuntu-latest, venv dựng mới trong RUNNER_TEMP mỗi lượt — không còn venv Windows dùng lại
    # (Kiểm tổng #738 đỏ đúng test này vì kỳ vọng cũ còn đòi pip-audit-venv dạng Windows).
    kiem = (ROOT / '.github' / 'workflows' / 'kiem.yml').read_text(encoding='utf-8')
    assert re.search(r'gtdd-venv\\Scripts\\python\.exe" -c "pass" \|\| rmdir /s /q "%RUNNER_TOOL_CACHE%\\gtdd-venv"', kiem)
    assert 'python -m venv "$RUNNER_TEMP/pip-audit-venv"' in kiem
    assert 'pip-audit-venv\\Scripts' not in kiem
