"""Kho tệp có Drive giữ bản gốc (trung_tam/kho_drive.py, trung_tam/kho_tep.py): đĩa là bộ đệm. Drive thay bằng bản giả giữ file trong bộ
nhớ, hiểu đúng mấy câu hỏi mà mã gửi (tìm thư mục theo thuộc tính, liệt kê con của một thư mục)."""

import hashlib
import importlib.util
import os
import re
import time
from pathlib import Path

import pytest

from trung_tam import kho_drive as KD
from trung_tam import kho_tep as KT
from trung_tam.cau_hinh import Config

ROOT = Path(__file__).resolve().parents[2]
THU_MUC = 'application/vnd.google-apps.folder'
TEN_CU, TEN_MOI = 'Bá Nin — sao lưu máy chủ', 'Bá Nin — hệ thống (không sửa)'


class GiaDrive:
    def __init__(self):
        self.tep = {}                 # id → {name, parents, mimeType, properties, du_lieu}
        self.so_tai_len = 0
        self.so_tai_ve = 0
        self.hong = False

    def _id(self):
        return f'id{len(self.tep) + 1}'

    def files_list(self, q, fields=None, order_by=None, page_size=1000):
        if self.hong:
            raise ConnectionError('Drive không trả lời')
        out = []
        loai = re.search(r"mimeType = '([^']*)'", q)
        tt = re.search(r"properties has \{ key='([^']+)' and value='([^']*)' \}", q)
        cha = re.search(r"'([^']+)' in parents", q)
        assert 'name =' not in q                      # thư mục hệ thống không bao giờ tìm theo tên
        for i, f in self.tep.items():
            if f.get('trashed') or (loai and f.get('mimeType') != loai.group(1)) or (cha and cha.group(1) not in f.get('parents', ())):
                continue
            if tt and (f.get('properties') or {}).get(tt.group(1)) != tt.group(2):
                continue
            out.append({'id': i, 'name': f['name'], 'parents': list(f.get('parents') or ['my_drive']), 'sha256Checksum': f.get('sha')})
        return out

    def update(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=None):
        self.tep[file_id].update(metadata or {})
        return {'id': file_id}

    def thu_muc(self):
        return {i: f['name'] for i, f in self.tep.items() if f.get('mimeType') == THU_MUC and not f.get('trashed')}

    def create(self, meta, fields=None):
        i = self._id()
        self.tep[i] = dict(meta)
        return {'id': i}

    def upload(self, source, meta, mime=None, fields=None):
        du_lieu = Path(source).read_bytes()
        i = self._id()
        self.tep[i] = {**meta, 'du_lieu': du_lieu, 'sha': hashlib.sha256(du_lieu).hexdigest()}
        self.so_tai_len += 1
        return {'id': i, 'sha256Checksum': self.tep[i]['sha']}

    def download(self, file_id, destination, expected_sha256=None):
        if self.hong:
            raise ConnectionError('Drive không trả lời')
        du_lieu = self.tep[file_id]['du_lieu']
        if expected_sha256 and hashlib.sha256(du_lieu).hexdigest() != expected_sha256:
            raise ValueError('lệch sha256')
        Path(destination).write_bytes(du_lieu)
        self.so_tai_ve += 1
        return expected_sha256


def _nap(kho, noi_dung, tmp_path, ten='a.pdf'):
    f = tmp_path / ten
    f.write_bytes(noi_dung)
    return kho.import_file(f)[0]


def _he_thong(dr, ten=TEN_CU):
    """Thư mục hệ thống như trên Drive thật → (id gốc, id kho_tep)."""
    goc = dr.create({'name': ten, 'mimeType': THU_MUC, 'properties': {'banin_sao_luu': '1'}})['id']
    return goc, [dr.create({'name': t, 'mimeType': THU_MUC, 'parents': [goc], 'properties': {'banin_sao_luu': '1'}})['id']
                 for t in ('csdl', 'kho_tep')][1]


def _vh():
    spec = importlib.util.spec_from_file_location('van_hanh', ROOT / 'trung_tam' / 'trien_khai' / 'van_hanh.py')
    vh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vh)
    return vh


def _cu_di(kho, sha, giay):
    p = kho.path_of(sha)
    t = time.time() - giay
    os.utime(p, (t, t))


