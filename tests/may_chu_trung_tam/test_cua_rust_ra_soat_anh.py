"""Ảnh trang hồ sơ của trang Rà soát qua cửa Rust (rust/crates/may_chu/src/tuyen/ra_soat_anh.rs, tep/ra_soat_anh.rs, pdf_trang.rs) —
GĐ5 "đẩy xử lý ảnh sang máy thợ", GĐ E:
- GET /ra-soat-dong/{id}/trang-anh: trùng TỪNG BYTE bản Python (pdfium dựng ảnh để đo cỡ; bản Rust tính cỡ từ hộp trang PDF). PDF viết
  tay trong test để điều khiển MediaBox / CropBox / /Rotate / kế thừa theo cây trang / số thập phân lạ, cả một bộ hộp ngẫu nhiên;
- GET /ra-soat-dong/{id}/anh: bản Rust trả nguyên luồng JPEG nhúng + header x-banin-xoay (trình duyệt xoay) — so ảnh giải mã sau khi xoay
  như Pillow với ảnh bản Python theo ngưỡng; trang không phải một ảnh phủ kín (vẽ vector, /Rotate, CropBox nhỏ hơn ảnh) thì bản Rust
  nhường; nhật ký lượt xem trong CSDL như nhau.
Dùng máy chủ Python + cửa `rust ghi *` có kho tệp của test_cua_rust_ghi_nhap (bỏ qua khi chưa dựng banin-may-chu)."""

