"""Trang Tiếp nhận hồ sơ (ui/views/10_tiep_nhan.py), phần thuần: nói chuyện với máy chủ tiếp nhận trên chính máy này
(http://127.0.0.1:<config.MAY_CHU_CONG>, API /quan-tri/… chỉ nhận từ máy này) và đọc vùng chờ data/<địa bàn>/tiep_nhan/<ngày>/.

Một người ghi tại một thời điểm: máy chủ đang chạy thì sửa mã / chuyển qua API cục bộ (tiến trình máy chủ ghi); máy chủ tắt thì gọi
thẳng scripts/may_chu (kho_tam, chuyen) — không bao giờ hai tiến trình cùng ghi một ho_so.json."""

import json
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from core import paths

cfg = paths.config
TIEU_DE = {'id': 'id', 'gio': 'Giờ', 'thon': 'Thôn', 'thiet_bi': 'Thiết bị', 'ma': 'Mã hồ sơ', 'ma_goi_y': 'Mã máy đọc',
           'can_kiem': 'Cần kiểm', 'GCN': 'GCN', 'GT': 'GT', 'trang_thai': 'Trạng thái', 'ghi_chu': 'Ghi chú'}


class MayChuTat(ConnectionError):
    """Không nối được máy chủ tiếp nhận trên máy này."""


def url_may_chu():
    return f'http://127.0.0.1:{cfg.MAY_CHU_CONG}'


