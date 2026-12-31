"""Kiểm chéo #741 + #748 (cửa Rust: xuất Excel nhật ký, mốc Tiến độ, Nhập đơn dựng giấy / danh sách chọn) — ca riêng, khác cách của
test_cua_rust_lat_vat.py / test_cua_rust_nhap_don_giay.py: gieo một lần rồi gọi từng cặp Python → cửa trên cùng trạng thái, so ngay.

Xlsx: so từng phần giải nén TỪNG BYTE, không che cột Lúc (dòng gieo có giờ cố định; bộ lọc theo lượt nên dòng xuat_excel vừa ghi không
lọt vào) — chỉ bỏ docProps/core.xml. Dữ liệu lạ: số JSONB (1e20, 1.5e300, 1.0, -0.0), khoảng trắng Unicode, ký tự điều khiển C1, chữ
dài hơn 32.000 ký tự bắt đầu bằng '=', việc lịch sử khác việc nhật ký, việc lịch sử lạ, U+FFFE, bộ lọc rỗng / số có số 0 đầu / địa bàn
không có. Nhập đơn: bảng quy đổi tờ đủ nhánh, xã mới là phường, đơn đang mở của người khác / đã đóng, don_id dài / chữ số toàn hình, mẫu
sai kiểu, ngày sai, thân lồng lạ."""

import io
import zipfile
from datetime import datetime, timezone

from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung (kho tệp, CSDL thử)
from .test_cua_rust_nhap_don_giay import DAT_O, NN1, NNN, _so_word

LUC = datetime(2026, 2, 3, 17, 30, 59, tzinfo=timezone.utc)      # 00:30:59 ngày 04/02 giờ Việt Nam: lệch múi thì lộ ngày
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
NK = '/api/v1/nhat-ky/xuat'
SO = {'a': 1.0, 'b': 1e20, 'c': 0.1, 'd': 12345678901234567890, 'e': 1.5e300, 'f': [True, 1, 2.5], 'i': -0.0, 'j': '  ', 'k': ' x', 'l': '\u0085y', 'm': 'x᠎', 'n': '@x', 'o': '+1', 'p': '-',
      'q': '=' + 'é' * 40_000, 'r': [[1, 2]], 's': [], 't': {}, 'u': None, 'v': 'dòng\nhai\ttab', 'w': 'c1\x7f\x80\x9f', 'x': 'a b',
      'y': {'z': [{'k': 'v'}, {'k': 2}]}, 'ngay': {'ngay': '2026-01-05'}, 'ma_dong': 'R70'}


def _gieo(m):
    c = _gieo_nd(m)
    with sessionmaker_(m) as p:
        nv = p.get(M.User, c['id_nv'])

        def nk(**kw):
            p.add(M.AuditLog(**{'luc': LUC, 'nguoi_dung_id': c['id_admin'], 'dia_ban_id': c['db0'], 'hanh_dong': 'nhap', 'doi_tuong': 'ra_soat_dong',
                              'nguon': 'ocr', **kw}))
            p.flush()

        def ls(**kw):
            p.add(M.History(**{'luc': LUC, 'bang': 'ra_soat_dong', 'viec': 'sua', 'dia_ban_id': c['db0'], 'nguon': 'ocr', **kw}))
        nk(luot='KC1', doi_tuong_id='70', truoc=None, sau=SO)
        nk(luot='KC1', doi_tuong='theo_doi_thua', doi_tuong_id='9', hanh_dong='sua', nguon='qq')
        nk(luot='KC1', doi_tuong='don_dkdd', doi_tuong_id=None, hanh_dong='them', nguon='', sau={'ho_ten': 'A'})
        ls(luot='KC1', ban_ghi_id=70, truoc={'C': 1.0, 'D': 'x'}, sau=SO)
        ls(luot='KC1', bang='theo_doi_thua', ban_ghi_id=9, viec='xoa', ma='kc_MA_9', truoc={'Ghi chú': '#REF!'})
        ls(luot='KC1', bang='theo_doi_thua', ban_ghi_id=10, viec='them', ma='KC_ma_10', sau={'Ghi chú': ' mới'})
        ls(luot='KC1', bang='don_dkdd', ban_ghi_id=None, viec='sua', truoc={'form': {'a': 1}}, sau={'form': {'a': 2}})
        # doi_tuong rỗng; dòng không người (email của nv): lọc nguoi_dung_id phải ra; lượt có việc lịch sử lạ; U+FFFE
        nk(luot='KC2', doi_tuong='', hanh_dong='la_qua', nguoi_dung_id=None, email=None, thiet_bi_id=None, dia_ban_id=None, sau={'a': 'b'})
        nk(luot='KC3', nguoi_dung_id=None, email=nv.email, doi_tuong='viec', doi_tuong_id='3', hanh_dong='xong', nguon='tu_dong')
        nk(luot='KC3', nguoi_dung_id=c['id_nv'], doi_tuong='viec', doi_tuong_id='4', hanh_dong='loi', truoc='chữ', sau=[1, 'a', True])
        nk(luot='KCV', doi_tuong_id='71')
        ls(luot='KCV', ban_ghi_id=71, viec='abc', sau={'C': 'x'})
        nk(luot='KCF', sau={'a': 'x￾'})
        nk(luot='KCN', sau={'g': {'ngay': 'xx'}, 'h': {'ngay': '2026-02-30'}, 'k': {'ngay': '20260105'}})     # ngày lạ: Rust nhường
        nk(luot='KC5', dia_ban_id=c['db1'], hanh_dong='sua', doi_tuong='quy_chu', doi_tuong_id=None, ma=None)
        ls(luot='KC5', bang='quy_chu_sua', ma=None, viec='them', sau={'chu': 'Không mã'})
        ls(luot='KC5', bang='quy_chu_sua', ma='x_9', viec='them', sau={'chu': 'Có mã'})
        p.commit()
    return c


