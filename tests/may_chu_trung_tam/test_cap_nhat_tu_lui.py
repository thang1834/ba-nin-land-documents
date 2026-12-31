"""cap_nhat.sh: kiểm khói và tự lùi khi bản mới không lên (trung_tam/trien_khai/cap_nhat.sh, docs/may-chu-trung-tam.md mục 9).
Không chạm máy thật: cả script chạy bằng bash của máy (Git Bash trên Windows) trên một cây thư mục máy chủ giả dưới tmp_path, với
systemctl / curl / runuser / readlink / sleep / python của venv / banin-van-hanh / banin-csdl giả — mỗi lệnh ghi một dòng vào nhat_ky.txt
và giữ "trạng thái máy" trong thư mục gia/ (bản nào đang chạy, CSDL ở bản cấu trúc nào, bộ Rust nào). Kịch bản hỏng bật bằng biến GIA_*.
Số cấu trúc CSDL là sqlx-NNNN: cap_nhat.sh đếm file migration trong rust/crates/csdl/migrations của bản mã (hàm doc_dau, không cần
CSDL), rồi chạy `runuser -u banin -- banin-csdl len` để nâng; kiểm khói so ban_csdl với số đó.
Thêm: quy tắc migration chỉ thêm (mục 6) — tự lùi mã dựa vào nó."""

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

CU, MOI, DO = 'cu11111', 'moi2222', 'do33333'
DON_VI = ('banin-api.service', 'banin-tho.service', 'banin-cua.service')
DAU_KIEM = 'DA_KIEM_KHOI'
KHOA_LUOT = 'flock -n 9'
# Lệnh giả viết không gọi tiến trình con (đọc file bằng read, không cat / basename): mỗi tiến trình trên Git Bash của Windows tốn ~0,1 giây
DAU = r"""#!/bin/bash
co() { case " $1 " in *" $2 "*) return 0 ;; esac; return 1; }
doc() { REPLY=; [ -f "$1" ] && read -r REPLY < "$1"; }
dem() { doc "$GIA/$1"; REPLY=$((${REPLY:-0} + 1)); echo "$REPLY" > "$GIA/$1"; }
echo "${0##*/} $*" >> "$GIA/nhat_ky.txt"
"""
# python của venv và banin-van-hanh: pip / compileall / van_hanh.py rust … (thư mục đang đứng = bản mã: BAN, trung_tam/…)
# GIA_DEM_LOI=1: lần cài thư viện đầu dựng lại thư mục migration của bản mới (xem test_dem_chua_duoc_thi_cai_thu_vien_roi_dem_lai)
LENH_PY = DAU + r"""case " $* " in
    *' -m pip '*) [ "${GIA_PIP_LOI:-}" != 1 ] || exit 1
        if [ "${GIA_DEM_LOI:-}" = 1 ] && [ ! -d "$GIA/../opt/moi/rust/crates/csdl/migrations" ]; then
            mkdir -p "$GIA/../opt/moi/rust/crates/csdl/migrations"
            for n in 1 2 3 4 5 6 7; do printf -- '-- migration gia\n' > "$GIA/../opt/moi/rust/crates/csdl/migrations/000${n}_gia.sql"; done
        fi ;;
    *' rust cai '*) [ -z "${GIA_RUST_CAI:-}" ] || echo "$GIA_RUST_CAI" > "$GIA/rust_hien_tai" ;;
    *' rust lui '*) echo rust-cu > "$GIA/rust_hien_tai" ;;
esac
exit 0
"""
LENH = {
    'runuser': DAU + 'shift 3\nexec "$@"\n',
    'readlink': DAU + 'doc "$GIA/rust_hien_tai"\n[ -n "$REPLY" ] && echo "$REPLY"\n',
    'sleep': DAU,
    # flock: Git Bash không có lệnh thật. GIA_FLOCK_MA=1: khóa đang do lượt khác giữ; mã khác: flock hỏng
    'flock': DAU + 'exit "${GIA_FLOCK_MA:-0}"\n',
    # banin-csdl len: nâng CSDL lên số migration trong rust/crates/csdl/migrations của bản ở app/ (đã đổi thư mục lúc này).
    # GIA_LEN_LOI=1: lỗi ở migration cuối — các migration đã chạy trước nó GIỮ NGUYÊN (mỗi migration một giao dịch riêng),
    # ghi GIA_LEN_GHI (nếu có) rồi thoát 1. GIA_CSDL_GHI: ép số ghi vào gia/csdl (mô phỏng nhị phân cũ / lệch với bản mã).
    'banin-csdl': DAU + r"""[ "$1" = len ] || exit 2
so=0
for f in "$GIA/../opt/app/rust/crates/csdl/migrations"/*.sql; do [ -e "$f" ] && so=$((so + 1)); done
if [ "${GIA_LEN_LOI:-}" = 1 ]; then
    [ -n "${GIA_LEN_GHI:-}" ] && echo "${GIA_LEN_GHI}" > "$GIA/csdl"
    exit 1
fi
if [ -n "${GIA_CSDL_GHI:-}" ]; then echo "$GIA_CSDL_GHI" > "$GIA/csdl"; else printf 'sqlx-%04d\n' "$so" > "$GIA/csdl"; fi
""",
    # systemctl: restart = bản ở app/ thành bản đang chạy; is-active / show (NRestarts) theo bản đang chạy. …_SAU_LUI: chỉ từ khi đã lùi
    # (có hong/)
    'systemctl': DAU + r"""doc "$GIA/../opt/app/BAN"; ban=$REPLY
doc "$GIA/dang_chay"; chay=$REPLY
case "$1" in
    stop) : > "$GIA/dang_chay" ;;
    restart | start) co "${GIA_RESTART_LOI:-}" "$ban" && exit 1
        # GIA_GIET_CHA=TERM | INT: có người giết / Ctrl+C script đúng lúc bản mới vừa được chạy
        [ -z "${GIA_GIET_CHA:-}" ] || [ "$1" != restart ] || kill -s "$GIA_GIET_CHA" "$PPID"
        echo "$ban" > "$GIA/dang_chay" ;;
    try-restart) co "${GIA_CUA_LOI:-}" "$ban" && exit 1 ;;
    is-active) co "${GIA_THO_CHET:-}" "$chay" && exit 3
        [ -d "$GIA/../opt/hong" ] && co "${GIA_THO_CHET_SAU_LUI:-}" "$chay" && exit 3 ;;
    show) doc "$GIA/so_lan"; lan=${REPLY:-0}
        co "${GIA_CHET_SONG:-}" "$chay" && echo $((lan += 1)) > "$GIA/so_lan"
        echo "$lan" ;;
esac
exit 0
""",
    # curl: chỉ bản đang chạy (và không nằm trong GIA_API_CHET; GIA_CHET_SAU_LUI: chỉ chết từ khi đã lùi — có hong/) mới trả lời.
    # GIA_CHAM_LAN=N: lần hỏi /suc-khoe thứ N quá hạn (máy bận); GIA_CHET_TU_LAN="N": bản GIA_CHET_TU_BAN thôi trả lời từ lần thứ N
    'curl': DAU + r"""doc "$GIA/dang_chay"; chay=$REPLY
[ -n "$chay" ] || exit 7
co "${GIA_API_CHET:-}" "$chay" && exit 7
[ -d "$GIA/../opt/hong" ] && co "${GIA_CHET_SAU_LUI:-}" "$chay" && exit 7
case "$*" in
    *suc-khoe*) dem so_suc_khoe
        [ "$REPLY" != "${GIA_CHAM_LAN:-}" ] || exit 28
        [ "$REPLY" -ge "${GIA_CHET_TU_LAN:-999999}" ] && co "${GIA_CHET_TU_BAN:-}" "$chay" && exit 7
        doc "$GIA/csdl"; echo "{\"ok\":true,\"ban_csdl\":\"$REPLY\"}" ;;
    *lam-viec*) co "${GIA_WEB_HONG:-}" "$chay" && exit 22
        echo '<!doctype html><html lang="vi"></html>' ;;
esac
exit 0
""",
}
# Chỉ cài vào bin/ ở ca cần: python3 (lần cài đầu, chưa có venv) và mv hỏng theo GIA_MV_LOI="<tên nguồn>:<tên đích>"
LENH_PYTHON3 = DAU + 'mkdir -p "$3/bin"\ncp "$GIA/python_gia" "$3/bin/python"\n'
LENH_MV = DAU + r"""[ "${1##*/}:${2##*/}" != "${GIA_MV_LOI:-}" ] || exit 1
PATH=${PATH#*:}
exec mv "$@"
"""
# Tên file migration sqlx thật 0001–0007 của repo (0008_moi.sql / 0009_moi.sql thêm khi cần số lớn hơn)
TEN_MIGRATION = ('0001_goc.sql', '0002_khoa_tho_theo_viec.sql', '0003_tn_lich_su_bo_cot_nhieu.sql', '0004_han_luu_nhat_ky.sql',
                 '0005_an_danh_ho_so.sql', '0006_vbdlis_cau_hinh_dia_ban.sql', '0007_so_do_postgresql.sql', '0008_moi.sql',
                 '0009_moi.sql')