def test_dong_bo_dua_len_ghi_dau_roi_don_va_tai_ve_khi_mo(tmp_path):
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 1000, tmp_path, 'a')
    b = _nap(kho, b'B' * 1000, tmp_path, 'b')
    assert kho.drive_id(a) is None and kho.has_file(a)

    kq = KD.sync(kho, lambda: dr, cap_byte=10_000)
    assert (kq['chua_len'], kq['tai_len'], kq['xoa_khoi_dia'], kq['loi']) == (2, 2, 0, [])
    assert kho.drive_id(a) and kho.drive_id(b)
    assert KD.sync(kho, lambda: dr, cap_byte=10_000)['chua_len'] == 0          # lượt sau không tải lại
    assert dr.so_tai_len == 2

    # quá trần: chỉ tệp lâu không dùng (quá 1 ngày) bị xóa khỏi đĩa, cũ nhất trước, tới khi ≤ 90 % trần
    _cu_di(kho, a, 3 * 86400)
    _cu_di(kho, b, 2 * 86400)
    kq = KD.sync(kho, lambda: dr, cap_byte=1500)
    assert kq['xoa_khoi_dia'] == 1 and not kho.path_of(a).is_file() and kho.path_of(b).is_file()

    # tệp đã bị dọn: co() vẫn có, mo() tải về đúng chỗ cũ, kiểm sha256
    assert kho.has_file(a)
    p = kho.open_file(a)
    assert p == kho.path_of(a) and p.read_bytes() == b'A' * 1000 and dr.so_tai_ve == 1
    assert not [x for x in p.parent.iterdir() if x.name.startswith('.tai_')]           # thư mục tải tạm đã dọn


def test_khong_xoa_tep_chua_len_drive_hay_vua_dung(tmp_path):
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 1000, tmp_path, 'a')
    b = _nap(kho, b'B' * 1000, tmp_path, 'b')
    _cu_di(kho, a, 3 * 86400)
    # a chưa có dấu (Drive hỏng lượt này) → không bị xóa dù quá trần
    dr.hong = True
    tren_dia = KD.file_on_disk(kho)
    assert KD.clean_cache(kho, tren_dia, 500)[0] == 0
    dr.hong = False
    KD.sync(kho, lambda: dr, cap_byte=0)                                       # trần 0 = không dọn
    # b vừa dùng (giờ sửa mới) → giữ; a cũ → xóa
    so, _, _ = KD.clean_cache(kho, KD.file_on_disk(kho), 500)
    assert so == 1 and kho.path_of(b).is_file() and not kho.path_of(a).is_file()


def test_tep_co_san_tren_drive_chi_ghi_dau_khong_tai_lai(tmp_path):
    """Tệp có từ trước khi bật: bản sao lưu đêm đã đưa lên cùng thư mục — chỉ ghi dấu. Tệp Drive lệch nội dung thì không tính."""
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 10, tmp_path, 'a')
    b = _nap(kho, b'B' * 10, tmp_path, 'b')
    _, tm = _he_thong(dr)
    dr.upload(kho.path_of(a), {'name': a, 'parents': [tm]})
    dr.tep['hong'] = {'name': b, 'parents': [tm], 'sha': '0' * 64, 'du_lieu': b'x'}   # tên đúng mà nội dung lệch
    dr.so_tai_len = 0
    kq = KD.sync(kho, lambda: dr, cap_byte=0)
    assert (kq['co_san_tren_drive'], kq['tai_len']) == (1, 1) and dr.so_tai_len == 1
    assert kho.drive_id(b) != 'hong'


def test_drive_hong_luc_mo_tep_da_don_bao_khong_co_tep(tmp_path):
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path)
    KD.sync(kho, lambda: dr, cap_byte=0)
    kho.path_of(a).unlink()
    dr.hong = True
    with pytest.raises(KT.NoFile) as e:             # các tuyến đang bắt NoFile → 404 / câu báo, không 500
        kho.open_file(a)
    assert isinstance(e.value, KT.CannotDownloadFile)
    # kho không có Drive (máy dev, lệnh trên máy chủ): dấu không làm tệp "có"
    kho_tron = KT.FileStore(tmp_path / 'kho')
    assert not kho_tron.has_file(a)
    with pytest.raises(KT.NoFile):
        kho_tron.open_file(a)


def test_mo_dat_lai_gio_sua_cho_thu_tu_don(tmp_path):
    kho = KT.FileStore(tmp_path / 'kho')
    a = _nap(kho, b'A', tmp_path)
    _cu_di(kho, a, 2 * 86400)
    kho.open_file(a)
    assert time.time() - kho.path_of(a).stat().st_mtime < 60


