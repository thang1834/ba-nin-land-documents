"""Thư mục "Bá Nin — Dữ liệu" trên Drive (trung_tam/muc_luc_drive.py): lối tắt tên thật trỏ vào tệp kho, xếp theo luồng công việc. Drive
thay bằng bản giả trong bộ nhớ, hiểu đúng các câu hỏi mà mã gửi (tên, loại, thuộc tính, thư mục cha, thùng rác theo thư mục cha)."""

import hashlib
import re
from datetime import date

import pytest

from trung_tam import bao_cao_drive as BCD
from trung_tam import kho_tep as KT
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML
from trung_tam import phan_loai_sheet as PLS
from trung_tam import so_theo_doi_sheet as STS


class Cat(BaseException):
    """Tiến trình bị giết giữa chừng (không phải Exception: mã không bắt được)."""


class GiaDrive:
    def __init__(self):
        self.tep = {}
        self.so_ghi = 0
        self.cat_sau = None           # số lệnh ghi còn được làm rồi bị giết

    def _ghi(self):
        if self.cat_sau is not None:
            if self.cat_sau == 0:
                raise Cat()
            self.cat_sau -= 1
        self.so_ghi += 1

    def _bo(self, i):
        """Trong thùng rác, hay nằm trong thư mục ở thùng rác."""
        while i in self.tep:
            if self.tep[i].get('trashed'):
                return True
            i = (self.tep[i].get('parents') or [None])[0]
        return False

    def files_list(self, q, fields=None, order_by=None, page_size=1000):
        ten, loai, cha = (re.search(m, q) for m in (r"name = '([^']*)'", r"mimeType = '([^']*)'", r"'([^']+)' in parents"))
        tt = re.search(r"properties has \{ key='([^']+)' and value='([^']*)' \}", q)
        out = []
        for i, f in self.tep.items():
            if (self._bo(i) or (ten and f['name'] != ten.group(1)) or (loai and f.get('mimeType') != loai.group(1))
                    or (cha and cha.group(1) not in f.get('parents', ()))
                    or (tt and (f.get('properties') or {}).get(tt.group(1)) != tt.group(2))):
                continue
            out.append({'id': i, **{k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
                                    for k, v in f.items() if k != 'trashed'}})
        return out

    def tao(self, meta, fields=None):
        self._ghi()
        i = f'id{len(self.tep) + 1}'
        self.tep[i] = {'parents': ['my_drive'], **meta}
        return {'id': i}

    def sua(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=None):
        self._ghi()
        f = self.tep[file_id]
        f['properties'] = {**f.get('properties', {}), **(metadata or {}).get('properties', {})}
        f.update({k: v for k, v in (metadata or {}).items() if k != 'properties'})
        f['parents'] = [p for p in f['parents'] if p not in (remove_parents or '').split(',')] + ([add_parents] if add_parents else [])
        assert len(f['parents']) == 1 and not self._vong(file_id), 'mỗi mục đúng một thư mục cha, không lồng vòng'
        return {'id': file_id}

    def _vong(self, i):
        cha, n = self.tep[i]['parents'][0], 0
        while cha in self.tep and n < 100:
            if cha == i:
                return True
            cha, n = self.tep[cha]['parents'][0], n + 1
        return n >= 100

    def vao_thung_rac(self, file_id):
        self._ghi()
        self.tep[file_id]['trashed'] = True

    # ---- xem trong test
    def con(self):
        return {i: f for i, f in self.tep.items() if not self._bo(i)}

    def duong(self, i):
        """Đường dẫn tên từ thư mục gốc tới mục i (không kể tên gốc)."""
        out = []
        while i in self.tep and (self.tep[i].get('properties') or {}).get(ML.THUOC_TINH) != 'goc':
            out.append(self.tep[i]['name'])
            i = self.tep[i]['parents'][0]
        return tuple(reversed(out))

    def loi_tat(self):
        ds = sorted((self.duong(i), f['shortcutDetails']['targetId']) for i, f in self.con().items() if f.get('mimeType') == ML.MIME_LOI_TAT)
        assert len(ds) == len(set(d for d, _ in ds)), 'mục trùng'
        return dict(ds)

    def thu_muc(self):
        return {self.duong(i) for i, f in self.con().items()
                if f.get('mimeType') == ML.MIME_THU_MUC and f['properties'].get(ML.THUOC_TINH) == '1'}

    def goc(self):
        return [(i, f['name']) for i, f in self.con().items() if (f.get('properties') or {}).get(ML.THUOC_TINH) == 'goc']

    def mot(self, *duong):
        """id của mục ở đường dẫn tên này."""
        (i,) = [i for i in self.con() if self.duong(i) == duong]
        return i


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _kho(tmp_path, cac_sha):
    kho = KT.KhoTep(tmp_path / 'kho')
    for sha in cac_sha:
        kho.ghi_dau(sha, f'drive_{sha[:6]}')
    return kho


