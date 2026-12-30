"""Đơn ĐKĐĐ, Thông báo kết quả, gộp, HTML xem trước bằng Rust (rust/crates/docx, rust/crates/don; module `banin_loi`) trùng bản Python:
từng phần của file Word so C14N (loi_rust_tep.number_docx), HTML so từng byte. Chỉ dữ liệu giả, ảnh vẽ.

Phần cần module bỏ qua khi máy chưa dựng (`cargo build --release -p banin_loi_py` trong rust/)."""

import contextlib
import io
import json
import os
import random
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from docx import Document

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'ui'))

import config  # noqa: E402
import loi_rust  # noqa: E402
import loi_rust_tep as LT  # noqa: E402
import thong_bao_kq as TK  # noqa: E402
from core import don_dang_ky as DD  # noqa: E402
from core import so_don as SD  # noqa: E402

pytestmark = pytest.mark.skipif(not (GOC / 'rust').is_dir(), reason='bản đóng gói không có rust/')
NGAY = date(2026, 11, 5)
KG, DDANH = 'Ủy ban nhân dân xã Giả', 'Xã Giả'
TRONG = {'kinh_gui': 'UBND phường Giả', 'dia_danh': 'Giả', 'ngay': NGAY}
TB = {'so': '17', 'ngay': date(2026, 2, 3), 'ngay_dk': '01/02/2026'}


def goc(f):
    """Hàm Python chưa bọc (bộ test có thể chạy với BANIN_DON_RUST đặt sẵn)."""
    return getattr(f, '__wrapped__', f)


create_form, create_notice, form_html, gop = goc(DD.create_form), goc(DD.create_notice), goc(DD.form_html), goc(TK.merge)


def _tep():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture(scope='module')
def m():
    tep = _tep()
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'don_tao'):
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def _anh(che_do, co, mau=None, **kw):
    from PIL import Image, ImageDraw
    k = Image.new(che_do, co, mau or (0, 0, 0, 0))
    ImageDraw.Draw(k).line([(20, 180), (200, 30), (380, 190), (620, 40)], fill=(0, 0, 120), width=6)
    b = io.BytesIO()
    k.save(b, **kw)
    return b.getvalue()


KY = _anh('RGBA', (640, 221), format='PNG', dpi=(144, 144))
THE = (_anh('RGB', (1013, 639), (200, 220, 240), format='JPEG', dpi=(300, 300)), _anh('RGB', (1013, 639), (240, 220, 200), format='JPEG'))


def don(mau, n=0, **kw):
    r = random.Random(n)
    d = {'ho_ten': 'Nguyễn  Văn Giả', 'nam_sinh': '05/07/1971', 'cccd': '012345678901', 'dia_chi': 'Thôn C & D <mới>, xã Giả, tỉnh Bắc Ninh',
         'dien_thoai': '0900000000', 'email': 'gia@example.com', 'giay_to': ['CCCD', 'Giấy tờ khác (bản sao)'], 'kinh_gui': KG,
         'dia_danh': DDANH, 'ngay': NGAY}
    if mau == 'nnN':
        d['cac_thua'] = [{'thua': str(r.randint(1, 900)), 'to': str(r.randint(1, 99)), 'dia_chi': 'Thôn C, xã Giả',
                          'dien_tich': f'{r.randint(1, 9)}.{r.randint(100, 999)},{r.randint(0, 99)}',
                          'loai_dat': r.choice(['LUC', 'cln', 'odt + cln']), 'thoi_han': r.choice(['15/10/2043', 'Lâu dài', '']),
                          'nguon_goc': r.choice(['Nhận chuyển nhượng', 'Nhà nước công nhận quyền sử dụng đất như giao đất có thu tiền', ''])}
                         for _ in range(n)]
        d['cac_thua'].append({'dia_chi': 'Thôn C', 'thoi_han': 'Lâu dài', 'thua': ''})          # dòng chưa nhập
    else:
        d.update(thua='12a', to='34', dia_chi_thua='Xứ đồng Mẫu, thôn C', dien_tich='1.436,35', dt_chung='36,3', loai_dat='ont+cln',
                 thoi_diem=date(1993, 10, 15), thoi_han='5/1/2043', nguon_goc='Ông cha để lại')
    return {**d, **kw}


# ô khó: kiểu lạ, chữ rời dấu, chữ dài, ô {{…}} gõ trong ô, số viết nhiều kiểu
KHO = [
    {'ho_ten': unicodedata.normalize('NFD', 'nguyễn văn tổ hợp'), 'cccd': 12345678901, 'nam_sinh': 1971, 'dien_tich': 1436.35, 'dt_chung': float('nan')},
    {'ho_ten': 'straße ǆ İ', 'dien_tich': 'khoảng 300 m2', 'dt_chung': 'x', 'thoi_han': 'ĐẾN NGÀY 1.2.2043', 'giay_to': ['', None, 'Ba', 'Bốn']},
    {'dia_chi': 'dòng một\ndòng hai\tba\x1cbốn\xa0năm', 'dien_tich': '100', 'dt_chung': '100,05', 'thoi_diem': '1993', 'loai_dat': 'Đất ở + vườn'},
    {'nguon_goc': 'có {{NGAY}} và {{HO_TEN}}', 'dia_chi': '{{EMAIL}}', 'email': '{{NGAY}}', 'thoi_diem': None, 'dien_tich': '-5,25', 'giay_to': ()},
    {'ho_ten': 'x' * 300, 'kinh_gui': 'Uỷ  ban nhân dân xã ' + 'Dài ' * 40, 'dia_danh': 'Đ', 'dien_tich': '1,2,3', 'thoi_han': '٣/٤/2043',
     'giay_to': ['a' * 500, '', 'c']},
    {'ngay': None, 'kinh_gui': '', 'dia_danh': None, 'thoi_han': '-/-', 'dien_tich': '300', 'dt_chung': '0'},
]


