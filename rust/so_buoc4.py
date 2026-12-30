"""So bản Rust (module `banin_loi`: rust/crates/loi buoc4 + toa_do, rust/crates/ocr) với bản Python của Bước 4 trên HỒ SƠ THẬT đã rà soát —
cổng GĐ5 của docs/ke-hoach-rust.md: tỷ lệ đúng từng trường không thấp hơn Python, thời gian mỗi trang không chậm hơn.

Bộ chuẩn: dòng "Đã kiểm" của bảng rà soát mỗi phiên (cách chấm của scripts/danh_gia_ocr.py: GCN C D E T U Z AA AE AF, người H J K L), dựng
trong bộ nhớ — không ghi data/chuan. Dữ liệu thật chỉ đọc tại chỗ (không chép ra đĩa, không ghi gì vào data), chỉ in số tổng hợp — không in
tên file, mã hồ sơ, chữ, số CCCD. Không gọi LLM: chữ OCR lấy từ JSON hồ sơ đã lưu (như --phan-tich-lai).

    BANIN_LOI_RUST_TEP=<banin_loi.dll> python -X utf8 rust/so_buoc4.py <gốc dự án có data/> [--dia-ban tinh/xa] [--phan doc,khung]
        [--so-ho-so 15] [--may cpu|cuda]

Phần:
  doc    đọc trường từ chữ đã OCR (`_doc_ho_so`: thẻ, GCN, ghép người, dòng, phân loại) mọi hồ sơ có dòng Đã kiểm: tỷ lệ đúng từng trường
         Python / Rust (Rust nhường → bản Python, như BANIN_BUOC4_RUST=1), số ô khác nhau giữa hai bản, ms mỗi trang.
  khung  tọa độ ô (Bước 4 `_province_frame`): dựng ảnh trang từ bản sao PDF (pypdfium2, chung), RapidOCR Python / Rust (`khung_dong`), khớp ô
         Python / Rust (`_gan_o`) với giá trị ĐÃ KIỂM của dòng: số ô có hộp, hộp trùng giữa hai bản, ms mỗi trang. --may cpu|cuda: một
         máy đọc mỗi tiến trình nên mỗi máy một lần chạy.
"""

import argparse
import copy
import importlib
import os
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]


def tham_so():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('goc', help='gốc dự án chứa data/ thật (chỉ đọc)')
    ap.add_argument('--dia-ban', default=None)
    ap.add_argument('--phan', default='doc,khung')
    ap.add_argument('--so-ho-so', type=int, default=15, help='số hồ sơ cho phần khung (bốc ngẫu nhiên, hạt 7)')
    ap.add_argument('--may', choices=('cpu', 'cuda'), default='cpu')
    return ap.parse_args()


A = tham_so()
for bien in ('BANIN_BUOC4_RUST', 'BANIN_OCR_RUST', 'BANIN_LOI_RUST'):
    os.environ.pop(bien, None)                                       # hai bản gọi thẳng bên dưới, không qua công tắc
os.environ['GTDD_DATA_ROOT'] = str(Path(A.goc).resolve())
sys.path[:0] = [str(GOC / 'scripts')]
sys.stdout.reconfigure(encoding='utf-8')

import config  # noqa: E402
import loi_rust  # noqa: E402
import ocr_rust  # noqa: E402

config.RAPIDOCR_GPU = A.may == 'cuda'
import danh_gia_ocr as DG  # noqa: E402
from ocr import extract, ingest, review, toa_do, validate  # noqa: E402

B4 = importlib.import_module('4_ocr_processor')
M = loi_rust.load()
if M is None or not hasattr(M, 'buoc4_doc_ho_so'):
    sys.exit('cần BANIN_LOI_RUST_TEP trỏ tới banin_loi đã dựng (cargo build --release -p banin_loi_py)')
NHUONG = (TypeError, UnicodeEncodeError, M.KhongChac, M.PanicException)
COT = DG.GCN_FIELDS + DG.PERSON_FIELDS


def nfc(s):
    import unicodedata
    return unicodedata.normalize('NFC', s or '')