def _phan(r):
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return [(i.filename, z.read(i.filename)) for i in z.infolist() if i.filename != 'docProps/core.xml']


def _phan_word(r):
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return [(i.filename, z.read(i.filename)) for i in z.infolist()]


def _xuat_moi(m):
    with m.engine.connect() as kn:
        return kn.execute(text("SELECT nguoi_dung_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc::text, sau::text FROM nhat_ky "
                               "WHERE hanh_dong = 'xuat_excel' AND doi_tuong = 'nhat_ky' ORDER BY id DESC LIMIT 1")).first()


def _cap(m, c, pt, duong, ai='admin', **kw):
    """Gọi Python rồi cửa trên cùng trạng thái → (trả lời Python, trả lời cửa)."""
    duong = duong.format(**c)
    return [kh.request(pt, duong, headers=c['h'][ai], **kw) for kh in (m.py, m.rs)]


def test_xuat_excel_tung_byte(may_nd):
    m = may_nd
    c = _gieo(m)
    lech, ai_tra = [], {}
    for ten, q, mong in (
            ('kc1', '?luot=KC1', 'rust'), ('kc1_loai', '?luot=KC1&doi_tuong=theo_doi_thua', 'rust'), ('rong', '?doi_tuong=', 'rust'),
            ('nguoi', '?nguoi_dung_id={id_nv}&luot=KC3', 'rust'), ('tim', '?tim=kc_ma&luot=KC1', 'rust'), ('so_0', '?dia_ban_id=0{db1}&luot=KC5', 'rust'),
            ('db_khong', '?dia_ban_id=999999&doi_tuong=khong', None), ('ngay_la', '?luot=KCN', 'python'), ('viec_la', '?luot=KCV', 'python'), ('fffe', '?luot=KCF', 'python'),
            ('cong', '?dia_ban_id=%2B1', 'python'), ('kc5', '?luot=KC5', 'rust')):
        a, b = _cap(m, c, 'GET', NK + q)
        nk_py = _xuat_moi(m)
        ai_tra[ten] = b.headers.get('x-banin-cua', 'python')
        if mong and ai_tra[ten] != mong:
            lech.append(f'{ten}: {ai_tra[ten]} trả lời, mong {mong}')
        if a.status_code != b.status_code:
            lech.append(f'{ten}: mã {a.status_code} / {b.status_code}')
            continue
        if a.headers.get('content-type') != XLSX:
            if a.status_code < 500 and (kq := _so_tra_loi(a, b, ())):
                lech.append(f'{ten}: {kq}')
            continue
        for k in ('content-type', 'cache-control'):
            if a.headers.get(k) != b.headers.get(k):
                lech.append(f'{ten}: header {k}')
        if GIO.sub('', a.headers['content-disposition'])[:22] != GIO.sub('', b.headers['content-disposition'])[:22]:
            lech.append(f'{ten}: content-disposition {a.headers["content-disposition"]} / {b.headers["content-disposition"]}')
        pa, pb = _phan(a), _phan(b)
        if [x[0] for x in pa] != [x[0] for x in pb]:
            lech.append(f'{ten}: thứ tự phần')
        lech += [f'{ten}: phần {x[0]} khác byte' for x, y in zip(pa, pb) if x != y]
        # dòng nhật ký xuat_excel của hai bản: cùng người, địa bàn, bộ lọc
        if nk_py != (nk_rs := _xuat_moi(m)):
            lech.append(f'{ten}: nhật ký {nk_py} / {nk_rs}')
    assert not lech, '\n'.join(lech)
    assert ai_tra['db_khong'] == 'rust', 'địa bàn không có: dia_ban_id của nhat_ky không có khóa ngoại — Rust trả lời được'