def mau_kho(tu, ra):
    """Ô {{…}} chia ba run khác định dạng, đầu / chân trang có ảnh + số trang, bảng lồng, dấu trang, chú thích XML, ô gộp dọc, ảnh sẵn trong
    mẫu trùng ảnh CCCD, phần không tới được, đích quan hệ tuyệt đối."""
    import zipfile

    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Mm
    from docx.text.run import Run
    doc = Document(tu)
    for p in doc.paragraphs:
        if '{{HO_TEN}}' in p.text:
            for r in list(p.runs):
                if r.text == '{{HO_TEN}}':
                    r.text = '{{HO'
                    for chu, kieu in (('_T', 'italic'), ('EN}}', 'underline')):
                        x = OxmlElement('w:r')
                        r._r.addnext(x)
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
    s.header.paragraphs[0].text = 'Mẫu số 15 — {{KHONG_DUNG}}'
    s.header.paragraphs[0].add_run().add_picture(io.BytesIO(KY), height=Mm(6))
    f = s.footer.paragraphs[0]
    f.text = 'Trang '
    for loai, chu in (('begin', None), (None, 'PAGE'), ('end', None)):
        x = OxmlElement('w:fldChar' if loai else 'w:instrText')
        if loai:
            x.set(qn('w:fldCharType'), loai)
        else:
            x.text = chu
        f.add_run()._r.append(x)
    doc.add_picture(io.BytesIO(THE[0]), width=Mm(30))
    doc.tables[0].rows[0].cells[0].add_table(1, 2).rows[0].cells[0].text = 'bảng lồng'
    t = doc.add_table(3, 3)
    t.cell(0, 0).merge(t.cell(2, 1)).text = 'gộp {{NAM}}'
    t.cell(0, 2).text = 'X, ngày {{NGAY}} tháng {{THANG}} năm {{NAM}} x'
    t.cell(1, 2).text = '(Ký, ghi rõ họ tên)'
    doc.element.body.insert(1, parse_xml(f'<w:p {nsdecls("w")}><w:r><w:t xml:space="preserve">a </w:t><w:ptab w:relativeTo="margin" w:alignment="left" w:leader="none"/><w:t><!--c-->b</w:t>'
                                         '<w:br w:type="page"/><w:t>sau ngắt trang</w:t></w:r></w:p>'))
    b = io.BytesIO()
    doc.save(b)
    z = zipfile.ZipFile(b)
    with zipfile.ZipFile(ra, 'w', zipfile.ZIP_DEFLATED) as w:
        for ten in z.namelist():
            x = z.read(ten)
            if ten == 'word/_rels/document.xml.rels':
                x = x.replace(b'Target="styles.xml"', b'Target="/word/styles.xml"')
            w.writestr(ten, x)
        w.writestr('word/thua_ra.xml', '<a/>')


@pytest.fixture(scope='module')
def mau(tmp_path_factory):
    """{(loại, mẫu): đường dẫn}"""
    ra = {('git', k): Path(getattr(config, v[1])) for k, v in DD.FORM_TYPES.items()}
    tm = tmp_path_factory.mktemp('mau')
    for k, v in DD.FORM_TYPES.items():
        mau_kho(getattr(config, v[1]), tm / f'{k}.docx')
        ra['kho', k] = tm / f'{k}.docx'
    return ra


def rust_don(m, tep, ma, d):
    ky, the = d.get('chu_ky'), [a for a in (d.get('anh_cccd') or ()) if a]
    o = {k: v for k, v in d.items() if k not in ('chu_ky', 'anh_cccd')}
    return m.don_tao(Path(tep).read_bytes(), Path(tep).name, ma, o, KG, DDANH, datetime.now(timezone(timedelta(hours=7))).date(), ky, the)


def _mac_dinh(mp):
    """Giá trị mặc định khi ô Kính gửi / địa danh trống, cố định cho cả hai bản."""
    mp.setattr(DD, 'default_addressee', lambda *a: KG)
    mp.setattr(DD, 'default_place', lambda: DDANH)


@pytest.fixture
def dia_ban(monkeypatch):
    _mac_dinh(monkeypatch)


def cac_don():
    for ma in DD.FORM_TYPES:
        for n in ((0, 3, 25) if ma == 'nnN' else (0,)):
            yield ma, {**don(ma, n), 'chu_ky': KY, 'anh_cccd': THE}
            yield ma, don(ma, n, dt_chung='', thoi_diem='1993', anh_cccd=(None, THE[1]))
            yield ma, dict(TRONG)
        yield from ((ma, {**don(ma, 2), **k}) for k in KHO)
    yield 'nnN', don('nnN', 0, cac_thua=[{'thua': 1, 'to': 2.5, 'dien_tich': None, 'nguon_goc': 'a\nb'}, {'ghi_chu': 'x'}, {}])


