"""API trang Rà soát OCR (giao diện mới) — danh sách kiểm 05 "Bổ sung sau soát" mục D.1 (1–134), tương đương phần trang của
tests/test_rs_ra_soat_ocr.py / test_ui_pages.py::test_review_page_with_fake_batch (AppTest) ở tầng API. Dữ liệu giả (tên A, B; mã AB 1…)."""

import json
from datetime import date
from pathlib import Path

import openpyxl
import pytest

import config
from conftest import pdf_gia
from core import ra_soat, so_nen
from kho import bang as B
from ocr import review
from test_giao_dien_kho import kg  # noqa: F401 — fixture chế độ kho (Drive + Sheets giả)

URL = '/api/ra-soat'
BO_QUA = [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}]


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '1 / 1', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống', 'Cột I mờ'],
              '_fields_src': {}})
    r.update(kw)
    return r


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 1', D=date(2020, 1, 1), H='A', I='012345678901', J=date(1970, 1, 1), K='nam?', AA=10.0,
                 _phan_loai='Đủ C, D, I, J'),
            _row('HS1#2', 'HS1', H='A2', J='1965'),
            _row('HS2#1', 'HS2', C='AB 2', H='B', _file_gt='')]


@pytest.fixture
def phien(dia_ban_tam):
    """Phiên Bước 4 giả 'dot1': HS1 (GCN 2 trang + GT 1 trang, JSON có văn bản + hộp ô H), HS2 (GCN 1 trang)."""
    b = dia_ban_tam.thu_muc_dot('dot1')['DOT']
    for ma, ten, so in (('HS1', 'HS1-GCN.pdf', 2), ('HS1', 'HS1-GT.pdf', 1), ('HS2', 'HS2-GCN.pdf', 1)):
        pdf_gia(b / 'ho_so' / ma / ten, pages=so, size=(60, 40))
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    (b / 'ho_so' / 'HS1' / 'HS1.json').write_text(json.dumps({
        'documents': [{'file': 'HS1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'GCN trang 1\nÔng: A', 'khung': []},
                                                        {'page': 2, 'text': 'x', 'khung': []}]},
                      {'file': 'HS1-GT.pdf', 'pages': [{'page': 1, 'text': 'thẻ', 'text_focus': 'Ngày sinh viết tay', 'khung': []}]}],
        'rows': [{'_id': 'HS1#1', '_fields_src': {'H': {'file': 'HS1-GCN.pdf', 'page': 1, 'bbox': [0.1, 0.2, 0.5, 0.3]}}}]}),
        encoding='utf-8')
    review.write_review(b / 'ra_soat.xlsx', _dong(), [], {'HS1': (2, 1), 'HS2': (1, 0)})
    return dia_ban_tam


def _p(cfg):
    return cfg.thu_muc_dot('dot1')['RA_SOAT']


def _bang(may, phien='dot1', bang='ra_soat.xlsx'):
    r = may.get(f'{URL}/bang', params={'phien': phien, 'bang': bang})
    assert r.status_code == 200, r.json()
    return r.json()


def _form(d, _id, **sua):
    """Thân Lưu: mọi ô của form dòng _id như trình duyệt gửi (giá trị đang hiện), phủ `sua`."""
    r = next(x for x in d['dong'] if x['_id'] == _id)
    cot = [c for hang, _ in ra_soat.hang_form(r['la_dong_don']) for c in hang]
    tt = sua.pop('trang_thai', r['_trang_thai'] if r['_trang_thai'] in review.STATUSES else review.STATUS_CHUA)
    gc = sua.pop('ghi_chu', r['_ghi_chu_kiem'])
    form = {c: sua.get(c, r[c]) for c in cot}
    if 'K' not in sua:                                   # ô K là ba lựa chọn Nam / Nữ / chưa chọn (giá trị lạ → chưa chọn)
        vt = ra_soat.vi_tri_gioi_tinh(r['K'])
        form['K'] = '' if vt is None else ra_soat.GIOI_TINH[vt]
    return {'phien': d['phien'], 'bang': d['bang'], 'phien_ban': d['phien_ban'], 'id': _id, 'form': form, 'trang_thai': tt,
            'ghi_chu': gc}


def _doc(cfg):
    return {r['_id']: r for r in review.read_review(_p(cfg))}


# ------------------------------------------------------------------------------------------------ đọc
def test_chua_co_phien_cau(dia_ban_tam, may):
    d = may.get(f'{URL}/phien').json()
    assert d['phien'] == [] and d['cau'] == 'Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR.'          # D.68
    # 13/11/2026: nút ? chỉ còn bảng phím tắt — cách làm ở trang Hỏi đáp, nhóm Trang Rà soát OCR
    assert d['huong_dan'] == ra_soat.HUONG_DAN_NGAN and 'Thêm dòng chép' not in d['huong_dan']


def test_chua_co_phien_ban_chi_ra_soat(dia_ban_tam, may, monkeypatch):
    monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
    d = may.get(f'{URL}/phien').json()
    assert d['cau'].startswith('Chưa có phiên nào — chép thư mục phiên') and d['cau'].endswith('` rồi tải lại trang (F5).') and d['chi_ra_soat']
    # bản chỉ Rà soát không có trang Hỏi đáp: nút ? hiện cả nhóm Trang Rà soát OCR trước bảng phím tắt
    assert d['huong_dan'].startswith('**Rà soát một dòng trên trang Rà soát OCR theo thứ tự nào?** Chọn **Hồ sơ**')
    assert 'Thêm dòng chép' in d['huong_dan'] and d['huong_dan'].endswith(ra_soat.HUONG_DAN_NGAN)


