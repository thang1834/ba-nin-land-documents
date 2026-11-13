"""API Chia phiên / Gộp bảng trả về của trang Rà soát OCR (ui/api/routers/ra_soat_ocr_chia_gop.py). Dữ liệu giả (tên A, B; mã HS1…)."""

import json
import shutil
import zipfile
from datetime import date

import pytest

from conftest import pdf_gia
from core import chia_gop_ra_soat as cg
from core import paths
from ocr import review
from test_giao_dien_kho import kg  # noqa: F401 — fixture chế độ kho (Drive + Sheets giả)

URL = '/api/ra-soat/chia-gop'
GIAO = [{'ten': 'A', 'ma': ['HS1', 'HS2']}, {'ten': 'B', 'ma': ['HS3']}]


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '1 / 1', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


@pytest.fixture
def phien(dia_ban_tam):
    td = dia_ban_tam.thu_muc_dot('dot1')
    for ma in ('HS1', 'HS2', 'HS3'):
        pdf_gia(td['HO_SO'] / ma / f'{ma}-GCN.pdf')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    review.write_review(td['RA_SOAT'], [
        _row('HS1#1', 'HS1', C='AB 1', D=date(2020, 1, 1), H='A', AA=10.0), _row('HS1#2', 'HS1', C='AB 1', H='A2'),
        _row('HS2#1', 'HS2', C='AB 2', H='B'), _row('HS3#1', 'HS3', C='AB 3', H='C'), _row('HS3#2', 'HS3', C='AB 3', H='C2')],
        [], {'HS1': (1, 0), 'HS2': (1, 0), 'HS3': (1, 0)})
    return td


def _chia(may):
    r = may.post(f'{URL}/chia', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'giao': GIAO})
    assert r.status_code == 200, r.json()
    return r.json()


def _bang_cua(td, ma_chia, ten, tmp_path):
    with zipfile.ZipFile(td['DOT'] / 'chia' / ma_chia / f'dot1__{ten}.zip') as z:
        z.extract('data/t/p/dot/dot1/ra_soat.xlsx', tmp_path / ten)
    return tmp_path / ten / 'data/t/p/dot/dot1/ra_soat.xlsx'


def _nap(may, *tep):
    r = may.post(f'{URL}/nap', params={'phien': 'dot1', 'bang': 'ra_soat.xlsx'},
                 files=[('tep', (ten, p.read_bytes(), 'application/octet-stream')) for ten, p in tep])
    return r


def _doc(td):
    return {r['_id']: r for r in review.read_review(td['RA_SOAT'])}


# ------------------------------------------------------------------------------------------------ chia
def test_tong_quan_va_chia(phien, may, monkeypatch):
    d = may.get(URL, params={'phien': 'dot1'}).json()
    assert d['ho_so'] == [{'ma': 'HS1', 'so_dong': 2, 'chua': 2}, {'ma': 'HS2', 'so_dong': 1, 'chua': 1}, {'ma': 'HS3', 'so_dong': 2, 'chua': 2}]
    assert d['lan_chia'] == [] and d['bang'] == 'ra_soat.xlsx'
    kq = _chia(may)
    lc = kq['lan_chia']
    assert [(n['ten'], n['so_ho_so'], n['so_dong'], n['zip'], n['gop']) for n in lc['nguoi']] == [
        ('A', 2, 3, 'dot1__A.zip', ''), ('B', 1, 2, 'dot1__B.zip', '')]
    assert kq['cau'].startswith('Đã chia phiên dot1 thành 2 phần') and kq['canh_bao'] == []
    with zipfile.ZipFile(phien['DOT'] / 'chia' / lc['id'] / 'dot1__A.zip') as z:
        assert sorted(z.namelist()) == ['data/t/p/dot/dot1/ho_so/HS1/HS1-GCN.pdf', 'data/t/p/dot/dot1/ho_so/HS2/HS2-GCN.pdf',
                                        'data/t/p/dot/dot1/ra_soat.xlsx', 'data/t/p/dot/dot1/tong_ket.json']
    assert [c['id'] for c in may.get(URL, params={'phien': 'dot1'}).json()['lan_chia']] == [lc['id']]
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    r = may.post(f'{URL}/mo-thu-muc', json={'phien': 'dot1', 'id': lc['id']})
    assert r.status_code == 200 and mo == [phien['DOT'] / 'chia' / lc['id']]
    assert may.post(f'{URL}/mo-thu-muc', json={'phien': 'dot1', 'id': '../..'}).status_code == 422 and len(mo) == 1