def test_xuat_excel_tren_50000_dong_nhat_ky(may_nd):
    """Trần theo số HÀNG (không phải ô lịch sử): 50.001 dòng nhật ký không lịch sử → 422 ở cả hai, không ghi xuat_excel."""
    m = may_nd
    c = _gieo_nd(m)
    with m.engine.begin() as kn:
        kn.execute(text("INSERT INTO nhat_ky (hanh_dong, doi_tuong, luot, dia_ban_id) SELECT 'sua', 'x', 'LH', :d FROM generate_series(1, 50001)"),
                   {'d': c['db4']})
    ra = []
    for kh in (m.py, m.rs):
        r = kh.get(NK, params={'luot': 'LH'}, headers=c['h']['admin'], timeout=300)
        ra.append((r.status_code, r.json(), _xuat_moi(m), r.headers.get('x-banin-cua', 'python')))
    assert ra[0][:3] == ra[1][:3] and ra[0][0] == 422 and ra[0][2] is None, ra
    assert ra[1][3] == 'rust'


QUY_DOI = [
    {'mac_dinh': [{'to_tu': 1, 'to_den': 9999, 'cong': 0}, {'to_tu': 1, 'to_den': 20, 'cong': 30}, {'to_tu': 2, 'to_den': 3}],
     'xa_cu': [{'ten': 'Xã Cũ', 'to_tu': 1, 'to_den': 40, 'cong': 100, 'to_doi_thua': [5, 3, 4, 9, 11, 10, 20, 4]},
               {'ten': 'Xã Kia', 'to_tu': 5, 'to_den': 10000, 'cong': 0, 'to_doi_thua': []}],
     'thon_xa_cu': {'Thôn Bê': 'Xã Cũ', 'A': 'Xã Kia'}},
    {},
    {'mac_dinh': [{'to_tu': 1, 'to_den': 9.5}]},
    {'mac_dinh': [{'to_tu': 1, 'to_den': 5, 'cong': None}]},
    {'xa_cu': [{'ten': 'X', 'to_tu': 1, 'to_den': 2, 'to_doi_thua': ['5', 6]}]},
    {'mac_dinh': None},
]