import hashlib
import io
import random

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageStat

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *` có kho tệp


# ------------------------------------------------------------------------------------------------------------ PDF viết tay
def _jpeg(rong, cao, mau=(240, 235, 220), chu='GCN', q=85):
    """Ảnh quét giả (nền, khung, chữ, sọc chéo để thấy xoay sai) → JPEG."""
    im = Image.new('RGB', (rong, cao), mau)
    d = ImageDraw.Draw(im)
    d.rectangle([rong // 20, cao // 20, rong - rong // 20, cao - cao // 20], outline=(20, 20, 120), width=max(2, rong // 200))
    d.polygon([(0, 0), (rong // 3, 0), (0, cao // 4)], fill=(200, 30, 30))                     # góc trên trái đỏ: xoay sai là lộ
    for i in range(0, rong, max(8, rong // 40)):
        d.line([(i, cao // 2), (i + rong // 10, cao // 2 + cao // 10)], fill=(60, 60, 60), width=2)
    d.text((rong // 8, cao // 8), chu, fill=(0, 0, 0))
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=q)
    return b.getvalue()


def _pdf(trang, cha=''):
    """PDF từ danh sách trang. Mỗi trang: dict 'hop' (chuỗi thuộc tính hộp / Rotate ghi thẳng vào từ điển trang, vd
    '/MediaBox [0 0 595.28 841.89] /Rotate 90'), và hoặc 'jpeg' + 'cm' (ảnh DCTDecode vẽ bằng `cm`) hoặc nội dung vector; 'them': byte
    thêm vào từ điển trang (vd /Annots). `cha`: thuộc tính
    đặt ở nút /Pages (trang kế thừa)."""
    obj = [b'', b'']                                               # 1 Catalog, 2 Pages
    kids = []

    def them(b):
        obj.append(b)
        return len(obj)
    for t in trang:
        tai = b''
        if 'jpeg' in t:
            rong, cao = Image.open(io.BytesIO(t['jpeg'])).size
            mau = t.get('mau', '/DeviceRGB')
            im = them(f'<< /Type /XObject /Subtype /Image /Width {rong} /Height {cao} /ColorSpace {mau} /BitsPerComponent 8 '
                      f'/Filter /DCTDecode /Length {len(t["jpeg"])} >>\nstream\n'.encode() + t['jpeg'] + b'\nendstream')
            nd = f'q {t["cm"]} cm /Im0 Do Q'.encode()
            tai = f' /Resources << /XObject << /Im0 {im} 0 R >> >>'.encode()
        else:
            nd = b'q 0 0 1 rg 10 10 100 100 re f Q'
        c = them(f'<< /Length {len(nd)} >>\nstream\n'.encode() + nd + b'\nendstream')
        kids.append(them(f'<< /Type /Page /Parent 2 0 R {t.get("hop", "")} /Contents {c} 0 R'.encode() + tai + t.get('them', b'') + b' >>'))
    obj[0] = b'<< /Type /Catalog /Pages 2 0 R >>'
    obj[1] = f'<< /Type /Pages /Kids [{" ".join(f"{k} 0 R" for k in kids)}] /Count {len(kids)} {cha} >>'.encode()
    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    vi_tri = []
    for i, b in enumerate(obj, 1):
        vi_tri.append(len(out))
        out += f'{i} 0 obj\n'.encode() + b + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(obj) + 1}\n0000000000 65535 f \n'.encode() + b''.join(f'{v:010d} 00000 n \n'.encode() for v in vi_tri)
    out += f'trailer\n<< /Size {len(obj) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out)


def _so(r, x):
    """Số thập phân ngẫu nhiên 0–6 chữ số lẻ, dạng chữ như trong PDF."""
    return f'{x:.{r.randint(0, 6)}f}'


def _hop_ngau_nhien(r):
    """Thuộc tính hộp ngẫu nhiên: MediaBox (có khi đảo góc, tọa độ âm), CropBox (có khi lệch ra ngoài MediaBox), /Rotate."""
    x0, y0 = r.uniform(-300, 300), r.uniform(-300, 300)
    w, h = r.uniform(50, 2500), r.uniform(50, 2500)
    media = [x0, y0, x0 + w, y0 + h]
    if r.random() < 0.2:
        media = [media[2], media[3], media[0], media[1]]
    hop = '/MediaBox [' + ' '.join(_so(r, v) for v in media) + ']'
    if r.random() < 0.5:
        cx, cy = x0 + r.uniform(-20, w / 2), y0 + r.uniform(-20, h / 2)
        crop = [cx, cy, cx + r.uniform(w / 3, w * 1.2), cy + r.uniform(h / 3, h * 1.2)]
        hop += ' /CropBox [' + ' '.join(_so(r, v) for v in crop) + ']'
    if r.random() < 0.6:
        hop += f' /Rotate {r.choice([0, 90, 180, 270, -90, -270, 360, 450, 720])}'
    return hop


A4 = '/MediaBox [0 0 595.275590551 841.889763780]'
J_GCN, J_GT, J_NGANG = _jpeg(1240, 1754), _jpeg(827, 1169, (230, 240, 250), 'CCCD'), _jpeg(1754, 1240, chu='ngang')
J_XAM = Image.open(io.BytesIO(J_GCN)).convert('L')
_b = io.BytesIO()
J_XAM.save(_b, 'JPEG', quality=85)
J_XAM = _b.getvalue()

TEP = {
    # ảnh quét: một ảnh phủ kín trang (như máy quét / Pillow ghi PDF) — trang 2 ảnh xám, trang 3 ngang
    'HS-GCN.pdf': _pdf([{'hop': A4, 'jpeg': J_GCN, 'cm': '595.275590551 0 0 841.889763780 0 0'},
                        {'hop': A4, 'jpeg': J_XAM, 'cm': '595.275590551 0 0 841.889763780 0 0', 'mau': '/DeviceGray'},
                        {'hop': '/MediaBox [0 0 841.89 595.28]', 'jpeg': J_NGANG, 'cm': '841.89 0 0 595.28 0 0'}]),
    'HS-GT.pdf': _pdf([{'hop': '/MediaBox [10 20 407.2 581.3]', 'jpeg': J_GT, 'cm': '397.2 0 0 561.3 10 20'}]),
    # không đưa luồng nhúng được: vector, /Rotate của trang, CropBox nhỏ hơn ảnh, ảnh không phủ kín, có /Annots — bản Rust nhường ở /anh
    'HS-KHAC.pdf': _pdf([{'hop': A4},
                         {'hop': A4 + ' /Rotate 90', 'jpeg': J_GCN, 'cm': '595.275590551 0 0 841.889763780 0 0'},
                         {'hop': A4 + ' /CropBox [50 50 500 700]', 'jpeg': J_GCN, 'cm': '595.275590551 0 0 841.889763780 0 0'},
                         {'hop': A4, 'jpeg': J_GCN, 'cm': '300 0 0 400 0 0'},
                         {'hop': A4, 'jpeg': J_GCN, 'cm': '595.275590551 0 0 841.889763780 0 0',     # dấu / ghi chú: pdfium vẽ lên ảnh
                          'them': b' /Annots [<< /Type /Annot /Subtype /Square /Rect [50 50 300 200] /C [1 0 0] /Border [0 0 4] >>]'}]),
    # kế thừa MediaBox / Rotate từ nút /Pages, trang tự ghi đè một phần
    'HS-KE-THUA.pdf': _pdf([{}, {'hop': '/Rotate 0'}, {'hop': '/MediaBox [0 0 200.5 100.25]'}], cha='/MediaBox [0 0 612.3 1008.7] /Rotate 270'),
    # bộ hộp ngẫu nhiên (cố định hạt giống)
    'HS-NGAU-NHIEN.pdf': _pdf([{'hop': _hop_ngau_nhien(r)} for r in [random.Random(20261201)] for _ in range(60)]),
    'HS-HONG.pdf': b'%PDF-1.4\nkhong phai PDF\n',
}
SHA = {k: hashlib.sha256(v).hexdigest() for k, v in TEP.items()}
SO_TRANG = {'HS-GCN.pdf': 3, 'HS-GT.pdf': 1, 'HS-KHAC.pdf': 5, 'HS-KE-THUA.pdf': 3, 'HS-NGAU-NHIEN.pdf': 60, 'HS-HONG.pdf': 1, 'HS-MAT.pdf': 1}
TEXT = 'Số phát hành AB 400400\nÔng NGUYỄN VĂN GIẢ, sinh năm 1960\nThửa đất số 12, tờ bản đồ số 5\nDiện tích 120,5 m2'
KET_QUA = {
    'documents': [
        {'file': 'HS-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': TEXT, 'text_focus': 'AB 400400'},
                                         {'page': 2, 'rotation': -90, 'text': 'trang 2'}, {'page': 3.0, 'rotation': 450.7}]},
        {'file': 'HS-GT.pdf', 'pages': [{'page': 1, 'rotation': 180, 'text': 'CĂN CƯỚC CÔNG DÂN\nSố 012345678901', 'text_focus': 'vùng số'}]},
        {'file': 'HS-KHAC.pdf', 'pages': [{'page': n, 'rotation': 270 if n == 4 else 0} for n in range(1, 6)]},
        {'file': 'HS-GCN.pdf', 'pages': [{'page': 2, 'rotation': 270, 'text': 'trang 2 sau cùng thắng'}]},
    ],
    'rows': [
        {'_id': 'HSA#1', '_fields_src': {'C': {'file': 'HS-GCN.pdf', 'page': 1, 'bbox': [0.1, 0.2, 0.3, 0.4]},
                                         'H': {'file': 'HS-GCN.pdf', 'page': 1, 'bbox': [0, 1, True, 0.5]},
                                         'I': {'file': 'HS-GT.pdf', 'page': 1}, 'T': {'file': 'HS-GCN.pdf', 'page': 1, 'bbox': [0.1, 2, 0.3, 0.4]},
                                         'U': {'file': '', 'page': 1, 'bbox': [0.1, 0.1, 0.2, 0.2]}, 'X': 'khong phai dict'}},
        {'_id': None, '_fields_src': [1, 2]},
        {'_id': 'HSA#2', '_fields_src': None},
    ],
}
GT1 = {'C': 'AB 400400', 'D': {'ngay': '2015-03-04'}, 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'T': '5', 'U': '12', 'AA': 120.5}
DONG = [
    # (ma_dong, ma_ho_so, gia_tri, may)
    ('HSA#1', 'HSA', GT1, {'_file_gcn': 'HS-GCN.pdf, HS-MAT.pdf', '_file_gt': ' HS-GT.pdf ,'}),
    ('HSA#tay1', 'HSA', {'H': 'Thêm tay'}, {'_rel': 'Dòng người kiểm thêm tay'}),           # file của dòng đầu cùng hồ sơ
    ('HSA#2', 'HSA', {'H': 'Không ảnh'}, {'_file_gcn': 'khong_co.pdf'}),
    ('HSK#1', 'HSK', {'C': 'CD 000111'}, {'_file_gcn': 'HS-KHAC.pdf,HS-KE-THUA.pdf', '_file_gt': 'HS-NGAU-NHIEN.pdf'}),
    ('CHUACOGIAY_07519_1_1#1', 'CHUACOGIAY_07519_1_1', {'C': 'CHUACOGIAY_07519_1_1'}, {'_file_gcn': 'HS-GT.pdf', '_file_gt': 'HS-GT.pdf'}),
    ('HSZ#1', 'HSZ', {'H': 'Chưa lên máy chủ'}, {'_file_gcn': 'HS-GCN.pdf'}),
    ('HSM#1', 'HSM', {'H': 'Tệp thiếu trên đĩa'}, {'_file_gcn': 'HS-MAT.pdf'}),
    ('HSH#1', 'HSH', {'H': 'PDF hỏng'}, {'_file_gcn': 'HS-HONG.pdf'}),
    ('HSG#1', 'HSG', {'H': 'Góc 45'}, {'_file_gcn': 'HS-GT.pdf'}),                         # góc lẻ: Pillow mở rộng khung → nhường
]
KQ_45 = {'documents': [{'file': 'HS-GT.pdf', 'pages': [{'page': 1, 'rotation': 45}]}]}


def _gieo_anh(m):
    """_gieo_nhap + phiên OCR có hồ sơ HSA / HSK / CHUACOGIAY / HSM / HSH (HSZ chưa lên máy chủ), tệp trong kho (HS-MAT.pdf chỉ có dòng
    tep, không có trên đĩa), các dòng rà soát → ngữ cảnh kèm id dòng theo mã dòng."""
    c = _gieo_nhap(m)
    with sessionmaker_(m) as p:
        tep = {}
        for ten, b in {**TEP, 'HS-MAT.pdf': b'mat'}.items():
            sha = SHA.get(ten) or hashlib.sha256(b).hexdigest()
            t = M.FileRecord(sha256=sha, co=len(b))
            p.add(t)
            p.flush()
            tep[ten] = t.id
            if ten in TEP:
                f = m.kho / sha[:2] / sha[2:4] / sha
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(b)
        po = M.OcrSession(dia_ban_id=c['db0'], ma='ocr_anh', manifest={'don_vi': 'Alpha'}, tong_ket={'ho_so': 4})
        p.add(po)
        p.flush()
        cac_tep = {'HSA': ['HS-GCN.pdf', 'HS-GT.pdf'], 'HSK': ['HS-KHAC.pdf', 'HS-KE-THUA.pdf', 'HS-NGAU-NHIEN.pdf'],
                   'CHUACOGIAY_07519_1_1': ['HS-GT.pdf'], 'HSM': ['HS-MAT.pdf'], 'HSH': ['HS-HONG.pdf'], 'HSG': ['HS-GT.pdf']}
        for ma, ds in cac_tep.items():
            hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'HSA': KET_QUA, 'HSG': KQ_45}.get(ma, {'documents': []}))
            p.add(hs)
            p.flush()
            p.add_all([M.DossierFile(ho_so_id=hs.id, ten=t, tep_id=tep[t], so_trang=SO_TRANG[t]) for t in ds])
        for ma_dong, ma, gt, mv in DONG:
            bg = M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=ma_dong, ma_ho_so=ma, trang_thai='Chưa kiểm', ghi_chu='',
                              gia_tri=gt, may=mv)
            p.add(bg)
            p.flush()
            c[ma_dong] = bg.id
        p.commit()
    return c


# ------------------------------------------------------------------------------------------------------------ test
def test_trang_anh_trung_tung_byte(may_nhap):
    m = may_nhap
    c = _gieo_anh(m)
    mong_rust = {'HSA#1', 'HSA#tay1', 'HSA#2', 'HSK#1', 'CHUACOGIAY_07519_1_1#1', 'HSZ#1'}
    lech, ai_tra = [], {}
    for ma_dong, *_ in DONG:
        for ai in ('nv', 'xem', 'nv2', None):
            d = f'/api/v1/ra-soat-dong/{c[ma_dong]}/trang-anh'
            a, b = m.py.get(d, headers=c['h'][ai]), m.rs.get(d, headers=c['h'][ai])
            if kq := _so_tra_loi(a, b, ()):
                lech.append((ma_dong, ai, kq, a.text[:300], b.text[:300]))
            elif a.content != b.content:
                lech.append((ma_dong, ai, 'byte', a.text[:300], b.text[:300]))
            ai_tra[(ma_dong, ai)] = (a.status_code, b.headers.get('x-banin-cua', 'python'))
    for d in ('/api/v1/ra-soat-dong/999999/trang-anh', '/api/v1/ra-soat-dong/0/trang-anh'):
        a, b = m.py.get(d, headers=c['h']['nv']), m.rs.get(d, headers=c['h']['nv'])
        assert (a.status_code, a.content) == (b.status_code, b.content) == (404, a.content)
    assert not lech, lech[:5]
    # mọi dòng đọc được do bản Rust trả lời; tệp không có trên đĩa / PDF hỏng → nhường (bản Python báo `loi` của trang)
    assert {k for (k, ai), (ma, ben) in ai_tra.items() if ai == 'nv' and ben == 'rust'} == mong_rust, ai_tra
    assert ai_tra[('HSA#1', 'nv2')] == (403, 'rust') and ai_tra[('HSA#1', None)][0] == 401
    d = m.py.get(f'/api/v1/ra-soat-dong/{c["HSA#1"]}/trang-anh', headers=c['h']['nv']).json()
    assert [(t['label'], t['w'], t['h']) for t in d['trang']] == [('GCN 1/3', 1600, 1132), ('GCN 2/3', 1600, 1132), ('GCN 3/3', 1132, 1600),
                                                                  ('GT 1/1', 1133, 1600)]
    assert (d['vi_tri']['C']['k'], d['vi_tri']['C']['bbox']) == ('HS-GCN.pdf#1', [0.1, 0.2, 0.3, 0.4])   # hộp thật từ JSON hồ sơ
    k = m.py.get(f'/api/v1/ra-soat-dong/{c["HSK#1"]}/trang-anh', headers=c['h']['nv']).json()
    assert len(k['trang']) == 5 + 3 + 60 and not any(t['loi'] for t in k['trang'])
    loi = m.py.get(f'/api/v1/ra-soat-dong/{c["HSH#1"]}/trang-anh', headers=c['h']['nv']).json()
    assert loi['trang'][0]['loi'] and (loi['trang'][0]['w'], loi['trang'][0]['h']) == (1131, 1600)


def _giong(anh_py, anh_rs, xoay, nguong=6.0):
    """Ảnh bản Rust (luồng nhúng) xoay như Pillow rồi thu về cỡ ảnh bản Python: chênh trung bình mỗi kênh dưới `nguong` (0–255)."""
    a = Image.open(io.BytesIO(anh_py)).convert('RGB')
    b = Image.open(io.BytesIO(anh_rs)).convert('RGB')
    b = (b.rotate(xoay, expand=True) if xoay else b).resize(a.size, Image.LANCZOS)
    chenh = ImageStat.Stat(ImageChops.difference(a, b)).mean
    return max(chenh) < nguong, chenh


def test_anh_luong_nhung_va_xoay_nhu_python(may_nhap):
    m = may_nhap
    buoc = [('HSA#1', n) for n in range(4)] + [('HSA#1', 0), ('CHUACOGIAY_07519_1_1#1', 1)] + [('HSK#1', n) for n in range(8)] + [
        ('HSG#1', 0), ('HSA#1', 9), ('HSM#1', 0), ('HSH#1', 0)]
    ket = {}
    for ten, kh in (('py', m.py), ('rs', m.rs)):
        c = _gieo_anh(m)
        ra = [kh.get(f'/api/v1/ra-soat-dong/{c[d]}/anh?trang={n}&v=x', headers=c['h']['nv']) for d, n in buoc]
        ket[ten] = (ra, _anh(m))
    (ra_py, anh_py), (ra_rs, anh_rs) = ket['py'], ket['rs']
    assert not (kq := _so_anh(anh_py, anh_rs)), kq[:20]            # nhật ký lượt xem `xem_giay_to` như nhau
    rust = []
    for (d, n), a, b in zip(buoc, ra_py, ra_rs):
        assert a.status_code == b.status_code, (d, n, a.status_code, b.status_code, b.text[:200])
        if b.headers.get('x-banin-cua') == 'rust':
            rust.append((d, n))
            assert b.headers['content-type'] == 'image/jpeg' and b.headers['cache-control'] == a.headers['cache-control']
            ok, chenh = _giong(a.content, b.content, int(b.headers['x-banin-xoay']))
            assert ok, (d, n, chenh)
            assert int(b.headers['content-length']) == len(b.content)
        else:
            assert a.content == b.content and 'x-banin-xoay' not in b.headers, (d, n)
    # trang ảnh quét → luồng nhúng (xám, ngang, GT lệch gốc tọa độ, dòng đơn); vector / /Rotate / CropBox / ảnh không phủ kín / /Annots /
    # góc 45 trong JSON hồ sơ → nhường
    assert rust == [('HSA#1', 0), ('HSA#1', 1), ('HSA#1', 2), ('HSA#1', 3), ('HSA#1', 0), ('CHUACOGIAY_07519_1_1#1', 1)], rust
    assert [b.headers.get('x-banin-xoay') for b in ra_rs[:4]] == ['90', '270', '90', '180']
    assert {a.status_code for a in ra_py[-3:]} == {422, 404}


def test_co_anh_xem_nang_hon_ban_dung(may_nhap):
    """Ảnh xem bản Rust là ảnh gốc của bản quét (không dựng lại cạnh 1600): ghi số đo để so — ảnh quét giả 1240 × 1754 q85."""
    m = may_nhap
    c = _gieo_anh(m)
    a = m.py.get(f'/api/v1/ra-soat-dong/{c["HSA#1"]}/anh?trang=0', headers=c['h']['nv'])
    b = m.rs.get(f'/api/v1/ra-soat-dong/{c["HSA#1"]}/anh?trang=0', headers=c['h']['nv'])
    assert b.headers.get('x-banin-cua') == 'rust' and b.content == J_GCN
    print(f'\nảnh xem trang GCN: bản Python {len(a.content)} byte, bản Rust (luồng nhúng) {len(b.content)} byte')
