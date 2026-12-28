"""Ba dịch vụ systemd của máy chủ trung tâm (trung_tam/trien_khai/banin-api.service, banin-tho.service, banin-cua.service) và các dịch vụ
chạy theo lịch cai_van_hanh.sh sinh ra: trần bộ nhớ / số tác vụ, siết quyền (28/11/2026 — docs/may-chu-trung-tam.md mục 9). Chỉ đọc file
trong kho, không cần CSDL, không chạm systemd thật."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TK = ROOT / 'trung_tam' / 'trien_khai'
DON_VI = ('banin-api.service', 'banin-tho.service', 'banin-cua.service')
# in PDF đơn: trung_tam/routers/nhap_don.py → ui/core/don_dang_ky.pdf_from_html; cửa Rust → rust/crates/may_chu/src/tuyen_ghi/pdf_in.rs
CHAY_CHROMIUM = ('banin-api.service', 'banin-cua.service')
CHAY_TIEN_TRINH_CON = ('banin-api.service', 'banin-tho.service', 'banin-cua.service')   # Chromium, script các bước, LibreOffice
SIET_THEM = ('ProtectKernelTunables=true', 'ProtectKernelModules=true', 'ProtectControlGroups=true', 'RestrictSUIDSGID=true',
             'LockPersonality=true', 'RestrictRealtime=true', 'SystemCallArchitectures=native')
# #1033: dịch vụ chạy Chromium mở đúng không gian tên sandbox cần; banin-tho không chạy Chromium nên cấm hết
NAMESPACES_CHROMIUM = 'user mount net pid uts'


def doc_don_vi(f):
    """File đơn vị systemd → {mục: {khóa: [giá trị, …]}} — systemd cho phép một khóa lặp (EnvironmentFile, Environment), nên giữ danh sách."""
    kq, muc = {}, None
    for dong in Path(f).read_text(encoding='utf-8').splitlines():
        dong = dong.strip()
        if not dong or dong.startswith(('#', ';')):
            continue
        if dong.startswith('[') and dong.endswith(']'):
            muc = kq.setdefault(dong[1:-1], {})
            continue
        khoa, _, gia_tri = dong.partition('=')
        muc.setdefault(khoa.strip(), []).append(gia_tri.strip())
    return kq


def _mot(dv, khoa):
    gt = dv['Service'].get(khoa, [])
    assert len(gt) == 1, f'{khoa}: cần đúng một dòng, có {gt}'
    return gt[0]


def _so_bo_nho(gt):
    """'30%' → ('%', 30.0); '512M' / '2G' / '1073741824' → ('B', số byte)."""
    m = re.fullmatch(r'(\d+(?:\.\d+)?)([KMGT%]?)', gt)
    assert m, f'giá trị bộ nhớ lạ: {gt}'
    so, don = float(m.group(1)), m.group(2)
    if don == '%':
        assert 0 < so < 100, gt
        return '%', so
    return 'B', so * 1024 ** ' KMGT'.index(don or ' ')


def test_moi_dich_vu_co_tran_bo_nho_va_so_tac_vu():
    for f in DON_VI:
        dv = doc_don_vi(TK / f)
        cao, tran = _so_bo_nho(_mot(dv, 'MemoryHigh')), _so_bo_nho(_mot(dv, 'MemoryMax'))
        assert cao[0] == tran[0], f'{f}: MemoryHigh và MemoryMax phải cùng kiểu (phần trăm / byte)'
        assert cao[1] < tran[1], f'{f}: MemoryHigh phải nhỏ hơn MemoryMax'
        assert 0 < int(_mot(dv, 'TasksMax')) <= 16384, f


def test_chi_thi_cu_van_con_va_siet_them_du():
    for f in DON_VI:
        s = doc_don_vi(TK / f)['Service']
        for chi_thi in ('NoNewPrivileges=true', 'PrivateTmp=true', 'ProtectSystem=full', 'ProtectHome=true', *SIET_THEM):
            khoa, gt = chi_thi.split('=')
            assert s.get(khoa) == [gt], f'{f}: thiếu {chi_thi}'
        assert s.get('RestrictNamespaces') == [NAMESPACES_CHROMIUM if f in CHAY_CHROMIUM else 'true'], f
        assert s.get('User') == ['banin'], f'{f}: dịch vụ phải chạy người dùng riêng banin (#1033)'
        assert s.get('Restart'), f'{f}: thiếu Restart='
        # Chromium cần bộ nhớ vừa ghi vừa chạy (JIT của V8): chỉ thị này làm hỏng in PDF đơn
        assert 'MemoryDenyWriteExecute' not in s, f


def test_dich_vu_co_tien_trinh_con_khong_bi_dung_ca_khi_mot_tien_trinh_het_bo_nho():
    """OOMPolicy=continue: tiến trình con chạm trần bị giết thì dịch vụ vẫn chạy, lượt đó báo lỗi. Cả máy thiếu RAM: máy làm việc bị
    chọn trước API, cả hai trước PostgreSQL / Caddy (0)."""
    diem = {}
    for f in CHAY_TIEN_TRINH_CON:
        dv = doc_don_vi(TK / f)
        assert _mot(dv, 'OOMPolicy') == 'continue', f
        diem[f] = int(_mot(dv, 'OOMScoreAdjust'))
    assert diem['banin-tho.service'] > diem['banin-api.service'] > 0
    assert diem['banin-tho.service'] > diem['banin-cua.service'] > 0


def test_sandbox_chromium_bat_o_dich_vu_chay_chromium():
    """#1033 bảo mật chặt: Chromium in PDF chạy sandbox thật (không --no-sandbox ở cả Python lẫn Rust), dịch vụ chạy
    người dùng riêng banin, RestrictNamespaces mở đúng loại không gian tên sandbox cần (cgroup/ipc vẫn cấm), và
    cai_trinh_duyet.sh cài profile AppArmor cấp userns cho Chrome for Testing (Ubuntu 24.04 chặn userns chưa profile)."""
    nguon = (ROOT / 'ui' / 'core' / 'don_dang_ky.py').read_text(encoding='utf-8')
    linux = re.search(r"^LINUX_EXTRA_ARGS = \[(.*)\] if sys\.platform\.startswith\('linux'\) else \[\]$", nguon, re.M)
    assert linux and "'--no-sandbox'" not in linux.group(1) and "'--disable-dev-shm-usage'" in linux.group(1)
    pdf = nguon[nguon.index('def pdf_from_html('):]
    pdf = pdf[:pdf.index('\ndef ')]
    assert '*LINUX_EXTRA_ARGS' in pdf and '--no-sandbox' not in pdf
    rs = (ROOT / 'rust' / 'crates' / 'may_chu' / 'src' / 'tuyen_ghi' / 'pdf_in.rs').read_text(encoding='utf-8')
    co = re.search(r'^pub\(crate\) const LINUX_THEM: \[&str; \d+\] = \[(.*)\];$', rs, re.M)
    assert co and '"--no-sandbox"' not in co.group(1) and '"--disable-dev-shm-usage"' in co.group(1)
    assert 'if cfg!(target_os = "linux") {' in rs and 'lenh.args(LINUX_THEM);' in rs
    for f in CHAY_CHROMIUM:
        dv = doc_don_vi(TK / f)['Service']
        assert dv.get('RestrictNamespaces') == [NAMESPACES_CHROMIUM], f
        assert dv.get('User') == ['banin'], f
    sh = (TK / 'cai_trinh_duyet.sh').read_text(encoding='utf-8')
    assert 'profile banin-chromium /opt/banin/trinh_duyet/**/chrome flags=(unconfined)' in sh
    assert 'userns,' in sh and 'apparmor_parser -r' in sh
    # profile cài cả khi trình duyệt đã đúng bản (trước lối thoát sớm), không thì máy đã cài không bao giờ có profile
    assert sh.index('cai_profile_apparmor\n') < sh.index('.phien_ban')


def test_dich_vu_khac_khong_chay_chromium():
    """banin-tho cũng RestrictNamespaces=true vì không chạy Chromium: script các bước và vòng nhận việc không gọi pdf_from_html (cửa Rust
    banin-cua thì có — CHAY_CHROMIUM)."""
    cac_tep = [*(ROOT / 'scripts').rglob('*.py'), *(ROOT / 'trung_tam' / x for x in ('lam_viec.py', 'bo_chay.py', 'buoc_1.py', 'buoc_2.py', 'so_nen.py'))]
    goi = [f.relative_to(ROOT).as_posix() for f in cac_tep if 'pdf_from_html' in f.read_text(encoding='utf-8', errors='replace')]
    assert goi == []


def test_dich_vu_theo_lich_cua_cai_van_hanh_co_tran_bo_nho():
    """cai_van_hanh.sh: khuôn don_vi (sao lưu, thử khôi phục, tự kiểm) và banin-kho-drive (muc-luc / ban-giao chép từ nó bằng sed) có
    MemoryMax trong mục [Service]."""
    sh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    khuon = sh[sh.index('don_vi() {'):]
    khuon = khuon[:khuon.index('\nEOF')]
    kho = sh[sh.index('cat > /etc/systemd/system/banin-kho-drive.service'):]
    kho = kho[:kho.index('\nEOF')]
    for doan in (khuon, kho):
        dich_vu = doan[doan.index('[Service]'):]
        assert re.search(r'^MemoryMax=\d+%$', dich_vu, re.M), doan[:60]
    assert 'banin-kho-drive.service > /etc/systemd/system/banin-muc-luc.service' in sh
    assert 'banin-kho-drive.service > /etc/systemd/system/banin-ban-giao.service' in sh
    assert 'banin-kho-drive.service > "/etc/systemd/system/banin-$lv.service"' in sh


def test_timer_viec_nen_cua_api_chi_sinh_khong_bat():
    """KT-5: cai_van_hanh.sh sinh unit + timer cho ba việc nền của trung_tam/lich_nen.py (cùng tên với lich_nen.TIMER, gọi đúng lệnh) nhưng
    không bật / tắt chúng — người quản trị bật bằng tay; luồng trong API thôi theo liên kết của timer đã bật."""
    from trung_tam import lich_nen
    sh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    vong = sh[sh.index('for lv in bao-cao-ngay so-theo-doi-sheet phan-loai-sheet; do'):]
    vong = vong[:vong.index('\ndone')]
    # vỏ chọn bản Python / Rust; nhật ký mang tên việc, không phải "sh"
    assert ('"s|^ExecStart=.*|ExecStart=/bin/sh /opt/banin/app/trung_tam/trien_khai/banin-lich-nen $lv\\nSyslogIdentifier=banin-$lv|"'
            in vong)
    assert (TK / 'banin-lich-nen').read_text(encoding='utf-8').rstrip().endswith('exec "$PY" -m trung_tam.lich_nen "$@"')
    assert sorted(lich_nen.TIMER.values()) == sorted(f'banin-{v}' for v in ('bao-cao-ngay', 'so-theo-doi-sheet', 'phan-loai-sheet'))
    assert set(lich_nen.TIMER) == {'bao-cao-ngay', 'so-theo-doi-sheet', 'phan-loai-sheet'}
    assert 'cat > /etc/systemd/system/banin-bao-cao-ngay.timer' in sh and 'OnCalendar=*-*-* 23:00:00 Asia/Ho_Chi_Minh' in sh
    assert 'cat > "/etc/systemd/system/banin-$lv.timer"' in sh and 'OnUnitInactiveSec=5min' in sh
    for dong in sh.splitlines():
        if 'systemctl' in dong and ('enable' in dong or 'disable' in dong):
            assert not any(t in dong for t in lich_nen.TIMER.values()), dong


def test_han_luu_moi_dem_timer_bat_viec_theo_bien():
    """BM-13: banin-han-luu chép khuôn banin-kho-drive (người dùng banin, trung_tam.env — nơi đặt TRUNG_TAM_HAN_LUU, trần bộ nhớ), chạy
    thẳng bản Python mỗi đêm 02:40; timer luôn bật — mặc định tắt nằm ở biến (trung_tam/han_luu.py)."""
    sh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    assert 'banin-kho-drive.service > /etc/systemd/system/banin-han-luu.service' in sh
    assert "-e 's|^ExecStart=.*|ExecStart=/opt/banin/venv/bin/python -m trung_tam.han_luu|'" in sh
    timer = sh[sh.index('cat > /etc/systemd/system/banin-han-luu.timer'):]
    timer = timer[:timer.index('\nEOF')]
    assert 'OnCalendar=*-*-* 02:40:00 Asia/Ho_Chi_Minh' in timer and 'Persistent=true' in timer
    assert any('enable' in d and 'banin-han-luu.timer' in d for d in sh.splitlines())


def test_timer_kho_drive_tat_co_chu_dich_thi_deploy_khong_bat_lai(tmp_path):
    """#1078: cai_van_hanh.sh tôn trọng timer banin-kho-drive tắt có chủ đích — tệp dấu /etc/banin/kho-drive-tat hoặc trạng thái
    disabled/masked/masked-runtime sẵn có đều giữ tắt qua deploy; cài lần đầu (chưa có unit) và đang enabled thì bật như trước;
    không token thì tắt cả ba timer Drive. Trạng thái đọc thẳng từ systemctl, không xét tệp unit: timer masked là symlink trỏ
    /dev/null nên [ -f ... ] sai, xét tệp thì masked trông như cài lần đầu. Chạy hàm bat_timer_drive trích từ script với
    systemctl giả, không chạm systemd thật."""
    import os
    import shutil
    import subprocess
    from pathlib import Path

    import pytest
    # Runner Windows: shutil.which('bash') trúng bash WSL (System32) có thể lỗi cấu hình mạng; ưu tiên Git Bash,
    # và chỉ dùng bash nào chạy thử được thật — không bash nào chạy được mới bỏ qua kèm lý do.
    ung_vien = []
    if os.name == 'nt':
        for goc in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)')):
            if goc:
                ung_vien += [str(Path(goc) / 'Git' / 'bin' / 'bash.exe'),
                             str(Path(goc) / 'Git' / 'usr' / 'bin' / 'bash.exe')]
        git = shutil.which('git')
        if git:
            ung_vien.append(str(Path(git).resolve().parent.parent / 'bin' / 'bash.exe'))
    bash_which = shutil.which('bash')
    if bash_which:
        ung_vien.append(bash_which)
    bash, loi = None, []
    for uv in dict.fromkeys(ung_vien):
        if not Path(uv).is_file():
            continue
        try:
            thu = subprocess.run([uv, '-c', 'echo ok'], capture_output=True, text=True, encoding='utf-8', timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            loi.append(f'{uv}: {e}')
            continue
        if thu.returncode == 0 and thu.stdout.strip() == 'ok':
            bash = uv
            break
        loi.append(f'{uv}: mã {thu.returncode} {thu.stderr.strip()[:200]}')
    if not bash:
        pytest.skip('không có bash chạy được (' + '; '.join(loi or ['không tìm thấy bash']) + ')')
    sh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    assert 'BANIN_KHO_DRIVE_TAT:-/etc/banin/kho-drive-tat' in sh
    # trạng thái cũ phải đọc trước khi unit bị ghi đè, không thì cài lần đầu và tắt có chủ đích trông như nhau;
    # và không được gác bằng [ -f tệp unit ]: timer masked là symlink -> /dev/null, -f sai nên masked bị coi như chưa cài
    assert sh.index('KHO_TIMER_TRUOC=$(systemctl is-enabled banin-kho-drive.timer') < \
        sh.index('cat > /etc/systemd/system/banin-kho-drive.timer')
    assert '[ -f /etc/systemd/system/banin-kho-drive.timer ]' not in sh
    # unit timer masked (symlink -> /dev/null) không bị ghi đè: cat > qua symlink chỉ ghi vào /dev/null
    assert '[ -L /etc/systemd/system/banin-kho-drive.timer ]' in sh
    assert 'readlink /etc/systemd/system/banin-kho-drive.timer)" = /dev/null' in sh
    ham = sh[sh.index('bat_timer_drive() {'):]
    ham = ham[:ham.index('\n}\n') + 3]
    dau = tmp_path / 'kho-drive-tat'

    def chay(kho_drive, truoc, co_dau):
        if co_dau:
            dau.touch()
        elif dau.exists():
            dau.unlink()
        script = ('systemctl() { echo "systemctl $*"; }\n' + ham +
                  f'KHO_DRIVE={kho_drive!r}\nKHO_TIMER_TRUOC={truoc!r}\nKHO_DRIVE_TAT={dau.as_posix()!r}\nbat_timer_drive\n')
        kq = subprocess.run([bash, '-c', script], capture_output=True, text=True, encoding='utf-8')
        assert kq.returncode == 0, kq.stderr
        chay.ra_cuoi = kq.stdout
        return [d for d in kq.stdout.splitlines() if d.startswith('systemctl ')]

    tat_kho = ['systemctl enable -q --now banin-muc-luc.timer banin-ban-giao.timer',
               'systemctl disable -q --now banin-kho-drive.timer']
    assert chay('/etc/banin/sao_luu_drive.json', 'enabled', True) == tat_kho        # có dấu: khóa cứng
    assert chay('/etc/banin/sao_luu_drive.json', 'disabled', False) == tat_kho      # đã disable sẵn (máy chủ hiện tại)
    # masked/masked-runtime: disable/enable không áp được — chỉ stop lượt đang chạy, giữ nguyên masked (kể cả khi có tệp dấu)
    masked_kho = ['systemctl enable -q --now banin-muc-luc.timer banin-ban-giao.timer',
                  'systemctl stop banin-kho-drive.timer']
    assert chay('/etc/banin/sao_luu_drive.json', 'masked', False) == masked_kho
    assert chay('/etc/banin/sao_luu_drive.json', 'masked-runtime', False) == masked_kho
    assert chay('/etc/banin/sao_luu_drive.json', 'masked', True) == masked_kho
    assert 'giữ masked' in chay.ra_cuoi and 'systemctl unmask banin-kho-drive.timer' in chay.ra_cuoi
    bat_kho = ['systemctl enable -q --now banin-muc-luc.timer banin-ban-giao.timer',
               'systemctl enable -q --now banin-kho-drive.timer']
    assert chay('/etc/banin/sao_luu_drive.json', '', False) == bat_kho              # cài lần đầu
    assert chay('/etc/banin/sao_luu_drive.json', 'not-found', False) == bat_kho     # is-enabled khi chưa có unit
    assert chay('/etc/banin/sao_luu_drive.json', 'enabled', False) == bat_kho
    assert chay('', 'enabled', False) == [
        'systemctl disable -q --now banin-kho-drive.timer banin-muc-luc.timer banin-ban-giao.timer']
