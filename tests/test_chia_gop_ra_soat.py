"""Chia phiên Rà soát OCR + gộp bảng trả về (so ba chiều) — ui/core/chia_gop_ra_soat.py. Dữ liệu giả (tên A, B; mã HS1…)."""

import json
import shutil
import zipfile
from datetime import date, datetime

import openpyxl
import pytest

from conftest import pdf_gia
from core import chia_gop_ra_soat as cg
from ocr import review


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '1 / 1', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 1', D=date(2020, 1, 1), H='A', I='012345678901', J=date(1970, 1, 1), AA=10.0),
            _row('HS1#2', 'HS1', C='AB 1', H='A2', J='1965'),
            _row('HS2#1', 'HS2', C='AB 2', H='B'),
            _row('HS3#1', 'HS3', C='AB 3', H='C'),
            _row('HS3#2', 'HS3', C='AB 3', H='C2')]


@pytest.fixture
def phien(dia_ban_tam):
    td = dia_ban_tam.thu_muc_dot('dot1')
    for ma in ('HS1', 'HS2', 'HS3'):
        pdf_gia(td['HO_SO'] / ma / f'{ma}-GCN.pdf')
        (td['HO_SO'] / ma / f'{ma}.json').write_text('{}', encoding='utf-8')
    td['MANIFEST'].write_text('{}', encoding='utf-8')
    review.write_review(td['RA_SOAT'], _dong(), [], {'HS1': (1, 0), 'HS2': (1, 0), 'HS3': (1, 0)})
    return td


def _chia(td, giao=(('A', ['HS1', 'HS2']), ('B', ['HS3']))):
    return cg.split_session(td, td['RA_SOAT'], 'dot1', list(giao), 'data/t/p/dot/dot1', moment=datetime(2026, 11, 13, 9, 0, 0))


def _bang_cua(td, kq, ten, tmp_path):
    """Giải bảng rà soát của một người từ ZIP ra tmp_path (như đồng nghiệp giải nén) → Path."""
    ng = next(n for n in kq['nguoi'] if n['ten'] == ten)
    with zipfile.ZipFile(kq['thu_muc'] / ng['zip']) as z:
        z.extract('data/t/p/dot/dot1/ra_soat.xlsx', tmp_path / ten)
    return tmp_path / ten / 'data/t/p/dot/dot1/ra_soat.xlsx'


def _ban(td, kq, ten, p):
    """Mục `ban` của so_sanh cho bảng trả về `p` của người `ten`."""
    dau = cg.read_split_header(p)
    return {'nhan': ten, 'rows': review.read_review(p, full=True), 'goc': review.read_review(kq['thu_muc'] / cg.BASE_FILE, full=True),
            'ma': set(dau['ma'])}


def _chinh(td):
    return review.read_review(td['RA_SOAT'], full=True)


def _theo_id(td):
    return {r['_id']: r for r in review.read_review(td['RA_SOAT'])}


# ------------------------------------------------------------------------------------------------ chia
def test_chia_tao_zip_bang_loc_va_ban_goc(phien, tmp_path):
    kq = _chia(phien)
    d = phien['DOT'] / 'chia' / '20261113_090000'
    assert kq['thu_muc'] == d and (d / 'goc.xlsx').is_file()
    luu = json.loads((d / 'chia.json').read_text(encoding='utf-8'))
    assert [(n['ten'], n['ma'], n['so_dong'], n['zip'], n['gop']) for n in luu['nguoi']] == [
        ('A', ['HS1', 'HS2'], 3, 'dot1__A.zip', None), ('B', ['HS3'], 2, 'dot1__B.zip', None)]
    with zipfile.ZipFile(d / 'dot1__B.zip') as z:
        ten = sorted(z.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())
    assert ten == ['data/t/p/dot/dot1/ho_so/HS3/HS3-GCN.pdf', 'data/t/p/dot/dot1/ho_so/HS3/HS3.json',
                   'data/t/p/dot/dot1/manifest.json', 'data/t/p/dot/dot1/ra_soat.xlsx']
    p = _bang_cua(phien, kq, 'B', tmp_path)
    assert [r['_id'] for r in review.read_review(p)] == ['HS3#1', 'HS3#2']
    wb = openpyxl.load_workbook(p)
    assert wb[cg.SPLIT_TAB].sheet_state == 'hidden' and review.DOSSIER_TAB in wb.sheetnames
    dau = cg.read_split_header(p)
    assert (dau['id'], dau['nguoi'], dau['phien'], dau['ma']) == ('20261113_090000', 'B', 'dot1', ['HS3'])
    assert cg.read_split_header(phien['RA_SOAT']) is None                    # bảng chính không mang tab _CHIA
    assert not list(d.glob('*.tmp'))
    assert [c['id'] for c in cg.list_splits(phien)] == ['20261113_090000']


