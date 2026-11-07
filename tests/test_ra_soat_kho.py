"""Bảng rà soát OCR trên kho (Google Sheet): ocr/review tạo / đọc / sửa trên Sheet (giống hệt bảng xlsx khi đọc), Bước 4 dựng bảng
trên kho, Bước 5 đọc bảng và chỉ kéo JSON hồ sơ, trang Rà soát đọc ảnh trang từ kho — Drive giả + Sheets giả, không mạng."""

import json
import sys
from datetime import date
from types import SimpleNamespace

import pytest

import config
import kho
from conftest import ROOT, load_script, pdf_gia
from kho import bang as B, chia_se, dinh_danh as dd
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from ocr import review
from test_ocr_dot import _json_ho_so, _manifest
from test_review_roundtrip import _row

sys.path.insert(0, str(ROOT / 'ui'))
from core import images, ra_soat  # noqa: E402

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 444 429', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS1#2', 'HS1', H='', I='', J=''),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]


BO_QUA = [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}]
SO_HS = {'HS1': (1, 1), 'HS2': (1, 1)}


@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
    """Drive giả có địa bàn t/p chia cho An, Sheets giả dựng bảng từ nội dung Drive giả; kho.mo_kho_bang → An."""
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    kk.tao_thu_muc('t/p')
    chia_se.cap_quyen(kk, 't/p', AN)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(vai=None, viec=None):
        k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', mo)
    return SimpleNamespace(mc=mc, ms=ms, mo=mo)


def _bang(kg, p='t/p/dot/p1/ra_soat.xlsx'):
    k, b = kg.mo()
    t = k.tao_sheet(p)
    review.tao_ra_soat_sheets(b, t.id, _dong(), BO_QUA, SO_HS)
    return k, b, B.BangRef(t.id, review.SHEET)


def test_bang_tren_sheet_doc_ra_giong_bang_xlsx(kg, tmp_path):
    k, b, ref = _bang(kg)
    f = tmp_path / 'ra_soat.xlsx'
    review.write_review(f, _dong(), BO_QUA, SO_HS)
    assert review.doc_ra_soat_sheets(b, ref) == review.read_review(f)
    tu_sheet, tu_xlsx = review.doc_ra_soat_sheets(b, ref, full=True), review.read_review(f, full=True)
    bo = ('_row', '_goc')
    assert [{k: v for k, v in r.items() if k not in bo} for r in tu_sheet] == [{k: v for k, v in r.items() if k not in bo} for r in tu_xlsx]
    assert tu_sheet[0]['_yellow'] == {'D', 'T', 'U'} and tu_sheet[1]['_yellow'] >= {'C', 'D', 'I', 'J'}
    g = kg.ms.gia_tri(ref.file_id, review.SHEET)
    assert g[0][-2:] == [review.COT_O_VANG, review.COT_MUC] and g[1][4] == 'Thiếu D'
    assert kg.ms.gia_tri(ref.file_id, review.TAB_BO_QUA)[1][1] == 'x.pdf' and kg.ms.gia_tri(ref.file_id, review.TAB_HO_SO)[1] == ['HS1', 1, 1]
    tab = next(t for t in kg.ms.lay(ref.file_id)['tabs'] if t['properties']['title'] == review.SHEET)
    assert len(tab['dk']) == len(review.DATA_COLUMNS) + 3 and ';' in tab['dk'][0]['booleanRule']['condition']['values'][0]['userEnteredValue']
    assert kg.ms.o(ref.file_id, f"'{review.SHEET}'!C2")['dv']['condition']['values'][1]['userEnteredValue'] == review.STATUS_DA


