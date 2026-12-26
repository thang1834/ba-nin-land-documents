"""
Lưu vào hồ sơ → ghi THẲNG kết quả vào phiên đơn ĐKĐĐ ddk_<thôn> (11/11/2026, người dùng: đơn gõ ở trang Nhập đơn đăng ký đã chuẩn,
"không cần rà soát" — trước đó Lưu chỉ ghi hai PDF rồi Bước 4 --loai ddk OCR lại chính tờ đơn vừa in bằng LLM, vừa tốn vừa có thể sai).

Sau khi don_dang_ky.luu_ho_so ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/,
ghi_phien làm đúng những gì Bước 4 chế độ đơn ĐKĐĐ làm cho một hồ sơ (4_ocr_processor._hoan_tat_ho_so_ddk / _ket_qua_ddk /
ocr_don_dkdd [3] [4]) nhưng từ dữ liệu gõ thay vì văn bản OCR:
  - tiếp nhận bản sao PDF vào dot/ddk_<thôn>/ho_so/<Mã>/ (ingest.ingest_bo_sung — trang Rà soát / Bước 5 --xuat-ho-so đọc từ đây);
  - don = don_tu_form (cùng dạng don_dkdd.parse_don_pages, src None), persons = nguoi_tu_cccd (họ tên, số, ngày sinh, giới tính, địa chỉ
    từ mã QR trên thẻ do điện thoại đọc — may_chu/cccd.tach_qr; không có thẻ → [] và dòng ghi "thiếu CCCD" như Bước 4);
  - rows = don_dkdd.build_rows_don (mỗi thửa một dòng Biểu 01, C = CHUACOGIAY_…, AY Loại 5) + _id / _phan_loai, JSON <Mã>.json
    (loai_ho_so DDK, 'nguon': 'nhap_don' — Bước 4 ddk thấy JSON thì bỏ qua hồ sơ, không OCR lại; Ép chạy lại vẫn OCR được);
  - manifest.json + tong_ket.json của phiên gộp như Bước 4 (gop_manifest / gop_tong_ket của 4_ocr_processor);
  - nối dòng vào bảng rà soát của phiên (review.noi_review — chưa có bảng thì write_review) rồi đặt ngay "Đã kiểm" + ghi chú người kiểm
    GHI_CHU_NHAP_DON (review.update_review): Bước 5 xuất luôn, trang Rà soát hiện dòng đã kiểm, không bắt rà lại;
  - hẹn ghi sổ theo dõi ở nền (so_nen.bo().hen — như trang Rà soát sau mỗi lần lưu).
Mọi lỗi ở đây ném LoiGhiPhien (câu tiếng Việt): PDF đã nằm trong bieu_mau_da_ky nên Bước 4 ddk vẫn OCR được hồ sơ sau.
Chỉ chế độ máy (như Bước 4 ddk).
"""

from datetime import date, datetime
from pathlib import Path

from core import don_dang_ky as DD, paths, so_nen
from ocr import don_dkdd, ingest, review, validate
from ocr.extract import parse_area

GHI_CHU_NHAP_DON = 'Nhập từ trang Nhập đơn đăng ký (dữ liệu gõ, không OCR) — không cần rà soát'
NGUON = 'nhap_don'


class LoiGhiPhien(Exception):
    """Không ghi được kết quả vào phiên ddk_<thôn> (PDF trong bieu_mau_da_ky vẫn còn — Bước 4 chế độ OCR đơn ĐKĐĐ sẽ OCR hồ sơ)."""


def _f(raw, value=None):
    """Trường kiểu don_dkdd._field từ ô gõ (không có nguồn ảnh)."""
    return don_dkdd._field(raw, value, None)


