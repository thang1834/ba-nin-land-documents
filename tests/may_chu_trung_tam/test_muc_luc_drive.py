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

    def create(self, meta, fields=None):
        self._ghi()
        i = f'id{len(self.tep) + 1}'
        self.tep[i] = {'parents': ['my_drive'], **meta}
        return {'id': i}

    def update(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=None):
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

    def trash(self, file_id):
        self._ghi()
        self.tep[file_id]['trashed'] = True

    # ---- xem trong test
    def con(self):
        return {i: f for i, f in self.tep.items() if not self._bo(i)}

    def duong(self, i):
        """Đường dẫn tên từ thư mục gốc tới mục i (không kể tên gốc)."""
        out = []
        while i in self.tep and (self.tep[i].get('properties') or {}).get(ML.ATTRIBUTE) != 'goc':
            out.append(self.tep[i]['name'])
            i = self.tep[i]['parents'][0]
        return tuple(reversed(out))

    def loi_tat(self):
        ds = sorted((self.duong(i), f['shortcutDetails']['targetId']) for i, f in self.con().items() if f.get('mimeType') == ML.MIME_SHORTCUT)
        assert len(ds) == len(set(d for d, _ in ds)), 'mục trùng'
        return dict(ds)

    def thu_muc(self):
        return {self.duong(i) for i, f in self.con().items()
                if f.get('mimeType') == ML.MIME_FOLDER and f['properties'].get(ML.ATTRIBUTE) == '1'}

    def goc(self):
        return [(i, f['name']) for i, f in self.con().items() if (f.get('properties') or {}).get(ML.ATTRIBUTE) == 'goc']

    def mot(self, *duong):
        """id của mục ở đường dẫn tên này."""
        (i,) = [i for i in self.con() if self.duong(i) == duong]
        return i


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _kho(tmp_path, cac_sha):
    kho = KT.FileStore(tmp_path / 'kho')
    for sha in cac_sha:
        kho.write_stamp(sha, f'drive_{sha[:6]}')
    return kho


def _dung_cu(dr, cay):
    """Cây như bản trước 22/11/2026 dựng: thuộc tính khoa = sha1 cả đường dẫn, không có khuc."""
    tm = {(): dr.create({'name': ML.OLD_ROOT_NAME, 'mimeType': ML.MIME_FOLDER, 'properties': {ML.ATTRIBUTE: 'goc'}})['id']}

    def tt(d):
        return {ML.ATTRIBUTE: '1', 'khoa': hashlib.sha1('/'.join(d).encode('utf-8')).hexdigest()}
    for d, sha in cay.items():
        for i in range(1, len(d)):
            if d[:i] not in tm:
                tm[d[:i]] = dr.create({'name': d[i - 1], 'mimeType': ML.MIME_FOLDER, 'parents': [tm[d[:i - 1]]], 'properties': tt(d[:i])})['id']
        dr.create({'name': d[-1], 'mimeType': ML.MIME_SHORTCUT, 'parents': [tm[d[:-1]]], 'properties': tt(d),
                'shortcutDetails': {'targetId': f'drive_{sha[:6]}'}})
    return tm


