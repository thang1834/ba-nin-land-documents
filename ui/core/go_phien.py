"""
Gỡ kết quả của MỘT hồ sơ khỏi các phiên OCR của địa bàn (11/11/2026 — trang Tiếp nhận "Thu hồi" hồ sơ đã chuyển / đã OCR, trang Nhập đơn
sửa / xóa đơn đã lưu). Không xóa gì, làm đúng cách Bước 4 xử lý hồ sơ OCR lại vào cùng phiên (4_ocr_processor.ocr_theo_don_vi, RV-4):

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


def _khoa(ma):
    return paths.config.khoa_ma_ho_so(ma)


def _id_cua(ids, ma):
    """ID dòng của mã `ma` ('<Mã>#…', so theo khoa_ma_ho_so — không phân biệt hoa thường / NFC)."""
    k = _khoa(ma)
    return [i for i in ids if '#' in str(i) and _khoa(str(i).rsplit('#', 1)[0]) == k]


def cac_bang(td):
    return [p for p in [td['RA_SOAT']] + sorted(td['DOT'].glob('ra_soat_moi_*.xlsx')) if p.exists()]


def so_dong_lon_nhat(ma, td):
    """Số n lớn nhất của ID dòng máy đọc '<Mã>#n' đã dùng trong các bảng rà soát của phiên (0 khi chưa có) — hồ sơ ghi lại vào cùng phiên
    đánh số tiếp, không trùng dòng cũ đã Loại bỏ (như id_dau của Bước 4)."""
    lon = 0
    for x in cac_bang(td):
        for i in _id_cua(review.cac_id_review(x), ma):
            n = str(i).rsplit('#', 1)[-1]
            if n.isdigit():
                lon = max(lon, int(n))
    return lon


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
        if tm.is_dir() or (xem_bang and any(_id_cua(review.cac_id_review(x), ma) for x in cac_bang(td))):
            out[p] = tm.name if tm.is_dir() else ''
    return out


def _thu_muc_cu(dot):
    gio = datetime.now().strftime('%Y%m%d_%H%M%S')
    ten = f'_cu_{gio}'
    for n in range(2, 100):                               # hai lần trong cùng một giây: không dời đè
        if not (Path(dot) / ten).exists():
            break
        ten = f'_cu_{gio}-{n}'
    return Path(dot) / ten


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
            cua = set(_id_cua(review.cac_id_review(x), ma))
            if not cua:
                continue
            doi = {r['_id']: {'_trang_thai': review.STATUS_LOAI, **({} if r.get('_ghi_chu_kiem') else {'_ghi_chu': ghi_chu})}
                   for r in review.read_review(x) if r['_id'] in cua and r.get('_trang_thai') != review.STATUS_LOAI}
            if doi:
                review.update_review(x, doi, backup_dir=td['RA_SOAT_BACKUP'])
                so_dong += len(doi)
        cu = ''
        nguon = td['HO_SO'] / thu_muc if thu_muc else None
        hs = None
        if nguon is not None and nguon.is_dir():
            hs = next((d for d in (b4._doc_json(p) for p in sorted(nguon.glob('*.json')) if not p.name.startswith('_')) if isinstance(d, dict)), None)
            dich = _thu_muc_cu(td['DOT']) / 'ho_so'
            dich.mkdir(parents=True, exist_ok=True)
            os.replace(nguon, dich / thu_muc)
            cu = dich.parent.name
        mf_cu = b4._doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
        if isinstance(mf_cu, dict):
            lan = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'go_ho_so': ma, 'ly_do': ghi_chu}
            mf = b4.gop_manifest(mf_cu, [], [], phien, mf_cu.get('don_vi') or '', mf_cu.get('nguon') or '', mf_cu.get('moi_truong') or {},
                                 lan=lan, bo_ma={_khoa(ma)})
            mf['thu_muc'] = mf_cu.get('thu_muc') or str(td['HO_SO'])
            if mf_cu.get('loai'):
                mf['loai'] = mf_cu['loai']
            tk_cu = b4._doc_json(td['TONG_KET']) if td['TONG_KET'].exists() else None
            if isinstance(tk_cu, dict):
                entries = b4._tu_dict(mf['files'])
                luc = datetime.now()
                giu = {k: tk_cu[k] for k in ('don_vi', 'loai', 'ma_xa') if k in tk_cu}
                tk = b4.gop_tong_ket(tk_cu, phien, entries, ingest.group_by_ho_so(entries), [], {'ho_so': 0, **{k: 0 for k in b4.TRANG_KEYS}},
                                     tk_cu.get('moi_truong') or {}, luc, luc, {}, set(), lan, giu, hs_lam_lai=[hs] if hs else ())
                b4.ghi_json(td['TONG_KET'], tk)
            b4.ghi_json(td['MANIFEST'], mf)
        if hen_so and td['RA_SOAT'].exists():
            so_nen.bo().hen(phien, td['RA_SOAT'])
        out.append({'phien': phien, 'so_dong': so_dong, 'cu': cu})
    return out


def _thu_muc_da_chuyen(h, dd):
    """Thư mục của hồ sơ đã chuyển trong dau_vao/ho_so_quet/<thôn>/<Mã>/ (theo 'chuyen.dich' ghi lúc chuyển, không có thì theo thôn + mã)
    → Path đang có | None. Chỉ nhận đường dẫn đúng hai cấp dưới ho_so_quet."""
    cfg = paths.config
    goc = Path(dd['INPUT_HO_SO']).resolve()
    ung = []
    dich = (h.get('chuyen') or {}).get('dich') or ''
    if dich and dd.get('DIA_BAN_DIR'):
        ung.append(Path(dd['DIA_BAN_DIR']) / dich)
    try:
        ung.append(cfg.thu_muc_nguon_ocr(h.get('thon') or '', dd['INPUT_HO_SO']) / ingest.ten_thu_muc_ho_so(cfg.nfc(h.get('ma') or '')))
    except ValueError:
        pass
    for p in ung:
        r = p.resolve()
        if r.is_dir() and r.parent.parent == goc:
            return r
    return None


def thu_hoi_da_chuyen(h, dd, goc_vung_cho, luc=None):
    """Trang Tiếp nhận thu hồi hồ sơ đã chuyển (h: ho_so.json): dời thư mục của nó khỏi ho_so_quet vào vùng chờ
    tiep_nhan/_thu_hoi/<giờ>_<id>/<Mã>/ (cùng ổ, không xóa), rồi gỡ kết quả OCR của mã khỏi các phiên (go_ho_so — kể cả phiên ocr_<thôn>
    khi hồ sơ lỗi dở chưa có JSON); gỡ hỏng (bảng rà soát đang mở trong Excel…) thì trả thư mục về chỗ cũ và ném lại lỗi. → {'phien':
    [{'phien', 'so_dong', 'cu'}], 'thu_muc': nơi dời tới (tương đối địa bàn; '' khi thư mục quét không còn)}. Bên gọi đổi trạng thái
    ho_so.json sau đó (KhoTam.thu_hoi). PermissionError: file hồ sơ đang mở (chưa đổi gì) / bảng rà soát đang mở (đã trả thư mục về)."""
    from may_chu import kho_tam as KT
    cfg = paths.config
    luc = luc or datetime.now()
    ma = h.get('ma') or ''
    ghi_chu = f'Thu hồi ở trang Tiếp nhận hồ sơ {luc:%d/%m/%Y %H:%M} — hồ sơ được sửa / chụp lại rồi chuyển và OCR lại'
    try:
        them = [cfg.phien_ocr_cua(h.get('thon') or '')]
    except ValueError:
        them = []
    nguon = _thu_muc_da_chuyen(h, dd)
    dich = None
    if nguon is not None:
        dich = Path(goc_vung_cho) / KT.THU_MUC_THU_HOI / f'{luc:%Y%m%d_%H%M%S}_{h["id"]}' / nguon.name
        dich.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(nguon, dich)
        except OSError:
            _bo_rong(dich.parent)
            raise
    try:
        phien = go_ho_so(ma, dd, ghi_chu, phien_them=them) if ma else []
    except BaseException:                                  # kể cả SystemExit của review.read_review (bảng hỏng)
        if dich is not None:
            try:
                os.replace(dich, nguon)
            except OSError:
                pass
            _bo_rong(dich.parent)
        raise
    goc = dd.get('DIA_BAN_DIR')
    rel = '' if dich is None else str(dich.relative_to(goc)).replace('\\', '/') if goc else str(dich)
    return {'phien': phien, 'thu_muc': rel}


def _bo_rong(thu_muc):
    try:
        Path(thu_muc).rmdir()
    except OSError:
        pass