def don_tu_form(mau, d):
    """Ô nhập của trang (dict sau nhap_don.chuan_bi) → dict cùng dạng don_dkdd.parse_don_pages: ho_ten, so_cccd, dia_chi_chu, dien_thoai,
    thoi_diem, so_luong_thua, ngay_ky (hôm nay), thua [{so_thua, so_to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}], trang 1,
    issues []. Mẫu nhiều thửa: mỗi dòng bảng có chữ một thửa; mẫu một thửa: ô thua / to …"""
    from core import don_dang_ky as DD
    g = DD._gon
    if mau == 'nnN':
        ds = [{'thua': g(t.get('thua')), 'to': g(t.get('to')), 'dia_chi': g(t.get('dia_chi')), 'dien_tich': g(t.get('dien_tich')),
               'loai_dat': g(t.get('loai_dat')), 'thoi_han': g(t.get('thoi_han')), 'nguon_goc': g(t.get('nguon_goc'))} for t in DD.cac_thua(d)]
        thoi_diem = ''
    else:
        ds = [{k: g(d.get(k2)) for k, k2 in (('thua', 'thua'), ('to', 'to'), ('dia_chi', 'dia_chi_thua'), ('dien_tich', 'dien_tich'),
                                              ('loai_dat', 'loai_dat'), ('thoi_han', 'thoi_han'), ('nguon_goc', 'nguon_goc'))}]
        thoi_diem = g(DD._thoi_diem(d.get('thoi_diem')))
    don = {'trang': 1, 'issues': [], 'thua': [],
           'ho_ten': _f(g(d.get('ho_ten')), g(d.get('ho_ten')).upper()), 'so_cccd': _f(g(d.get('cccd'))),
           'dia_chi_chu': _f(g(d.get('dia_chi'))), 'dien_thoai': _f(g(d.get('dien_thoai'))),
           'so_luong_thua': _f(str(len(ds)), len(ds)), 'ngay_ky': _f(DD.hom_nay().strftime('%d/%m/%Y')), 'thoi_diem': _f(thoi_diem)}
    for t in ds:
        don['thua'].append({'so_thua': _f(t['thua'], validate.so_to_thua(t['thua'])), 'so_to': _f(t['to'], validate.so_to_thua(t['to'])),
                            'dia_chi': _f(t['dia_chi']), 'dien_tich': _f(t['dien_tich'], parse_area(t['dien_tich'])),
                            'loai_dat': _f(t['loai_dat'], t['loai_dat'].upper()), 'thoi_han': _f(t['thoi_han']),
                            'nguon_goc': _f(t['nguon_goc'])})
    return don


def _ngay(s):
    """'15/10/1993' (mã QR) → date; khác → ''."""
    try:
        return datetime.strptime(str(s or '').strip(), '%d/%m/%Y').date()
    except ValueError:
        return ''


def nguoi_tu_cccd(cccd):
    """Kết quả đọc thẻ của điện thoại (phiên đơn, may_chu/cccd: so, ho_ten, ngay_sinh dd/mm/yyyy, gioi_tinh, dia_chi, nguon qr | chu)
    → persons cùng dạng extract.merge_cards cho don_dkdd.build_rows_don; không có số → []."""
    c = cccd or {}
    so = str(c.get('so') or '').strip()
    if not so:
        return []
    src = {'file': '', 'page': 0, 'bbox': None, 'conf': None, 'nguon': c.get('nguon') or ''}
    return [{'so_dinh_danh': so, 'so_dinh_danh_mat_truoc': so, 'loai_giay': 'CCCD',
             'ho_ten': {'raw': c.get('ho_ten') or '', 'value': ' '.join(str(c.get('ho_ten') or '').split()), 'src': src},
             'ngay_sinh': {'raw': c.get('ngay_sinh') or '', 'value': _ngay(c.get('ngay_sinh')), 'src': src},
             'gioi_tinh': {'raw': c.get('gioi_tinh') or '', 'value': ' '.join(str(c.get('gioi_tinh') or '').split()), 'src': src},
             'thuong_tru': {'raw': c.get('dia_chi') or '', 'value': ' '.join(str(c.get('dia_chi') or '').split()), 'src': src},
             'nguon': c.get('nguon') or '', 'issues': []}]