def test_danh_dau_lai_tu_drive(tmp_path):
    """Dựng lại máy chủ: CSDL khôi phục, kho trên đĩa trống — ghi dấu từ Drive rồi tệp tải về khi mở."""
    dr = GiaDrive()
    cu = KT.FileStore(tmp_path / 'cu', drive=lambda: dr)
    a = _nap(cu, b'noi dung', tmp_path)
    KD.sync(cu, lambda: dr, cap_byte=0)
    moi = KT.FileStore(tmp_path / 'moi', drive=lambda: dr)
    assert not moi.has_file(a)
    assert KD.remark(moi, lambda: dr) == (1, 1)
    assert moi.has_file(a) and moi.open_file(a).read_bytes() == b'noi dung'


def test_tep_tren_dia_bo_dau_va_tep_tam(tmp_path):
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path)
    KD.sync(kho, lambda: dr, cap_byte=0)
    (kho.path_of(a).parent / '.tai_x').mkdir()
    (kho.path_of(a).parent / '.tai_x' / a).write_bytes(b'A')
    (kho.path_of(a).parent / 'abc.tam').write_bytes(b'')
    assert list(KD.file_on_disk(kho)) == [a]


def test_cau_hinh_va_tao_kho(monkeypatch, tmp_path):
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x@127.0.0.1:1/x')
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(tmp_path / 'kho'))
    monkeypatch.delenv('TRUNG_TAM_KHO_DRIVE_TOKEN', raising=False)
    monkeypatch.setattr('trung_tam.cau_hinh.read_env', lambda tep=None: {})
    ch = Config.from_env()
    assert ch.file_store_cap_gb == 20 and KD.create_store(ch).drive is None
    monkeypatch.setenv('TRUNG_TAM_KHO_DRIVE_TOKEN', str(tmp_path / 'khong_co.json'))   # token đọc lúc dùng, không lúc dựng
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP_TRAN_GB', '5')
    ch = Config.from_env()
    assert ch.file_store_cap_gb == 5 and KD.create_store(ch).drive is not None


def test_van_hanh_cung_ten_thu_muc_va_dau(tmp_path):
    """van_hanh.py chạy riêng (không import trung_tam) — tên thư mục Drive và chỗ đặt dấu phải khớp hai bên."""
    vh = _vh()
    assert (vh.ROOT_NAME, vh.STAMP_FOLDER, vh.DRIVE_TOUCH_HOURS, vh.SYSTEM_CHILD) == (KD.ROOT_NAME, KT.STAMP_FOLDER, KD.HOURLY_TOUCH, KD.SYSTEM_CHILD)
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path, 'a')
    b = _nap(kho, b'B', tmp_path, 'b')
    _cu_di(kho, a, 2 * 3600)
    _cu_di(kho, b, 2 * 3600)
    assert vh.not_on_drive(kho.root) == 2
    KD.sync(kho, lambda: dr, cap_byte=0)
    assert vh.not_on_drive(kho.root) == 0
    assert sorted(vh.store_file(kho.root)) == sorted([a, b])                      # sao lưu đêm không lẫn dấu vào kho


# ------------------------------------------------------------------------------------------------------------ thư mục hệ thống (22/11/2026)
@pytest.mark.parametrize('ten', [TEN_CU, TEN_MOI, 'Người dùng tự đặt'])
def test_thu_muc_he_thong_ten_nao_cung_tim_thay_khong_tao_cai_thu_hai(ten):
    """Nơi giữ bản gốc kho tệp: tên cũ, tên mới, tên người dùng đặt — kho_drive và van_hanh (bản cài riêng) đều dùng đúng thư mục đó."""
    dr, vh = GiaDrive(), _vh()
    goc, kho = _he_thong(dr, ten)
    truoc = dr.thu_muc()
    assert KD.store_folder(dr) == kho
    assert vh.folders(dr) == vh.folders(dr, create=False) == (goc, 'id2', kho)
    assert dr.thu_muc() == truoc
    # đổi tên bằng lệnh: tại chỗ, giữ ID, thư mục con nguyên vẹn; --thu không đổi; chạy lại không đổi gì
    assert KD.rename_system(dr, thu=True) == {'id': goc, 'ten_cu': ten, 'ten_moi': TEN_MOI, 'da_doi': False} and dr.thu_muc() == truoc
    assert KD.rename_system(dr)['da_doi'] is (ten != TEN_MOI)
    assert dr.thu_muc() == {**truoc, goc: TEN_MOI}
    assert KD.rename_system(dr)['da_doi'] is False
    assert KD.store_folder(dr) == kho and vh.folders(dr) == (goc, 'id2', kho)