def _ghi(tep, noi_dung):
    tep.parent.mkdir(parents=True, exist_ok=True)
    tep.write_text(noi_dung, encoding='utf-8', newline='\n')
    os.chmod(tep, 0o755)


def _ban(d, ban, so_moi=7, thu_vien='a==1\n', don_vi=DON_VI, ghi_ban=True, da_kiem=False, tep_migration=None, co_migration=True,
         gui_rust=False):
    """Một bản mã giả: file thư viện, đơn vị systemd (dòng đầu ghi mã bản), hai script con, thư mục migration sqlx
    rust/crates/csdl/migrations/ (so_moi file đầu của TEN_MIGRATION, hoặc đúng danh sách tep_migration; co_migration=False: không có
    thư mục migration); da_kiem: có tệp dấu đã qua kiểm khói. gui_rust: gửi kèm bộ Rust giả — một file thật dưới rust/
    (banin-phu-phan-loai, ngoài thư mục migration) để `find "$MOI/rust" -type f` của cap_nhat.sh thấy mà chạy `rust cai`;
    mặc định False (đa số lượt đưa lên không kèm bộ Rust)."""
    tk = d / 'trung_tam' / 'trien_khai'
    for t in ('scripts', 'ui'):
        (d / t).mkdir(parents=True)
    _ghi(d / 'requirements.txt', 'a\n')
    _ghi(d / 'requirements-cpu.txt', 'onnxruntime\n')
    _ghi(d / 'trung_tam' / 'requirements.txt', 'a\n')
    _ghi(d / 'constraints.txt', thu_vien)
    if co_migration:
        mig = d / 'rust' / 'crates' / 'csdl' / 'migrations'
        mig.mkdir(parents=True, exist_ok=True)
        for ten in (tep_migration if tep_migration is not None else TEN_MIGRATION[:so_moi]):
            _ghi(mig / ten, f'-- migration gia {ten}\n')
    if gui_rust:
        _ghi(d / 'rust' / 'banin-phu-phan-loai', 'bo Rust gia\n')
    for t in don_vi:
        _ghi(tk / t, f'# {ban}\n')
    for t in ('cai_trinh_duyet.sh', 'cai_van_hanh.sh'):
        _ghi(tk / t, f'echo "{t}" >> "$GIA/nhat_ky.txt"\n[ "${{GIA_SCRIPT_LOI:-}}" != "{t}" ]\n')
    if ghi_ban:
        _ghi(d / 'BAN', ban + '\n')
    if da_kiem:
        _ghi(d / DAU_KIEM, '')


class May:
    """Máy chủ giả: opt/ (= /opt/banin), etc/, systemd/ (= /etc/systemd/system), bin/ (lệnh giả), gia/ (trạng thái + nhật ký),
    cap-nhat.log (= /var/log/banin-cap-nhat.log). Mặc định: bản CU đang chạy ở app/ (sqlx-0007), chưa có tệp dấu (bản đưa lên bằng
    script cũ). Bản mới MOI có so_moi migration (mặc định 7, bằng bản cũ). gui_rust: bản mới gửi kèm bộ Rust giả (xem _ban);
    mặc định False — khớp thực tế: đa số lượt đưa lên không kèm bộ Rust nên `rust cai` không chạy."""

    def __init__(self, goc, co_cu=True, so_moi=7, rust_cu='', vo_rust=False, thu_vien_moi='a==1\n', don_vi_moi=DON_VI,
                 co_venv=True, lenh_them=(), co_banin_csdl=True, moi_tep_migration=None, moi_co_migration=True,
                 app_tep_migration=None, gui_rust=False):
        self.goc, self.opt, self.gia, self.tep_nhat_ky = goc, goc / 'opt', goc / 'gia', goc / 'cap-nhat.log'
        for t in ('gia', 'systemd', 'etc'):
            (goc / t).mkdir()
        _ghi(goc / 'etc' / 'trung_tam.env', 'TRUNG_TAM_WEB_GOC=https://banin.id.vn\n')
        for ten, ma in {**LENH, **dict(lenh_them)}.items():
            if ten == 'banin-csdl' and not co_banin_csdl:
                continue
            _ghi(goc / 'bin' / ten, ma)
        if co_venv:
            _ghi(self.opt / 'venv' / 'bin' / 'python', LENH_PY)
        else:
            _ghi(self.gia / 'python_gia', LENH_PY)
            _ghi(goc / 'bin' / 'python3', LENH_PYTHON3)
        _ban(self.opt / 'moi', MOI, so_moi, thu_vien_moi, don_vi_moi, ghi_ban=False, tep_migration=moi_tep_migration,
             co_migration=moi_co_migration, gui_rust=gui_rust)
        if co_cu:
            _ban(self.opt / 'app', CU, 7, tep_migration=app_tep_migration)
            _ghi(self.gia / 'dang_chay', CU + '\n')
            _ghi(self.gia / 'csdl', 'sqlx-0007\n')
        if rust_cu:
            _ghi(self.gia / 'rust_hien_tai', rust_cu + '\n')
        if vo_rust:                              # bản Rust của lệnh vận hành đã bật: cap_nhat.sh gọi qua vỏ banin-van-hanh
            _ghi(self.opt / 'van_hanh' / 'banin-van-hanh-rust', '#!/bin/bash\nexit 99\n')
            _ghi(goc / 'bin' / 'banin-van-hanh', LENH_PY)
        s = (TK / 'cap_nhat.sh').read_text(encoding='utf-8')
        p = goc.as_posix()
        # lệnh giả của bin/ phải đứng đầu PATH ngay trong script (cùng dòng GOC=, không lệch số dòng): bash.exe của Git chèn mingw64/bin
        # (có curl.exe thật) lên trước khi PATH chưa có nó — máy chạy CI (PATH chỉ có Git/cmd) gọi curl thật, kiểm khói nào cũng hỏng
        # (lượt CI 28/11/2026, 51 ca đỏ). PATH của bash cần /c/… (chữ ổ đĩa có dấu hai chấm cắt hỏng PATH)
        bin_ = (goc / 'bin').as_posix()
        if len(bin_) > 1 and bin_[1] == ':':
            bin_ = f'/{bin_[0].lower()}{bin_[2:]}'
        # hạn chờ rút ngắn (đo bằng đồng hồ thật); lượt kiểm lại 3 giây: đủ cho một lần thử lại dù vừa qua ranh giới giây
        for cu, moi, lan in (('GOC=/opt/banin\n', f'GOC="{p}/opt"; PATH="{bin_}:$PATH"\n', 1), ('. /etc/banin/trung_tam.env\n', f'. "{p}/etc/trung_tam.env"\n', 2),
                             (' /etc/systemd/system/\n', f' "{p}/systemd/"\n', 1), ('HAN_GIAY=40\n', 'HAN_GIAY=1\n', 1),
                             ('KIEM_LAI_GIAY=10\n', 'KIEM_LAI_GIAY=3\n', 1),
                             ('NHAT_KY=/var/log/banin-cap-nhat.log\n', f'NHAT_KY="{p}/cap-nhat.log"\n', 1),
                             ('KHOA=/run/lock/banin-cap-nhat.lock\n', f'KHOA="{p}/cap-nhat.lock"\n', 1)):
            assert s.count(cu) == lan, cu
            s = s.replace(cu, moi)
        _ghi(goc / 'cap_nhat.sh', s)

    def lenh(self, *tham_so, ban=MOI, **gia):
        """(dòng lệnh, biến môi trường) chạy cap_nhat.sh của máy giả"""
        env = {**os.environ, **gia, 'GIA': self.gia.as_posix(), 'PATH': f'{self.goc / "bin"}{os.pathsep}{os.environ["PATH"]}'}
        return [_bash(), (self.goc / 'cap_nhat.sh').as_posix(), ban, *tham_so], env

    def chay(self, *tham_so, ban=MOI, **gia):
        lenh, env = self.lenh(*tham_so, ban=ban, **gia)
        r = subprocess.run(lenh, capture_output=True, text=True, encoding='utf-8', env=env, timeout=300)
        r.dong = [d for d in r.stdout.splitlines() if d.startswith('cap_nhat:')]
        return r

    def nhat_ky(self, bo=('sleep 0.1', KHOA_LUOT)):
        """Các lời gọi lệnh giả theo thứ tự, đường dẫn máy giả rút về /opt/… (bỏ `sleep 0.1` của bước chờ tee lúc thoát và lời gọi
        lấy khóa một lượt ở đầu mọi lượt đưa lên — bo=() để xem cả)"""
        nk = (self.gia / 'nhat_ky.txt')
        if not nk.is_file():
            return []                       # chưa lệnh giả nào chạy (vd. kiem-khoi dừng ở doc_dau) thì chưa có nhật ký
        nk = nk.read_text(encoding='utf-8').replace(self.goc.as_posix(), '').splitlines()
        return [d for d in nk if d not in bo]

    def ban(self, ten):
        """Mã bản ở opt/<ten>/BAN, None khi không có thư mục đó."""
        f = self.opt / ten / 'BAN'
        return f.read_text(encoding='utf-8').strip() if f.is_file() else None

    def da_kiem(self, ten):
        return (self.opt / ten / DAU_KIEM).is_file()

    def trang_thai(self):
        """(bản ở app, cu, hong; bản đang chạy; bản của đơn vị systemd đã cài)"""
        dv = self.goc / 'systemd' / 'banin-api.service'
        chay = self.gia / 'dang_chay'
        return (self.ban('app'), self.ban('cu'), self.ban('hong'), (chay.read_text(encoding='utf-8').strip() if chay.is_file() else '') or None,
                dv.read_text(encoding='utf-8').split()[1] if dv.is_file() else None)


