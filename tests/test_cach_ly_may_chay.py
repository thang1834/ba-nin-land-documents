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
            'Remove-CimInstance', 'Invoke-CimMethod', 'Chay', 'Ghi_Tep')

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


def test_workflow_dung_lai_venv_khi_python_goc_doi_cho():
    # Sau khi cách ly, Python của CI chuyển sang C:\banin-ci\python: venv cũ trỏ Python trong hồ sơ người dùng (bị chặn) phải tự dựng lại
    kiem = (ROOT / '.github' / 'workflows' / 'kiem.yml').read_text(encoding='utf-8')
    for ten in ('gtdd-venv', 'pip-audit-venv'):
        assert re.search(rf'{ten}\\Scripts\\python\.exe" -c "pass" \|\| rmdir /s /q "%RUNNER_TOOL_CACHE%\\{ten}"', kiem), ten