def test_chua_co_thu_muc_he_thong_thi_tao_mot_lan_dung_chung():
    dr, vh = GiaDrive(), _vh()
    assert vh.folders(dr, create=False) == (None, None, None) and dr.thu_muc() == {}
    kho = KD.store_folder(dr)
    goc, csdl, kho2 = vh.folders(dr)
    assert kho2 == kho and dr.thu_muc() == {goc: TEN_MOI, kho: 'kho_tep', csdl: 'csdl'}
    dr = GiaDrive()
    _, _, kho = vh.folders(dr)
    assert KD.store_folder(dr) == kho and len(dr.thu_muc()) == 3


@pytest.mark.parametrize('ten', [(TEN_CU, TEN_MOI), (TEN_CU, TEN_CU), (TEN_MOI, 'Tên lạ')])
def test_hai_thu_muc_he_thong_thi_dung_bao_khong_chon_bua(ten, tmp_path):
    dr, vh = GiaDrive(), _vh()
    for t in ten:
        _he_thong(dr, t)
    truoc = dr.thu_muc()
    for goi in (lambda: KD.store_folder(dr), lambda: KD.rename_system(dr), lambda: vh.folders(dr), lambda: vh.folders(dr, create=False)):
        with pytest.raises(Exception, match='2 thư mục hệ thống'):
            goi()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path)
    with pytest.raises(KD.SystemFolderError):
        KD.sync(kho, lambda: dr, cap_byte=0)
    assert dr.thu_muc() == truoc and dr.so_tai_len == 0 and kho.path_of(a).is_file()      # không tạo, không tải lên, không dọn gì


def test_thu_muc_con_he_thong_bi_doi_ten_thi_dung_khong_tao_kho_moi():
    dr, vh = GiaDrive(), _vh()
    _, kho = _he_thong(dr)
    dr.tep[kho]['name'] = 'kho cũ'
    for goi in (lambda: KD.store_folder(dr), lambda: vh.folders(dr)):
        with pytest.raises(Exception, match='thư mục lạ'):
            goi()
    with pytest.raises(KD.SystemFolderError, match='không có thư mục con'):
        KD.rename_system(dr)
    assert len(dr.thu_muc()) == 3


def test_lenh_doi_ten_he_thong_chan_khi_INSTALLED_OPS_SCRIPT_la_ban_cu(monkeypatch, tmp_path, capsys):
    """Bản van_hanh.py ở /opt/banin chỉ tìm theo tên cũ: đổi tên rồi lượt sao lưu kế tiếp sẽ tạo thư mục thứ hai → lệnh dừng."""
    dr = GiaDrive()
    goc, _ = _he_thong(dr)
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x@127.0.0.1:1/x')
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(tmp_path / 'kho'))
    monkeypatch.setenv('TRUNG_TAM_KHO_DRIVE_TOKEN', str(tmp_path / 't.json'))
    monkeypatch.setattr('trung_tam.cau_hinh.read_env', lambda tep=None: {})
    monkeypatch.setattr(KD, 'create_drive', lambda tep: lambda: dr)
    vh = tmp_path / 'van_hanh.py'
    vh.write_text(f"ROOT_NAME = '{TEN_CU}'", encoding='utf-8')
    monkeypatch.setattr(KD, 'INSTALLED_OPS_SCRIPT', vh)
    with pytest.raises(SystemExit, match='bản cũ'):
        KD.main(['doi-ten-he-thong'])
    assert dr.thu_muc()[goc] == TEN_CU
    assert KD.main(['doi-ten-he-thong', '--thu']) == 0 and dr.thu_muc()[goc] == TEN_CU
    vh.write_bytes((ROOT / 'trung_tam' / 'trien_khai' / 'van_hanh.py').read_bytes())
    assert KD.main(['doi-ten-he-thong']) == 0 and dr.thu_muc()[goc] == TEN_MOI
    assert '"da_doi": true' in capsys.readouterr().out
    # chỉ chạy tay: không script triển khai / dịch vụ nào gọi lệnh này
    for f in (ROOT / 'trung_tam' / 'trien_khai').iterdir():
        assert not f.is_file() or 'doi-ten-he-thong' not in f.read_text(encoding='utf-8', errors='replace'), f.name