PIP_MOI = ('python -m pip install -q --disable-pip-version-check -r /opt/moi/requirements.txt -r /opt/moi/requirements-cpu.txt '
           '-r /opt/moi/trung_tam/requirements.txt -c /opt/moi/constraints.txt')
PIP_CU = ('python -m pip install -q --disable-pip-version-check --retries 1 --timeout 15 -r /opt/app/requirements.txt '
          '-r /opt/app/requirements-cpu.txt -r /opt/app/trung_tam/requirements.txt -c /opt/app/constraints.txt')
BIEN_DICH = 'python -m compileall -q /opt/moi/trung_tam /opt/moi/scripts /opt/moi/ui'
SUC_KHOE = 'curl -fsS -m 2 http://127.0.0.1:8600/api/v1/suc-khoe'
KHOI = [SUC_KHOE, 'curl -fsS -m 5 -H Host: banin.id.vn -H X-Forwarded-Proto: https http://127.0.0.1:8600/lam-viec/',
        'systemctl is-active --quiet banin-tho']
DEM = 'systemctl show -p NRestarts --value banin-api banin-tho'
KHOI_DU = [DEM, *KHOI, 'sleep 6', *KHOI, DEM]               # kiem_khoi_du khi đạt ngay
DUNG, CHAY, CUA = 'systemctl stop banin-api banin-tho', 'systemctl restart banin-api banin-tho', 'systemctl try-restart banin-cua'
CHUAN_BI = 'python -X utf8 /opt/app/trung_tam/trien_khai/van_hanh.py rust chuan-bi'
LUI_RUST = 'python -X utf8 /opt/app/trung_tam/trien_khai/van_hanh.py rust lui --bat-chap-viec'
RUST_CAI = 'python -X utf8 /opt/moi/trung_tam/trien_khai/van_hanh.py rust cai /opt/moi/rust --ma /opt/moi'
# Đếm migration là hàm bash trong script (doc_dau, cap_nhat.sh dòng 114) nên không để lại dòng nào trong nhật ký; `command -v banin-csdl`
# cũng vậy (lệnh có sẵn của shell). Gói deploy luôn chứa rust/crates/csdl/migrations nên $MOI/rust luôn tồn tại, nhưng thư mục
# migration đã dời ra khỏi $MOI/rust TRƯỚC khi xét `rust cai`, nên `find "$MOI/rust" -type f` chỉ thấy file thật của bộ Rust gửi kèm
# (cap_nhat.sh dòng 343-345): mặc định không gửi kèm thì `rust cai` KHÔNG chạy — TRUOC_DUNG không có RUST_CAI. Chỉ lượt gửi kèm
# (gui_rust=True) mới dùng TRUOC_DUNG_RUST. Hai dòng readlink kề nhau: đọc bộ đang dùng trước, đọc lại sau khi (có thể) cài.
# TRUOC_DUNG: cài thư viện → cai_trinh_duyet.sh → đọc bộ Rust đang dùng → đọc lại → hỏi CSDL cũ — rồi mới dừng dịch vụ
TRUOC_DUNG = [PIP_MOI, BIEN_DICH, 'cai_trinh_duyet.sh', 'readlink /opt/rust/hien_tai', 'readlink /opt/rust/hien_tai', SUC_KHOE]
TRUOC_DUNG_RUST = [PIP_MOI, BIEN_DICH, 'cai_trinh_duyet.sh', 'readlink /opt/rust/hien_tai', RUST_CAI, 'readlink /opt/rust/hien_tai',
                   SUC_KHOE]
LEN_CSDL = 'runuser -u banin -- banin-csdl len'
LEN = [DUNG, LEN_CSDL, 'banin-csdl len', CHUAN_BI, 'systemctl daemon-reload', 'systemctl enable -q banin-api banin-tho',
       CHAY, CUA]
LUI = [DUNG, 'systemctl daemon-reload', CHAY, CUA, *KHOI_DU]  # bước lùi khi bản cũ đạt ngay (không đổi thư viện, bộ Rust)
DA_LUI = (f'cap_nhat: ĐÃ TỰ LÙI — bản {CU} đang chạy lại — {{"ok":true,"ban_csdl":"%s"}}. Mã của bản {MOI} giữ ở %s/opt/hong; '
          'nhật ký: journalctl -u banin-api -u banin-tho -n 100')


@pytest.mark.parametrize('so_moi', [7, 8])
def test_len_binh_thuong_chuoi_loi_goi_va_kiem_khoi(tmp_path, so_moi):
    """Bản tốt: đếm migration trước mọi thay đổi (không để lại dòng gọi lệnh), rồi chuỗi lời gọi như trước (cài thư viện → … → dừng →
    đổi thư mục → banin-csdl len → rust chuan-bi → chạy lại), kiểm khói hai lượt cách nhau 6 giây, rồi mới cai_van_hanh.sh. Bản cũ ở
    cu/, không có hong/; cả hai bản mang tệp dấu đã qua kiểm khói (bản cũ đưa lên bằng script trước: đang trả lời /suc-khoe thì được
    coi là tốt). Thư mục migration dời ra khỏi $MOI/rust trước chỗ xét `rust cai` rồi trả về đủ (không còn .migrations_csdl) — lượt này
    mặc định không gửi kèm bộ Rust nên `rust cai` không chạy (TRUOC_DUNG không có RUST_CAI). Mọi dòng in ra có
    trong tệp nhật ký; nhật ký lượt trước sang .truoc."""
    may = May(tmp_path, so_moi=so_moi)
    _ghi(may.tep_nhat_ky, 'luot truoc\n')
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.nhat_ky() == [*TRUOC_DUNG, *LEN, *KHOI_DU, 'cai_van_hanh.sh']
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.da_kiem('app') and may.da_kiem('cu')
    assert r.dong[-1] == f'cap_nhat: bản {MOI} đang chạy — {{"ok":true,"ban_csdl":"sqlx-000{so_moi}"}}'
    assert (f'cap_nhat: lượt này nâng cấu trúc CSDL sqlx-0007 → sqlx-000{so_moi}' in r.dong) == (so_moi != 7)
    assert may.tep_nhat_ky.read_text(encoding='utf-8') == r.stdout and r.stderr == ''
    assert r.dong[0].endswith(f'đưa bản {MOI} — nhật ký lượt này ở {tmp_path.as_posix()}/cap-nhat.log')
    assert may.tep_nhat_ky.with_name('cap-nhat.log.truoc').read_text(encoding='utf-8') == 'luot truoc\n'
    mig = may.opt / 'app' / 'rust' / 'crates' / 'csdl' / 'migrations'
    assert sorted(p.name for p in mig.glob('*.sql')) == list(TEN_MIGRATION[:so_moi])
    assert not (may.opt / 'app' / '.migrations_csdl').exists()


@pytest.mark.parametrize('gia, ly_do', [
    ({'GIA_API_CHET': MOI}, 'kiểm khói không đạt sau 1 giây: /api/v1/suc-khoe không trả lời'),
    ({'GIA_WEB_HONG': MOI}, 'kiểm khói không đạt sau 1 giây: trang /lam-viec/ của bản web không trả 200 kèm HTML'),
    ({'GIA_THO_CHET': MOI}, 'kiểm khói không đạt sau 1 giây: banin-tho không chạy'),
    ({'GIA_CSDL_GHI': 'sqlx-0006'}, 'kiểm khói không đạt sau 1 giây: cấu trúc CSDL chưa ở bản sqlx-0008 của bản mã'),
    ({'GIA_CHET_SONG': MOI}, 'banin-api / banin-tho chết rồi được systemd chạy lại trong lúc kiểm khói'),
    # trả lời lượt đầu rồi thôi hẳn: lượt kiểm lại thử hết hạn của nó mới lùi
    ({'GIA_CHET_TU_LAN': '3', 'GIA_CHET_TU_BAN': MOI}, 'kiểm khói lần hai (sau 6 giây, thử tới 3 giây) không đạt: /api/v1/suc-khoe không trả lời'),
    ({'GIA_RESTART_LOI': MOI}, 'của cap_nhat.sh hỏng: systemctl restart banin-api banin-tho'),      # lệnh thường hỏng sau khi dừng: bẫy ERR
])
def test_ban_moi_khong_len_thi_tu_lui_ve_ban_cu(tmp_path, gia, ly_do):
    """Bản mới không qua kiểm khói (hay systemd không chạy được nó): dừng, bản hỏng sang hong/, bản cũ về app/, đơn vị systemd của bản
    cũ, chạy lại, bản cũ qua kiểm khói đủ (không so số migration) — thoát 41. Cấu trúc CSDL đã nâng thì không hạ, chỉ cảnh báo. Không chạy
    cai_van_hanh.sh; bản hỏng không được đánh dấu đã qua kiểm khói."""
    may = May(tmp_path, so_moi=8)
    r = may.chay(**gia)
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU) and may.da_kiem('app') and not may.da_kiem('hong')
    assert r.dong[-1] == DA_LUI % (gia.get('GIA_CSDL_GHI', 'sqlx-0008'), tmp_path.as_posix())
    assert [d for d in r.dong if d.startswith(f'cap_nhat: bản {MOI} KHÔNG LÊN — ') and ly_do in d]
    assert ('cap_nhat: CẢNH BÁO — cấu trúc CSDL đã nâng lên bản sqlx-0008 (trước: sqlx-0007) và không hạ lại; bản cũ chạy trên cấu trúc mới'
            in r.dong)
    nk = may.nhat_ky()
    assert nk[-len(LUI):] == LUI
    assert 'cai_van_hanh.sh' not in nk and LUI_RUST not in nk and nk.count(PIP_MOI) == 1 and PIP_CU not in nk
    assert (may.gia / 'csdl').read_text(encoding='utf-8').strip() != 'sqlx-0007'          # không hạ cấu trúc


