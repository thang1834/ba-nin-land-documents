"""cap_nhat.sh: kiểm khói và tự lùi khi bản mới không lên (trung_tam/trien_khai/cap_nhat.sh, docs/may-chu-trung-tam.md mục 9).
Không chạm máy thật: cả script chạy bằng bash của máy (Git Bash trên Windows) trên một cây thư mục máy chủ giả dưới tmp_path, với
systemctl / curl / runuser / readlink / sleep / python của venv / banin-van-hanh giả — mỗi lệnh ghi một dòng vào nhat_ky.txt và giữ
"trạng thái máy" trong thư mục gia/ (bản nào đang chạy, CSDL ở bản cấu trúc nào, bộ Rust nào). Kịch bản hỏng bật bằng biến GIA_*.
Thêm: quy tắc migration chỉ thêm (mục 6) — tự lùi mã dựa vào nó."""

import ast
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from .test_trien_khai_rust import GOC, TK, _bash

CU, MOI = 'cu11111', 'moi2222'
DON_VI = ('banin-api.service', 'banin-tho.service', 'banin-cua.service')
# Lệnh giả viết không gọi tiến trình con (đọc file bằng read, không cat / basename): mỗi tiến trình trên Git Bash của Windows tốn ~0,1 giây
DAU = r"""#!/bin/bash
co() { case " $1 " in *" $2 "*) return 0 ;; esac; return 1; }
doc() { REPLY=; [ -f "$1" ] && read -r REPLY < "$1"; }
echo "${0##*/} $*" >> "$GIA/nhat_ky.txt"
"""
# python của venv và banin-van-hanh: pip / compileall / alembic / van_hanh.py rust … (thư mục đang đứng = bản mã: BAN, trung_tam/dau.txt)
LENH_PY = DAU + r"""case " $* " in
    *' -m pip '*) [ "${GIA_PIP_LOI:-}" != 1 ] || exit 1 ;;
    *' alembic '*' heads '*) while read -r dong; do echo "$dong"; done < trung_tam/dau.txt ;;
    *' alembic '*' upgrade head '*)
        [ "${GIA_ALEMBIC_LOI:-}" != 1 ] || exit 1
        read -r dau _ < trung_tam/dau.txt
        echo "${GIA_CSDL_GHI:-$dau}" > "$GIA/csdl" ;;
    *' rust cai '*) [ -z "${GIA_RUST_CAI:-}" ] || echo "$GIA_RUST_CAI" > "$GIA/rust_hien_tai" ;;
    *' rust lui '*) echo rust-cu > "$GIA/rust_hien_tai" ;;
esac
exit 0
"""
LENH = {
    'runuser': DAU + 'shift 3\nexec "$@"\n',
    'readlink': DAU + 'doc "$GIA/rust_hien_tai"\n[ -n "$REPLY" ] && echo "$REPLY"\n',
    'sleep': DAU,
    # systemctl: restart = bản ở app/ thành bản đang chạy; is-active / show (NRestarts) theo bản đang chạy
    'systemctl': DAU + r"""doc "$GIA/../opt/app/BAN"; ban=$REPLY
doc "$GIA/dang_chay"; chay=$REPLY
case "$1" in
    stop) : > "$GIA/dang_chay" ;;
    restart) co "${GIA_RESTART_LOI:-}" "$ban" && exit 1
        echo "$ban" > "$GIA/dang_chay" ;;
    try-restart) co "${GIA_CUA_LOI:-}" "$ban" && exit 1 ;;
    is-active) co "${GIA_THO_CHET:-}" "$chay" && exit 3 ;;
    show) doc "$GIA/so_lan"; lan=${REPLY:-0}
        co "${GIA_CHET_SONG:-}" "$chay" && echo $((lan += 1)) > "$GIA/so_lan"
        echo "$lan" ;;
esac
exit 0
""",
    # curl: chỉ bản đang chạy (và không nằm trong GIA_API_CHET; GIA_CHET_SAU_LUI: chỉ chết từ khi đã lùi — có hong/) mới trả lời
    'curl': DAU + r"""doc "$GIA/dang_chay"; chay=$REPLY
[ -n "$chay" ] || exit 7
co "${GIA_API_CHET:-}" "$chay" && exit 7
[ -d "$GIA/../opt/hong" ] && co "${GIA_CHET_SAU_LUI:-}" "$chay" && exit 7
case "$*" in
    *suc-khoe*) doc "$GIA/csdl"; echo "{\"ok\":true,\"ban_csdl\":\"$REPLY\"}" ;;
    *lam-viec*) co "${GIA_WEB_HONG:-}" "$chay" && exit 22
        echo '<!doctype html><html lang="vi"></html>' ;;
esac
exit 0
""",
}