def dung_ho_so(ma, mau, d, cccd, ma_xa, files, so_path=None, id_dau=1):
    """→ (ho_so JSON như Bước 4 ddk, rows) từ dữ liệu gõ; files {'GCN': [tên], 'GT': [tên]}. so_path: sổ theo dõi để đối chiếu (None bỏ).
    id_dau: số của ID dòng đầu ('<Mã>#<id_dau>') — đơn đã lưu được sửa rồi lưu lại vào cùng phiên đánh số tiếp sau dòng cũ đã Loại bỏ
    (như hồ sơ OCR lại của Bước 4; JSON ghi 'id_dau' khi khác 1)."""
    don = don_tu_form(mau, d)
    persons = nguoi_tu_cccd(cccd)
    rows, issues = don_dkdd.build_rows_don(ma, don, persons, [], files, ma_xa, so_trang='nhập đơn')
    khop_so = don_dkdd.doi_chieu_so(rows, so_path) if so_path else 0
    for n, r in enumerate(rows, id_dau):
        r['_id'] = f'{ma}#{n}'
        r['_phan_loai'] = validate.classify(r)
    ho_so = {'ma_ho_so': ma, 'loai_ho_so': don_dkdd.LOAI_HO_SO, 'ma_xa': ma_xa, 'thu_muc_nguon': ingest.ten_thu_muc_ho_so(ma),
             'nguon': NGUON, 'documents': [], 'people': persons, 'certificate': None, 'don': don, 'rows': rows, 'issues': issues,
             'gt_orphans': [], 'khop_so': khop_so}
    if id_dau != 1:
        ho_so['id_dau'] = id_dau
    return ho_so, rows


def ghi_phien(ma, thon, dd, mau, d, cccd, hen_so=True):
    """Ghi kết quả của hồ sơ <Mã> (PDF đã nằm ở bieu_mau_da_ky/<thôn>/<Mã>/) vào phiên ddk_<thôn> của địa bàn dd (config.can_dia_ban()).
    → {'phien', 'so_dong', 'json' (đường dẫn tương đối địa bàn), 'ra_soat' (tên file)}. Lỗi → LoiGhiPhien."""
    import config
    from ocr import extract
    try:
        phien = config.phien_ddk_cua(thon)
        td = config.thu_muc_dot(phien)
        ma_xa = config.doc_ma_xa()
        nguon = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY'])
        ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        pdfs = sorted(p.name for p in (nguon / ten).glob('*.pdf'))
        if not pdfs:
            raise LoiGhiPhien(f'Thư mục hồ sơ {ten} không có PDF nào')
        td['DOT'].mkdir(parents=True, exist_ok=True)
        td['HO_SO'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_bo_sung(nguon, td['HO_SO'], [f'{ten}/{p}' for p in pdfs])
        groups = ingest.group_by_ho_so(entries)
        docs = groups.get(ma)
        if not docs:
            raise LoiGhiPhien('không tiếp nhận được PDF: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
        files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': 0}
        from core import go_phien
        ho_so, rows = dung_ho_so(ma, mau, d, cccd, ma_xa, files, so_path=dd.get('THEO_DOI_PATH'),
                                 id_dau=go_phien.so_dong_lon_nhat(ma, td) + 1)
        ho_so['documents'] = [{'file': e.ten_file, 'loai': e.loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten, 'pages': []}
                              for loai in ('GCN', 'GT') for e in docs[loai]]
        b4 = paths.load_script('4_ocr_processor')
        pages_dir = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma)
        pages_dir.mkdir(parents=True, exist_ok=True)
        json_path = pages_dir / f'{b4.safe_stem(ma)}.json'
        b4.ghi_json(json_path, review.sach_sau(extract.to_jsonable(ho_so)))
        # manifest + tong_ket gộp như Bước 4 [3]
        luc = datetime.now()
        mf_cu = b4._doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
        tk_cu = b4._doc_json(td['TONG_KET']) if td['TONG_KET'].exists() else None
        lan = {'thoi_gian': luc.isoformat(timespec='seconds'), 'loai': don_dkdd.LOAI_HO_SO, 'ho_so_moi': 1, 'ho_so_loi': 0,
               'da_ocr_bo_qua': 0, 'ghi_de': False, 'nguon': NGUON}
        env = (mf_cu or {}).get('moi_truong') or {'nguon': NGUON}
        mf = b4.gop_manifest(mf_cu, entries, [], phien, thon, nguon, env, lan=lan)
        mf['thu_muc'], mf['loai'] = str(td['HO_SO']), don_dkdd.LOAI_HO_SO
        entries_tat = b4._tu_dict(mf['files'])
        groups_tat = ingest.group_by_ho_so(entries_tat)
        stats = {'ho_so': 1, **{k: 0 for k in b4.TRANG_KEYS}}
        tk = b4.gop_tong_ket(tk_cu, phien, entries_tat, groups_tat, rows, stats, env, luc, luc, {}, {ma}, lan,
                             {'don_vi': thon, 'loai': don_dkdd.LOAI_HO_SO, 'ma_xa': ma_xa})
        b4.ghi_json(td['MANIFEST'], mf)
        b4.ghi_json(td['TONG_KET'], tk)
        # bảng rà soát [4]: nối dòng rồi đặt Đã kiểm ngay
        skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                    'canh_bao': ' | '.join(e.canh_bao)} for e in entries_tat if e.trang_thai != 'ok' or e.canh_bao]
        counts = {m: (len(g['GCN']), len(g['GT'])) for m, g in groups_tat.items()}
        bang = config.cac_bang_ra_soat(td['DOT'])
        if not bang:
            moi = config.bang_ra_soat(td['DOT'])                  # manifest vừa ghi: tên theo thôn của phiên
            review.write_review(moi, rows, skipped, counts)
            bang = [moi]
        else:
            for x in bang:
                review.noi_review(x, rows, skipped, counts, backup_dir=td['RA_SOAT_BACKUP'])
        for x in bang:
            review.update_review(x, {r['_id']: {'_trang_thai': review.STATUS_DA, '_ghi_chu': GHI_CHU_NHAP_DON} for r in rows},
                                 backup_dir=td['RA_SOAT_BACKUP'])
    except LoiGhiPhien:
        raise
    except (OSError, ValueError, KeyError, review.BangDaDoi) as e:
        raise LoiGhiPhien(str(e)) from e
    if hen_so:
        so_nen.bo().hen(phien, td['RA_SOAT'])
    goc = dd.get('DIA_BAN_DIR')
    return {'phien': phien, 'so_dong': len(rows), 'ra_soat': td['RA_SOAT'].name,
            'json': str(json_path.relative_to(goc)).replace('\\', '/') if goc else str(json_path)}


