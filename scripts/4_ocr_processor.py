"""
Bước 4: Tiếp nhận batch PDF (ZIP hoặc thư mục), OCR và đối chiếu GT ↔ GCN thành dòng người–thửa.

Đầu vào : --source (thư mục PDF rời và/hoặc ZIP; PDF rời xử lý trước, rồi từng ZIP), tên file theo ocr/ingest.py.
          PDF có thể nằm trong thư mục con theo hồ sơ (Bước 0 --sap-xep: <Mã>/<Mã>-GCN.pdf); mã hồ sơ lấy theo tên file.
Đầu ra  : data/<tinh>/<phuong>/dot/<mã phiên>/ (mã phiên phải mới; --ghi-de thì kết quả OCR cũ được chuyển vào _cu_<thời gian>/, không xóa):
          ho_so/<Mã>/ (bản sao PDF + ảnh trang + <Mã>.json),
          manifest.json, tong_ket.json, ra_soat.xlsx
  manifest.json            từng file: hash, mã hồ sơ, loại, số trang, trạng thái, lý do bỏ qua
  ho_so/<Mã>/<stem>_p<n>.png  ảnh từng trang (để người rà soát đối chiếu)
  ho_so/<Mã>/<Mã>.json     dữ liệu trung gian có nguồn (documents + text OCR, people, certificate, rows, issues)
  ra_soat.xlsx             bảng rà soát cho người kiểm (ocr/review.py)
  tong_ket.json            thống kê: số trang theo engine, số dòng đủ C/D/I/J, môi trường

Chạy trên kho Drive (bộ chạy chay_tren_kho.py): bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat (đã có thì ra_soat_moi_<giờ>)
dựng thẳng trên kho bằng lớp bảng (ocr/review.tao_ra_soat_sheets), không ghi ra_soat.xlsx; ho_so/, manifest, tong_ket do bộ chạy
đẩy lên; nguồn được sắp ngay trên kho (kho/sap_xep.py); --ghi-de dời kết quả cũ ngay trên Drive vào dot/<mã>/_cu_<giờ>/
(kho/dieu_phoi.chuyen_ket_qua_cu — từ chối khi máy khác còn đang OCR hồ sơ của phiên). Nhiều máy cùng một phiên (--che-do, điều phối ở
kho/dieu_phoi.py):
  tiep-nhan  một máy: tiếp nhận PDF lên kho (ho_so/<Mã>/, manifest.json) + khung bảng rà soát chưa có dòng, không OCR
  ocr        mọi máy: nhận từng hồ sơ chưa máy nào xong, OCR trên máy này, đẩy kết quả lên ho_so/<Mã>/ và thêm dòng vào bảng rà
             soát ngay (người rà soát bắt đầu được luôn); --tham-gia = ocr + chờ tới khi mọi hồ sơ xong (nhận lại hồ sơ của máy treo)
             + máy xong cuối tự tổng hợp
  tong-hop   bảng rà soát đủ dòng, tong_ket.json cộng từ thống kê từng hồ sơ; còn hồ sơ chưa xong thì từ chối (--cho-phep-thieu)
  tat-ca     (mặc định) một máy làm hết như trên

Engine OCR (--engine, mặc định config.OCR_ENGINE):
  llm        Gemini/OpenAI qua config.LLM_PROVIDERS (9router cục bộ chuyển tiếp) — ảnh rời máy, người dùng đã
             xác nhận 22/10/2026; hết hạn mức/lỗi thì chuyển nhà cung cấp kế tiếp trong LLM_PROVIDERS (hiện một combo
             9router); hết nhà cung cấp thì trang ghi "chưa OCR" — Tesseract đang tắt, không dự phòng.
             Chỉ chạy ở máy có 9router (28/10/2026): trước khi nhận hồ sơ nào, chon_engine gọi GET <base_url>/models
             (llm_ocr.kiem_ket_noi, 3 s, không gửi ảnh); không có khóa hoặc không gọi được → dừng ✗ (Tesseract tắt).
             --skip-ocr và --che-do tiep-nhan / tong-hop không kiểm.
  tesseract  chỉ cục bộ, không gửi gì ra ngoài.
Mỗi hồ sơ là một việc độc lập → --workers N chạy song song (process_ho_so). Không sửa PDF nguồn. Một hồ sơ ném lỗi không dừng cả phiên
(tat-ca, 29/10/2026): dòng ✗, một dòng rà soát "Chưa OCR xong", tong_ket.json ghi 'ho_so_loi'; hồ sơ khác vẫn có bảng + tổng kết, thoát mã 1.
Tiến trình con bị ngắt (pool vỡ, mọi hồ sơ còn lại cùng rơi) ghi POOL_VO và khuyên giảm --workers thay vì sửa file PDF.

Cách chạy:
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source "data/bac_ninh/viet_yen/dau_vao/ho_so_quet/<bộ>" --engine llm --workers 4
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --phan-tich-lai      # phân tích lại từ text đã OCR, không OCR lại
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --chi-tao-ra-soat    # tạo lại bảng rà soát từ JSON; dựng tong_ket.json nếu thiếu và đủ JSON mọi hồ sơ
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source ... --ghi-de # phiên đã OCR: dọn kết quả cũ sang _cu_<thời gian>/ rồi OCR lại
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --che-do tiep-nhan --source kho:dau_vao/ho_so_quet/<bộ>
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --tham-gia --engine llm --workers 4   # mỗi máy
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --che-do tong-hop
  (--dia-ban <tinh>/<phuong> khi không dùng địa bàn mặc định trong data/cau_hinh.json; PDF rời trong nguồn được tự xếp
   vào <Mã>/ trước khi sao chép, tắt bằng --khong-sap-xep)
"""

