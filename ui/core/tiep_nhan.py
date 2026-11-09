"""Trang Tiếp nhận hồ sơ (ui/views/10_tiep_nhan.py), phần thuần: nói chuyện với máy chủ tiếp nhận trên chính máy này
(http://127.0.0.1:<config.MAY_CHU_CONG>, API /quan-tri/… chỉ nhận từ máy này) và đọc vùng chờ data/<địa bàn>/tiep_nhan/<ngày>/.

Một người ghi tại một thời điểm: máy chủ đang chạy thì sửa mã / chuyển qua API cục bộ (tiến trình máy chủ ghi); máy chủ tắt thì gọi
thẳng scripts/may_chu (kho_tam, chuyen) — không bao giờ hai tiến trình cùng ghi một ho_so.json."""

import json
import urllib.error
import urllib.request
from datetime import date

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
            ghi = ('Mã máy đọc chưa chắc — đối chiếu ảnh bìa rồi sửa' if h.get('ma_goi_y') else 'Không đọc được mã — gõ mã từ ảnh bìa') + (f'; {ghi}' if ghi else '')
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
