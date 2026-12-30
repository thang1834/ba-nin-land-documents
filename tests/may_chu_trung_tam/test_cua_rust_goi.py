"""GET /api/v1/tho/viec/{id}/goi qua cửa Rust (rust/crates/may_chu/src/tep/goi.rs) đúng như bản Python
(trung_tam/routers/tho.py::goi_vung_tam).

Mỗi ca gieo lại CSDL + kho tệp (_gieo_nhap + _gieo_goi dưới đây: danh sách đã làm db0, phiên ocr_khac + HS9, bảng rà
soát ocr_cu, cây tệp địa bàn, các việc goi), gọi một lần thẳng Python rồi một lần qua cửa (`rust ghi *`).

Parity ZIP so theo CẤU TRÚC sau khi giải nén (quyết định đã chốt, như nhóm A): danh sách file, nội dung JSON từng byte,
bảng rà soát qua _bang_xlsx, Biểu 1 qua openpyxl — KHÔNG đòi trùng sha256 cả gói (ZIP Rust STORED, Python DEFLATED; xlsx
nhúng giờ tạo nên byte khác mỗi lần dựng). Dữ liệu làm hai bản lệch nhau được, bài học #989: họ tên / diện tích / PDF của
HS0 khác HS9, manifest / tổng kết khác nhau. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật
(fixture may_nhap)."""

import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl
import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS

from .test_cua_rust_ghi import _so_tra_loi, sessionmaker_  # noqa: F401 — _so_tra_loi dùng ở các ca lỗi
from .test_cua_rust_ghi_nhap import S, TEP, _gieo_nhap, may_nhap  # noqa: F401 — may_nhap: fixture
from .test_cua_rust_chia_gop_a3a4 import _bang_xlsx, _dong, _la_rust

GOC = Path(__file__).resolve().parents[2]
PHIEN_MAY = 'ocr_cu'
BANG = 'ra_soat.xlsx'
DIA_BAN = 'data/bac_ninh/cam_ly'
DOT_CU = f'{DIA_BAN}/dot/ocr_cu'
DOT_KHAC = f'{DIA_BAN}/dot/ocr_khac'