def test_nhap_don_mac_dinh_va_giay(may_nd):
    m = may_nd
    c = _gieo(m)
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE don_mo SET dong_luc = now() WHERE id = :i"), {'i': c['don_mo']})
        mo = kn.execute(text("INSERT INTO don_mo (dia_ban_id, nguoi_dung_id) VALUES (:d, :n) RETURNING id"),
                        {'d': c['db0'], 'n': c['id_nv']}).scalar()
    c.update(da_dong=c['don_mo'], mo=mo)
    lech, ai_tra = [], {}

    def so(ten, a, b, mong=None):
        ai_tra[ten] = b.headers.get('x-banin-cua', 'python')
        if mong and ai_tra[ten] != mong:
            lech.append(f'{ten}: {ai_tra[ten]} trả lời, mong {mong}')
        la_word = a.headers.get('content-type', '').startswith('application/vnd.openxmlformats-officedocument.wordprocessingml')
        kq = _so_word(a, b) if la_word else (_so_tra_loi(a, b, ()) if a.status_code < 500 else
                                              ([f'mã {a.status_code} / {b.status_code}'] if a.status_code != b.status_code else []))
        if not kq and not la_word and a.status_code < 500 and GIO.sub('', a.text) != GIO.sub('', b.text):
            kq = ['thân khác byte']
        if kq:
            lech.append(f'{ten}: {kq[:6]}')

    # --- danh sách chọn: bảng quy đổi tờ mọi nhánh, xã mới là phường (ONT → ODT, Kính gửi "phường")
    for i, qd in enumerate([*QUY_DOI, QUY_DOI[0]]):
        ch = {'quy_doi_to': qd, 'dia_chi_2_cap': {'xa_moi': 'Phường Hòa Bình', 'tinh_moi': 'Tỉnh Bắc Ninh'}}
        with m.engine.begin() as kn:
            kn.execute(text("UPDATE dia_ban SET cau_hinh = CAST(:c AS jsonb) WHERE id = :i"), {'c': __import__('json').dumps(ch), 'i': c['db0']})
        so(f'md_qd{i}', *_cap(m, c, 'GET', '/api/v1/dia-ban/{db0}/nhap-don/mac-dinh?thon=%20alpha%20'), 'rust' if i < 2 or i == len(QUY_DOI) else 'python')
    for ten, q in (('md_nfd', '?thon=Bêta'), ('md_hoa', '?thon=BETA'), ('md_rong', '?thon=')):
        so(ten, *_cap(m, c, 'GET', '/api/v1/dia-ban/{db0}/nhap-don/mac-dinh' + q, ai='nv'), 'rust')
    so('md_xem_db_khong_quyen', *_cap(m, c, 'GET', '/api/v1/dia-ban/{db2}/nhap-don/mac-dinh', ai='xem'))
    # --- xem trước / Word trên địa bàn xã mới là phường
    DB = '/api/v1/dia-ban/{db0}/nhap-don'
    for ten, ai, than, mong in (
            # đơn đang mở không còn ảnh phải xử lý (lượt Python chạy trước đã tạo phien.json): từ #963 cửa đọc ảnh của phiên, không nhường
            ('xt_don_nguoi_khac', 'nv3', {**DAT_O, 'don_id': str(c['mo'])}, 'rust'),     # 27/11/2026: cùng địa bàn có quyền sửa
            ('xt_don_da_dong', 'nv', {**DAT_O, 'don_id': str(c['da_dong'])}, 'rust'),
            ('xt_don_mo', 'nv', {**DAT_O, 'don_id': str(c['mo'])}, 'rust'),
            ('xt_don_19', 'nv', {**DAT_O, 'don_id': '1' * 19}, 'rust'),
            ('xt_don_toan_hinh', 'nv', {**DAT_O, 'don_id': '１２'}, 'python'),
            ('xt_mau_so', 'nv', {**DAT_O, 'mau': 5}, 'rust'),
            ('xt_tb_mac_dinh', 'nv', {**NN1, 'giay': 'tb'}, 'rust'),
            ('xt_ngay_sai', 'nv', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'thoi_diem_ngay': '2020-02-30'}}, 'rust'),
            ('xt_du_lieu_chu', 'nv', {'mau': 'dat_o', 'du_lieu': 'x'}, 'python'),
            ('xt_301_thua', 'nv', {'mau': 'nnN', 'du_lieu': {'cac_thua': [{}] * 301}}, 'python'),
            # nnN: trang Danh sách các thửa đất khổ ngang → nhường (27/11/2026)
            ('xt_thua_extra', 'nv', {'mau': 'nnN', 'du_lieu': {'ho_ten': 'A', 'cac_thua': [{'to': '1', 'thua': '2', 'la': 1}]}, 'la': [1]},
             'python')):
        so(ten, *_cap(m, c, 'POST', DB + '/xem-truoc', ai=ai, json=than), mong)
    # Word của đơn: từng phần giải nén trùng TỪNG BYTE python-docx (không chỉ C14N), cùng thứ tự phần; Word Thông báo → Python
    for ten, than, mong in (('w_ten_la', {**NN1, 'du_lieu': {**NN1['du_lieu'], 'ho_ten': 'Nguyễn/Văn "A"?* %20'}}, 'rust'),
                            ('w_dat_o', DAT_O, 'rust'), ('w_nnN', NNN, 'python'),
                            ('w_tb_phuong', {**DAT_O, 'giay': 'tb', 'tb': {'so': '1', 'ngay': '', 'ngay_dk': '', 'xac_nhan': '', 'noi_nhan': ''}},
                             'python'), ('w_tb_ngay_sai', {**DAT_O, 'giay': 'tb', 'tb': {'ngay': '2026-02-30'}}, 'rust')):
        a, b = _cap(m, c, 'POST', DB + '/word', ai='nv', json=than)
        so(ten, a, b, mong)
        if a.status_code == 200 and (pa := _phan_word(a)) != (pb := _phan_word(b)):
            lech.append(f'{ten}: phần Word khác byte {[x[0] for x, y in zip(pa, pb) if x != y] or "thứ tự"}')
    # --- dấu phân loại: chữ số có số 0 đầu, khoảng trắng, chữ NFD
    so('thua_la', *_cap(m, c, 'POST', DB + '/thua', ai='nv', json={'thua': [{'to': ' 01 ', 'thua': '0007'}, {'to': '1', 'thua': '7a'},
                                                                         {'to': '1́', 'thua': '1'}, {}]}), 'rust')
    assert not lech, '\n'.join(lech)