X = 'Cẩm Lý'
CAY_CU, CAY_MOI = {}, {}
for _t, _p in (('An Đức', 'an_duc'), ('Vũ Xá', 'vu_xa')):
    for _m in ('CQ 1', 'CQ 2', 'CQ 3', 'CQ 4'):
        for _l in ('GCN', 'GT'):
            _f = f'{_m} - {_l}.pdf'
            CAY_CU[(X, 'Hồ sơ OCR', f'ocr_{_p}', _m, _f)] = CAY_MOI[(X, ML.PROCESS, ML.GCN, _t, _m, _f)] = _sha(_t + _f)
            CAY_CU[(X, 'Bản quét', _t, _m, _f)] = CAY_MOI[(X, ML.FIRST_IN, 'Scan GCN-GT', _t, _m, _f)] = _sha(_t + _f)
    for _m in ('X 1', 'X 2', 'X 3'):
        _f = f'{_m} - GCN.pdf'
        CAY_CU[(X, 'Hồ sơ OCR', f'ddk_{_p}', _m, _f)] = CAY_MOI[(X, ML.PROCESS, ML.FORM, _t, _m, _f)] = _sha(_t + _f)
        CAY_CU[(X, 'Bản quét đơn', _t, _m, _f)] = CAY_MOI[(X, ML.FIRST_IN, 'Scan đơn ĐKĐĐ', _t, _m, _f)] = _sha(_t + _f)
        CAY_CU[(X, 'Đơn ĐKĐĐ', _t, _f)] = _sha(_t + _f)                                    # đã ở phiên ddk: bỏ lối tắt thứ ba
    CAY_CU[(X, 'Đơn ĐKĐĐ', _t, 'X 9 - GCN.pdf')] = CAY_MOI[(X, ML.PROCESS, ML.FORM, _t, 'X 9', 'X 9 - GCN.pdf')] = _sha(_t + 'x9')
    CAY_CU[(X, 'Báo cáo', f'ocr_{_p}', 'BC.xlsx')] = CAY_MOI[(X, ML.REPORT, 'Bước 5', _t, 'BC.xlsx')] = _sha(_t + 'bc')
CAY_CU[(X, 'Báo cáo', 'Cả xã', 'Gom.xlsx')] = CAY_MOI[(X, ML.REPORT, 'Cả xã', 'Gom.xlsx')] = _sha('gom')
for _d, _m in ((('dau_vao', 'excel', 'TDP.xlsx'), (ML.FIRST_IN, 'Excel tổ dân phố', 'TDP.xlsx')),
               (('dau_vao', 'ban_do', 'bo_a', '1.dgn'), (ML.FIRST_IN, 'Bản đồ địa chính (.dgn)', 'bo_a', '1.dgn')),
               (('dot', 'p1', 'phan_loai', 'PHAN_LOAI_DAT.xlsx'), (ML.CLASSIFICATION, 'PHAN_LOAI_DAT.xlsx')),
               (('_luu_tru_may', 'cu', 'a.log'), (ML.STORAGE, '_luu_tru_may', 'cu', 'a.log')),
               (('ban_do', 'nhat_ky.xlsx'), (ML.STORAGE, 'ban_do', 'nhat_ky.xlsx'))):
    CAY_CU[(X, 'Tệp địa bàn', *_d)] = CAY_MOI[(X, *_m)] = _sha('/'.join(_d))
SHEET = {'xa': {7: X}, 'ten': {(PLS.lock_key('p1'), 7): (f'Danh sách phân loại — {X}', {f'Danh sách phân loại — {X} — p1', f'Danh sách phân loại — {X}'})}}


def _sheet_cu(dr):
    """Ba Sheet cố định ở thư mục cũ như trước 22/11/2026 → (id thư mục cũ, [id Sheet])."""
    tm = dr.create({'name': 'Bá Nin — báo cáo công việc', 'mimeType': ML.MIME_FOLDER, 'properties': {BCD.KEY_FOLDER: '1'}})['id']
    return tm, [dr.create({'name': ten, 'mimeType': ML.MIME_SHEET, 'parents': [tm], 'properties': {k: '7', BCD.KEY_SHA: 'x'}, 'quyen': ['sep']})['id']
                for k, ten in ((BCD.LOCALITY_LOCK, f'Báo cáo công việc — {X}'), (STS.LOCALITY_LOCK, f'Sổ theo dõi theo thôn — {X}'),
                               (PLS.lock_key('p1'), f'Danh sách phân loại — {X} — p1'))]