def test_chia_hai_lan_cung_giay_khong_de(phien):
    assert _chia(phien)['id'] == '20261113_090000' and _chia(phien)['id'] == '20261113_090000_2'


def test_bang_loc_van_sua_duoc_va_giu_tab_chia(phien, tmp_path):
    p = _bang_cua(phien, _chia(phien), 'A', tmp_path)
    review.update_review(p, {'HS1#1': {'H': 'A sửa', '_trang_thai': review.STATUS_DONE}}, new_rows=[{'_ma_ho_so': 'HS2', 'H': 'thêm'}])
    assert cg.read_split_header(p)['nguoi'] == 'A'
    assert [r['_id'] for r in review.read_review(p)] == ['HS1#1', 'HS1#2', 'HS2#1', 'HS2#tay1']


@pytest.mark.parametrize('giao, cau', [
    ([('', ['HS1'])], 'Tên người nhận còn trống'),
    ([('A', ['HS1']), ('a', ['HS2'])], 'bị trùng'),
    ([('A', [])], 'chưa được giao hồ sơ nào'),
    ([('A', ['HS9'])], 'không có trong bảng rà soát'),
    ([('A', ['HS1']), ('B', ['HS1'])], 'mỗi hồ sơ chỉ giao một người'),
    ([], 'Chưa giao hồ sơ cho ai'),
])
def test_chia_giao_sai(phien, giao, cau):
    with pytest.raises(ValueError, match=cau):
        cg.split_session(phien, phien['RA_SOAT'], 'dot1', giao, 'data/t/p/dot/dot1')
    assert not (phien['DOT'] / 'chia').exists()


def test_chia_thieu_thu_muc_ho_so_van_chia(phien):
    shutil.rmtree(phien['HO_SO'] / 'HS2')
    kq = _chia(phien)
    assert kq['nguoi'][0]['thieu_ho_so'] == ['HS2'] and kq['nguoi'][1]['thieu_ho_so'] == []