def test_phien_va_bang(phien, may):
    d = may.get(f'{URL}/phien').json()
    assert d['phien'] == [{'ma': 'dot1', 'ten': 'dot1', 'xong': True, 'bang': ['ra_soat.xlsx']}] and d['che_do'] == 'local'
    (phien.thu_muc_dot('dot1')['DOT'] / 'tong_ket.json').unlink()
    assert may.get(f'{URL}/phien').json()['phien'][0]['xong'] is False                              # D.84: đuôi "(đang chạy / dở dang)"
    d = _bang(may)
    assert [r['_id'] for r in d['dong']] == ['HS1#1', 'HS1#2', 'HS2#1'] and d['thong_ke'] == {'tong': 3, 'da': 0, 'loai': 0, 'chua': 3}
    r = d['dong'][0]
    assert r['D'] == '2020-01-01' and r['J'] == '01/01/1970' and r['AA'] == '10' and r['K'] == 'nam?' and r['C'] == 'AB 1'
    assert r['_issues'] == ['Cột D trống', 'Cột I mờ'] and r['_phan_loai'] == 'Đủ C, D, I, J' and not r['la_dong_don']
    assert d['dong'][1]['J'] == '1965' and d['dong'][1]['D'] == ''                                   # năm trơn (D.97)
    assert d['dong'][2]['ly_do_khong_xoa'].startswith('HS2#1 là dòng máy đọc cuối cùng của hồ sơ HS2')     # D.30
    assert d['goi_y']['loai_dat'][0] == '' and 'ODT' in d['goi_y']['loai_dat'] and d['goi_y']['co_dinh']['R'][0] == 'Cho/ Tặng'
    assert d['phien_ban'] and d['so_nen'] is None and d['da_lam'] == {'ten': '', 'canh_bao': '', 'ma': [], 'to_thua': []}
    assert d['goi_y']['dia_chi_phien'] == ''                                                        # dot1 không phải phiên của thôn nào


@pytest.mark.parametrize('tham', [{'phien': 'khong_co'}, {'phien': '../dot1'}, {'phien': 'dot1', 'bang': '../ra_soat.xlsx'},
                                  {'phien': 'dot1', 'bang': 'C:\\x.xlsx'}])
def test_dinh_danh_sai_422(phien, may, tham):
    assert may.get(f'{URL}/bang', params=tham).status_code == 422


def test_bang_cut_va_chua_co_bang(phien, may):
    p = _p(phien)
    nd = p.read_bytes()
    p.write_bytes(nd[: len(nd) // 2])
    r = may.get(f'{URL}/bang', params={'phien': 'dot1'})
    assert r.status_code == 422 and r.json()['loi'].startswith('Không đọc được bảng rà soát') and 'Traceback' not in r.text   # D.70
    p.unlink()
    r = may.get(f'{URL}/bang', params={'phien': 'dot1'})
    assert r.status_code == 404 and r.json()['loi'].startswith('Phiên này chưa có bảng rà soát')                         # D.69


# ------------------------------------------------------------------------------------------------ lưu (máy)
def test_luu_chi_o_doi_va_sao_luu(phien, may):
    d = _bang(may)
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='A MỚI', trang_thai='Đã kiểm'))
    assert r.status_code == 200, r.json()
    assert r.json()['thong_bao'] == 'Đã lưu HS1#1' and not r.json()['da_hen_so_nen']                     # D.105; chưa có sổ → không hẹn
    x = _doc(phien)['HS1#1']
    assert x['H'] == 'A MỚI' and x['_trang_thai'] == 'Đã kiểm' and x['K'] == 'nam?' and x['J'] == date(1970, 1, 1)   # D.14
    assert x['D'] == date(2020, 1, 1) and x['AA'] == 10.0
    assert len(list(phien.thu_muc_dot('dot1')['RA_SOAT_BACKUP'].glob('dot1_ra_soat_*.xlsx'))) == 1                    # D.5
    d2 = _bang(may)
    assert d2['phien_ban'] != d['phien_ban']
    assert may.post(f'{URL}/luu', json=_form(d2, 'HS1#1', H='A LẦN 2')).status_code == 200                           # D.4


def test_khong_co_gi_thay_doi(phien, may):
    d = _bang(may)
    m = _p(phien).stat().st_mtime_ns
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='A'.encode().decode()))
    assert r.json()['khong_doi'] and r.json()['thong_bao'] == 'Không có gì thay đổi.' and _p(phien).stat().st_mtime_ns == m


def test_dien_tich_sai_khong_ghi(phien, may):
    d = _bang(may)
    m = _p(phien).stat().st_mtime_ns
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', AA='12,5', AF='abc', H='đổi'))
    assert r.status_code == 422
    assert r.json()['loi'] == ('Chưa lưu — ô diện tích sai: AA: "12,5" — dùng dấu chấm . cho phần thập phân (ví dụ 12.5), không dùng dấu '
                               'phẩy; AF: "abc" không phải số (ví dụ 12.5). Sửa lại rồi Lưu (các ô đã gõ còn trên form).')   # D.13
    assert _p(phien).stat().st_mtime_ns == m