def test_kiem_lai_cham_mot_lan_khong_lui_nham(tmp_path):
    """Lượt kiểm lại sau 6 giây gặp một lần hỏi quá hạn (máy 2 nhân đang bận): thử lại chứ không lùi nhầm bản tốt."""
    may = May(tmp_path)
    r = may.chay(GIA_CHAM_LAN='3')                       # lần 1: trước khi dừng, lần 2: lượt đầu, lần 3: lượt kiểm lại
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.nhat_ky() == [*TRUOC_DUNG, *LEN, DEM, *KHOI, 'sleep 6', SUC_KHOE, 'sleep 0.5', *KHOI, DEM, 'cai_van_hanh.sh']
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI)


def test_cua_rust_khong_khoi_dong_lai_duoc_chi_canh_bao(tmp_path):
    """`systemctl try-restart banin-cua` bị từ chối: Caddy tự gửi thẳng sang Python — cảnh báo, không lùi."""
    may = May(tmp_path)
    r = may.chay(GIA_CUA_LOI=MOI)
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI)
    assert ('cap_nhat: CẢNH BÁO — banin-cua không khởi động lại được, Caddy tự gửi thẳng sang Python (journalctl -u banin-cua -n 50)'
            in r.dong)


def test_banin_csdl_len_loi_thi_lui_ngay_khong_chay_ban_moi(tmp_path):
    """`banin-csdl len` lỗi ở migration cuối (bản mới có 9 migration, CSDL cũ ở sqlx-0007): lùi ngay — bản mới không được khởi động lần
    nào. Khác cơ chế cũ ở chỗ mỗi migration chạy trong một giao dịch riêng, nên migration 0008 đã chạy TRƯỚC điểm lỗi GIỮ NGUYÊN
    (CSDL ở sqlx-0008, không về sqlx-0007 như trước); câu lùi nói đúng ý này: "các migration đã chạy giữ nguyên; bản cũ chạy trên cấu
    trúc mới". (Lưu ý: dòng cảnh báo riêng "CẢNH BÁO — cấu trúc CSDL đã nâng lên bản …" KHÔNG in ở ca này, vì cap_nhat.sh chỉ gán
    DA_NANG=1 sau khi `len` chạy xong (dòng 406) — xem MANIFEST-TU-LUI; test này không khẳng định có dòng đó.)"""
    may = May(tmp_path, so_moi=9)
    r = may.chay(GIA_LEN_LOI='1', GIA_LEN_GHI='sqlx-0008')
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert may.nhat_ky()[len(TRUOC_DUNG):] == [DUNG, LEN_CSDL, 'banin-csdl len', *LUI]
    assert (f'cap_nhat: bản {MOI} KHÔNG LÊN — banin-csdl len lỗi (các migration đã chạy giữ nguyên; bản cũ chạy trên cấu trúc mới)'
            in r.dong)
    assert (may.gia / 'csdl').read_text(encoding='utf-8').strip() == 'sqlx-0008'      # migration trước điểm lỗi giữ nguyên
    assert r.dong[-1] == DA_LUI % ('sqlx-0008', tmp_path.as_posix())


def test_thieu_banin_csdl_thi_dung_truoc_khi_dung_dich_vu(tmp_path):
    """Chưa có nhị phân banin-csdl trên máy chủ (lần cài đầu chưa dựng): `command -v banin-csdl` (cap_nhat.sh dòng 329) không thấy thì
    dừng TRƯỚC khi dừng dịch vụ — thoát 1, bản đang chạy giữ nguyên, không đổi thư mục. Kiểm tra này nằm TRƯỚC phần Rust, và lượt này
    mặc định không gửi kèm bộ Rust, nên `rust cai` cũng không chạy lần nào."""
    may = May(tmp_path, co_banin_csdl=False)
    r = may.chay()
    assert r.returncode == 1, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, None, CU, None) and DUNG not in may.nhat_ky()
    assert r.dong[-1] == ('cap_nhat: không thấy lệnh banin-csdl (/usr/local/bin/banin-csdl) — chưa nâng được cấu trúc CSDL; '
                          'dựng từ rust/crates/csdl rồi chép vào /usr/local/bin/banin-csdl, sau đó chạy lại cap_nhat.sh')


@pytest.mark.parametrize('gia', [{'GIA_API_CHET': MOI}, {'GIA_LEN_LOI': '1'}])
def test_chua_co_ban_cu_thi_khong_lui(tmp_path, gia):
    """Lần đưa lên đầu (chưa có app/ nên không có cu/): không có gì để lùi — báo, thoát 42, bản mới nằm nguyên ở app/."""
    may = May(tmp_path, co_cu=False)
    r = may.chay(**gia)
    assert r.returncode == 42, r.stdout + r.stderr
    assert may.trang_thai()[:3] == (MOI, None, None) and may.nhat_ky().count(DUNG) == 1 and not may.da_kiem('app')
    assert r.dong[-1] == (f'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — chưa có bản cũ ở {tmp_path.as_posix()}/opt/cu (lần đưa lên đầu); '
                          'xem: journalctl -u banin-api -u banin-tho -n 100')


@pytest.mark.parametrize('co_venv', [True, False])
def test_lan_dau_ban_tot_van_len(tmp_path, co_venv):
    """Lần đưa lên đầu. Chưa có venv (máy mới): tạo venv, cài thư viện rồi mới đếm được migration — thứ tự cũ; mặc định không gửi kèm
    bộ Rust nên phần Rust chỉ còn hai lần đọc bộ đang dùng, không có `rust cai`."""
    may = May(tmp_path, co_cu=False, co_venv=co_venv)
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, None, None, MOI, MOI) and 'cap_nhat: lượt này nâng cấu trúc CSDL (không rõ) → sqlx-0007' in r.dong
    dau = TRUOC_DUNG if co_venv else ['python3 -m venv /opt/venv', PIP_MOI, BIEN_DICH, 'cai_trinh_duyet.sh',
                                      'readlink /opt/rust/hien_tai', 'readlink /opt/rust/hien_tai', SUC_KHOE]
    assert may.nhat_ky()[:len(dau) + 1] == [*dau, DUNG] and may.da_kiem('app')


@pytest.mark.parametrize('gia, ly_do', [
    ({'GIA_CHET_SAU_LUI': CU}, 'kiểm khói không đạt sau 1 giây: /api/v1/suc-khoe không trả lời'),
    # API của bản cũ trả lời nhưng máy làm việc không chạy / chết lặp: KHÔNG được báo "đã lùi"
    ({'GIA_THO_CHET_SAU_LUI': CU}, 'kiểm khói không đạt sau 1 giây: banin-tho không chạy'),
    ({'GIA_CHET_SONG': CU}, 'banin-api / banin-tho chết rồi được systemd chạy lại trong lúc kiểm khói'),
])
def test_ban_cu_cung_khong_qua_kiem_khoi_thi_bao_to(tmp_path, gia, ly_do):
    """Đã lùi mà bản cũ không qua kiểm khói đủ (API không trả lời, hay API trả lời nhưng banin-tho không chạy / chết lặp): dừng ở
    trạng thái đã lùi (bản cũ ở app/, bản hỏng ở hong/), thoát 42 — không báo "ĐÃ TỰ LÙI"."""
    may = May(tmp_path)
    r = may.chay(GIA_API_CHET=MOI, **gia)
    assert r.returncode == 42, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert r.dong[-1] == (f'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — đã đổi về bản {CU} nhưng nó cũng không qua kiểm khói ({ly_do}); máy chủ đang '
                          f'KHÔNG phục vụ đủ. Mã của bản {MOI} ở {tmp_path.as_posix()}/opt/hong; xem: journalctl -u banin-api -u banin-tho -n 100')
    assert not [d for d in r.dong if 'đã nâng lên' in d or 'ĐÃ TỰ LÙI' in d]                # bản mới cùng số sqlx-0007: cấu trúc không đổi