def goi_may_chu(path, method='GET', body=None, timeout=2.0):
    """→ (mã HTTP, dict JSON). Không nối được → MayChuTat. Lỗi HTTP vẫn trả (mã, {'loi': …})."""
    du_lieu = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url_may_chu() + path, data=du_lieu, method=method,
                                 headers={'X-GTDD': '1', 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8') or '{}')
        except ValueError:
            return e.code, {'loi': f'Máy chủ trả lỗi {e.code}'}
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise MayChuTat(str(e)) from None


def suc_khoe():
    """dict /api/suc-khoe khi máy chủ chạy, None khi tắt."""
    try:
        ma, d = goi_may_chu('/api/suc-khoe')
    except MayChuTat:
        return None
    return d if ma == 200 and d.get('ok') else None


def tao_pin():
    return goi_may_chu('/quan-tri/pin', 'POST', {})[1]


def qr_png(pin):
    """PNG mã QR của URL kèm PIN (vẽ tại chỗ bằng segno — không cần máy chủ)."""
    from may_chu import mang
    return mang.qr_png(mang.url_dien_thoai(ip_hien(), cfg.MAY_CHU_CONG, pin))


def ip_hien():
    sk = suc_khoe()
    if sk and sk.get('url'):
        return sk['url'].split('//')[1].split(':')[0]
    from may_chu import mang
    return mang.ip_lan()


def thiet_bi():
    return goi_may_chu('/quan-tri/thiet-bi')[1].get('thiet_bi', [])


# ---------------------------------------------------------------- phiên nhận hồ sơ: tường lửa → máy chủ → PIN dùng chung (tối 09/11/2026)
def ten_luat_tuong_lua():
    return f'GTDD tiep nhan ho so ({cfg.MAY_CHU_CONG})'          # cùng tên trong mo_cong_tiep_nhan.ps1


def _powershell(*doi_so, timeout=20):
    import subprocess
    cf = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    return subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', *doi_so], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=timeout, creationflags=cf)


def luat_tuong_lua_co():
    """True / False: luật mở cổng đã có trên tường lửa Windows chưa; None khi không hỏi được (không phải Windows, powershell lỗi)."""
    try:
        r = _powershell('-Command', f"if (Get-NetFirewallRule -DisplayName '{ten_luat_tuong_lua()}' -ErrorAction SilentlyContinue) {{ 'CO' }} else {{ 'KHONG' }}")
    except (OSError, ValueError) as e:
        return None
    if r.returncode != 0:
        return None
    return 'CO' in r.stdout


def mo_tuong_lua():
    """Chạy mo_cong_tiep_nhan.ps1 -TuDong (Windows hỏi quyền quản trị một lần, chờ xong) → (ok, câu)."""
    ps1 = paths.ROOT / 'mo_cong_tiep_nhan.ps1'
    if not ps1.is_file():
        return False, 'Thiếu file mo_cong_tiep_nhan.ps1 cạnh chay_giao_dien.bat'
    try:
        _powershell('-File', str(ps1), '-TuDong', timeout=120)
    except (OSError, ValueError) as e:
        return False, f'Không chạy được script mở cổng: {e}'
    co = luat_tuong_lua_co()
    if co:
        return True, f'Đã mở cổng {cfg.MAY_CHU_CONG} trên tường lửa cho máy cùng mạng'
    return False, 'Chưa mở được cổng trên tường lửa (hộp hỏi quyền quản trị bị từ chối?) — bấm lại, hoặc chạy mo_cong_tiep_nhan.ps1 bằng chuột phải'


def khoi_dong_may_chu(cho_giay=20):
    """Máy chủ chưa chạy → khởi động như chay_giao_dien.bat (tiến trình tách rời, nhật ký tiep_nhan.log) và chờ tới cho_giay giây → (ok, câu)."""
    import subprocess
    import sys
    import time
    if suc_khoe():
        return True, 'Máy chủ tiếp nhận đang chạy'
    log = Path(cfg.HE_THONG_LOG_UI) / 'tiep_nhan.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    cf = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        with open(log, 'ab') as f:
            subprocess.Popen([sys.executable, '-X', 'utf8', str(paths.SCRIPTS / 'may_chu_tiep_nhan.py')], cwd=str(paths.ROOT), stdout=f,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=cf)
    except OSError as e:
        return False, f'Không khởi động được máy chủ tiếp nhận: {e}'
    for _ in range(int(cho_giay * 2)):
        time.sleep(0.5)
        if suc_khoe():
            return True, 'Đã khởi động máy chủ tiếp nhận'
    return False, 'Máy chủ tiếp nhận không lên sau khi khởi động — xem nhật ký tiep_nhan.log'


def phien():
    return goi_may_chu('/quan-tri/phien')[1]


def _quan_tri(path, method):
    ma, d = goi_may_chu(path, method, {} if method == 'POST' else None)
    if ma != 200:                                 # máy chủ bản cũ (chưa có /quan-tri/phien) hay lỗi khác: báo rõ thay vì dict thiếu khóa
        raise MayChuTat(d.get('loi') or f'Máy chủ trả lỗi {ma} — khởi động lại chay_giao_dien.bat để chạy bản máy chủ mới')
    return d


def mo_phien():
    return _quan_tri('/quan-tri/phien', 'POST')


def dong_phien():
    return _quan_tri('/quan-tri/phien', 'DELETE')


def bat_dau_nhan():
    """Nút Mở nhận hồ sơ: [(bước, ok, câu)] — tường lửa (bỏ qua nếu đã có luật hoặc không hỏi được), máy chủ, PIN phiên dùng chung."""
    kq = []
    co = luat_tuong_lua_co()
    if co is False:
        ok, cau = mo_tuong_lua()
        kq.append(('Tường lửa', ok, cau))
    elif co is None:
        kq.append(('Tường lửa', True, 'Không kiểm được tường lửa Windows — nếu điện thoại không vào được, chạy mo_cong_tiep_nhan.ps1'))
    ok, cau = khoi_dong_may_chu()
    kq.append(('Máy chủ', ok, cau))
    if not ok:
        return kq
    try:
        p = mo_phien()
        kq.append(('Phiên', True, f'Đang nhận hồ sơ — PIN {p.get("pin")}'))
    except MayChuTat as e:
        kq.append(('Phiên', False, f'Không mở được phiên: {e}'))
    return kq


def thu_hoi(tb_id):
    return goi_may_chu(f'/quan-tri/thiet-bi/{tb_id}', 'DELETE')


# ---------------------------------------------------------------- vùng chờ (đọc thẳng file)
def kho():
    from may_chu import kho_tam
    return kho_tam.KhoTam(cfg.can_dia_ban()['TIEP_NHAN_DIR'])


def dau_vet(ngay):
    """Khóa nhớ đệm: ngày + mtime lớn nhất của ho_so.json trong thư mục ngày."""
    d = kho().thu_muc_ngay(ngay)
    try:
        return (str(ngay), max((p.stat().st_mtime for p in d.glob('*/ho_so.json')), default=0))
    except OSError:
        return (str(ngay), 0)


def cac_ngay():
    return kho().cac_ngay()


def ho_so_ngay(ngay):
    """ho_so.json của một ngày, bỏ hồ sơ hủy; cần kiểm trước, rồi chờ chuyển, rồi mới nhất trước."""
    from may_chu import kho_tam as KT
    ds = [h for h in kho().liet_ke_ngay(ngay) if h.get('trang_thai') != KT.HUY]
    thu_tu = {KT.CHO_CHUYEN: 1, KT.TRUNG: 1, KT.LOI_CHUYEN: 1, KT.DANG_CHUP: 2, KT.DA_CHUYEN: 3}
    return sorted(ds, key=lambda h: (0 if h.get('can_kiem') and h.get('trang_thai') != KT.DA_CHUYEN else thu_tu.get(h.get('trang_thai'), 2),
                                     h.get('tao_luc', '')), reverse=False)


def bang(ds):
    """Dòng cho bảng data_editor của trang (tiêu đề TIEU_DE)."""
    from may_chu import kho_tam as KT
    out = []
    for h in ds:
        so = {l: sum(1 for t in h.get('trang', []) if t['loai'] == l) for l in KT.LOAI}
        ghi = (h.get('chuyen') or {}).get('ly_do') or ''
        if h.get('can_kiem') and h.get('trang_thai') != KT.DA_CHUYEN:
            from may_chu import goi_y_ma
            ly = goi_y_ma.TEN_LY_DO.get(h.get('ly_do_kiem') or '', '')
            ghi = (ly or ('Mã máy đọc chưa chắc — đối chiếu ảnh bìa rồi sửa' if h.get('ma_goi_y') else 'Không đọc được mã — gõ mã từ ảnh bìa')) + (f'; {ghi}' if ghi else '')
        out.append({'id': h['id'], 'gio': str(h.get('tao_luc', ''))[11:16], 'thon': h.get('thon', ''),
                    'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'ma': h.get('ma') or '', 'ma_goi_y': h.get('ma_goi_y') or '',
                    'can_kiem': bool(h.get('can_kiem')) and h.get('trang_thai') != KT.DA_CHUYEN, 'GCN': so['GCN'], 'GT': so['GT'],
                    'trang_thai': KT.TEN_TRANG_THAI.get(h.get('trang_thai'), h.get('trang_thai', '')), 'ghi_chu': ghi})
    return out


def tom_tat(ds):
    from may_chu import kho_tam
    return kho_tam.tom_tat(ds)


def anh_bia(h):
    """Đường dẫn ảnh nhỏ trang GCN 1 (None nếu chưa có)."""
    k = kho()
    for t in h.get('trang', []):
        if t['loai'] == 'GCN' and t['stt'] == 1:
            p = k.duong_dan_thu_nho(h, t)
            return p if p.is_file() else None
    return None


# ---------------------------------------------------------------- ghi: qua máy chủ khi sống, thẳng file khi tắt
def sua_ma(ho_so_id, ma):
    """→ (câu lỗi | '', ho_so/dict trả về). Qua API cục bộ khi máy chủ chạy, không thì ghi thẳng."""
    try:
        code, d = goi_may_chu(f'/quan-tri/ho-so/{ho_so_id}/ma', 'PUT', {'ma': ma})
        return ('' if code == 200 else d.get('loi', f'Máy chủ trả lỗi {code}')), d
    except MayChuTat:
        from may_chu import kho_tam
        try:
            hs = kho().dat_ma(ho_so_id, ma, 'giao_dien')
        except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError) as e:
            return str(e), {}
        return '', {'ma': hs['ma'], 'trang_thai': hs['trang_thai'], 'canh_bao': canh_bao_trung(hs)}


