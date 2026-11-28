"""
Bộ chuẩn ảnh điện thoại + chấm RapidOCR theo trường, có / không tiền xử lý (CN-10 kế hoạch cải thiện, 28/11/2026).

Ba lệnh, chạy lần lượt:
  --dung <thư mục địa bàn>   đọc (chỉ đọc) bảng rà soát các phiên OCR của địa bàn (dot/*/Rà soát*.xlsx), lấy dòng "Đã kiểm" + JSON hồ sơ để
                             biết ô nằm ở trang nào của PDF nào; ghi bộ chuẩn (đường dẫn PDF, trang, góc xoay, giá trị người đã kiểm theo
                             trường, chỉ số ảnh rẻ của ocr/tien_xu_ly) ra --ra. Chỉ lấy PDF chụp bằng điện thoại (Producer iOS / CamScanner /
                             Android ML Kit / Haru…; máy quét bỏ qua).
  --cham <bộ chuẩn>          mỗi trang: RapidOCR (ocr/toa_do.khung_dong) với từng phép trong --phep, khớp giá trị chuẩn bằng toa_do.tim_khung
                             (trường C, T, U, AA, H trang GCN; I, J, H trang thẻ); trang bìa (có số phát hành) thêm goi_y_ma.doc_ma. Ghi
                             kết quả từng trang ra --ket-qua.
  --tong-hop <kết quả>       in bảng tổng hợp: phép × nhóm ảnh (tốt / xấu theo chỉ số) × tỉ lệ đúng theo trường × giây/trang; mã bìa: đúng,
                             tự đặt đúng, tự đặt SAI; mô phỏng "chỉ áp khi lượt thường chưa chắc".

Bộ chuẩn và kết quả chứa dữ liệu thật (đường dẫn, mã GCN, số CCCD): --ra / --ket-qua phải nằm NGOÀI thư mục dự án (script từ chối ghi
trong đó). Bảng tổng hợp chỉ có số đếm.

Ví dụ:
  python -X utf8 scripts/cham_anh_dien_thoai.py --dung "data/bac_ninh/cam_ly" --ra "%TEMP%/ocr-chuan/bo_chuan.json" --toi-da 60
  python -X utf8 scripts/cham_anh_dien_thoai.py --cham "%TEMP%/ocr-chuan/bo_chuan.json" --tien-trinh 2 --toi-da-trang 200
  python -X utf8 scripts/cham_anh_dien_thoai.py --tong-hop "%TEMP%/ocr-chuan/ket_qua.json"
"""
import argparse
import json
import random
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

GOC_DU_AN = Path(__file__).resolve().parents[1]
TRUONG_GCN = ('C', 'T', 'U', 'AA', 'H')
TRUONG_GT = ('I', 'J', 'H')
PHEP_MAC_DINH = 'goc,tu_dong,sang,keo_gian,clahe,khu_nhieu,lam_net,xoay_thang,phong_to'
CANH_DUNG = 2000                     # cạnh dài ảnh trang dựng từ PDF (gần cỡ ảnh Tiếp nhận); khung_dong tự thu về toa_do.CANH_ANH


def _nhom_nguon(producer, creator):
    """Producer / Creator của PDF → nhóm nguồn ảnh; '' = không phải ảnh điện thoại (máy quét, máy in PDF)."""
    p = f'{producer} {creator}'.lower()
    if 'intsig' in p or 'camscanner' in p:
        return 'camscanner'
    if p.startswith('ios') or 'clearscanner' in p or 'adobe scan' in p:
        return 'iphone'
    if 'mlkit' in p or 'haru' in p:
        return 'android'
    if p.startswith('macos'):
        return 'mac'
    return ''