def test_bang_sua_ngoai_409(phien, may):
    d = _bang(may)
    review.update_review(_p(phien), {'HS2#1': {'_ghi_chu': 'Excel'}})                                   # ghi ngoài sau khi nạp
    m = _p(phien).stat().st_mtime_ns
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='web'))
    assert r.status_code == 409 and r.json() == {'loi': 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.', 'ma': 'du_lieu_doi'}
    assert _p(phien).stat().st_mtime_ns == m                                                           # D.2
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', AA='1,5'))                                        # thứ tự rào: diện tích trước (D.56)
    assert r.status_code == 422


def test_viec_dang_chay_tren_phien_423(phien, may, dv, monkeypatch):
    d = _bang(may)
    monkeypatch.setattr(dv.viec.runner, 'is_running', lambda: True)
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'running': True, 'argv': ['5_export_ocr_report.py', '--dot', 'dot1']})
    m = _p(phien).stat().st_mtime_ns
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='web'))
    assert r.status_code == 423 and r.json() == {'loi': 'Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.', 'ma': 'dang_chay_viec'}
    assert may.post(f'{URL}/xoa-dong', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#2'}).status_code == 423   # D.54
    assert _bang(may)['dong'] and may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'}).status_code == 200  # D.55
    assert _p(phien).stat().st_mtime_ns == m
    monkeypatch.undo()


def test_dang_khoa_423(phien, may, dv, monkeypatch):
    import api.routers.ra_soat_ocr as R
    monkeypatch.setattr(R, 'CHO_KHOA', 0.05)
    d = _bang(may)
    with dv.khoa.giu(f'ra_soat:{dv.root}:t/p:dot1'):
        r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='web'))
    assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa' and _doc(phien)['HS1#1']['H'] == 'A'


@pytest.mark.parametrize('sua, truong', [({'trang_thai': 'Xong rồi'}, 'trang_thai'), ({'form_them': {'_id': 'x'}}, 'form'),
                                         ({'form_them': {'ZZ': 'x'}}, 'form'), ({'form_them': {'K': 'Khác'}}, 'form.K'),
                                         ({'form_them': {'D': '2020-13-01'}}, 'form.D')])
def test_luu_422_khong_ghi(phien, may, sua, truong):
    d = _bang(may)
    than = _form(d, 'HS1#1', **{k: v for k, v in sua.items() if k != 'form_them'})
    than['form'].update(sua.get('form_them', {}))
    m = _p(phien).stat().st_mtime_ns
    r = may.post(f'{URL}/luu', json=than)
    assert r.status_code == 422 and r.json()['truong'] == truong and _p(phien).stat().st_mtime_ns == m      # D.19


def test_id_khong_con_409(phien, may):
    d = _bang(may)
    r = may.post(f'{URL}/luu', json={**_form(d, 'HS1#1'), 'id': 'HS9#1'})
    assert r.status_code == 409 and r.json()['loi'].startswith('Không lưu được: dòng ID "HS9#1" không còn trong bảng')     # D.7, D.60


def test_ngu_canh_lech_409(phien, may, may_khac):
    d = _bang(may_khac)
    phien.tao_dia_ban('t', 'q', root=phien.DATA_ROOT)
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'}).status_code == 200
    r = may_khac.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='web'))
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi'                                   # D.51
    config.dat_dia_ban('t/p', root=phien.DATA_ROOT, root_mau=config.PROJECT_ROOT)
    assert _doc(phien)['HS1#1']['H'] == 'A'


def test_o_ngay_va_gioi_tinh(phien, may):
    d = _bang(may)
    # J dán ngày kiểu khác → ngày; D để trống ở dòng có năm trơn → giữ
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#2', J='15-3-1965', K=''))
    assert r.status_code == 200 and _doc(phien)['HS1#2']['J'] == date(1965, 3, 15)
    # K: HS1#1 đang có giá trị lạ 'nam?' — để trống (chưa chọn) hay gửi lại nguyên giá trị đang có → giữ 'nam?', không 422 (D.14)
    d = _bang(may)
    for k in ('', 'nam?'):
        r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', K=k, ghi_chu=f'k={k}'))
        assert r.status_code == 200 and _doc(phien)['HS1#1']['K'] == 'nam?', (k, r.json())
        d = _bang(may)
    assert may.post(f'{URL}/luu', json=_form(d, 'HS1#1', K='nữ?')).status_code == 422                     # giá trị lạ mới → 422
    d = _bang(may)
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', J='năm 1965 (mờ)', D=''))                         # J chữ tự do giữ nguyên (#133)
    x = _doc(phien)['HS1#1']
    assert r.status_code == 200 and x['J'] == 'năm 1965 (mờ)' and x['D'] in (None, '')               # D: xóa ngày đang có (D.10)
    d = _bang(may)
    assert may.post(f'{URL}/luu', json=_form(d, 'HS1#1', K='Nữ')).status_code == 200 and _doc(phien)['HS1#1']['K'] == 'Nữ'


