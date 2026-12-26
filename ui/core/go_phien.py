"""
Gỡ kết quả của MỘT hồ sơ khỏi các phiên OCR của địa bàn (11/11/2026 — trang Nhập đơn sửa / xóa đơn đã lưu;
"Thu hồi" của trang Tiếp nhận trên máy đã bỏ cùng máy chủ tiếp nhận 8510, 16/11/2026). Không xóa gì, làm đúng
cách Bước 4 xử lý hồ sơ OCR lại vào cùng phiên (4_ocr_processor.ocr_theo_don_vi, RV-4):

  - mọi dòng của mã đó trong các bảng rà soát của phiên (ra_soat.xlsx + ra_soat_moi_*.xlsx; dòng máy đọc '<Mã>#n', dòng chờ '<Mã>#0', dòng
    thêm tay) đặt "Loại bỏ" — dòng chưa có ghi chú người kiểm thì ghi lý do; bảng được sao lưu như mọi lần ghi (review.update_review);
  - thư mục kết quả ho_so/<Mã>/ (bản sao PDF, ảnh trang, JSON) dời vào dot/<phiên>/_cu_<giờ>/ho_so/ — config.ho_so_da_ocr không còn tính
    hồ sơ là đã OCR, nên chuyển / lưu lại cùng mã không bị báo trùng và Bước 4 OCR lại như hồ sơ mới (ID dòng đánh tiếp sau dòng cũ);
  - manifest.json bỏ mục của hồ sơ, tong_ket.json trừ số dòng / số trang của nó (gop_manifest / gop_tong_ket của Bước 4);
  - hẹn ghi sổ theo dõi ở nền (so_nen) như trang Rà soát sau mỗi lần lưu.

Trong một phiên, bảng rà soát ghi TRƯỚC (đang mở trong Excel → PermissionError, chưa dời gì ở phiên đó). Bên gọi dời thư mục nguồn của
hồ sơ (ho_so_quet / bieu_mau_da_ky) trước khi gọi go_ho_so và trả về chỗ cũ nếu go_ho_so hỏng — file đang mở ở đâu thì cũng "chưa đổi
gì". Chỉ chế độ máy; bên gọi giữ khóa và kiểm không có việc đang chạy (Bước 4 / 5 đang ghi cùng phiên).
"""

import os
from datetime import datetime
from pathlib import Path

from core import paths, so_nen
from ocr import ingest, review


def _code_key(ma):
    return paths.config.khoa_ma_ho_so(ma)


def _ids_of(ids, ma):
    """ID dòng của mã `ma` ('<Mã>#…', so theo khoa_ma_ho_so — không phân biệt hoa thường / NFC)."""
    k = _code_key(ma)
    return [i for i in ids if '#' in str(i) and _code_key(str(i).rsplit('#', 1)[0]) == k]


def cac_bang(td):
    return paths.config.cac_bang_ra_soat(td['DOT'])


def so_dong_lon_nhat(ma, td):
    """Số n lớn nhất của ID dòng máy đọc '<Mã>#n' đã dùng trong các bảng rà soát của phiên (0 khi chưa có) — hồ sơ ghi lại vào cùng phiên
    đánh số tiếp, không trùng dòng cũ đã Loại bỏ (như id_dau của Bước 4)."""
    largest = 0
    for x in cac_bang(td):
        for i in _ids_of(review.cac_id_review(x), ma):
            n = str(i).rsplit('#', 1)[-1]
            if n.isdigit():
                largest = max(largest, int(n))
    return largest


def phien_co(ma, dd, phien_them=(), xem_bang=True):
    """Phiên của địa bàn đang có kết quả của hồ sơ: có JSON (config.ho_so_da_ocr) → {'phien': tên thư mục ho_so/<Mã>/}; phien_them (phiên
    của thôn — hồ sơ lỗi khi OCR chưa có JSON nhưng đã có thư mục / dòng chờ) thêm vào khi có thư mục hoặc dòng của mã. xem_bang=False
    (khung chi tiết trang Tiếp nhận — chỉ để hiện "Đã OCR ở phiên …"): không mở bảng rà soát, chỉ xét JSON / thư mục."""
    cfg = paths.config
    out = {x['phien']: x['thu_muc'] for ds in cfg.ho_so_da_ocr(chi_ma=[ma], dot_dir=dd['DOT_DIR']).values() for x in ds}
    for p in phien_them:
        if p in out:
            continue
        try:
            td = cfg.thu_muc_dot(p, dot_dir=dd['DOT_DIR'])
        except ValueError:
            continue
        tm = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma)
        if tm.is_dir() or (xem_bang and any(_ids_of(review.cac_id_review(x), ma) for x in cac_bang(td))):
            out[p] = tm.name if tm.is_dir() else ''
    return out