import argparse
import functools
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import extract, ingest, llm_ocr, review, validate  # noqa: E402


safe_stem = ingest.safe_stem      # giữ tên cũ cho chỗ gọi trong script này


def ghi_json(path, obj):
    """Ghi manifest.json / tong_ket.json / ho_so/<Mã>/<Mã>.json qua <tên>.tmp rồi os.replace: ngắt giữa lúc ghi (đĩa đầy, mất điện,
    Dừng) không để lại file cụt — tong_ket.json cụt vẫn được coi là phiên đã xong, Bước 5 / --chi-tao-ra-soat vỡ JSONDecodeError (rà
    soát T8-202, 29/10/2026); JSON hồ sơ cụt mất văn bản OCR đã trả tiền LLM (RV-6)."""
    path = Path(path)
    tam = path.with_name(path.name + '.tmp')
    try:
        with open(tam, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(tam, path)
    except BaseException:
        tam.unlink(missing_ok=True)
        raise


def write_ra_soat(out_dir, all_rows, entries, groups, path=None, dung_lai=False):
    """Bảng rà soát sửa được cho người kiểm (ocr/review.py). → nơi ghi (đường dẫn file, hoặc mô tả Google Sheet trên kho).
    dung_lai: chỉ trên kho (ra_soat_tren_kho)."""
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries if e.trang_thai != 'ok' or e.canh_bao]
    counts = {ma: (len(d['GCN']), len(d['GT'])) for ma, d in groups.items()}
    import kho
    if kho.tren_kho():
        return ra_soat_tren_kho(out_dir, all_rows, skipped, counts, dung_lai)
    path = path or out_dir / 'ra_soat.xlsx'
    review.write_review(path, all_rows, skipped, counts)
    return path


def ra_soat_tren_kho(out_dir, rows, skipped, counts, dung_lai=False):
    """Bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat trên kho (đã có thì ra_soat_moi_<giờ>, không ghi đè bảng đang rà soát).
    dung_lai (tiếp nhận phiên nhiều máy, chưa có manifest trên kho): bảng ra_soat đã có là khung của lần tiếp nhận trước bị ngắt
    trước khi đẩy → dùng lại, chỉ dựng lại tab file bỏ qua / hồ sơ — các máy OCR thêm dòng vào đúng bảng ra_soat."""
    import kho
    from kho.loi import KhoLoi
    try:
        k, b = kho.mo_kho_bang()
        goc = f'{config.DIA_BAN}/dot/{Path(out_dir).name}'
        p = f'{goc}/ra_soat.xlsx'
        t = k.thong_tin(p)
        if t is not None and dung_lai:
            review.thay_tab_phu(b, t.id, skipped, counts)
            return f'Google Sheet {p} trên kho (dùng lại khung đã có, https://docs.google.com/spreadsheets/d/{t.id}/edit)'
        if t is not None:
            p = f'{goc}/ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        t = k.tao_sheet(p)
        review.tao_ra_soat_sheets(b, t.id, rows, skipped, counts)
    except KhoLoi as e:
        raise SystemExit(f'✗ Không tạo được bảng rà soát trên kho: {e}') from None
    return f'Google Sheet {p} trên kho (https://docs.google.com/spreadsheets/d/{t.id}/edit)'