@pytest.mark.parametrize('vo_rust, rust_cu, rust_cai, lui', [
    (False, 'rust-cu', 'rust-moi', True), (True, 'rust-cu', 'rust-moi', True), (False, 'rust-cu', '', False), (True, 'rust-cu', 'rust-cu', False),
    (False, '', 'rust-moi', False)])
def test_lui_ca_bo_rust_vua_doi_bang_rust_lui(tmp_path, vo_rust, rust_cu, rust_cai, lui):
    """Bộ Rust gửi kèm (gui_rust=True: có file thật dưới $MOI/rust nên điều kiện `find` của script thỏa): `rust cai` trước khi dừng
    như cũ (qua vỏ banin-van-hanh khi bản Rust của lệnh vận hành đã bật, không thì van_hanh.py của bản mới). Bản mới không lên: lượt
    này vừa đổi current thì `rust lui` (lệnh sẵn có, của bản cũ) trước khi chạy lại;
    bộ Rust không đổi (rust cai hỏng / cùng bản) thì không gọi; cài lần đầu (chưa có bộ trước) thì giữ và cảnh báo. Thư mục migration
    vẫn còn đủ trong bản hỏng ở hong/ (đã dời ra trước chỗ xét `rust cai` rồi trả về)."""
    may = May(tmp_path, rust_cu=rust_cu, vo_rust=vo_rust, gui_rust=True)
    r = may.chay(GIA_API_CHET=MOI, GIA_RUST_CAI=rust_cai)
    assert r.returncode == 41, r.stdout + r.stderr
    nk = may.nhat_ky()
    dau = 'banin-van-hanh ' if vo_rust else 'python -X utf8 /opt/moi/trung_tam/trien_khai/van_hanh.py '
    cai, lui_rust = dau + 'rust cai /opt/moi/rust --ma /opt/moi', dau.replace('/opt/moi/', '/opt/app/') + 'rust lui --bat-chap-viec'
    chuan_bi = dau.replace('/opt/moi/', '/opt/app/') + 'rust chuan-bi'
    if not vo_rust:
        assert nk[:len(TRUOC_DUNG_RUST)] == TRUOC_DUNG_RUST
    assert nk.index(cai) < nk.index(DUNG) < nk.index(chuan_bi) and nk.count(chuan_bi) == 1
    assert (lui_rust in nk) == lui
    assert (may.opt / 'hong' / 'rust' / 'crates' / 'csdl' / 'migrations').is_dir() and not (may.opt / 'hong' / '.migrations_csdl').exists()
    if lui:
        assert nk[-len(LUI):] == ['systemctl daemon-reload', lui_rust, *LUI[2:]]
        assert (may.gia / 'rust_hien_tai').read_text(encoding='utf-8').strip() == 'rust-cu'
    assert (f'cap_nhat: CẢNH BÁO — bộ Rust {rust_cai} cài lần đầu ở lượt này vẫn giữ (chưa có bộ trước để lùi)' in r.dong) == (not rust_cu)


def test_len_binh_thuong_co_bo_rust_gui_kem(tmp_path):
    """Lượt gửi kèm bộ Rust (gui_rust=True) kèm sha256 ở $2: `rust cai` chạy trước khi dừng, với `--sha256 ab12`."""
    may = May(tmp_path, rust_cu='rust-cu', gui_rust=True)
    r = may.chay('ab12', GIA_RUST_CAI='rust-moi')
    assert r.returncode == 0, r.stdout + r.stderr
    nk = may.nhat_ky()
    cai = 'python -X utf8 /opt/moi/trung_tam/trien_khai/van_hanh.py rust cai /opt/moi/rust --ma /opt/moi --sha256 ab12'
    truoc = [cai if d == RUST_CAI else d for d in TRUOC_DUNG_RUST]
    assert nk[:len(truoc)] == truoc
    assert nk.index(cai) < nk.index(DUNG) < nk.index(CHUAN_BI) < nk.index(CHAY) and LUI_RUST not in nk and nk[-1] == 'cai_van_hanh.sh'


def test_lui_cai_lai_thu_vien_khi_ban_moi_doi_file_thu_vien(tmp_path):
    """Bản mới đổi constraints.txt: venv dùng chung đã lên thư viện mới trước khi dừng → lùi thì cài lại theo file của bản cũ (pip
    chỉ thử lại một lần, chờ 15 giây: mất mạng không kéo dài lúc dịch vụ đang dừng)."""
    may = May(tmp_path, thu_vien_moi='a==2\n')
    r = may.chay(GIA_THO_CHET=MOI)
    assert r.returncode == 41, r.stdout + r.stderr
    nk = may.nhat_ky()
    assert nk.count(PIP_MOI) == 1 and nk[-len(LUI):][:3] == [PIP_CU, 'systemctl daemon-reload', CHAY] and nk[-len(LUI) - 1] == DUNG


def test_lui_ve_ban_chua_co_requirements_cpu(tmp_path):
    """Bản cũ đưa lên trước 28/11/2026 chưa có requirements-cpu.txt (onnxruntime còn nằm trong requirements.txt): lùi thì cài lại
    thư viện (file thư viện hai bản khác nhau) mà không đòi -r requirements-cpu.txt của bản cũ."""
    may = May(tmp_path)
    (may.opt / 'app' / 'requirements-cpu.txt').unlink()
    r = may.chay(GIA_THO_CHET=MOI)
    assert r.returncode == 41, r.stdout + r.stderr
    nk = may.nhat_ky()
    assert nk[-len(LUI):][:3] == [PIP_CU.replace(' -r /opt/app/requirements-cpu.txt', ''), 'systemctl daemon-reload', CHAY]


def test_thieu_don_vi_systemd_cua_ban_moi_thi_lui(tmp_path):
    may = May(tmp_path, don_vi_moi=DON_VI[:2])
    r = may.chay()
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU)
    assert f'cap_nhat: bản {MOI} KHÔNG LÊN — không chép được đơn vị systemd của bản mới' in r.dong and CHUAN_BI not in may.nhat_ky()


DA_CAI = 'thư viện của bản mới đã cài vào venv chung; dịch vụ chưa dừng, mã đang chạy chưa đổi'


@pytest.mark.parametrize('kw, gia, cau, nhat_ky, bao_loi', [
    # số migration không liền / tên lạ / không có file: đếm lỗi, cài thư viện, đếm lại vẫn lỗi → dừng TRƯỚC khi dừng dịch vụ
    ({'moi_tep_migration': ['0001_goc.sql', '0003_moi.sql']}, {}, f'cap_nhat: không đếm được migration sqlx của bản mới (lỗi in ở trên) — {DA_CAI}',
     [PIP_MOI, BIEN_DICH], 'cap_nhat: migration không liền nhau: 0003_moi.sql (cần số 2 sau file trước)'),
    ({'moi_tep_migration': []}, {}, f'cap_nhat: không đếm được migration sqlx của bản mới (lỗi in ở trên) — {DA_CAI}',
     [PIP_MOI, BIEN_DICH], 'cap_nhat: không có file migration nào trong'),
    ({'moi_tep_migration': ['0001_goc.sql', '0002_BAD-NAME.sql']}, {}, f'cap_nhat: không đếm được migration sqlx của bản mới (lỗi in ở trên) — {DA_CAI}',
     [PIP_MOI, BIEN_DICH], 'cap_nhat: tên migration lạ: 0002_BAD-NAME.sql (cần dạng NNNN_<mô tả>.sql)'),
    ({}, {'GIA_PIP_LOI': '1'}, 'trước khi dừng dịch vụ — dịch vụ chưa dừng, mã đang chạy chưa đổi (thư viện trong venv chung có thể đã cài dở)',
     [PIP_MOI], None),
])
def test_hong_truoc_khi_dung_thi_ma_dang_chay_giu_nguyen(tmp_path, kw, gia, cau, nhat_ky, bao_loi):
    """Đếm migration lỗi, hay cài thư viện hỏng: dừng trước khi đụng dịch vụ — không stop, không đổi thư mục, không cài bộ Rust gửi kèm
    (lượt đưa lại không coi bộ Rust mới là "cũ")."""
    may = May(tmp_path, rust_cu='rust-cu', **kw)
    r = may.chay(GIA_RUST_CAI='rust-moi', **gia)
    assert r.returncode == 1, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, None, CU, None) and may.nhat_ky() == nhat_ky and (may.opt / 'moi' / 'rust').is_dir()
    assert cau in r.dong[-1] and (may.gia / 'rust_hien_tai').read_text(encoding='utf-8').strip() == 'rust-cu'
    assert bao_loi is None or any(bao_loi in d for d in r.dong)