def tai_lieu_tu_json(hs):
    """Như reparse_batch: PageRead dựng lại từ JSON hồ sơ."""
    tl = []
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
        tl.append(('GT' if doc['loai'] == 'GT' else 'GCN', doc['file'], pages))
    files = {'GCN': [d['file'] for d in hs['documents'] if d['loai'] == 'GCN'],
             'GT': [d['file'] for d in hs['documents'] if d['loai'] == 'GT'],
             '_gt_pages': sum(len(p) for loai, _, p in tl if loai == 'GT')}
    return tl, files


def json_doc(p):
    import json
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def bo_chuan():
    """[(thư mục phiên, đơn vị, {mã: chuẩn}, {mã: JSON}, {_id: dòng Đã kiểm})] — chỉ phiên có dòng Đã kiểm."""
    ra = []
    for d in sorted(Path(config.BATCH_DIR).iterdir()):
        bang = config.review_table(d)
        if not d.is_dir() or not bang.exists():
            continue
        try:
            dong = [r for r in review.read_review(bang) if r['_trang_thai'] == review.STATUS_DONE]
        except (SystemExit, Exception):  # noqa: BLE001 — bảng hỏng / mẫu cũ: bỏ phiên
            continue
        js = {p.parent.name: p for p in ingest.find_dossier_json(d)}
        chuan = {ma: c for ma, c in DG.rows_to_benchmark(dong).items() if ma in js}
        if chuan:
            don_vi = (json_doc(d / 'manifest.json') if (d / 'manifest.json').exists() else {}).get('don_vi')
            ra.append((d, don_vi, chuan, {ma: js[ma] for ma in chuan}, {r['_id']: r for r in dong if r.get('_id')}))
    return ra


def dong_cham(diem):
    return {k: (v['correct'], v['correct'] + v['wrong'] + v['missing']) for k, v in diem.items()}


# ---------------------------------------------------------------- đọc trường
def phan_doc(phien):
    py_fn = B4._read_dossier
    tong_py, tong_rs = Counter(), Counter()
    so_trang = nhuong = so_hs = 0
    t_py = t_rs = 0.0
    lech = Counter()
    for d, don_vi, chuan, js, _ in phien:
        validate.set_unit(don_vi)
        rows_py, rows_rs = [], []
        for ma, p in js.items():
            hs = json_doc(p)
            tl, files = tai_lieu_tu_json(hs)
            id_dau = hs.get('id_dau') or 1
            so_trang += sum(len(x[2]) for x in tl)
            so_hs += 1
            tl_py, tl_du = copy.deepcopy(tl), copy.deepcopy(tl)
            t = time.perf_counter()
            kq = py_fn(ma, tl_py, files, id_dau, False)
            t_py += time.perf_counter() - t
            t = time.perf_counter()
            try:
                from ocr import dia_chi
                rs = M.buoc4_doc_ho_so(ma, [tuple(x) for x in tl], files, id_dau, False, dia_chi.commune_code, dia_chi.two_levels,
                                       validate.sheet_conversion_table(), os.environ.get(validate.UNIT_ENV))
            except NHUONG:
                nhuong += 1
                rs = py_fn(ma, tl_du, files, id_dau, False)
            t_rs += time.perf_counter() - t
            import buoc4_rust
            lech.update(buoc4_rust.diff_record(kq, rs))
            rows_py += kq[3]
            rows_rs += rs[3]
        for rows, tong in ((rows_py, tong_py), (rows_rs, tong_rs)):
            for k, (dung, co) in dong_cham(DG.score(chuan, rows)[0]).items():
                tong[k, 'dung'] += dung
                tong[k, 'co'] += co
    validate.set_unit(None)
    print(f'\n## Đọc trường (chữ OCR đã lưu → dòng): {len(phien)} phiên, {so_hs} hồ sơ, {so_trang} trang; Rust nhường {nhuong} hồ sơ')
    print('| Trường | Đáp án | Python đúng | Rust đúng |')
    print('|---|---:|---:|---:|')
    for k in COT:
        n = tong_py[k, 'co']
        print(f"| {k} | {n} | {tong_py[k, 'dung']} ({100 * tong_py[k, 'dung'] / max(n, 1):.1f} %) | "
              f"{tong_rs[k, 'dung']} ({100 * tong_rs[k, 'dung'] / max(n, 1):.1f} %) |")
    tp, tr = sum(tong_py[k, 'dung'] for k in COT), sum(tong_rs[k, 'dung'] for k in COT)
    n = sum(tong_py[k, 'co'] for k in COT)
    print(f'| Tổng | {n} | {tp} ({100 * tp / max(n, 1):.2f} %) | {tr} ({100 * tr / max(n, 1):.2f} %) |')
    o = {k: v for k, v in lech.items() if k.startswith('o:')}
    print(f"Khác nhau giữa hai bản: {sum(o.values())} ô ({', '.join(f'{k[2:]} {v}' for k, v in sorted(o.items())) or 'không'}), "
          f"dòng thừa / thiếu {lech['dong']}, người {lech['nguoi']}, thẻ lẻ {lech['le']}, GCN {lech['gcn']}, vấn đề {lech['van_de']} hồ sơ")
    print(f'Thời gian mỗi trang (một luồng, gồm đổi dict): Python {1000 * t_py / max(so_trang, 1):.2f} ms → '
          f'Rust {1000 * t_rs / max(so_trang, 1):.2f} ms ({t_py / max(t_rs, 1e-9):.1f} lần)')


