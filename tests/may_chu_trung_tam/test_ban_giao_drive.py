"""Bàn giao tự động lên Drive (trung_tam/ban_giao_drive.py, 24/11/2026): mỗi báo cáo Bước 5 máy chủ xuất được CHÉP (kèm Thông báo, gói
hồ sơ GCN / GT) vào thư mục "Bàn giao tự động — <xã>" trên Drive tài khoản kho, xếp như Bước 5 trên máy đặt cạnh báo cáo. Drive thay bằng
bản giả trong bộ nhớ hiểu đúng các câu hỏi mã gửi (thuộc tính, loại, thùng rác)."""

import json
import re
import threading

import pytest
from sqlalchemy import select

from trung_tam import ban_giao_drive as BGD
from trung_tam import mo_hinh as M
from trung_tam.kho_tep import FileStore

TEN = 'BaoCao_ThuThap_OCR_cam_ly_24-11-2026_15h20.xlsx'
GOC = 'BaoCao_ThuThap_OCR_cam_ly_24-11-2026_15h20'
TB = 'ThongBao_KetQua_cam_ly_24-11-2026_15h20.docx'
HO_SO = {'HS1/HS1-GCN.pdf': b'%PDF gcn 1', 'HS1/HS1-GT.pdf': b'%PDF gt 1', 'HS 2/HS 2-GCN.pdf': b'%PDF gcn 2'}


class Cat(BaseException):
    """Tiến trình bị giết giữa chừng (không phải Exception: mã không bắt được)."""


class GiaDrive:
    def __init__(self):
        self.tep, self.n, self.so_ghi, self.cat_sau, self.loi = {}, 0, 0, None, None
        self.khoa = threading.Lock()

    def _moi(self, meta):
        with self.khoa:
            if self.cat_sau is not None:
                if self.cat_sau == 0:
                    raise Cat()
                self.cat_sau -= 1
            self.so_ghi += 1
            self.n += 1
            i = f'id{self.n}'
            self.tep[i] = {'parents': ['my_drive'], **meta}
            return {'id': i}

    def create(self, meta, fields=None):
        return self._moi(dict(meta))

    def copy(self, file_id, meta, fields=None):
        assert file_id.startswith('kho_'), 'chỉ chép tệp kho trên Drive'
        return self._moi({**meta, 'ban_cua': file_id})

    def files_list(self, q, fields=None, order_by=None, page_size=1000):
        if self.loi:
            raise self.loi
        tt = re.search(r"properties has \{ key='([^']+)' and value='([^']*)' \}", q)
        loai = re.search(r"mimeType = '([^']*)'", q)
        with self.khoa:
            return [{'id': i, **f} for i, f in self.tep.items()
                    if not f.get('trashed') and (not loai or f.get('mimeType') == loai.group(1))
                    and (not tt or (f.get('properties') or {}).get(tt.group(1)) == tt.group(2))]

    # ---- xem trong test
    def duong(self, i):
        out = []
        while i in self.tep:
            out.append(self.tep[i]['name'])
            i = self.tep[i]['parents'][0]
        return '/'.join(reversed(out))

    def cay(self):
        """{đường dẫn tên từ gốc My Drive: tệp kho được chép (thư mục: None)}."""
        ds = [(self.duong(i), f.get('ban_cua')) for i, f in self.tep.items()]
        assert len(ds) == len({d for d, _ in ds}), 'mục trùng'
        return dict(ds)


@pytest.fixture
def kho(tmp_path):
    return FileStore(tmp_path / 'kho')


def _tep(phien, kho, tmp_path, ten, noi_dung, len_drive=True):
    """File → kho tệp + bảng tep (+ dấu đã lên Drive, id kho_<6 ký tự sha>) → (id tep, sha256)."""
    f = tmp_path / 'nguon' / ten.replace('/', '_')
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(noi_dung)
    sha, co, _ = kho.import_file(f)
    if len_drive:
        kho.write_stamp(sha, f'kho_{sha[:6]}')
    t = phien.execute(select(M.FileRecord).where(M.FileRecord.sha256 == sha)).scalar_one_or_none()
    if t is None:
        t = M.FileRecord(sha256=sha, co=co)
        phien.add(t)
        phien.flush()
    return t.id, sha


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='bac_ninh/cam_ly', ten_tinh='Bắc Ninh', ten_xa='Cẩm Lý', ma_xa='07519')
    phien.add(db)
    phien.flush()
    return db


