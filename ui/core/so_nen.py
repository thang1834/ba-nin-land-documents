"""Ghi sổ theo dõi ở nền ngay trong lúc rà soát (09/11/2026, người dùng chốt: không chờ Bước 5 — có thể rất lâu mới xuất báo cáo).

Trang Rà soát OCR gọi bo().hen(phiên, bảng) sau mỗi lần lưu có trạng thái Đã kiểm / Loại bỏ (chế độ máy, địa bàn đã có sổ). Bộ này gom nhịp:
GOM_GIAY giây sau LẦN LƯU CUỐI mới chạy
    python scripts/5_export_ocr_report.py --dot <phiên> --ra-soat <bảng> --chi-cap-nhat-so
như một tiến trình con riêng — không qua core/runner (JobRunner một việc một lúc: nút Lưu không bị khóa, Bước 4/5 bấm tay vẫn chạy được).
Script dùng đúng quy tắc bước [5] của Bước 5 trên bảng rà soát hiện tại (chỉ hồ sơ đã rà soát hết dòng) và ghi tóm tắt vào
dot/<phiên>/log/cap_nhat_so.json; log tiến trình ở dot/<phiên>/log/cap_nhat_so.log. Đang chạy mà có lần lưu mới → chạy lại ngay sau
khi xong. Runner đang chạy Bước 4/5 trên cùng phiên (ban()) → hoãn thêm một nhịp. Sổ đang mở trong Excel → script báo trong tóm tắt, lần
lưu sau thử lại.

Module giữ một bản suốt tiến trình Streamlit (core/nap_lai.BO_QUA) để hẹn giờ và tiến trình con không mất khi F5 — sửa file này phải
khởi động lại chay_giao_dien.bat. Thuần Python (threading + subprocess), không streamlit; GhiSoNen nhận hàm chạy giả để test."""

import atexit
import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from core import paths

GOM_GIAY = 60                       # giây chờ kể từ lần lưu cuối rồi mới ghi sổ (nạp sổ 28 nghìn dòng ~7 s — không ghi theo từng lần lưu)
TOM_TAT = 'cap_nhat_so.json'        # khớp 5_export_ocr_report.TOM_TAT_SO
LOG = 'cap_nhat_so.log'
SCRIPT = '5_export_ocr_report.py'


def _chay_script(phien, ra_soat):
    """Chạy Bước 5 --chi-cap-nhat-so cho phiên; stdout + stderr vào dot/<phiên>/log/LOG (ghi đè mỗi lần). → mã thoát."""
    td = paths.config.thu_muc_dot(phien)
    td['LOG'].mkdir(parents=True, exist_ok=True)
    args = ['--dot', phien, '--chi-cap-nhat-so'] + (['--ra-soat', str(ra_soat)] if ra_soat else [])
    env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'}
    if paths.config.DIA_BAN:
        env['GTDD_DIA_BAN'] = paths.config.DIA_BAN
    cmd = [paths.PYTHON, '-X', 'utf8', str(paths.SCRIPTS / SCRIPT), *args]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    with open(td['LOG'] / LOG, 'w', encoding='utf-8') as f:
        f.write(f'# {datetime.now():%d/%m/%Y %H:%M:%S} {SCRIPT} {" ".join(args)}\n')
        f.flush()
        return subprocess.run(cmd, cwd=str(paths.ROOT), stdout=f, stderr=subprocess.STDOUT, env=env, creationflags=flags).returncode