def test_dem_chua_duoc_thi_cai_thu_vien_roi_dem_lai(tmp_path):
    """Đếm migration lần đầu chưa được (bản mới chưa có thư mục migration) → cài thư viện → đếm lại được → đi tiếp như thường.
    Đường thử lại trong cap_nhat.sh (dòng 313 rồi 323): lần đếm đầu lỗi thì in câu rồi cài thư viện, đếm lại mà được thì không dừng.
    Lưu ý mô phỏng: đếm file vốn không phụ thuộc thư viện, nên ở máy giả lần đếm đầu chỉ "chưa được" vì thư mục chưa có — pip giả dựng
    lại thư mục đó (GIA_DEM_LOI=1); đường thử lại của script thì là đường thật."""
    may = May(tmp_path, moi_co_migration=False)
    r = may.chay(GIA_DEM_LOI='1')
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.nhat_ky()[:len(TRUOC_DUNG)] == TRUOC_DUNG
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI)
    assert 'cap_nhat: chưa đếm được migration sqlx của bản mới (lỗi in ở trên) — cài thư viện của bản mới rồi đếm lại' in r.dong
    assert f'cap_nhat: không thấy thư mục migration sqlx {tmp_path.as_posix()}/opt/moi/rust/crates/csdl/migrations trong bản mã' in r.dong
    assert not [d for d in r.dong if d.startswith('cap_nhat: không đếm được migration sqlx của bản mới')]


def test_cai_van_hanh_hong_sau_khi_ban_moi_da_chay(tmp_path):
    """cai_van_hanh.sh chỉ chạy sau khi kiểm khói đạt; nó hỏng thì bản mới vẫn chạy, không lùi — thoát 1 kèm câu chỉ cách làm lại."""
    may = May(tmp_path)
    r = may.chay(GIA_SCRIPT_LOI='cai_van_hanh.sh')
    assert r.returncode == 1, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.da_kiem('app')
    assert r.dong[-1].startswith(f'cap_nhat: CẢNH BÁO — bản {MOI} đang chạy nhưng cai_van_hanh.sh hỏng') and '--chi-van-hanh' in r.dong[-1]


def test_ban_hong_lan_truoc_bi_don_o_lan_dua_len_sau(tmp_path):
    may = May(tmp_path)
    _ban(may.opt / 'hong', 'hong000')
    assert may.chay().returncode == 0 and may.trang_thai() == (MOI, CU, None, MOI, MOI)


# ------------------------------------------------------------------------------------------------ mất phiên ssh, lượt bị ngắt, mv hỏng
def test_mat_dau_ra_giua_chung_van_lui_xong(tmp_path):
    """Mất phiên ssh sau dòng đầu (đầu ra của script bị đóng) mà bản mới hỏng: script không được chết vì SIGPIPE / lỗi ghi — vẫn lùi
    xong, thoát 41, và tệp nhật ký có đủ từ đầu tới dòng kết quả."""
    may = May(tmp_path, so_moi=8)
    lenh, env = may.lenh(GIA_API_CHET=MOI)
    p = subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        dau = p.stdout.readline().decode('utf-8')
        p.stdout.close()                                    # từ đây mọi lần ghi ra "màn hình" đều hỏng
        ma = p.wait(300)
    finally:
        p.kill()
    assert ma == 41 and dau.startswith('cap_nhat: ') and f'đưa bản {MOI}' in dau
    assert may.trang_thai() == (CU, None, MOI, CU, CU) and may.nhat_ky()[-len(LUI):] == LUI
    nk = may.tep_nhat_ky.read_text(encoding='utf-8').splitlines()
    assert nk[0] == dau.rstrip('\r\n') and nk[-1] == DA_LUI % ('sqlx-0008', tmp_path.as_posix())
    assert f'cap_nhat: bản {MOI} KHÔNG LÊN — kiểm khói không đạt sau 1 giây: /api/v1/suc-khoe không trả lời' in nk


def test_mat_dau_ra_giua_chung_ban_tot_van_len(tmp_path):
    may = May(tmp_path)
    lenh, env = may.lenh()
    p = subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        p.stdout.readline()
        p.stdout.close()
        ma = p.wait(300)
    finally:
        p.kill()
    assert ma == 0 and may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.nhat_ky()[-1] == 'cai_van_hanh.sh'
    assert may.tep_nhat_ky.read_text(encoding='utf-8').splitlines()[-1] == f'cap_nhat: bản {MOI} đang chạy — {{"ok":true,"ban_csdl":"sqlx-0007"}}'


def _luot_truoc_bi_ngat(tmp_path, ban_do_song):
    """Lượt đưa lên trước bị ngắt giữa chừng: app/ = bản dở DO chưa qua kiểm khói (đang chạy, có thể vẫn trả lời /suc-khoe),
    cu/ = bản tốt CU có tệp dấu."""
    may = May(tmp_path, co_cu=False)
    _ban(may.opt / 'cu', CU, da_kiem=True)
    _ban(may.opt / 'app', DO)
    _ghi(may.gia / 'csdl', 'sqlx-0007\n')
    if ban_do_song:
        _ghi(may.gia / 'dang_chay', DO + '\n')
    return may


@pytest.mark.parametrize('ban_do_song', [True, False])
def test_chay_lai_sau_luot_bi_ngat_khong_xoa_ban_tot(tmp_path, ban_do_song):
    """Chạy lại sau một lượt bị ngắt mà bản mới lại hỏng: bản dở ở app/ không được thay bản tốt ở cu/ (kể cả khi nó đang trả lời
    /suc-khoe) — nó sang hong/, cu/ giữ nguyên, và lùi về đúng bản tốt (41) chứ không phải mất hẳn bản tốt (42)."""
    may = _luot_truoc_bi_ngat(tmp_path, ban_do_song)
    r = may.chay(GIA_API_CHET=MOI)
    assert r.returncode == 41, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, MOI, CU, CU) and may.da_kiem('app')
    p = tmp_path.as_posix()
    assert (f'cap_nhat: bản {DO} ở {p}/opt/app chưa từng qua kiểm khói (lượt đưa lên trước bị ngắt) — chuyển sang {p}/opt/hong; '
            f'giữ bản {CU} ở {p}/opt/cu làm bản cũ để lùi về') in r.dong
    assert r.dong[-1] == DA_LUI % ('sqlx-0007', p)


def test_chay_lai_sau_luot_bi_ngat_ban_moi_tot(tmp_path):
    may = _luot_truoc_bi_ngat(tmp_path, True)
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, DO, MOI, MOI) and may.da_kiem('app') and may.da_kiem('cu') and not may.da_kiem('hong')


def test_ban_dang_chay_chua_co_dau_ma_khong_tra_loi_van_lam_ban_cu(tmp_path):
    """Chuyển tiếp: bản đưa lên bằng script trước chưa có tệp dấu. Nó không trả lời /suc-khoe trước khi dừng thì không được đánh dấu
    tốt, nhưng (chưa bản nào có dấu) vẫn là bản cũ như trước nay — có còn hơn không khi cần lùi."""
    may = May(tmp_path)
    r = may.chay(GIA_API_CHET=CU)
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.da_kiem('app') and not may.da_kiem('cu')


@pytest.mark.parametrize('mv_loi, ma, trang_thai, cau', [
    # đổi bản cũ về app hỏng: KHÔNG được in "ĐÃ TỰ LÙI"
    ('cu:app', 42, (None, CU, MOI, None, MOI), 'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — không đổi được thư mục ('),
    ('app:hong', 42, (MOI, CU, None, None, MOI), 'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — không đổi được thư mục ('),
    # đưa bản mới vào app hỏng ngay sau khi dừng: bản cũ đã ở cu → lùi được
    ('moi:app', 41, (CU, None, None, CU, CU), f'cap_nhat: ĐÃ TỰ LÙI — bản {CU} đang chạy lại'),
])
def test_doi_thu_muc_hong(tmp_path, mv_loi, ma, trang_thai, cau):
    may = May(tmp_path, lenh_them={'mv': LENH_MV})
    r = may.chay(GIA_API_CHET=MOI, GIA_MV_LOI=mv_loi)
    assert r.returncode == ma, r.stdout + r.stderr
    assert may.trang_thai() == trang_thai and r.dong[-1].startswith(cau)
    assert ('ĐÃ TỰ LÙI' in r.stdout) == (ma == 41)


@pytest.mark.parametrize('ma_flock, ma, cau', [
    ('1', 43, 'cap_nhat: đang có một lượt cập nhật khác chạy — lượt này không làm gì; theo dõi lượt kia: sudo tail -f %s/cap-nhat.log'),
    ('127', 1, 'cap_nhat: không lấy được khóa một lượt (flock thoát mã 127) — chưa làm gì'),
])
def test_dang_co_luot_khac_chay_thi_khong_lam_gi(tmp_path, ma_flock, ma, cau):
    """Khóa một lượt (flock không chờ) lấy trước mọi thứ: lượt khác đang chạy (người vận hành thấy ssh thoát 255 rồi chạy lại ngay)
    thì thoát mã riêng 43 — không cài, không dừng dịch vụ, không đụng thư mục, không xoay tệp nhật ký của lượt đang chạy."""
    may = May(tmp_path)
    _ghi(may.tep_nhat_ky, 'luot dang chay\n')
    r = may.chay(GIA_FLOCK_MA=ma_flock)
    assert r.returncode == ma and r.dong == [cau % tmp_path.as_posix() if '%s' in cau else cau], r.stdout + r.stderr
    assert may.nhat_ky(bo=()) == [KHOA_LUOT] and may.trang_thai() == (CU, None, None, CU, None) and (may.opt / 'moi').is_dir()
    assert may.tep_nhat_ky.read_text(encoding='utf-8') == 'luot dang chay\n' and not may.tep_nhat_ky.with_name('cap-nhat.log.truoc').exists()


