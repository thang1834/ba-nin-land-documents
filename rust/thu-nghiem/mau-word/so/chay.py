"""
Chạy cả thử nghiệm Word: ca dữ liệu giả → bản Python (ui/core/don_dang_ky, scripts/thong_bao_kq) làm chuẩn → bản Rust → so từng phần của gói
(XML chuẩn hóa C14N, quan hệ, loại nội dung, ảnh).

  python -X utf8 chay.py <mau-word.exe> <thư mục làm việc> [--docxrs]

Ảnh chữ ký / thẻ là ảnh vẽ, họ tên / số giấy tờ là giả; chỉ đọc ba mẫu Word theo git.
"""

import io
import json
import os
import random
import subprocess
import sys
import time
import zipfile
from datetime import date
from pathlib import Path

GOC = Path(__file__).resolve().parents[4]
os.environ.setdefault('GTDD_DATA_ROOT', str(Path(os.environ.get('TEMP', '/tmp')) / 'gtdd_thu_office'))
sys.path[:0] = [str(GOC / 'ui'), str(GOC / 'scripts')]

from lxml import etree  # noqa: E402

EXE, THU = sys.argv[1], Path(sys.argv[2])
THU.mkdir(parents=True, exist_ok=True)
NGAY = date(2026, 11, 5)
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def anh():
    from PIL import Image, ImageDraw
    k = Image.new('RGBA', (640, 221), (0, 0, 0, 0))
    ImageDraw.Draw(k).line([(20, 180), (200, 30), (380, 190), (620, 40)], fill=(0, 0, 120, 255), width=6)
    k.save(THU / 'ky.png', dpi=(144, 144))
    for t, m, dpi in (('truoc', (200, 220, 240), (300, 300)), ('sau', (240, 220, 200), None)):
        Image.new('RGB', (1013, 639), m).save(THU / f'{t}.jpg', 'JPEG', **({'dpi': dpi} if dpi else {}))


def don(mau, n=0, **kw):
    r = random.Random(n)
    d = {'ho_ten': 'Nguyễn  Văn Giả', 'nam_sinh': '05/07/1971', 'cccd': '012345678901', 'dia_chi': 'Thôn C & D <mới>, xã Giả, tỉnh Bắc Ninh',
         'dien_thoai': '0900000000', 'email': 'gia@example.com', 'giay_to': ['CCCD', 'Giấy tờ khác (bản sao)'], 'kinh_gui': 'Ủy ban nhân dân xã Giả',
         'dia_danh': 'Xã Giả', 'ngay': NGAY}
    if mau == 'nnN':
        d['cac_thua'] = [{'thua': str(r.randint(1, 900)), 'to': str(r.randint(1, 99)), 'dia_chi': 'Thôn C, xã Giả', 'dien_tich': f'{r.randint(1, 9)}.{r.randint(100, 999)},{r.randint(0, 99)}',
                          'loai_dat': r.choice(['LUC', 'cln', 'odt + cln']), 'thoi_han': r.choice(['15/10/2043', 'Lâu dài', '']),
                          'nguon_goc': r.choice(['Nhận chuyển nhượng', 'Nhà nước công nhận quyền sử dụng đất như giao đất có thu tiền', ''])} for _ in range(n)]
        d['cac_thua'].append({'dia_chi': 'Thôn C', 'thoi_han': 'Lâu dài', 'thua': ''})      # dòng chưa nhập
    else:
        d.update(thua='12a', to='34', dia_chi_thua='Xứ đồng Mẫu, thôn C', dien_tich='1.436,35', dt_chung=kw.pop('dt_chung', '36,3'), loai_dat='ont+cln',
                 thoi_diem=kw.pop('thoi_diem', date(1993, 10, 15)), thoi_han='5/1/2043', nguon_goc='Ông cha để lại')
    d.update(kw)
    return d


TRONG = {'kinh_gui': 'UBND phường Giả', 'dia_danh': 'Xã Giả', 'ngay': NGAY}     # ô trống → dòng chấm; địa danh mặc định theo địa bàn là việc của GĐ2
TB = {'so': '17', 'ngay': date(2026, 2, 3), 'ngay_dk': '01/02/2026'}