def _dung_cu(dr, cay):
    """Cây như bản trước 22/11/2026 dựng: thuộc tính khoa = sha1 cả đường dẫn, không có khuc."""
    tm = {(): dr.tao({'name': ML.TEN_GOC_CU, 'mimeType': ML.MIME_THU_MUC, 'properties': {ML.THUOC_TINH: 'goc'}})['id']}

    def tt(d):
        return {ML.THUOC_TINH: '1', 'khoa': hashlib.sha1('/'.join(d).encode('utf-8')).hexdigest()}
    for d, sha in cay.items():
        for i in range(1, len(d)):
            if d[:i] not in tm:
                tm[d[:i]] = dr.tao({'name': d[i - 1], 'mimeType': ML.MIME_THU_MUC, 'parents': [tm[d[:i - 1]]], 'properties': tt(d[:i])})['id']
        dr.tao({'name': d[-1], 'mimeType': ML.MIME_LOI_TAT, 'parents': [tm[d[:-1]]], 'properties': tt(d),
                'shortcutDetails': {'targetId': f'drive_{sha[:6]}'}})
    return tm


X = 'Cẩm Lý'
CAY_CU, CAY_MOI = {}, {}
for _t, _p in (('An Đức', 'an_duc'), ('Vũ Xá', 'vu_xa')):
    for _m in ('CQ 1', 'CQ 2', 'CQ 3', 'CQ 4'):
        for _l in ('GCN', 'GT'):
            _f = f'{_m} - {_l}.pdf'
            CAY_CU[(X, 'Hồ sơ OCR', f'ocr_{_p}', _m, _f)] = CAY_MOI[(X, ML.XU_LY, ML.GCN, _t, _m, _f)] = _sha(_t + _f)
            CAY_CU[(X, 'Bản quét', _t, _m, _f)] = CAY_MOI[(X, ML.DAU_VAO, 'Scan GCN-GT', _t, _m, _f)] = _sha(_t + _f)
    for _m in ('X 1', 'X 2', 'X 3'):
        _f = f'{_m} - GCN.pdf'
        CAY_CU[(X, 'Hồ sơ OCR', f'ddk_{_p}', _m, _f)] = CAY_MOI[(X, ML.XU_LY, ML.DON, _t, _m, _f)] = _sha(_t + _f)
        CAY_CU[(X, 'Bản quét đơn', _t, _m, _f)] = CAY_MOI[(X, ML.DAU_VAO, 'Scan đơn ĐKĐĐ', _t, _m, _f)] = _sha(_t + _f)
        CAY_CU[(X, 'Đơn ĐKĐĐ', _t, _f)] = _sha(_t + _f)                                    # đã ở phiên ddk: bỏ lối tắt thứ ba
    CAY_CU[(X, 'Đơn ĐKĐĐ', _t, 'X 9 - GCN.pdf')] = CAY_MOI[(X, ML.XU_LY, ML.DON, _t, 'X 9', 'X 9 - GCN.pdf')] = _sha(_t + 'x9')
    CAY_CU[(X, 'Báo cáo', f'ocr_{_p}', 'BC.xlsx')] = CAY_MOI[(X, ML.BAO_CAO, 'Bước 5', _t, 'BC.xlsx')] = _sha(_t + 'bc')
CAY_CU[(X, 'Báo cáo', 'Cả xã', 'Gom.xlsx')] = CAY_MOI[(X, ML.BAO_CAO, 'Cả xã', 'Gom.xlsx')] = _sha('gom')
for _d, _m in ((('dau_vao', 'excel', 'TDP.xlsx'), (ML.DAU_VAO, 'Excel tổ dân phố', 'TDP.xlsx')),
               (('dau_vao', 'ban_do', 'bo_a', '1.dgn'), (ML.DAU_VAO, 'Bản đồ địa chính (.dgn)', 'bo_a', '1.dgn')),
               (('dot', 'p1', 'phan_loai', 'PHAN_LOAI_DAT.xlsx'), (ML.PHAN_LOAI, 'PHAN_LOAI_DAT.xlsx')),
               (('_luu_tru_may', 'cu', 'a.log'), (ML.LUU_TRU, '_luu_tru_may', 'cu', 'a.log')),
               (('ban_do', 'nhat_ky.xlsx'), (ML.LUU_TRU, 'ban_do', 'nhat_ky.xlsx'))):
    CAY_CU[(X, 'Tệp địa bàn', *_d)] = CAY_MOI[(X, *_m)] = _sha('/'.join(_d))