def _ghi(tep, noi_dung):
    tep.parent.mkdir(parents=True, exist_ok=True)
    tep.write_text(noi_dung, encoding='utf-8', newline='\n')
    os.chmod(tep, 0o755)


def _ban(d, ban, dau, thu_vien='a==1\n', don_vi=DON_VI, ghi_ban=True):
    """Một bản mã giả: file thư viện, đơn vị systemd (dòng đầu ghi mã bản), hai script con, head Alembic ở trung_tam/dau.txt."""
    tk = d / 'trung_tam' / 'trien_khai'
    for t in ('scripts', 'ui'):
        (d / t).mkdir(parents=True)
    _ghi(d / 'requirements.txt', 'a\n')
    _ghi(d / 'trung_tam' / 'requirements.txt', 'a\n')
    _ghi(d / 'constraints.txt', thu_vien)
    _ghi(d / 'trung_tam' / 'dau.txt', ''.join(f'{x} (head)\n' for x in dau.split()))
    for t in don_vi:
        _ghi(tk / t, f'# {ban}\n')
    for t in ('cai_trinh_duyet.sh', 'cai_van_hanh.sh'):
        _ghi(tk / t, f'echo "{t}" >> "$GIA/nhat_ky.txt"\n[ "${{GIA_SCRIPT_LOI:-}}" != "{t}" ]\n')
    if ghi_ban:
        _ghi(d / 'BAN', ban + '\n')


class May:
    """Máy chủ giả: opt/ (= /opt/banin), etc/, systemd/ (= /etc/systemd/system), bin/ (lệnh giả), gia/ (trạng thái + nhật ký)."""

    def __init__(self, goc, co_cu=True, dau_moi='aaa111', rust_cu='', gui_rust=False, vo_rust=False, thu_vien_moi='a==1\n', don_vi_moi=DON_VI):
        self.goc, self.opt, self.gia = goc, goc / 'opt', goc / 'gia'
        for t in ('gia', 'systemd', 'etc'):
            (goc / t).mkdir()
        _ghi(goc / 'etc' / 'trung_tam.env', 'TRUNG_TAM_WEB_GOC=https://banin.id.vn\n')
        for ten, ma in LENH.items():
            _ghi(goc / 'bin' / ten, ma)
        _ghi(self.opt / 'venv' / 'bin' / 'python', LENH_PY)
        _ban(self.opt / 'moi', MOI, dau_moi, thu_vien_moi, don_vi_moi, ghi_ban=False)
        if gui_rust:
            (self.opt / 'moi' / 'rust').mkdir()
        if co_cu:
            _ban(self.opt / 'app', CU, 'aaa111')
            _ghi(self.gia / 'dang_chay', CU + '\n')
            _ghi(self.gia / 'csdl', 'aaa111\n')
        if rust_cu:
            _ghi(self.gia / 'rust_hien_tai', rust_cu + '\n')
        if vo_rust:                              # bản Rust của lệnh vận hành đã bật: cap_nhat.sh gọi qua vỏ banin-van-hanh
            _ghi(self.opt / 'van_hanh' / 'banin-van-hanh-rust', '#!/bin/bash\nexit 99\n')
            _ghi(goc / 'bin' / 'banin-van-hanh', LENH_PY)
        s = (TK / 'cap_nhat.sh').read_text(encoding='utf-8')
        p = goc.as_posix()
        for cu, moi, lan in (('GOC=/opt/banin\n', f'GOC="{p}/opt"\n', 1), ('. /etc/banin/trung_tam.env\n', f'. "{p}/etc/trung_tam.env"\n', 2),
                             (' /etc/systemd/system/\n', f' "{p}/systemd/"\n', 1), ('HAN_GIAY=40\n', 'HAN_GIAY=2\n', 1)):
            assert s.count(cu) == lan, cu
            s = s.replace(cu, moi)
        _ghi(goc / 'cap_nhat.sh', s)

    def chay(self, *tham_so, ban=MOI, **gia):
        env = {**os.environ, **gia, 'GIA': self.gia.as_posix(), 'PATH': f'{self.goc / "bin"}{os.pathsep}{os.environ["PATH"]}'}
        r = subprocess.run([_bash(), (self.goc / 'cap_nhat.sh').as_posix(), ban, *tham_so], capture_output=True, text=True,
                           encoding='utf-8', env=env, timeout=300)
        r.dong = [d for d in r.stdout.splitlines() if d.startswith('cap_nhat:')]
        return r

    def nhat_ky(self):
        """Các lời gọi lệnh giả theo thứ tự, đường dẫn máy giả rút về /opt/…"""
        return (self.gia / 'nhat_ky.txt').read_text(encoding='utf-8').replace(self.goc.as_posix(), '').splitlines()

    def ban(self, ten):
        """Mã bản ở opt/<ten>/BAN, None khi không có thư mục đó."""
        f = self.opt / ten / 'BAN'
        return f.read_text(encoding='utf-8').strip() if f.is_file() else None

    def trang_thai(self):
        """(bản ở app, cu, hong; bản đang chạy; bản của đơn vị systemd đã cài)"""
        dv = self.goc / 'systemd' / 'banin-api.service'
        chay = self.gia / 'dang_chay'
        return (self.ban('app'), self.ban('cu'), self.ban('hong'), (chay.read_text(encoding='utf-8').strip() if chay.is_file() else '') or None,
                dv.read_text(encoding='utf-8').split()[1] if dv.is_file() else None)


