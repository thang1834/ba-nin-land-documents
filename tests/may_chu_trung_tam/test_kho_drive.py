"""Kho tệp có Drive giữ bản gốc (trung_tam/kho_drive.py, trung_tam/kho_tep.py): đĩa là bộ đệm. Drive thay bằng bản giả giữ file trong bộ
nhớ, hiểu đúng mấy câu hỏi mà mã gửi (tìm thư mục theo tên, liệt kê con của một thư mục)."""

import hashlib
import importlib.util
import os
import re
import time
from pathlib import Path

import pytest

from trung_tam import kho_drive as KD
from trung_tam import kho_tep as KT
from trung_tam.cau_hinh import CauHinh

ROOT = Path(__file__).resolve().parents[2]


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
        ten = re.search(r"name = '([^']*)'", q)
        cha = re.search(r"'([^']+)' in parents", q)
        for i, f in self.tep.items():
            if ten and (f['name'] != ten.group(1) or f.get('mimeType') != 'application/vnd.google-apps.folder'):
                continue
            if cha and cha.group(1) not in f.get('parents', ()):
                continue
            if not ten and not cha:
                continue
            out.append({'id': i, 'name': f['name'], 'sha256Checksum': f.get('sha')})
        return out

    def tao(self, meta, fields=None):
        i = self._id()
        self.tep[i] = dict(meta)
        return {'id': i}

    def tai_len(self, nguon, meta, mime=None, fields=None):
        du_lieu = Path(nguon).read_bytes()
        i = self._id()
        self.tep[i] = {**meta, 'du_lieu': du_lieu, 'sha': hashlib.sha256(du_lieu).hexdigest()}
        self.so_tai_len += 1
        return {'id': i, 'sha256Checksum': self.tep[i]['sha']}

    def tai_ve(self, file_id, dich, sha256_mong_doi=None):
        if self.hong:
            raise ConnectionError('Drive không trả lời')
        du_lieu = self.tep[file_id]['du_lieu']
        if sha256_mong_doi and hashlib.sha256(du_lieu).hexdigest() != sha256_mong_doi:
            raise ValueError('lệch sha256')
        Path(dich).write_bytes(du_lieu)
        self.so_tai_ve += 1
        return sha256_mong_doi


def _nap(kho, noi_dung, tmp_path, ten='a.pdf'):
    f = tmp_path / ten
    f.write_bytes(noi_dung)
    return kho.nhap(f)[0]


def _cu_di(kho, sha, giay):
    p = kho.duong(sha)
    t = time.time() - giay
    os.utime(p, (t, t))


def test_dong_bo_dua_len_ghi_dau_roi_don_va_tai_ve_khi_mo(tmp_path):
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 1000, tmp_path, 'a')
    b = _nap(kho, b'B' * 1000, tmp_path, 'b')
    assert kho.id_drive(a) is None and kho.co(a)

    kq = KD.dong_bo(kho, lambda: dr, tran_byte=10_000)
    assert (kq['chua_len'], kq['tai_len'], kq['xoa_khoi_dia'], kq['loi']) == (2, 2, 0, [])
    assert kho.id_drive(a) and kho.id_drive(b)
    assert KD.dong_bo(kho, lambda: dr, tran_byte=10_000)['chua_len'] == 0          # lượt sau không tải lại
    assert dr.so_tai_len == 2

    # quá trần: chỉ tệp lâu không dùng (quá 1 ngày) bị xóa khỏi đĩa, cũ nhất trước, tới khi ≤ 90 % trần
    _cu_di(kho, a, 3 * 86400)
    _cu_di(kho, b, 2 * 86400)
    kq = KD.dong_bo(kho, lambda: dr, tran_byte=1500)
    assert kq['xoa_khoi_dia'] == 1 and not kho.duong(a).is_file() and kho.duong(b).is_file()

    # tệp đã bị dọn: co() vẫn có, mo() tải về đúng chỗ cũ, kiểm sha256
    assert kho.co(a)
    p = kho.mo(a)
    assert p == kho.duong(a) and p.read_bytes() == b'A' * 1000 and dr.so_tai_ve == 1
    assert not [x for x in p.parent.iterdir() if x.name.startswith('.tai_')]           # thư mục tải tạm đã dọn


def test_khong_xoa_tep_chua_len_drive_hay_vua_dung(tmp_path):
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 1000, tmp_path, 'a')
    b = _nap(kho, b'B' * 1000, tmp_path, 'b')
    _cu_di(kho, a, 3 * 86400)
    # a chưa có dấu (Drive hỏng lượt này) → không bị xóa dù quá trần
    dr.hong = True
    tren_dia = KD.tep_tren_dia(kho)
    assert KD.don_bo_dem(kho, tren_dia, 500)[0] == 0
    dr.hong = False
    KD.dong_bo(kho, lambda: dr, tran_byte=0)                                       # trần 0 = không dọn
    # b vừa dùng (giờ sửa mới) → giữ; a cũ → xóa
    so, _, _ = KD.don_bo_dem(kho, KD.tep_tren_dia(kho), 500)
    assert so == 1 and kho.duong(b).is_file() and not kho.duong(a).is_file()