def _old_dir(dot):
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    name = f'_cu_{stamp}'
    for n in range(2, 100):                               # hai lần trong cùng một giây: không dời đè
        if not (Path(dot) / name).exists():
            break
        name = f'_cu_{stamp}-{n}'
    return Path(dot) / name


def go_ho_so(ma, dd, ghi_chu, phien_them=(), hen_so=True):
    """Gỡ hồ sơ `ma` khỏi mọi phiên đang có kết quả của nó (+ phien_them nếu có thư mục / dòng) → [{'phien', 'so_dong' (dòng vừa đặt
    Loại bỏ), 'cu' (thư mục _cu_… đã dời vào, '' khi không có thư mục kết quả)}]. PermissionError khi bảng rà soát đang mở trong Excel
    (chưa đổi gì ở phiên đó), OSError khi không dời được thư mục kết quả."""
    cfg = paths.config
    b4 = paths.load_script('4_ocr_processor')
    out = []
    for phien, thu_muc in phien_co(ma, dd, phien_them).items():
        td = cfg.thu_muc_dot(phien, dot_dir=dd['DOT_DIR'])
        so_dong = 0
        for x in cac_bang(td):
            owned = set(_ids_of(review.cac_id_review(x), ma))
            if not owned:
                continue
            changes = {r['_id']: {'_trang_thai': review.STATUS_LOAI, **({} if r.get('_ghi_chu_kiem') else {'_ghi_chu': ghi_chu})}
                   for r in review.read_review(x) if r['_id'] in owned and r.get('_trang_thai') != review.STATUS_LOAI}
            if changes:
                review.update_review(x, changes, backup_dir=td['RA_SOAT_BACKUP'])
                so_dong += len(changes)
        old_name = ''
        source = td['HO_SO'] / thu_muc if thu_muc else None
        hs = None
        if source is not None and source.is_dir():
            hs = next((d for d in (b4._doc_json(p) for p in sorted(source.glob('*.json')) if not p.name.startswith('_')) if isinstance(d, dict)), None)
            dest = _old_dir(td['DOT']) / 'ho_so'
            dest.mkdir(parents=True, exist_ok=True)
            os.replace(source, dest / thu_muc)
            old_name = dest.parent.name
        old_manifest = b4._doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
        if isinstance(old_manifest, dict):
            run = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'go_ho_so': ma, 'ly_do': ghi_chu}
            manifest = b4.gop_manifest(old_manifest, [], [], phien, old_manifest.get('don_vi') or '', old_manifest.get('nguon') or '', old_manifest.get('moi_truong') or {},
                                 lan=run, bo_ma={_code_key(ma)})
            manifest['thu_muc'] = old_manifest.get('thu_muc') or str(td['HO_SO'])
            if old_manifest.get('loai'):
                manifest['loai'] = old_manifest['loai']
            old_summary = b4._doc_json(td['TONG_KET']) if td['TONG_KET'].exists() else None
            if isinstance(old_summary, dict):
                entries = b4._tu_dict(manifest['files'])
                now = datetime.now()
                kept = {k: old_summary[k] for k in ('don_vi', 'loai', 'ma_xa') if k in old_summary}
                summary = b4.gop_tong_ket(old_summary, phien, entries, ingest.group_by_ho_so(entries), [], {'ho_so': 0, **{k: 0 for k in b4.TRANG_KEYS}},
                                     old_summary.get('moi_truong') or {}, now, now, {}, set(), run, kept, hs_lam_lai=[hs] if hs else ())
                b4.ghi_json(td['TONG_KET'], summary)
            b4.ghi_json(td['MANIFEST'], manifest)
        if hen_so and td['RA_SOAT'].exists():
            so_nen.bo().hen(phien, td['RA_SOAT'])
        out.append({'phien': phien, 'so_dong': so_dong, 'cu': old_name})
    return out