# ------------------------------------------------------------------------------------------------------------ giữ việc còn dở (18/11/2026)
def test_don_da_xong_chi_xoa_tep_da_len_drive_khong_giu_va_lau_khong_mo(tmp_path):
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    giu = _nap(kho, b'G' * 100, tmp_path, 'g')            # việc còn dở
    xong = _nap(kho, b'X' * 100, tmp_path, 'x')           # việc đã xong, lâu không mở
    moi_mo = _nap(kho, b'M' * 100, tmp_path, 'm')         # việc đã xong nhưng vừa mở
    chua_len = _nap(kho, b'C' * 100, tmp_path, 'c')       # chưa lên Drive
    KD.sync(kho, lambda: dr, cap_byte=0)
    kho.stamp_path(chua_len).unlink()
    for sha in (giu, xong, chua_len):
        _cu_di(kho, sha, 3 * 86400)

    # tệp chưa có dấu "đã lên Drive" không bao giờ bị xóa
    so, _, con = KD.clean_done(kho, KD.file_on_disk(kho), {giu})
    assert so == 1 and chua_len in con and not kho.path_of(xong).is_file()

    kho.open_file(xong)                                                       # mở lại (tải về từ Drive) rồi để lâu không mở
    _cu_di(kho, xong, 3 * 86400)
    kq = KD.sync(kho, lambda: dr, cap_byte=0, keep={giu})          # trần 0 = không dọn theo trần; dọn việc xong vẫn chạy
    assert (kq['chua_len'], kq['co_san_tren_drive']) == (1, 1)         # chua_len ghi lại dấu lượt này
    assert (kq['xoa_da_xong'], kq['byte_xoa_da_xong'], kq['can_giu']) == (2, 200, 1)
    assert not kho.path_of(xong).is_file() and not kho.path_of(chua_len).is_file()
    assert kho.path_of(giu).is_file() and kho.path_of(moi_mo).is_file()
    assert kho.open_file(xong).read_bytes() == b'X' * 100

    # không đọc được CSDL (giu=None): chỉ dọn theo trần như trước
    _cu_di(kho, xong, 3 * 86400)
    assert KD.sync(kho, lambda: dr, cap_byte=0)['xoa_da_xong'] == 0 and kho.path_of(xong).is_file()