def test_ngay_ngoai_khoang_giu_khi_luu_o_khac(phien, may):
    """D.11 / A1: ô D đang là ngày ngoài 1800–2100 — lịch trống, Lưu ô khác không xóa ngày đó."""
    review.update_review(_p(phien), {'HS2#1': {'D': date(1750, 5, 5)}})
    d = _bang(may)
    r2 = next(x for x in d['dong'] if x['_id'] == 'HS2#1')
    assert r2['D'] == '' and r2['_goi_y_D'] == 'Giá trị cũ không đọc được thành ngày: "1750-05-05" — chọn ngày đúng'
    assert may.post(f'{URL}/luu', json=_form(d, 'HS2#1', H='B mới')).status_code == 200
    assert _doc(phien)['HS2#1']['D'] == date(1750, 5, 5)


def test_trang_thai_ngoai_danh_muc_luu_ghi_lai(phien, may):
    wb = openpyxl.load_workbook(_p(phien))
    ws = wb[review.SHEET]
    hm = {str(c.value): i for i, c in enumerate(ws[1], 1) if c.value}
    ws.cell(2, hm['Trạng thái rà soát']).value = 'Đã xem'
    wb.save(_p(phien))
    d = _bang(may)
    assert d['dong'][0]['_trang_thai'] == 'Đã xem' and d['thong_ke']['chua'] == 3                       # D.87, D.89
    assert may.post(f'{URL}/luu', json=_form(d, 'HS1#1')).status_code == 200 and _doc(phien)['HS1#1']['_trang_thai'] == 'Chưa kiểm'