PIP_MOI = ('python -m pip install -q --disable-pip-version-check -r /opt/moi/requirements.txt -r /opt/moi/trung_tam/requirements.txt '
           '-c /opt/moi/constraints.txt')
PIP_CU = PIP_MOI.replace('/opt/moi/', '/opt/app/')
ALEMBIC = 'python -m alembic -c trung_tam/alembic.ini '
RUNUSER = 'runuser -u banin -- /opt/venv/bin/' + ALEMBIC
SUC_KHOE = 'curl -fsS -m 2 http://127.0.0.1:8600/api/v1/suc-khoe'
KHOI = [SUC_KHOE, 'curl -fsS -m 5 -H Host: banin.id.vn -H X-Forwarded-Proto: https http://127.0.0.1:8600/lam-viec/',
        'systemctl is-active --quiet banin-tho']
DEM = 'systemctl show -p NRestarts --value banin-api banin-tho'
DUNG, CHAY = 'systemctl stop banin-api banin-tho', 'systemctl restart banin-api banin-tho'
CHUAN_BI = 'python -X utf8 /opt/app/trung_tam/trien_khai/van_hanh.py rust chuan-bi'
LUI_RUST = 'python -X utf8 /opt/app/trung_tam/trien_khai/van_hanh.py rust lui --bat-chap-viec'
TRUOC_DUNG = [PIP_MOI, 'python -m compileall -q /opt/moi/trung_tam /opt/moi/scripts /opt/moi/ui', 'cai_trinh_duyet.sh',
              'readlink /opt/rust/hien_tai', 'readlink /opt/rust/hien_tai', RUNUSER + 'heads', ALEMBIC + 'heads', SUC_KHOE]
LEN = [DUNG, RUNUSER + 'upgrade head', ALEMBIC + 'upgrade head', CHUAN_BI, 'systemctl daemon-reload', 'systemctl enable -q banin-api banin-tho',
       CHAY, DEM, 'systemctl try-restart banin-cua']


@pytest.mark.parametrize('dau_moi', ['aaa111', 'bbb222'])
def test_len_binh_thuong_chuoi_loi_goi_va_kiem_khoi(tmp_path, dau_moi):
    """Bản tốt: chuỗi lời gọi như trước (cài thư viện → … → dừng → đổi thư mục → alembic → rust chuan-bi → chạy lại), thêm đọc head trước
    khi dừng, kiểm khói hai lần cách nhau 6 giây, rồi mới cai_van_hanh.sh. Bản cũ ở cu/, không có hong/."""
    may = May(tmp_path, dau_moi=dau_moi)
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.nhat_ky() == [*TRUOC_DUNG, *LEN, *KHOI, 'sleep 6', *KHOI, DEM, 'cai_van_hanh.sh']
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI)
    assert r.dong[-1] == f'cap_nhat: bản {MOI} đang chạy — {{"ok":true,"ban_csdl":"{dau_moi}"}}'
    assert (f'cap_nhat: lượt này nâng cấu trúc CSDL aaa111 → {dau_moi}' in r.dong) == (dau_moi != 'aaa111')


