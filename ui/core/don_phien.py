"""
Lưu vào hồ sơ → ghi THẲNG kết quả vào phiên đơn ĐKĐĐ ddk_<thôn> (11/11/2026, người dùng: đơn gõ ở trang Nhập đơn đăng ký đã chuẩn,
"không cần rà soát" — trước đó Lưu chỉ ghi hai PDF rồi Bước 4 --loai ddk OCR lại chính tờ đơn vừa in bằng LLM, vừa tốn vừa có thể sai).

Sau khi don_dang_ky.save_dossier ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/,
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


def _field(raw, value=None):
    """Trường kiểu don_dkdd._field từ ô gõ (không có nguồn ảnh)."""
    return don_dkdd._field(raw, value, None)


def don_tu_form(mau, d):
    """Ô nhập của trang (dict sau nhap_don.chuan_bi) → dict cùng dạng don_dkdd.parse_don_pages: ho_ten, so_cccd, dia_chi_chu, dien_thoai,
    thoi_diem, so_luong_thua, ngay_ky (hôm nay), thua [{so_thua, so_to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}], trang 1,
    issues []. Mẫu nhiều thửa: mỗi dòng bảng có chữ một thửa; mẫu một thửa: ô thua / to …"""
    from core import don_dang_ky as DD
    g = DD._compact
    if mau == 'nnN':
        parcels = [{'thua': g(t.get('thua')), 'to': g(t.get('to')), 'dia_chi': g(t.get('dia_chi')), 'dien_tich': g(t.get('dien_tich')),
               'loai_dat': g(t.get('loai_dat')), 'thoi_han': g(t.get('thoi_han')), 'nguon_goc': g(t.get('nguon_goc'))} for t in DD.entered_parcels(d)]
        since = ''
    else:
        parcels = [{k: g(d.get(k2)) for k, k2 in (('thua', 'thua'), ('to', 'to'), ('dia_chi', 'dia_chi_thua'), ('dien_tich', 'dien_tich'),
                                              ('loai_dat', 'loai_dat'), ('thoi_han', 'thoi_han'), ('nguon_goc', 'nguon_goc'))}]
        since = g(DD._start_date_text(d.get('thoi_diem')))
    form = {'trang': 1, 'issues': [], 'thua': [],
           'ho_ten': _field(g(d.get('ho_ten')), g(d.get('ho_ten')).upper()), 'so_cccd': _field(g(d.get('cccd'))),
           'dia_chi_chu': _field(g(d.get('dia_chi'))), 'dien_thoai': _field(g(d.get('dien_thoai'))),
           'so_luong_thua': _field(str(len(parcels)), len(parcels)), 'ngay_ky': _field(DD.today().strftime('%d/%m/%Y')), 'thoi_diem': _field(since)}
    for t in parcels:
        form['thua'].append({'so_thua': _field(t['thua'], validate.so_to_thua(t['thua'])), 'so_to': _field(t['to'], validate.so_to_thua(t['to'])),
                            'dia_chi': _field(t['dia_chi']), 'dien_tich': _field(t['dien_tich'], parse_area(t['dien_tich'])),
                            'loai_dat': _field(t['loai_dat'], t['loai_dat'].upper()), 'thoi_han': _field(t['thoi_han']),
                            'nguon_goc': _field(t['nguon_goc'])})
    return form


def _parse_date(s):
    """'15/10/1993' (mã QR) → date; khác → ''."""
    try:
        return datetime.strptime(str(s or '').strip(), '%d/%m/%Y').date()
    except ValueError:
        return ''


def nguoi_tu_cccd(cccd):
    """Kết quả đọc thẻ của điện thoại (phiên đơn, may_chu/cccd: so, ho_ten, ngay_sinh dd/mm/yyyy, gioi_tinh, dia_chi, nguon qr | chu)
    → persons cùng dạng extract.merge_cards cho don_dkdd.build_rows_don; không có số → []."""
    c = cccd or {}
    number = str(c.get('so') or '').strip()
    if not number:
        return []
    source = {'file': '', 'page': 0, 'bbox': None, 'conf': None, 'nguon': c.get('nguon') or ''}
    return [{'so_dinh_danh': number, 'so_dinh_danh_mat_truoc': number, 'loai_giay': 'CCCD',
             'ho_ten': {'raw': c.get('ho_ten') or '', 'value': ' '.join(str(c.get('ho_ten') or '').split()), 'src': source},
             'ngay_sinh': {'raw': c.get('ngay_sinh') or '', 'value': _parse_date(c.get('ngay_sinh')), 'src': source},
             'gioi_tinh': {'raw': c.get('gioi_tinh') or '', 'value': ' '.join(str(c.get('gioi_tinh') or '').split()), 'src': source},
             'thuong_tru': {'raw': c.get('dia_chi') or '', 'value': ' '.join(str(c.get('dia_chi') or '').split()), 'src': source},
             'nguon': c.get('nguon') or '', 'issues': []}]


def dung_ho_so(ma, mau, d, cccd, commune_code, files, so_path=None, id_dau=1):
    """→ (ho_so JSON như Bước 4 ddk, rows) từ dữ liệu gõ; files {'GCN': [tên], 'GT': [tên]}. so_path: sổ theo dõi để đối chiếu (None bỏ).
    id_dau: số của ID dòng đầu ('<Mã>#<id_dau>') — đơn đã lưu được sửa rồi lưu lại vào cùng phiên đánh số tiếp sau dòng cũ đã Loại bỏ
    (như hồ sơ OCR lại của Bước 4; JSON ghi 'id_dau' khi khác 1)."""
    form = don_tu_form(mau, d)
    persons = nguoi_tu_cccd(cccd)
    rows, issues = don_dkdd.build_rows_don(ma, form, persons, [], files, commune_code, so_trang='nhập đơn')
    tracker_matches = don_dkdd.doi_chieu_so(rows, so_path) if so_path else 0
    for n, r in enumerate(rows, id_dau):
        r['_id'] = f'{ma}#{n}'
        r['_phan_loai'] = validate.classify(r)
    record = {'ma_ho_so': ma, 'loai_ho_so': don_dkdd.LOAI_HO_SO, 'ma_xa': commune_code, 'thu_muc_nguon': ingest.ten_thu_muc_ho_so(ma),
             'nguon': NGUON, 'documents': [], 'people': persons, 'certificate': None, 'don': form, 'rows': rows, 'issues': issues,
             'gt_orphans': [], 'khop_so': tracker_matches}
    if id_dau != 1:
        record['id_dau'] = id_dau
    return record, rows


def ghi_phien(ma, hamlet, locality, mau, d, cccd, hen_so=True):
    """Ghi kết quả của hồ sơ <Mã> (PDF đã nằm ở bieu_mau_da_ky/<thôn>/<Mã>/) vào phiên ddk_<thôn> của địa bàn dd (config.can_dia_ban()).
    → {'phien', 'so_dong', 'json' (đường dẫn tương đối địa bàn), 'ra_soat' (tên file)}. Lỗi → LoiGhiPhien."""
    import config
    from ocr import extract
    try:
        session = config.phien_ddk_cua(hamlet)
        batch = config.thu_muc_dot(session)
        commune_code = config.doc_ma_xa()
        source_dir = config.thu_muc_nguon_ddk(hamlet, locality['INPUT_BIEU_MAU_DA_KY'])
        folder = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        pdf_names = sorted(p.name for p in (source_dir / folder).glob('*.pdf'))
        if not pdf_names:
            raise LoiGhiPhien(f'Thư mục hồ sơ {folder} không có PDF nào')
        batch['DOT'].mkdir(parents=True, exist_ok=True)
        batch['HO_SO'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_bo_sung(source_dir, batch['HO_SO'], [f'{folder}/{p}' for p in pdf_names])
        groups = ingest.group_by_ho_so(entries)
        documents = groups.get(ma)
        if not documents:
            raise LoiGhiPhien('không tiếp nhận được PDF: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
        files = {'GCN': [e.ten_file for e in documents['GCN']], 'GT': [e.ten_file for e in documents['GT']], '_gt_pages': 0}
        from core import go_phien
        record, rows = dung_ho_so(ma, mau, d, cccd, commune_code, files, so_path=locality.get('THEO_DOI_PATH'),
                                 id_dau=go_phien.so_dong_lon_nhat(ma, batch) + 1)
        record['documents'] = [{'file': e.ten_file, 'loai': e.loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten, 'pages': []}
                              for loai in ('GCN', 'GT') for e in documents[loai]]
        b4 = paths.load_script('4_ocr_processor')
        result_dir = ingest.thu_muc_ho_so_ket_qua(batch['DOT'], ma)
        result_dir.mkdir(parents=True, exist_ok=True)
        json_path = result_dir / f'{b4.safe_stem(ma)}.json'
        b4.ghi_json(json_path, review.sach_sau(extract.to_jsonable(record)))
        # manifest + tong_ket gộp như Bước 4 [3]
        now = datetime.now()
        old_manifest = b4._doc_json(batch['MANIFEST']) if batch['MANIFEST'].exists() else None
        old_summary = b4._doc_json(batch['TONG_KET']) if batch['TONG_KET'].exists() else None
        run = {'thoi_gian': now.isoformat(timespec='seconds'), 'loai': don_dkdd.LOAI_HO_SO, 'ho_so_moi': 1, 'ho_so_loi': 0,
               'da_ocr_bo_qua': 0, 'ghi_de': False, 'nguon': NGUON}
        environment = (old_manifest or {}).get('moi_truong') or {'nguon': NGUON}
        manifest = b4.gop_manifest(old_manifest, entries, [], session, hamlet, source_dir, environment, lan=run)
        manifest['thu_muc'], manifest['loai'] = str(batch['HO_SO']), don_dkdd.LOAI_HO_SO
        all_entries = b4._tu_dict(manifest['files'])
        all_groups = ingest.group_by_ho_so(all_entries)
        stats = {'ho_so': 1, **{k: 0 for k in b4.TRANG_KEYS}}
        summary = b4.gop_tong_ket(old_summary, session, all_entries, all_groups, rows, stats, environment, now, now, {}, {ma}, run,
                             {'don_vi': hamlet, 'loai': don_dkdd.LOAI_HO_SO, 'ma_xa': commune_code})
        b4.ghi_json(batch['MANIFEST'], manifest)
        b4.ghi_json(batch['TONG_KET'], summary)
        # bảng rà soát [4]: nối dòng rồi đặt Đã kiểm ngay
        skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                    'canh_bao': ' | '.join(e.canh_bao)} for e in all_entries if e.trang_thai != 'ok' or e.canh_bao]
        counts = {m: (len(g['GCN']), len(g['GT'])) for m, g in all_groups.items()}
        tables = config.cac_bang_ra_soat(batch['DOT'])
        if not tables:
            new_entry = config.bang_ra_soat(batch['DOT'])                  # manifest vừa ghi: tên theo thôn của phiên
            review.write_review(new_entry, rows, skipped, counts)
            tables = [new_entry]
        else:
            for x in tables:
                review.noi_review(x, rows, skipped, counts, backup_dir=batch['RA_SOAT_BACKUP'])
        for x in tables:
            review.update_review(x, {r['_id']: {'_trang_thai': review.STATUS_DA, '_ghi_chu': GHI_CHU_NHAP_DON} for r in rows},
                                 backup_dir=batch['RA_SOAT_BACKUP'])
    except LoiGhiPhien:
        raise
    except (OSError, ValueError, KeyError, review.BangDaDoi) as e:
        raise LoiGhiPhien(str(e)) from e
    if hen_so:
        so_nen.bo().hen(session, batch['RA_SOAT'])
    root = locality.get('DIA_BAN_DIR')
    return {'phien': session, 'so_dong': len(rows), 'ra_soat': batch['RA_SOAT'].name,
            'json': str(json_path.relative_to(root)).replace('\\', '/') if root else str(json_path)}


def bo_sung_gt(ma, hamlet, locality, cccd, hen_so=True):
    """Hồ sơ đã lưu thiếu CCCD, nay có "<Mã> - GT.pdf" (don_dang_ky.save_id_card — 11/11/2026 "bổ sung sau"): bản sao GT vào ho_so/<Mã>/, JSON
    thêm thẻ (people, documents) và dựng lại dòng từ `don` đã lưu (H/I/J/K/L theo thẻ, giữ ID dòng), manifest thêm file, bảng rà soát sửa
    H/I/J/K/L + ghi chú (vẫn Đã kiểm), hẹn ghi sổ. Hồ sơ không có JSON (Bước 4 OCR, hoặc lưu trước 11/11/2026) → chỉ bản sao PDF +
    manifest, trả 'json': False (người dùng Ép chạy lại Bước 4 nếu cần). → {'phien', 'so_dong', 'json': bool}. Lỗi → LoiGhiPhien."""
    import json
    import config
    from ocr import extract
    try:
        session = config.phien_ddk_cua(hamlet)
        batch = config.thu_muc_dot(session)
        commune_code = config.doc_ma_xa()
        source_dir = config.thu_muc_nguon_ddk(hamlet, locality['INPUT_BIEU_MAU_DA_KY'])
        folder = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        gt = f'{folder} - GT.pdf'
        if not (source_dir / folder / gt).exists():
            raise LoiGhiPhien(f'Thư mục hồ sơ {folder} chưa có {gt}')
        batch['HO_SO'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_bo_sung(source_dir, batch['HO_SO'], [f'{folder}/{gt}'])
        card_entry = next((e for e in entries if e.trang_thai == 'ok' and e.loai == 'GT'), None)
        if card_entry is None:
            raise LoiGhiPhien('không tiếp nhận được file CCCD: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
        b4 = paths.load_script('4_ocr_processor')
        old_manifest = b4._doc_json(batch['MANIFEST']) if batch['MANIFEST'].exists() else None
        manifest = b4.gop_manifest(old_manifest, entries, [], session, hamlet, source_dir, (old_manifest or {}).get('moi_truong') or {'nguon': NGUON})
        manifest['thu_muc'], manifest['loai'] = str(batch['HO_SO']), don_dkdd.LOAI_HO_SO
        b4.ghi_json(batch['MANIFEST'], manifest)
        json_path = ingest.thu_muc_ho_so_ket_qua(batch['DOT'], ma) / f'{b4.safe_stem(ma)}.json'
        if not json_path.exists():
            return {'phien': session, 'so_dong': 0, 'json': False}
        record = json.loads(json_path.read_text(encoding='utf-8'))
        persons = nguoi_tu_cccd(cccd)
        files = {'GCN': [x['file'] for x in record.get('documents') or [] if x.get('loai') == 'GCN'], 'GT': [card_entry.ten_file], '_gt_pages': 0}
        rows, issues = don_dkdd.build_rows_don(ma, record['don'], persons, [], files, commune_code, so_trang='nhập đơn')
        old_rows = record.get('rows') or []
        for n, r in enumerate(rows, 1):
            r['_id'] = old_rows[n - 1]['_id'] if n <= len(old_rows) and old_rows[n - 1].get('_id') else f'{ma}#{n}'
            r['_phan_loai'] = validate.classify(r)
        record['documents'] = [x for x in record.get('documents') or [] if x.get('loai') != 'GT'] + [
            {'file': card_entry.ten_file, 'loai': 'GT', 'sha256': card_entry.sha256, 'ghi_chu_ten': card_entry.ghi_chu_ten, 'pages': []}]
        record.update({'people': persons, 'rows': rows, 'issues': issues, 'bo_sung_gt': datetime.now().isoformat(timespec='seconds')})
        b4.ghi_json(json_path, review.sach_sau(extract.to_jsonable(record)))
        note = f'{GHI_CHU_NHAP_DON} — CCCD bổ sung {DD.today().strftime("%d/%m/%Y")}'
        changes = {r['_id']: {c: r[c] for c in ('H', 'I', 'J', 'K', 'L')} | {'_trang_thai': review.STATUS_DA, '_ghi_chu': note} for r in rows}
        for x in config.cac_bang_ra_soat(batch['DOT']):
            co = set(review.cac_id_review(x))
            if any(i in co for i in changes):
                review.update_review(x, {i: v for i, v in changes.items() if i in co}, backup_dir=batch['RA_SOAT_BACKUP'])
    except LoiGhiPhien:
        raise
    except (OSError, ValueError, KeyError, review.BangDaDoi) as e:
        raise LoiGhiPhien(str(e)) from e
    if hen_so:
        so_nen.bo().hen(session, batch['RA_SOAT'])
    return {'phien': session, 'so_dong': len(rows), 'json': True}


def thay_don(ma, hamlet, locality):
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
        session = config.phien_ddk_cua(hamlet)
        batch = config.thu_muc_dot(session, locality['DOT_DIR'])
        folder = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        certificate = f'{folder} - GCN.pdf'
        destination = batch['HO_SO'] / folder / certificate
        if not destination.is_file():
            return ''
        temp = destination.with_name(f'.{certificate}.part')
        shutil.copy2(config.thu_muc_nguon_ddk(hamlet, locality['INPUT_BIEU_MAU_DA_KY']) / folder / certificate, temp)
        os.replace(temp, destination)
        new_entry = ingest.manifest_to_dicts(ingest.build_manifest(batch['HO_SO'], chi=[destination.relative_to(batch['HO_SO'])]))[0]
        now = datetime.now().isoformat(timespec='seconds')
        if batch['MANIFEST'].exists():
            manifest = json.loads(batch['MANIFEST'].read_text(encoding='utf-8'))
            def key(e):
                return (e.get('duong_dan') or '').replace('\\', '/').casefold(), e.get('ten_file') or ''
            manifest['files'] = [new_entry if key(e) == key(new_entry) else e for e in manifest.get('files') or []]
            manifest['cap_nhat'] = now
            config.ghi_json(batch['MANIFEST'], manifest)
        for f in (p for p in destination.parent.glob('*.json') if not p.name.startswith('_')):
            record = json.loads(f.read_text(encoding='utf-8'))
            for x in record.get('documents') or []:
                if x.get('file') == certificate:
                    x['sha256'] = new_entry['sha256']
            record['ky_bu'] = now
            config.ghi_json(f, record)
    except (OSError, ValueError, KeyError, IndexError) as e:
        raise LoiGhiPhien(str(e)) from e
    return session