def _bao_cao(phien, kho, tmp_path, db, ten=TEN, ho_so=HO_SO, chua_len=(), drive=True):
    """Báo cáo như bo_chay.luu_bao_cao cất: xlsx + Thông báo + danh sách gói hồ sơ trong kho tệp, kiem["drive"] = cho."""
    goc = ten[:-5]
    tep_id, _ = _tep(phien, kho, tmp_path, ten, b'PK-' + ten.encode())
    tb_id, _ = _tep(phien, kho, tmp_path, f'{goc}.docx', b'docx-' + ten.encode())
    ds = [[d, _tep(phien, kho, tmp_path, f'{goc}/{d}', nd, d not in chua_len)[1], len(nd)] for d, nd in ho_so.items()]
    ds_id, _ = _tep(phien, kho, tmp_path, f'{goc}_ho_so.json', json.dumps(ds).encode())
    kiem = {'dong': 3, 'thong_bao': {'tep_id': tb_id, 'ten': TB}, 'xuat_ho_so': {'tep_id': ds_id, 'ten': f'{goc}_ho_so', 'so_tep': len(ds)}}
    if drive:
        kiem['drive'] = {'trang_thai': 'cho'}
    bc = M.Report(dia_ban_id=db.id, ten=ten, duong_dan=f'bao_cao_ocr/{ten}', tep_id=tep_id, kiem=kiem)
    phien.add(bc)
    phien.commit()
    return bc


def _chay(app_thu, dr, kho):
    return BGD.sync(app_thu.state.session_factory, lambda: dr, kho, in_ra=lambda s: None)


def _kiem(phien, bc):
    phien.expire_all()
    return phien.get(M.Report, bc.id).kiem


def _thu_muc():
    """Các thư mục phải có trên Drive cho báo cáo TEN (đường dẫn tên từ gốc My Drive → None)."""
    xa = 'Bàn giao tự động — Cẩm Lý'
    cay = {xa: None, f'{xa}/{GOC}': None, f'{xa}/{GOC}/{GOC}_ho_so': None}
    for d in HO_SO:
        cay[f'{xa}/{GOC}/{GOC}_ho_so/{d.rpartition("/")[0]}'] = None
    return cay


def test_bao_cao_moi_len_drive_ban_chep_xep_nhu_buoc_5(phien, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban)
    cu = _bao_cao(phien, kho, tmp_path, dia_ban, ten='BaoCao_ThuThap_OCR_cam_ly_18-11-2026_08h37.xlsx', drive=False)   # trước 24/11: không đưa
    dr = GiaDrive()
    assert _chay(app_thu, dr, kho) == {'xong': [bc.id], 'cho': [], 'loi': []}
    xa = 'Bàn giao tự động — Cẩm Lý'
    sha = {d: kho.drive_id(s) for d, s, _ in BGD.list_items(phien, kho, phien.get(M.Report, bc.id))}
    assert dr.cay() == {**_thu_muc(), f'{xa}/{GOC}/{TEN}': sha[TEN], f'{xa}/{GOC}/{TB}': sha[TB],
                        **{f'{xa}/{GOC}/{GOC}_ho_so/{d}': sha[f'{GOC}_ho_so/{d}'] for d in HO_SO}}
    goc = next(i for i, f in dr.tep.items() if f['name'] == xa)
    assert dr.tep[goc]['parents'] == ['my_drive'] and dr.tep[goc]['properties'] == {BGD.LOCALITY_PROPERTY: str(dia_ban.id)}
    d = _kiem(phien, bc)['drive']
    thu_muc = next(i for i, f in dr.tep.items() if f['name'] == GOC)
    assert (d['trang_thai'], d['id'], d['so_tep'], d['tong'], d['thieu']) == ('xong', thu_muc, 5, 5, [])
    assert d['co'] == len(b'PK-' + TEN.encode()) + len(b'docx-' + TEN.encode()) + sum(len(x) for x in HO_SO.values())
    assert 'drive' not in _kiem(phien, cu)
    n = dr.so_ghi
    assert _chay(app_thu, dr, kho) == {'xong': [], 'cho': [], 'loi': []} and dr.so_ghi == n       # xong rồi: không đụng Drive nữa


def test_tep_chua_len_drive_thi_cho_luot_sau(phien, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban, chua_len=('HS1/HS1-GT.pdf',))
    dr = GiaDrive()
    assert _chay(app_thu, dr, kho)['cho'] == [bc.id]
    d = _kiem(phien, bc)['drive']
    assert (d['trang_thai'], d['so_tep'], d['tong'], d['loi']) == ('cho', 4, 5, '') and d['id']
    assert BGD.emit(d)['url'] == f'https://drive.google.com/drive/folders/{d["id"]}'
    # timer banin-kho-drive đưa tệp lên → lượt sau chép nốt, không chép lại tệp đã có
    sha = next(s for p, s, _ in BGD.list_items(phien, kho, phien.get(M.Report, bc.id)) if p.endswith('HS1-GT.pdf'))
    kho.write_stamp(sha, f'kho_{sha[:6]}')
    assert _chay(app_thu, dr, kho)['xong'] == [bc.id]
    assert len([p for p, f in dr.cay().items() if f]) == 5 and _kiem(phien, bc)['drive']['id'] == d['id']


def test_cat_giua_chung_lam_tiep_khong_trung(phien, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban)
    dr = GiaDrive()
    dr.cat_sau = 7                               # gốc, thư mục báo cáo, 3 thư mục hồ sơ, 2 bản chép… rồi chết giữa lúc chép
    with pytest.raises(Cat):
        _chay(app_thu, dr, kho)
    assert _kiem(phien, bc)['drive'] == {'trang_thai': 'cho'}
    dr.cat_sau = None
    assert _chay(app_thu, dr, kho)['xong'] == [bc.id]
    assert len([p for p, f in dr.cay().items() if f]) == 5           # cay() kiểm không có mục trùng