@pytest.fixture
def cu(tmp_path):
    """Drive mang cây cũ + Sheet ở thư mục cũ + một tệp kho ở thư mục hệ thống."""
    dr = GiaDrive()
    tm = _dung_cu(dr, CAY_CU)
    tm_bc, sheet = _sheet_cu(dr)
    ht = dr.create({'name': 'Bá Nin — sao lưu máy chủ', 'mimeType': ML.MIME_FOLDER, 'properties': {'banin_sao_luu': '1'}})['id']
    dr.create({'name': 'kho_tep', 'mimeType': ML.MIME_FOLDER, 'parents': [ht], 'properties': {'banin_sao_luu': '1'}})
    dr.create({'name': _sha('gom'), 'parents': [ht], 'properties': {'loai': 'kho_tep'}})
    dr.so_ghi = 0
    return dr, _kho(tmp_path, set(CAY_CU.values())), tm, tm_bc, sheet, ht


def _chay(dr, kho, cay=CAY_MOI, sheet=SHEET, **kw):
    return ML.sync_index(lambda: dr, kho, cay, sheet, count=1, **kw)


def _dung_cay(dr, cay=CAY_MOI, bang=True):
    """Drive đúng cây: đủ lối tắt, không mục trùng, không thư mục thừa."""
    assert dr.loi_tat() == {d: f'drive_{s[:6]}' for d, s in cay.items()}
    can = {d[:i] for d in cay for i in range(1, len(d))} | ({(X, ML.TABLE)} if bang else set())
    tm = [dr.duong(i) for i, f in dr.con().items() if f.get('mimeType') == ML.MIME_FOLDER and f['properties'].get(ML.ATTRIBUTE) == '1']
    assert sorted(tm) == sorted(can)


def test_chuyen_tu_cay_cu_dung_lai_muc_cu_sheet_giu_id(cu):
    dr, kho, tm, tm_bc, sheet, ht = cu
    kho_truoc = {i: dict(f) for i, f in dr.con().items() if 'banin_sao_luu' in f.get('properties', {}) or f['properties'].get('loai')}
    so_lt = sum(f.get('mimeType') == ML.MIME_SHORTCUT for f in dr.con().values())

    # chạy thử: không ghi gì, in đúng số của lượt thật
    truoc = {i: dict(f) for i, f in dr.tep.items()}
    thu = _chay(dr, kho, thu=True)
    assert dr.so_ghi == 0 and dr.tep == truoc and thu['thu'] and thu['loi'] == []

    kq = _chay(dr, kho)
    assert kq['loi'] == []
    _dung_cay(dr)
    assert {k: v for k, v in thu.items() if k != 'thu'} == kq
    assert dr.goc() == [(tm[()], ML.ROOT_NAME)]                                # thư mục gốc đổi tên tại chỗ
    # dời cả nhánh thay vì từng lối tắt: cả nhánh quét là một lệnh, mỗi phiên OCR một lệnh, không tạo lại lối tắt nào
    assert kq['loi_tat_moi'] == 0 and kq['loi_tat_doi'] <= 4 and kq['lenh_ghi'] == dr.so_ghi < so_lt * 0.6
    assert dr.mot(X, ML.FIRST_IN, 'Scan GCN-GT') == tm[(X, 'Bản quét')]
    assert dr.mot(X, ML.PROCESS, ML.GCN, 'An Đức') == tm[(X, 'Hồ sơ OCR', 'ocr_an_duc')]
    assert dr.mot(X, ML.PROCESS, ML.FORM, 'Vũ Xá') == tm[(X, 'Hồ sơ OCR', 'ddk_vu_xa')]
    # Sheet: cùng ID, quyền và thuộc tính nguyên vẹn, vào Bảng theo dõi; tên danh sách phân loại bỏ mã phiên; thư mục cũ để lại
    assert [dr.tep[i]['name'] for i in sheet] == [f'Báo cáo công việc — {X}', f'Sổ theo dõi theo thôn — {X}', f'Danh sách phân loại — {X}']
    for i in sheet:
        assert dr.duong(i)[:-1] == (X, ML.TABLE) and dr.tep[i]['quyen'] == ['sep'] and dr.tep[i]['properties'][BCD.KEY_SHA] == 'x'
    assert not dr.tep[tm_bc].get('trashed') and not any(dr._bo(i) for i in sheet)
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
        assert {f['shortcutDetails']['targetId'] for f in dr.con().values() if f.get('mimeType') == ML.MIME_SHORTCUT} == {
            f'drive_{s[:6]}' for s in CAY_MOI.values()}
        assert not any(dr._bo(i) for i in sheet)
        assert _chay(dr, kho)['loi'] == []
        _dung_cay(dr)
        assert len(dr.goc()) == 1 and _chay(dr, kho)['lenh_ghi'] == 0