@pytest.mark.parametrize('gia, ly_do', [
    ({'GIA_API_CHET': MOI}, 'kiểm khói không đạt sau 2 giây: /api/v1/suc-khoe không trả lời'),
    ({'GIA_WEB_HONG': MOI}, 'kiểm khói không đạt sau 2 giây: trang /lam-viec/ của bản web không trả 200 kèm HTML'),
    ({'GIA_THO_CHET': MOI}, 'kiểm khói không đạt sau 2 giây: banin-tho không chạy'),
    ({'GIA_CSDL_GHI': 'zzz999'}, 'kiểm khói không đạt sau 2 giây: cấu trúc CSDL chưa ở bản bbb222 của bản mã'),
    ({'GIA_CHET_SONG': MOI}, 'banin-api / banin-tho chết rồi được systemd chạy lại trong lúc kiểm khói'),
    ({'GIA_RESTART_LOI': MOI}, 'của cap_nhat.sh hỏng: systemctl restart banin-api banin-tho'),      # lệnh thường hỏng sau khi dừng: bẫy ERR
    ({'GIA_CUA_LOI': MOI}, 'của cap_nhat.sh hỏng: systemctl try-restart banin-cua'),
])
def test_ban_moi_khong_len_thi_tu_lui_ve_ban_cu(tmp_path, gia, ly_do):
    """Bản mới không qua kiểm khói (hay systemd không chạy được nó): dừng, bản hỏng sang hong/, bản cũ về app/, đơn vị systemd của bản
    cũ, chạy lại, chờ /suc-khoe của bản cũ — thoát 41. Cấu trúc CSDL đã nâng thì không hạ, chỉ cảnh báo. Không chạy cai_van_hanh.sh."""
    may = May(tmp_path, dau_moi='bbb222')
    r = may.chay(**gia)
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert r.dong[-1] == (f'cap_nhat: ĐÃ TỰ LÙI — bản {CU} đang chạy lại — {{"ok":true,"ban_csdl":"{gia.get("GIA_CSDL_GHI", "bbb222")}"}}. '
                          f'Mã của bản {MOI} giữ ở {tmp_path.as_posix()}/opt/hong; nhật ký: journalctl -u banin-api -u banin-tho -n 100')
    assert [d for d in r.dong if d.startswith(f'cap_nhat: bản {MOI} KHÔNG LÊN — ') and ly_do in d]
    assert ('cap_nhat: CẢNH BÁO — cấu trúc CSDL đã nâng lên bản bbb222 (trước: aaa111) và không hạ lại; bản cũ chạy trên cấu trúc mới'
            in r.dong)
    nk = may.nhat_ky()
    assert nk[-5:] == [DUNG, 'systemctl daemon-reload', CHAY, 'systemctl try-restart banin-cua', SUC_KHOE]
    assert 'cai_van_hanh.sh' not in nk and LUI_RUST not in nk and nk.count(PIP_MOI) == 1 and PIP_CU not in nk
    assert not (may.gia / 'csdl').read_text(encoding='utf-8').startswith('aaa111')          # không hạ cấu trúc


def test_alembic_loi_thi_lui_ngay_khong_chay_ban_moi(tmp_path):
    """alembic upgrade head lỗi: lùi ngay — bản mới không được khởi động lần nào, cấu trúc CSDL giữ như trước (không cảnh báo cấu trúc)."""
    may = May(tmp_path, dau_moi='bbb222')
    r = may.chay(GIA_ALEMBIC_LOI='1')
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    nk = may.nhat_ky()
    assert nk[len(TRUOC_DUNG):] == [DUNG, RUNUSER + 'upgrade head', ALEMBIC + 'upgrade head', DUNG, 'systemctl daemon-reload', CHAY,
                                    'systemctl try-restart banin-cua', SUC_KHOE]
    assert (f'cap_nhat: bản {MOI} KHÔNG LÊN — alembic upgrade head lỗi (cả lượt nâng nằm trong một giao dịch: cấu trúc CSDL giữ như trước)'
            in r.dong)
    assert not [d for d in r.dong if 'đã nâng lên' in d] and '"ban_csdl":"aaa111"' in r.dong[-1]


@pytest.mark.parametrize('gia', [{'GIA_API_CHET': MOI}, {'GIA_ALEMBIC_LOI': '1'}])
def test_chua_co_ban_cu_thi_khong_lui(tmp_path, gia):
    """Lần đưa lên đầu (chưa có app/ nên không có cu/): không có gì để lùi — báo, thoát 42, bản mới nằm nguyên ở app/."""
    may = May(tmp_path, co_cu=False)
    r = may.chay(**gia)
    assert r.returncode == 42, r.stdout + r.stderr
    assert may.trang_thai()[:3] == (MOI, None, None) and may.nhat_ky().count(DUNG) == 1
    assert r.dong[-1] == (f'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — chưa có bản cũ ở {tmp_path.as_posix()}/opt/cu (lần đưa lên đầu); '
                          'xem: journalctl -u banin-api -u banin-tho -n 100')