SHEET = {'xa': {7: X}, 'ten': {(PLS.khoa('p1'), 7): (f'Danh sách phân loại — {X}', {f'Danh sách phân loại — {X} — p1', f'Danh sách phân loại — {X}'})}}


def _sheet_cu(dr):
    """Ba Sheet cố định ở thư mục cũ như trước 22/11/2026 → (id thư mục cũ, [id Sheet])."""
    tm = dr.tao({'name': 'Bá Nin — báo cáo công việc', 'mimeType': ML.MIME_THU_MUC, 'properties': {BCD.KHOA_THU_MUC: '1'}})['id']
    return tm, [dr.tao({'name': ten, 'mimeType': ML.MIME_SHEET, 'parents': [tm], 'properties': {k: '7', BCD.KHOA_SHA: 'x'}, 'quyen': ['sep']})['id']
                for k, ten in ((BCD.KHOA_DIA_BAN, f'Báo cáo công việc — {X}'), (STS.KHOA_DIA_BAN, f'Sổ theo dõi theo thôn — {X}'),
                               (PLS.khoa('p1'), f'Danh sách phân loại — {X} — p1'))]


@pytest.fixture
def cu(tmp_path):
    """Drive mang cây cũ + Sheet ở thư mục cũ + một tệp kho ở thư mục hệ thống."""
    dr = GiaDrive()
    tm = _dung_cu(dr, CAY_CU)
    tm_bc, sheet = _sheet_cu(dr)
    ht = dr.tao({'name': 'Bá Nin — sao lưu máy chủ', 'mimeType': ML.MIME_THU_MUC, 'properties': {'banin_sao_luu': '1'}})['id']
    dr.tao({'name': 'kho_tep', 'mimeType': ML.MIME_THU_MUC, 'parents': [ht], 'properties': {'banin_sao_luu': '1'}})
    dr.tao({'name': _sha('gom'), 'parents': [ht], 'properties': {'loai': 'kho_tep'}})
    dr.so_ghi = 0
    return dr, _kho(tmp_path, set(CAY_CU.values())), tm, tm_bc, sheet, ht


def _chay(dr, kho, cay=CAY_MOI, sheet=SHEET, **kw):
    return ML.dong_bo_muc_luc(lambda: dr, kho, cay, sheet, so_luong=1, **kw)


def _dung_cay(dr, cay=CAY_MOI, bang=True):
    """Drive đúng cây: đủ lối tắt, không mục trùng, không thư mục thừa."""
    assert dr.loi_tat() == {d: f'drive_{s[:6]}' for d, s in cay.items()}
    can = {d[:i] for d in cay for i in range(1, len(d))} | ({(X, ML.BANG)} if bang else set())
    tm = [dr.duong(i) for i, f in dr.con().items() if f.get('mimeType') == ML.MIME_THU_MUC and f['properties'].get(ML.THUOC_TINH) == '1']
    assert sorted(tm) == sorted(can)