def test_drive_loi_mot_so_lenh_khong_bo_nham_luot_sau_lam_not(cu):
    dr, kho, _, _, sheet, _ = cu
    that, dem = dr.update, [0]

    def sua(*a, **kw):
        dem[0] += 1
        if dem[0] % 2 == 0:
            raise ConnectionError('Drive không trả lời')
        return that(*a, **kw)
    dr.update = sua
    kq = _chay(dr, kho)
    assert kq['loi']
    assert {f['shortcutDetails']['targetId'] for f in dr.con().values() if f.get('mimeType') == ML.MIME_SHORTCUT} == {
        f'drive_{s[:6]}' for s in CAY_MOI.values()}
    assert not any(dr._bo(i) for i in sheet)
    dr.update = that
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
        dr.tep[tm[duong]]['name'] = duong[0] if duong else ML.ROOT_NAME
    _dung_cay(dr)
    assert _chay(dr, kho)['lenh_ghi'] == 0


def test_nguoi_dung_doi_ten_thu_muc_cua_cay_moi_khong_tao_cai_thu_hai(tmp_path):
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    _chay(dr, kho, sheet=None)
    _dung_cay(dr, bang=False)
    for duong in ((X, ML.PROCESS, ML.GCN, 'An Đức', 'CQ 1'), (X, ML.PROCESS, ML.GCN), (X, ML.PROCESS), (X,)):
        dr.tep[dr.mot(*duong)]['name'] = 'Đổi'
    dr.tep[dr.goc()[0][0]]['name'] = 'Đổi gốc'
    n = len(dr.tep)
    assert _chay(dr, kho, sheet=None)['lenh_ghi'] == 0
    # thêm một tệp vào thư mục đã đổi tên: vào đúng thư mục đó
    moi = {**CAY_MOI, (X, ML.PROCESS, ML.GCN, 'An Đức', 'CQ 1', 'thêm.pdf'): _sha('thêm')}
    kho.write_stamp(_sha('thêm'), 'drive_them')
    kq = _chay(dr, kho, moi, sheet=None)
    assert kq['lenh_ghi'] == kq['loi_tat_moi'] == 1 and len(dr.tep) == n + 1
    assert dr.loi_tat()[('Đổi', 'Đổi', 'Đổi', 'An Đức', 'Đổi', 'thêm.pdf')] == 'drive_them'
    # thư mục 0. Bảng theo dõi cũng vào thư mục xã đã đổi tên; đổi tên cả nó thì vẫn dùng nó
    b = ML.table_folder(dr, 7, X)
    assert dr.duong(b) == ('Đổi', ML.TABLE)
    dr.tep[b]['name'] = 'Bảng của tôi'
    assert ML.table_folder(dr, 7, X) == b