def test_luot_binh_thuong_lay_khoa_truoc_het(tmp_path):
    may = May(tmp_path)
    assert may.chay().returncode == 0 and may.nhat_ky(bo=('sleep 0.1',))[:3] == [KHOA_LUOT, PIP_MOI, BIEN_DICH]


APP4 = 'app4444'


@pytest.mark.parametrize('app, cu, ma, ve_ban', [
    ('T', 'T', 41, APP4), ('T', 'D', 41, APP4), ('T', '0', 41, APP4),       # app có dấu: nó là bản cũ
    ('D', 'T', 41, CU),                                                     # app dở, cu tốt: giữ cu
    ('D', 'D', 41, APP4), ('D', '0', 41, APP4),                             # chưa bản nào có dấu: như trước
    ('0', 'T', 41, CU), ('0', 'D', 41, CU),                                 # app không có: KHÔNG được xóa cu
    ('0', '0', 42, None),                                                   # lần cài đầu
])
def test_bang_quyet_dinh_ban_cu(tmp_path, app, cu, ma, ve_ban):
    """Từng ô của bảng "bản nào làm bản cũ" (T = có tệp dấu, D = thiếu dấu, 0 = không có thư mục) khi bản mới hỏng: lùi về đúng bản
    — đặc biệt app không có mà cu còn (sau một lượt 42 "không đổi được thư mục", hay script chết giữa hai lần đổi tên) thì cu phải
    còn nguyên để lùi về, không bị xóa rồi báo "lần đưa lên đầu"."""
    may = May(tmp_path, co_cu=False)
    _ghi(may.gia / 'csdl', 'sqlx-0007\n')
    if app != '0':
        _ban(may.opt / 'app', APP4, da_kiem=app == 'T')
        if app == 'T':
            _ghi(may.gia / 'dang_chay', APP4 + '\n')
    if cu != '0':
        _ban(may.opt / 'cu', CU, da_kiem=cu == 'T')
    r = may.chay(GIA_API_CHET=MOI)
    assert r.returncode == ma, r.stdout + r.stderr
    if ma == 41:
        assert may.trang_thai() == (ve_ban, None, MOI, ve_ban, ve_ban) and f'cap_nhat: ĐÃ TỰ LÙI — bản {ve_ban} đang chạy lại' in r.dong[-1]
    else:
        assert may.trang_thai()[:3] == (MOI, None, None) and 'chưa có bản cũ' in r.dong[-1]
    p = tmp_path.as_posix()
    assert (f'cap_nhat: {p}/opt/app không có (lượt trước dừng giữa lúc đổi thư mục) — giữ bản {CU} ở {p}/opt/cu làm bản cũ để lùi về'
            in r.dong) == (app == '0' and cu != '0')
    assert bool([d for d in r.dong if 'chưa từng qua kiểm khói' in d]) == ((app, cu) == ('D', 'T'))


def test_app_khong_co_cu_tot_ban_moi_tot_van_giu_cu(tmp_path):
    may = May(tmp_path, co_cu=False)
    _ghi(may.gia / 'csdl', 'sqlx-0007\n')
    _ban(may.opt / 'cu', CU, da_kiem=True)
    r = may.chay()
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.da_kiem('cu') and may.da_kiem('app')


def test_khong_chuyen_duoc_ban_dang_chay_sang_cu_thi_chay_lai_no(tmp_path):
    """`mv app cu` hỏng ngay sau khi dừng dịch vụ (trước vùng tự lùi): không được thoát im với dịch vụ đang dừng — chạy lại dịch vụ
    với bản còn nguyên ở app, in câu rõ, thoát 42; bản mới chưa vào app."""
    may = May(tmp_path, lenh_them={'mv': LENH_MV})
    r = may.chay(GIA_MV_LOI='app:cu')
    assert r.returncode == 42, r.stdout + r.stderr
    assert may.trang_thai() == (CU, None, None, CU, None) and (may.opt / 'moi').is_dir()
    p = tmp_path.as_posix()
    assert r.dong[-1].startswith(f'cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — không chuyển được bản đang chạy sang {p}/opt/cu (lệnh ở dòng ')
    assert r.dong[-1].endswith(f'bản mới CHƯA lên, đã chạy lại dịch vụ với bản đang ở {p}/opt/app — kiểm: bash cap_nhat.sh kiem-khoi; '
                               f'xem: ls -l {p}/opt')
    assert may.nhat_ky()[-2:] == ['mv /opt/app /opt/cu', 'systemctl start banin-api banin-tho']


def test_bi_giet_sau_khi_dung_dich_vu_van_chay_toi_cung(tmp_path):
    """Từ lúc dừng dịch vụ, TERM (và INT) gửi tới script bị bỏ qua: lượt đưa lên vẫn đi hết (kiểm khói, ghi dấu, cai_van_hanh.sh) chứ
    không bỏ lại một bản vừa chạy chưa kiểm, chưa có dấu. Chỉ thử TERM: bash không tương tác vốn không chết vì INT khi lệnh con của
    nó còn sống, nên ca INT không phân biệt được có bẫy hay không."""
    may = May(tmp_path)
    r = may.chay(GIA_GIET_CHA='TERM')
    assert r.returncode == 0, r.stdout + r.stderr
    assert may.trang_thai() == (MOI, CU, None, MOI, MOI) and may.da_kiem('app') and may.nhat_ky()[-1] == 'cai_van_hanh.sh'