def bo_sung_gt(ma, thon, dd, cccd, hen_so=True):
    """Hồ sơ đã lưu thiếu CCCD, nay có "<Mã> - GT.pdf" (don_dang_ky.luu_gt — 11/11/2026 "bổ sung sau"): bản sao GT vào ho_so/<Mã>/, JSON
    thêm thẻ (people, documents) và dựng lại dòng từ `don` đã lưu (H/I/J/K/L theo thẻ, giữ ID dòng), manifest thêm file, bảng rà soát sửa
    H/I/J/K/L + ghi chú (vẫn Đã kiểm), hẹn ghi sổ. Hồ sơ không có JSON (Bước 4 OCR, hoặc lưu trước 11/11/2026) → chỉ bản sao PDF +
    manifest, trả 'json': False (người dùng Ép chạy lại Bước 4 nếu cần). → {'phien', 'so_dong', 'json': bool}. Lỗi → LoiGhiPhien."""
    import json
    import config
    from ocr import extract
    try:
        phien = config.phien_ddk_cua(thon)
        td = config.thu_muc_dot(phien)
        ma_xa = config.doc_ma_xa()
        nguon = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY'])
        ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        gt = f'{ten} - GT.pdf'
        if not (nguon / ten / gt).exists():
            raise LoiGhiPhien(f'Thư mục hồ sơ {ten} chưa có {gt}')
        td['HO_SO'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_bo_sung(nguon, td['HO_SO'], [f'{ten}/{gt}'])
        e_gt = next((e for e in entries if e.trang_thai == 'ok' and e.loai == 'GT'), None)
        if e_gt is None:
            raise LoiGhiPhien('không tiếp nhận được file CCCD: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
        b4 = paths.load_script('4_ocr_processor')
        mf_cu = b4._doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
        mf = b4.gop_manifest(mf_cu, entries, [], phien, thon, nguon, (mf_cu or {}).get('moi_truong') or {'nguon': NGUON})
        mf['thu_muc'], mf['loai'] = str(td['HO_SO']), don_dkdd.LOAI_HO_SO
        b4.ghi_json(td['MANIFEST'], mf)
        json_path = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma) / f'{b4.safe_stem(ma)}.json'
        if not json_path.exists():
            return {'phien': phien, 'so_dong': 0, 'json': False}
        hs = json.loads(json_path.read_text(encoding='utf-8'))
        persons = nguoi_tu_cccd(cccd)
        files = {'GCN': [x['file'] for x in hs.get('documents') or [] if x.get('loai') == 'GCN'], 'GT': [e_gt.ten_file], '_gt_pages': 0}
        rows, issues = don_dkdd.build_rows_don(ma, hs['don'], persons, [], files, ma_xa, so_trang='nhập đơn')
        cu = hs.get('rows') or []
        for n, r in enumerate(rows, 1):
            r['_id'] = cu[n - 1]['_id'] if n <= len(cu) and cu[n - 1].get('_id') else f'{ma}#{n}'
            r['_phan_loai'] = validate.classify(r)
        hs['documents'] = [x for x in hs.get('documents') or [] if x.get('loai') != 'GT'] + [
            {'file': e_gt.ten_file, 'loai': 'GT', 'sha256': e_gt.sha256, 'ghi_chu_ten': e_gt.ghi_chu_ten, 'pages': []}]
        hs.update({'people': persons, 'rows': rows, 'issues': issues, 'bo_sung_gt': datetime.now().isoformat(timespec='seconds')})
        b4.ghi_json(json_path, review.sach_sau(extract.to_jsonable(hs)))
        ghi_chu = f'{GHI_CHU_NHAP_DON} — CCCD bổ sung {DD.hom_nay().strftime("%d/%m/%Y")}'
        thay = {r['_id']: {c: r[c] for c in ('H', 'I', 'J', 'K', 'L')} | {'_trang_thai': review.STATUS_DA, '_ghi_chu': ghi_chu} for r in rows}
        for x in config.cac_bang_ra_soat(td['DOT']):
            co = set(review.cac_id_review(x))
            if any(i in co for i in thay):
                review.update_review(x, {i: v for i, v in thay.items() if i in co}, backup_dir=td['RA_SOAT_BACKUP'])
    except LoiGhiPhien:
        raise
    except (OSError, ValueError, KeyError, review.BangDaDoi) as e:
        raise LoiGhiPhien(str(e)) from e
    if hen_so:
        so_nen.bo().hen(phien, td['RA_SOAT'])
    return {'phien': phien, 'so_dong': len(rows), 'json': True}


def thay_don(ma, thon, dd):
    """Ký bù (core/ky_bu — 12/11/2026): "<Mã> - GCN.pdf" trong bieu_mau_da_ky/<thôn>/<Mã>/ vừa được thay bằng bản có chữ ký → chép đè
    bản sao trong ho_so/<Mã>/ của phiên ddk_<thôn> (bản chưa ký đã nằm trong _cu_ của sổ đơn), sửa sha / cỡ file của nó trong manifest
    và trong JSON hồ sơ (thêm 'ky_bu': giờ). Dòng báo cáo, bảng rà soát, sổ theo dõi không đổi. Không dùng config toàn cục cho đường dẫn
    (máy chủ tiếp nhận cũng gọi). → mã phiên, hoặc '' khi hồ sơ chưa có bản sao trong phiên (lưu PDF xong mà ghi phiên hỏng — Bước 4
    chế độ OCR đơn ĐKĐĐ sẽ tiếp nhận bản đã ký). Lỗi → LoiGhiPhien."""
    import json
    import os
    import shutil
    import config
    try:
        phien = config.phien_ddk_cua(thon)
        td = config.thu_muc_dot(phien, dd['DOT_DIR'])
        ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        gcn = f'{ten} - GCN.pdf'
        dich = td['HO_SO'] / ten / gcn
        if not dich.is_file():
            return ''
        tam = dich.with_name(f'.{gcn}.part')
        shutil.copy2(config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) / ten / gcn, tam)
        os.replace(tam, dich)
        moi = ingest.manifest_to_dicts(ingest.build_manifest(td['HO_SO'], chi=[dich.relative_to(td['HO_SO'])]))[0]
        luc = datetime.now().isoformat(timespec='seconds')
        if td['MANIFEST'].exists():
            mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
            def khoa(e):
                return (e.get('duong_dan') or '').replace('\\', '/').casefold(), e.get('ten_file') or ''
            mf['files'] = [moi if khoa(e) == khoa(moi) else e for e in mf.get('files') or []]
            mf['cap_nhat'] = luc
            config.ghi_json(td['MANIFEST'], mf)
        for f in (p for p in dich.parent.glob('*.json') if not p.name.startswith('_')):
            hs = json.loads(f.read_text(encoding='utf-8'))
            for x in hs.get('documents') or []:
                if x.get('file') == gcn:
                    x['sha256'] = moi['sha256']
            hs['ky_bu'] = luc
            config.ghi_json(f, hs)
    except (OSError, ValueError, KeyError, IndexError) as e:
        raise LoiGhiPhien(str(e)) from e
    return phien