# ---------------------------------------------------------------- tọa độ ô
def hop_trung(a, b):
    return isinstance(a, list) and isinstance(b, list) and all(abs(float(x) - float(y)) <= 0.002 for x, y in zip(a, b))


def phan_khung(phien):
    ds = []
    for d, _, chuan, js, da in phien:
        for ma, p in js.items():
            hs = json_doc(p)
            pdf = {doc['file']: p.parent / doc['file'] for doc in hs['documents']}
            if all(f.exists() for f in pdf.values()) and any(r.get('_id') in da for r in hs['rows']):
                ds.append((p, pdf, da))
    random.Random(7).shuffle(ds)
    ds = ds[:A.so_ho_so]
    py_khung = getattr(toa_do.row_frames, '__wrapped__', toa_do.row_frames)
    rs_khung = ocr_rust.choose_frame_row(py_khung, m=M, mode='1', namespace=toa_do.row_frames.__globals__)
    py_gan = getattr(toa_do._assign_cells, '__wrapped__', toa_do._assign_cells)
    t = Counter()
    hop = Counter()
    so_trang = 0
    lech_dong = 0
    nap = False
    for p, pdf, da in ds:
        hs = json_doc(p)
        anh = []
        tt = time.perf_counter()
        for doc in hs['documents']:
            for pg in doc['pages']:
                anh.append((doc, pg, toa_do.pdf_page_image(pdf[doc['file']], pg['page'], int(pg.get('rotation') or 0))))
        t['dung_anh'] += time.perf_counter() - tt
        if not nap:                                         # nạp mô hình hai bên trước khi đo (khởi tạo ~1 s)
            py_khung(anh[0][2])
            rs_khung(anh[0][2])
            if not ocr_rust._reader.get('result'):
                sys.exit('không nạp được RapidOCR bản Rust (xem log loi_rust)')
            print(f"RapidOCR Rust: {ocr_rust._reader['result']}")
            nap = True
        trang_py, trang_rs = {}, {}
        for doc, pg, img in anh:
            for ten, f, tr in (('ocr_py', py_khung, trang_py), ('ocr_rs', rs_khung, trang_rs)):
                tt = time.perf_counter()
                k = f(img)
                t[ten] += time.perf_counter() - tt
                tr[(doc['file'], pg['page'])] = (doc.get('loai'), k)
            dl = ocr_rust.row_count(trang_py[(doc['file'], pg['page'])][1], trang_rs[(doc['file'], pg['page'])][1])
            lech_dong += dl
            so_trang += 1
        rows = []
        for r in hs['rows']:                                 # giá trị đã kiểm thay giá trị máy đọc, giữ trang nguồn của máy
            if r.get('_id') in da:
                x = {k: v for k, v in r.items() if k.startswith('_')}
                x.update({k: v for k, v in da[r['_id']].items() if not k.startswith('_') and k in COT})
                rows.append(x)
        for ten, f, tr in (('gan_py', py_gan, trang_py), ('gan_rs', None, trang_rs)):
            rr = copy.deepcopy(rows)
            tt = time.perf_counter()
            if f is not None:
                f(rr, tr, toa_do.NOT_FOUND_COLUMNS)
            else:
                try:
                    moi = M.buoc4_gan_o(rr, list(tr.items()), sorted(toa_do.NOT_FOUND_COLUMNS))
                    for r, src in zip(rr, moi):
                        r['_fields_src'] = src
                except NHUONG:
                    hop['nhuong'] += 1
                    py_gan(rr, tr, toa_do.NOT_FOUND_COLUMNS)
            t[ten] += time.perf_counter() - tt
            if ten == 'gan_py':
                kq_py = rr
            else:
                kq_rs = rr
        for a, b in zip(kq_py, kq_rs):
            for k in COT:
                if a.get(k) in ('', None):
                    continue
                ba = ((a.get('_fields_src') or {}).get(k) or {}).get('bbox')
                bb = ((b.get('_fields_src') or {}).get(k) or {}).get('bbox')
                hop[k, 'o'] += 1
                hop[k, 'py'] += bool(ba)
                hop[k, 'rs'] += bool(bb)
                hop[k, 'trung'] += (not ba and not bb) or hop_trung(ba, bb)
    may = toa_do.reader_machine() or '?'
    print(f'\n## Tọa độ ô ({A.may}; RapidOCR Python: {may}): {len(ds)} hồ sơ, {so_trang} trang; khớp ô Rust nhường {hop["nhuong"]} hồ sơ')
    print(f'Dòng RapidOCR lệch giữa hai bản (chữ khác, khung > 0,002, điểm > 0,01, thiếu / thừa): {lech_dong}')
    print('| Cột | Ô có giá trị | Có hộp Python | Có hộp Rust | Hộp trùng |')
    print('|---|---:|---:|---:|---:|')
    for k in COT:
        if hop[k, 'o']:
            print(f"| {k} | {hop[k, 'o']} | {hop[k, 'py']} | {hop[k, 'rs']} | {hop[k, 'trung']} |")
    n = sum(hop[k, 'o'] for k in COT)
    print(f"| Tổng | {n} | {sum(hop[k, 'py'] for k in COT)} | {sum(hop[k, 'rs'] for k in COT)} | {sum(hop[k, 'trung'] for k in COT)} |")
    ms = {k: 1000 * v / max(so_trang, 1) for k, v in t.items()}
    print(f"ms mỗi trang: dựng ảnh (chung) {ms['dung_anh']:.0f}; RapidOCR Python {ms['ocr_py']:.0f} → Rust {ms['ocr_rs']:.0f}; "
          f"khớp ô Python {ms['gan_py']:.2f} → Rust {ms['gan_rs']:.2f}; cả tọa độ ô Python {ms['dung_anh'] + ms['ocr_py'] + ms['gan_py']:.0f}"
          f" → Rust {ms['dung_anh'] + ms['ocr_rs'] + ms['gan_rs']:.0f}")


def main():
    db = A.dia_ban or config.choose_locality(config.DATA_ROOT)
    config.set_locality(db, root=config.DATA_ROOT, root_template=GOC)
    phien = bo_chuan()
    print(f'Bộ chuẩn: {len(phien)} phiên, {sum(len(c) for _, _, c, _, _ in phien)} hồ sơ, '
          f'{sum(len(da) for *_, da in phien)} dòng Đã kiểm')
    if 'doc' in A.phan:
        phan_doc(phien)
    if 'khung' in A.phan:
        phan_khung(phien)


if __name__ == '__main__':
    main()