def test_chuyen_tu_cay_cu_dung_lai_muc_cu_sheet_giu_id(cu):
    dr, kho, tm, tm_bc, sheet, ht = cu
    kho_truoc = {i: dict(f) for i, f in dr.con().items() if 'banin_sao_luu' in f.get('properties', {}) or f['properties'].get('loai')}
    so_lt = sum(f.get('mimeType') == ML.MIME_LOI_TAT for f in dr.con().values())

    # chạy thử: không ghi gì, in đúng số của lượt thật
    truoc = {i: dict(f) for i, f in dr.tep.items()}
    thu = _chay(dr, kho, thu=True)
    assert dr.so_ghi == 0 and dr.tep == truoc and thu['thu'] and thu['loi'] == []

    kq = _chay(dr, kho)
    assert kq['loi'] == []
    _dung_cay(dr)
    assert {k: v for k, v in thu.items() if k != 'thu'} == {**kq, 'lenh_ghi': kq['lenh_ghi'] - 1, 'bo_vao_thung_rac': kq['bo_vao_thung_rac'] - 1}
    # (chạy thử không tính thư mục báo cáo cũ — chỉ biết nó trống sau khi đã dời Sheet)
    assert dr.goc() == [(tm[()], ML.TEN_GOC)]                                # thư mục gốc đổi tên tại chỗ
    # dời cả nhánh thay vì từng lối tắt: cả nhánh quét là một lệnh, mỗi phiên OCR một lệnh, không tạo lại lối tắt nào
    assert kq['loi_tat_moi'] == 0 and kq['loi_tat_doi'] <= 4 and kq['lenh_ghi'] == dr.so_ghi < so_lt * 0.6
    assert dr.mot(X, ML.DAU_VAO, 'Scan GCN-GT') == tm[(X, 'Bản quét')]
    assert dr.mot(X, ML.XU_LY, ML.GCN, 'An Đức') == tm[(X, 'Hồ sơ OCR', 'ocr_an_duc')]
    assert dr.mot(X, ML.XU_LY, ML.DON, 'Vũ Xá') == tm[(X, 'Hồ sơ OCR', 'ddk_vu_xa')]
    # Sheet: cùng ID, quyền và thuộc tính nguyên vẹn, vào Bảng theo dõi; tên danh sách phân loại bỏ mã phiên; thư mục cũ trống → bỏ
    assert [dr.tep[i]['name'] for i in sheet] == [f'Báo cáo công việc — {X}', f'Sổ theo dõi theo thôn — {X}', f'Danh sách phân loại — {X}']
    for i in sheet:
        assert dr.duong(i)[:-1] == (X, ML.BANG) and dr.tep[i]['quyen'] == ['sep'] and dr.tep[i]['properties'][BCD.KHOA_SHA] == 'x'
    assert dr.tep[tm_bc]['trashed'] and not any(dr._bo(i) for i in sheet)
    # kho tệp / thư mục hệ thống không bị chạm
    assert {i: dr.tep[i] for i in kho_truoc} == kho_truoc

    # chạy lại không đổi gì
    n = dr.so_ghi
    kq = _chay(dr, kho)
    assert dr.so_ghi == n and kq['lenh_ghi'] == 0 and kq['bo_vao_thung_rac'] == 0


def test_cat_giua_chung_chay_lai_ra_dung_cay(cu, tmp_path):
    import copy
    dr, kho, *_ = cu
    goc = copy.deepcopy(dr.tep)
    sheet = cu[4]
    for cat in range(0, 70, 3):
        dr.tep, dr.so_ghi, dr.cat_sau = copy.deepcopy(goc), 0, cat
        try:
            _chay(dr, kho)
        except Cat:
            pass
        dr.cat_sau = None
        # đứt ở đâu thì mọi tệp vẫn còn ít nhất một lối tắt (bỏ sau khi đã thêm / dời), Sheet còn nguyên
        assert {f['shortcutDetails']['targetId'] for f in dr.con().values() if f.get('mimeType') == ML.MIME_LOI_TAT} == {
            f'drive_{s[:6]}' for s in CAY_MOI.values()}
        assert not any(dr._bo(i) for i in sheet)
        assert _chay(dr, kho)['loi'] == []
        _dung_cay(dr)
        assert len(dr.goc()) == 1 and _chay(dr, kho)['lenh_ghi'] == 0


def test_drive_loi_mot_so_lenh_khong_bo_nham_luot_sau_lam_not(cu):
    dr, kho, _, _, sheet, _ = cu
    that, dem = dr.sua, [0]

    def sua(*a, **kw):
        dem[0] += 1
        if dem[0] % 2 == 0:
            raise ConnectionError('Drive không trả lời')
        return that(*a, **kw)
    dr.sua = sua
    kq = _chay(dr, kho)
    assert kq['loi']
    assert {f['shortcutDetails']['targetId'] for f in dr.con().values() if f.get('mimeType') == ML.MIME_LOI_TAT} == {
        f'drive_{s[:6]}' for s in CAY_MOI.values()}
    assert not any(dr._bo(i) for i in sheet)
    dr.sua = that
    assert _chay(dr, kho)['loi'] == []
    _dung_cay(dr)


@pytest.mark.parametrize('duong', [(), (X,), (X, 'Hồ sơ OCR', 'ocr_an_duc'), (X, 'Bản quét'), (X, 'Bản quét', 'An Đức', 'CQ 1'), (X, 'Tệp địa bàn')])
def test_nguoi_dung_da_doi_ten_thu_muc_cua_cay_cu(cu, duong):
    dr, kho, tm, *_ = cu
    dr.tep[tm[duong]]['name'] = 'Tên tôi đặt'
    _chay(dr, kho)
    assert len(dr.goc()) == 1
    if duong in ((), (X,)):                       # gốc, xã: nhận ra bằng thuộc tính, giữ tên người dùng đặt
        assert dr.tep[tm[duong]]['name'] == 'Tên tôi đặt' and not dr._bo(tm[duong])
        dr.tep[tm[duong]]['name'] = duong[0] if duong else ML.TEN_GOC
    _dung_cay(dr)
    assert _chay(dr, kho)['lenh_ghi'] == 0


