"""Ghi sổ theo dõi ở nền ngay trong lúc rà soát (09/11/2026, người dùng chốt: không chờ Bước 5 — có thể rất lâu mới xuất báo cáo).

Trang Rà soát OCR gọi bo().hen(phiên, bảng) sau mỗi lần lưu có trạng thái Đã kiểm / Loại bỏ (chế độ máy, địa bàn đã có sổ). Bộ này gom nhịp:
GOM_GIAY giây sau LẦN LƯU CUỐI mới chạy
    python scripts/5_export_ocr_report.py --dot <phiên> --ra-soat <bảng> --chi-cap-nhat-so
như một tiến trình con riêng — không qua core/runner (JobRunner một việc một lúc: nút Lưu không bị khóa, Bước 4/5 bấm tay vẫn chạy được).
Script dùng đúng quy tắc bước [5] của Bước 5 trên bảng rà soát hiện tại (chỉ hồ sơ đã rà soát hết dòng) và ghi tóm tắt vào
dot/<phiên>/log/cap_nhat_so.json; log tiến trình ở dot/<phiên>/log/cap_nhat_so.log. Đang chạy mà có lần lưu mới → chạy lại ngay sau
khi xong. Runner đang chạy Bước 4/5 trên cùng phiên (ban()) → hoãn thêm một nhịp. Sổ đang mở trong Excel → script báo trong tóm tắt, lần
lưu sau thử lại.

Địa bàn, gốc dữ liệu và thư mục log của phiên CHỐT LÚC HẸN (10/11/2026): đổi địa bàn trong lúc chờ không làm lệnh nền ghi sổ của địa bàn
khác; trạng thái khóa theo (địa bàn, phiên) — hai địa bàn cùng mã phiên không lẫn nhau. Tiến trình con chạy quá GIOI_HAN_GIAY giây thì
bị dừng (cờ đang chạy không bật mãi).

Module giữ một bản suốt tiến trình máy chủ giao diện (core/nap_lai.BO_QUA) để hẹn giờ và tiến trình con không mất khi F5 — sửa file này phải
khởi động lại chay_giao_dien.bat. Vì vậy config luôn lấy bản hiện hành qua _config(): nap_lai nạp lại scripts/config.py, còn core.paths
mà module này giữ từ lúc import trỏ bản config cũ. Thuần Python (threading + subprocess); GhiSoNen nhận hàm chạy giả
để test."""

import atexit
import importlib
import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from core import paths

GOM_GIAY = 60                       # giây chờ kể từ lần lưu cuối rồi mới ghi sổ (nạp sổ 28 nghìn dòng ~7 s — không ghi theo từng lần lưu)
GIOI_HAN_GIAY = 600                 # tiến trình con ghi sổ chạy quá ngần này giây → dừng (treo thì cờ đang chạy không bật mãi)
TOM_TAT = 'cap_nhat_so.json'        # khớp 5_export_ocr_report.TOM_TAT_SO
LOG = 'cap_nhat_so.log'
SCRIPT = '5_export_ocr_report.py'


def _config():
    """Module config hiện hành (bản core/nap_lai vừa nạp lại, không phải bản paths.config giữ từ lúc import module này)."""
    return importlib.import_module('config')


def chot(phien):
    """Chốt lúc hẹn: {'dia_ban', 'root' (gốc data/), 'log' (dot/<phiên>/log/ của địa bàn đó)}; chưa chọn địa bàn → None."""
    cfg = _config()
    if not cfg.DIA_BAN:
        return None
    return {'dia_ban': cfg.DIA_BAN, 'root': str(cfg.DATA_ROOT), 'log': str(cfg.thu_muc_dot(phien)['LOG'])}


def _chay_script(phien, ra_soat, ch=None):
    """Chạy Bước 5 --chi-cap-nhat-so cho phiên theo chốt ch (None → chốt ngay lúc này); stdout + stderr vào <ch['log']>/LOG (ghi đè mỗi
    lần). Quá GIOI_HAN_GIAY giây → dừng tiến trình con, ghi một dòng vào log rồi ném subprocess.TimeoutExpired. → mã thoát."""
    cfg = _config()
    ch = ch or chot(phien)
    if ch is None:
        raise RuntimeError('Chưa chọn địa bàn — không ghi sổ nền')
    log = Path(ch['log'])
    log.mkdir(parents=True, exist_ok=True)
    args = ['--dot', phien, '--chi-cap-nhat-so'] + (['--ra-soat', str(ra_soat)] if ra_soat else [])
    env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1', 'GTDD_DIA_BAN': ch['dia_ban']}
    if Path(ch['root']) != Path(os.environ.get(cfg.DATA_ROOT_ENV) or cfg.PROJECT_ROOT):    # gốc data/ khác gốc tiến trình con tự lấy
        env[cfg.DATA_ROOT_ENV] = ch['root']
    cmd = [paths.PYTHON, '-X', 'utf8', str(paths.SCRIPTS / SCRIPT), *args]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    with open(log / LOG, 'w', encoding='utf-8') as f:
        f.write(f'# {datetime.now():%d/%m/%Y %H:%M:%S} {SCRIPT} {" ".join(args)}\n')
        f.flush()
        try:
            return subprocess.run(cmd, cwd=str(paths.ROOT), stdout=f, stderr=subprocess.STDOUT, env=env, creationflags=flags,
                                  timeout=GIOI_HAN_GIAY).returncode
        except subprocess.TimeoutExpired:
            f.write(f'\n--- đã dừng: chạy quá {GIOI_HAN_GIAY} giây ---\n')
            raise