def test_tep_can_giu_theo_trang_thai_ho_so(phien):
    from datetime import date

    from trung_tam import mo_hinh as M
    db = M.Locality(ma='tinh_t/xa_giu', ten_tinh='T', ten_xa='Giữ')
    nd = M.User(email='giu@vi.du')
    phien.add_all([db, nd])
    phien.flush()
    po = M.OcrSession(dia_ban_id=db.id, ma='ocr_thu')
    phien.add(po)
    phien.flush()
    tep = {}
    for ten in ('pdf_a', 'pdf_b', 'pdf_c', 'pdf_d', 'quet_b', 'quet_e', 'tn_cho', 'tn_xong', 'don_luu', 'don_chuyen', 'don_mo', 'bao_cao'):
        t = M.FileRecord(sha256=hashlib.sha256(ten.encode()).hexdigest(), co=10)
        phien.add(t)
        phien.flush()
        tep[ten] = t
    # hồ sơ OCR: A còn dòng Chưa kiểm, B kiểm xong (Đã kiểm + Loại bỏ), C chưa có dòng nào, D chỉ có dòng Loại bỏ
    for ma in 'ABCD':
        hs = M.Dossier(phien_ocr_id=po.id, ma=ma)
        phien.add(hs)
        phien.flush()
        phien.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - GCN.pdf', tep_id=tep[f'pdf_{ma.lower()}'].id))
    for ma_dong, ma, tt in (('A#1', 'A', 'Đã kiểm'), ('A#2', 'A', 'Chưa kiểm'), ('B#1', 'B', 'Đã kiểm'), ('B#2', 'B', 'Loại bỏ'),
                            ('D#1', 'D', 'Loại bỏ')):
        phien.add(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=ma_dong, ma_ho_so=ma, trang_thai=tt))
    # bản quét: B đã OCR; E chưa; bản quét đã OCR nhưng cùng nội dung với PDF của A (còn dở) → vẫn giữ
    phien.add_all([M.ScannedDossier(dia_ban_id=db.id, don_vi='Thôn A', duong='B/B - GCN.pdf', tep_id=tep['quet_b'].id),
                   M.ScannedDossier(dia_ban_id=db.id, don_vi='Thôn A', duong='E/E - GCN.pdf', tep_id=tep['quet_e'].id),
                   M.ScannedDossier(dia_ban_id=db.id, don_vi='Thôn A', duong='B/B - GT.pdf', tep_id=tep['pdf_a'].id)])
    for tt, ten in (('cho_chuyen', 'tn_cho'), ('da_chuyen', 'tn_xong')):
        tn = M.IntakeDossier(dia_ban_id=db.id, ngay=date(2026, 11, 18), thon='Thôn A', trang_thai=tt)
        phien.add(tn)
        phien.flush()
        phien.add(M.IntakePage(ho_so_id=tn.id, loai='GCN', stt=1, tep_id=tep[ten].id, rong=10, cao=10))
    for tt, ten in (('da_luu', 'don_luu'), ('da_chuyen', 'don_chuyen')):
        phien.add(M.RegistrationForm(dia_ban_id=db.id, ma_khach=ten, ma='X 1', khoa_ma='X1', thon='Thôn A', ngay_luu=date(2026, 11, 18),
                            trang_thai=tt, nguon='may_tinh', tep_don_id=tep[ten].id))
    phien.add(M.OpenForm(dia_ban_id=db.id, nguoi_dung_id=nd.id, anh={'truoc': {'tep_id': tep['don_mo'].id, 'sha256': 'x'}}))
    phien.flush()

    giu = KD.file_to_keep(phien.connection())
    mong = {tep[t].sha256 for t in ('pdf_a', 'pdf_c', 'quet_e', 'tn_cho', 'don_luu', 'don_mo')}
    khong = {tep[t].sha256 for t in ('pdf_b', 'pdf_d', 'quet_b', 'tn_xong', 'don_chuyen', 'bao_cao')}
    assert mong <= giu and not (khong & giu)


# ------------------------------------------------------------------------------------------------------------ dấu chết (#1078)
def _dau_chet_gia(tmp_path):
    """Kho giả: 1 dấu sống, 1 dấu chết còn tệp trên đĩa, 1 dấu chết chỉ còn dấu, 1 dấu lệch id, 1 dấu không hợp lệ."""
    dr = GiaDrive()
    kho = KT.FileStore(tmp_path / 'kho', drive=lambda: dr)
    song = _nap(kho, b'S' * 10, tmp_path, 's')
    chet_dia = _nap(kho, b'C' * 10, tmp_path, 'c')
    lech = _nap(kho, b'L' * 10, tmp_path, 'l')
    KD.deploy(kho, lambda: dr, KD.not_uploaded(kho, KD.file_on_disk(kho)), count=1)   # cả ba lên Drive tuần tự (Drive giả cấp id theo số tệp)
    # bản Drive của chet_dia bị xóa mất (sự cố #1078); dấu vẫn còn, tệp trên đĩa vẫn còn
    del dr.tep[kho.drive_id(chet_dia)]
    chi_dau = hashlib.sha256(b'chi con dau').hexdigest()           # tệp đã rời đĩa, bản Drive cũng mất: chỉ còn dấu chết
    kho.write_stamp(chi_dau, 'id-da-mat')
    id_lech_cu = kho.drive_id(lech)
    kho.write_stamp(lech, 'id-cu-da-mat')                              # Drive còn đúng nội dung nhưng dấu trỏ id cũ
    hong = kho.root / KT.STAMP_FOLDER / 'zz' / 'zz' / 'khong-phai-sha'
    hong.parent.mkdir(parents=True, exist_ok=True)
    hong.write_text('id-nao-do', encoding='ascii')
    return dr, kho, {'song': song, 'chet_dia': chet_dia, 'chi_dau': chi_dau, 'lech': lech, 'id_lech_cu': id_lech_cu, 'hong': hong}