def test_them_dong_chep_id_that_va_khong_nhan_doi(phien, may):
    d = _bang(may)
    r = may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1', H='NGƯỜI 2', I='999'))
    assert r.status_code == 200, r.json()
    j = r.json()
    assert j['id_moi'] == 'HS1#tay1'
    assert j['thong_bao'] == 'Đã thêm dòng HS1#tay1 (chép đủ các ô của HS1#1, ô đã sửa của dòng này cũng đã lưu) — sửa rồi Lưu'   # D.106
    x = _doc(phien)
    assert x['HS1#1']['H'] == 'NGƯỜI 2'                                                                 # D.25
    t = x['HS1#tay1']
    assert t['H'] == 'NGƯỜI 2' and t['I'] == '999' and t['C'] == 'AB 1' and t['_trang_thai'] == 'Chưa kiểm'   # D.22, D.23
    assert t['_ghi_chu_kiem'] == 'Chép từ dòng HS1#1'
    r = may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1', H='NGƯỜI 2', I='999'))                 # gửi lại thân cũ (B17)
    assert r.status_code == 409 and len(_doc(phien)) == 4                                               # D.27
    d = _bang(may)
    may.post(f'{URL}/xoa-dong', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#tay1'})
    d = _bang(may)
    assert may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#2')).json()['id_moi'] == 'HS1#tay1'
    d = _bang(may)
    assert may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#2')).json()['id_moi'] == 'HS1#tay2'   # D.24 (số lớn nhất + 1)


def test_dong_don_c_may_chu_tinh(phien, may):
    phien.DIA_BAN_PATH.write_text(json.dumps({'ma_xa': '07519'}), encoding='utf-8')
    review.update_review(_p(phien), {}, new_rows=[{'_ma_ho_so': 'CHUACOGIAY_07519_3_4', 'C': 'CHUACOGIAY_07519_3_4', 'T': '3', 'U': '4',
                                                    'H': 'C', '_trang_thai': 'Chưa kiểm'}])
    d = _bang(may)
    r = next(x for x in d['dong'] if x['_ma_ho_so'].startswith('CHUACOGIAY'))
    assert r['la_dong_don'] and 'D' not in [c for h, _ in ra_soat.hang_form(True) for c in h]           # D.94
    than = _form(d, r['_id'], T='5', U='6')
    than['form']['C'] = 'TRINH_DUYET_GUI'                                                               # bị bỏ qua (D.20)
    j = may.post(f'{URL}/luu', json=than).json()
    assert j['thong_bao'] == f'Đã lưu {r["_id"]} — C thành CHUACOGIAY_07519_5_6' and _doc(phien)[r['_id']]['C'] == 'CHUACOGIAY_07519_5_6'
    d = _bang(may)
    j = may.post(f'{URL}/luu', json=_form(d, r['_id'], T='')).json()
    assert j['thong_bao'].endswith('— C thành (trống: thiếu tờ / thửa)')                               # D.21
    d = _bang(may)
    assert d['ma_xa'] == '07519'                                                                        # trang tính C khi gõ V / W
    j = may.post(f'{URL}/luu', json=_form(d, r['_id'], V='105', W='7')).json()                         # 19/11/2026: C theo V/W
    assert j['thong_bao'].endswith('— C thành CHUACOGIAY_07519_105_7') and _doc(phien)[r['_id']]['C'] == 'CHUACOGIAY_07519_105_7'


def test_so_nen_hen_khi_da_kiem_khong_hen_khi_chua_kiem(phien, may, monkeypatch):
    phien.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
    phien.THEO_DOI_PATH.write_bytes(b'PK')
    hen = []
    bo = so_nen.GhiSoNen(chay=lambda *a: 0, gom_giay=3600)
    monkeypatch.setattr(bo, 'hen', lambda phien, ra_soat=None, ban=None: hen.append((phien, ra_soat, ban())))
    monkeypatch.setattr(so_nen, 'bo', lambda: bo)
    d = _bang(may)
    assert d['so_nen'] is None                                                                           # chưa có lần ghi nào
    j = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', ghi_chu='x')).json()
    assert not j['da_hen_so_nen'] and hen == []                                                          # Chưa kiểm: không hẹn (D.45)
    d = _bang(may)
    j = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', trang_thai='Loại bỏ')).json()
    assert j['da_hen_so_nen'] and hen == [('dot1', _p(phien), False)]                                   # D.44
    may.post(f'{URL}/xoa-dong', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#2'})
    assert len(hen) == 1                                                                                 # xóa dòng không hẹn


def test_cau_so_nen_tren_trang(phien, may, monkeypatch):
    """Câu trạng thái ghi sổ nền ở /bang và /luu (so_nen.cau_trang_thai): đang hẹn → "ghi sau … giây"; có tóm tắt lần ghi → "Sổ theo dõi
    HH:MM: …"; địa bàn chưa có sổ → None."""
    assert _bang(may)['so_nen'] is None                                                                  # chưa có sổ: không ghi nền
    phien.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
    phien.THEO_DOI_PATH.write_bytes(b'PK')
    bo = so_nen.GhiSoNen(chay=lambda *a: 0, gom_giay=3600)
    monkeypatch.setattr(so_nen, 'bo', lambda: bo)
    try:
        bo.hen('dot1', str(_p(phien)))
        assert _bang(may)['so_nen'] == f'Sổ theo dõi: ghi sau {so_nen.GOM_GIAY} giây kể từ lần lưu cuối'
    finally:
        bo.dung()
    bo2 = so_nen.GhiSoNen(chay=lambda *a: 0, gom_giay=3600)
    monkeypatch.setattr(so_nen, 'bo', lambda: bo2)
    log = Path(phien.thu_muc_dot('dot1')['LOG'])
    log.mkdir(parents=True, exist_ok=True)
    (log / so_nen.TOM_TAT).write_text(json.dumps({'thoi_gian': '2026-11-11T10:05:00', 'cap_nhat_so': {'danh_dau': 3, 'khong_co': 1},
                                                  'ho_so_cho': ['HS2']}), encoding='utf-8')
    d = _bang(may)
    assert d['so_nen'] == 'Sổ theo dõi 10:05: 3 thửa đánh dấu, 1 không có trong sổ · 1 hồ sơ chờ kiểm hết dòng'
    j = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', ghi_chu='y')).json()
    assert j['so_nen'] == d['so_nen']


# ------------------------------------------------------------------------------------------------ xóa (máy)
def test_xoa_dong(phien, may):
    def xoa(_id):
        return may.post(f'{URL}/xoa-dong', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': _id})
    r = xoa('HS2#1')
    assert r.status_code == 422 and r.json()['loi'].startswith('HS2#1 là dòng máy đọc cuối cùng của hồ sơ HS2')         # D.30
    assert xoa('HS9#1').status_code == 409                                                                               # D.7
    review.update_review(_p(phien), {}, new_rows=[{'_ma_ho_so': 'HS3', 'H': 'x', '_trang_thai': 'Chưa kiểm'}])
    wb = openpyxl.load_workbook(_p(phien))
    ws = wb[review.SHEET]
    hm = {str(c.value): i for i, c in enumerate(ws[1], 1) if c.value}
    ws.cell(ws.max_row, hm['ID dòng']).value = 'HS3#0'
    wb.save(_p(phien))
    assert xoa('HS3#0').json()['loi'].startswith('HS3#0 là dòng chờ của hồ sơ lỗi khi OCR')                             # D.29
    r = xoa('HS1#2')
    assert r.status_code == 200 and r.json()['thong_bao'] == 'Đã xóa dòng HS1#2' and 'HS1#2' not in _doc(phien)           # D.76


def test_xoa_dong_excel_mo_423(phien, may, monkeypatch):
    def nem(*a, **k):
        raise PermissionError(13, 'đang mở')
    monkeypatch.setattr(review, 'xoa_dong_review', nem)
    r = may.post(f'{URL}/xoa-dong', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#2'})
    assert r.status_code == 423 and r.json()['loi'] == 'Không xóa được: bảng đang mở trong Excel. Đóng Excel rồi bấm Xóa dòng này lại.'   # D.59


def test_luu_excel_mo_423_va_oserror(phien, may, monkeypatch):
    d = _bang(may)

    def nem(*a, **k):
        raise PermissionError(13, 'đang mở')
    monkeypatch.setattr(review, 'update_review', nem)
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='x'))
    assert r.status_code == 423 and r.json()['loi'] == ('Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn '
                                                          'còn trên form).')                                     # D.58

    def nem2(*a, **k):
        raise OSError(28, 'đầy đĩa')
    monkeypatch.setattr(review, 'update_review', nem2)
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='x'))
    assert r.status_code == 500 and r.json()['loi'].startswith('Không ghi được bảng: ')                    # D.61


