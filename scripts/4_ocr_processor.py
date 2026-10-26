"""
Bước 4: Tiếp nhận batch PDF (ZIP hoặc thư mục), OCR và đối chiếu GT ↔ GCN thành dòng người–thửa.

Đầu vào : --source (thư mục PDF rời và/hoặc ZIP; PDF rời xử lý trước, rồi từng ZIP), tên file theo ocr/ingest.py.
          PDF có thể nằm trong thư mục con theo hồ sơ (Bước 0 --sap-xep: <Mã>/<Mã>-GCN.pdf); mã hồ sơ lấy theo tên file.
Đầu ra  : data/<tinh>/<phuong>/dot/<mã phiên>/ (mã phiên phải mới; --ghi-de thì kết quả OCR cũ được chuyển vào _cu_<thời gian>/, không xóa):
          ho_so/<Mã>/ (bản sao PDF + ảnh trang + <Mã>.json),
          manifest.json, tong_ket.json, ra_soat.xlsx
  manifest.json            từng file: hash, mã hồ sơ, loại, số trang, trạng thái, lý do bỏ qua
  pages/<file>_pN.png      ảnh từng trang (để người rà soát đối chiếu)
  ho_so/<mã>.json          dữ liệu trung gian có nguồn (documents + text OCR, people, certificate, rows, issues)
  ra_soat.xlsx             bảng rà soát cho người kiểm (ocr/review.py)
  tong_ket.json            thống kê: số trang theo engine, số dòng đủ C/D/I/J, môi trường

Chạy trên kho Drive (bộ chạy chay_tren_kho.py, một máy một phiên): bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat (đã có thì
ra_soat_moi_<giờ>) dựng thẳng trên kho bằng lớp bảng (ocr/review.tao_ra_soat_sheets), không ghi ra_soat.xlsx; ho_so/, manifest,
tong_ket do bộ chạy đẩy lên. --ghi-de trên kho chưa có (giai đoạn 4).

Engine OCR (--engine, mặc định config.OCR_ENGINE):
  llm        Gemini/OpenAI qua config.LLM_PROVIDERS (9router cục bộ chuyển tiếp) — ảnh rời máy, người dùng đã
             xác nhận 22/10/2026; hết hạn mức/lỗi thì chuyển nhà cung cấp kế tiếp, cuối cùng là Tesseract.
  tesseract  chỉ cục bộ, không gửi gì ra ngoài.
Mỗi hồ sơ là một việc độc lập → --workers N chạy song song (process_ho_so). Không sửa PDF nguồn.

Cách chạy:
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source "data/bac_ninh/viet_yen/dau_vao/ho_so_quet/<bộ>" --engine llm --workers 4
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --phan-tich-lai      # phân tích lại từ text đã OCR, không OCR lại
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --chi-tao-ra-soat    # tạo lại bảng rà soát từ JSON; dựng tong_ket.json nếu thiếu và đủ JSON mọi hồ sơ
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source ... --ghi-de # phiên đã OCR: dọn kết quả cũ sang _cu_<thời gian>/ rồi OCR lại
  (--dia-ban <tinh>/<phuong> khi không dùng địa bàn mặc định trong data/cau_hinh.json; PDF rời trong nguồn được tự xếp
   vào <Mã>/ trước khi sao chép, tắt bằng --khong-sap-xep)
"""

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import extract, ingest, llm_ocr, review, validate  # noqa: E402


safe_stem = ingest.safe_stem      # giữ tên cũ cho chỗ gọi trong script này


def write_ra_soat(out_dir, all_rows, entries, groups, path=None):
    """Bảng rà soát sửa được cho người kiểm (ocr/review.py). → nơi ghi (đường dẫn file, hoặc mô tả Google Sheet trên kho)."""
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries if e.trang_thai != 'ok' or e.canh_bao]
    counts = {ma: (len(d['GCN']), len(d['GT'])) for ma, d in groups.items()}
    import kho
    if kho.tren_kho():
        return ra_soat_tren_kho(out_dir, all_rows, skipped, counts)
    path = path or out_dir / 'ra_soat.xlsx'
    review.write_review(path, all_rows, skipped, counts)
    return path