# ------------------------------------------------------------------------------------------------ so ba chiều
def test_mot_ben_sua_tu_gop_ca_hai_nguoi(phien, tmp_path):
    kq = _chia(phien)
    pa, pb = _bang_cua(phien, kq, 'A', tmp_path), _bang_cua(phien, kq, 'B', tmp_path)
    review.update_review(pa, {'HS1#1': {'H': 'A đúng', 'AA': 12.5, '_trang_thai': review.STATUS_DONE, '_ghi_chu': 'đã xem'}})
    review.update_review(pb, {'HS3#2': {'J': date(1980, 2, 3), '_trang_thai': review.STATUS_REJECTED}})
    chinh = _chinh(phien)
    ss = cg.compare_tables(chinh, [_ban(phien, kq, 'A', pa), _ban(phien, kq, 'B', pb)])
    assert [(o['id'], o['cot'], o['loai'], o['chon']) for o in ss['o']] == [
        ('HS1#1', '_trang_thai', 'tu_gop', 'b0'), ('HS1#1', '_ghi_chu', 'tu_gop', 'b0'), ('HS1#1', 'H', 'tu_gop', 'b0'),
        ('HS1#1', 'AA', 'tu_gop', 'b0'), ('HS3#2', '_trang_thai', 'tu_gop', 'b1'), ('HS3#2', 'J', 'tu_gop', 'b1')]
    assert ss['them'] == [] and ss['xoa'] == [] and ss['canh_bao'] == [] and cg.unresolved_choices(ss, {}) == []
    kq_ghi = cg.apply_merge(phien['RA_SOAT'], ss, {}, chinh, backup_dir=phien['RA_SOAT_BACKUP'], mtime=phien['RA_SOAT'].stat().st_mtime)
    assert kq_ghi == {'o': 6, 'dong': 2, 'them': 0, 'xoa': 0, 'co_trang_thai': True, 'canh_bao': []}
    r = _theo_id(phien)
    assert (r['HS1#1']['H'], r['HS1#1']['AA'], r['HS1#1']['_trang_thai'], r['HS1#1']['_ghi_chu_kiem']) == ('A đúng', 12.5, 'Đã kiểm', 'đã xem')
    assert (r['HS3#2']['J'], r['HS3#2']['_trang_thai']) == (date(1980, 2, 3), 'Loại bỏ')
    assert r['HS1#2']['H'] == 'A2' and r['HS2#1']['_trang_thai'] == 'Chưa kiểm'
    assert len(list(phien['RA_SOAT_BACKUP'].glob('*.xlsx'))) == 1          # một lần ghi, một bản sao lưu
    # gộp lại lần hai: bảng chính đã mang đúng giá trị → không còn gì
    ss2 = cg.compare_tables(_chinh(phien), [_ban(phien, kq, 'A', pa), _ban(phien, kq, 'B', pb)])
    assert ss2['o'] == [] and ss2['them'] == [] and ss2['xoa'] == []


def test_may_chinh_sua_sau_khi_chia(phien, tmp_path):
    kq = _chia(phien)
    pa = _bang_cua(phien, kq, 'A', tmp_path)
    review.update_review(pa, {'HS1#1': {'H': 'theo A', 'C': 'AB 9'}, 'HS1#2': {'H': 'giống nhau'}, 'HS2#1': {'H': 'B của A'}})
    # máy chính: HS1#1.H khác (xung đột), HS1#2.H cùng giá trị (không còn gì), HS2#1 cột khác (không đụng nhau)
    review.update_review(phien['RA_SOAT'], {'HS1#1': {'H': 'theo máy chính'}, 'HS1#2': {'H': 'giống nhau'}, 'HS2#1': {'K': 'Nam'}})
    chinh = _chinh(phien)
    ss = cg.compare_tables(chinh, [_ban(phien, kq, 'A', pa)])
    tom = {(o['id'], o['cot']): (o['loai'], o['goc'], o['chinh'], o['ban']) for o in ss['o']}
    assert tom == {('HS1#1', 'C'): ('tu_gop', 'AB 1', 'AB 1', {'b0': 'AB 9'}),
                   ('HS1#1', 'H'): ('xung_dot', 'A', 'theo máy chính', {'b0': 'theo A'}),
                   ('HS2#1', 'H'): ('tu_gop', 'B', 'B', {'b0': 'B của A'})}
    assert cg.unresolved_choices(ss, {}) == ['o|HS1#1|H']
    with pytest.raises(ValueError, match='Còn 1 chỗ xung đột chưa chọn'):
        cg.apply_merge(phien['RA_SOAT'], ss, {}, chinh)
    with pytest.raises(ValueError, match='Lựa chọn không hợp lệ'):
        cg.apply_merge(phien['RA_SOAT'], ss, {'o|HS1#1|H': 'b7'}, chinh)
    assert cg.apply_merge(phien['RA_SOAT'], ss, {'o|HS1#1|H': 'chinh'}, chinh)['o'] == 2
    r = _theo_id(phien)
    assert (r['HS1#1']['H'], r['HS1#1']['C'], r['HS2#1']['H'], r['HS2#1']['K']) == ('theo máy chính', 'AB 9', 'B của A', 'Nam')