def test_doc_dau_dem_file_khong_can_csdl():
    """Số migration sqlx của bản mã đếm từ file trong rust/crates/csdl/migrations (hàm doc_dau, cap_nhat.sh dòng 114), không cần CSDL
    (lúc đó script chưa nạp trung_tam.env) và không gọi tiến trình con nào: chạy đúng hàm đó trên thư mục migration thật của repo
    (11 file) thì in `sqlx-0011`. Script mới cũng không còn gọi lệnh đếm cũ nữa (hai chuỗi dưới chỉ dùng để khẳng định điều đó —
    tham chiếu lịch sử, xem MANIFEST-TU-LUI)."""
    ma = (TK / 'cap_nhat.sh').read_text(encoding='utf-8')
    assert 'doc_dau() {' in ma and 'alembic heads' not in ma and 'alembic upgrade head' not in ma
    ham = _ham('doc_dau')
    assert 'rust/crates/csdl/migrations' in ham and "printf 'sqlx-%04d'" in ham
    env = {k: v for k, v in os.environ.items() if not k.startswith('TRUNG_TAM_')}
    r = subprocess.run([_bash(), '-c', ham + '\ndoc_dau "$1"', 'bash', GOC.as_posix()], capture_output=True, text=True,
                       encoding='utf-8', env=env, timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == 'sqlx-0011'


@pytest.mark.parametrize('kw, gia, ma, cau, so_dong, nk_mong', [
    ({}, {}, 0, f'cap_nhat: kiểm khói ĐẠT trên bản {CU} đang chạy — {{"ok":true,"ban_csdl":"sqlx-0007"}}; số lần systemd tự chạy lại: 0', 1,
     [*KHOI, DEM]),
    ({}, {'GIA_WEB_HONG': CU}, 1, f'cap_nhat: kiểm khói KHÔNG ĐẠT trên bản {CU} đang chạy: trang /lam-viec/ của bản web không trả 200 kèm HTML', 1,
     KHOI[:2]),
    # đếm migration của bản đang chạy lỗi thì thoát 1 ngay, không lặng lẽ bỏ qua so cấu trúc như trước
    ({'app_tep_migration': ['0001_goc.sql', '0003_moi.sql']}, {}, 1,
     'cap_nhat: không đếm được migration sqlx của bản đang chạy ở', 1, []),
])
def test_che_do_kiem_khoi_chi_kiem_ban_dang_chay_khong_doi_gi(tmp_path, kw, gia, ma, cau, so_dong, nk_mong):
    """`cap_nhat.sh kiem-khoi`: bốn phép kiểm khói trên bản đang chạy ở app/ (số migration đếm từ chính bản đó) — không cài, không dừng,
    không đổi thư mục, không ghi tệp nhật ký hay tệp dấu. Để thử trên máy chủ thật trước lượt đưa lên đầu có tự lùi."""
    may = May(tmp_path, **kw)
    r = may.chay(ban='kiem-khoi', **gia)
    assert r.returncode == ma and len(r.dong) == so_dong and r.dong[-1].startswith(cau), r.stdout + r.stderr
    if kw:
        # chế độ kiem-khoi chạy trước khi script chuyển đầu ra vào tệp nhật ký, nên câu lỗi của doc_dau nằm ở stderr, không ở stdout
        assert 'cap_nhat: migration không liền nhau: 0003_moi.sql (cần số 2 sau file trước)' in r.stderr
    nk = may.nhat_ky()
    assert nk == nk_mong and not [d for d in nk if d.startswith('python')]
    assert may.trang_thai() == (CU, None, None, CU, None) and may.ban('moi') is None and (may.opt / 'moi').is_dir()
    assert not may.tep_nhat_ky.exists() and not may.da_kiem('app')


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
    app.state.config = SimpleNamespace(web_dist=str(tmp_path / 'dist'), old_web_dist='', web_origin='https://banin.id.vn', google_web_client_id='')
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
# Không còn mốc miễn trừ: mọi file sqlx đều phải chỉ thêm. Quy tắc cũ rà migration mới bằng AST (chỉ bắt được lệnh gọi op.*);
# nay migration là SQL thô nên rà bằng regex trên câu lệnh. Dòng bỏ phải ghi `# cho-phep-bo: <lý do>` trong chú thích -- cùng dòng
# (SQL không có chú thích #; chuỗi `# cho-phep-bo:` vẫn phải xuất hiện nguyên văn để lưới bắt được).
DAU_CHO_PHEP = '# cho-phep-bo:'
MAU_CAM = (
    (re.compile(r'\bDROP\s+TABLE\b', re.I), 'drop_table'),
    (re.compile(r'\bDROP\s+COLUMN\b', re.I), 'drop_column'),
    (re.compile(r'\bRENAME\s+(?:TO|COLUMN)\b', re.I), 'rename'),
    (re.compile(r'\bALTER\s+COLUMN\s+\S+\s+(?:SET\s+DATA\s+)?TYPE\b', re.I), 'doi_kieu_cot'),
    (re.compile(r'\bALTER\s+COLUMN\s+\S+\s+SET\s+NOT\s+NULL\b', re.I), 'set_not_null'),
    (re.compile(r'\bADD\s+CONSTRAINT\s+\S+\s+CHECK\b', re.I), 'add_check'),
    (re.compile(r'\bADD\s+CHECK\b', re.I), 'add_check'),
)
MAU_THEM_COT = re.compile(r'\bADD\s+COLUMN\b', re.I)


def _khoang(tr):
    return ''.join('\n' if c == '\n' else ' ' for c in tr)


def _lam_sach_sql(ma_sql):
    """SQL để rà: thay nội dung chuỗi '…' / $$…$$ và chú thích -- bằng khoảng trắng (giữ nguyên số dòng) để regex không bắt nhầm chữ
    trong chuỗi hay chú thích; dòng chú thích chứa `# cho-phep-bo:` vẫn đọc từ bản gốc."""
    sach = re.sub(r'\$([A-Za-z_0-9]*)\$.*?\$\1\$', lambda m: _khoang(m.group(0)), ma_sql, flags=re.S)
    sach = re.sub(r"'(?:[^']|'')*'", lambda m: _khoang(m.group(0)), sach, flags=re.S)
    sach = re.sub(r'--[^\n]*', lambda m: _khoang(m.group(0)), sach)
    return sach


def bo_trong_sql(ma_sql):
    """Các lệnh bỏ / đổi tên / siết trong một file migration sqlx mà không có chú thích `# cho-phep-bo: <lý do>` trên một dòng của câu
    lệnh đó. Cho qua: thêm bảng, thêm cột cho phép trống hoặc có mặc định, thêm chỉ mục, CREATE OR REPLACE FUNCTION, UPDATE dữ liệu,
    ALTER COLUMN … SET DEFAULT, và ràng buộc viết sẵn trong CREATE TABLE (kể cả CHECK nội tuyến hay ADD CONSTRAINT PRIMARY KEY /
    UNIQUE của bảng mới tạo trong cùng file — lưới chỉ bắt ADD CONSTRAINT … CHECK và ADD CHECK đứng riêng).
    Lưới thô (như quy tắc cũ): không thấy lệnh bỏ nằm trong thân hàm gọi bằng EXECUTE, hay câu SQL dựng bằng nối chuỗi — những thứ đó
    người viết và người kiểm chéo tự soát."""
    dong_goc = ma_sql.splitlines()
    sach = _lam_sach_sql(ma_sql)

    def dong_cua(vi_tri):
        return sach.count('\n', 0, vi_tri) + 1

    def co_cho_phep(dau, cuoi):
        for n in range(dong_cua(dau), dong_cua(cuoi) + 1):
            dong = dong_goc[n - 1]
            if DAU_CHO_PHEP in dong and dong.split(DAU_CHO_PHEP, 1)[1].strip():
                return True
        return False

    sai = []
    for mau, ten in MAU_CAM:
        for m in mau.finditer(sach):
            if not co_cho_phep(m.start(), m.end() - 1):
                sai.append((dong_cua(m.start()), ten))
    for m in MAU_THEM_COT.finditer(sach):
        ket = len(sach)
        for dung in (sach.find(',', m.start()), sach.find(';', m.start())):
            if dung != -1:
                ket = min(ket, dung)
        menh = sach[m.start():ket]
        if re.search(r'\bNOT\s+NULL\b', menh, re.I) and not re.search(r'\bDEFAULT\b', menh, re.I):
            if not co_cho_phep(m.start(), ket):
                sai.append((dong_cua(m.start()), 'add_column_not_null_khong_mac_dinh'))
    return [f'dòng {n}: {ten}' for n, ten in sorted(sai)]


def test_migration_moi_chi_them():
    """Tự lùi mã không hạ cấu trúc CSDL — bản cũ phải chạy được trên cấu trúc mới. Mọi file migration sqlx (tên NNNN_<mô tả>.sql, số
    liền từ 0001) chỉ được thêm: không bỏ / đổi tên bảng, cột, không đổi kiểu cột, không siết ràng buộc lên cột đã có; thật sự cần
    (lần đưa lên thứ hai của việc bỏ cột, mục 6) thì ghi `-- # cho-phep-bo: <lý do>` cùng dòng. Đã xác minh cả 7 file hiện tại đều đạt,
    không cần mốc miễn trừ."""
    thu_muc = GOC / 'rust' / 'crates' / 'csdl' / 'migrations'
    tep = sorted(thu_muc.glob('*.sql'))
    assert tep, 'không thấy file migration sqlx nào'
    so, sai = [], []
    for f in tep:
        m = re.fullmatch(r'([0-9]{4})_[a-z0-9_]+\.sql', f.name)
        assert m, f'tên migration lạ: {f.name} (cần dạng NNNN_<mô tả>.sql)'
        so.append(int(m.group(1)))
        sai += [f'{f.name} {s}' for s in bo_trong_sql(f.read_text(encoding='utf-8'))]
    assert so == list(range(1, len(so) + 1)), 'migration sqlx phải liền nhau từ 0001'
    assert not sai, ('migration chỉ được thêm (docs/may-chu-trung-tam.md mục 6) — tách hai lần đưa lên, lần bỏ ghi '
                     f'"-- {DAU_CHO_PHEP} <lý do>" cùng dòng: ' + '; '.join(sai))


def test_ra_migration_bat_dung_lenh_bo():
    ma = """-- migration gia: chỉ thêm thì qua, bỏ / siết thì đỏ
CREATE TABLE a (b text);
ALTER TABLE a ADD COLUMN c text;
ALTER TABLE a ADD COLUMN d jsonb DEFAULT '{}'::jsonb NOT NULL;
ALTER TABLE a DROP COLUMN e;
DROP TABLE f;
ALTER TABLE a DROP COLUMN g;  -- # cho-phep-bo: lần hai, mã bỏ đọc bảng g từ bản 1a2b3c
ALTER TABLE a DROP COLUMN h;  -- # cho-phep-bo:
ALTER TABLE a RENAME TO i;
ALTER TABLE a RENAME COLUMN j TO k;
ALTER TABLE a ALTER COLUMN l TYPE integer;
ALTER TABLE a ALTER COLUMN m SET NOT NULL;
ALTER TABLE a ADD CONSTRAINT ck_n CHECK (n > 0);
ALTER TABLE a ALTER COLUMN o SET DEFAULT 1;
CREATE OR REPLACE FUNCTION f() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END $$;
UPDATE a SET b = 'x';
ALTER TABLE a ADD COLUMN p text NOT NULL;
ALTER TABLE ONLY public.x
    ADD CONSTRAINT ck_y CHECK (z > 0);
"""
    assert bo_trong_sql(ma) == ['dòng 5: drop_column', 'dòng 6: drop_table', 'dòng 8: drop_column', 'dòng 9: rename',
                                'dòng 10: rename', 'dòng 11: doi_kieu_cot', 'dòng 12: set_not_null', 'dòng 13: add_check',
                                'dòng 17: add_column_not_null_khong_mac_dinh', 'dòng 19: add_check']