def test_lan_dau_ban_tot_van_len(tmp_path):
    may = May(tmp_path, co_cu=False)
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, None, None, MOI, MOI) and 'cap_nhat: lượt này nâng cấu trúc CSDL (không rõ) → aaa111' in r.dong


def test_ban_cu_cung_khong_len_thi_bao_to(tmp_path):
    """Đã lùi mà bản cũ cũng không trả lời: dừng ở trạng thái đã lùi (bản cũ ở app/, bản hỏng ở hong/), thoát 42."""
    may = May(tmp_path)
    r = may.chay(GIA_API_CHET=MOI, GIA_CHET_SAU_LUI=CU)
    assert r.returncode == 42, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert r.dong[-1].startswith(f'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — đã đổi về bản {CU} nhưng nó cũng không trả lời /api/v1/suc-khoe sau 2 giây; '
                                 'máy chủ đang KHÔNG phục vụ.')
    assert not [d for d in r.dong if 'đã nâng lên' in d]                # bản mới cùng head aaa111: cấu trúc không đổi


@pytest.mark.parametrize('vo_rust, rust_cu, rust_cai, lui', [
    (False, 'rust-cu', 'rust-moi', True), (True, 'rust-cu', 'rust-moi', True), (False, 'rust-cu', '', False), (True, 'rust-cu', 'rust-cu', False),
    (False, '', 'rust-moi', False)])
def test_lui_ca_bo_rust_vua_doi_bang_rust_lui(tmp_path, vo_rust, rust_cu, rust_cai, lui):
    """Bộ Rust gửi kèm: `rust cai` trước khi dừng như cũ (qua vỏ banin-van-hanh khi bản Rust của lệnh vận hành đã bật, không thì
    van_hanh.py của bản mới). Bản mới không lên: lượt này vừa đổi hien_tai thì `rust lui` (lệnh sẵn có, của bản cũ) trước khi chạy lại;
    bộ Rust không đổi (rust cai hỏng / cùng bản) thì không gọi; cài lần đầu (chưa có bộ trước) thì giữ và cảnh báo."""
    may = May(tmp_path, rust_cu=rust_cu, gui_rust=True, vo_rust=vo_rust)
    r = may.chay(GIA_API_CHET=MOI, GIA_RUST_CAI=rust_cai)
    assert r.returncode == 41, r.stdout + r.stderr
    nk = may.nhat_ky()
    dau = 'banin-van-hanh ' if vo_rust else 'python -X utf8 /opt/moi/trung_tam/trien_khai/van_hanh.py '
    cai, lui_rust = dau + 'rust cai /opt/moi/rust --ma /opt/moi', dau.replace('/opt/moi/', '/opt/app/') + 'rust lui --bat-chap-viec'
    assert nk.index(cai) < nk.index(DUNG) and nk.count(dau.replace('/opt/moi/', '/opt/app/') + 'rust chuan-bi') == 1
    assert (lui_rust in nk) == lui and not (may.opt / 'hong' / 'rust').exists()
    if lui:
        assert nk[-5:] == [DUNG, 'systemctl daemon-reload', lui_rust, CHAY, 'systemctl try-restart banin-cua', SUC_KHOE][1:]
        assert (may.gia / 'rust_hien_tai').read_text(encoding='utf-8').strip() == 'rust-cu'
    assert (f'cap_nhat: CẢNH BÁO — bộ Rust {rust_cai} cài lần đầu ở lượt này vẫn giữ (chưa có bộ trước để lùi)' in r.dong) == (not rust_cu)


def test_len_binh_thuong_co_bo_rust_gui_kem(tmp_path):
    may = May(tmp_path, rust_cu='rust-cu', gui_rust=True)
    r = may.chay('ab12', GIA_RUST_CAI='rust-moi')
    assert r.returncode == 0, r.stdout + r.stderr
    nk = may.nhat_ky()
    cai = 'python -X utf8 /opt/moi/trung_tam/trien_khai/van_hanh.py rust cai /opt/moi/rust --ma /opt/moi --sha256 ab12'
    assert nk.index(cai) < nk.index(DUNG) < nk.index(CHUAN_BI) < nk.index(CHAY) and LUI_RUST not in nk and nk[-1] == 'cai_van_hanh.sh'


def test_lui_cai_lai_thu_vien_khi_ban_moi_doi_file_thu_vien(tmp_path):
    """Bản mới đổi constraints.txt: venv dùng chung đã lên thư viện mới trước khi dừng → lùi thì cài lại theo file của bản cũ."""
    may = May(tmp_path, thu_vien_moi='a==2\n')
    r = may.chay(GIA_THO_CHET=MOI)
    assert r.returncode == 41, r.stdout + r.stderr
    nk = may.nhat_ky()
    assert nk.count(PIP_MOI) == 1 and nk.count(PIP_CU) == 1 and nk.index(DUNG) < nk.index(PIP_CU) < len(nk) - 1 - nk[::-1].index(CHAY)