@pytest.mark.parametrize('chon, mong', [('b0', 'theo A'), ('goc', 'A'), ('chinh', 'theo máy chính')])
def test_chon_ben_khi_xung_dot(phien, tmp_path, chon, mong):
    kq = _chia(phien)
    pa = _bang_cua(phien, kq, 'A', tmp_path)
    review.update_review(pa, {'HS1#1': {'H': 'theo A'}})
    review.update_review(phien['RA_SOAT'], {'HS1#1': {'H': 'theo máy chính'}})
    chinh = _chinh(phien)
    cg.apply_merge(phien['RA_SOAT'], cg.compare_tables(chinh, [_ban(phien, kq, 'A', pa)]), {'o|HS1#1|H': chon}, chinh)
    assert _theo_id(phien)['HS1#1']['H'] == mong


def test_hai_ban_chep_ca_phien_cach_cu(phien, tmp_path):
    """Cách cũ: hai người cùng nhận nguyên bảng (không tab _CHIA), bản gốc = bản sao lúc chép."""
    goc = tmp_path / 'goc.xlsx'
    shutil.copy2(phien['RA_SOAT'], goc)
    pa, pb = tmp_path / 'a.xlsx', tmp_path / 'b.xlsx'
    shutil.copy2(goc, pa)
    shutil.copy2(goc, pb)
    review.update_review(pa, {'HS1#1': {'H': 'một'}, 'HS2#1': {'H': 'cùng'}}, new_rows=[{'_ma_ho_so': 'HS1', 'H': 'tay của A'}])
    review.update_review(pb, {'HS1#1': {'H': 'hai'}, 'HS2#1': {'H': 'cùng'}}, new_rows=[{'_ma_ho_so': 'HS1', 'H': 'tay của B'}])
    assert cg.read_split_header(pa) is None
    g = review.read_review(goc, full=True)
    ban = [{'nhan': n, 'rows': review.read_review(p, full=True), 'goc': g, 'ma': None} for n, p in (('a.xlsx', pa), ('b.xlsx', pb))]
    chinh = _chinh(phien)
    ss = cg.compare_tables(chinh, ban)
    assert [(o['id'], o['cot'], o['loai'], o['ban']) for o in ss['o']] == [
        ('HS1#1', 'H', 'xung_dot', {'b0': 'một', 'b1': 'hai'}), ('HS2#1', 'H', 'tu_gop', {'b0': 'cùng', 'b1': 'cùng'})]
    assert [(t['khoa'], t['nguon'], t['id'], t['dong']['H']) for t in ss['them']] == [
        ('them|0', 'b0', 'HS1#tay1', 'tay của A'), ('them|1', 'b1', 'HS1#tay1', 'tay của B')]
    kq_ghi = cg.apply_merge(phien['RA_SOAT'], ss, {'o|HS1#1|H': 'b1'}, chinh)
    assert (kq_ghi['o'], kq_ghi['them']) == (2, 2)
    r = _theo_id(phien)
    assert r['HS1#1']['H'] == 'hai' and (r['HS1#tay1']['H'], r['HS1#tay2']['H']) == ('tay của A', 'tay của B')   # không trùng ID
    # nạp lại đúng hai bảng đó: dòng tay đã có → không thêm lần nữa; ô đã chọn theo B vẫn khác bản của A → hiện lại là xung đột
    ss2 = cg.compare_tables(_chinh(phien), ban)
    assert ss2['them'] == [] and sum('đã có trong bảng chính' in c for c in ss2['canh_bao']) == 2
    assert [(o['id'], o['loai'], o['chinh']) for o in ss2['o']] == [('HS1#1', 'xung_dot', 'hai')]