class GhiSoNen:
    """Hẹn ghi sổ theo (địa bàn, phiên), gom nhịp. chay(phiên, bảng, chốt) → mã thoát (mặc định _chay_script); chốt = chot_luc_hen(phiên)
    tính lúc hẹn (mặc định chot)."""

    def __init__(self, chay=None, gom_giay=GOM_GIAY, chot_luc_hen=None):
        self.gom_giay = gom_giay
        self._chay = chay or _chay_script
        self._chot = chot_luc_hen or chot
        self._lock = threading.Lock()
        self._viec = {}                     # (địa bàn, phiên) → trạng thái (xem _moi)

    @staticmethod
    def _moi():
        return {'timer': None, 'ra_soat': None, 'ban': None, 'chot': None, 'dang_chay': False, 'lai': False, 'hen_luc': None,
                'xong_luc': None, 'ma_thoat': None, 'loi': ''}

    def hen(self, phien, ra_soat=None, ban=None):
        """Hẹn ghi sổ cho phiên của địa bàn đang chọn sau gom_giay kể từ lần gọi này (lần hẹn trước chưa chạy thì dời). Địa bàn, gốc
        dữ liệu và bảng chốt ngay lúc gọi. ban(): True khi phải hoãn (Bước 4/5 đang chạy trên phiên). Đang chạy → ghi nhớ chạy lại sau
        khi xong. Chưa chọn địa bàn → không hẹn."""
        ch = self._chot(phien)
        if ch is None:
            return
        khoa = (ch['dia_ban'], phien)
        with self._lock:
            v = self._viec.setdefault(khoa, self._moi())
            v['ra_soat'], v['ban'], v['chot'] = ra_soat, ban, ch
            if v['dang_chay']:
                v['lai'] = True
                return
            self._dat_gio(khoa, v)

    def _dat_gio(self, khoa, v):
        if v['timer'] is not None:
            v['timer'].cancel()
        v['hen_luc'] = datetime.now()
        t = threading.Timer(self.gom_giay, self._den_gio, args=(khoa,))
        t.daemon = True
        v['timer'] = t
        t.start()

    def _den_gio(self, khoa):
        with self._lock:
            v = self._viec[khoa]
            v['timer'] = None
            try:
                hoan = bool(v['ban'] and v['ban']())
            except Exception:               # runner hỏng không được làm mất lần ghi
                hoan = False
            if hoan:
                self._dat_gio(khoa, v)
                return
            v['dang_chay'], v['lai'] = True, False
            ra_soat, ch = v['ra_soat'], v['chot']
        ma, loi = None, ''
        try:
            ma = self._chay(khoa[1], ra_soat, ch)
        except subprocess.TimeoutExpired:
            loi = f'quá {GIOI_HAN_GIAY} giây, đã dừng'
        except (Exception, SystemExit) as e:      # không tạo được tiến trình con (thiếu python, đĩa…); SystemExit của config
            loi = f'{type(e).__name__}: {e}'
        finally:
            with self._lock:
                v.update(dang_chay=False, xong_luc=datetime.now(), ma_thoat=ma, loi=loi)
                if v['lai']:                # có lần lưu trong lúc chạy: hẹn lại với bảng / ban / chốt của lần lưu đó (v đã cập nhật)
                    v['lai'] = False
                    self._dat_gio(khoa, v)

    def trang_thai(self, phien, dia_ban=None):
        """{'cho': đang chờ tới giờ, 'dang_chay', 'hen_luc', 'xong_luc', 'ma_thoat', 'loi'} của phiên thuộc dia_ban (mặc định địa bàn
        đang chọn; chưa hẹn gì → mọi thứ trống)."""
        khoa = (dia_ban or _config().DIA_BAN, phien)
        with self._lock:
            v = self._viec.get(khoa) or self._moi()
            return {'cho': v['timer'] is not None, 'dang_chay': v['dang_chay'], 'hen_luc': v['hen_luc'], 'xong_luc': v['xong_luc'],
                    'ma_thoat': v['ma_thoat'], 'loi': v['loi']}

    def chay_ngay_het(self):
        """Tắt máy chủ giao diện: các hẹn đang chờ chạy ngay (không chờ hết gom_giay) — người kiểm vừa Lưu rồi tắt giao diện thì sổ vẫn
        được ghi, không mất lần hẹn (rà soát 11/11/2026). → số lần đã chạy."""
        with self._lock:
            cho = [k for k, v in self._viec.items() if v['timer'] is not None]
            for k in cho:
                self._viec[k]['timer'].cancel()
        for k in cho:
            self._den_gio(k)
        return len(cho)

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
    p = Path(_config().thu_muc_dot(phien)['LOG']) / TOM_TAT
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


_LY_DO = {'PermissionError': 'sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi',
          'SoDaDoi': 'sổ đang được ghi ở nơi khác — lần lưu sau sẽ ghi',
          'SoCauTrucCu': 'sổ còn cấu trúc cũ — chạy Bước 1 (Phân loại) một lần',
          'chua_co_so': 'chưa có sổ theo dõi (Bước 1 phân loại tạo sổ)', 'kho': 'chế độ kho chưa tự đánh dấu'}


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
