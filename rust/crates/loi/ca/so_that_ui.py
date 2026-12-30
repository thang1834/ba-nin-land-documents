"""So bản Python và module Rust của các hàm `ui/core` (ca_ui.py) trên dữ liệu thật của một địa bàn — chỉ đọc, chỉ in tên hàm và số đếm.

    python -X utf8 rust/crates/loi/ca/so_that_ui.py <thư mục data> <tỉnh/xã> <file .dll / .so> [ra_soat,so,ban_do,tien_do,don]

Không in giá trị nào của hồ sơ (họ tên, CCCD), không ghi gì vào thư mục data. Mỗi lời gọi: chạy bản Python trên bản sao tham số, chạy bản Rust,
so kết quả đã mã hóa (cả kiểu: 1 khác 1.0). Bản Rust nhường (KhongChac, TypeError) thì tính riêng. Thời gian là tổng của mọi lời gọi mỗi bản.
"""

import importlib.machinery
import importlib.util
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

DAY = Path(__file__).resolve().parent
sys.path.insert(0, str(DAY))
import ca as C  # noqa: E402

HAM_RUST = {}
DEM = defaultdict(Counter)            # hàm → {goi, nhuong, lech, loi_python}
GIO = defaultdict(lambda: [0.0, 0.0])


def nap(tep):
    spec = importlib.util.spec_from_file_location('banin_loi', tep, loader=importlib.machinery.ExtensionFileLoader('banin_loi', tep))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def so(m, ten, *vao):
    """Một lời gọi so hai bản (tham số dạng ca)."""
    d = DEM[ten]
    d['goi'] += 1
    vao = C.ca_ui._khong_path(vao)            # đường dẫn file báo cáo chỉ chuyển qua: so bằng tên file
    try:
        t = time.perf_counter()
        py = C.ket_qua(C.goi_goc, ten, C.giai_ma(C.ma_hoa(list(vao))))
        GIO[ten][0] += time.perf_counter() - t
    except Exception:  # noqa: BLE001 — bản Python ném lỗi khác ValueError: không so
        d['loi_python'] += 1
        return
    if not HAM_RUST:
        HAM_RUST.update(C.ham_rust(m))
    f = HAM_RUST[ten]
    try:
        t = time.perf_counter()
        rs = C.ket_qua(f, *C.giai_ma(C.ma_hoa(list(vao))))
        GIO[ten][1] += time.perf_counter() - t
    except (TypeError, m.KhongChac):
        d['nhuong'] += 1
        return
    if json.dumps(py) != json.dumps(rs):
        d['lech'] += 1