def test_so_thang_hai_bang(phien, tmp_path):
    """Đồng nghiệp sửa thẳng bản chép cả phiên, không có bản gốc: so thẳng với bảng chính (goc = dòng bảng chính, hai_chieu). Ô khác →
    tự gộp theo bảng kia; dòng chỉ thiếu ở bảng kia mặc định GIỮ (không biết bảng kia xóa hay bảng chính mới thêm)."""
    pa = tmp_path / 'a.xlsx'
    shutil.copy2(phien['RA_SOAT'], pa)
    review.update_review(pa, {'HS1#1': {'H': 'A sửa'}, 'HS3#1': {'_trang_thai': review.STATUS_DONE}})
    review.delete_review_row(pa, 'HS1#2')
    review.update_review(phien['RA_SOAT'], {}, new_rows=[{'_ma_ho_so': 'HS2', 'H': 'máy chính thêm sau'}])
    chinh = _chinh(phien)
    ban = [{'nhan': 'a.xlsx', 'rows': review.read_review(pa, full=True), 'goc': chinh, 'ma': None, 'hai_chieu': True}]
    ss = cg.compare_tables(chinh, ban)
    assert [(o['id'], o['cot'], o['loai'], o['chon']) for o in ss['o']] == [
        ('HS1#1', 'H', 'tu_gop', 'b0'), ('HS3#1', '_trang_thai', 'tu_gop', 'b0')]
    assert [(x['id'], x['hai_chieu'], x['chon']) for x in ss['xoa']] == [('HS1#2', True, 'giu'), ('HS2#tay1', True, 'giu')]
    assert ss['them'] == [] and cg.unresolved_choices(ss, {}) == []
    kq_ghi = cg.apply_merge(phien['RA_SOAT'], ss, {'xoa|HS1#2': 'xoa'}, chinh)
    assert (kq_ghi['o'], kq_ghi['xoa']) == (2, 1)
    r = _theo_id(phien)
    assert r['HS1#1']['H'] == 'A sửa' and 'HS1#2' not in r and r['HS2#tay1']['H'] == 'máy chính thêm sau'
    # cùng dòng thiếu ở một bảng có bản gốc và một bảng so thẳng: theo bảng có bản gốc (đề xuất xóa)
    g = _chinh(phien)
    thieu = [x for x in g if x['_id'] != 'HS3#2']
    ss = cg.compare_tables(g, [{'nhan': 'a', 'rows': thieu, 'goc': g, 'ma': None, 'hai_chieu': True}, {'nhan': 'b', 'rows': thieu, 'goc': g, 'ma': None}])
    assert [(x['id'], x['hai_chieu'], x['chon']) for x in ss['xoa']] == [('HS3#2', False, 'xoa')]


def test_so_thang_bang_chi_co_mot_phan_ho_so():
    """So thẳng một bảng chỉ có một phần hồ sơ của phiên (sửa trực tiếp, không chia): hồ sơ vắng hẳn là chưa làm — không đề xuất xóa
    dòng nào của nó (17/11: gộp file nửa phiên + Xóa hết đã xóa dòng của 206 hồ sơ); dòng thiếu trong hồ sơ bảng đó có vẫn đề xuất."""
    chinh = _dong()
    tra_ve = [r for r in chinh if r['_ma_ho_so'] == 'HS1' and r['_id'] != 'HS1#2']
    ss = cg.compare_tables(chinh, [{'nhan': 'a.xlsx', 'rows': tra_ve, 'goc': chinh, 'ma': None, 'hai_chieu': True}])
    assert [x['id'] for x in ss['xoa']] == ['HS1#2']
    assert any('không có 2 hồ sơ của bảng chính' in c and 'HS2, HS3' in c for c in ss['canh_bao'])
    # bảng có bản gốc (chia): hồ sơ vắng vẫn là bị xóa như cũ
    ss = cg.compare_tables(chinh, [{'nhan': 'b', 'rows': tra_ve, 'goc': chinh, 'ma': None}])
    assert [x['id'] for x in ss['xoa']] == ['HS1#2', 'HS2#1', 'HS3#1', 'HS3#2']