def test_tep_co_san_tren_drive_chi_ghi_dau_khong_tai_lai(tmp_path):
    """Tệp có từ trước khi bật: bản sao lưu đêm đã đưa lên cùng thư mục — chỉ ghi dấu. Tệp Drive lệch nội dung thì không tính."""
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A' * 10, tmp_path, 'a')
    b = _nap(kho, b'B' * 10, tmp_path, 'b')
    goc = dr.tao({'name': KD.TEN_GOC, 'mimeType': 'application/vnd.google-apps.folder'})['id']
    tm = dr.tao({'name': KD.TEN_KHO, 'mimeType': 'application/vnd.google-apps.folder', 'parents': [goc]})['id']
    dr.tai_len(kho.duong(a), {'name': a, 'parents': [tm]})
    dr.tep['hong'] = {'name': b, 'parents': [tm], 'sha': '0' * 64, 'du_lieu': b'x'}   # tên đúng mà nội dung lệch
    dr.so_tai_len = 0
    kq = KD.dong_bo(kho, lambda: dr, tran_byte=0)
    assert (kq['co_san_tren_drive'], kq['tai_len']) == (1, 1) and dr.so_tai_len == 1
    assert kho.id_drive(b) != 'hong'


def test_drive_hong_luc_mo_tep_da_don_bao_khong_co_tep(tmp_path):
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path)
    KD.dong_bo(kho, lambda: dr, tran_byte=0)
    kho.duong(a).unlink()
    dr.hong = True
    with pytest.raises(KT.KhongCoTep) as e:             # các tuyến đang bắt KhongCoTep → 404 / câu báo, không 500
        kho.mo(a)
    assert isinstance(e.value, KT.KhongTaiDuocTep)
    # kho không có Drive (máy dev, lệnh trên máy chủ): dấu không làm tệp "có"
    kho_tron = KT.KhoTep(tmp_path / 'kho')
    assert not kho_tron.co(a)
    with pytest.raises(KT.KhongCoTep):
        kho_tron.mo(a)


def test_mo_dat_lai_gio_sua_cho_thu_tu_don(tmp_path):
    kho = KT.KhoTep(tmp_path / 'kho')
    a = _nap(kho, b'A', tmp_path)
    _cu_di(kho, a, 2 * 86400)
    kho.mo(a)
    assert time.time() - kho.duong(a).stat().st_mtime < 60


def test_danh_dau_lai_tu_drive(tmp_path):
    """Dựng lại máy chủ: CSDL khôi phục, kho trên đĩa trống — ghi dấu từ Drive rồi tệp tải về khi mở."""
    dr = GiaDrive()
    cu = KT.KhoTep(tmp_path / 'cu', drive=lambda: dr)
    a = _nap(cu, b'noi dung', tmp_path)
    KD.dong_bo(cu, lambda: dr, tran_byte=0)
    moi = KT.KhoTep(tmp_path / 'moi', drive=lambda: dr)
    assert not moi.co(a)
    assert KD.danh_dau_lai(moi, lambda: dr) == (1, 1)
    assert moi.co(a) and moi.mo(a).read_bytes() == b'noi dung'


def test_tep_tren_dia_bo_dau_va_tep_tam(tmp_path):
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path)
    KD.dong_bo(kho, lambda: dr, tran_byte=0)
    (kho.duong(a).parent / '.tai_x').mkdir()
    (kho.duong(a).parent / '.tai_x' / a).write_bytes(b'A')
    (kho.duong(a).parent / 'abc.tam').write_bytes(b'')
    assert list(KD.tep_tren_dia(kho)) == [a]


def test_cau_hinh_va_tao_kho(monkeypatch, tmp_path):
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x@127.0.0.1:1/x')
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(tmp_path / 'kho'))
    monkeypatch.delenv('TRUNG_TAM_KHO_DRIVE_TOKEN', raising=False)
    monkeypatch.setattr('trung_tam.cau_hinh.doc_env', lambda tep=None: {})
    ch = CauHinh.tu_moi_truong()
    assert ch.kho_tep_tran_gb == 20 and KD.tao_kho(ch).drive is None
    monkeypatch.setenv('TRUNG_TAM_KHO_DRIVE_TOKEN', str(tmp_path / 'khong_co.json'))   # token đọc lúc dùng, không lúc dựng
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP_TRAN_GB', '5')
    ch = CauHinh.tu_moi_truong()
    assert ch.kho_tep_tran_gb == 5 and KD.tao_kho(ch).drive is not None


def test_van_hanh_cung_ten_thu_muc_va_dau(tmp_path):
    """van_hanh.py chạy riêng (không import trung_tam) — tên thư mục Drive và chỗ đặt dấu phải khớp hai bên."""
    spec = importlib.util.spec_from_file_location('van_hanh', ROOT / 'trung_tam' / 'trien_khai' / 'van_hanh.py')
    vh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vh)
    assert (vh.TEN_GOC, vh.THU_MUC_DAU, vh.CHAM_DRIVE_GIO) == (KD.TEN_GOC, KT.THU_MUC_DAU, KD.CHAM_GIO)
    dr = GiaDrive()
    kho = KT.KhoTep(tmp_path / 'kho', drive=lambda: dr)
    a = _nap(kho, b'A', tmp_path, 'a')
    b = _nap(kho, b'B', tmp_path, 'b')
    _cu_di(kho, a, 2 * 3600)
    _cu_di(kho, b, 2 * 3600)
    assert vh.chua_len_drive(kho.goc) == 2
    KD.dong_bo(kho, lambda: dr, tran_byte=0)
    assert vh.chua_len_drive(kho.goc) == 0
    assert sorted(vh.tep_kho(kho.goc)) == sorted([a, b])                      # sao lưu đêm không lẫn dấu vào kho