def test_nguoi_dung_doi_ten_thu_muc_cua_cay_moi_khong_tao_cai_thu_hai(tmp_path):
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    _chay(dr, kho, sheet=None)
    _dung_cay(dr, bang=False)
    for duong in ((X, ML.XU_LY, ML.GCN, 'An Đức', 'CQ 1'), (X, ML.XU_LY, ML.GCN), (X, ML.XU_LY), (X,)):
        dr.tep[dr.mot(*duong)]['name'] = 'Đổi'
    dr.tep[dr.goc()[0][0]]['name'] = 'Đổi gốc'
    n = len(dr.tep)
    assert _chay(dr, kho, sheet=None)['lenh_ghi'] == 0
    # thêm một tệp vào thư mục đã đổi tên: vào đúng thư mục đó
    moi = {**CAY_MOI, (X, ML.XU_LY, ML.GCN, 'An Đức', 'CQ 1', 'thêm.pdf'): _sha('thêm')}
    kho.ghi_dau(_sha('thêm'), 'drive_them')
    kq = _chay(dr, kho, moi, sheet=None)
    assert kq['lenh_ghi'] == kq['loi_tat_moi'] == 1 and len(dr.tep) == n + 1
    assert dr.loi_tat()[('Đổi', 'Đổi', 'Đổi', 'An Đức', 'Đổi', 'thêm.pdf')] == 'drive_them'
    # thư mục 0. Bảng theo dõi cũng vào thư mục xã đã đổi tên; đổi tên cả nó thì vẫn dùng nó
    b = ML.thu_muc_bang(dr, 7, X)
    assert dr.duong(b) == ('Đổi', ML.BANG)
    dr.tep[b]['name'] = 'Bảng của tôi'
    assert ML.thu_muc_bang(dr, 7, X) == b


def test_cap_nhat_them_sua_xoa(tmp_path):
    a, b, c, d, e = (_sha(x) for x in 'abcde')
    kho = _kho(tmp_path, [a, b, c])                                   # d chưa lên Drive
    goc = (X, ML.XU_LY, ML.GCN, 'An Đức', 'CQ 1')
    cay = {(*goc, 'CQ 1 - GCN.pdf'): a, (*goc, 'CQ 1 - GT.pdf'): b, (X, ML.BAO_CAO, 'Cả xã', 'BaoCao.xlsx'): c,
           (X, ML.XU_LY, ML.DON, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): d}
    dr = GiaDrive()
    kq = _chay(dr, kho, cay, sheet=None)
    assert (kq['loi_tat_moi'], kq['chua_len_drive'], kq['bo_vao_thung_rac'], kq['loi']) == (3, 1, 0, [])
    assert kq['thu_muc_moi'] == 7                                     # xã, nhóm 3, GCN-GT, thôn, mã, nhóm 4, Cả xã
    assert dr.loi_tat() == {k: f'drive_{v[:6]}' for k, v in cay.items() if v != d}
    (i, ten), = dr.goc()
    assert ten == ML.TEN_GOC and dr.tep[i]['parents'] == ['my_drive']

    # d lên Drive, b đổi nội dung (trỏ tệp khác — lối tắt không đổi đích được, dựng cái mới), báo cáo bị xóa khỏi CSDL, GCN đổi tên
    kho.ghi_dau(d, 'drive_d')
    kho.ghi_dau(e, 'drive_e')
    moi = {(*goc, 'CQ 1 - GCN (cũ).pdf'): a, (*goc, 'CQ 1 - GT.pdf'): e, (X, ML.XU_LY, ML.DON, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): d}
    kq = _chay(dr, kho, moi, sheet=None)
    assert (kq['loi'], kq['loi_tat_moi'], kq['loi_tat_doi']) == ([], 2, 1)
    assert dr.loi_tat() == {(*goc, 'CQ 1 - GCN (cũ).pdf'): f'drive_{a[:6]}', (*goc, 'CQ 1 - GT.pdf'): 'drive_e',
                            (X, ML.XU_LY, ML.DON, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): 'drive_d'}
    assert (X, ML.BAO_CAO) not in dr.thu_muc()                        # thư mục không còn gì thì vào thùng rác

    # xã đổi tên trong CSDL: một lệnh đổi tên thư mục xã; máy chủ vừa dựng lại chưa có dấu nào: không đổi gì
    kq = _chay(dr, kho, {('Cẩm Lý mới', *k[1:]): v for k, v in moi.items()}, sheet=None)
    assert kq['lenh_ghi'] == kq['thu_muc_doi'] == 1
    n = dr.so_ghi
    assert _chay(dr, _kho(tmp_path / 'moi', []), moi, sheet=None)['loi'] and dr.so_ghi == n