def test_chia_giao_sai_va_thieu_ho_so(phien, may):
    r = may.post(f'{URL}/chia', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'giao': [{'ten': 'A', 'ma': ['HS1']}, {'ten': 'B', 'ma': ['HS1']}]})
    assert r.status_code == 422 and 'mỗi hồ sơ chỉ giao một người' in r.json()['loi'] and r.json()['truong'] == 'giao'
    assert may.post(f'{URL}/chia', json={'phien': 'khong_co', 'bang': '', 'giao': GIAO}).status_code == 422
    shutil.rmtree(phien['HO_SO'] / 'HS3')
    assert 'Không thấy thư mục hồ sơ của HS3' in _chia(may)['canh_bao'][0]


def test_chi_che_do_may(kg, may):
    r = may.post(f'{URL}/chia', json={'phien': 'dot1', 'bang': 'ra_soat.xlsx', 'giao': GIAO})
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may'
    assert may.get(URL, params={'phien': 'dot1'}).json()['ma'] == 'chi_che_do_may'


# ------------------------------------------------------------------------------------------------ gộp
def test_gop_dau_cuoi(phien, may, tmp_path):
    ma_chia = _chia(may)['lan_chia']['id']
    pa, pb = _bang_cua(phien, ma_chia, 'A', tmp_path), _bang_cua(phien, ma_chia, 'B', tmp_path)
    review.update_review(pa, {'HS1#1': {'H': 'theo A', 'AA': 12.5, '_trang_thai': review.STATUS_DA}},
                         new_rows=[{'_ma_ho_so': 'HS2', 'H': 'tay của A'}])
    review.update_review(pb, {'HS3#1': {'D': date(2021, 3, 4)}})
    review.xoa_dong_review(pb, 'HS3#2')
    review.update_review(phien['RA_SOAT'], {'HS1#1': {'H': 'theo máy chính'}})        # máy chính sửa sau khi chia → xung đột ô H

    r = _nap(may, ('ra_soat.xlsx', pa), ('ra_soat (1).xlsx', pb), ('ghi_chu.txt', pa))
    assert r.status_code == 200, r.json()
    n = r.json()
    assert [(b['ten_tep'], b['nguoi'], b['so_dong'], b['can_goc'], b['da_gop']) for b in n['ban']] == [
        ('ra_soat.xlsx', 'A', 4, False, ''), ('ra_soat (1).xlsx', 'B', 1, False, '')]
    assert n['ung_vien'] == [] and n['bo_qua'][0]['ten'] == 'ghi_chu.txt'

    assert may.post(f'{URL}/ghi', json={'token': n['token']}).json()['loi'].startswith('Chưa so sánh')
    r = may.post(f'{URL}/so-sanh', json={'token': n['token']})
    assert r.status_code == 200, r.json()
    ss = r.json()
    assert ss['nguon'] == [{'ma': 'b0', 'nhan': 'A'}, {'ma': 'b1', 'nhan': 'B'}]
    assert ss['thong_ke'] == {'tu_gop': 3, 'xung_dot': 1, 'them': 1, 'xoa': 1}
    xd = next(o for o in ss['o'] if o['loai'] == 'xung_dot')
    assert xd == {'khoa': 'o|HS1#1|H', 'id': 'HS1#1', 'ma': 'HS1', 'cot': 'H · Họ và tên', 'goc': 'A', 'chinh': 'theo máy chính',
                  'ban': {'b0': 'theo A'}, 'loai': 'xung_dot', 'chon': None}
    assert {(o['id'], o['cot'], o['ban'].get('b0') or o['ban'].get('b1')) for o in ss['o'] if o['loai'] == 'tu_gop'} == {
        ('HS1#1', 'Trạng thái rà soát', 'Đã kiểm'), ('HS1#1', 'AA · Diện tích 1', '12.5'), ('HS3#1', 'D · Ngày cấp GCN', '04/03/2021')}
    assert ss['them'][0]['nguoi'] == 'A' and ss['them'][0]['ma'] == 'HS2' and ['H · Họ và tên', 'tay của A'] in ss['them'][0]['o']
    assert ss['xoa'] == [{'khoa': 'xoa|HS3#2', 'id': 'HS3#2', 'ma': 'HS3', 'ten': 'C2', 'nguoi': ['B'], 'chinh_da_sua': False, 'ly_do': '',
                          'chon': 'xoa'}]

    r = may.post(f'{URL}/ghi', json={'token': n['token']})
    assert r.status_code == 422 and r.json()['thieu'] == ['o|HS1#1|H'] and _doc(phien)['HS1#1']['H'] == 'theo máy chính'
    r = may.post(f'{URL}/ghi', json={'token': n['token'], 'chon': {'o|HS1#1|H': 'b0'}})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['thong_bao'] == 'Đã gộp vào ra_soat.xlsx: sửa 4 ô của 2 dòng, thêm 1 dòng, xóa 1 dòng.'
    assert d['ket_qua'] == {'o': 4, 'dong': 2, 'them': 1, 'xoa': 1, 'co_trang_thai': True}
    b = _doc(phien)
    assert (b['HS1#1']['H'], b['HS1#1']['AA'], b['HS1#1']['_trang_thai']) == ('theo A', 12.5, 'Đã kiểm')
    assert b['HS3#1']['D'] == date(2021, 3, 4) and 'HS3#2' not in b and b['HS2#tay1']['H'] == 'tay của A'
    # trang Rà soát thấy bảng mới ngay (ảnh chụp cũ đã bỏ)
    hien = {x['_id']: x for x in may.get('/api/ra-soat/bang', params={'phien': 'dot1'}).json()['dong']}
    assert hien['HS1#1']['H'] == 'theo A' and 'HS2#tay1' in hien
    # đánh dấu đã gộp, nhật ký, token dùng một lần
    lc = may.get(URL, params={'phien': 'dot1'}).json()['lan_chia'][0]
    assert all(x['gop'] for x in lc['nguoi'])
    nk = json.loads(next((phien['LOG'] / 'gop_ra_soat').glob('*.json')).read_text(encoding='utf-8'))
    assert nk['ket_qua']['o'] == 4 and {'id': 'HS1#1', 'cot': 'H · Họ và tên', 'goc': 'A', 'chinh': 'theo máy chính', 'ban': {'b0': 'theo A'},
                                        'loai': 'xung_dot', 'chon': 'b0'} in nk['o']
    assert may.post(f'{URL}/ghi', json={'token': n['token'], 'chon': {'o|HS1#1|H': 'b0'}}).status_code == 409
    # nạp lại bảng đã gộp: báo đã gộp, không còn gì để ghi
    n2 = _nap(may, ('ra_soat.xlsx', pa)).json()
    assert n2['ban'][0]['da_gop']
    ss2 = may.post(f'{URL}/so-sanh', json={'token': n2['token']}).json()
    assert ss2['thong_ke'] == {'tu_gop': 0, 'xung_dot': 0, 'them': 0, 'xoa': 0} and 'đã có trong bảng chính' in ss2['canh_bao'][0]
    assert may.post(f'{URL}/ghi', json={'token': n2['token']}).json()['thong_bao'] == 'Không có gì phải ghi — bảng chính đã đủ.'