def reparse_batch(batch_dir):
    """Phân tích lại từ văn bản đã OCR (không OCR lại, không gọi dịch vụ ngoài): ghi lại ho_so/*.json và tạo bảng
    rà soát mới (không ghi đè bảng cũ). Dùng khi parser đổi quy tắc. Bản phụ Tesseract (text_alt) dùng nếu đã lưu. Text đã lưu từ
    trước 28/10/2026 có thể còn dấu rời (NFD) → về NFC như Bước 4 hiện ghi."""
    all_rows = []

    def nfc(s):
        return unicodedata.normalize('NFC', s or '')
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
                                      text=nfc(pg.get('text')), mean_conf=pg.get('mean_conf') or 0.0)
                if pg.get('text_alt'):
                    pr.alt = extract.PageRead(file=doc['file'], page=pg['page'], image=pr.image, text=nfc(pg['text_alt']), status='ok')
                pr.text_focus = nfc(pg.get('text_focus'))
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
        ghi_json(p, extract.to_jsonable(hs))          # ngắt giữa lúc ghi: bản cũ (văn bản OCR) còn nguyên (RV-6)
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


def tong_ket(dot, entries, groups, rows, stats, env=None, t0=None, t1=None, ghi_chu='', ho_so_loi=None):
    """Nội dung tong_ket.json — một chỗ duy nhất cho cả chạy OCR và dựng lại (--chi-tao-ra-soat) để Bước 5 / tinh_trang đọc đủ khóa.
    ho_so_loi {mã: lỗi}: hồ sơ ném lỗi khi OCR (chế độ tat-ca) — ghi khóa 'ho_so_loi' để dựng lại bảng giữ dòng "Chưa OCR xong"."""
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
    if ho_so_loi:
        d['ho_so_loi'] = dict(ho_so_loi)
    return d


POOL_VO = 'BrokenProcessPool: tiến trình con bị ngắt (thiếu RAM / lỗi bản địa) — thường không phải lỗi file của hồ sơ này'


def _dong_ho_so_loi(ma, docs, loi):
    """Hồ sơ ném lỗi khi OCR (không có JSON): một dòng rà soát phân loại "Chưa OCR xong" (như trang chưa OCR, _loi_note) để người kiểm
    thấy hồ sơ trong bảng và Bước 5 không lặng lẽ bỏ nó. docs: {'GCN': [ManifestEntry], 'GT': [...]} của hồ sơ. loi = POOL_VO (pool
    vỡ: mọi hồ sơ còn chờ / đang chạy cùng rơi) thì khuyên giảm số hồ sơ song song thay vì sửa file."""
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': 0}
    rows, _ = validate.build_rows(ma, [], [], None, files)
    cach = ('giảm "Hồ sơ xử lý song song" (--workers) rồi chạy lại hồ sơ này với mã phiên mới' if loi == POOL_VO
            else 'sửa / xin lại file PDF rồi chạy lại hồ sơ này với mã phiên mới')
    for n, r in enumerate(rows, 1):
        r.update({'_id': f'{ma}#{n}', '_phan_loai': 'Chưa OCR xong', '_so_trang': '0 / 0',
                  '_issues': [f'CHƯA OCR XONG: lỗi khi xử lý hồ sơ ({loi[:160]}); {cach}']})
    return rows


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