def test_thu_muc_goc_doi_cho_doi_ten_van_dung(phien, app_thu, dia_ban, kho, tmp_path):
    dr = GiaDrive()
    _bao_cao(phien, kho, tmp_path, dia_ban, ho_so={})
    _chay(app_thu, dr, kho)
    goc = next(i for i, f in dr.tep.items() if (f.get('properties') or {}).get(BGD.LOCALITY_PROPERTY))
    dr.tep['ban_giao_cu'] = {'name': 'Cẩm Lý_Bàn giao', 'parents': ['my_drive'], 'mimeType': BGD.FOLDER_MIME}
    dr.tep[goc].update(parents=['ban_giao_cu'], name='Tự động')               # người dùng kéo vào thư mục bàn giao đã chia sẻ, đổi tên
    bc2 = _bao_cao(phien, kho, tmp_path, dia_ban, ten='BaoCao_ThuThap_OCR_cam_ly_25-11-2026_09h00.xlsx', ho_so={})
    assert _chay(app_thu, dr, kho)['xong'] == [bc2.id]
    assert 'Cẩm Lý_Bàn giao/Tự động/BaoCao_ThuThap_OCR_cam_ly_25-11-2026_09h00/BaoCao_ThuThap_OCR_cam_ly_25-11-2026_09h00.xlsx' in dr.cay()
    assert len([f for f in dr.tep.values() if (f.get('properties') or {}).get(BGD.LOCALITY_PROPERTY)]) == 1


def test_tep_mat_khoi_kho_ghi_thieu_khong_cho_mai(phien, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban, chua_len=('HS 2/HS 2-GCN.pdf',))
    sha = next(s for p, s, _ in BGD.list_items(phien, kho, phien.get(M.Report, bc.id)) if p.endswith('HS 2-GCN.pdf'))
    kho.path_of(sha).unlink()                      # không còn trên đĩa, chưa từng lên Drive
    dr = GiaDrive()
    assert _chay(app_thu, dr, kho)['xong'] == [bc.id]
    d = _kiem(phien, bc)['drive']
    assert (d['so_tep'], d['tong'], d['thieu']) == (4, 5, [f'{GOC}_ho_so/HS 2/HS 2-GCN.pdf']) and BGD.emit(d)['so_thieu'] == 1


def test_drive_loi_giu_cho_ghi_cau(phien, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban)
    dr = GiaDrive()
    dr.loi = RuntimeError('Drive không phản hồi')
    kq = _chay(app_thu, dr, kho)
    assert kq['cho'] == [bc.id] and 'Drive không phản hồi' in kq['loi'][0]
    assert _kiem(phien, bc)['drive'] == {'trang_thai': 'cho', 'loi': 'RuntimeError: Drive không phản hồi'}
    dr.loi = None
    assert _chay(app_thu, dr, kho)['xong'] == [bc.id] and _kiem(phien, bc)['drive']['trang_thai'] == 'xong'


def test_api_trang_thai_tung_bao_cao(phien, may_khach, vao, app_thu, dia_ban, kho, tmp_path):
    bc = _bao_cao(phien, kho, tmp_path, dia_ban, chua_len=('HS1/HS1-GT.pdf',))
    cu = _bao_cao(phien, kho, tmp_path, dia_ban, ten='BaoCao_ThuThap_OCR_cam_ly_18-11-2026_08h37.xlsx', ho_so={}, drive=False)
    xem = vao('x@gmail.com', quyen={dia_ban.id: 'xem'})
    duong = f'/api/v1/dia-ban/{dia_ban.id}/ban-giao-drive'
    assert may_khach.get(duong, headers=xem).json() == {
        'bat': False, 'bao_cao': {str(bc.id): {'trang_thai': 'cho', 'url': None, 'so_tep': None, 'tong': None, 'so_thieu': 0, 'loi': ''}}}
    _chay(app_thu, GiaDrive(), kho)
    d = may_khach.get(duong, headers=xem).json()['bao_cao']
    assert list(d) == [str(bc.id)] and str(cu.id) not in d
    assert (d[str(bc.id)]['trang_thai'], d[str(bc.id)]['so_tep'], d[str(bc.id)]['tong']) == ('cho', 4, 5)
    assert d[str(bc.id)]['url'].startswith('https://drive.google.com/drive/folders/')
    assert may_khach.get(duong, headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.get(duong).status_code == 401


@pytest.mark.chi_python('đặt app.state.drive_store')
def test_api_bat_khi_may_chu_noi_drive(may_khach, vao, app_thu, dia_ban, monkeypatch):
    monkeypatch.setattr(app_thu.state, 'drive_store', lambda: GiaDrive(), raising=False)
    r = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/ban-giao-drive', headers=vao('x@gmail.com', quyen={dia_ban.id: 'xem'}))
    assert r.json() == {'bat': True, 'bao_cao': {}}