def test_thieu_don_vi_systemd_cua_ban_moi_thi_lui(tmp_path):
    may = May(tmp_path, don_vi_moi=DON_VI[:2])
    r = may.chay()
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert f'cap_nhat: bản {MOI} KHÔNG LÊN — không chép được đơn vị systemd của bản mới' in r.dong and CHUAN_BI not in may.nhat_ky()


@pytest.mark.parametrize('kw, gia, cau', [
    ({'dau_moi': 'bbb222 ccc333'}, {}, 'cap_nhat: bản mới phải có đúng một head Alembic (đang có: bbb222 ccc333) — chưa dừng dịch vụ, '
                                       'bản đang chạy giữ nguyên'),
    ({'dau_moi': ''}, {}, 'cap_nhat: bản mới phải có đúng một head Alembic (đang có: không có) — chưa dừng dịch vụ, bản đang chạy giữ nguyên'),
    ({}, {'GIA_PIP_LOI': '1'}, 'trước khi dừng dịch vụ — bản đang chạy giữ nguyên, chưa đổi bản'),
])
def test_hong_truoc_khi_dung_thi_ban_dang_chay_giu_nguyen(tmp_path, kw, gia, cau):
    """Cài thư viện hỏng, bản mới có hai head / không đọc được head: dừng trước khi đụng dịch vụ — không stop, không đổi thư mục."""
    may = May(tmp_path, **kw)
    r = may.chay(**gia)
    assert r.returncode == 1, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, None, CU, None) and not [d for d in may.nhat_ky() if d.startswith('systemctl')]
    assert cau in r.dong[-1].replace('\n', ' ') and r.dong[-1].startswith('cap_nhat: ')


def test_cai_van_hanh_hong_sau_khi_ban_moi_da_chay(tmp_path):
    """cai_van_hanh.sh chỉ chạy sau khi kiểm khói đạt; nó hỏng thì bản mới vẫn chạy, không lùi — thoát 1 kèm câu chỉ cách làm lại."""
    may = May(tmp_path)
    r = may.chay(GIA_SCRIPT_LOI='cai_van_hanh.sh')
    assert r.returncode == 1, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI)
    assert r.dong[-1].startswith(f'cap_nhat: CẢNH BÁO — bản {MOI} đang chạy nhưng cai_van_hanh.sh hỏng') and '--chi-van-hanh' in r.dong[-1]


def test_ban_hong_lan_truoc_bi_don_o_lan_dua_len_sau(tmp_path):
    may = May(tmp_path)
    _ban(may.opt / 'hong', 'hong000', 'aaa111')
    assert may.chay().returncode == 0 and may.trang_thai() == (MOI, CU, None, MOI, MOI)


def test_alembic_heads_that_in_mot_dong_khong_can_csdl():
    """cap_nhat.sh đọc head của bản mới bằng `alembic heads` TRƯỚC khi dừng dịch vụ, lấy chữ đầu mỗi dòng: lệnh thật phải in đúng một
    dòng `<head> (head)` ra stdout và không cần chuỗi kết nối CSDL (lúc đó script chưa nạp trung_tam.env)."""
    import sys

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    env = {k: v for k, v in os.environ.items() if not k.startswith('TRUNG_TAM_')}
    r = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'alembic', '-c', 'trung_tam/alembic.ini', 'heads'], cwd=GOC, env=env,
                       capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == [ScriptDirectory.from_config(Config(str(GOC / 'trung_tam' / 'alembic.ini'))).get_current_head(), '(head)']
    assert "-m alembic -c trung_tam/alembic.ini heads) | awk 'NF {" in (TK / 'cap_nhat.sh').read_text(encoding='utf-8')