def test_don_dau_chet_mac_dinh_chi_liet_ke_khong_xoa_khong_ghi(tmp_path):
    dr, kho, x = _dau_chet_gia(tmp_path)
    truoc_drive, truoc_dau = dict(dr.tep), {p: p.read_bytes() for p in (kho.root / KT.STAMP_FOLDER).rglob('*') if p.is_file()}
    kq = KD.clean_dead_stamp(kho, lambda: dr)
    assert kq['che_do'] == 'thu' and kq['da_xoa'] == 0 and kq['sao_luu'] is None
    assert (kq['tong_dau'], kq['dau_song'], kq['dau_chet'], kq['dau_chet_lech_id']) == (4, 1, 3, 1)
    assert (kq['dau_chet_con_tep_tren_dia'], kq['dau_chet_chi_con_dau'], kq['dau_khong_hop_le']) == (2, 1, 1)
    assert kq['danh_sach_dau_chet'] == sorted([x['chet_dia'], x['chi_dau'], x['lech']])
    assert kq['cau_xac_nhan'] == 'XOA 3 DAU CHET'
    # chạy thử không ghi gì: dấu, tệp dữ liệu, Drive nguyên vẹn; không sinh tệp sao lưu
    assert dr.tep == truoc_drive
    assert {p: p.read_bytes() for p in (kho.root / KT.STAMP_FOLDER).rglob('*') if p.is_file()} == truoc_dau
    assert not list(kho.root.glob('*.tar.gz')) and kho.path_of(x['chet_dia']).is_file()


def test_don_dau_chet_xoa_can_co_va_xac_nhan_dung_so_sao_luu_truoc(tmp_path):
    import tarfile
    dr, kho, x = _dau_chet_gia(tmp_path)
    # --xoa mà xác nhận sai / thiếu số: dừng, không xóa, không sao lưu
    for xac_nhan in ('', 'XOA DAU CHET', 'XOA 2 DAU CHET', 'xoa 3 dau chet'):
        with pytest.raises(KD.SystemFolderError, match='Chưa xóa gì'):
            KD.clean_dead_stamp(kho, lambda: dr, delete=True, confirm=xac_nhan)
    assert all(kho.stamp_path(x[k]).is_file() for k in ('song', 'chet_dia', 'chi_dau', 'lech'))
    assert not list(kho.root.glob('*.tar.gz'))

    kq = KD.clean_dead_stamp(kho, lambda: dr, delete=True, confirm='XOA 3 DAU CHET')
    assert kq['da_xoa'] == 3
    assert kho.stamp_path(x['song']).is_file() and x['hong'].is_file()               # dấu sống + dấu không hợp lệ: không đụng
    assert not any(kho.stamp_path(x[k]).is_file() for k in ('chet_dia', 'chi_dau', 'lech'))
    assert kho.path_of(x['chet_dia']).is_file() and kho.path_of(x['lech']).is_file()   # tệp dữ liệu không bao giờ bị xóa
    # bản sao .drive/ có trước khi xóa: chứa đủ mọi dấu lúc liệt kê, kể cả dấu vừa xóa
    sao_luu = Path(kq['sao_luu'])
    assert sao_luu.parent == kho.root and sao_luu.name.startswith('.drive-sao-luu-')
    with tarfile.open(sao_luu, 'r:gz') as tar:
        ten = {Path(m.name).name for m in tar.getmembers() if m.isfile()}
    assert {x['song'], x['chet_dia'], x['chi_dau'], x['lech'], 'khong-phai-sha'} <= ten
    # lượt sau: không còn dấu chết; xóa nữa cũng không xóa gì, không sinh bản sao thứ hai
    kq2 = KD.clean_dead_stamp(kho, lambda: dr, delete=True, confirm='XOA 0 DAU CHET')
    assert (kq2['dau_chet'], kq2['da_xoa'], kq2['sao_luu']) == (0, 0, None)
    assert len(list(kho.root.glob('*.tar.gz'))) == 1


def test_don_dau_chet_sau_xoa_dong_bo_tai_lai_va_ghi_dau_moi(tmp_path):
    """Mục đích của việc dọn: tệp còn trên đĩa mà dấu chết được dong-bo tải lại; dấu lệch id được ghi lại id đang có."""
    dr, kho, x = _dau_chet_gia(tmp_path)
    KD.clean_dead_stamp(kho, lambda: dr, delete=True, confirm='XOA 3 DAU CHET')
    tai_truoc = dr.so_tai_len
    kq = KD.sync(kho, lambda: dr, cap_byte=0)
    assert kq['tai_len'] == 1 and dr.so_tai_len == tai_truoc + 1              # chỉ chet_dia phải tải lại
    assert kq['co_san_tren_drive'] == 1 and kho.drive_id(x['lech']) == x['id_lech_cu']
    assert kho.drive_id(x['chet_dia']) and kho.drive_id(x['chi_dau']) is None  # chi_dau: mất thật, không còn dấu dối
    assert KD.clean_dead_stamp(kho, lambda: dr)['dau_chet'] == 0