def _gieo_goi(m):
    """_gieo_nhap + danh sách đã làm db0, phiên ocr_khac + HS9, bảng rà soát ocr_cu, cây tệp địa bàn, các việc goi."""
    c = _gieo_nhap(m)
    with sessionmaker_(m) as p:
        db0, admin, nv = c['db0'], c['id_admin'], c['id_nv']
        tb_tho = p.execute(select(M.Device.id).where(M.Device.loai == 'tho',
                                                     M.Device.nguoi_dung_id == admin)).scalar_one()
        p.add(M.DoneSource(dia_ban_id=db0, ten='bieu_01.xlsx', sheet='Biểu 1'))
        p.add_all([M.DoneRow(dia_ban_id=db0, dong=d, ma=ma, khoa_ma=k, to_thua=tt, chu=ch, dia_chi=dc)
                   for d, ma, k, tt, ch, dc in (
                       (2, 'AB 100100', 'ab 100100', '12_34', 'NGUYỄN VĂN A', 'Thôn Alpha'),
                       (5, 'AB 200200', 'ab 200200', '13_5', 'TRẦN THỊ B', None),
                       (7, '=CÔNG THỨC', None, '15_1', 'LÊ VĂN C', None),
                       (9, '', None, '14_7', None, 'Xóm Mới'))])
        po_cu = p.execute(select(M.OcrSession).where(M.OcrSession.ma == PHIEN_MAY)).scalar_one()
        po_khac = M.OcrSession(dia_ban_id=db0, ma='ocr_khac', manifest={'don_vi': 'Beta'}, tong_ket={'ho_so': 1})
        p.add(po_khac)
        p.flush()
        # phiên mà chuan_hoa_viec_ocr tính ra cho đơn vị Alpha ('ocr_' + tên đơn vị không dấu, thường) —
        # để ca chuẩn hóa kiểm được phien_ocr_id được gán đúng phiên đó
        po_alpha = M.OcrSession(dia_ban_id=db0, ma='ocr_alpha', manifest=None, tong_ket=None)
        p.add(po_alpha)
        p.flush()
        hs0 = p.execute(select(M.Dossier).where(M.Dossier.ma == 'HS0')).scalar_one()
        hs0.ket_qua = {'ma_ho_so': 'HS0', 'so': 1, 'rows': [
            {'_id': 'HS0#1', 'D': '2003-10-06', 'J': '1974-11-02', 'H': 'NGUYỄN VĂN A'},
            {'D': 'không ngày', 'H': 'TRẦN THỊ B'}]}
        hs9 = M.Dossier(phien_ocr_id=po_khac.id, ma='HS9', ket_qua={'ma_ho_so': 'HS9', 'rows': [
            {'_id': 'HS9#1', 'D': '2001-01-15', 'H': 'NGUYỄN VĂN E'}]})
        p.add(hs9)
        p.flush()
        tep = {k: p.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == S[k])).scalar_one() for k in ('s1', 's2', 's3', 's4')}
        p.add(M.DossierFile(ho_so_id=hs9.id, ten='HS9-GCN.pdf', tep_id=tep['s3'], so_trang=1))
        db = p.get(M.Locality, db0)
        RS.import_table(p, db, PHIEN_MAY, BANG, [
            _dong('HS0#1', 'HS0', C='AB 100100', D=date(2003, 10, 6), H='NGUYỄN VĂN A', J=date(1974, 11, 2), AA=86.3),
            _dong('HS0#2', 'HS0', H='TRẦN THỊ B', J='1980', _trang_thai='Đã kiểm', _ghi_chu_kiem='xem lại')])
        p.add_all([M.LocalityFile(dia_ban_id=db0, duong=d, tep_id=tep[k], nguoi_sua_id=nv) for d, k in (
            ('dot/d1/phan_loai/ket_qua.xlsx', 's3'), ('dot/d1/phan_loai/moi.xlsx', 's4'),
            ('ban_do/nhat_ky_quy_chu.xlsx', 's1'),
            ('dau_vao/ban_do/nam/a.dgn', 's1'), ('dau_vao/ban_do/nam/b.DGN', 's2'),
            ('ban_do/nam/c.json', 's3'), ('ban_do/nam/raw/d.json', 's4'), ('ban_do/nam/e.txt', 's1'))])

        def viec(loai, tham_so, **kw):
            kw.setdefault('thiet_bi_nhan_id', tb_tho)
            # việc đang giữ ngoài đời luôn có hạn thuê (nhan_viec đặt han_thue = bây giờ + số giây thuê);
            # GET /tho/tep/{sha256} kiểm han_thue > now() nên fixture phải có hạn thuê trong tương lai
            kw.setdefault('han_thue', datetime.now(timezone.utc) + timedelta(hours=1))
            v = M.Job(dia_ban_id=db0, loai=loai, trang_thai='dang_lam', so_lan_nhan=1,
                       tham_so=tham_so, **kw)
            p.add(v)
            p.flush()
            return v.id

        ts_ocr = {'don_vi': 'Alpha', 'loai': 'gcn', 'ma_phien': 'ocr_cu', 'thon': 'Alpha',
                  'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
        c.update({
            'tb_tho': tb_tho, 'po_cu': po_cu.id, 'po_khac': po_khac.id, 'po_alpha': po_alpha.id,
            'v_ocr': viec('ocr', dict(ts_ocr), phien_ocr_id=po_cu.id),
            'v_nhom': viec('ocr', {**ts_ocr, 'nhom': ['hs9']}, phien_ocr_id=po_cu.id),
            'v_chuan_hoa': viec('ocr', {'thon': 'Alpha', 'loai_ho_so': 'gcn', 'ho_so': [
                {'ma': 'HS9', 'tep': [{'ten': 'a.pdf', 'sha256': S['s1']}, {'ten': 'b.pdf', 'sha256': S['s3']}]}]}),
            'v_ra_soat': viec('ocr', {**ts_ocr, 'chi_tao_ra_soat': True}, phien_ocr_id=po_cu.id),
            'v_buoc1': viec('buoc_1', {'loai': 'buoc_1', 'dot': 'd1', 'kieu': 'phan_loai',
                             'moi': 'dot/d1/phan_loai/moi.xlsx', 'tdp': 'Alpha'}),
            'v_buoc1_dalam': viec('buoc_1', {'loai': 'buoc_1', 'dot': 'd1', 'kieu': 'phan_loai',
                                   'da_xu_ly': 'x.xlsx', 'da_xu_ly_sheet': 'S1', 'da_lam_dia_ban': True}),
            'v_tach': viec('buoc_1', {'loai': 'buoc_1', 'dot': 'd1', 'kieu': 'tach_thon_cu', 'loc_chu': 'Alpha'}),
            'v_bando': viec('doc_ban_do', {'loai': 'doc_ban_do', 'bo': 'nam'}),
            'v_bando_ghide': viec('doc_ban_do', {'loai': 'doc_ban_do', 'bo': 'nam', 'ghi_de': True}),
            'v_bando_dgn': viec('doc_ban_do', {'loai': 'doc_ban_do', 'bo': 'nam',
                                               'dgn': ['dau_vao/ban_do/nam/b.DGN']}),
            'v_loai_khac': viec('doc_phieu', {}),
            'v_khong_giu': viec('ocr', dict(ts_ocr), thiet_bi_nhan_id=None, phien_ocr_id=po_cu.id),
        })
        p.commit()
    return c


def _goi(m, kh, ben, lam):
    """Gieo lại rồi chạy `lam(c, kh, ben)` một lần → kết quả của nó."""
    c = _gieo_goi(m)
    return lam(c, kh, ben)


def _doi(m, lam):
    """Chạy `lam` một lần thẳng Python rồi một lần qua cửa → (kết quả Python, kết quả cửa)."""
    return _goi(m, m.py, 'python', lam), _goi(m, m.rs, 'rust', lam)


def _duong(vid):
    return f'/api/v1/tho/viec/{vid}/goi'


def _lay_goi(c, kh, ben, vid, **params):
    r = kh.get(_duong(vid), headers=c['h']['tho'], params={'lan_nhan': 1, **params})
    assert r.status_code == 200, r.text
    _la_rust(r, ben)
    assert r.headers['content-type'] == 'application/zip'
    assert r.headers.get('accept-ranges') == 'bytes'
    assert 'attachment' in r.headers['content-disposition'] and f'viec_{vid}.zip' in r.headers['content-disposition']
    return r.content


def _bieu_1(b):
    """Biểu 1 trong ZIP → (tên sheet, [(dòng, cột, giá trị)] ô có chữ)."""
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
    ws = wb.active
    return ws.title, sorted((cell.row, cell.column, cell.value)
                            for row in ws.iter_rows() for cell in row if cell.value not in (None, ''))


def _so_zip_goi(a, b):
    """So hai gói ZIP theo cấu trúc: danh sách file, JSON / PDF từng byte, bảng rà soát qua _bang_xlsx, Biểu 1 qua _bieu_1."""
    za, zb = zipfile.ZipFile(io.BytesIO(a)), zipfile.ZipFile(io.BytesIO(b))
    assert za.testzip() is None and zb.testzip() is None
    assert sorted(za.namelist()) == sorted(zb.namelist())
    lech = []
    for ten in za.namelist():
        x, y = za.read(ten), zb.read(ten)
        if ten.endswith('ra_soat.xlsx'):
            if _bang_xlsx(x) != _bang_xlsx(y):
                lech.append(f'{ten}: bảng rà soát khác')
        elif ten.endswith('.xlsx'):
            if _bieu_1(x) != _bieu_1(y):
                lech.append(f'{ten}: Biểu 1 khác')
        elif x != y:
            lech.append(f'{ten}: nội dung khác')
    return lech


def _tho_json(z):
    return json.loads(z.read('_tho.json'))


def _viec_tep(m, vid):
    with sessionmaker_(m) as p:
        return sorted(r[0] for r in p.execute(select(M.JobFile.sha256).where(M.JobFile.viec_id == vid)).all())


# ------------------------------------------------------------------------------------------------------------ OCR thường
def test_goi_ocr_thuong(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_ocr'])))
        assert sorted(z.namelist()) == sorted([
            '_tho.json', f'{DIA_BAN}/dia_ban.json', f'{DIA_BAN}/thon.json', f'{DIA_BAN}/dau_vao/excel/bieu_01.xlsx',
            f'{DOT_CU}/manifest.json', f'{DOT_CU}/tong_ket.json', f'{DOT_CU}/ho_so/HS0/HS0.json', f'{DOT_CU}/ra_soat.xlsx',
            f'{DOT_KHAC}/ho_so/HS9/HS9.json'])
        # HS9-GCN.pdf chỉ ghi tên vào _tho.json['tep'] (máy thợ kéo sau qua /tho/tep/{sha256}), không nằm trong ZIP —
        # dung_goi_ocr chỉ ghi JSON / xlsx xuống cây tạm, như bản Python. Kiểm nội dung PDF qua tuyến kéo tệp thay cho đọc ZIP.
        t3 = kh.get(f"/api/v1/tho/tep/{S['s3']}", headers=c['h']['tho'])
        assert t3.status_code == 200 and t3.content == TEP['s3'], t3.text
        assert json.loads(z.read(f'{DOT_CU}/manifest.json')) == {'don_vi': 'Alpha', 'n': 1}
        assert json.loads(z.read(f'{DOT_CU}/tong_ket.json')) == {'ho_so': 1}
        assert json.loads(z.read(f'{DOT_CU}/ho_so/HS0/HS0.json'))['rows'][0]['H'] == 'NGUYỄN VĂN A'
        assert json.loads(z.read(f'{DIA_BAN}/dia_ban.json')) == {
            'quy_doi_to': {'cu': {'12': '5'}}, 'so': [1.5, 2, 100000.0, 0.1], 'ten': ['Tỉnh', 'Xã "P"'],
            'da_lam': {'file': 'bieu_01.xlsx', 'sheet': 'Biểu 1'}}
        assert json.loads(z.read(f'{DIA_BAN}/thon.json')) == {
            'thon': ['Alpha', 'Beta'], 'to_ban_do': {'Alpha': ['3']},
            'thon_cu': {'Alpha': {'Zulu': ['9'], 'A': ['1']}}}
        assert _bieu_1(z.read(f'{DIA_BAN}/dau_vao/excel/bieu_01.xlsx')) == ('Biểu 1', [
            (1, 3, 'Số phát hành GCN'), (1, 8, 'Họ và tên chủ sử dụng'), (1, 22, 'Số hiệu tờ trên bản đồ địa chính'),
            (1, 23, 'Số thứ tự thửa trên bản đồ địa chính'), (1, 24, 'Địa chỉ thửa đất'),
            (2, 3, 'AB 100100'), (2, 8, 'NGUYỄN VĂN A'), (2, 22, '12'), (2, 23, '34'), (2, 24, 'Thôn Alpha'),
            (5, 3, 'AB 200200'), (5, 8, 'TRẦN THỊ B'), (5, 22, '13'), (5, 23, '5'),
            (7, 3, '=CÔNG THỨC'), (7, 8, 'LÊ VĂN C'), (7, 22, '15'), (7, 23, '1'),
            (9, 22, '14'), (9, 23, '7'), (9, 24, 'Xóm Mới')])
        dong, aa, dau = _bang_xlsx(z.read(f'{DOT_CU}/ra_soat.xlsx'))
        assert dong == [('HS0#1', 'HS0', 'NGUYỄN VĂN A'), ('HS0#2', 'HS0', 'TRẦN THỊ B')] and aa == {'HS0#1': 86.3, 'HS0#2': ''}
        tho = _tho_json(z)
        assert tho['viec_id'] == c['v_ocr'] and tho['ma_phien'] == 'ocr_cu' and tho['don_vi'] == 'Alpha' and tho['loai'] == 'gcn'
        assert tho['thu_muc_nguon'] == f'{DIA_BAN}/dau_vao/ho_so_quet/Alpha'
        assert tho['nguon'] == {'HS9/a.pdf': S['s1'], 'cu.pdf': S['s2']}
        # Thứ tự tep theo ORDER BY duong của PostgreSQL (collation xếp theo alphabet, 'c' < 'h' nên cu.pdf
        # trước HS9/a.pdf) — không phải thứ tự sorted() của Python (theo byte, 'H' < 'c').
        assert tho['tep'] == [
            {'duong': f'{DIA_BAN}/dau_vao/ho_so_quet/Alpha/cu.pdf', 'sha256': S['s2'], 'co': len(TEP['s2'])},
            {'duong': f'{DIA_BAN}/dau_vao/ho_so_quet/Alpha/HS9/a.pdf', 'sha256': S['s1'], 'co': len(TEP['s1'])},
            {'duong': f'{DOT_KHAC}/ho_so/HS9/HS9-GCN.pdf', 'sha256': S['s3'], 'co': len(TEP['s3'])}]
        assert tho['bang'] == ['ra_soat.xlsx']
        assert _viec_tep(may_nhap, c['v_ocr']) == sorted({t['sha256'] for t in tho['tep']})
        # máy thợ kéo được tệp trong gói, tệp ngoài gói thì 403
        t = kh.get(f"/api/v1/tho/tep/{S['s1']}", headers=c['h']['tho'])
        assert t.status_code == 200 and t.content == TEP['s1'], t.text
        _la_rust(t, ben)
        r403 = kh.get(f"/api/v1/tho/tep/{S['s9']}", headers=c['h']['tho'])
        assert r403.status_code == 403, r403.text
        return _lay_goi(c, kh, ben, c['v_ocr']), r403

    (a, a403), (b, b403) = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq
    assert not (kq := _so_tra_loi(a403, b403, ())), kq


def test_goi_ocr_nhom_goc_lo(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_nhom'])))
        tho = _tho_json(z)
        assert tho['nguon'] == {'HS9/a.pdf': S['s1']}
        assert [t['duong'] for t in tho['tep']] == [
            f'{DIA_BAN}/dau_vao/ho_so_quet/Alpha/HS9/a.pdf', f'{DOT_KHAC}/ho_so/HS9/HS9-GCN.pdf']
        assert 'goc_lo' not in tho['tham_so']          # _tho.json giữ tham_so cũ, goc_lo chỉ ghi vào CSDL
        with sessionmaker_(may_nhap) as p:
            v = p.get(M.Job, c['v_nhom'])
            goc_lo = v.tham_so['goc_lo']
            assert goc_lo['lan_nhan'] == 1
            # manifest / total_result lấy từ CSDL sau vòng qua JSONB (PostgreSQL xếp lại khóa theo độ dài rồi theo
            # thứ tự abc — {'n': 1, 'don_vi': 'Alpha'}) rồi mới dumps: tính sha từ đúng chuỗi đó, như ghi_goc_lo.
            po = p.get(M.OcrSession, v.phien_ocr_id)
            than = json.dumps({'manifest': po.manifest, 'tong_ket': po.tong_ket}, ensure_ascii=False).encode()
        assert goc_lo['sha256'] == hashlib.sha256(than).hexdigest()
        kho_tep = may_nhap.kho / goc_lo['sha256'][:2] / goc_lo['sha256'][2:4] / goc_lo['sha256']
        assert kho_tep.read_bytes() == than
        return _lay_goi(c, kh, ben, c['v_nhom'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_ocr_chuan_hoa(may_nhap):
    def lam(c, kh, ben):
        _lay_goi(c, kh, ben, c['v_chuan_hoa'])
        with sessionmaker_(may_nhap) as p:
            v = p.get(M.Job, c['v_chuan_hoa'])
            assert v.phien_ocr_id == c['po_alpha']
            assert v.tham_so == {'thon': 'Alpha', 'loai_ho_so': 'gcn', 'ho_so': [
                {'ma': 'HS9', 'tep': [{'ten': 'a.pdf', 'sha256': S['s1']}, {'ten': 'b.pdf', 'sha256': S['s3']}]}],
                'don_vi': 'Alpha', 'loai': 'gcn', 'ma_phien': 'ocr_alpha', 'ghi_de': False, 'ocr_lai': [],
                'ke_ca_da_lam': False}
            assert sorted(h.duong for h in p.execute(
                select(M.ScannedDossier).where(M.ScannedDossier.dia_ban_id == c['db0'], M.ScannedDossier.loai == 'gcn',
                                         M.ScannedDossier.don_vi == 'Alpha')).scalars()) == ['HS9/a.pdf', 'HS9/b.pdf', 'cu.pdf']
            sk = p.execute(select(M.Event).where(M.Event.loai == 'sua', M.Event.doi_tuong == 'ho_so_quet',
                                                 M.Event.dia_ban_id == c['db0']).order_by(M.Event.id.desc())).scalars().first()
            assert sk.du_lieu == {'loai': 'gcn', 'don_vi': 'Alpha', 'them': 1, 'thay': 0, 'giu': 1, 'bo': 0}
        return _lay_goi(c, kh, ben, c['v_chuan_hoa'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_ocr_chi_tao_ra_soat(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_ra_soat'])))
        assert sorted(z.namelist()) == sorted([
            '_tho.json', f'{DIA_BAN}/dia_ban.json', f'{DIA_BAN}/thon.json', f'{DIA_BAN}/dau_vao/excel/bieu_01.xlsx',
            f'{DOT_CU}/manifest.json', f'{DOT_CU}/tong_ket.json', f'{DOT_CU}/ho_so/HS0/HS0.json', f'{DOT_CU}/ra_soat.xlsx'])
        tho = _tho_json(z)
        assert tho['nguon'] == {} and tho['tep'] == [] and tho['bang'] == ['ra_soat.xlsx']
        assert _viec_tep(may_nhap, c['v_ra_soat']) == []
        return _lay_goi(c, kh, ben, c['v_ra_soat'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


# ------------------------------------------------------------------------------------------------------------ chạy script
def test_goi_buoc1_phan_loai(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_buoc1'])))
        assert sorted(z.namelist()) == sorted([
            '_tho.json', f'{DIA_BAN}/dia_ban.json', f'{DIA_BAN}/thon.json', f'{DIA_BAN}/dau_vao/excel/bieu_01.xlsx'])
        tho = _tho_json(z)
        assert tho['script'] == '1_process_land_data.py'
        assert tho['doi_so'] == ['--dot', 'd1', '--moi', '{dia_ban}/dot/d1/phan_loai/moi.xlsx', '--tdp', 'Alpha']
        assert tho['day'] == ['dot/d1/phan_loai/'] and tho['bo_qua'] == []
        assert tho['thu_muc_dia_ban'] == DIA_BAN
        assert tho['tep'] == [
            {'duong': f'{DIA_BAN}/dot/d1/phan_loai/ket_qua.xlsx', 'sha256': S['s3'], 'co': len(TEP['s3'])},
            {'duong': f'{DIA_BAN}/dot/d1/phan_loai/moi.xlsx', 'sha256': S['s4'], 'co': len(TEP['s4'])},
            {'duong': f'{DIA_BAN}/ban_do/nhat_ky_quy_chu.xlsx', 'sha256': S['s1'], 'co': len(TEP['s1'])}]
        assert tho['truoc'] == {'dot/d1/phan_loai/ket_qua.xlsx': S['s3'], 'dot/d1/phan_loai/moi.xlsx': S['s4'],
                                'ban_do/nhat_ky_quy_chu.xlsx': S['s1']}
        assert _viec_tep(may_nhap, c['v_buoc1']) == sorted({t['sha256'] for t in tho['tep']})
        return _lay_goi(c, kh, ben, c['v_buoc1'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_buoc1_da_lam(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_buoc1_dalam'])))
        tho = _tho_json(z)
        # plan thêm '--da-xu-ly <file>' cho chính file da_xu_ly ('x.xlsx') trước cặp '--da-xu-ly-sheet S1',
        # rồi mới thêm cặp của danh sách đã làm của địa bàn
        assert tho['doi_so'] == ['--dot', 'd1', '--da-xu-ly', '{dia_ban}/x.xlsx', '--da-xu-ly-sheet', 'S1',
                                 '--da-xu-ly', '{dia_ban}/dau_vao/excel/bieu_01.xlsx', '--da-xu-ly-sheet', 'Biểu 1']
        return _lay_goi(c, kh, ben, c['v_buoc1_dalam'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_buoc1_tach_thon_cu(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_tach'])))
        tho = _tho_json(z)
        assert tho['doi_so'] == ['--dot', 'd1', '--tach-theo-thon-cu', '--loc-chu', 'Alpha']
        assert tho['day'] == ['dot/d1/phan_loai/'] and tho['bo_qua'] == []
        return _lay_goi(c, kh, ben, c['v_tach'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_doc_ban_do(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_bando'])))
        tho = _tho_json(z)
        assert tho['script'] == 'xuat_ban_do.py'
        assert tho['doi_so'] == ['--bo', 'nam', '--dgn', '{dia_ban}/dau_vao/ban_do/nam/a.dgn',
                                 '{dia_ban}/dau_vao/ban_do/nam/b.DGN']
        assert tho['day'] == ['ban_do/nam/'] and tho['bo_qua'] == ['*/raw/*', '*.pid']
        assert [t['duong'] for t in tho['tep']] == [
            f'{DIA_BAN}/dau_vao/ban_do/nam/a.dgn', f'{DIA_BAN}/dau_vao/ban_do/nam/b.DGN',
            f'{DIA_BAN}/ban_do/nam/c.json']
        return _lay_goi(c, kh, ben, c['v_bando'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_doc_ban_do_ghi_de(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_bando_ghide'])))
        tho = _tho_json(z)
        assert tho['doi_so'] == ['--bo', 'nam', '--dgn', '{dia_ban}/dau_vao/ban_do/nam/a.dgn',
                                 '{dia_ban}/dau_vao/ban_do/nam/b.DGN', '--ghi-de']
        assert [t['duong'] for t in tho['tep']] == [
            f'{DIA_BAN}/dau_vao/ban_do/nam/a.dgn', f'{DIA_BAN}/dau_vao/ban_do/nam/b.DGN']
        return _lay_goi(c, kh, ben, c['v_bando_ghide'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


def test_goi_doc_ban_do_dgn_cho_san(may_nhap):
    def lam(c, kh, ben):
        z = zipfile.ZipFile(io.BytesIO(_lay_goi(c, kh, ben, c['v_bando_dgn'])))
        tho = _tho_json(z)
        assert [t['duong'] for t in tho['tep']] == [
            f'{DIA_BAN}/dau_vao/ban_do/nam/b.DGN', f'{DIA_BAN}/ban_do/nam/c.json']
        return _lay_goi(c, kh, ben, c['v_bando_dgn'])

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip_goi(a, b)), kq


# ------------------------------------------------------------------------------------------------------------ lỗi
def test_goi_loi(may_nhap):
    def lam(c, kh, ben):
        tho, nv = c['h']['tho'], c['h']['nv']
        ra = [kh.get(_duong(c['v_loai_khac']), headers=tho, params={'lan_nhan': 1}),
              kh.get(_duong(c['v_khong_giu']), headers=tho, params={'lan_nhan': 1}),
              kh.get(_duong(999999), headers=tho, params={'lan_nhan': 1}),
              kh.get(_duong(c['v_ocr']), headers=nv, params={'lan_nhan': 1}),
              kh.get(_duong(c['v_ocr'])),
              kh.get(_duong(c['v_ocr']), headers=tho, params={'lan_nhan': 2}),
              kh.get(_duong(c['v_ocr']), headers=tho, params={'lan_nhan': 'x'})]
        if ben == 'rust':
            # thiếu / sai lan_nhan thì cửa nhường Python (không assert dấu Rust ở hai trả lời cuối)
            for r in ra[:5]:
                assert r.headers.get('x-banin-cua') == 'rust', r.headers
        return ra

    a, b = _doi(may_nhap, lam)
    assert [r.status_code for r in a] == [422, 409, 404, 403, 401, 409, 422]
    for x, y in zip(a, b):
        assert not (kq := _so_tra_loi(x, y, ())), kq


# ------------------------------------------------------------------------------------------------------------ bảng của cửa
def test_moi_tuyen_co_trong_bang():
    """Tuyến goi có dòng trong bảng của cửa (tep/mod.rs) — người gộp thêm theo GHI-CHU.md."""
    tep = (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text(encoding='utf-8')
    assert '"/api/v1/tho/viec/{id}/goi", goi::goi, true, ghi' in tep
    assert re.search(r'^(pub\(crate\) )?mod goi;$', tep, re.M)  # pub(crate) từ lát buoc_1: viec_nen dùng chung dung_goi_buoc_viec