@pytest.mark.parametrize('loai', ['git', 'kho'])
def test_don_trung_ban_python(m, mau, dia_ban, monkeypatch, loai):
    n, lech = 0, []
    for ma, d in cac_don():
        monkeypatch.setattr(config, DD.FORM_TYPES[ma][1], mau[loai, ma])
        p = create_form(ma, d)
        n += 1
        if ma == 'nnN':             # trang Danh sách các thửa đất khổ ngang (27/11/2026): bản Rust chưa dựng → nhường
            with pytest.raises(m.KhongChac):
                rust_don(m, mau[loai, ma], ma, d)
            continue
        r = rust_don(m, mau[loai, ma], ma, d)
        khac = LT.number_docx(DD.docx_bytes(p), r.ghi())
        # HTML dựng từ cây đang có và từ file đã ghi
        khac += ['html'] * (form_html(p) != r.html()) + ['html2'] * (form_html(p, 'a<b', auto_print=True) != m.docx_mo(r.ghi()).html('a<b', tu_in=True))
        if khac:
            lech.append((ma, n, khac))
    assert n == 34 and not lech, lech


def test_chung_quyen_nhuong_python(m, mau, dia_ban):
    """Đơn chung quyền (trang Mẫu số 15a — 27/11/2026): bản Rust chưa dựng → KhongChac (bản Python làm); chung_quyen None như không có;
    HTML của tài liệu nhiều phần → KhongChac."""
    d = don('nn1', 0)
    with pytest.raises(m.KhongChac):
        rust_don(m, mau['git', 'nn1'], 'nn1', {**d, 'chung_quyen': []})
    assert rust_don(m, mau['git', 'nn1'], 'nn1', {**d, 'chung_quyen': None}).ghi() == rust_don(m, mau['git', 'nn1'], 'nn1', d).ghi()
    with pytest.raises(m.KhongChac):
        m.docx_mo(DD.docx_bytes(create_form('nn1', {**d, 'chung_quyen': [{'ho_ten': 'B'}]}))).html()


def cac_thong_bao():
    for ma in DD.FORM_TYPES:
        for n in (range(0, 46) if ma == 'nnN' else (0,)):
            yield ma, don(ma, n), TB
            yield ma, don(ma, n, giay_to=[], nam_sinh=''), {'so': '', 'ngay': NGAY, 'xac_nhan': '  - Ý một;\n\n- Ý hai.  ' + 'dài ' * 60, 'noi_nhan': 'a\nb\nc'}
    yield 'dat_o', dict(TRONG), TB
    yield 'dat_o', don('dat_o', giay_to=['.' * 136]), {'so': '5/KHAC', 'ngay': None, 'noi_nhan': None}
    for k in KHO:
        yield 'dat_o', {**don('dat_o'), **k}, {}
        yield 'nnN', {**don('nnN', 4), **k}, None


@pytest.fixture(scope='module')
def thong_bao_py():
    """[(mẫu, ô đơn, ô thông báo, file bản Python, HTML bản Python)] — dựng một lần, bản Python chậm."""
    ra = []
    with pytest.MonkeyPatch.context() as mp:
        _mac_dinh(mp)
        for ma, d, tb in cac_thong_bao():
            p = create_notice(ma, d, tb)
            ra.append((ma, d, tb, DD.docx_bytes(p), form_html(p, 'Thông báo', font='Times New Roman')))
    return ra


def test_thong_bao_trung_ban_python(m, thong_bao_py):
    lech = []
    for i, (ma, d, tb, p, h) in enumerate(thong_bao_py):
        r = m.tb_tao(ma, d, tb or {}, KG, DDANH, datetime.now(timezone(timedelta(hours=7))).date())
        khac = LT.number_docx(p, r.ghi()) + ['html'] * (h != r.html('Thông báo', phong='Times New Roman'))
        if khac:
            lech.append((ma, i, khac))
    assert len(thong_bao_py) == 110 and not lech, lech[:5]