def chuyen_ket_qua_cu_tren_kho(dot, cu):
    """--ghi-de trong bộ chạy kho: kết quả cũ nằm trên Drive (bộ chạy chỉ kéo manifest về để biết phiên đã OCR) → dời ngay trên Drive
    (kho/dieu_phoi.chuyen_ket_qua_cu), bỏ các bản vừa kéo về trên máy để lần đẩy sau tạo file mới. → (thư mục _cu_ trên kho, [tên đã dời])."""
    import kho
    from kho import dieu_phoi
    from kho.loi import KhoLoi
    try:
        k, _ = kho.mo_kho_bang()
        kq = dieu_phoi.chuyen_ket_qua_cu(k, dieu_phoi.Phien(config.DIA_BAN, dot))
    except KhoLoi as e:
        raise SystemExit(f'✗ --ghi-de trên kho: {e}') from None
    for x in cu:
        shutil.rmtree(x) if x.is_dir() else x.unlink()
    return kq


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
    review.khoi_phuc_ngay(rows)
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        files = json.load(f)['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_ho_so(entries)
    tk = batch_dir / 'tong_ket.json'
    try:                                      # hồ sơ lỗi khi OCR (không có JSON) ghi trong tổng kết: giữ dòng "Chưa OCR xong" của chúng
        ho_so_loi = (json.loads(tk.read_text(encoding='utf-8')).get('ho_so_loi') or {}) if tk.exists() else {}
    except (OSError, ValueError):
        ho_so_loi = {}
    co_json = {hs.get('ma_ho_so') for hs in hs_list}
    for ma, loi in ho_so_loi.items():
        if ma in groups and ma not in co_json:
            rows += _dong_ho_so_loi(ma, groups[ma], loi)
    target = batch_dir / 'ra_soat.xlsx'
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(batch_dir, rows, entries, groups, target)
    if not tk.exists():
        thieu = [ma for ma in groups if ma not in {hs.get('ma_ho_so') for hs in hs_list}]
        if thieu:
            print(f'   ⚠ Chưa có tong_ket.json và còn {len(thieu)} hồ sơ chưa OCR ({", ".join(thieu[:5])}{"…" if len(thieu) > 5 else ""}) '
                  '→ không dựng tổng kết: phiên vẫn "dở dang", chạy lại Bước 4 (Ép chạy lại) để OCR nốt')
        else:
            ghi_json(tk, tong_ket(batch_dir.name, entries, groups, rows, dem_trang_json(hs_list),
                                  ghi_chu='Dựng lại từ JSON hồ sơ (--chi-tao-ra-soat): không có thời gian OCR'))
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
    ghi_json(pages_dir / f'{safe_stem(ma)}.json', review.sach_sau(extract.to_jsonable(ho_so)))   # bỏ ký tự điều khiển ngay từ nguồn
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


CHE_DO = ('tat-ca', 'tiep-nhan', 'ocr', 'tong-hop')


def chon_engine(engine, env, kiem_mang=True):
    """Kiểm engine OCR của máy này (--engine) và in tình trạng; llm mà không có khóa hoặc (kiem_mang) không gọi được model
    (llm_ocr.kiem_ket_noi — máy không chạy 9router) thì lùi về Tesseract nếu đang bật, không thì dừng TRƯỚC khi nhận hồ sơ nào.
    → engine dùng (cũng ghi vào env['ocr_engine'])."""
    tess_on = getattr(config, 'TESSERACT_ENABLED', False)
    print('   Tesseract: ' + (f'{env["tesseract"] or "CHƯA CÀI"}; tessdata vie: {"có" if env["tessdata"] else "THIẾU"}' if tess_on
                             else 'đang tắt (config.TESSERACT_ENABLED = False) — không dự phòng, trang lỗi ghi "chưa OCR"'))
    if engine == 'tesseract' and not tess_on:
        raise SystemExit('✗ --engine tesseract: Tesseract đang tắt (config.TESSERACT_ENABLED = False); dùng --engine llm')
    if engine == 'llm':
        provs = llm_ocr.available_providers()
        loi = None if provs else 'không có khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env)'
        if provs and kiem_mang:
            ok, ly_do = llm_ocr.kiem_ket_noi(provs)
            loi = None if ok else f'máy này không gọi được model OCR ({ly_do})'
        if loi is None and not kiem_mang:         # --skip-ocr: không trang nào được gửi đi, cũng chưa kiểm 9router
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + ' — --skip-ocr: không OCR, không gửi ảnh ra ngoài (chỉ lập manifest + ảnh trang), chưa kiểm kết nối 9router')
        elif loi is None:
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + f' — ảnh giấy tờ được gửi ra ngoài máy; chờ tối đa {config.LLM_TIMEOUT:g} s/yêu cầu, dò hướng trang: {config.ROTATE_DETECT}'
                  + (', đọc lại dòng viết tay' if config.LLM_DOC_LAI_VIET_TAY else ''))
        elif tess_on:
            print(f'   ⚠ --engine llm nhưng {loi} → dùng Tesseract cục bộ')
            engine = 'tesseract'
        else:
            raise SystemExit(f'✗ --engine llm nhưng {loi}; Tesseract đang tắt. OCR chỉ chạy ở máy có 9router — chạy "OCR mới" / '
                             '"Tham gia" ở máy đó; máy này vẫn chạy được Tiếp nhận, Tổng hợp, Chỉ tạo lại bảng rà soát và rà soát')
    env['ocr_engine'] = engine
    if engine == 'tesseract' and (not env['tesseract'] or not env['tessdata']):
        print('   ⚠ Thiếu engine OCR: trang scan sẽ được ghi trạng thái "thieu_engine", không coi là đã đọc')
    return engine