def test_doc_lai(phien, may, dv):
    _bang(may)
    assert any(k[:1] == ('rs_bang',) for k in dv.nho)
    assert may.post(f'{URL}/doc-lai', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx'}).status_code == 200
    assert not any(k[:1] == ('rs_bang',) for k in dv.nho)


# ------------------------------------------------------------------------------------------------ ảnh
def test_trang_anh_va_anh(phien, may):
    r = may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert [p['label'] for p in d['trang']] == ['GCN 1/2', 'GCN 2/2', 'GT 1/1']                       # D.113
    p0 = d['trang'][0]
    assert p0['k'] == 'HS1-GCN.pdf#1' and (p0['w'], p0['h']) == (1067, 1600) and p0['loi'] == ''
    assert 'HS1-GCN.pdf%231' in p0['url']                                                             # v gồm file#trang: đổi file → URL mới                         # xoay 90° ở máy chủ, cạnh dài 1600 (D.115)
    assert d['trang'][2]['text_focus'] == 'Ngày sinh viết tay'
    assert all(isinstance(p['loc'], list) for p in d['trang'])                                         # bảng Văn bản gọn (19/11/2026)
    assert d['vi_tri']['H']['bbox'] == [0.1, 0.2, 0.5, 0.3] and d['vi_tri']['H']['k'] == 'HS1-GCN.pdf#1'   # D.126
    a = may.get(p0['url'])
    assert a.status_code == 200 and a.headers['content-type'] == 'image/jpeg' and a.content[:2] == b'\xff\xd8'
    assert a.headers['cache-control'].startswith('private, max-age=')
    assert may.get(f'{URL}/anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1', 'trang': 9}).status_code == 422
    assert may.get(f'{URL}/anh', params={'phien': '..', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1', 'trang': 0}).status_code == 422   # D.53
    d2 = may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS2#1'}).json()
    assert [p['label'] for p in d2['trang']] == ['GCN 1/1']


def test_dong_tay_thieu_file_lay_anh_ho_so(phien, may):
    review.update_review(_p(phien), {}, new_rows=[{'_ma_ho_so': 'HS1', 'H': 'tay', '_trang_thai': 'Chưa kiểm'}])
    d = may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#tay1'}).json()
    assert len(d['trang']) == 3                                                                          # D.114


def test_anh_ten_file_trong_bang_co_duong_dan_bi_bo(phien, may):
    """B11 / D.53: ô File GCN của bảng ghi đường dẫn vượt thư mục → không có trang nào (không đọc file ngoài ho_so/<Mã>/)."""
    pdf_gia(phien.thu_muc_dot('dot1')['DOT'] / 'ngoai.pdf')
    review.update_review(_p(phien), {}, new_rows=[{'_ma_ho_so': 'HS2', '_file_gcn': '../../ngoai.pdf, ..\\..\\ngoai.pdf', 'H': 'x',
                                                    '_trang_thai': 'Chưa kiểm'}])
    d = may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS2#tay1'}).json()
    assert d['trang'] == []


def test_toa_do_nen_khong_de_json_vua_ghi(phien, dv, monkeypatch, tmp_path):
    """B9 / D.50: tính trên bản sao; JSON gốc đổi trong lúc tính → bỏ kết quả. Bước 4/5 chạy trên phiên → không kích."""
    from api import anh_ho_so
    from ocr import toa_do
    jp = phien.thu_muc_dot('dot1')['HO_SO'] / 'HS2' / 'HS2.json'
    jp.write_text(json.dumps({'documents': [{'file': 'HS2-GCN.pdf', 'pages': [{'page': 1, 'text': 'x'}]}], 'rows': []}), encoding='utf-8')
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)

    def tinh(p):
        d = json.loads(open(p, encoding='utf-8').read())
        d['documents'][0]['pages'][0]['khung'] = [['x', 0, 0, 1, 1, 1]]
        open(p, 'w', encoding='utf-8').write(json.dumps(d))
        jp.write_text(json.dumps({'documents': [], 'rows': [], 'buoc4': 'ghi lại'}), encoding='utf-8')   # Bước 4 ghi xen
        return 1
    monkeypatch.setattr(toa_do, 'tinh_json', tinh)
    an = anh_ho_so.AnhHoSo()
    assert an.tinh_toa_do_nen(jp, lambda: True) is None                                                 # đang chạy việc trên phiên
    t = an.tinh_toa_do_nen(jp, lambda: False)
    t.join(10)
    assert json.loads(jp.read_text(encoding='utf-8')).get('buoc4') == 'ghi lại'                          # không đè
    assert [x.name for x in jp.parent.iterdir() if x.suffix == '.tmp'] == []


# ------------------------------------------------------------------------------------------------ chế độ kho
@pytest.fixture
def bang_kho(kg):
    k, b = kg.mo()
    t = k.tao_sheet('t/p/dot/p1/ra_soat.xlsx')
    review.tao_ra_soat_sheets(b, t.id, _dong(), BO_QUA, {'HS1': (2, 1), 'HS2': (1, 0)})
    return kg, b, B.BangRef(t.id, review.SHEET)


def test_kho_doc_va_xung_dot_hai_pha(bang_kho, may):
    kg, b, ref = bang_kho
    d = may.get(f'{URL}/phien').json()
    assert d['che_do'] == 'drive' and d['phien'] == [{'ma': 'p1', 'ten': 'p1', 'xong': True, 'bang': ['ra_soat.xlsx']}]
    d = _bang(may, 'p1')
    assert [r['_id'] for r in d['dong']] == ['HS1#1', 'HS1#2', 'HS2#1'] and d['da_lam'] is None and d['so_nen'] is None
    # người khác sửa ô H của HS1#1 sau khi mình nạp; mình sửa H + Ghi chú + Đã kiểm
    goc = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref, full=True)}
    review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'BÌNH SỬA'}}, goc)
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='AN SỬA', ghi_chu='an', trang_thai='Đã kiểm'))
    assert r.status_code == 200, r.json()
    j = r.json()
    assert j['thong_bao'] == 'Đã lưu HS1#1 (có ô không lưu — xem cảnh báo)'
    xd = {x['cot']: x for x in j['xung_dot']}
    assert xd['H · Họ và tên']['hien_tai'] == 'BÌNH SỬA' and xd['H · Họ và tên']['moi'] == 'AN SỬA'      # D.35
    assert xd['Trạng thái rà soát']['ly_do'] == 'chưa đổi vì có ô cùng dòng bị trùng'                     # D.36
    sau = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}
    assert sau['HS1#1']['H'] == 'BÌNH SỬA' and sau['HS1#1']['_trang_thai'] == 'Chưa kiểm' and sau['HS1#1']['_ghi_chu_kiem'] == 'an'
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#2', H='x'))                                          # phien_ban cũ sau lần ghi → 409
    assert r.status_code == 409
    d = _bang(may, 'p1')
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#2', H='A2 mới', trang_thai='Đã kiểm'))                 # không trùng → ghi cả hai (D.37)
    assert r.status_code == 200 and not r.json()['xung_dot']
    sau = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}
    assert sau['HS1#2']['H'] == 'A2 mới' and sau['HS1#2']['_trang_thai'] == 'Đã kiểm'