def test_don_dau_chet_drive_trong_hoac_thieu_thu_muc_thi_dung_khong_tao(tmp_path):
    # thư mục kho_tep trên Drive rỗng mà đĩa có dấu: nghi sai tài khoản/thư mục — dừng kể cả khi có --xoa + xác nhận
    dr, kho, x = _dau_chet_gia(tmp_path)
    _, tm = _he_thong(dr)
    for i in [i for i, f in dr.tep.items() if tm in (f.get('parents') or ())]:
        del dr.tep[i]
    # _he_thong tạo hệ thống thứ hai -> dùng Drive riêng cho ca rỗng
    dr2 = GiaDrive()
    _he_thong(dr2)
    with pytest.raises(KD.SystemFolderError, match='0 tệp'):
        KD.clean_dead_stamp(kho, lambda: dr2, delete=True, confirm='XOA 4 DAU CHET')
    assert all(kho.stamp_path(x[k]).is_file() for k in ('song', 'chet_dia', 'chi_dau', 'lech'))
    # chưa có thư mục hệ thống: dừng, không tự tạo thư mục trên Drive (khác dong-bo/danh-dau-lai)
    dr3 = GiaDrive()
    with pytest.raises(KD.SystemFolderError, match='chưa có thư mục hệ thống'):
        KD.clean_dead_stamp(kho, lambda: dr3)
    assert dr3.tep == {}


def test_don_dau_chet_sao_luu_da_ton_tai_thi_khong_xoa(tmp_path):
    dr, kho, x = _dau_chet_gia(tmp_path)
    dich = tmp_path / 'sao-luu.tar.gz'
    dich.write_bytes(b'ban sao cu')
    with pytest.raises(KD.SystemFolderError, match='đã tồn tại'):
        KD.clean_dead_stamp(kho, lambda: dr, delete=True, confirm='XOA 3 DAU CHET', backup=dich)
    assert dich.read_bytes() == b'ban sao cu'                                  # không ghi đè bản sao cũ
    assert all(kho.stamp_path(x[k]).is_file() for k in ('chet_dia', 'chi_dau', 'lech'))
    # chạy thử kèm --sao-luu: chỉ sao lưu, vẫn không xóa
    dich2 = tmp_path / 'sao-luu-thu.tar.gz'
    kq = KD.clean_dead_stamp(kho, lambda: dr, backup=dich2)
    assert kq['sao_luu'] == str(dich2) and dich2.is_file() and kq['da_xoa'] == 0
    assert all(kho.stamp_path(x[k]).is_file() for k in ('chet_dia', 'chi_dau', 'lech'))


def test_lenh_don_dau_chet_mac_dinh_thu_xoa_can_xac_nhan(monkeypatch, tmp_path, capsys):
    import json
    dr, kho, x = _dau_chet_gia(tmp_path)
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x@127.0.0.1:1/x')
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(kho.root))
    monkeypatch.setenv('TRUNG_TAM_KHO_DRIVE_TOKEN', str(tmp_path / 't.json'))
    monkeypatch.setattr('trung_tam.cau_hinh.read_env', lambda tep=None: {})
    monkeypatch.setattr(KD, 'create_drive', lambda tep: lambda: dr)
    assert KD.main(['don-dau-chet']) == 0
    kq = json.loads(capsys.readouterr().out)
    assert (kq['che_do'], kq['dau_chet'], kq['da_xoa']) == ('thu', 3, 0)
    assert kho.stamp_path(x['chet_dia']).is_file()
    with pytest.raises(SystemExit, match='Chưa xóa gì'):
        KD.main(['don-dau-chet', '--xoa'])
    assert kho.stamp_path(x['chet_dia']).is_file()
    assert KD.main(['don-dau-chet', '--xoa', '--xac-nhan', 'XOA 3 DAU CHET']) == 0
    kq = json.loads(capsys.readouterr().out)
    assert (kq['che_do'], kq['da_xoa']) == ('xoa', 3) and Path(kq['sao_luu']).is_file()
    assert not kho.stamp_path(x['chet_dia']).is_file() and kho.path_of(x['chet_dia']).is_file()