def test_sua_tren_sheet_ky_vong_dong_tay_va_buoc5_ghep(kg):
    k, b, ref = _bang(kg)
    goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
    hm = {h: i for i, h in enumerate(kg.ms.gia_tri(ref.file_id, review.SHEET)[0])}
    o_c = f"'{review.SHEET}'!{chr(65 + hm['C · Số phát hành GCN'])}3"
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, o_c, [['Bình sửa']], 'USER_ENTERED')     # sau khi An đã nạp
    kq, them = review.sua_ra_soat_sheets(
        b, ref, {'HS1#1': {'C': 'AB 344129', 'D': date(2003, 10, 6), '_trang_thai': review.STATUS_DA, '_ghi_chu': 'Sửa theo ảnh'},
                 'HS1#2': {'C': 'An sửa', '_trang_thai': review.STATUS_LOAI, '_ghi_chu': 'Thẻ rác'},
                 'HS2#1': {'I': '', '_trang_thai': review.STATUS_DA}}, goc,
        new_rows=[{'_ma_ho_so': 'HS2', 'H': 'Lê Văn Giả', '_ghi_chu': 'Thêm tay'}, {'_ma_ho_so': 'HS2', 'H': 'Lê Thị Giả'}])
    assert them == 2 and [(x['khoa'], x['cot'], x['hien_tai']) for x in kq.xung_dot] == [('HS1#2', 'C · Số phát hành GCN', 'Bình sửa')]
    doc = review.doc_ra_soat_sheets(b, ref)
    assert [r['_id'] for r in doc] == ['HS1#1', 'HS1#2', 'HS2#1', 'HS2#tay1', 'HS2#tay2']
    assert doc[0]['C'] == 'AB 344129' and doc[0]['D'] == date(2003, 10, 6) and doc[1]['C'] == 'Bình sửa' and doc[1]['_trang_thai'] == review.STATUS_LOAI
    assert doc[2]['I'] == '' and doc[3]['H'] == 'Lê Văn Giả' and doc[3]['_trang_thai'] == review.STATUS_DA
    out, removed, unreviewed = load_script('5_export_ocr_report.py').merge_review(_dong(), doc)   # Bước 5 ghép như với xlsx
    assert unreviewed == 0 and len(removed) == 1 and [r['_id'] for r in out] == ['HS1#1', 'HS2#1', 'HS2#tay1', 'HS2#tay2']
    assert out[0]['C'] == 'AB 344129' and out[0]['_phan_loai'] == 'Đủ C, D, I, J'
    nk = kg.ms.gia_tri(ref.file_id, B.TAB_NHAT_KY)
    assert {(r[5], r[6]) for r in nk[1:]} >= {('HS1#1', 'C · Số phát hành GCN'), ('HS2#1', 'I · Số định danh / CCCD')}


def test_buoc4_chi_tao_ra_soat_dung_bang_tren_kho(kg, dia_ban_tam, monkeypatch, capsys):
    b4 = load_script('4_ocr_processor.py')
    batch = dia_ban_tam.thu_muc_dot('d1')['DOT']
    _manifest(b4, batch, ['HS1'])
    _json_ho_so(batch, 'HS1')
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'd1', '--dia-ban', 't/p', '--chi-tao-ra-soat'])
    b4.main()
    assert 'Google Sheet t/p/dot/d1/ra_soat.xlsx trên kho' in capsys.readouterr().out and not (batch / 'ra_soat.xlsx').exists()
    k, b = kg.mo()
    t = k.thong_tin('t/p/dot/d1/ra_soat.xlsx')
    assert t.kieu == dd.SHEET and [r['_id'] for r in review.doc_ra_soat_sheets(b, B.BangRef(t.id, review.SHEET))] == ['HS1#1']
    b4.main()                                                                # chạy lại: bảng mới, không đè bảng đang rà soát
    assert 'ra_soat_moi_' in capsys.readouterr().out and len(ra_soat.phien_kho(k, 't/p')[0][1]) == 2
    s5 = load_script('5_export_ocr_report.py')
    ten, dong = s5.doc_ra_soat_kho('d1')
    assert str(ten) == 't/p/dot/d1/ra_soat.xlsx' and ten.name == 'ra_soat.xlsx' and [r['_id'] for r in dong] == ['HS1#1']
    with pytest.raises(SystemExit, match='Không thấy bảng rà soát'):
        s5.doc_ra_soat_kho('d1', 'khong_co')