def test_bo_dong_them(phien, tmp_path):
    kq = _chia(phien)
    pb = _bang_cua(phien, kq, 'B', tmp_path)
    review.update_review(pb, {}, new_rows=[{'_ma_ho_so': 'HS3', 'H': 'thêm', 'D': date(2021, 5, 6), 'AA': 7.0}])
    chinh = _chinh(phien)
    ss = cg.compare_tables(chinh, [_ban(phien, kq, 'B', pb)])
    assert len(ss['them']) == 1
    assert cg.apply_merge(phien['RA_SOAT'], ss, {'them|0': False}, chinh)['them'] == 0 and 'HS3#tay1' not in _theo_id(phien)
    assert cg.apply_merge(phien['RA_SOAT'], ss, {}, chinh)['them'] == 1
    r = _theo_id(phien)['HS3#tay1']
    assert (r['H'], r['D'], r['AA'], r['_trang_thai']) == ('thêm', date(2021, 5, 6), 7.0, 'Đã kiểm')


def test_dong_bi_xoa_o_bang_tra_ve(phien, tmp_path):
    kq = _chia(phien)
    pa, pb = _bang_cua(phien, kq, 'A', tmp_path), _bang_cua(phien, kq, 'B', tmp_path)
    review.delete_review_row(pa, 'HS1#2')
    review.delete_review_row(pa, 'HS2#1')                              # dòng máy đọc cuối của HS2: bảng chính không cho xóa
    review.delete_review_row(pb, 'HS3#2')
    review.update_review(phien['RA_SOAT'], {'HS3#2': {'H': 'máy chính đã sửa'}})
    chinh = _chinh(phien)
    ss = cg.compare_tables(chinh, [_ban(phien, kq, 'A', pa), _ban(phien, kq, 'B', pb)])
    assert [(x['id'], x['nguon'], x['chinh_da_sua'], bool(x['ly_do']), x['chon']) for x in ss['xoa']] == [
        ('HS1#2', ['b0'], False, False, 'xoa'), ('HS2#1', ['b0'], False, True, 'giu'), ('HS3#2', ['b1'], True, False, None)]
    assert ss['o'] == [] and cg.unresolved_choices(ss, {}) == ['xoa|HS3#2']
    kq_ghi = cg.apply_merge(phien['RA_SOAT'], ss, {'xoa|HS3#2': 'giu', 'xoa|HS2#1': 'xoa'}, chinh, backup_dir=phien['RA_SOAT_BACKUP'])
    assert kq_ghi['xoa'] == 1 and kq_ghi['canh_bao'][0].startswith('Không xóa dòng HS2#1: ')
    assert list(_theo_id(phien)) == ['HS1#1', 'HS2#1', 'HS3#1', 'HS3#2']


def test_xoa_thang_sua_cung_dong(phien, tmp_path):
    """Hai bản cách cũ: một người sửa dòng, người kia xóa dòng đó; chọn xóa thì phần sửa của dòng không ghi."""
    g = _chinh(phien)
    a = [dict(r, H='sửa') if r['_id'] == 'HS1#2' else r for r in g]
    b = [r for r in g if r['_id'] != 'HS1#2']
    ss = cg.compare_tables(g, [{'nhan': 'a', 'rows': a, 'goc': g, 'ma': None}, {'nhan': 'b', 'rows': b, 'goc': g, 'ma': None}])
    assert [o['khoa'] for o in ss['o']] == ['o|HS1#2|H'] and [x['khoa'] for x in ss['xoa']] == ['xoa|HS1#2']
    kq_ghi = cg.apply_merge(phien['RA_SOAT'], ss, {}, g)
    assert (kq_ghi['o'], kq_ghi['xoa']) == (0, 1) and 'HS1#2' not in _theo_id(phien)


