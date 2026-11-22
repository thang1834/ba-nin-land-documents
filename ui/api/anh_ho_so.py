"""Ảnh trang hồ sơ quét cho giao diện mới (ImageService — 10-tong-hop mục 3; 05 mục 3.8, mục 5 hàng "Lấy ảnh một trang", B9, B11).

- Trang của một DÒNG bảng rà soát: mọi trang GCN rồi GT (dòng đơn ĐKĐĐ: Đơn ĐKĐĐ / CCCD), nhãn `<loại> i/n`.
  Tên file lấy từ ô File GCN / File GT của dòng (dòng tay thiếu → của dòng đầu cùng hồ sơ có ghi, ra_soat.file_anh), không bao giờ từ
  trình duyệt: endpoint ảnh chỉ nhận (phiên, bảng, ID dòng, số thứ tự trang) và tự tìm lại file (B11).
- JPEG cạnh dài 1600 px (image_viewer.SIDE), xoay sẵn theo `rotation` của JSON hồ sơ (khung đỏ tính trên ảnh đã xoay). Nhớ
  images.jpeg_nho (LRU 160, chung tiến trình).
- Tính tọa độ ô ở nền (có RapidOCR): mỗi (JSON, mtime) một lần; KHÔNG chạy khi Bước 4/5 đang chạy trên phiên; tính trên BẢN SAO
  tên riêng rồi chỉ thay JSON khi file gốc chưa đổi từ lúc bắt đầu (B9 — Bước 4 ghi lại JSON trong vài giây đó thì bỏ kết quả, không đè).
"""

import json
import os
import shutil
import threading
from collections import OrderedDict
from pathlib import Path

from core import image_viewer, images, ra_soat

SIDE = image_viewer.SIDE


class LRU:
    """Nhớ đệm nhỏ có giới hạn, an toàn luồng."""

    def __init__(self, toi_da):
        self.toi_da, self._d, self._khoa = toi_da, OrderedDict(), threading.Lock()

    def lay(self, khoa, tao):
        with self._khoa:
            if khoa in self._d:
                self._d.move_to_end(khoa)
                return self._d[khoa]
        v = tao()
        with self._khoa:
            self._d[khoa] = v
            while len(self._d) > self.toi_da:
                self._d.popitem(last=False)
        return v

    def xoa(self):
        with self._khoa:
            self._d.clear()


def ten_file_an_toan(f):
    """Tên file ở ô File GCN / File GT: chỉ tên trơn trong ho_so/<Mã>/ — có '/', gạch chéo ngược, '..', ổ đĩa hay bắt đầu bằng dấu chấm
    thì bỏ (B11: dữ liệu trong bảng có thể bị sửa tay bằng Excel; không đọc file ngoài thư mục hồ sơ)."""
    return bool(f) and not any(x in f for x in ('/', '\\', ':')) and f not in ('.', '..') and not f.startswith('.')


def cua(dv):
    """Bản AnhHoSo của app (giữ trong DichVu.nho — nhớ đệm theo app, không theo module: hai app trong test không lẫn ảnh)."""
    from api import nho_dem
    with nho_dem.khoa(dv):
        an = dv.nho.get(('anh_ho_so',))
        if an is None:
            an = dv.nho[('anh_ho_so',)] = AnhHoSo()
    return an