def test_buoc5_tren_kho_chi_keo_json_khong_keo_anh(kg, tmp_path, monkeypatch):
    import chay_tren_kho
    from kho import khoa
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    k, _ = kg.mo()
    kk = Kho(kg.mc.ket_noi(KHO), kg.mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    chia_se.cap_quyen(kk, kk.dam_bao_diem_vao('_he_thong').duong_dan, AN)
    for p, nd in (('manifest.json', b'{}'), ('tong_ket.json', b'{}'), ('ho_so/HS1/HS1.json', b'{}'), ('ho_so/HS1/HS1-GCN.pdf', b'pdf')):
        k.ghi_bytes(f't/p/dot/p1/{p}', nd)
    thay = {}

    def chay(script, tham_so, vt, dia_ban):
        thay['co'] = sorted(p.relative_to(vt.goc / 'data').as_posix() for p in (vt.goc / 'data').rglob('*') if p.is_file())
        return 0
    argv = ['--buoc', '5', '--dot', 'p1', '--dia-ban', 't/p', '--', '5_export_ocr_report.py', '--dot', 'p1']
    assert chay_tren_kho.main(argv, kho=k, chay=chay) == 0
    assert thay['co'] == ['t/p/dot/p1/ho_so/HS1/HS1.json', 't/p/dot/p1/manifest.json', 't/p/dot/p1/tong_ket.json']


def test_anh_trang_va_json_ho_so_doc_tu_kho(kg, tmp_path):
    k, _ = kg.mo()
    k.ghi_bytes('t/p/dot/p1/ho_so/HS 1/HS 1-GCN.pdf', pdf_gia(tmp_path / 'gcn.pdf', pages=2, size=(60, 90)).read_bytes())
    k.ghi_bytes('t/p/dot/p1/ho_so/HS 1/HS 1-GT.pdf', pdf_gia(tmp_path / 'gt.pdf', size=(60, 90)).read_bytes())
    k.ghi_bytes('t/p/dot/p1/ho_so/HS 1/HS_1.json', json.dumps(
        {'documents': [{'file': 'HS 1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'chữ trang 1'}]}]}).encode('utf-8'))
    trang, jtep = ra_soat.trang_kho(k, 't/p', 'p1', 'HS 1', 'HS 1-GCN.pdf', 'HS 1-GT.pdf')
    assert [(x['kind'], x['page'], x['label']) for x in trang] == [('gcn', 1, 'GCN 1/2'), ('gcn', 2, 'GCN 2/2'), ('gt', 1, 'GT 1/1')]
    hs = images.ho_so_pages(k.doc_bytes(jtep.duong_dan))
    assert hs[('HS 1-GCN.pdf', 1)]['rotation'] == 90 and hs[('HS 1-GCN.pdf', 1)]['text'] == 'chữ trang 1'
    assert trang[0]['tep'].duong_dan.endswith('HS 1-GCN.pdf') and trang[1]['tep'] is trang[0]['tep']
    assert images.jpeg_size(images.thumb_bytes(k.doc_bytes(trang[0]['tep'].duong_dan), max_side=90, rotate=90, page=1)) == (90, 60)
    assert ra_soat.trang_kho(k, 't/p', 'p1', 'KHONG', 'x.pdf', '') == ([], None)


def test_trang_ra_soat_che_do_kho(kg, monkeypatch):
    st_testing = pytest.importorskip('streamlit.testing.v1')
    import streamlit as st
    _bang(kg)
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(ra_soat, 'ket_noi_kho', lambda: kg.mo(viec='ra_soat'))
    st.cache_resource.clear()
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'views' / '3_ra_soat_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert [s.value for s in at.selectbox][:2] == ['p1', at.selectbox[1].value] and 'ra_soat' in str(at.selectbox[1].value.duong_dan)
    assert any(r.label == 'Trạng thái rà soát' for r in at.radio)
    st.cache_resource.clear()


def test_xoa_dong_tren_sheet_ghi_nhat_ky_va_kiem_lai(kg, monkeypatch):
    """Nút 🗑 trên kho (02/11/2026): Bang.xoa_dong xóa đúng dòng theo ID, nội dung dòng vào _NHAT_KY; dòng bị dời trong lúc xóa (người
    khác xóa / sắp xếp xen giữa) → thêm lại dòng lỡ xóa, KhoLoi, dòng cần xóa vẫn còn."""
    k, b, ref = _bang(kg)
    kq, cu = review.xoa_dong_ra_soat_sheets(b, ref, 'HS1#2')
    assert cu['ID dòng'] == 'HS1#2' and [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)] == ['HS1#1', 'HS2#1']
    nk = kg.ms.gia_tri(ref.file_id, B.TAB_NHAT_KY)
    assert nk[-1][5:7] == ['HS1#2', '(xóa dòng)'] and json.loads(nk[-1][7])['ID dòng'] == 'HS1#2'
    with pytest.raises(KeyError):
        review.xoa_dong_ra_soat_sheets(b, ref, 'HS1#2')

    goc = b._doc_bang
    monkeypatch.setattr(b, '_doc_bang', lambda r: (lambda td: (td[0], [(so + 1 if so == 2 else so - 1 if so == 3 else so, d)
                                                                       for so, d in td[1]]))(goc(r)))   # bản đọc lệch: HS1#1 ↔ HS2#1
    with pytest.raises(B.KhoLoi, match='xóa nhầm dòng HS2#1 — đã thêm lại'):
        review.xoa_dong_ra_soat_sheets(b, ref, 'HS1#1')
    monkeypatch.setattr(b, '_doc_bang', goc)
    assert sorted(r['_id'] for r in review.doc_ra_soat_sheets(b, ref)) == ['HS1#1', 'HS2#1']