class GhiSoNen:
    """Hẹn ghi sổ theo phiên, gom nhịp. chay(phiên, bảng) → mã thoát (mặc định _chay_script)."""

    def __init__(self, chay=None, gom_giay=GOM_GIAY):
        self.gom_giay = gom_giay
        self._chay = chay or _chay_script
        self._lock = threading.Lock()
        self._viec = {}                     # phiên → trạng thái (xem _moi)

    @staticmethod
    def _moi():
        return {'timer': None, 'ra_soat': None, 'ban': None, 'dang_chay': False, 'lai': False, 'hen_luc': None, 'xong_luc': None,
                'ma_thoat': None, 'loi': ''}

    def hen(self, phien, ra_soat=None, ban=None):
        """Hẹn ghi sổ cho phiên sau gom_giay kể từ lần gọi này (lần hẹn trước chưa chạy thì dời). ban(): True khi phải hoãn (Bước 4/5 đang
        chạy trên phiên). Đang chạy → ghi nhớ chạy lại sau khi xong."""
        with self._lock:
            v = self._viec.setdefault(phien, self._moi())
            v['ra_soat'], v['ban'] = ra_soat, ban
            if v['dang_chay']:
                v['lai'] = True
                return
            self._dat_gio(phien, v)

    def _dat_gio(self, phien, v):
        if v['timer'] is not None:
            v['timer'].cancel()
        v['hen_luc'] = datetime.now()
        t = threading.Timer(self.gom_giay, self._den_gio, args=(phien,))
        t.daemon = True
        v['timer'] = t
        t.start()

    def _den_gio(self, phien):
        with self._lock:
            v = self._viec[phien]
            v['timer'] = None
            try:
                hoan = bool(v['ban'] and v['ban']())
            except Exception:               # runner hỏng không được làm mất lần ghi
                hoan = False
            if hoan:
                self._dat_gio(phien, v)
                return
            v['dang_chay'], v['lai'] = True, False
            ra_soat = v['ra_soat']
        try:
            ma, loi = self._chay(phien, ra_soat), ''
        except Exception as e:              # không tạo được tiến trình con (thiếu python, đĩa…)
            ma, loi = None, f'{type(e).__name__}: {e}'
        with self._lock:
            v.update(dang_chay=False, xong_luc=datetime.now(), ma_thoat=ma, loi=loi)
            if v['lai']:                    # có lần lưu trong lúc chạy: hẹn lại với bảng / ban của lần lưu đó (v đã cập nhật)
                v['lai'] = False
                self._dat_gio(phien, v)

    def trang_thai(self, phien):
        """{'cho': đang chờ tới giờ, 'dang_chay', 'hen_luc', 'xong_luc', 'ma_thoat', 'loi'} của phiên (chưa hẹn gì → mọi thứ trống)."""
        with self._lock:
            v = self._viec.get(phien) or self._moi()
            return {'cho': v['timer'] is not None, 'dang_chay': v['dang_chay'], 'hen_luc': v['hen_luc'], 'xong_luc': v['xong_luc'],
                    'ma_thoat': v['ma_thoat'], 'loi': v['loi']}

    def dung(self):
        """Hủy mọi hẹn giờ (atexit)."""
        with self._lock:
            for v in self._viec.values():
                if v['timer'] is not None:
                    v['timer'].cancel()
                    v['timer'] = None


_BO = None


def bo():
    """Bộ ghi sổ nền của tiến trình (một bản)."""
    global _BO
    if _BO is None:
        _BO = GhiSoNen()
        atexit.register(_BO.dung)
    return _BO


def doc_tom_tat(phien):
    """Tóm tắt lần ghi sổ gần nhất của phiên (dot/<phiên>/log/TOM_TAT, script ghi) hoặc None."""
    p = Path(paths.config.thu_muc_dot(phien)['LOG']) / TOM_TAT
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


_LY_DO = {'PermissionError': 'sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi',
          'SoDaDoi': 'sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi',
          'SoCauTrucCu': 'sổ còn cấu trúc cũ — chạy Bước 2 một lần',
          'chua_co_so': 'chưa có sổ theo dõi (Bước 2 tạo sổ)', 'kho': 'chế độ kho chưa tự đánh dấu'}


def cau_trang_thai(tt, tom_tat, gom_giay=GOM_GIAY):
    """Một câu ngắn cho thanh trạng thái trang Rà soát: đang chờ / đang ghi / kết quả lần ghi gần nhất / lỗi. None khi chưa có gì."""
    if tt['dang_chay']:
        return 'Sổ theo dõi: đang ghi…'
    if tt['cho']:
        return f'Sổ theo dõi: ghi sau {gom_giay} giây kể từ lần lưu cuối'
    if tt['loi'] or (tt['ma_thoat'] not in (None, 0)):
        return f'Sổ theo dõi: lần ghi nền không chạy được — xem log/{LOG} của phiên'
    if not tom_tat:
        return None
    gio = str(tom_tat.get('thoi_gian') or '')[11:16]
    so = tom_tat.get('cap_nhat_so') or {}
    cho = len(tom_tat.get('ho_so_cho') or [])
    duoi = f' · {cho} hồ sơ chờ kiểm hết dòng' if cho else ''
    if so.get('loi'):
        ten = str(so['loi']).split(':')[0]
        return f'Sổ theo dõi {gio}: không ghi được, {_LY_DO.get(ten, "xem log/" + LOG)}{duoi}'
    if so.get('bo_qua'):
        if so['bo_qua'] == 'khong_co_dong':
            return f'Sổ theo dõi {gio}: chưa có hồ sơ nào kiểm hết dòng{duoi}'
        return f'Sổ theo dõi {gio}: {_LY_DO.get(so["bo_qua"], so["bo_qua"])}'
    phan = [f'{so.get("danh_dau", 0)} thửa đánh dấu']
    if so.get('da_co'):
        phan.append(f'{so["da_co"]} đã có từ trước')
    if so.get('them'):
        phan.append(f'{so["them"]} thêm vào HỒ SƠ OCR')
    if so.get('khong_co'):
        phan.append(f'{so["khong_co"]} không có trong sổ')
    if so.get('thieu_vw'):
        phan.append(f'{so["thieu_vw"]} dòng thiếu V/W')
    if so.get('xung_dot'):
        phan.append(f'{so["xung_dot"]} thửa đã có mã khác')
    return f'Sổ theo dõi {gio}: ' + ', '.join(phan) + duoi