def chay(goc, dia_ban, tep, phan=('ra_soat', 'so', 'ban_do', 'tien_do', 'don')):
    m = nap(tep)
    C._nap_duong()
    import config
    from ocr import review
    import quy_chu
    dd = config.paths(Path(goc).parent, dia_ban, root_template=config.TEMPLATE_ROOT)
    RS = C._module('core.ra_soat')
    TD = C._module('core.tien_do')
    BD = C._module('core.ban_do')
    TT = C._module('core.tracker_io')
    from core import images

    # ---- bảng rà soát của mọi phiên
    tong_dong = 0
    for d in sorted(Path(dd['BATCH_DIR']).iterdir()) if 'ra_soat' in phan else ():
        for bang in config.review_tables(d) if d.is_dir() else []:
            rows = review.read_review(bang, full=True)
            tong_dong += len(rows)
            ten_thon = [t for t in config.read_villages(dd['VILLAGE_PATH']) if t]
            ds_dc = RS.addresses_for_hamlets(ten_thon, 'Xã Cẩm Lý', 'Thành phố Bắc Ninh')
            so(m, 'dem_loai_dat', rows)
            so(m, 'lua_chon_dia_chi', rows, [])
            so(m, 'ho_so_cua_bang', rows)
            so(m, 'dia_chi_cua_phien', d.name, ten_thon, ds_dc)
            cung = defaultdict(list)
            for r in rows:
                cung[r['_ma_ho_so']].append(r)
            for i, r in enumerate(rows):
                so(m, 'muc_canh_bao', r)
                so(m, 'dong_json', r, cung[r['_ma_ho_so']])
                so(m, 'ly_do_khong_xoa', cung[r['_ma_ho_so']], r)
                la_don = RS.is_form_row(r)
                form = {c: RS.widget_value(c, r.get(c, '')) if c != 'D' else RS.date_cell_d(r.get(c, ''))[0]
                        for h, _ in RS.form_layout(la_don) for c in h}
                so(m, 'gia_tri_form', form, r, la_don, '07519')
                for c in RS.FORM_COLUMNS:
                    so(m, 'gia_tri_widget', c, r.get(c, ''))
                so(m, 'lua_chon_loai_dat', r.get('Z') or '', (), {})
                if i % 5 == 0:
                    so(m, 'dong_chep', r, rows)
                    so(m, 'tinh_thay_doi', r, {c: RS.form_values(form, r, la_don, '07519')[0].get(c) for c in RS.FORM_COLUMNS[:8]}, 'Đã kiểm', '')
            # gộp: bảng trả về là bản chính đã sửa vài ô, bỏ vài dòng
            sua = C.giai_ma(C.ma_hoa(rows))
            for j, r in enumerate(sua):
                if j % 7 == 0:
                    r['_trang_thai'] = 'Đã kiểm'
                if j % 11 == 0:
                    r['H'] = (r.get('H') or '') + ' x'
            sua = [r for j, r in enumerate(sua) if j % 13]
            ban = [{'nhan': 'Phần 1', 'rows': sua, 'goc': rows, 'ma': None, 'hai_chieu': False},
                   {'nhan': 'b.xlsx', 'rows': sua[::2], 'goc': rows, 'ma': None, 'hai_chieu': True}]
            so(m, 'so_sanh', rows, ban)
            ss = C._module('core.chia_gop_ra_soat').so_sanh(rows, ban)
            so(m, 'ket_qua_json', ss, ban, rows)
            chon = {x['khoa']: x['chon'] or 'b0' for x in ss['o']} | {x['khoa']: 'xoa' for x in ss['xoa']}
            so(m, 'ke_hoach_ghi', ss, chon, rows)
            # văn bản OCR của trang: vị trí ô, bảng Văn bản
            for ma in list(cung)[:400]:
                jp = images.record_json(d, ma)
                if not Path(jp).is_file():
                    continue
                trang_doc = images.record_pages(jp)
                trang = [(f'{f}#{p}', 'gt' if '- GT' in f else 'gcn', v['text']) for (f, p), v in trang_doc.items()]
                nguon, khung = images.record_field_sources(jp), images.record_field_boxes(jp)
                for r in cung[ma]:
                    so(m, 'vi_tri_o', r, trang, nguon.get(r['_id'], {}), khung.get(r['_id'], {}))
                for (k, kind, text), v in zip(trang, trang_doc.values()):
                    so(m, 'loc_thong_tin', text, v['text_focus'] or None, kind)
    print(f'dòng rà soát: {tong_dong}', flush=True)

    # ---- sổ theo dõi
    so_rows, _ = TT.load(dd['TRACKING_PATH']) if 'so' in phan else ([], 0)
    for r in so_rows:
        for ten in ('khoa_tim', 'da_nop_gcn', 'da_nop_don', 'ma_mo_ho_so', 'check_rules'):
            so(m, ten, r)
        so(m, 'khop_loc_nop', r, 'Đã nộp', 'Chưa nộp', True)
    for cot in ('Mã tờ-thửa', 'Diện tích', 'Thông tin chủ', 'Số tờ bản đồ', 'Hồ sơ GCN/GT'):
        so(m, 'sap_xep', so_rows, cot, False)
        so(m, 'sap_xep', so_rows, cot, True)
    sua = C.giai_ma(C.ma_hoa(so_rows))
    for j, r in enumerate(sua):
        if j % 17 == 0:
            r['Ghi chú'] = 'sửa'
    so(m, 'so_diff', so_rows, sua)
    print(f'dòng sổ: {len(so_rows)}')

    # ---- bản đồ: Bước 1, nhật ký quy chủ, tờ JSON của các bộ
    gd1 = BD.load_step1_by_tdp([('', dd['BATCH_DIR'] / 'phien_2026-10-28' / 'phan_loai' / config.CLASSIFICATION_FILE)])
    nk = quy_chu.read_journal(dd['MAP_JOURNAL'])
    moi, ngoai = quy_chu.latest(nk), quy_chu.outside_list(nk)
    if 'ban_do' in phan:
        so(m, 'phu_nhat_ky', gd1, moi)
    gd1 = BD.overlay_journal(gd1, moi)
    cn = BD.machine_updates(moi, ngoai, gd1)
    for chuoi in ('nguyen', 'van', 'thi h', 'zzz') if 'ban_do' in phan else ():
        so(m, 'tim_theo_chu', gd1, cn, chuoi, 200)
    if 'ban_do' in phan:
        so(m, 'cap_nhat_may', moi, ngoai, gd1)
        so(m, 'danh_sach_quy_chu', gd1, cn, '', set(moi))
    bo = json.loads((dd['MAP_DIR'] / 'bo_ban_do.json').read_text(encoding='utf-8'))
    qd = config.convert_sheet(dia_ban, dd['LOCALITY_PATH'])
    theo_bo = {b: sorted(p.stem for p in (dd['MAP_DIR'] / b).glob('*.json')) for b in bo['bo']}
    so(m, 'xa_cu_cua_bo', bo, qd)
    so(m, 'to_hai_cap', bo, theo_bo, qd)
    so_to = 0
    for t in theo_bo.get(bo['chinh'], []) if 'ban_do' in phan else ():
        tj = json.loads((dd['MAP_DIR'] / bo['chinh'] / f'{t}.json').read_text(encoding='utf-8'))
        so_to += 1
        so(m, 'ghep_thua', tj, gd1, cn, '')
        ghep = BD.merge_parcels(tj, gd1, cn, '')
        so(m, 'geojson_gon', ghep)
        so(m, 'khung_bao_wgs84', ghep)
        so(m, 'nhan_to', t, bo, theo_bo, '', {})
        for b in bo['bo']:
            if b != bo['chinh'] and t in theo_bo[b]:
                phu = BD.merge_parcels(json.loads((dd['MAP_DIR'] / b / f'{t}.json').read_text(encoding='utf-8')), gd1, cn, '')
                so(m, 'ghep_hai_bo', ghep, phu)
                BD.merge_two_sets(ghep, phu)
        so(m, 'geojson', ghep, bo['chinh'])
    print(f'tờ bản đồ: {so_to}, thửa Bước 1: {len(gd1)}')

    # ---- tiến độ
    phien = TD.list_sessions(dd) if 'tien_do' in phan else []
    nguon = TD.source_record_counts(dd)
    so_bg, loi_bg = TD.handover_ledger(dd)
    ten_thon = config.read_villages(dd['VILLAGE_PATH'])
    so(m, 'theo_thon_tu', ten_thon, nguon, phien, so_bg)
    thon = TD.hamlet_rows_from(ten_thon, nguon, phien, so_bg)
    for t in thon:
        so(m, 'viec_tiep_theo', {k: v for k, v in t.items() if k != 'viec'})
    thua_so, thua_b1 = {}, {}
    so_dem = TD.tracker_counts(dd['TRACKING_PATH'], thua_so)
    chi_tiet = TD.locality_classification(dd, phien, thua_b1)
    to_thon, cu = config.read_sheet_villages(dd['VILLAGE_PATH']), config.read_old_villages(dd['VILLAGE_PATH'])
    so(m, 'theo_to_dia_ban', thua_b1, thua_so, to_thon, ten_thon, cu, qd)
    theo_to = TD.locality_by_sheet(thua_b1, thua_so, to_thon, ten_thon, cu, qd)
    gom = TD._reports(dd['OCR_REPORT_DIR'], Path(dd['OCR_REPORT_DIR']) / 'log')
    vao = (dd['LOCALITY'], 'Bắc Ninh › Cẩm Lý', phien, thon, so_dem, gom, chi_tiet, theo_to, so_bg, loi_bg)
    so(m, 'tong_hop', *vao)
    so(m, 'su_kien', phien, gom)
    sk = TD.events(phien, gom)
    from datetime import date, datetime
    for loai in ('ocr', 'bao_cao', 'phan_loai'):
        for ky in ('tuan', 'thang'):
            so(m, 'gom_su_kien', sk, loai, ky, date(2026, 11, 23))
    kq = TD.assemble_progress(*vao)
    so(m, 'noi_dung_moc', kq, datetime(2026, 11, 23, 8, 0))
    moc = TD.read_snapshots(dd)
    for ky in ('tuan', 'thang'):
        so(m, 'chuoi_moc', moc, ky)
    print(f'phiên: {len(phien)}, thôn: {len(thon)}, mốc: {len(moc)}')

    # ---- đơn đã lưu: đối chiếu chủ, tự điền chủ, đơn điện thoại
    from core import so_don
    sd = so_don.SavedFormStore(dd['LOCALITY_DIR'] / 'nhap_don')
    don_ds = [(n, r) for n in sd.days() for r in sd.list_day(n)] if 'don' in phan else []
    bang_ma = {f'{x.get("to") or ""}|{x.get("thua") or ""}': BD.parcel_key(x.get('to') or '', x.get('thua') or '')
               for _, r in don_ds for x in r.get('thua') or []}
    so(m, 'lap_bang', don_ds, gd1, bang_ma, {})
    for _, r in don_ds:
        thua = [BD.parcel_key(x.get('to') or '', x.get('thua') or '') for x in r.get('thua') or []]
        so(m, 'dem_lech', thua, r.get('ho_ten'), gd1)
        so(m, 'tinh_dien_chu', gd1, {}, r.get('dien_chu'), thua, r.get('ho_ten'))
        form = r.get('form')
        so(m, 'la_don_dien_thoai', form)
        if C._module('core.nhap_don_form').la_don_dien_thoai(form):
            so(m, 'form_dien_thoai', form)
    for r in list(gd1.values())[::7]:
        so(m, 'dien_tich_don', r.get('Diện tích'))
    print(f'đơn: {len(don_ds)}')

    goi = sum(d['goi'] for d in DEM.values())
    print(f'\n{"hàm":22} {"gọi":>7} {"nhường":>7} {"lệch":>5} {"Python s":>9} {"Rust s":>8} {"lần":>6}')
    for ten, d in sorted(DEM.items()):
        p, r = GIO[ten]
        print(f'{ten:22} {d["goi"]:7} {d["nhuong"]:7} {d["lech"]:5} {p:9.3f} {r:8.3f} {p / r if r else 0:6.1f}'
              + (f'  (Python ném lỗi {d["loi_python"]})' if d['loi_python'] else ''))
    print(f'\nTổng {goi} lời gọi, {sum(d["nhuong"] for d in DEM.values())} nhường, {sum(d["lech"] for d in DEM.values())} lệch')
    return sum(d['lech'] for d in DEM.values())


if __name__ == '__main__':
    sys.exit(1 if chay(*sys.argv[1:4], *([sys.argv[4].split(',')] if len(sys.argv) > 4 else [])) else 0)