def test_muc_trung_va_muc_nguoi_dung_keo_di_cho_khac(tmp_path):
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    _chay(dr, kho, sheet=None)
    # lượt trước gửi lại một lệnh tạo (mất mạng): hai thư mục cùng chỗ, lối tắt nằm cả hai bên
    tm = dr.mot(X, ML.XU_LY, ML.GCN, 'An Đức', 'CQ 1')
    tm2 = dr.tao(dict(dr.tep[tm]))['id']
    dr.tao({**dr.tep[dr.mot(X, ML.XU_LY, ML.GCN, 'An Đức', 'CQ 1', 'CQ 1 - GT.pdf')], 'parents': [tm2]})
    # người dùng kéo một thư mục mã ra gốc My Drive, kéo một lối tắt sang thư mục riêng
    dr.tep[dr.mot(X, ML.XU_LY, ML.GCN, 'Vũ Xá', 'CQ 2')]['parents'] = ['my_drive']
    dr.tep[dr.mot(X, ML.BAO_CAO, 'Cả xã', 'Gom.xlsx')]['parents'] = ['rieng']
    n = len(dr.tep)
    assert _chay(dr, kho, sheet=None)['loi'] == []
    _dung_cay(dr, bang=False)
    assert len(dr.tep) == n                                           # dời về, không tạo mới


def test_sheet_nguoi_dung_dua_sang_thu_muc_rieng_thi_de_yen_va_khong_bo_thu_muc_co_sheet(cu):
    dr, kho, _, _, sheet, _ = cu
    dr.tep[sheet[0]]['parents'] = ['thu_muc_rieng']
    dr.tep[sheet[2]].update(name='Tên tôi đặt')
    _chay(dr, kho)
    assert dr.tep[sheet[0]]['parents'] == ['thu_muc_rieng'] and dr.tep[sheet[2]]['name'] == 'Tên tôi đặt'
    assert dr.duong(sheet[2])[:-1] == (X, ML.BANG)
    # địa bàn không còn trong CSDL: cây của nó bị bỏ nhưng thư mục đang chứa Sheet thì không
    _chay(dr, kho, {('Xã khác', ML.LUU_TRU, 'a'): _sha('gom')}, {'xa': {8: 'Xã khác'}, 'ten': {}})
    assert not dr._bo(sheet[1]) and not dr._bo(sheet[2])
    assert set(dr.loi_tat()) == {('Xã khác', ML.LUU_TRU, 'a')}


def test_thu_muc_bang_tao_mot_lan_va_muc_luc_dung_chung(tmp_path):
    """Nút Mở trên Google Sheets (tiến trình API) tạo chỗ cho Sheet trước khi lệnh muc-luc chạy lần đầu: cùng một cây."""
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    b = ML.thu_muc_bang(dr, 7, X)
    assert dr.so_ghi == 3 and ML.thu_muc_bang(dr, 7, X) == b and dr.so_ghi == 3
    s = dr.tao({'name': 'S', 'mimeType': ML.MIME_SHEET, 'parents': [b], 'properties': {BCD.KHOA_DIA_BAN: '7'}})['id']
    _chay(dr, kho)
    _dung_cay(dr)
    assert dr.tep[s]['parents'] == [b] and len(dr.goc()) == 1