def test_cap_nhat_them_sua_xoa(tmp_path):
    a, b, c, d, e = (_sha(x) for x in 'abcde')
    kho = _kho(tmp_path, [a, b, c])                                   # d chưa lên Drive
    goc = (X, ML.PROCESS, ML.GCN, 'An Đức', 'CQ 1')
    cay = {(*goc, 'CQ 1 - GCN.pdf'): a, (*goc, 'CQ 1 - GT.pdf'): b, (X, ML.REPORT, 'Cả xã', 'BaoCao.xlsx'): c,
           (X, ML.PROCESS, ML.FORM, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): d}
    dr = GiaDrive()
    kq = _chay(dr, kho, cay, sheet=None)
    assert (kq['loi_tat_moi'], kq['chua_len_drive'], kq['bo_vao_thung_rac'], kq['loi']) == (3, 1, 0, [])
    assert kq['thu_muc_moi'] == 7                                     # xã, nhóm 3, GCN-GT, thôn, mã, nhóm 4, Cả xã
    assert dr.loi_tat() == {k: f'drive_{v[:6]}' for k, v in cay.items() if v != d}
    (i, ten), = dr.goc()
    assert ten == ML.ROOT_NAME and dr.tep[i]['parents'] == ['my_drive']

    # d lên Drive, b đổi nội dung (trỏ tệp khác — lối tắt không đổi đích được, dựng cái mới), báo cáo bị xóa khỏi CSDL, GCN đổi tên
    kho.write_stamp(d, 'drive_d')
    kho.write_stamp(e, 'drive_e')
    moi = {(*goc, 'CQ 1 - GCN (cũ).pdf'): a, (*goc, 'CQ 1 - GT.pdf'): e, (X, ML.PROCESS, ML.FORM, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): d}
    kq = _chay(dr, kho, moi, sheet=None)
    assert (kq['loi'], kq['loi_tat_moi'], kq['loi_tat_doi']) == ([], 2, 1)
    assert dr.loi_tat() == {(*goc, 'CQ 1 - GCN (cũ).pdf'): f'drive_{a[:6]}', (*goc, 'CQ 1 - GT.pdf'): 'drive_e',
                            (X, ML.PROCESS, ML.FORM, 'Thôn A', 'X 1', 'X 1 - GCN.pdf'): 'drive_d'}
    assert (X, ML.REPORT) not in dr.thu_muc()                        # thư mục không còn gì thì vào thùng rác

    # xã đổi tên trong CSDL: một lệnh đổi tên thư mục xã; máy chủ vừa dựng lại chưa có dấu nào: không đổi gì
    kq = _chay(dr, kho, {('Cẩm Lý mới', *k[1:]): v for k, v in moi.items()}, sheet=None)
    assert kq['lenh_ghi'] == kq['thu_muc_doi'] == 1
    n = dr.so_ghi
    assert _chay(dr, _kho(tmp_path / 'moi', []), moi, sheet=None)['loi'] and dr.so_ghi == n


def test_muc_trung_va_muc_nguoi_dung_keo_di_cho_khac(tmp_path):
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    _chay(dr, kho, sheet=None)
    # lượt trước gửi lại một lệnh tạo (mất mạng): hai thư mục cùng chỗ, lối tắt nằm cả hai bên
    tm = dr.mot(X, ML.PROCESS, ML.GCN, 'An Đức', 'CQ 1')
    tm2 = dr.create(dict(dr.tep[tm]))['id']
    dr.create({**dr.tep[dr.mot(X, ML.PROCESS, ML.GCN, 'An Đức', 'CQ 1', 'CQ 1 - GT.pdf')], 'parents': [tm2]})
    # người dùng kéo một thư mục mã ra gốc My Drive, kéo một lối tắt sang thư mục riêng
    dr.tep[dr.mot(X, ML.PROCESS, ML.GCN, 'Vũ Xá', 'CQ 2')]['parents'] = ['my_drive']
    dr.tep[dr.mot(X, ML.REPORT, 'Cả xã', 'Gom.xlsx')]['parents'] = ['rieng']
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
    assert dr.duong(sheet[2])[:-1] == (X, ML.TABLE)
    # địa bàn không còn trong CSDL: cây của nó bị bỏ nhưng thư mục đang chứa Sheet thì không
    _chay(dr, kho, {('Xã khác', ML.STORAGE, 'a'): _sha('gom')}, {'xa': {8: 'Xã khác'}, 'ten': {}})
    assert not dr._bo(sheet[1]) and not dr._bo(sheet[2])
    assert set(dr.loi_tat()) == {('Xã khác', ML.STORAGE, 'a')}