def canh_bao_trung(hs):
    from may_chu import chuyen
    return chuyen.kiem_trung(hs['ma'], hs['thon'], cfg.can_dia_ban(), kho(), bo_qua_id=hs['id']) if hs.get('ma') else ''


def chuyen(ho_so_id):
    """Bàn giao một hồ sơ vào ho_so_quet → (câu lỗi | '', trạng thái sau, lý do)."""
    try:
        code, d = goi_may_chu(f'/quan-tri/ho-so/{ho_so_id}/chuyen', 'POST', {}, timeout=60)
        if code != 200:
            return d.get('loi', f'Máy chủ trả lỗi {code}'), '', ''
        return '', d.get('trang_thai', ''), (d.get('chuyen') or {}).get('ly_do', '')
    except MayChuTat:
        from may_chu import chuyen as CH
        from may_chu import kho_tam
        try:
            hs = CH.chuyen_vao_ho_so_quet(kho(), ho_so_id, cfg.can_dia_ban())
        except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError) as e:
            return str(e), '', ''
        return '', hs['trang_thai'], (hs.get('chuyen') or {}).get('ly_do', '')


def thon_can_ocr(ds):
    """Thôn có hồ sơ đã chuyển hôm nay (chạy Bước 4 cho các thôn này), theo thứ tự xuất hiện."""
    from may_chu import kho_tam as KT
    out = []
    for h in ds:
        if h.get('trang_thai') == KT.DA_CHUYEN and h.get('thon') and h['thon'] not in out:
            out.append(h['thon'])
    return out


def hom_nay():
    return date.today()