def test_bang_chinh_doi_sau_khi_so(phien, may, tmp_path):
    ma_chia = _chia(may)['lan_chia']['id']
    pa = _bang_cua(phien, ma_chia, 'A', tmp_path)
    review.update_review(pa, {'HS1#1': {'H': 'theo A'}})
    n = _nap(may, ('a.xlsx', pa)).json()
    assert may.post(f'{URL}/so-sanh', json={'token': n['token']}).json()['thong_ke']['tu_gop'] == 1
    review.update_review(phien['RA_SOAT'], {'HS2#1': {'H': 'sửa xen giữa'}})
    r = may.post(f'{URL}/ghi', json={'token': n['token']})
    assert r.status_code == 409 and r.json()['loi'].startswith('Bảng chính đã đổi sau khi so sánh') and _doc(phien)['HS1#1']['H'] == 'A'
    assert may.post(f'{URL}/so-sanh', json={'token': n['token']}).status_code == 200            # so lại trên cùng lần nạp
    assert may.post(f'{URL}/ghi', json={'token': n['token']}).status_code == 200
    assert (_doc(phien)['HS1#1']['H'], _doc(phien)['HS2#1']['H']) == ('theo A', 'sửa xen giữa')


def test_bang_chep_ca_phien_phai_chon_goc(phien, may, tmp_path):
    """Bảng không có tab _CHIA: chọn bản gốc trong các bản sao lưu của phiên."""
    review.update_review(phien['RA_SOAT'], {'HS2#1': {'K': 'Nam'}}, backup_dir=phien['RA_SOAT_BACKUP'])     # tạo một bản sao lưu = bản gốc
    goc = next(phien['RA_SOAT_BACKUP'].glob('*.xlsx'))
    pa = tmp_path / 'cu.xlsx'
    shutil.copy2(goc, pa)
    review.update_review(pa, {'HS3#1': {'H': 'theo bản cũ'}})
    n = _nap(may, ('cu.xlsx', pa)).json()
    assert n['ban'][0]['can_goc'] and n['ban'][0]['nguoi'] == ''
    assert [u['khoa'] for u in n['ung_vien']] == ['chinh', f'sao_luu:{goc.name}']
    r = may.post(f'{URL}/so-sanh', json={'token': n['token']})
    assert r.status_code == 422 and r.json()['loi'].startswith('Chưa chọn bản gốc cho bảng cu.xlsx')
    assert may.post(f'{URL}/so-sanh', json={'token': n['token'], 'goc': {'0': 'sao_luu:../ra_soat.xlsx'}}).status_code == 422
    # so thẳng với bảng chính (giao diện chọn sẵn): mọi ô khác coi là bảng kia sửa — kể cả ô máy chính sửa sau lúc chép (HS2#1 · K)
    ss = may.post(f'{URL}/so-sanh', json={'token': n['token'], 'goc': {'0': 'chinh'}}).json()
    assert [(o['id'], o['cot'][0], o['chinh'], o['ban']['b0'], o['loai']) for o in ss['o']] == [
        ('HS2#1', 'K', 'Nam', '', 'tu_gop'), ('HS3#1', 'H', 'C', 'theo bản cũ', 'tu_gop')]
    assert ss['so_thang'] is True
    # chọn bản sao lưu lúc chép làm bản gốc: so ba chiều, phần máy chính sửa sau không bị coi là bảng kia sửa ngược lại
    ss = may.post(f'{URL}/so-sanh', json={'token': n['token'], 'goc': {'0': f'sao_luu:{goc.name}'}}).json()
    assert ss['nguon'] == [{'ma': 'b0', 'nhan': 'cu.xlsx'}] and [(o['id'], o['loai']) for o in ss['o']] == [('HS3#1', 'tu_gop')]
    assert ss['so_thang'] is False
    assert may.post(f'{URL}/ghi', json={'token': n['token']}).status_code == 200
    b = _doc(phien)
    assert b['HS3#1']['H'] == 'theo bản cũ' and b['HS2#1']['K'] == 'Nam'              # phần máy chính sửa sau bản gốc còn nguyên