def test_thu_muc_bang_tao_mot_lan_va_muc_luc_dung_chung(tmp_path):
    """Nút Mở trên Google Sheets (tiến trình API) tạo chỗ cho Sheet trước khi lệnh muc-luc chạy lần đầu: cùng một cây."""
    dr, kho = GiaDrive(), _kho(tmp_path, set(CAY_MOI.values()))
    b = ML.table_folder(dr, 7, X)
    assert dr.so_ghi == 3 and ML.table_folder(dr, 7, X) == b and dr.so_ghi == 3
    s = dr.create({'name': 'S', 'mimeType': ML.MIME_SHEET, 'parents': [b], 'properties': {BCD.LOCALITY_LOCK: '7'}})['id']
    _chay(dr, kho)
    _dung_cay(dr)
    assert dr.tep[s]['parents'] == [b] and len(dr.goc()) == 1


def test_them_trung_ten_va_ky_tu_la():
    cay = {}
    ML._add(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn  A ', 'X/1 - GCN.pdf'), 'a')
    ML._add(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'b')
    ML._add(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'a')          # cùng tệp: không thêm bản thứ hai
    assert cay == {('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'): 'a', ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN (2).pdf'): 'b'}


def test_cay_mong_muon_tu_csdl(phien):
    xa = 'Xã Mục Lục'
    db = M.Locality(ma='tinh_t/xa_ml', ten_tinh='T', ten_xa=xa)
    phien.add(db)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn A', thu_tu=1))
    t = {}

    def tep(ten):
        if ten not in t:
            t[ten] = M.FileRecord(sha256=_sha(ten), co=1)
            phien.add(t[ten])
            phien.flush()
        return t[ten].id

    def phien_ocr(ma, **kw):
        po = M.OcrSession(dia_ban_id=db.id, ma=ma, **kw)
        phien.add(po)
        phien.flush()
        return po

    def ho_so(po, ma, **cac_tep):
        hs = M.Dossier(phien_ocr_id=po.id, ma=ma)
        phien.add(hs)
        phien.flush()
        phien.add_all([M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - {loai}.pdf', tep_id=tep(x)) for loai, x in cac_tep.items()])

    def don(ma, gcn, gt=None, thon='Thôn A', **kw):
        phien.add(M.RegistrationForm(dia_ban_id=db.id, ma_khach=ma, ma=ma, khoa_ma=ma, thon=thon, ngay_luu=date(2026, 11, 18), nguon='may_tinh',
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
        phien.add(M.Report(dia_ban_id=db.id, phien_ocr_id=ma, ten=f'{ten}.xlsx', duong_dan=ten, tep_id=tep(ten)))
    phien.add_all([M.ScannedDossier(dia_ban_id=db.id, loai=loai, don_vi='Thôn A', duong=f'{m}/{m} - GCN.pdf', tep_id=tep(x))
                   for loai, m, x in (('gcn', 'CQ 1', 'gcn'), ('ddk', 'thư mục tùy ý', 'quet_don'))])
    phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp='TDP A', phien='p_moi', ma_to_thua='1_1', gia_tri={}))
    for duong in ('dau_vao/excel/TDP A.xlsx', 'dau_vao/ban_do/bo_a/to 1.dgn', 'dau_vao/ban_do/_cu_1/bo_x/to 1.dgn',
                  'dot/p_moi/phan_loai/PHAN_LOAI_DAT.xlsx', 'dot/p_moi/phan_loai/theo_thon/Thôn A phân loại đất.xlsx',
                  'dot/p_moi/phan_loai/theo_thon_cu/Cũ phân loại đất.xlsx', 'dot/p_moi/phan_loai/phan_loai.json',
                  'dot/p_cu/phan_loai/PHAN_LOAI_DAT.xlsx', 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json',
                  'ban_do/nhat_ky_quy_chu.xlsx', '_luu_tru_may/dau_vao/excel/cu.xlsx'):
        phien.add(M.LocalityFile(dia_ban_id=db.id, duong=duong, tep_id=tep(duong)))
    phien.flush()

    def doc():
        return {'/'.join(k[1:]): v for k, v in ML.desired_tree(phien.connection()).items() if k[0] == xa}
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
        ten = ML.desired_sheet(phien.connection())['ten']
        return {p: ten[PLS.lock_key(p), db.id][0] for p in ('p_moi', 'p_cu')}
    assert ten_sheet() == {'p_moi': f'Danh sách phân loại — {xa}', 'p_cu': f'Danh sách phân loại — {xa} — p_cu'}
    # hai TDP: thêm tầng TDP, thêm tên TDP vào tên Sheet — tên cũ nào máy chủ từng đặt cũng được sửa theo
    phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp='TDP B', phien='p_cu', ma_to_thua='2_2', gia_tri={}))
    phien.flush()
    cay = doc()
    assert {k for k in cay if k.startswith('2.')} == {
        '2. Phân loại (Bước 1)/TDP A/PHAN_LOAI_DAT.xlsx', '2. Phân loại (Bước 1)/TDP A/theo_thon/Thôn A phân loại đất.xlsx',
        '2. Phân loại (Bước 1)/TDP A/theo_thon_cu/Cũ phân loại đất.xlsx', '2. Phân loại (Bước 1)/TDP B/PHAN_LOAI_DAT.xlsx'}
    assert ten_sheet() == {'p_moi': f'Danh sách phân loại — {xa} — TDP A', 'p_cu': f'Danh sách phân loại — {xa} — TDP B'}
    assert ML.desired_sheet(phien.connection())['ten'][PLS.lock_key('p_moi'), db.id][1] >= {
        f'Danh sách phân loại — {xa}', f'Danh sách phân loại — {xa} — p_moi', f'Danh sách phân loại — {xa} — TDP A'}


def test_cay_mong_muon_bao_cao_khong_phien_theo_cap(phien):
    """#1677: báo cáo không phiên vào thư mục Cả xã / Cả phường / Cả đặc khu theo cấp địa bàn (cả hai bản parity);
    chưa biết cấp, Địa chỉ 2 cấp dạng lạ và bảng có sẵn Cẩm Lý giữ 'Cả xã'."""
    cases = [
        ('tinh_t/xa_x', 'Xã X', {'dia_chi_2_cap': {'xa_moi': 'Xã X'}}, 'Cả xã'),
        ('tinh_t/phuong_q', 'Phường Q', {'dia_chi_2_cap': {'xa_moi': 'Phường Q'}}, 'Cả phường'),
        ('tinh_t/dac_khu_k', 'Đặc khu K', {'dia_chi_2_cap': {'xa_moi': 'Đặc khu K'}}, 'Cả đặc khu'),
        ('tinh_t/chua_biet', 'Chưa Biết', {}, 'Cả xã'),
        ('tinh_t/dang_la', 'Dạng Lạ', {'dia_chi_2_cap': 'Phường Q'}, 'Cả xã'),
        ('bac_ninh/cam_ly', 'Cẩm Lý', {}, 'Cả xã'),
    ]
    for code, name, locality_config, _folder in cases:
        locality = M.Locality(ma=code, ten_tinh='T', ten_xa=name, cau_hinh=locality_config)
        phien.add(locality)
        phien.flush()
        file_record = M.FileRecord(sha256=_sha(code), co=1)
        phien.add(file_record)
        phien.flush()
        phien.add(M.Report(dia_ban_id=locality.id, phien_ocr_id=None, ten='Gom.xlsx', duong_dan='gom', tep_id=file_record.id))
    phien.flush()
    tree = ML.desired_tree(phien.connection())
    assert {(name, ML.REPORT, folder, 'Gom.xlsx'): _sha(code) for code, name, _cfg, folder in cases}.items() <= tree.items()
    assert [ML.whole_commune_folder(code, cfg) for code, _name, cfg, _folder in cases] == [folder for *_rest, folder in cases]


def test_doi_ten_thu_muc_ca_xa_thanh_ca_phuong_tai_cho(tmp_path):
    """#1677 cổng sync: cây mong muốn đổi 'Cả xã' → 'Cả phường' thì thư mục cũ đổi tên tại chỗ (một lệnh ghi, giữ ID
    thư mục + lối tắt bên trong, không gì vào thùng rác), lượt sau không ghi gì."""
    a, b = _sha('gom-a'), _sha('gom-b')
    dr, kho = GiaDrive(), _kho(tmp_path, [a, b])
    old = {(X, ML.REPORT, 'Cả xã', 'A.xlsx'): a, (X, ML.REPORT, 'Cả xã', 'B.xlsx'): b}
    assert _chay(dr, kho, old, sheet=None)['loi'] == []
    folder_id = dr.mot(X, ML.REPORT, 'Cả xã')
    shortcut_ids = {dr.mot(X, ML.REPORT, 'Cả xã', name) for name in ('A.xlsx', 'B.xlsx')}

    new = {(X, ML.REPORT, 'Cả phường', 'A.xlsx'): a, (X, ML.REPORT, 'Cả phường', 'B.xlsx'): b}
    result = _chay(dr, kho, new, sheet=None)
    assert (result['loi'], result['lenh_ghi'], result['thu_muc_doi'], result['thu_muc_moi'],
            result['loi_tat_moi'], result['loi_tat_doi'], result['bo_vao_thung_rac']) == ([], 1, 1, 0, 0, 0, 0)
    assert dr.mot(X, ML.REPORT, 'Cả phường') == folder_id
    assert dr.tep[folder_id]['properties']['khuc'] == ML.segment_hash('Cả phường')
    assert {dr.mot(X, ML.REPORT, 'Cả phường', name) for name in ('A.xlsx', 'B.xlsx')} == shortcut_ids
    assert not any(dr._bo(i) for i in (folder_id, *shortcut_ids))
    assert _chay(dr, kho, new, sheet=None)['lenh_ghi'] == 0


def test_doi_ten_thu_muc_ca_xa_khi_thieu_so_van_khong_mat_loi_tat_can(tmp_path):
    """#1677 cổng sync, ca thiểu số: thư mục 'Cả xã' chứa đa số lối tắt không còn cần thì không ghép đổi tên —
    tạo 'Cả phường' mới, dời lối tắt còn cần sang trước, thư mục cũ + lối tắt thừa mới vào thùng rác."""
    keep, extra1, extra2 = _sha('giu'), _sha('thua-1'), _sha('thua-2')
    dr, kho = GiaDrive(), _kho(tmp_path, [keep, extra1, extra2])
    old = {(X, ML.REPORT, 'Cả xã', 'Giu.xlsx'): keep, (X, ML.REPORT, 'Cả xã', 'Thua1.xlsx'): extra1,
           (X, ML.REPORT, 'Cả xã', 'Thua2.xlsx'): extra2}
    assert _chay(dr, kho, old, sheet=None)['loi'] == []
    keep_id = dr.mot(X, ML.REPORT, 'Cả xã', 'Giu.xlsx')

    result = _chay(dr, kho, {(X, ML.REPORT, 'Cả phường', 'Giu.xlsx'): keep}, sheet=None)
    assert result['loi'] == [] and dr.loi_tat() == {(X, ML.REPORT, 'Cả phường', 'Giu.xlsx'): f'drive_{keep[:6]}'}
    assert dr.mot(X, ML.REPORT, 'Cả phường', 'Giu.xlsx') == keep_id and not dr._bo(keep_id)
    assert (X, ML.REPORT, 'Cả xã') not in dr.thu_muc()