class AnhHoSo:
    """Một bản mỗi app (cua(dv))."""

    def __init__(self):
        self.ho_so_may = LRU(64)
        self._toa_do_da = set()
        self._khoa_toa_do = threading.Lock()

    # ------------------------------------------------------------------ danh sách trang của dòng
    def trang_dong(self, dot_dir, row, rows):
        """→ (danh sách trang [{'k', 'kind', 'label', 'file', 'page', 'nguon', 'phien_ban', 'rotation', 'text', 'text_focus'}],
        nguon_o {cột: k}, khung_o {cột: {k, bbox}}, json_path). nguon: Path PDF."""
        f_gcn, f_gt = (', '.join(f for f in image_viewer.tach_file(x) if ten_file_an_toan(f)) for x in ra_soat.file_anh(row, rows))
        r2 = {**row, '_file_gcn': f_gcn, '_file_gt': f_gt}
        ma = row.get('_ma_ho_so', '')
        pgs = [{'kind': p['kind'], 'file': p['file'], 'page': p['page'], 'label': p['label'], 'k': p['k'], 'nguon': p['path'],
                'phien_ban': str(p['path'].stat().st_mtime_ns)} for p in image_viewer.danh_sach_trang(dot_dir, r2)]
        jp = images.ho_so_json(dot_dir, ma)
        moc = jp.stat().st_mtime_ns if jp.exists() else 0
        hs, nguon_o, khung_o = self.ho_so_may.lay((str(jp), moc), lambda: (images.ho_so_pages(jp), images.ho_so_nguon_o(jp),
                                                                            images.ho_so_khung_o(jp)))
        for p in pgs:
            t = hs.get((p['file'], p['page']), {})
            p.update(rotation=t.get('rotation', 0), text=t.get('text', ''), text_focus=t.get('text_focus', ''))
        rid = row.get('_id')
        return pgs, nguon_o.get(rid) or {}, khung_o.get(rid) or {}, jp

    # ------------------------------------------------------------------ JPEG
    def jpeg(self, p):
        """JPEG của trang p (một mục của trang_dong)."""
        src = p['nguon']
        return images.jpeg_nho(str(src), src.stat().st_mtime, p['page'], p['rotation'], SIDE)

    # ------------------------------------------------------------------ tọa độ ô ở nền
    def tinh_toa_do_nen(self, json_path, ban):
        """Kích tính tọa độ ô cho JSON hồ sơ còn trang chưa có khung (máy có RapidOCR). ban(): True khi Bước 4/5 đang chạy trên phiên →
        không kích (lượt mở sau thử lại). → Thread hoặc None."""
        from ocr import toa_do
        p = Path(json_path)
        try:
            moc = _moc(p)
        except OSError:
            return None
        if not images.thieu_khung(p) or not toa_do.co_rapidocr():
            return None
        try:
            if ban():
                return None
        except Exception:                                          # noqa: BLE001 — runner hỏng: không tính, không vỡ trang
            return None
        with self._khoa_toa_do:
            k = (str(p), moc)
            if k in self._toa_do_da:
                return None
            self._toa_do_da.add(k)
        t = threading.Thread(target=_tinh_ban_sao, args=(p, moc), daemon=True, name='gtdd_toa_do_o')
        t.start()
        return t


_KHOA_THAY = threading.Lock()
_MOT_LUC = threading.Semaphore(1)                                 # mỗi JSON một luồng, nhưng chỉ một luồng tính một lúc (RapidOCR + pdfium) (11/11/2026)


def _moc(p):
    """Mốc nhận biết JSON đã đổi: (giờ sửa, cỡ file). Chỉ giờ sửa thì hai lần ghi rơi vào cùng một nhịp đồng hồ của hệ điều hành
    (Windows: tới ~16 ms) trông như chưa đổi — Bước 4 ghi lại JSON ngay sau khi trang mở sẽ bị kết quả tọa độ đè mất."""
    st = p.stat()
    return st.st_mtime_ns, st.st_size


def _tinh_ban_sao(p, moc):
    """toa_do.tinh_json trên bản sao tên riêng (cùng thư mục — PDF tìm theo thư mục của JSON), rồi thay JSON gốc chỉ khi gốc chưa đổi."""
    from ocr import toa_do
    sao = p.with_name(f'{p.stem}.toa_do_{os.getpid()}_{threading.get_ident()}.tmp')
    try:
        shutil.copy2(p, sao)
        with _MOT_LUC:
            n = toa_do.tinh_json(sao)
        if not n:
            return
        json.loads(sao.read_text(encoding='utf-8'))                # bản sao đọc lại được mới thay
        with _KHOA_THAY:
            if _moc(p) != moc:                                     # Bước 4 / nơi khác vừa ghi lại JSON: bỏ kết quả, không đè
                return
            os.replace(sao, p)
    except Exception:                                              # noqa: BLE001 — chỉ là tiện ích xem ảnh; lần mở sau thử lại
        pass
    finally:
        sao.unlink(missing_ok=True)
        sao.with_suffix('.json.tmp').unlink(missing_ok=True)