@pytest.mark.parametrize('gia, ma, cau', [
    ({}, 0, f'cap_nhat: kiểm khói ĐẠT trên bản {CU} đang chạy — {{"ok":true,"ban_csdl":"aaa111"}}; số lần systemd tự chạy lại: 0'),
    ({'GIA_WEB_HONG': CU}, 1, f'cap_nhat: kiểm khói KHÔNG ĐẠT trên bản {CU} đang chạy: trang /lam-viec/ của bản web không trả 200 kèm HTML'),
])
def test_che_do_kiem_khoi_chi_kiem_ban_dang_chay_khong_doi_gi(tmp_path, gia, ma, cau):
    """`cap_nhat.sh kiem-khoi`: bốn phép kiểm khói trên bản đang chạy ở app/ (head đọc từ chính bản đó) — không cài, không dừng, không đổi
    thư mục. Để thử trên máy chủ thật trước lượt đưa lên đầu có tự lùi."""
    may = May(tmp_path)
    r = may.chay(ban='kiem-khoi', **gia)
    assert r.returncode == ma and r.dong == [cau], r.stdout + r.stderr
    nk = may.nhat_ky()
    assert nk[:4] == [RUNUSER + 'heads', ALEMBIC + 'heads', *KHOI[:2]] and not [d for d in nk if d.split()[0] in ('python', 'systemctl') and
                                                                                   d not in (ALEMBIC + 'heads', KHOI[2], DEM)]
    assert may.trang_thai() == (CU, None, None, CU, None) and may.ban('moi') is None and (may.opt / 'moi').is_dir()


# ------------------------------------------------------------------------------------------------ kiểm khói với máy chủ HTTP thật
def _ham(ten):
    """Thân hàm bash `ten() { … }` của cap_nhat.sh."""
    cn = (TK / 'cap_nhat.sh').read_text(encoding='utf-8').splitlines()
    a = cn.index(f'{ten}() {{')
    return '\n'.join(cn[a:next(n for n, d in enumerate(cn) if d == '}' and n > a) + 1])


@pytest.mark.parametrize('goc_bash, dat', [('https://banin.id.vn/', True), ('', False)])
def test_kiem_khoi_goi_trang_web_nhu_caddy(tmp_path, goc_bash, dat):
    """kiem_khoi của cap_nhat.sh chạy bằng curl thật vào uvicorn thật có tuyến /lam-viec/ thật (trung_tam/routers/web.py) và
    TRUNG_TAM_WEB_GOC đã đặt: phải gửi tên miền + https như Caddy thì mới nhận 200 kèm HTML; gọi trần nhận 307 → không đạt (để chắc
    ca này thật sự kiểm hai header đó — bỏ chúng thì mọi lần đưa bản lên máy chủ thật sẽ bị lùi nhầm)."""
    if not shutil.which('curl'):
        pytest.skip('không có curl')
    import uvicorn
    from fastapi import FastAPI

    from trung_tam.routers import web

    _ghi(tmp_path / 'dist' / 'index.html', '<!doctype html>\n<html lang="vi"><head><base href="/"></head><body></body></html>\n')
    app = FastAPI()
    app.state.cau_hinh = SimpleNamespace(web_dist=str(tmp_path / 'dist'), web_dist_cu='', web_goc='https://banin.id.vn', google_web_client_id='')
    app.include_router(web.router)
    app.get('/api/v1/suc-khoe')(lambda: {'ok': True, 'ban_csdl': 'abc123'})
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        cong = s.getsockname()[1]
    may_chu = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=cong, log_level='warning'))
    luong = threading.Thread(target=may_chu.run, daemon=True)
    luong.start()
    try:
        het = time.monotonic() + 20
        while not may_chu.started and time.monotonic() < het:
            time.sleep(0.05)
        assert may_chu.started
        _ghi(tmp_path / 'bin' / 'systemctl', '#!/usr/bin/env bash\nexit 0\n')
        ma = (f'set -euo pipefail\nAPI=http://127.0.0.1:{cong}\nTRUNG_TAM_WEB_GOC="{goc_bash}"\nLY_DO=\nSUC_KHOE=\n'
              f'{_ham("suc_khoe")}\n{_ham("kiem_khoi")}\n'
              'if kiem_khoi abc123; then echo "DAT $SUC_KHOE"; else echo "HONG $LY_DO"; fi\n'
              'if kiem_khoi khac999; then echo DAT; else echo "HONG $LY_DO"; fi\n')
        r = subprocess.run([_bash(), '-c', ma], capture_output=True, text=True, encoding='utf-8', timeout=60,
                           env={**os.environ, 'PATH': f'{tmp_path / "bin"}{os.pathsep}{os.environ["PATH"]}'})
    finally:
        may_chu.should_exit = True
        luong.join(10)
    assert r.returncode == 0, r.stderr
    ra = r.stdout.splitlines()
    assert ra[0] == ('DAT {"ok":true,"ban_csdl":"abc123"}' if dat else 'HONG trang /lam-viec/ của bản web không trả 200 kèm HTML')
    assert ra[1].startswith('HONG cấu trúc CSDL chưa ở bản khac999 của bản mã')