def test_kho_bang_doi_cho_khong_ghi(bang_kho, may):
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    k, _ = kg.mo()
    k.di_chuyen('t/p/dot/p1/ra_soat.xlsx', 't/p/dot/p1/_cu_1/ra_soat.xlsx')
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='x'))
    assert r.status_code == 409 and 'không còn ở phiên p1' in r.json()['loi']                            # D.38
    assert {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']['H'] == 'A'


def test_kho_xoa_va_them_dong(bang_kho, may):
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    j = may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1', H='NGƯỜI 2')).json()
    assert j['id_moi'] == 'HS1#tay1'
    r = may.post(f'{URL}/xoa-dong', json={'phien': 'p1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#tay1'})
    assert r.status_code == 200 and 'HS1#tay1' not in {x['_id'] for x in review.doc_ra_soat_sheets(b, ref)}
    nk = kg.ms.gia_tri(ref.file_id, B.TAB_NHAT_KY)
    assert any('HS1#tay1' in str(x) for x in nk[1:])                                                    # D.32


def test_kho_loi_doc_cau_khong_traceback(kg, may, monkeypatch):
    from kho.loi import KhoMatKetNoi

    def nem(*a, **k):
        raise KhoMatKetNoi('mất mạng')
    monkeypatch.setattr(ra_soat, 'phien_kho', nem)
    r = may.get(f'{URL}/phien')
    assert r.status_code == 502 and r.json()['loi'].startswith('Không đọc được kho Drive: ')            # D.66
    assert 'Traceback' not in r.text and 'KhoMatKetNoi' not in r.text


def test_ban_chi_ra_soat_chay_duoc(phien, web_gia, runner_tam, monkeypatch):
    """D.132: bản chỉ Rà soát (config.CHI_RA_SOAT) — app chỉ có trang này (Sổ theo dõi không gắn), luôn chế độ máy, đọc / lưu / ảnh chạy."""
    from fastapi.testclient import TestClient

    from api.ung_dung import tao_ung_dung
    from co_dinh_api import May
    monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=8502, runner=runner_tam)
    m = May(TestClient(app, base_url='http://127.0.0.1:8502'))
    m.lay_nc()
    assert [t['ma'] for t in m.get('/api/he-thong/khoi-dong').json()['trang']] == ['ra_soat_ocr']
    assert m.get('/api/so-theo-doi/dong').json()['ma'] == 'khong_co'
    d = _bang(m)
    assert m.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='CHỈ RÀ SOÁT')).status_code == 200 and _doc(phien)['HS1#1']['H'] == 'CHỈ RÀ SOÁT'
    assert m.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'}).status_code == 200


def test_nho_bang_toi_da_hai_ban(phien, may, dv):
    for i in range(4):                                                                                  # D.133: bảng đổi ngoài nhiều lần
        review.update_review(_p(phien), {'HS2#1': {'_ghi_chu': f'lần {i}'}})
        _bang(may)
    assert len([k for k in dv.nho if k[:1] == ('rs_bang',)]) <= 2


def test_kho_dong_khong_con_tren_sheet_409(bang_kho, may):
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    review.xoa_dong_ra_soat_sheets(b, ref, 'HS1#2')                                                    # người khác xóa dòng trên Sheet
    r = may.post(f'{URL}/luu', json=_form(d, 'HS1#2', H='x'))
    assert r.status_code == 409 and 'không còn trên Sheet' in r.json()['loi']                           # D.39 / B4: không "Đã lưu"