def ra_soat_tren_kho(out_dir, rows, skipped, counts):
    """Bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat trên kho (đã có thì ra_soat_moi_<giờ>, không ghi đè bảng đang rà soát)."""
    import kho
    from kho.loi import KhoLoi
    try:
        k, b = kho.mo_kho_bang()
        goc = f'{config.DIA_BAN}/dot/{Path(out_dir).name}'
        p = f'{goc}/ra_soat.xlsx'
        if k.thong_tin(p) is not None:
            p = f'{goc}/ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        t = k.tao_sheet(p)
        review.tao_ra_soat_sheets(b, t.id, rows, skipped, counts)
    except KhoLoi as e:
        raise SystemExit(f'✗ Không tạo được bảng rà soát trên kho: {e}') from None
    return f'Google Sheet {p} trên kho (https://docs.google.com/spreadsheets/d/{t.id}/edit)'


def reparse_batch(batch_dir):
    """Phân tích lại từ văn bản đã OCR (không OCR lại, không gọi dịch vụ ngoài): ghi lại ho_so/*.json và tạo bảng
    rà soát mới (không ghi đè bảng cũ). Dùng khi parser đổi quy tắc. Bản phụ Tesseract (text_alt) dùng nếu đã lưu."""
    all_rows = []
    for p in ingest.tim_json_ho_so(batch_dir):
        with open(p, encoding='utf-8') as f:
            hs = json.load(f)
        ma = hs['ma_ho_so']
        gt_cards, gt_pages_n, cert = [], 0, None
        for doc in hs['documents']:
            pages = []
            for pg in doc['pages']:
                pr = extract.PageRead(file=doc['file'], page=pg['page'], image=pg.get('image', ''), rotation=pg.get('rotation', 0),
                                      engine=pg.get('engine', ''), status=pg.get('status', ''), error=pg.get('error', ''),
                                      text=pg.get('text') or '', mean_conf=pg.get('mean_conf') or 0.0)
                if pg.get('text_alt'):
                    pr.alt = extract.PageRead(file=doc['file'], page=pg['page'], image=pr.image, text=pg['text_alt'], status='ok')
                pr.text_focus = pg.get('text_focus') or ''
                pages.append(pr)
            if doc['loai'] == 'GT':
                gt_pages_n += len(pages)
                for pr in pages:
                    gt_cards += extract.parse_gt_page(pr)
            else:
                c = extract.parse_gcn_pages(pages, ma)
                if cert is None:
                    cert = c
                else:
                    for k in ('so_phat_hanh', 'so_vao_so', 'ngay_cap', 'chu', 'thua', 'dia_chi_thua', 'muc_dich',
                              'thoi_han', 'nguon_goc', 'bien_dong', 'trang', 'issues'):
                        cert[k] += c[k]
        persons, orphans = extract.merge_cards(gt_cards)
        files = {'GCN': [d['file'] for d in hs['documents'] if d['loai'] == 'GCN'],
                 'GT': [d['file'] for d in hs['documents'] if d['loai'] == 'GT'], '_gt_pages': gt_pages_n}
        rows, issues = validate.build_rows(ma, persons, orphans, cert, files)
        for n, r in enumerate(rows, 1):
            r['_id'] = f'{ma}#{n}'
            r['_phan_loai'] = validate.classify(r)
            r['_so_trang'] = f"{len(cert['trang']) if cert else 0} / {gt_pages_n}"
        _loi_note(hs['documents'], rows, issues)
        hs.update(people=persons, gt_orphans=orphans, certificate=cert, rows=rows, issues=issues)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(extract.to_jsonable(hs), f, ensure_ascii=False, indent=1)
        all_rows += rows
        print(f'   • {ma}: {len(rows)} dòng người–thửa; vấn đề: {len(issues)}')
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        files = json.load(f)['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_ho_so(entries)
    target = batch_dir / 'ra_soat.xlsx'
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(batch_dir, all_rows, entries, groups, target)
    return target, len(all_rows)


def tong_ket(dot, entries, groups, rows, stats, env=None, t0=None, t1=None, ghi_chu=''):
    """Nội dung tong_ket.json — một chỗ duy nhất cho cả chạy OCR và dựng lại (--chi-tao-ra-soat) để Bước 5 / tinh_trang đọc đủ khóa."""
    tt = [e.trang_thai for e in entries]
    d = {'batch_id': dot, 'dot': dot, 'dia_ban': config.DIA_BAN, 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
         'moi_truong': env or {}, 'pdf_hop_le': tt.count('ok'), 'pdf_bo_qua': tt.count('bo_qua'), 'pdf_loi': tt.count('loi'),
         'ho_so': len(groups), **{k: stats.get(k, 0) for k in TRANG_KEYS},
         'ho_so_du_gcn_gt': sum(1 for g in groups.values() if g['GCN'] and g['GT']),
         'ho_so_chi_gcn': sum(1 for g in groups.values() if g['GCN'] and not g['GT']),
         'ho_so_chi_gt': sum(1 for g in groups.values() if g['GT'] and not g['GCN']),
         'ocr_bat_dau': t0.isoformat(timespec='seconds') if t0 else '', 'ocr_ket_thuc': t1.isoformat(timespec='seconds') if t1 else '',
         'ocr_tong_giay': round((t1 - t0).total_seconds()) if t0 and t1 else 0,
         'dong_sau_tach': len(rows),
         'du_CDIJ': sum(1 for r in rows if r.get('_phan_loai') == 'Đủ C, D, I, J'),
         'can_bo_sung': sum(1 for r in rows if r.get('_phan_loai') != 'Đủ C, D, I, J'),
         'dong_co_van_de': sum(1 for r in rows if r.get('_issues'))}
    if ghi_chu:
        d['ghi_chu'] = ghi_chu
    return d


TRANG_KEYS = ('trang_ok', 'trang_loi', 'trang_thieu_engine', 'trang_text_layer', 'trang_llm', 'trang_tesseract', 'trang_het_han_muc', 'trang_chua_ocr')


def dem_trang_json(hs_list):
    """Thống kê trang (như lúc OCR) từ JSON hồ sơ đã có — cho tong_ket.json dựng lại."""
    st = {k: 0 for k in TRANG_KEYS}
    for hs in hs_list:
        for doc in hs.get('documents', []):
            for pg in doc.get('pages', []):
                status, engine, err = pg.get('status'), pg.get('engine') or '', pg.get('error') or ''
                st['trang_ok' if status == 'ok' else 'trang_thieu_engine' if status == 'thieu_engine' else 'trang_loi'] += 1
                if status == 'ok' and engine != 'text-layer':
                    st['trang_tesseract' if engine.startswith('tesseract') else 'trang_llm'] += 1
                if engine == 'text-layer':
                    st['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(err):
                    st['trang_het_han_muc'] += 1
                if status == 'loi':
                    st['trang_chua_ocr'] += 1
    return st


def chuyen_ket_qua_cu(td, cu):
    """--ghi-de: KHÔNG xóa — chuyển kết quả OCR cũ (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/ kể cả sao lưu rà soát)
    vào dot/<mã>/_cu_<thời gian>/ bằng os.replace (cùng ổ, tức thì). Chuyển dở (file đang mở trong Excel…) thì trả lại hết và ném OSError."""
    cu_dir = td['DOT'] / f'_cu_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    cu_dir.mkdir(parents=True, exist_ok=True)
    da = []
    try:
        for x in cu:
            os.replace(x, cu_dir / x.name)
            da.append(x)
    except OSError as e:
        for x in da:
            os.replace(cu_dir / x.name, x)
        try:
            cu_dir.rmdir()
        except OSError:
            pass
        raise OSError(f'không chuyển được {x.name}: {e} — đóng file đang mở (Excel?) rồi chạy lại; chưa đụng gì') from e
    return cu_dir


def rebuild_ra_soat(batch_dir):
    """Tạo lại bảng rà soát từ JSON đã có (không OCR lại); không ghi đè bảng đang có. Dựng tong_ket.json nếu thiếu và MỌI hồ sơ
    trong manifest đã có JSON (OCR ngắt trước khi ghi tổng kết); còn thiếu hồ sơ thì không dựng — đợt vẫn là "dở dang"."""
    rows, hs_list = [], []
    for p in ingest.tim_json_ho_so(batch_dir):
        with open(p, encoding='utf-8') as f:
            hs = json.load(f)
        hs_list.append(hs)
        for n, r in enumerate(hs['rows'], 1):
            r.setdefault('_id', f"{hs['ma_ho_so']}#{n}")
            rows.append(r)
    for r in rows:
        for k in ('D', 'J'):
            if isinstance(r.get(k), str) and len(r[k]) == 10:
                try:
                    r[k] = datetime.fromisoformat(r[k]).date()
                except ValueError:
                    pass
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        files = json.load(f)['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_ho_so(entries)
    target = batch_dir / 'ra_soat.xlsx'
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(batch_dir, rows, entries, groups, target)
    tk = batch_dir / 'tong_ket.json'
    if not tk.exists():
        thieu = [ma for ma in groups if ma not in {hs.get('ma_ho_so') for hs in hs_list}]
        if thieu:
            print(f'   ⚠ Chưa có tong_ket.json và còn {len(thieu)} hồ sơ chưa OCR ({", ".join(thieu[:5])}{"…" if len(thieu) > 5 else ""}) '
                  '→ không dựng tổng kết: phiên vẫn "dở dang", chạy lại Bước 4 (Ép chạy lại) để OCR nốt')
        else:
            with open(tk, 'w', encoding='utf-8') as f:
                json.dump(tong_ket(batch_dir.name, entries, groups, rows, dem_trang_json(hs_list),
                                   ghi_chu='Dựng lại từ JSON hồ sơ (--chi-tao-ra-soat): không có thời gian OCR'), f, ensure_ascii=False, indent=1)
            print(f'   ⚠ Chưa có tong_ket.json (OCR ngắt trước khi ghi) → đã dựng lại từ JSON của {len(groups)} hồ sơ: {tk}')
    return target, len(rows)


def process_ho_so(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
    """OCR và đối chiếu một hồ sơ; ảnh trang và <Mã>.json ghi vào ho_so/<Mã>/ (cạnh bản sao PDF). Trả về (rows, số vấn đề, thống kê trang).
    Hàm độc lập để chạy được trong tiến trình con (--workers)."""
    ho_so = {'ma_ho_so': ma, 'documents': [], 'people': [], 'certificate': None, 'rows': [], 'issues': []}
    stats = {'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0, 'trang_tesseract': 0,
             'trang_het_han_muc': 0, 'trang_chua_ocr': 0, 'giay': 0.0}
    t_start = time.time()
    gt_cards, gt_pages_n = [], 0
    cert = None
    pages_dir = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
    pages_dir.mkdir(parents=True, exist_ok=True)
    for loai in ('GCN', 'GT'):
        for e in docs[loai]:
            pdf = ho_so_dir / e.duong_dan
            if skip_ocr:
                rendered = extract.render_pdf(pdf, pages_dir)
                pages = [extract.PageRead(file=e.ten_file, page=p, image=img, width=w, height=h,
                                          status='thieu_engine', engine='none', error='bỏ qua OCR theo tham số')
                         for p, img, w, h in rendered]
            else:
                if loai == 'GCN':
                    pages = extract.read_pdf(pdf, pages_dir, lang=config.TESSERACT_LANG_GCN, alt_lang=config.TESSERACT_LANG_GCN_ALT, engine=engine)
                else:
                    pages = extract.read_pdf(pdf, pages_dir, lang=config.TESSERACT_LANG_GT, engine=engine)
            for pr in pages:
                stats['trang_ok' if pr.status == 'ok' else 'trang_thieu_engine' if pr.status == 'thieu_engine' else 'trang_loi'] += 1
                if pr.status == 'ok' and pr.engine != 'text-layer':
                    stats['trang_tesseract' if pr.engine.startswith('tesseract') else 'trang_llm'] += 1
                if pr.engine == 'text-layer':
                    stats['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(pr.error):
                    stats['trang_het_han_muc'] += 1
                    print(f'   ✗ {ma}: {e.ten_file} trang {pr.page} — 9router HẾT HẠN MỨC, trang chưa OCR', flush=True)
                elif pr.status == 'loi':
                    print(f'   ✗ {ma}: {e.ten_file} trang {pr.page} — chưa OCR: {(pr.error or "")[:90]}', flush=True)
                if pr.status == 'loi':
                    stats['trang_chua_ocr'] += 1
            ho_so['documents'].append({
                'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                'pages': [{'page': p.page, 'image': p.image, 'engine': p.engine, 'status': p.status,
                           'rotation': p.rotation, 'mean_conf': p.mean_conf, 'error': p.error, 'text': p.text,
                           'text_alt': p.alt.text if getattr(p, 'alt', None) else None,
                           'text_focus': getattr(p, 'text_focus', '') or None}
                          for p in pages],
            })
            if loai == 'GT':
                gt_pages_n += len(pages)
                for pr in pages:
                    gt_cards += extract.parse_gt_page(pr)
            else:
                c = extract.parse_gcn_pages(pages, ma)
                if cert is None:
                    cert = c
                else:   # nhiều file GCN cùng mã: gộp ứng viên, cảnh báo
                    for k in ('so_phat_hanh', 'so_vao_so', 'ngay_cap', 'chu', 'thua', 'dia_chi_thua', 'muc_dich',
                              'thoi_han', 'nguon_goc', 'bien_dong', 'trang', 'issues'):
                        cert[k] += c[k]
                    cert['issues'].append(f'Nhiều file GCN cùng mã ({e.ten_file}): đã gộp ứng viên, kiểm tra lại')
    persons, orphans = extract.merge_cards(gt_cards)
    ho_so['people'] = persons
    ho_so['gt_orphans'] = orphans
    ho_so['certificate'] = cert
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': gt_pages_n}
    rows, issues = validate.build_rows(ma, persons, orphans, cert, files)
    for n, r in enumerate(rows, 1):
        r['_id'] = f'{ma}#{n}'
        r['_phan_loai'] = validate.classify(r)
        r['_so_trang'] = f"{len(cert['trang']) if cert else 0} / {gt_pages_n}"
    _loi_note(ho_so['documents'], rows, issues)
    stats['giay'] = round(time.time() - t_start, 1)
    ho_so['rows'] = rows
    ho_so['issues'] = issues
    with open(pages_dir / f'{safe_stem(ma)}.json', 'w', encoding='utf-8') as f:
        json.dump(review.sach_sau(extract.to_jsonable(ho_so)), f, ensure_ascii=False, indent=1)   # bỏ ký tự điều khiển ngay từ nguồn
    return rows, len(issues), stats


def _loi_note(documents, rows, issues):
    """Trang không OCR được (hết hạn mức, hết giờ, lỗi nhà cung cấp) → ghi vào vấn đề hồ sơ và mọi dòng rà soát, phân loại
    "Chưa OCR xong" để người kiểm thấy ngay và chạy lại hồ sơ với mã đợt mới (Tesseract đang tắt, không có dự phòng)."""
    bad = [(d['file'], p['page'], p.get('error') or '') for d in documents for p in d['pages'] if p.get('status') != 'ok']
    if not bad:
        return
    quota = [f'{f} trang {n}' for f, n, e in bad if llm_ocr.is_quota_error(e)]
    other = [f'{f} trang {n} ({e[:60]})' for f, n, e in bad if not llm_ocr.is_quota_error(e)]
    msg = 'CHƯA OCR XONG: ' + ('9router hết hạn mức ở ' + ', '.join(quota) + '; ' if quota else '') \
          + ('không đọc được ' + ', '.join(other) + '; ' if other else '') + 'chạy lại hồ sơ này với mã phiên mới'
    issues.append(msg)
    for r in rows:
        r['_issues'].append(msg)
        r['_phan_loai'] = 'Chưa OCR xong'


def process_ho_so_star(job):
    return process_ho_so(*job)


def main():
    parser = argparse.ArgumentParser(description='Bước 4: tiếp nhận ZIP/thư mục, OCR, đối chiếu')
    parser.add_argument('--source', default=None, help='File .zip hoặc thư mục chứa PDF (bắt buộc trừ khi --chi-tao-ra-soat)')
    parser.add_argument('--dot', '--phien', '--batch-id', '--run-id', dest='dot', required=True, help='Mã phiên, ví dụ phien01_2026-10-21 (dùng chung Bước 1–5)')
    parser.add_argument('--ghi-de', action='store_true',
                        help='Chuyển kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) vào '
                             'dot/<mã>/_cu_<thời gian>/ rồi chạy lại; không xóa gì, không đụng phan_loai/ (Bước 1) và bieu_mau/ (Bước 3)')
    parser.add_argument('--khong-sap-xep', action='store_true',
                        help='Không di chuyển PDF rời trong thư mục nguồn vào <Mã>/ trước khi sao chép (mặc định có sắp xếp như Bước 0)')
    config.them_tham_so_dia_ban(parser)
    parser.add_argument('--skip-ocr', action='store_true', help='Chỉ lập manifest và render trang')
    parser.add_argument('--engine', choices=['llm', 'tesseract'], default=config.OCR_ENGINE,
                        help='llm = Gemini/OpenAI (Tesseract dự phòng); tesseract = chỉ cục bộ')
    parser.add_argument('--workers', type=int, default=1,
                        help='Số tiến trình OCR song song (mỗi hồ sơ một việc); máy 16 nhân nên dùng 6–8')
    parser.add_argument('--chi-tao-ra-soat', action='store_true',
                        help='Không OCR lại; tạo lại ra_soat.xlsx từ JSON của batch đã có (không ghi đè bảng cũ)')
    parser.add_argument('--phan-tich-lai', action='store_true',
                        help='Không OCR lại; phân tích lại từ văn bản đã OCR trong JSON (sau khi sửa quy tắc), ghi lại ho_so/*.json và bảng rà soát mới')
    args = parser.parse_args()
    config.ap_dung_dia_ban(args)
    td = config.thu_muc_dot(args.dot)

    print('=' * 80)
    print('BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT')
    print('=' * 80)
    print(f'   Địa bàn: {config.DIA_BAN} — phiên: {args.dot} → {td["DOT"]}')
    if args.chi_tao_ra_soat:
        target, n = rebuild_ra_soat(td['DOT'])
        print(f'✅ Đã tạo lại bảng rà soát {n} dòng: {target}')
        return
    if args.phan_tich_lai:
        target, n = reparse_batch(td['DOT'])
        print(f'✅ Đã phân tích lại từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
        return
    env = ingest.quick_env_check()
    tess_on = getattr(config, 'TESSERACT_ENABLED', False)
    print('   Tesseract: ' + (f'{env["tesseract"] or "CHƯA CÀI"}; tessdata vie: {"có" if env["tessdata"] else "THIẾU"}' if tess_on
                             else 'đang tắt (config.TESSERACT_ENABLED = False) — không dự phòng, trang lỗi ghi "chưa OCR"'))
    engine = args.engine
    if engine == 'tesseract' and not tess_on:
        raise SystemExit('✗ --engine tesseract: Tesseract đang tắt (config.TESSERACT_ENABLED = False); dùng --engine llm')
    if engine == 'llm':
        provs = llm_ocr.available_providers()
        if provs:
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + f' — ảnh giấy tờ được gửi ra ngoài máy; chờ tối đa {config.LLM_TIMEOUT:g} s/yêu cầu, dò hướng trang: {config.ROTATE_DETECT}'
                  + (', đọc lại dòng viết tay' if config.LLM_DOC_LAI_VIET_TAY else ''))
        elif tess_on:
            print('   ⚠ --engine llm nhưng không có khóa NINE_ROUTER_API_KEY → dùng Tesseract cục bộ')
            engine = 'tesseract'
        else:
            raise SystemExit('✗ --engine llm nhưng không có khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env); Tesseract đang tắt')
    env['ocr_engine'] = engine
    if engine == 'tesseract' and (not env['tesseract'] or not env['tessdata']):
        print('   ⚠ Thiếu engine OCR: trang scan sẽ được ghi trạng thái "thieu_engine", không coi là đã đọc')

    if not args.source:
        raise SystemExit('✗ Thiếu --source')
    out_dir = td['DOT']
    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    cu = config.ket_qua_ocr_cu(td)                    # phan_loai/ (Bước 1), bieu_mau/ (Bước 3) cùng thư mục đợt → không tính
    if cu:
        if not args.ghi_de:
            raise SystemExit(f'✗ Đã có kết quả OCR cho phiên {args.dot} tại {td["DOT"]} ({", ".join(x.name for x in cu)}); '
                             'thêm --ghi-de (giao diện: "Ép chạy lại") để dọn sang _cu_<thời gian>/ và OCR lại, hoặc dùng mã phiên khác')
        if source.is_file():                          # kiểm tra nguồn TRƯỚC khi đụng kết quả cũ
            loi_zip = ingest.check_zip(source)
            if loi_zip:
                raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(loi_zip))
        try:
            cu_dir = chuyen_ket_qua_cu(td, cu)
        except OSError as e:
            raise SystemExit(f'✗ --ghi-de: {e}')
        print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in cu)}) đã chuyển vào {cu_dir.name}/ — xóa tay khi chắc không cần')

    if source.is_dir() and not args.khong_sap_xep:
        print(f'\n[0] Sắp xếp PDF rời trong {source} vào thư mục từng hồ sơ')
        res = ingest.sap_xep_cay(source)
        moved = [r for r in res if r[1] and not r[2]]
        for name, sub, note in res:
            print(f'   {"⚠" if note else "✓"} {name}' + (f' → {sub}/' if sub else '') + (f': {note}' if note else ''))
        print(f'   Đã chuyển {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ' if moved
              else '   Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)')
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f'\n[1] Tiếp nhận {args.source} → {td["HO_SO"]} (mỗi hồ sơ một thư mục)')
    batch_dir, entries = ingest.ingest(source, td['HO_SO'])
    with open(out_dir / 'manifest.json', 'w', encoding='utf-8') as f:
        json.dump({'batch_id': args.dot, 'dot': args.dot, 'dia_ban': config.DIA_BAN, 'nguon': str(args.source), 'thu_muc': str(batch_dir),
                   'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'moi_truong': env,
                   'files': ingest.manifest_to_dicts(entries)}, f, ensure_ascii=False, indent=1)
    n_ok = sum(1 for e in entries if e.trang_thai == 'ok')
    n_skip = sum(1 for e in entries if e.trang_thai == 'bo_qua')
    n_err = sum(1 for e in entries if e.trang_thai == 'loi')
    groups = ingest.group_by_ho_so(entries)
    n_du = sum(1 for d in groups.values() if d['GCN'] and d['GT'])
    n_chi_gcn = sum(1 for d in groups.values() if d['GCN'] and not d['GT'])
    n_chi_gt = len(groups) - n_du - n_chi_gcn
    print(f'   PDF hợp lệ: {n_ok} → {len(groups)} hồ sơ ({n_du} đủ GCN+GT'
          + (f', {n_chi_gcn} chỉ có GCN' if n_chi_gcn else '') + (f', {n_chi_gt} chỉ có GT' if n_chi_gt else '')
          + f'); bỏ qua: {n_skip}; lỗi: {n_err}')
    for e in entries:
        if e.trang_thai != 'ok':
            print(f'   - [{e.trang_thai}] {e.ten_file}: {e.ly_do}')
        for w in e.canh_bao:
            print(f'   - [cảnh báo] {e.ten_file}: {w}')

    workers = max(1, args.workers)
    print(f'\n[2] Đọc và OCR {len(groups)} hồ sơ' + (f' ({workers} tiến trình song song)' if workers > 1 else '') + '...')
    all_rows = []
    stats = {'ho_so': len(groups), 'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0,
             'trang_tesseract': 0, 'trang_het_han_muc': 0, 'trang_chua_ocr': 0}
    jobs = {ma: (ma, docs, batch_dir, out_dir, args.skip_ocr, engine) for ma, docs in groups.items()}
    t0 = datetime.now()

    def _done(i, ma, rows, n_issues, st):
        giay = st.pop('giay', 0.0)
        for k, v in st.items():
            stats[k] += v
        all_rows.extend(rows)
        docs = groups[ma]
        print(f'   • [{i}/{len(groups)}] {ma}: GCN {len(docs["GCN"])} file, GT {len(docs["GT"])} file '
              f'→ {len(rows)} dòng người–thửa; vấn đề: {n_issues}  ({giay:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)

    if workers == 1:
        for i, (ma, job) in enumerate(jobs.items(), 1):
            _done(i, ma, *process_ho_so(*job))
    else:                                     # hồ sơ nào xong in trước (as_completed), không chờ hồ sơ chậm nhất
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(process_ho_so_star, job): ma for ma, job in jobs.items()}
            for i, fut in enumerate(as_completed(futs), 1):
                _done(i, futs[fut], *fut.result())
    all_rows.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    t1 = datetime.now()
    tong_giay = (t1 - t0).total_seconds()
    if groups:
        print(f'   ⏱ {len(groups)} hồ sơ trong {tong_giay / 60:.1f} phút — trung bình {tong_giay / len(groups):.0f} giây/hồ sơ '
              f'({workers} hồ sơ chạy cùng lúc)', flush=True)
    if stats['trang_het_han_muc']:
        print(f'\n✗ HẾT HẠN MỨC 9router: {stats["trang_het_han_muc"]} trang chưa OCR được.\n'
              '   Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại hoặc thêm model vào combo,\n'
              '   rồi chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới (bảng rà soát ghi rõ hồ sơ/trang bị ảnh hưởng).', flush=True)
    elif stats['trang_chua_ocr']:
        print(f'\n✗ {stats["trang_chua_ocr"]} trang chưa OCR được (hết giờ chờ / lỗi nhà cung cấp — xem dòng ✗ ở trên); '
              'các hồ sơ đó được phân loại "Chưa OCR xong": chạy lại với mã phiên mới.', flush=True)

    # Bảng rà soát sửa được + file bỏ qua
    bang_ra_soat = write_ra_soat(out_dir, all_rows, entries, groups)

    summary = tong_ket(args.dot, entries, groups, all_rows, stats, env, t0, t1)
    with open(out_dir / 'tong_ket.json', 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH OCR (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    print(f'   Bước tiếp: mở {bang_ra_soat} (hoặc trang Rà soát OCR), đối chiếu với ảnh trong ho_so/<Mã>/, sửa giá trị và đặt "Đã kiểm" cho từng dòng')
    print(f'⏱ Tổng thời gian OCR: {tong_giay / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}, {len(groups)} hồ sơ, {workers} hồ sơ chạy cùng lúc)')
    print(f'   PDF hợp lệ {n_ok} / bỏ qua {n_skip} / lỗi {n_err}; hồ sơ {len(groups)} ({n_du} đủ GCN+GT, {n_chi_gcn} chỉ GCN, {n_chi_gt} chỉ GT); '
          f'trang OK {stats["trang_ok"]} (LLM {stats["trang_llm"]}, Tesseract {stats["trang_tesseract"]}, text layer {stats["trang_text_layer"]}), lỗi {stats["trang_loi"]}, thiếu engine {stats["trang_thieu_engine"]}'
          + (f'; HẾT HẠN MỨC {stats["trang_het_han_muc"]} trang' if stats['trang_het_han_muc'] else '')
          + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang' if stats['trang_chua_ocr'] else ''))
    print(f'   Dòng người–thửa: {len(all_rows)}; đủ C/D/I/J: {summary["du_CDIJ"]}; cần bổ sung: {summary["can_bo_sung"]}; '
          f'có vấn đề phải kiểm: {summary["dong_co_van_de"]}')
    print('=' * 80)


if __name__ == '__main__':
    main()