def test_canh_bao_va_thu_tu_dong(phien):
    g = _chinh(phien)
    tra = [dict(r) for r in reversed(g)]                              # Excel đã sắp xếp lại: khớp theo ID, không theo vị trí
    tra[0]['H'] = 'C2 sửa'                                            # HS3#2 — ngoài phần giao
    tra[-1]['H'] = 'A sửa'                                            # HS1#1
    tra.append(dict(g[0], H='lặp'))                                   # ID lặp
    tra.append(dict(g[0], _id='HS1#9'))                               # ID lạ
    tra.append(dict(g[0], _id='', _ma_ho_so=''))                      # dòng tay không mã
    chinh = [r for r in g if r['_id'] != 'HS1#2']                      # bảng chính đã mất HS1#2
    tra[3]['H'] = 'sửa dòng đã mất'                                   # HS1#2
    ss = cg.compare_tables(chinh, [{'nhan': 'A', 'rows': tra, 'goc': g, 'ma': {'HS1', 'HS2'}}])
    assert [(o['id'], o['ban']) for o in ss['o']] == [('HS1#1', {'b0': 'A sửa'})]
    assert ss['them'] == [] and ss['xoa'] == []
    cb = ' | '.join(ss['canh_bao'])
    for cau in ('hồ sơ không giao cho người này (HS3)', 'không còn trong bảng chính (HS1#2)', 'ID không có ở bản gốc (HS1#9)',
                'ID dòng bị lặp (HS1#1)', 'dòng thêm tay không có Mã hồ sơ'):
        assert cau in cb


def test_gia_tri_va_chu_hien():
    assert cg.cells_equal(None, '') and cg.cells_equal(10, 10.0) and cg.cells_equal(1.0, 1.0 + 1e-12) and not cg.cells_equal('1', 1)
    assert not cg.cells_equal(date(2020, 1, 1), '2020')
    assert [cg.display_text(v) for v in (None, '', date(2020, 1, 2), 10.0, 12.5, 'x')] == ['', '', '02/01/2020', '10', '12.5', 'x']
    assert cg.COLUMN_LABELS['C'] == 'C · Số phát hành GCN' and cg.COLUMN_LABELS['_ghi_chu'] == 'Ghi chú người kiểm'


# ------------------------------------------------------------------------------------------------ bản gốc, nhật ký
def test_ung_vien_goc_va_duong_goc(phien, tmp_path):
    chinh = {'khoa': 'chinh', 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}
    assert cg.base_candidates(phien) == [chinh]                         # chưa chia, chưa có bản sao lưu: vẫn so thẳng được
    kq = _chia(phien)
    review.update_review(phien['RA_SOAT'], {'HS1#1': {'H': 'x'}}, backup_dir=phien['RA_SOAT_BACKUP'])
    uv = cg.base_candidates(phien)
    assert uv[0] == chinh and uv[1] == {'khoa': 'chia:20261113_090000', 'nhan': 'Bảng lúc chia 13/11/2026 09:00'}
    assert uv[2]['khoa'].startswith('sao_luu:dot1_ra_soat_') and uv[2]['nhan'].startswith('Bản sao lưu ')
    assert cg.base_path(phien, uv[1]['khoa']) == kq['thu_muc'] / 'goc.xlsx'
    assert cg.base_path(phien, uv[2]['khoa']).parent == phien['RA_SOAT_BACKUP']
    assert cg.base_path(phien, 'sao_luu:../../ra_soat.xlsx') is None and cg.base_path(phien, 'chia:khong_co') is None
    assert cg.base_path(phien, 'chinh') is None                      # không phải file: nơi gọi dùng dòng bảng chính


def test_danh_dau_da_gop_va_nhat_ky(phien):
    kq = _chia(phien)
    cg.mark_merged(phien, {(kq['id'], 'B'), ('khong_co', 'A')}, moment=datetime(2026, 11, 14, 8, 30))
    ng = {n['ten']: n['gop'] for n in cg.list_splits(phien)[0]['nguoi']}
    assert ng == {'A': None, 'B': '2026-11-14T08:30:00'}
    f = cg.write_merge_log(phien, {'o': [{'id': 'HS1#1', 'moi': date(2020, 1, 2)}]}, moment=datetime(2026, 11, 14, 8, 30))
    assert f.parent == phien['LOG'] / 'gop_ra_soat'
    d = json.loads(f.read_text(encoding='utf-8'))
    assert d['luc'] == '2026-11-14T08:30:00' and d['o'][0]['moi'] == '02/01/2020'