def test_kho_loi_doc_anh_cau(bang_kho, may, monkeypatch):
    from kho.loi import KhoMatKetNoi

    def nem(*a, **k):
        raise KhoMatKetNoi('mất mạng')
    monkeypatch.setattr(ra_soat, 'trang_kho', nem)
    r = may.get(f'{URL}/trang-anh', params={'phien': 'p1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'})
    assert r.status_code == 502 and r.json()['loi'].startswith('Không đọc được ảnh trang trên kho Drive: ')   # D.67


def test_trang_hong_chi_trang_do_bao(phien, may, monkeypatch):
    """Q13 / soát PR #148: một trang không dựng được ảnh → chỉ trang đó có `loi`, các trang khác vẫn có ảnh."""
    from api import anh_ho_so
    goc = anh_ho_so.AnhHoSo.jpeg

    def jpeg(self, p, kho=None):
        if p['kind'] == 'gt':
            raise ValueError('trang hỏng')
        return goc(self, p, kho)
    monkeypatch.setattr(anh_ho_so.AnhHoSo, 'jpeg', jpeg)
    r = may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'})
    assert r.status_code == 200
    loi = [p['loi'] for p in r.json()['trang']]
    assert loi[:2] == ['', ''] and loi[2].startswith('Không dựng được ảnh trang GT 1/1 (HS1-GT.pdf): ')


def test_doc_phu_khong_lam_mat_anh_chup(phien, may, dv):
    """Soát PR #148: /trang-anh, /anh khi chưa có ảnh chụp đọc bảng mà KHÔNG lưu / tăng thế hệ; doc-lai chỉ bỏ bảng của mình."""
    from api import nho_dem
    d = _bang(may)
    nho_dem.bo(dv, ('rs_bang',))
    assert may.get(f'{URL}/trang-anh', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'id': 'HS1#1'}).status_code == 200
    assert not [k for k in dv.nho if k[:1] == ('rs_bang',)]
    d = _bang(may)
    assert may.post(f'{URL}/doc-lai', json={'phien': '', 'bang': ''}).status_code == 200
    assert [k for k in dv.nho if k[:1] == ('rs_bang',)]                                                 # không chỉ bảng → không bỏ gì
    assert may.post(f'{URL}/luu', json=_form(d, 'HS1#1', H='sau đọc phụ')).status_code == 200


def test_kho_them_dong_gui_lai_trong_khoa_409(bang_kho, may, dv, monkeypatch):
    """Soát PR #148: ＋ hai tab cùng phien_ban — tab kia ghi xong đúng lúc mình vào khóa (bỏ ảnh chụp): bị chặn TRONG khóa, chỉ một dòng tay."""
    from types import SimpleNamespace

    import api.routers.ra_soat_ocr as R
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    goc_giu = dv.khoa.giu

    def giu(*a, **k):
        R.bo_anh_chup(dv, SimpleNamespace(dia_ban='t/p', tren_kho=True), 'p1', 'ra_soat.xlsx')
        return goc_giu(*a, **k)
    monkeypatch.setattr(dv.khoa, 'giu', giu)
    assert may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1')).status_code == 409
    monkeypatch.setattr(dv.khoa, 'giu', goc_giu)
    d = _bang(may, 'p1')
    assert may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1')).status_code == 200
    assert may.post(f'{URL}/them-dong-chep', json=_form(d, 'HS1#1')).status_code == 409                # gửi lại thân cũ
    assert [x['_id'] for x in review.doc_ra_soat_sheets(b, ref) if '#tay' in x['_id']] == ['HS1#tay1']


def test_mo_thu_muc_ho_so(phien, may, monkeypatch):
    """📂 Mở thư mục hồ sơ đang rà soát (chế độ máy): dot/<phiên>/ho_so/<Mã>/; hồ sơ không có thư mục → 404; phiên ngoài danh sách /
    mã là đường dẫn → 422 — không mở gì."""
    from core import paths
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    d = phien.thu_muc_dot('dot1')['HO_SO'] / 'HS1'
    r = may.post(f'{URL}/mo-ho-so', json={'phien': 'dot1', 'ma': 'HS1'})
    assert r.status_code == 200 and mo == [d] and r.json()['cau'] == 'Đã mở thư mục hồ sơ HS1 (phiên dot1) trong Explorer.'
    r = may.post(f'{URL}/mo-ho-so', json={'phien': 'dot1', 'ma': 'HS9'})
    assert r.status_code == 404 and r.json()['loi'].startswith('Không thấy thư mục hồ sơ HS9 trong phiên dot1')
    assert may.post(f'{URL}/mo-ho-so', json={'phien': 'khong_co', 'ma': 'HS1'}).status_code == 422
    for sai in ('..', '.', '../dot1', 'a/b', 'a\\b', '.an', 'C:', ''):
        assert may.post(f'{URL}/mo-ho-so', json={'phien': 'dot1', 'ma': sai}).status_code == 422, sai
    assert len(mo) == 1


def test_mo_thu_muc_ho_so_che_do_kho_409(kg, may, monkeypatch):
    from core import paths
    monkeypatch.setattr(paths, 'mo_thu_muc', lambda p: pytest.fail('chế độ kho không mở thư mục trên máy'))
    r = may.post(f'{URL}/mo-ho-so', json={'phien': 'p1', 'ma': 'HS1'})
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may'