@pytest.mark.parametrize('so', [1, 30, 300])
def test_gop_trung_ban_python(m, thong_bao_py, so):
    ds = (thong_bao_py * (so // len(thong_bao_py) + 1))[:so]
    p = DD.docx_bytes(gop([Document(io.BytesIO(x[3])) for x in ds]))
    r = m.tb_gop([m.tb_tao(ma, d, tb or {}, KG, DDANH, datetime.now(timezone(timedelta(hours=7))).date()) for ma, d, tb, *_ in ds]).ghi()
    assert LT.number_docx(p, r) == []
    assert LT.number_docx(p, m.tb_gop([m.docx_mo(x[3]) for x in ds]).ghi()) == []


def loi_cua(f, *a):
    try:
        f(*a)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)
    return None


def test_ky_tu_dieu_khien_nem_loi_nhu_python(m, mau, dia_ban):
    for ma in DD.FORM_TYPES:
        for kt in '\x00\x01\x08\x0b\x0e\x1b\x1f\x7f\x85\ufffe\uffff':
            for k in ('ho_ten', 'giay_to', 'kinh_gui', 'ho_ten_khong_dung'):
                d = don(ma, 1, **{k: [f'a{kt}b'] if k == 'giay_to' else f'a{kt}b'})
                p = loi_cua(create_form, ma, d)
                assert p is None or p[0] == 'ValueError'
                r = loi_cua(rust_don, m, mau['git', ma], ma, d)
                # nnN: bản Rust nhường trước khi đọc ô (trang danh sách khổ ngang — 27/11/2026), bản Python làm và báo lỗi của nó
                assert r == p or (ma == 'nnN' and r[0] == 'KhongChac'), (ma, kt, k)
                q = loi_cua(create_notice, ma, d, {'xac_nhan': f'x{kt}y'})
                assert q == loi_cua(m.tb_tao, ma, d, {'xac_nhan': f'x{kt}y'}, KG, DDANH, NGAY), (ma, kt, k)


def test_loi_mau(m, mau, dia_ban, monkeypatch, tmp_path):
    """Mẫu thêm ô lạ: cùng ValueError; file hỏng / không phải Word / mẫu thiếu kiểu bảng: bản Rust nhường."""
    doc = Document(mau['git', 'dat_o'])
    doc.add_paragraph('{{O_LA}} {{A_KHAC}}')
    doc.add_table(1, 1).cell(0, 0).text = '{{TRONG_BANG}}'
    f = tmp_path / 'Mẫu lạ.docx'
    doc.save(f)
    monkeypatch.setattr(config, DD.FORM_TYPES['dat_o'][1], f)
    p = loi_cua(create_form, 'dat_o', don('dat_o'))
    assert p[0] == 'ValueError' and p == loi_cua(rust_don, m, f, 'dat_o', don('dat_o'))
    (tmp_path / 'hong.docx').write_bytes(b'PK\x03\x04hong')
    for tep, ma in ((tmp_path / 'hong.docx', 'dat_o'), (GOC / 'README.md', 'nn1')):
        with pytest.raises(m.KhongChac):
            rust_don(m, tep, ma, don(ma))
    with pytest.raises(m.KhongChac):
        rust_don(m, mau['git', 'dat_o'], 'dat_o', don('dat_o', chu_ky=b'GIF89a' + b'\0' * 60))
    with pytest.raises(m.KhongChac):
        rust_don(m, mau['git', 'dat_o'], 'dat_o', don('dat_o', dien_tich='1e3'))
    with pytest.raises(TypeError):
        m.tb_tao('dat_o', don('dat_o', thua=object()), {}, KG, DDANH, NGAY)


def _sua_mau(tep, sua=None, phan=None):
    """Mẫu (bytes) với document.xml đổi bằng hàm `sua`, thay / thêm các phần trong `phan`."""
    import zipfile
    z = zipfile.ZipFile(tep)
    d = {t: z.read(t) for t in z.namelist()}
    if sua:
        d['word/document.xml'] = sua(d['word/document.xml'])
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as w:
        for t, x in {**d, **(phan or {})}.items():
            w.writestr(t, x)
    return b.getvalue()


def _than(x):
    return lambda doc: doc.replace(b'<w:body>', b'<w:body>' + x.encode(), 1)


def test_file_doc_hai(m, mau, tmp_path):
    """File độc / hỏng: bản Rust nhường, không chết tiến trình (tràn ngăn xếp, hết bộ nhớ), không treo."""
    import zipfile
    g = mau['git', 'dat_o']
    R, NS = 'word/_rels/document.xml.rels', 'http://schemas.openxmlformats.org/package/2006/relationships'
    rels = zipfile.ZipFile(g).read(R).decode()
    q = '<Relationship Id="rIdz{}" Type="x" Target="{}"/>'

    def noi(x):
        return {R: rels.replace('</Relationships>', x + '</Relationships>')}
    chuoi = {f'word/z{i}.xml': '<a/>' for i in range(401)}
    chuoi |= {f'word/_rels/z{i}.xml.rels': f'<Relationships xmlns="{NS}">{q.format(i, f"z{i + 1}.xml")}</Relationships>' for i in range(400)}
    o_gop = '<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="4000000000"/></w:tcPr><w:p/></w:tc></w:tr></w:tbl>'
    ca = {'sâu': _sua_mau(g, _than('<w:sdt>' * 300000 + '</w:sdt>' * 300000)),
          'bảng sâu': _sua_mau(g, _than('<w:tbl><w:tr><w:tc>' * 5000 + '</w:tc></w:tr></w:tbl>' * 5000)),
          'chuỗi quan hệ': _sua_mau(g, None, {**noi(q.format('', 'z0.xml')), **chuoi}),
          'nhiều quan hệ': _sua_mau(g, None, noi(''.join(q.format(i, 'styles.xml') for i in range(50000)))),
          'nhiều phần': _sua_mau(g, None, {f'a/{i}': '' for i in range(3000)}),
          'bom': _sua_mau(g, _than(' ' * (65 << 20))), 'bom phần khác': _sua_mau(g, None, {'word/settings.xml': ' ' * (65 << 20)}),
          'ô gộp': _sua_mau(g, _than(o_gop)), 'thực thể': _sua_mau(g, lambda d: d.replace(b'{{HO_TEN}}', b'&la;')),
          'DOCTYPE': _sua_mau(g, lambda d: d.replace(b'<w:document', b'<!DOCTYPE a [<!ENTITY x "y">]><w:document', 1)),
          'ký tự cấm': _sua_mau(g, _than('<w:p a="&#1;"/>')), 'tiền tố chưa khai': _sua_mau(g, _than('<zz:a/>')),
          'ra ngoài gói': _sua_mau(g, None, noi(q.format('', '../../../ngoai.xml'))), 'kiểu hỏng': _sua_mau(g, None, {'word/styles.xml': '<w:styles'})}
    hong = bytearray(g.read_bytes())
    hong[hong.index(b'word/styles.xml') + 400] ^= 0x55
    ca['CRC'] = bytes(hong)
    f = tmp_path / 'x.docx'
    chay_duoc = []
    for ten, b in ca.items():
        f.write_bytes(b)
        try:
            rust_don(m, f, 'dat_o', don('dat_o'))
            chay_duoc.append(ten)
        except m.KhongChac:
            pass
    assert not chay_duoc


def test_mau_le_0_chu_thich(m, mau, dia_ban, monkeypatch, tmp_path):
    """Lề 0 (python-docx coi như thiếu → 1 inch), khoảng trắng trước chú thích trong w:t (python-docx bỏ): nhường, không ra file lệch."""
    import re
    f = tmp_path / 'x.docx'
    for ma, sua in (('nnN', lambda d: re.sub(rb'w:left="[0-9]+"', b'w:left="0"', d)), ('dat_o', _than('<w:p><w:r><w:t> <!--c-->b</w:t></w:r></w:p>'))):
        f.write_bytes(_sua_mau(mau['git', ma], sua))
        monkeypatch.setattr(config, DD.FORM_TYPES[ma][1], f)
        create_form(ma, don(ma, 2))                                   # bản Python chạy được
        with pytest.raises(m.KhongChac):
            rust_don(m, f, ma, don(ma, 2))


def test_anh_nhieu_dang(m, mau, dia_ban):
    """Ảnh chữ ký / thẻ nhiều dạng: cùng cỡ với python-docx hay nhường."""
    from PIL import Image
    ra = []
    k = Image.new('RGB', (300, 111), (1, 2, 3))
    for dinh_dang, kw in (('PNG', {}), ('PNG', {'dpi': (96.5, 72)}), ('JPEG', {'dpi': (0, 0)}), ('JPEG', {'dpi': (113, 57), 'progressive': True}), ('GIF', {}),
                          ('BMP', {}), ('JPEG', {'exif': b'Exif\0\0II*\0\x08\0\0\0\0\0\0\0\0\0'}), ('TIFF', {})):
        b = io.BytesIO()
        k.save(b, dinh_dang, **kw)
        ra.append(b.getvalue())
    exif = ra[6]
    i = exif.index(b'\xff\xe1')
    ra.append(b'\xff\xd8' + exif[i:])                             # chỉ Exif, không JFIF
    nhuong = 0
    for a in ra:
        d = don('nn1', chu_ky=a, anh_cccd=(a,))
        try:
            r = rust_don(m, mau['git', 'nn1'], 'nn1', d).ghi()
        except m.KhongChac:
            nhuong += 1
            continue
        assert LT.number_docx(DD.docx_bytes(create_form('nn1', d)), r) == []
    assert nhuong == 3                                            # GIF, BMP, TIFF


def test_css_js_chep_dung(m):
    d = GOC / 'rust' / 'crates' / 'don' / 'src' / 'html'
    assert [(d / f).read_text(encoding='utf-8') for f in ('don.css', 'don.js', 'tu_in.js')] == [DD._CSS, DD._JS, DD._PRINT_JS]


def test_mau_trang_la_mau_cua_python_docx():
    import docx
    assert (GOC / 'rust/crates/don/src/mac_dinh.docx').read_bytes() == (Path(docx.__file__).parent / 'templates' / 'default.docx').read_bytes()


# ---------------------------------------------------------------- chữ, sổ số
def test_chu_ten_file(m, mau):
    import don_word as DW
    for ma in DD.FORM_TYPES:
        for d in (don(ma, 3), TRONG, *KHO, {'ho_ten': 'a/b:c* "d"', 'to': '1/2', 'thua': ' 3 4'}):
            assert m.don_ten_file(ma, d) == DD.form_filename(ma, d)
            assert m.don_ten_file_tb(ma, d) == DD.notice_filename(ma, d)
        assert m.don_kinh_gui_trong_mau(mau['git', ma].read_bytes()) == 'Ủy ban nhân dân phường Việt Yên'
    for x in ('Xã Cẩm Lý', 'Phường', '', 'PHƯỜNG  A B', ' x'):
        assert m.don_kinh_gui_tu(x) == DW.longitude_send_from(x)
    r = random.Random(1)
    for v in ['1.436,35', '12,05', 'x', None, 3, 2.25, '0,05', '-1', '1_0,5', 'nan', *(''.join(r.choices('0123456789.,- ', k=r.randint(1, 9))) for _ in range(3000))]:
        try:
            x = m.don_dien_tich_in(v)
        except m.KhongChac:
            continue
        assert x == DD._area_text(v), v


SO_DS = [{'nam': 2026, 'so': 1, 'ma': 'A', 'ngay': '2026-11-01', 'phien': 'p'}, {'nam': 2026, 'so': 2, 'ma': 'B', 'ngay': '2026-11-01'},
         {'nam': 2026, 'so': 5, 'ma': 'E', 'ngay': '2026-11-02', 'them': [1]}, {'nam': 2025, 'so': 9, 'ma': 'Z', 'ngay': '2025-12-30'}]


def test_so_thong_bao(m, tmp_path):
    for so_dau in (None, 0, 4, 100):
        for ma in (['b', 'C', 'D'], [], ['Z', 'x', 'y', 'a']):
            for ngay in (date(2026, 11, 20), date(2027, 1, 3)):
                p = TK.assign_numbers(SO_DS, ma, ngay, so_dau)
                assert m.tb_cap_so(SO_DS, ma, ngay, so_dau) == p
    f = tmp_path / 'so_thong_bao.json'
    assert m.tb_doc_so(f.name, None) == TK.read_number(f)
    for s in (json.dumps({'cap': SO_DS}), '{"cap": [{"nam": 2026, "so": 3, "ma": "A"}, {"so": "x"}, 5]}', '[]', '{"cap": {}}', '{}', '"x"', '3', 'null', '2.5', 'true'):
        f.write_text(s, encoding='utf-8')
        assert loi_cua(m.tb_doc_so, f.name, s) == loi_cua(TK.read_number, f)
        if loi_cua(TK.read_number, f) is None:
            assert m.tb_doc_so(f.name, s) == TK.read_number(f)
    with pytest.raises(m.KhongChac):
        m.tb_doc_so('a', '{hỏng')
    for x in ('/x/BaoCao_ThuThap_OCR_an_duc_16-11-2026.xlsx', 'a.b.xlsx', 'khac', '.an'):
        assert m.tb_ten_file(x) == TK.filename(x)


def tra(to, thua):
    """Danh sách Bước 1 giả (như hàm land_kind_step1 trả về)."""
    to, thua = TK._text(to).strip(), TK._text(thua).strip()
    return {('5', '6'): 'LUC', ('7', '8'): 'ONT'}.get((to, thua), '') if to and thua else ''


GTRI = [None, '', ' ', '5', 5, 5.0, 6, '6', 2.5, 'ONT', 'ONT+CLN', 'luc', date(2001, 2, 3), '1999', '٣٤٥٦', 'Chết', True]


def test_du_lieu_dong_va_don(m):
    r = random.Random(7)
    cot = ['H', 'I', 'J', 'L', 'T', 'U', 'V', 'W', 'X', 'Z', 'AA', 'AB', '_thoi_han', '_thoi_diem', '_file_gt']
    for i in range(400):
        dong = [{c: r.choice(GTRI) for c in cot if r.random() < 0.9} for _ in range(r.choice([1, 1, 2, 4]))]
        t = tra if i % 3 else None
        assert m.tb_du_lieu_dong(dong, t) == TK.row_data(dong, t), dong
        th = {k: r.choice(GTRI) for k in ('thua', 'to', 'loai_dat', 'thoi_han') if r.random() < 0.8}
        bd = (r.choice(GTRI), r.choice(GTRI))
        th2 = dict(th)
        n = TK.fill_blank_fields(th2, t, bd)
        assert m.tb_bu_o_trong(th, t, bd) == (n, th2)
    for rr in ({'mau': 'nn1', 'du_lieu': {'a': 1, 'thoi_diem_ngay': '1993-10-15', 'thoi_diem': 'x'}, 'tao_luc': '2026-11-05T10:00:00'},
               {'mau': 'nn1', 'du_lieu': {'thoi_diem_ngay': 'sai'}, 'tao_luc': 'sai'}, {'mau': 'x', 'du_lieu': {}}, {'mau': 'nn1', 'du_lieu': None},
               {'mau': None, 'du_lieu': {}}, {'mau': 'nnN', 'du_lieu': {'thoi_diem_ngay': ''}, 'tao_luc': None},
               {'mau': 'dat_o', 'du_lieu': {'thoi_diem_ngay': '19931015', 'b': 2}, 'tao_luc': '20261105'}):
        assert m.tb_du_lieu_don(rr) == TK.data_form(rr, DD.FORM_TYPES)


def _ghi_don(goc_, i, r):
    p = goc_ / f'{i:02d}.11' / str(i) / SD.RECORD_FILE
    p.parent.mkdir(parents=True)
    p.write_text(r if isinstance(r, str) else json.dumps(r, ensure_ascii=False), encoding='utf-8')


def test_don_da_luu_va_xuat(m, tmp_path, monkeypatch, capsys, dia_ban):
    """Bước 5 [7] trọn: cùng file Word, cùng sổ, cùng dòng in, cùng tóm tắt."""
    kho = tmp_path / 'nhap_don'
    luu = {'trang_thai': SD.SAVED, 'mau': 'nn1', 'du_lieu': don('nn1', loai_dat='', thua='6', to='5', ngay=None, thoi_diem='1993')}
    _ghi_don(kho, 1, {**luu, 'ma': 'CHUACOGIAY_1_2_3', 'tao_luc': '2026-11-01T08:00:00', 'cap_nhat_luc': '2026-11-02T08:00:00'})
    _ghi_don(kho, 2, {**luu, 'ma': 'chuacogiay_1_2_3', 'tao_luc': '2026-11-01T09:00:00', 'du_lieu': {'ho_ten': 'cũ'}})
    _ghi_don(kho, 3, {**luu, 'ma': 'CHUACOGIAY_1_2_4', 'mau': 'nnN', 'tao_luc': 'x',
                      'du_lieu': {'cac_thua': [{'thua': '8', 'to': '7'}, {'thua': '1', 'to': '1'}, {'thua': ''}]}})
    _ghi_don(kho, 4, {**luu, 'ma': 'CHUACOGIAY_1_2_5', 'trang_thai': SD.DELETED})
    _ghi_don(kho, 5, '{hỏng')
    _ghi_don(kho, 6, '[]')
    tep = [f.read_text(encoding='utf-8') for f in sorted(kho.glob(f'*/*/{SD.RECORD_FILE}'))]
    da_luu = TK.saved_forms(kho)
    assert m.tb_don_da_luu(tep) == da_luu and len(da_luu) == 2

    def dong(ma, **kw):
        return {'_ma_ho_so': ma, 'C': ma, '_phien': 'ddk_thu', 'H': 'Người Giả', 'T': '5', 'U': '6', 'X': 'Thôn', 'AA': 12.5, **kw}
    rows = [dong('CHUACOGIAY_1_2_3'), dong('GCN1', C='AA 123456'), dong('CHUACOGIAY_1_2_4'), dong('CHUACOGIAY_1_2_5', Z='ONT'),
            dong('CHUACOGIAY_1_2_6', T='9'), dong('CHUACOGIAY_1_2_6', U='7'), dong('CHUACOGIAY_1_2_7', H='a\x01b'), dong('CHUACOGIAY_1_2_8', T='9')]
    # đơn đã lưu của CHUACOGIAY_1_2_7 không có → theo dòng; chữ có ký tự điều khiển: _gon không bỏ → hồ sơ lỗi ở cả hai bản
    so_ds = [{'nam': 2026, 'so': 3, 'ma': 'CHUACOGIAY_1_2_5', 'ngay': '2026-10-01', 'phien': 'cu'},
             {'nam': 2026, 'so': 4, 'ma': 'CHUACOGIAY_1_2_6', 'ngay': None}, {'nam': 2026, 'so': 8, 'ma': 'khac', 'ngay': '2026-10-01'}]
    td = {'LOCALITY_DIR': str(tmp_path / 'db'), 'FORM_ENTRY_DIR': str(kho)}
    monkeypatch.setattr(TK, 'land_kind_step1', lambda: tra)
    monkeypatch.setattr(TK, 'saved_forms', lambda g: da_luu)
    monkeypatch.setattr(TK, '_core', lambda: (DD, SD))
    for cac, so_dau in ((rows, None), (rows, 7), (rows[1:2], None), (rows[6:7], None), ([], None), (rows[:1], 1)):
        so_p = TK.paths(td)
        so_p.parent.mkdir(parents=True, exist_ok=True)
        so_p.write_text(json.dumps({'cap': so_ds}), encoding='utf-8')
        bc = tmp_path / 'BaoCao_ThuThap_OCR_thu.xlsx'
        capsys.readouterr()
        out, tom = TK.export(cac, bc, NGAY, so_dau, td)
        in_ra = capsys.readouterr().out.splitlines()
        cap = json.loads(so_p.read_text(encoding='utf-8'))['cap'][len(so_ds):]
        luc = cap[0]['luc'] if cap else ''
        tep_r, cap_r, dong_r, tom_r = m.tb_xuat(cac, bc.name, so_ds, da_luu, NGAY, so_dau, tra, luc, KG, DDANH, NGAY)
        assert in_ra[1:] == ['[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...', *dong_r]
        assert tom_r == tom and list(tom_r) == list(tom) and cap_r == cap
        assert (tep_r is None) == (out is None)
        if out:
            assert tep_r[0] == out.name and LT.number_docx(out.read_bytes(), tep_r[1].ghi()) == []


# ---------------------------------------------------------------- công tắc
def test_mac_dinh_khong_boc():
    if not LT.MODE:
        assert not any(hasattr(f, '__wrapped__') for f in (DD.create_form, DD.create_notice, DD.form_html, TK.merge))


def test_che_do_1_chay_ban_rust(m, dia_ban, tmp_path):
    t_don = LT.choose(DD._rust_form, m, '1')(create_form)
    t_tb = LT.choose(DD._rust_notice, m, '1')(create_notice)
    t_html, t_gop = LT.choose_html(m, '1')(form_html), LT.choose_merge(m, '1')(gop)
    d = don('nn1', 3, chu_ky=KY, anh_cccd=THE)
    a = t_don('nn1', d)
    p = create_form('nn1', d)
    assert isinstance(a, LT.RustDocument) and t_html(a, 'x') == form_html(p, 'x') and a.is_pristine()
    assert LT.number_docx(DD.docx_bytes(p), DD.docx_bytes(a)) == []
    a.save(tmp_path / 'a.docx')
    assert LT.number_docx(DD.docx_bytes(p), (tmp_path / 'a.docx').read_bytes()) == []
    g = t_gop([t_tb('nn1', don('nn1'), {'ngay': NGAY}) for _ in range(3)])
    gp = gop([create_notice('nn1', don('nn1'), {'ngay': NGAY}) for _ in range(3)])
    assert isinstance(g, LT.RustDocument) and LT.number_docx(DD.docx_bytes(gp), DD.docx_bytes(g)) == []
    # hỏi thứ khác → python-docx; đã sửa qua python-docx thì ghi bản đã sửa, gộp bằng Python
    assert [x.text for x in a.paragraphs] == [x.text for x in p.paragraphs] and not a.is_pristine()
    a.add_paragraph('thêm')
    assert 'thêm' in Document(io.BytesIO(DD.docx_bytes(a))).paragraphs[-1].text
    b = t_tb('nn1', don('nn1'), {'ngay': NGAY})
    b.paragraphs  # noqa: B018
    g = t_gop([b, t_tb('nn1', don('nn1'), {'ngay': NGAY}), t_tb('nn1', don('nn1'), {'ngay': NGAY})])
    assert LT.number_docx(DD.docx_bytes(gp), DD.docx_bytes(g)) == []
    # nhường
    q = t_don('dat_o', don('dat_o', chu_ky=_anh('RGB', (50, 50), format='GIF')))
    assert not isinstance(q, LT.RustDocument) and t_html(q) == form_html(q)
    with pytest.raises(ValueError, match='XML compatible'):
        t_don('dat_o', don('dat_o', ho_ten='a\x01'))


def test_tai_lieu_nhu_document(m, dia_ban, tmp_path):
    """Vỏ RustDocument: ghi nhiều lần / nhiều luồng, chép, đóng gói không vòng lặp vô tận, lỗi ghi file cùng loại với python-docx."""
    import copy
    import pickle
    from concurrent.futures import ThreadPoolExecutor
    t = LT.choose(DD._rust_form, m, '1')(create_form)('dat_o', don('dat_o', chu_ky=KY))
    t_html = LT.choose_html(m, '1')(form_html)
    b = DD.docx_bytes(t)
    with ThreadPoolExecutor(8) as ex:
        assert set(ex.map(lambda _: DD.docx_bytes(t), range(40))) == {b}
        assert len(set(ex.map(lambda _: t_html(t), range(40)))) == 1
    assert DD.docx_bytes(copy.copy(t)) == b
    for ham in (copy.deepcopy, pickle.dumps):                     # Document của python-docx cũng không đóng gói được
        with pytest.raises(TypeError):
            ham(t)
    assert t.is_pristine() and not hasattr(t, 'khong_co')
    for f in (tmp_path, tmp_path / 'chua_co' / 'a.docx'):
        with pytest.raises(OSError):
            t.save(f)


def test_loi_la_o_ban_rust_khong_lot_ra(m, dia_ban, caplog):
    """Lỗi bất kỳ ở phần gọi Rust hay phần so: chế độ 1 chạy bản Python, chế độ so trả bản Python và chỉ ghi tên hàm."""
    LT.DIFFS.clear()
    d = don('dat_o')
    a = DD.docx_bytes(create_form('dat_o', d))

    def hong(m_, mau, d):
        raise RuntimeError('Nguyễn Văn Giả')
    for che in ('1', 'so'):
        assert LT.number_docx(a, DD.docx_bytes(LT.choose(hong, m, che)(create_form)('dat_o', d))) == []
    assert not LT.DIFFS

    class Hong:
        def ghi(self):
            raise m.KhongChac('Nguyễn Văn Giả')
    with caplog.at_level('WARNING', logger='loi_rust'):
        assert LT.number_docx(a, DD.docx_bytes(LT.choose(lambda *x: Hong(), m, 'so')(create_form)('dat_o', d))) == []
    assert LT.DIFFS['create_form'] == 1 and 'Nguyễn' not in caplog.text

    def loi_py(mau, d):                                           # bản Python lỗi khác ValueError trong khi bản Rust chạy được
        raise IndexError('x')
    with pytest.raises(IndexError):
        LT.choose(DD._rust_form, m, 'so')(loi_py)('dat_o', d)
    assert LT.DIFFS['loi_py'] == 1
    with pytest.raises(AttributeError, match='element'):          # không phải file Word: lỗi của bản Python, không phải của phần so
        LT.choose_html(m, 'so')(form_html)('không phải Document')
    LT.DIFFS.clear()


def test_che_do_so(m, dia_ban, caplog):
    LT.DIFFS.clear()
    d = don('dat_o')
    s = LT.choose(DD._rust_form, m, 'so')(create_form)
    assert not isinstance(s('dat_o', d), LT.RustDocument)
    assert LT.choose_html(m, 'so')(form_html)(create_form('dat_o', d)) and not LT.DIFFS
    LT.choose_merge(m, 'so')(gop)([create_notice('nn1', don('nn1'), {'ngay': NGAY}) for _ in range(2)])
    with pytest.raises(ValueError):
        s('dat_o', don('dat_o', ho_ten='a\x01'))
    assert not LT.DIFFS

    def sai(m_, mau, d):
        return DD._rust_form(m_, mau, {**d, 'ho_ten': 'Nguyễn Văn Sai'})
    with caplog.at_level('WARNING', logger='loi_rust'):
        LT.choose(sai, m, 'so')(create_form)('dat_o', d)
    assert LT.DIFFS['create_form'] == 1 and 'create_form, 1 phần' in caplog.text and 'Nguyễn' not in caplog.text
    with contextlib.suppress(ValueError):
        LT.choose(sai, m, 'so')(create_form)('dat_o', don('dat_o', ho_ten='a\x01'))
    assert LT.DIFFS['create_form'] == 2
    LT.DIFFS.clear()