def mau_kho(tu, ra):
    """Mẫu khó: ô {{…}} bị chia 3 run khác định dạng, đầu / chân trang có ảnh + số trang, liên kết, bảng lồng, dấu trang."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm
    doc = Document(tu)
    for p in doc.paragraphs:
        if '{{HO_TEN}}' in p.text:
            for r in list(p.runs):
                if r.text == '{{HO_TEN}}':
                    r.text = '{{HO'
                    for chu, kieu in (('_T', 'italic'), ('EN}}', 'underline')):
                        x = OxmlElement('w:r')
                        r._r.addnext(x)
                        from docx.text.run import Run
                        k = Run(x, p)
                        k.text = chu
                        setattr(k, kieu, True)
                        r = k
        if p.text.startswith('c) Địa chỉ'):
            s = p.runs[0].text
            p.runs[0].text = s[:20]
            p.add_run(s[20:]).bold = True
            b = OxmlElement('w:bookmarkStart')
            b.set(qn('w:id'), '7')
            b.set(qn('w:name'), 'dau_trang')
            p._p.insert(1, b)
            e = OxmlElement('w:bookmarkEnd')
            e.set(qn('w:id'), '7')
            p._p.append(e)
    s = doc.sections[0]
    h = s.header.paragraphs[0]
    h.text = 'Mẫu số 15 — {{KHONG_DUNG}}'
    h.add_run().add_picture(str(THU / 'ky.png'), height=Mm(6))
    f = s.footer.paragraphs[0]
    f.text = 'Trang '
    for loai, chu in (('begin', None), (None, 'PAGE'), ('end', None)):
        r = f.add_run()._r
        x = OxmlElement('w:fldChar' if loai else 'w:instrText')
        if loai:
            x.set(qn('w:fldCharType'), loai)
        else:
            x.text = chu
        r.append(x)
    doc.add_picture(str(THU / 'truoc.jpg'), width=Mm(30))        # ảnh có sẵn trong mẫu, trùng ảnh CCCD chèn vào
    o = doc.tables[0].rows[0].cells[0]
    o.add_table(1, 2).rows[0].cells[0].text = 'bảng lồng {{NGAY}}'.replace('{{NGAY}}', '')
    doc.save(ra)


def qua_word(tu, ra):
    import win32com.client
    w = win32com.client.DispatchEx('Word.Application')
    try:
        w.Visible, w.DisplayAlerts = False, 0
        d = w.Documents.Open(str(tu), False, True, False)
        d.SaveAs2(str(ra), 12)
        d.Close(False)
    finally:
        w.Quit()


def ma_hoa(o):
    return {'ngay': o.isoformat()}


def goi_rust(*ts):
    t = time.perf_counter()
    p = subprocess.run([EXE, *map(str, ts)], capture_output=True, encoding='utf-8', check=False)
    if p.returncode:
        print('   ✗ Rust:', p.stderr.strip())
        return None, None
    return float(p.stdout.strip()), time.perf_counter() - t


# ---------------------------------------------------------------- so
def chuan_hoa(b):
    t = etree.fromstring(b)
    for e in t.iter():
        if not isinstance(e.tag, str):
            continue
        if e.tag not in (f'{W}t', f'{W}delText', f'{W}instrText'):
            if e.text and not e.text.strip():
                e.text = None
        if e.tail and not e.tail.strip():
            e.tail = None
    return etree.tostring(t, method='c14n', exclusive=True)


def so(a, b):
    """→ [khác biệt]. Content_Types / rels so theo tập; phần XML so C14N; phần khác so byte."""
    za, zb = zipfile.ZipFile(a), zipfile.ZipFile(b)
    pa, pb = set(za.namelist()), set(zb.namelist())
    ra = [f'phần chỉ có ở chuẩn: {x}' for x in sorted(pa - pb)] + [f'phần chỉ có ở thử: {x}' for x in sorted(pb - pa)]
    for ten in sorted(pa & pb):
        x, y = za.read(ten), zb.read(ten)
        if ten.endswith('.rels'):
            u, v = ({(e.get('Id'), e.get('Type'), e.get('Target'), e.get('TargetMode')) for e in etree.fromstring(z)} for z in (x, y))
            if u != v:
                ra.append(f'{ten}: {sorted(u ^ v, key=str)[:3]}')
        elif ten == '[Content_Types].xml':
            def loai(z, ten_phan):
                t = etree.fromstring(z)
                o = {e.get('PartName'): e.get('ContentType') for e in t if e.get('PartName')}
                m = {e.get('Extension').lower(): e.get('ContentType') for e in t if e.get('Extension')}
                return {p: o.get('/' + p, m.get(p.rsplit('.', 1)[-1].lower())) for p in ten_phan}
            u, v = loai(x, pa & pb - {ten}), loai(y, pa & pb - {ten})
            ra += [f'{ten}: {k} {u[k]} ≠ {v[k]}' for k in u if u[k] != v[k]]
        elif ten.endswith('.xml'):
            u, v = chuan_hoa(x), chuan_hoa(y)
            if u != v:
                i = next((i for i, (p, q) in enumerate(zip(u, v)) if p != q), min(len(u), len(v)))
                ra.append(f'{ten}: lệch từ byte {i}/{len(u)} (thử {len(v)})\n      chuẩn …{u[max(0, i - 90):i + 130].decode("utf-8", "replace")}\n'
                          f'      thử   …{v[max(0, i - 90):i + 130].decode("utf-8", "replace")}')
        elif x != y:
            ra.append(f'{ten}: khác byte')
    return ra


def main():
    import config
    from core import don_dang_ky as DD
    import thong_bao_kq as TK
    anh()
    ky, the = (THU / 'ky.png').read_bytes(), [(THU / f'{t}.jpg').read_bytes() for t in ('truoc', 'sau')]
    mau = {m: Path(getattr(config, k)) for m, (_, k) in DD.FORM_TYPES.items()}
    mau_kho(mau['dat_o'], THU / 'kho_dat_o.docx')
    nguon = {('', m): p for m, p in mau.items()} | {('kho', 'dat_o'): THU / 'kho_dat_o.docx'}
    try:
        for m in mau:
            qua_word(mau[m], THU / f'word_{m}.docx')
            nguon['word', m] = THU / f'word_{m}.docx'
    except Exception as e:  # noqa: BLE001 — máy không có Word
        print('Word: bỏ qua —', type(e).__name__, e)
    cac = []
    for (loai, m), tep in nguon.items():
        for n in ((0, 3, 25) if m == 'nnN' else (0,)):
            for ten, d, k, c in (('day', don(m, n), True, True), ('khong_ky', don(m, n, dt_chung='', thoi_diem='1993'), False, False), ('trong', dict(TRONG), False, False)):
                cac.append((f'don_{loai}{m}_{n}_{ten}', m, tep, d, k, c))
    dung, tg = 0, [0.0, 0.0, 0.0]
    for ten, m, tep, d, k, c in cac:
        setattr(config, DD.FORM_TYPES[m][1], tep)
        t = time.perf_counter()
        x = DD.docx_bytes(DD.create_form(m, {**d, **({'chu_ky': ky} if k else {}), **({'anh_cccd': the} if c else {})}))
        tp = time.perf_counter() - t
        (THU / f'py_{ten}.docx').write_bytes(x)
        ca = {'mau': m, 'd': d, 'chu_ky': str(THU / 'ky.png') if k else None, 'anh_cccd': [str(THU / f'{t}.jpg') for t in ('truoc', 'sau')] if c else None}
        (THU / f'{ten}.json').write_text(json.dumps(ca, ensure_ascii=False, default=ma_hoa), encoding='utf-8')
        tr, tt = goi_rust('don', tep, THU / f'{ten}.json', THU / f'rs_{ten}.docx')
        kh = so(THU / f'py_{ten}.docx', THU / f'rs_{ten}.docx') if tr is not None else ['không chạy']
        dung += not kh
        if tr is not None:
            tg = [tg[0] + tp, tg[1] + tr, tg[2] + tt]
        if kh:
            print(f'✗ {ten}')
            for z in kh[:4]:
                print('   ', z)
    print(f'ĐƠN: {dung}/{len(cac)} trùng mọi phần; Python {tg[0] * 1000 / len(cac):.1f} ms/đơn, Rust {tg[1] * 1000 / len(cac):.1f} ms/đơn (cả tiến trình {tg[2] * 1000 / len(cac):.0f} ms)')

    cac = [(f'tb_{m}_{n}_{ten}', m, d, tb) for m in mau for n in (range(0, 46) if m == 'nnN' else (0,))
           for ten, d, tb in (('day', don(m, n), TB), ('khong', don(m, n, giay_to=[], nam_sinh=''), {'so': '', 'ngay': NGAY, 'xac_nhan': '  - Ý một;\n\n- Ý hai.  ' + 'dài ' * 60, 'noi_nhan': 'a\nb\nc'}))]
    cac.append(('tb_dat_o_trong', 'dat_o', dict(TRONG), TB))
    dung, tg = 0, [0.0, 0.0]
    for ten, m, d, tb in cac:
        t = time.perf_counter()
        x = DD.docx_bytes(DD.create_notice(m, d, tb))
        tg[0] += time.perf_counter() - t
        (THU / f'py_{ten}.docx').write_bytes(x)
        (THU / f'{ten}.json').write_text(json.dumps({'mau': m, 'd': d, 'tb': tb}, ensure_ascii=False, default=ma_hoa), encoding='utf-8')
        tr, _ = goi_rust('thong-bao', THU / f'{ten}.json', THU / f'rs_{ten}.docx')
        kh = so(THU / f'py_{ten}.docx', THU / f'rs_{ten}.docx') if tr is not None else ['không chạy']
        tg[1] += tr or 0
        dung += not kh
        if kh and len(cac) - dung < 12:
            print(f'✗ {ten}')
            for z in kh[:3]:
                print('   ', z)
    print(f'THÔNG BÁO: {dung}/{len(cac)} trùng mọi phần; Python {tg[0] * 1000 / len(cac):.1f} ms, Rust {tg[1] * 1000 / len(cac):.1f} ms')

    for so_tb in (30, 300):
        ds = [(m, d, tb) for _, m, d, tb in cac][:so_tb]
        ds = (ds * (so_tb // len(ds) + 1))[:so_tb]
        t = time.perf_counter()
        b = io.BytesIO()
        TK.merge([DD.create_notice(*x) for x in ds]).save(b)
        tp = time.perf_counter() - t
        (THU / f'py_gop_{so_tb}.docx').write_bytes(b.getvalue())
        (THU / f'gop_{so_tb}.json').write_text(json.dumps([{'mau': m, 'd': d, 'tb': tb} for m, d, tb in ds], ensure_ascii=False, default=ma_hoa), encoding='utf-8')
        tr, _ = goi_rust('gop', THU / f'gop_{so_tb}.json', THU / f'rs_gop_{so_tb}.docx')
        kh = so(THU / f'py_gop_{so_tb}.docx', THU / f'rs_gop_{so_tb}.docx') if tr is not None else ['không chạy']
        print(f'GỘP {so_tb} thông báo: {"✓ trùng" if not kh else kh[:3]}; Python {tp:.2f} s, Rust {tr} s')

    print('--- cây XML đọc rồi ghi lại, không sửa (document.xml phải như mẫu):')
    for (loai, m), tep in nguon.items():
        goi_rust('vong', tep, THU / 'vong.docx')
        kh = so(tep, THU / 'vong.docx')
        print(f'  {loai or "git"} {m}: {"✓" if not kh else kh[:2]}')
    print('--- docx-rs mở rồi lưu, không sửa:')
    for (loai, m), tep in nguon.items():
        tr, _ = goi_rust('docxrs-nguyen', tep, THU / f'dr_{loai}{m}.docx')
        if tr is None:
            continue
        kh = so(tep, THU / f'dr_{loai}{m}.docx')
        print(f'  {loai or "git"} {m}: {len(kh)} phần khác: ' + '; '.join(x.split('\n')[0][:70] for x in kh))
    goi_rust('docxrs-don', mau['dat_o'], THU / 'don_dat_o_0_khong_ky.json', THU / 'dr_don_dat_o.docx')


main()