def test_moc_bo_dia_ban_da_cat(may_nd):
    """Địa bàn đã cất không chụp mốc (cả admin)."""
    m = may_nd
    c = _gieo_nd(m)
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE dia_ban SET cat_luc = now() WHERE id = :i"), {'i': c['db0']})
    ra = []
    for kh in (m.py, m.rs):
        with m.engine.begin() as kn:
            kn.execute(text('DELETE FROM tien_do_moc'))
        r = kh.post('/api/v1/tien-do/moc', headers=c['h']['admin'])
        with m.engine.connect() as kn:
            moc = kn.execute(text('SELECT dia_ban_id, ngay::text, du_lieu::text FROM tien_do_moc ORDER BY dia_ban_id')).all()
        ra.append((r.status_code, r.json(), [(d, n, GIO.sub('', x)) for d, n, x in moc], r.headers.get('x-banin-cua', 'python')))
    assert ra[0][:3] == ra[1][:3], ra
    assert ra[1][3] == 'rust' and 'bac_ninh/cam_ly' not in ra[1][1]['da_chup']


def test_hang_chep_tay_khop_ban_python():
    """Hằng số #741 / #748 chép tay trong Rust (không qua bang_py.py) bằng giá trị bên Python: trần xlsx, mẫu / thời hạn, tên tệp mẫu
    Word, trường của DuLieu / Thua theo thứ tự khai (thứ tự lỗi LoiForm và model_dump)."""
    import re
    from pathlib import Path

    from trung_tam import nhat_ky_xem as X
    from trung_tam.routers import nhap_don as ND
    DD, F, _ = ND.error()
    import config
    src = Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src'
    xuat = (src / 'tuyen_ghi/nhat_ky_xuat.rs').read_text('utf-8')
    for ten, gt in (('TRAN_EXCEL', X.CAP_EXCEL), ('LO_DOC', X.READ_BATCH), ('DAI_O', X.CELL_WIDTH)):
        assert re.search(rf'const {ten}: \w+ = ([\d_]+);', xuat)[1].replace('_', '') == str(gt), ten
    md = (src / 'tuyen/nhap_don_mac_dinh.rs').read_text('utf-8')
    assert re.findall(r'\("(\w+)", "([^"]+)"\)', re.search(r'const MAU:[^=]+=([^;]+);', md)[1]) == [(m, DD.form_label(m)) for m in DD.FORM_TYPES]
    assert re.findall(r'"([^"]+)"', re.search(r'const THOI_HAN:[^=]+=([^;]+);', md)[1]) == list(DD.TERM_OPTIONS)
    from ocr import validate
    them = re.findall(r'"([^"]+)"', re.search(r'const NGUON_GOC_THEM:[^=]+=([^;]+);', md)[1])
    assert list(DD.ORIGIN_OPTIONS) == [*validate.ORIGIN_LIST, *them]
    giay = (src / 'tuyen_ghi/nhap_don_giay.rs').read_text('utf-8')
    assert dict(re.findall(r'\("(\w+)", "([^"]+\.docx)"\)', giay)) == {m: Path(getattr(config, k)).name for m, (_, k) in DD.FORM_TYPES.items()}
    assert re.findall(r'"(\w+)"', re.search(r'const O_DU_LIEU:[^=]+=([^;]+);', giay)[1]) == [k for k in F.FormData.model_fields if k not in ('cac_thua', 'chung_quyen')]   # chung_quyen: cửa nhường Python
    assert re.findall(r'"(\w+)"', re.search(r'const O_THUA:[^=]+=([^;]+);', giay)[1]) == list(F.ParcelInput.model_fields)