# ------------------------------------------------------------------------------------------------ migration chỉ thêm (mục 6)
# Các bản có trước quy tắc 28/11/2026 — không rà lại quá khứ. Bản mới KHÔNG thêm vào đây.
MOC_MIGRATION = frozenset("""45cae9d17be0 00885c44580a 0493de8608f3 15b7b6145be3 3ae75fd504f7 3cf40db869bc 8274b38cf1e7 84ba1749f8e4 86bb5cfd30a0
9451d3cf27bf a3c1e4b2d9f0 e0b1a81bece5 f7e8a85c4236 423f68349ca1 5c0d7e2a91b4 5c1e9b7a3d20 6b2d0e7c51aa 7d3a9c5e1f42 8e3f1c6d2b47 9a4c2e7b1d53
b6f1d3a8c920 c4e8a1f5d073 c7a2e4f9d1b3 d2b7f4a9c6e1 e7a1c5d9b3f2 a3d8f6c2b9e4 b6e2d9a4c7f1 c4f8a1e6d2b7 d7b3e9f2a5c8 e9c4a7d1f5b3""".split())
LENH_BO = ('drop_column', 'drop_table', 'rename_table')
DAU_CHO_PHEP = '# cho-phep-bo:'


def bo_trong_upgrade(ma_nguon):
    """Các dòng trong upgrade() của một file migration bỏ / đổi tên bảng hay cột mà không có chú thích `# cho-phep-bo: <lý do>` cùng dòng.
    Bắt lời gọi op.drop_column / drop_table / rename_table (cả trong batch_alter_table) và alter_column(…, new_column_name=…)."""
    dong = ma_nguon.splitlines()
    sai = []
    for ham in ast.parse(ma_nguon).body:
        if not (isinstance(ham, ast.FunctionDef) and ham.name == 'upgrade'):
            continue
        for nut in ast.walk(ham):
            if not (isinstance(nut, ast.Call) and isinstance(nut.func, ast.Attribute)):
                continue
            ten = nut.func.attr
            if ten in LENH_BO or (ten == 'alter_column' and any(k.arg == 'new_column_name' for k in nut.keywords)):
                cho_phep = [d.split(DAU_CHO_PHEP, 1)[1].strip() for d in dong[nut.lineno - 1:nut.end_lineno] if DAU_CHO_PHEP in d]
                if not any(cho_phep):
                    sai.append((nut.lineno, ten))
    return [f'dòng {n}: {ten}' for n, ten in sorted(sai)]


def test_migration_moi_chi_them():
    """Tự lùi mã không hạ cấu trúc CSDL — bản cũ phải chạy được trên cấu trúc mới. Migration mới hơn mốc 28/11/2026 không bỏ / đổi tên
    bảng, cột trong upgrade(); thật sự cần (lần đưa lên thứ hai của việc bỏ cột, mục 6) thì ghi `# cho-phep-bo: <lý do>` cùng dòng."""
    thu_muc = GOC / 'trung_tam' / 'migrations' / 'versions'
    co, sai = set(), []
    for f in sorted(thu_muc.glob('*.py')):
        ma = f.read_text(encoding='utf-8')
        ban = re.search(r'''^revision(?:: str)? = ['"]([^'"]+)['"]''', ma, re.M).group(1)
        co.add(ban)
        if ban not in MOC_MIGRATION:
            sai += [f'{f.name} {s}' for s in bo_trong_upgrade(ma)]
    assert MOC_MIGRATION <= co, 'bảng mốc ghi bản không còn trong versions/'
    assert not sai, ('migration chỉ được thêm (docs/may-chu-trung-tam.md mục 6) — tách hai lần đưa lên, lần bỏ ghi '
                     f'"{DAU_CHO_PHEP} <lý do>" cùng dòng: ' + '; '.join(sai))


def test_ra_migration_bat_dung_lenh_bo():
    ma = ("revision = 'x'\n"
          "def upgrade():\n"
          "    op.add_column('a', sa.Column('b', sa.Text(), nullable=True))\n"
          "    op.drop_column('a', 'c')\n"
          "    op.drop_table('d')  # cho-phep-bo: lần hai, mã bỏ đọc bảng d từ bản 1a2b3c\n"
          "    op.drop_column('a', 'e')  # cho-phep-bo:\n"
          "    with op.batch_alter_table('a') as b:\n"
          "        b.alter_column('f',\n"
          "                       new_column_name='g')\n"
          "        b.alter_column('h', nullable=True)\n"
          "    op.rename_table('i', 'k')\n"
          "def downgrade():\n"
          "    op.drop_column('a', 'b')\n")
    assert bo_trong_upgrade(ma) == ['dòng 4: drop_column', 'dòng 6: drop_column', 'dòng 8: alter_column', 'dòng 11: rename_table']