def _in_tong_hop(kq):
    """Dòng tổng kết sau khi tổng hợp phiên nhiều máy (kq của kho/dieu_phoi.tong_hop)."""
    tk, thieu = kq['tong_ket'], kq['thieu']
    print('\n' + '=' * 80)
    print('✅ ĐÃ TỔNG HỢP PHIÊN NHIỀU MÁY' + (f' — CÒN {len(thieu)} HỒ SƠ CHƯA OCR' if thieu else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'   Hồ sơ xong {kq["xong"]}/{kq["ho_so"]}: ' + ', '.join(f'{m} {n}' for m, n in kq['theo_may'].items())
          + f'; thêm {kq["dong_them"]} dòng còn thiếu vào bảng rà soát')
    if thieu:
        print(f'   ⚠ Chưa OCR: {", ".join(thieu[:10])}{"…" if len(thieu) > 10 else ""}')
    if kq['mo_coi']:
        print(f'   ⚠ {len(kq["mo_coi"])} kết quả dở không máy nào nhận (máy treo trước khi ghi dấu) đã dời vào _xung_dot/')
    if kq['trung_id']:
        print(f'   ⚠ Bảng rà soát có ID dòng trùng ({", ".join(kq["trung_id"][:5])}) — xóa bớt dòng trùng trên Sheet')
    print(f'   Trang OK {tk["trang_ok"]} (LLM {tk["trang_llm"]}, Tesseract {tk["trang_tesseract"]}, text layer {tk["trang_text_layer"]}), '
          f'lỗi {tk["trang_loi"]}, thiếu engine {tk["trang_thieu_engine"]}' + (f'; CHƯA OCR {tk["trang_chua_ocr"]} trang' if tk['trang_chua_ocr'] else ''))
    print(f'   Dòng người–thửa: {tk["dong_sau_tach"]}; đủ C/D/I/J: {tk["du_CDIJ"]}; cần bổ sung: {tk["can_bo_sung"]}; '
          f'có vấn đề phải kiểm: {tk["dong_co_van_de"]}')
    print('=' * 80)


def tong_hop_tren_kho(dot, cho_phep_thieu=False):
    """--che-do tong-hop (bộ chạy giữ khóa phiên OCR): bảng rà soát đủ dòng, tong_ket.json — kho/dieu_phoi.tong_hop."""
    import kho
    from kho import dieu_phoi
    from kho.loi import KhoLoi
    print(f'\n[3] Tổng hợp phiên {dot} trên kho', flush=True)
    try:
        k, b = kho.mo_kho_bang()
        kq = dieu_phoi.tong_hop(k, b, dieu_phoi.Phien(config.DIA_BAN, dot), functools.partial(tong_ket, dot), cho_phep_thieu)
    except KhoLoi as e:
        raise SystemExit(f'✗ {e}') from None
    _in_tong_hop(kq)


def nhan_viec_tren_kho(dot, out_dir, engine, skip_ocr, workers, tham_gia):
    """--che-do ocr / --tham-gia: nhận từng hồ sơ chưa có dấu hoàn tất trên kho, OCR trên máy này (workers hồ sơ cùng lúc, mỗi hồ sơ
    một tiến trình như --workers của tat-ca), đẩy kết quả + thêm dòng bảng rà soát (kho/dieu_phoi). --tham-gia: chờ tới khi mọi hồ
    sơ xong rồi tổng hợp nếu chưa máy nào tổng hợp. → số hồ sơ lỗi trên máy này."""
    import kho
    from kho import dieu_phoi, khoa
    from kho.loi import KhoDangGiu, KhoLoi
    ph = dieu_phoi.Phien(config.DIA_BAN, dot)
    try:
        k, b = kho.mo_kho_bang()
        _, _, groups = dieu_phoi.doc_manifest(k, ph)
        print(f'\n[2] Nhận việc OCR phiên {dot} trên kho: {len(groups)} hồ sơ, đã xong {len(dieu_phoi.cac_dau(k, ph, groups))}; '
              f'máy {k.ai.may} ({k.ai.email})' + (f', {workers} hồ sơ cùng lúc' if workers > 1 else ''), flush=True)
        ket_noi = [(k, b)] + [kho.mo_kho_bang() for _ in range(workers - 1)]     # mỗi luồng một phiên HTTP
        out_dir.mkdir(parents=True, exist_ok=True)
        t0 = datetime.now()
        with (ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()) as pool:
            def ocr(ma):
                job = (ma, groups[ma], out_dir / 'ho_so', out_dir, skip_ocr, engine)
                return pool.submit(process_ho_so_star, job).result() if pool else process_ho_so(*job)
            dem = dieu_phoi.vong_nhan_viec(ket_noi, ph, groups, ocr, out_dir, cho_xong=tham_gia, them_tk={'engine': engine})
        con = sorted(set(groups) - set(dieu_phoi.cac_dau(k, ph, groups)))
        print(f'   ⏱ Máy này xong {dem["xong"]} hồ sơ trong {(datetime.now() - t0).total_seconds() / 60:.1f} phút'
              + (f'; {dem["thua"]} hồ sơ máy khác xong trước' if dem['thua'] else '')
              + (f'; ✗ {dem["loi"]} hồ sơ lỗi (dòng ✗ ở trên — máy khác hoặc lần chạy sau làm lại)' if dem['loi'] else ''), flush=True)
        if con:
            print(f'   Còn {len(con)}/{len(groups)} hồ sơ chưa xong (máy khác đang làm hoặc lỗi): {", ".join(con[:8])}'
                  + ('…' if len(con) > 8 else '') + '\n   Bước tiếp: khi mọi hồ sơ xong, Bước 4 --che-do tong-hop '
                  '(hoặc máy --tham-gia xong cuối tự tổng hợp)')
        elif not tham_gia:
            print('   Mọi hồ sơ đã OCR xong — bước tiếp: Bước 4 --che-do tong-hop')
        else:
            p = f'{ph.goc}/tong_ket.json'
            cu = json.loads(k.doc_bytes(p)) if k.thong_tin(p) is not None else {}
            if 'nhieu_may' in cu and not cu['nhieu_may'].get('thieu'):
                print('   Mọi hồ sơ đã OCR xong; phiên đã được tổng hợp (tong_ket.json trên kho)')
            else:
                try:
                    with khoa.GiuKhoa(k, ph.khoa_phien):
                        print(f'\n[3] Mọi hồ sơ đã OCR xong — máy {k.ai.may} tổng hợp phiên', flush=True)
                        _in_tong_hop(dieu_phoi.tong_hop(k, b, ph, functools.partial(tong_ket, dot)))
                except KhoDangGiu:
                    print('   Mọi hồ sơ đã OCR xong; máy khác đang tổng hợp phiên')
    except KhoLoi as e:
        raise SystemExit(f'✗ {e}') from None
    return dem['loi']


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
                        help='llm = qua 9router (config.LLM_PROVIDERS; Tesseract đang tắt, không có đường lùi); '
                             'tesseract = chỉ cục bộ, chỉ khi bật config.TESSERACT_ENABLED')
    parser.add_argument('--workers', type=int, default=1,
                        help='Số hồ sơ OCR song song (mỗi hồ sơ một việc; mặc định 1 khi chạy tay, giao diện mặc định = số nhân CPU); '
                             '9router báo 429 thì giảm')
    parser.add_argument('--chi-tao-ra-soat', action='store_true',
                        help='Không OCR lại; tạo lại ra_soat.xlsx từ JSON của batch đã có (không ghi đè bảng cũ)')
    parser.add_argument('--phan-tich-lai', action='store_true',
                        help='Không OCR lại; phân tích lại từ văn bản đã OCR trong JSON (sau khi sửa quy tắc), ghi lại ho_so/*.json và bảng rà soát mới')
    parser.add_argument('--che-do', choices=CHE_DO, default='tat-ca',
                        help='tat-ca = một máy làm hết (mặc định). Nhiều máy cùng phiên trên kho Drive (qua chay_tren_kho.py): '
                             'tiep-nhan = một máy tiếp nhận PDF lên kho + khung bảng rà soát; ocr = mỗi máy nhận từng hồ sơ chưa máy nào '
                             'xong; tong-hop = bảng rà soát đủ dòng + tong_ket.json')
    parser.add_argument('--tham-gia', action='store_true',
                        help='= --che-do ocr, chờ tới khi mọi hồ sơ xong (nhận lại hồ sơ của máy treo), máy xong cuối tự tổng hợp')
    parser.add_argument('--cho-phep-thieu', action='store_true',
                        help='Với --che-do tong-hop: tổng hợp cả khi còn hồ sơ chưa OCR (tong_ket.json ghi rõ phần thiếu)')
    args = parser.parse_args()
    config.ap_dung_dia_ban(args)
    td = config.thu_muc_dot(args.dot)
    che_do = 'ocr' if args.tham_gia else args.che_do

    print('=' * 80)
    print('BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT' + ('' if che_do == 'tat-ca' else f' — NHIỀU MÁY, CHẾ ĐỘ {che_do.upper()}'))
    print('=' * 80)
    print(f'   Địa bàn: {config.DIA_BAN} — phiên: {args.dot} → {td["DOT"]}')
    if args.tham_gia and args.che_do not in ('tat-ca', 'ocr'):
        raise SystemExit(f'✗ --tham-gia là --che-do ocr, không đi cùng --che-do {args.che_do}')
    if args.cho_phep_thieu and che_do != 'tong-hop':
        raise SystemExit('✗ --cho-phep-thieu chỉ dùng với --che-do tong-hop')
    if che_do != 'tat-ca':
        import kho
        if not kho.tren_kho():
            raise SystemExit(f'✗ --che-do {che_do}: phiên nhiều máy chỉ chạy trên kho Drive (qua scripts/chay_tren_kho.py)')
        if (args.ghi_de and che_do != 'tiep-nhan') or args.chi_tao_ra_soat or args.phan_tich_lai:
            raise SystemExit(f'✗ --che-do {che_do} không đi cùng --chi-tao-ra-soat / --phan-tich-lai'
                             + ('' if che_do == 'tiep-nhan' else ' / --ghi-de (chỉ tiep-nhan dọn được kết quả cũ)'))
    if args.chi_tao_ra_soat:
        target, n = rebuild_ra_soat(td['DOT'])
        print(f'✅ Đã tạo lại bảng rà soát {n} dòng: {target}')
        return
    if args.phan_tich_lai:
        target, n = reparse_batch(td['DOT'])
        print(f'✅ Đã phân tích lại từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
        m = re.search(r'ra_soat_moi_\d{8}_\d{6}\.xlsx', str(target))
        if m:                                        # rà soát T8-903: bảng cũ không đổi, Bước 5 mặc định vẫn đọc ra_soat.xlsx
            print(f'   ⚠ Bảng rà soát cũ giữ giá trị máy đọc cũ: Bước 5 chọn bảng {m.group(0)} (giao diện: ô Bảng rà soát; dòng lệnh: '
                  '--ra-soat ' + (f'"{target}"' if isinstance(target, Path) else m.group(0)) + ') — xuất trên bảng cũ thì ô máy đọc '
                  'mới khác bảng bị ghi "Người kiểm sửa" trong DoiChieu')
        return
    if che_do == 'tong-hop':
        tong_hop_tren_kho(args.dot, args.cho_phep_thieu)
        return
    env = ingest.quick_env_check()
    engine = args.engine if che_do == 'tiep-nhan' else chon_engine(args.engine, env, kiem_mang=not args.skip_ocr)   # tiếp nhận không OCR
    if che_do == 'ocr':
        if nhan_viec_tren_kho(args.dot, td['DOT'], engine, args.skip_ocr, max(1, args.workers), args.tham_gia):
            raise SystemExit(1)
        return

    if not args.source:
        raise SystemExit('✗ Thiếu --source')
    out_dir = td['DOT']
    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    cu = config.ket_qua_ocr_cu(td)                    # phan_loai/ (Bước 1), bieu_mau/ (Bước 3) cùng thư mục đợt → không tính
    import kho
    tren_kho = kho.tren_kho()                         # kết quả cũ nằm trên Drive, vùng tạm chỉ có manifest bộ chạy kéo về
    if cu and not args.ghi_de:
        raise SystemExit(f'✗ Đã có kết quả OCR cho phiên {args.dot} tại {td["DOT"]} ({", ".join(x.name for x in cu)}); '
                         'thêm --ghi-de (giao diện: "Ép chạy lại") để dọn sang _cu_<thời gian>/ và OCR lại, hoặc dùng mã phiên khác')
    if args.ghi_de and (cu or tren_kho):
        if source.is_file():                          # kiểm tra nguồn TRƯỚC khi đụng kết quả cũ
            loi_zip = ingest.check_zip(source)
            if loi_zip:
                raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(loi_zip))
        if tren_kho:
            cu_dir, da = chuyen_ket_qua_cu_tren_kho(args.dot, cu)
            if da:
                print(f'   ⚠ --ghi-de: kết quả OCR cũ trên kho ({", ".join(da)}) đã dời vào {cu_dir}/ — bỏ tay khi chắc không cần')
        else:
            try:
                cu_dir = chuyen_ket_qua_cu(td, cu)
            except OSError as e:
                raise SystemExit(f'✗ --ghi-de: {e}')
            print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in cu)}) đã chuyển vào {cu_dir.name}/ — xóa tay khi chắc không cần')

    if source.is_dir() and not args.khong_sap_xep:
        print(f'\n[0] Sắp xếp PDF rời trong {source} vào thư mục từng hồ sơ')
        from kho import sap_xep as kho_sap_xep
        from kho.loi import KhoLoi
        try:
            res, tren_kho = kho_sap_xep.sap_xep(source)       # trong bộ chạy kho: dời ngay trên kho Drive
        except KhoLoi as e:
            raise SystemExit(f'✗ Sắp xếp nguồn trên kho Drive: {e}') from None
        moved = [r for r in res if r[1] and not r[2]]
        for name, sub, note in res:
            print(f'   {"⚠" if note else "✓"} {name}' + (f' → {sub}/' if sub else '') + (f': {note}' if note else ''))
        print(f'   Đã chuyển {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ' if moved
              else '   Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)')
        if tren_kho and moved:
            print(f'   (dời ngay trên kho Drive: {tren_kho})')
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f'\n[1] Tiếp nhận {args.source} → {td["HO_SO"]} (mỗi hồ sơ một thư mục)')
    batch_dir, entries = ingest.ingest(source, td['HO_SO'])
    ghi_json(out_dir / 'manifest.json', {'batch_id': args.dot, 'dot': args.dot, 'dia_ban': config.DIA_BAN, 'nguon': str(args.source),
                                         'thu_muc': str(batch_dir), 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
                                         'moi_truong': env, 'files': ingest.manifest_to_dicts(entries)})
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
    if che_do == 'tiep-nhan':
        bang_ra_soat = write_ra_soat(out_dir, [], entries, groups, dung_lai=True)
        print('\n' + '=' * 80)
        print(f'✅ ĐÃ TIẾP NHẬN {len(groups)} hồ sơ — bộ chạy đẩy ho_so/<Mã>/*.pdf + manifest.json lên kho; bảng rà soát (chưa có dòng): '
              f'{bang_ra_soat}')
        print(f'   Bước tiếp: trên mỗi máy chạy Bước 4 --tham-gia --dot {args.dot} (mỗi máy nhận hồ sơ chưa ai làm, máy xong cuối tự '
              'tổng hợp); người rà soát bắt đầu được ngay khi từng hồ sơ xong')
        print('=' * 80)
        return

    workers = max(1, args.workers)
    print(f'\n[2] Đọc và OCR {len(groups)} hồ sơ' + (f' ({workers} tiến trình song song)' if workers > 1 else '') + '...')
    all_rows = []
    stats = {'ho_so': len(groups), 'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0,
             'trang_tesseract': 0, 'trang_het_han_muc': 0, 'trang_chua_ocr': 0}
    jobs = {ma: (ma, docs, batch_dir, out_dir, args.skip_ocr, engine) for ma, docs in groups.items()}
    ho_so_loi = {}                            # mã → lỗi: một hồ sơ lỗi không dừng cả phiên (như vong_nhan_viec của phiên nhiều máy)
    t0 = datetime.now()

    def _done(i, ma, rows, n_issues, st):
        giay = st.pop('giay', 0.0)
        for k, v in st.items():
            stats[k] += v
        all_rows.extend(rows)
        docs = groups[ma]
        print(f'   • [{i}/{len(groups)}] {ma}: GCN {len(docs["GCN"])} file, GT {len(docs["GT"])} file '
              f'→ {len(rows)} dòng người–thửa; vấn đề: {n_issues}  ({giay:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)

    def _loi(i, ma, e):
        ho_so_loi[ma] = POOL_VO if isinstance(e, BrokenProcessPool) else f'{type(e).__name__}: {e}'
        all_rows.extend(_dong_ho_so_loi(ma, groups[ma], ho_so_loi[ma]))
        print(f'   ✗ [{i}/{len(groups)}] {ma}: lỗi khi OCR — {ho_so_loi[ma]}', flush=True)

    if workers == 1:
        for i, (ma, job) in enumerate(jobs.items(), 1):
            try:
                kq = process_ho_so(*job)
            except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả phiên
                _loi(i, ma, e)
                continue
            _done(i, ma, *kq)
    else:                                     # hồ sơ nào xong in trước (as_completed), không chờ hồ sơ chậm nhất
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(process_ho_so_star, job): ma for ma, job in jobs.items()}
            for i, fut in enumerate(as_completed(futs), 1):
                try:
                    kq = fut.result()
                except Exception as e:  # noqa: BLE001 — như trên; tiến trình con bị ngắt → BrokenProcessPool cho mọi hồ sơ còn lại (_loi ghi POOL_VO)
                    _loi(i, futs[fut], e)
                    continue
                _done(i, futs[fut], *kq)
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

    summary = tong_ket(args.dot, entries, groups, all_rows, stats, env, t0, t1, ho_so_loi=ho_so_loi)
    ghi_json(out_dir / 'tong_ket.json', summary)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH OCR' + (f' — {len(ho_so_loi)} HỒ SƠ LỖI, CHƯA OCR' if ho_so_loi else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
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
    if ho_so_loi:                             # mã thoát 1 như --tham-gia khi có hồ sơ lỗi; kết quả các hồ sơ khác đã ghi đủ
        ds = list(ho_so_loi)
        roi = [m for m in ds if ho_so_loi[m] == POOL_VO]
        cach = 'Sửa / xin lại file PDF rồi chạy' if not roi else (
            f'{len(roi)} hồ sơ ({", ".join(roi[:8])}{"…" if len(roi) > 8 else ""}) rơi vì tiến trình con bị ngắt (thiếu RAM / lỗi bản địa, thường '
            'không phải lỗi file): giảm "Hồ sơ xử lý song song" (--workers)'
            + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(roi) < len(ds) else '') + '; rồi chạy')
        raise SystemExit(f'✗ {len(ds)} hồ sơ lỗi khi OCR ({", ".join(ds[:8])}{"…" if len(ds) > 8 else ""}) — xem dòng ✗ ở trên; bảng rà soát '
                         f'có một dòng "Chưa OCR xong" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {cach} '
                         'Bước 4 riêng các hồ sơ đó với mã phiên mới (đặt "Loại bỏ" cho dòng "Chưa OCR xong" ở phiên này)')


if __name__ == '__main__':
    main()