def test_nap_file_khong_dung(phien, may, dia_ban_tam, tmp_path):
    hong = tmp_path / 'hong.xlsx'
    hong.write_bytes(b'khong phai xlsx')
    r = _nap(may, ('hong.xlsx', hong))
    assert r.status_code == 422 and 'hong.xlsx — không đọc được' in r.json()['loi']
    # bảng chia từ phiên khác
    td2 = dia_ban_tam.thu_muc_dot('dot2')
    td2['HO_SO'].mkdir(parents=True)
    shutil.copy2(phien['RA_SOAT'], td2['RA_SOAT'])
    kq = cg.chia_phien(td2, td2['RA_SOAT'], 'dot2', [('A', ['HS1'])], 'data/t/p/dot/dot2')
    with zipfile.ZipFile(kq['thu_muc'] / 'dot2__A.zip') as z:
        z.extract('data/t/p/dot/dot2/ra_soat.xlsx', tmp_path)
    r = _nap(may, ('khac.xlsx', tmp_path / 'data/t/p/dot/dot2/ra_soat.xlsx'))
    assert r.status_code == 422 and 'chia từ phiên dot2, không phải phiên dot1' in r.json()['loi']
    assert may.post(f'{URL}/so-sanh', json={'token': 'khong_co'}).status_code == 409