def test_them_trung_ten_va_ky_tu_la():
    cay = {}
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn  A ', 'X/1 - GCN.pdf'), 'a')
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'b')
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'a')          # cùng tệp: không thêm bản thứ hai
    assert cay == {('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'): 'a', ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN (2).pdf'): 'b'}


def test_cay_mong_muon_tu_csdl(phien):
    xa = 'Xã Mục Lục'
    db = M.DiaBan(ma='tinh_t/xa_ml', ten_tinh='T', ten_xa=xa)
    phien.add(db)
    phien.flush()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Thôn A', thu_tu=1))
    t = {}

    def tep(ten):
        if ten not in t:
            t[ten] = M.Tep(sha256=_sha(ten), co=1)
            phien.add(t[ten])
            phien.flush()
        return t[ten].id

    def phien_ocr(ma, **kw):
        po = M.PhienOcr(dia_ban_id=db.id, ma=ma, **kw)
        phien.add(po)
        phien.flush()
        return po

    def ho_so(po, ma, **cac_tep):
        hs = M.HoSo(phien_ocr_id=po.id, ma=ma)
        phien.add(hs)
        phien.flush()
        phien.add_all([M.HoSoTep(ho_so_id=hs.id, ten=f'{ma} - {loai}.pdf', tep_id=tep(x)) for loai, x in cac_tep.items()])

    def don(ma, gcn, gt=None, thon='Thôn A', **kw):
        phien.add(M.DonDkdd(dia_ban_id=db.id, ma_khach=ma, ma=ma, khoa_ma=ma, thon=thon, ngay_luu=date(2026, 11, 18), nguon='may_tinh',
                            tep_don_id=tep(gcn), tep_cccd_id=tep(gt) if gt else None, **kw))
    # thôn của phiên: manifest > tổng kết > thôn đã khai cho ra đúng mã phiên > mã phiên
    ocr = phien_ocr('ocr_thu', manifest={'don_vi': 'Thôn Mới'}, tong_ket={'don_vi': 'khác'})
    ho_so(ocr, 'CQ 1', GCN='gcn', GT='gt')
    ho_so(phien_ocr('ocr_2', tong_ket={'don_vi': 'Thôn Hai'}), 'CQ 2', GCN='gcn2')
    ddk = phien_ocr('ddk_thon_a')
    ho_so(ddk, 'X 1', GCN='don1', GT='cccd1')
    ho_so(phien_ocr('ocr_khong_ro'), 'CQ 3', GCN='gcn3')
    # đơn: X 1 đã ở phiên ddk (GCN y hệt — bỏ; thẻ chụp lại khác nội dung — giữ cả hai), X 2 chưa, X 3 là hồ sơ mã khác cùng tệp, hủy bỏ
    don('X 1', 'don1', 'cccd1_moi', trang_thai='da_chuyen')
    don('X 2', 'don2', 'cccd2')
    ho_so(ddk, 'CHUACOGIAY_1_2', GCN='don3', GT='cccd3')
    don('X 3', 'don3', 'cccd3', thon='Thôn B', trang_thai='da_chuyen')
    don('X 4', 'don4', trang_thai='huy')
    for ma, ten in ((None, 'ca_xa'), (ocr.id, 'mot_thon')):
        phien.add(M.BaoCao(dia_ban_id=db.id, phien_ocr_id=ma, ten=f'{ten}.xlsx', duong_dan=ten, tep_id=tep(ten)))
    phien.add_all([M.HoSoQuet(dia_ban_id=db.id, loai=loai, don_vi='Thôn A', duong=f'{m}/{m} - GCN.pdf', tep_id=tep(x))
                   for loai, m, x in (('gcn', 'CQ 1', 'gcn'), ('ddk', 'thư mục tùy ý', 'quet_don'))])
    phien.add(M.PhanLoaiThua(dia_ban_id=db.id, tdp='TDP A', phien='p_moi', ma_to_thua='1_1', gia_tri={}))
    for duong in ('dau_vao/excel/TDP A.xlsx', 'dau_vao/ban_do/bo_a/to 1.dgn', 'dau_vao/ban_do/_cu_1/bo_x/to 1.dgn',
                  'dot/p_moi/phan_loai/PHAN_LOAI_DAT.xlsx', 'dot/p_moi/phan_loai/theo_thon/Thôn A phân loại đất.xlsx',
                  'dot/p_moi/phan_loai/theo_thon_cu/Cũ phân loại đất.xlsx', 'dot/p_moi/phan_loai/phan_loai.json',
                  'dot/p_cu/phan_loai/PHAN_LOAI_DAT.xlsx', 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json',
                  'ban_do/nhat_ky_quy_chu.xlsx', '_luu_tru_may/dau_vao/excel/cu.xlsx'):
        phien.add(M.TepDiaBan(dia_ban_id=db.id, duong=duong, tep_id=tep(duong)))
    phien.flush()

    def doc():
        return {'/'.join(k[1:]): v for k, v in ML.cay_mong_muon(phien.connection()).items() if k[0] == xa}
    cay = doc()
    assert cay == {k: _sha(v) for k, v in {
        '3. Hồ sơ đã xử lý/GCN-GT/Thôn Mới/CQ 1/CQ 1 - GCN.pdf': 'gcn',
        '3. Hồ sơ đã xử lý/GCN-GT/Thôn Mới/CQ 1/CQ 1 - GT.pdf': 'gt',
        '3. Hồ sơ đã xử lý/GCN-GT/Thôn Hai/CQ 2/CQ 2 - GCN.pdf': 'gcn2',
        '3. Hồ sơ đã xử lý/GCN-GT/ocr_khong_ro/CQ 3/CQ 3 - GCN.pdf': 'gcn3',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/X 1/X 1 - GCN.pdf': 'don1',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/X 1/X 1 - GT.pdf': 'cccd1',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/X 1/X 1 - GT (2).pdf': 'cccd1_moi',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/X 2/X 2 - GCN.pdf': 'don2',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/X 2/X 2 - GT.pdf': 'cccd2',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/CHUACOGIAY_1_2/CHUACOGIAY_1_2 - GCN.pdf': 'don3',
        '3. Hồ sơ đã xử lý/Đơn ĐKĐĐ/Thôn A/CHUACOGIAY_1_2/CHUACOGIAY_1_2 - GT.pdf': 'cccd3',
        '1. Đầu vào/Scan GCN-GT/Thôn A/CQ 1/CQ 1 - GCN.pdf': 'gcn',
        '1. Đầu vào/Scan đơn ĐKĐĐ/Thôn A/thư mục tùy ý/thư mục tùy ý - GCN.pdf': 'quet_don',
        '1. Đầu vào/Excel tổ dân phố/TDP A.xlsx': 'dau_vao/excel/TDP A.xlsx',
        '1. Đầu vào/Bản đồ địa chính (.dgn)/bo_a/to 1.dgn': 'dau_vao/ban_do/bo_a/to 1.dgn',
        '2. Phân loại (Bước 1)/PHAN_LOAI_DAT.xlsx': 'dot/p_moi/phan_loai/PHAN_LOAI_DAT.xlsx',
        '2. Phân loại (Bước 1)/theo_thon/Thôn A phân loại đất.xlsx': 'dot/p_moi/phan_loai/theo_thon/Thôn A phân loại đất.xlsx',
        '2. Phân loại (Bước 1)/theo_thon_cu/Cũ phân loại đất.xlsx': 'dot/p_moi/phan_loai/theo_thon_cu/Cũ phân loại đất.xlsx',
        '4. Báo cáo/Bước 5/Thôn Mới/mot_thon.xlsx': 'mot_thon',
        '4. Báo cáo/Cả xã/ca_xa.xlsx': 'ca_xa',
        '4. Báo cáo/Báo cáo ngày/BAO_CAO_CONG_VIEC.xlsx': 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx',
        **{f'9. Lưu trữ/{d}': d for d in ('dau_vao/ban_do/_cu_1/bo_x/to 1.dgn', 'dot/p_moi/phan_loai/phan_loai.json',
                                          'dot/p_cu/phan_loai/PHAN_LOAI_DAT.xlsx', 'bao_cao_ngay/bao_cao_ngay.json',
                                          'ban_do/nhat_ky_quy_chu.xlsx', '_luu_tru_may/dau_vao/excel/cu.xlsx')}}.items()}

    # tên Sheet danh sách phân loại: một TDP → chỉ tên xã; phiên cũ kèm mã phiên
    def ten_sheet():
        ten = ML.sheet_mong_muon(phien.connection())['ten']
        return {p: ten[PLS.khoa(p), db.id][0] for p in ('p_moi', 'p_cu')}
    assert ten_sheet() == {'p_moi': f'Danh sách phân loại — {xa}', 'p_cu': f'Danh sách phân loại — {xa} — p_cu'}
    # hai TDP: thêm tầng TDP, thêm tên TDP vào tên Sheet — tên cũ nào máy chủ từng đặt cũng được sửa theo
    phien.add(M.PhanLoaiThua(dia_ban_id=db.id, tdp='TDP B', phien='p_cu', ma_to_thua='2_2', gia_tri={}))
    phien.flush()
    cay = doc()
    assert {k for k in cay if k.startswith('2.')} == {
        '2. Phân loại (Bước 1)/TDP A/PHAN_LOAI_DAT.xlsx', '2. Phân loại (Bước 1)/TDP A/theo_thon/Thôn A phân loại đất.xlsx',
        '2. Phân loại (Bước 1)/TDP A/theo_thon_cu/Cũ phân loại đất.xlsx', '2. Phân loại (Bước 1)/TDP B/PHAN_LOAI_DAT.xlsx'}
    assert ten_sheet() == {'p_moi': f'Danh sách phân loại — {xa} — TDP A', 'p_cu': f'Danh sách phân loại — {xa} — TDP B'}
    assert ML.sheet_mong_muon(phien.connection())['ten'][PLS.khoa('p_moi'), db.id][1] >= {
        f'Danh sách phân loại — {xa}', f'Danh sách phân loại — {xa} — p_moi', f'Danh sách phân loại — {xa} — TDP A'}