def _canh_goc(pdf, trang):
    """Cạnh dài (px) của ảnh lớn nhất nhúng trong trang PDF — độ phân giải thật của ảnh chụp; không có ảnh → None."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c
    import config
    with config.KHOA_PDFIUM:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            lon = max((max(o.get_px_size()) for o in doc[trang - 1].get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,))), default=0)
        finally:
            doc.close()
    return lon or None


def _ngoai_du_an(p):
    p = Path(p).resolve()
    if p == GOC_DU_AN or GOC_DU_AN in p.parents:
        raise SystemExit(f'✗ {p} nằm trong thư mục dự án — bộ chuẩn / kết quả chứa dữ liệu thật, ghi ra ngoài kho (ví dụ thư mục tạm)')
    return p


def _ma(v):
    """Số phát hành → dạng 'AA 01234567' để so; không đúng dạng → ''."""
    from may_chu import goi_y_ma
    s = ' '.join(str(v or '').upper().split())
    m = goi_y_ma.MA_GCN_RE.fullmatch(s) or goi_y_ma.MA_GCN_RE.fullmatch(s.replace(' ', ''))
    return f'{m[1]} {m[2]}' if m else ''


# ---------------------------------------------------------------- dựng bộ chuẩn
def dung(thu_muc, ra, toi_da, hat):
    from pypdf import PdfReader
    from ocr import review, tien_xu_ly, toa_do
    rd = random.Random(hat)
    muc, nguon_cua = {}, {}
    for xlsx in sorted(Path(thu_muc).glob('dot/*/Rà soát*.xlsx')):
        phien = xlsx.parent
        dong = [r for r in review.read_review(str(xlsx)) if r['_trang_thai'] == review.STATUS_DA]
        theo_ma = defaultdict(list)
        for r in dong:
            theo_ma[r['_ma_ho_so']].append(r)
        cac_ma = sorted(theo_ma)
        rd.shuffle(cac_ma)
        lay = 0
        for ma in cac_ma:
            if lay >= toi_da:
                break
            jp = next((phien / 'ho_so' / ma).glob('*.json'), None) if (phien / 'ho_so' / ma).is_dir() else None
            if jp is None:
                continue
            hs = json.loads(jp.read_text(encoding='utf-8'))
            src_cua = {r.get('_id'): r.get('_fields_src') or {} for r in hs.get('rows', [])}
            goc_cua = {(d['file'], p['page']): (d.get('loai'), int(p.get('rotation') or 0))
                       for d in hs.get('documents', []) for p in d.get('pages', [])}
            them = False
            for r in theo_ma[ma]:
                src = src_cua.get(r['_id']) or {}
                for cot in set(TRUONG_GCN) | set(TRUONG_GT):
                    s, v = src.get(cot), r.get(cot)
                    if not isinstance(s, dict) or not s.get('file') or not s.get('page') or v in ('', None):
                        continue
                    k = (s['file'], s['page'])
                    if k not in goc_cua:
                        continue
                    loai, goc = goc_cua[k]
                    if cot not in (TRUONG_GT if loai == 'GT' else TRUONG_GCN):
                        continue
                    pdf = jp.parent / s['file']
                    if not pdf.exists():
                        continue
                    if pdf not in nguon_cua:
                        try:
                            m = PdfReader(str(pdf)).metadata or {}
                            nguon_cua[pdf] = _nhom_nguon(str(m.get('/Producer', '')), str(m.get('/Creator', '')))
                        except Exception:  # noqa: BLE001 — PDF hỏng: bỏ
                            nguon_cua[pdf] = ''
                    if not nguon_cua[pdf]:
                        continue
                    key = f'{pdf}|{s["page"]}'
                    m = muc.setdefault(key, {'pdf': str(pdf), 'trang': s['page'], 'goc': goc, 'loai': loai or 'GCN',
                                             'nguon': nguon_cua[pdf], 'truong': {}})
                    gt = _ma(v) if cot == 'C' else str(v)
                    if gt:
                        m['truong'].setdefault(cot, gt)
                        them = True
            lay += them
        print(f'· {phien.name}: {lay} hồ sơ', flush=True)
    t0 = time.time()
    for m in muc.values():                        # chỉ số rẻ trên ảnh đã xoay đúng như trang hiển thị
        img = toa_do.anh_trang_pdf(m['pdf'], m['trang'], m['goc'], canh=CANH_DUNG)
        m['chi_so'] = tien_xu_ly.chi_so(img, _canh_goc(m['pdf'], m['trang']))
        m['ly_do'] = tien_xu_ly.ly_do_xau(m['chi_so'])
    ra = _ngoai_du_an(ra)
    ra.parent.mkdir(parents=True, exist_ok=True)
    ds = [dict(m, id=i) for i, m in enumerate(muc.values())]
    ra.write_text(json.dumps(ds, ensure_ascii=False), encoding='utf-8')
    xau = sum(1 for m in ds if m['ly_do'])
    print(f'✅ Bộ chuẩn {len(ds)} trang ({sum(1 for m in ds if "C" in m["truong"])} trang bìa có số phát hành), {xau} trang xấu theo '
          f'chỉ số; đo chỉ số {(time.time() - t0) / max(len(ds), 1):.2f} s/trang → {ra}')



# ---------------------------------------------------------------- chấm
def _anh_phep(img, phep, m):
    from ocr import tien_xu_ly
    if phep == 'goc':
        return img
    if phep == 'tu_dong':
        return tien_xu_ly.tien_xu_ly(img, m['ly_do'], m['chi_so'])
    return tien_xu_ly.ap_dung(img, phep, goc=m['chi_so']['nghieng'] if phep == 'xoay_thang' else None)


def _cham_mot(m, cac_phep, cu, ca_trang_tot):
    """Một trang: 'goc' luôn đọc; phép khác chỉ đọc trường ở trang xấu theo chỉ số (ca_trang_tot: mọi trang) và chỉ đọc mã bìa khi lượt
    'goc' chưa chắc — đúng chỗ đường RapidOCR thật áp tiền xử lý. cu: kết quả lần trước của trang (chạy tiếp, chỉ đọc phép còn thiếu)."""
    from may_chu import goi_y_ma
    from ocr import tien_xu_ly, toa_do
    img = toa_do.anh_trang_pdf(m['pdf'], m['trang'], m['goc'], canh=CANH_DUNG)
    t0 = time.time()
    m = dict(m, chi_so=tien_xu_ly.chi_so(img, _canh_goc(m['pdf'], m['trang'])))   # đo lại bằng mã hiện tại (bộ chuẩn dựng bằng ngưỡng cũ)
    m['ly_do'] = tien_xu_ly.ly_do_xau(m['chi_so'])
    giay_chi_so = round(time.time() - t0, 3)
    tho = toa_do.anh_trang_pdf(m['pdf'], m['trang'], 0, canh=CANH_DUNG) if m['goc'] and 'C' in m['truong'] else img
    kq = dict((cu or {}).get('kq') or {})
    for p in cac_phep:
        if p in kq:
            continue
        if p == 'tu_dong' and not m['ly_do']:
            kq[p] = {'bo_qua': True}              # ảnh tốt: đường thật không tiền xử lý — tổng hợp lấy kết quả 'goc'
            continue
        mot = {}
        if p == 'goc' or m['ly_do'] or ca_trang_tot:
            t1 = time.time()
            khung = toa_do.khung_dong(_anh_phep(img, p, m), 2)
            mot['truong'] = {c: toa_do.tim_khung(c, v, khung) is not None for c, v in m['truong'].items()}
            mot['giay'] = round(time.time() - t1, 3)
        if 'C' in m['truong'] and (p == 'goc' or not kq['goc']['ma']['chac']):   # bìa: đọc mã như Tiếp nhận / Đổi tên (ảnh chưa xoay theo LLM)
            t1 = time.time()
            r = goi_y_ma.doc_ma(_anh_phep(tho, p, m), 2)
            mot['ma'] = {'dung': r['ma'] == m['truong']['C'], 'chac': not r['can_kiem'], 'co': bool(r['ma']), 'ly_do': r['ly_do']}
            mot['giay_ma'] = round(time.time() - t1, 3)
        kq[p] = mot
    return {'id': m['id'], 'nguon': m['nguon'], 'loai': m['loai'], 'ly_do': m['ly_do'], 'chi_so': m['chi_so'],
            'giay_chi_so': giay_chi_so, 'cot': sorted(m['truong']), 'kq': kq}


def cham(bo, ket_qua, cac_phep, tien_trinh, toi_da_trang, ca_trang_tot, hat):
    ds = json.loads(Path(bo).read_text(encoding='utf-8'))
    bia = [m for m in ds if 'C' in m['truong']]
    khac = [m for m in ds if 'C' not in m['truong']]
    random.Random(hat).shuffle(khac)
    chon = bia + (khac[:toi_da_trang] if toi_da_trang is not None else khac)
    ket_qua = _ngoai_du_an(ket_qua or Path(bo).with_name('ket_qua.json'))
    cu = {}
    if ket_qua.exists():                          # chạy tiếp / thêm phép: trang đã có đủ phép bỏ qua
        cu = {r['id']: r for r in json.loads(ket_qua.read_text(encoding='utf-8'))}
    con = [m for m in chon if not all(p in (cu.get(m['id']) or {}).get('kq', {}) for p in cac_phep)]
    print(f'· {len(chon)} trang ({len(bia)} bìa), còn {len(con)}; phép: {", ".join(cac_phep)}', flush=True)
    t0 = time.time()

    def ghi():
        ket_qua.write_text(json.dumps(list(cu.values()), ensure_ascii=False), encoding='utf-8')
    with ProcessPoolExecutor(max(1, min(2, tien_trinh))) as ex:
        viec = ex.map(_cham_mot, con, [cac_phep] * len(con), [cu.get(m['id']) for m in con], [ca_trang_tot] * len(con))
        for i, r in enumerate(viec, 1):
            cu[r['id']] = r
            if i % 10 == 0:
                ghi()
                print(f'· {i}/{len(con)} trang, {(time.time() - t0) / i:.1f} s/trang', flush=True)
    ghi()
    print(f'✅ Chấm xong {len(con)} trang trong {time.time() - t0:.0f} s → {ket_qua}')


# ---------------------------------------------------------------- tổng hợp
def _ti_le(a, b):
    return f'{a}/{b} ({100 * a / b:.0f} %)' if b else '—'


def _tb(giay):
    return f'{sum(giay) / len(giay):.2f}' if giay else '—'


def _lay(kq, p):
    """Kết quả phép p của một trang; tu_dong bỏ qua (ảnh tốt) = kết quả goc."""
    r = kq.get(p)
    return kq.get('goc', {}) if r is not None and r.get('bo_qua') else r


def tong_hop(ket_qua):
    ds = json.loads(Path(ket_qua).read_text(encoding='utf-8'))
    kq = {m['id']: m['kq'] for m in ds}
    cac_phep = [p for p in PHEP_MAC_DINH.split(',') if any(p in kq[m['id']] for m in ds)]
    nhom = {'mọi trang': ds, 'tốt': [m for m in ds if not m['ly_do']], 'xấu': [m for m in ds if m['ly_do']]}
    for ld in sorted({x for m in ds for x in m['ly_do']}):
        nhom[f'xấu: {ld}'] = [m for m in ds if ld in m['ly_do']]
    truong = list(dict.fromkeys(c for c in TRUONG_GCN + TRUONG_GT if any(c in m['cot'] for m in ds)))
    print(f'# Chấm RapidOCR theo trường — {len(ds)} trang ảnh điện thoại\n')
    print('Nguồn: ' + ', '.join(f'{k} {sum(1 for m in ds if m["nguon"] == k)}' for k in sorted({m['nguon'] for m in ds}))
          + f'; đo chỉ số {_tb([m["giay_chi_so"] for m in ds])} s/trang')
    print('\n## Trường tìm thấy trên khung dòng RapidOCR (tim_khung khớp giá trị người đã kiểm)\n')
    print('Mỗi phép chỉ tính trên các trang đã đọc với phép đó; cột cuối: lượt goc trên cùng các trang.\n')
    print('| Nhóm | Phép | ' + ' | '.join(truong) + ' | Tổng | goc cùng trang | s/trang |')
    print('|' + '---|' * (len(truong) + 5))
    for tn, ms in nhom.items():
        for p in cac_phep:
            co = [m for m in ms if 'truong' in (_lay(kq[m['id']], p) or {})]
            if not co:
                continue
            hang, ta, tb, tg = [], 0, 0, 0
            for c in truong:
                a = sum(1 for m in co if c in m['cot'] and _lay(kq[m['id']], p)['truong'].get(c))
                b = sum(1 for m in co if c in m['cot'])
                hang.append(_ti_le(a, b))
                ta, tb = ta + a, tb + b
                tg += sum(1 for m in co if c in m['cot'] and kq[m['id']]['goc']['truong'].get(c))
            giay = [_lay(kq[m['id']], p)['giay'] for m in co]
            print(f'| {tn} ({len(co)}) | {p} | ' + ' | '.join(hang) + f' | {_ti_le(ta, tb)} | {_ti_le(tg, tb)} | {_tb(giay)} |')
    print('\n## Mã bìa (goi_y_ma.doc_ma)\n')
    print('Phép chỉ chạy khi lượt goc chưa chắc; lấy kết quả sau phép khi nó chắc hoặc lượt goc không ra mã (như goi_y_ma.doc_ma khi bật '
          'config.TIEN_XU_LY_ANH_MA). "Chỉ ảnh xấu": như trên nhưng chỉ ở trang xấu theo chỉ số.\n')
    print('| Nhóm | Phép | Ra đúng mã | Tự đặt đúng | Tự đặt SAI | Chỉ ảnh xấu: đúng / tự đặt đúng / SAI | s/bìa thêm |')
    print('|---|---|---|---|---|---|---|')

    def dem(xs):
        return sum(x['dung'] for x in xs), sum(x['dung'] and x['chac'] for x in xs), sum(x['chac'] and not x['dung'] for x in xs)
    for tn, ms in nhom.items():
        bia = [m for m in ms if 'ma' in kq[m['id']].get('goc', {})]
        if not bia:
            continue
        for p in cac_phep:
            ra, xau, giay = [], [], []
            for m in bia:
                g, r = kq[m['id']]['goc']['ma'], (_lay(kq[m['id']], p) or {}).get('ma')
                if p == 'goc' or g['chac'] or r is None:
                    ra.append(g)
                    xau.append(g)
                    continue
                lay = r if (r['chac'] or not g['co']) else g
                ra.append(lay)
                xau.append(lay if m['ly_do'] else g)
                giay.append(_lay(kq[m['id']], p)['giay_ma'] if m['ly_do'] or p != 'tu_dong' else 0)
            a, b, c = dem(ra)
            print(f'| {tn} ({len(bia)}) | {p} | {_ti_le(a, len(bia))} | {_ti_le(b, len(bia))} | {c} | '
                  f'{" / ".join(map(str, dem(xau)))} | {_tb(giay) if p != "goc" else _tb([kq[m["id"]]["goc"]["giay_ma"] for m in bia])} |')


def main():
    ap = argparse.ArgumentParser(description='Bộ chuẩn ảnh điện thoại + chấm RapidOCR theo trường, có / không tiền xử lý (CN-10)',
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument('--dung', metavar='THU_MUC_DIA_BAN', help='dựng bộ chuẩn từ dòng Đã kiểm của các phiên OCR (data/<tỉnh>/<xã>)')
    ap.add_argument('--ra', metavar='JSON', help='--dung: nơi ghi bộ chuẩn (ngoài thư mục dự án)')
    ap.add_argument('--toi-da', type=int, default=60, help='--dung: tối đa số hồ sơ mỗi phiên, chọn ngẫu nhiên (mặc định 60)')
    ap.add_argument('--cham', metavar='JSON', help='chấm RapidOCR trên bộ chuẩn')
    ap.add_argument('--ket-qua', metavar='JSON', help='--cham: nơi ghi kết quả từng trang (mặc định ket_qua.json cạnh bộ chuẩn); '
                                                    'có sẵn thì chỉ đọc trang / phép còn thiếu')
    ap.add_argument('--phep', default=PHEP_MAC_DINH, help=f'--cham: các phép, phẩy (mặc định {PHEP_MAC_DINH}; goc = không tiền '
                                                       'xử lý, luôn chạy; tu_dong = chỉ áp phép ứng với lý do xấu của ảnh)')
    ap.add_argument('--tien-trinh', type=int, default=1, help='--cham: số tiến trình RapidOCR (1–2; mỗi tiến trình GPU ~1 GB)')
    ap.add_argument('--toi-da-trang', type=int, help='--cham: mọi trang bìa + tối đa N trang khác, chọn ngẫu nhiên (mặc định mọi trang)')
    ap.add_argument('--ca-trang-tot', action='store_true', help='--cham: áp các phép (trừ goc) cả lên trang tốt theo chỉ số — mặc định '
                                                              'chỉ trang xấu, như đường RapidOCR thật')
    ap.add_argument('--hat', type=int, default=1, help='hạt ngẫu nhiên khi chọn hồ sơ / trang (mặc định 1)')
    ap.add_argument('--tong-hop', metavar='JSON', help='in bảng tổng hợp (chỉ số đếm) từ file kết quả của --cham')
    a = ap.parse_args()
    if a.dung:
        if not a.ra:
            ap.error('--dung cần --ra <file bộ chuẩn ngoài thư mục dự án>')
        dung(a.dung, a.ra, a.toi_da, a.hat)
    elif a.cham:
        cac = [p.strip() for p in a.phep.split(',') if p.strip()]
        if 'goc' not in cac:
            cac.insert(0, 'goc')
        cham(a.cham, a.ket_qua, cac, a.tien_trinh, a.toi_da_trang, a.ca_trang_tot, a.hat)
    elif a.tong_hop:
        tong_hop(a.tong_hop)
    else:
        ap.error('cần --dung, --cham hoặc --tong-hop')


if __name__ == '__main__':
    main()
