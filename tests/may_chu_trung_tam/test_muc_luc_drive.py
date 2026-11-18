"""Thư mục "Bá Nin — xem theo hồ sơ" trên Drive (trung_tam/muc_luc_drive.py): lối tắt tên thật trỏ vào tệp kho. Drive thay bằng bản giả
trong bộ nhớ, hiểu đúng hai câu hỏi mà mã gửi (thư mục gốc theo tên, mọi mục mang thuộc tính banin_muc_luc = 1)."""

import hashlib
import re
from datetime import date

from trung_tam import kho_tep as KT
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML


class GiaDrive:
    def __init__(self):
        self.tep = {}
        self.so_tao = 0

    def files_list(self, q, fields=None, order_by=None, page_size=1000):
        ten = re.search(r"name = '([^']*)'", q)
        gia_tri = re.search(r"key='banin_muc_luc' and value='([^']*)'", q).group(1)
        out = []
        for i, f in self.tep.items():
            if f.get('trashed') or (f.get('properties') or {}).get(ML.THUOC_TINH) != gia_tri:
                continue
            if ten and f['name'] != ten.group(1):
                continue
            out.append({'id': i, **{k: v for k, v in f.items() if k != 'trashed'}})
        return out

    def tao(self, meta, fields=None):
        i = f'id{len(self.tep) + 1}'
        self.tep[i] = dict(meta)
        self.so_tao += 1
        return {'id': i}

    def vao_thung_rac(self, file_id):
        self.tep[file_id]['trashed'] = True

    def con(self):
        return {i: f for i, f in self.tep.items() if not f.get('trashed')}

    def duong(self, i):
        """Đường dẫn tên từ thư mục gốc tới mục i."""
        out = []
        while i in self.tep and (self.tep[i].get('properties') or {}).get(ML.THUOC_TINH) == '1':
            out.append(self.tep[i]['name'])
            i = self.tep[i]['parents'][0]
        return tuple(reversed(out))

    def loi_tat(self):
        return {self.duong(i): f['shortcutDetails']['targetId'] for i, f in self.con().items() if f.get('mimeType') == ML.MIME_LOI_TAT}


def _kho(tmp_path, cac_sha):
    kho = KT.KhoTep(tmp_path / 'kho')
    for sha in cac_sha:
        kho.ghi_dau(sha, f'drive_{sha[:6]}')
    return kho


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def test_dung_roi_cap_nhat_muc_luc(tmp_path):
    a, b, c, d = (_sha(x) for x in 'abcd')
    kho = _kho(tmp_path, [a, b, c])                                   # d chưa lên Drive
    cay = {('Cẩm Lý', 'Hồ sơ OCR', 'ocr_an_duc', 'CQ 1', 'CQ 1 - GCN.pdf'): a,
           ('Cẩm Lý', 'Hồ sơ OCR', 'ocr_an_duc', 'CQ 1', 'CQ 1 - GT.pdf'): b,
           ('Cẩm Lý', 'Báo cáo', 'Cả xã', 'BaoCao.xlsx'): c,
           ('Cẩm Lý', 'Đơn ĐKĐĐ', 'Thôn A', 'X 1 - GCN.pdf'): d}
    dr = GiaDrive()
    kq = ML.dong_bo_muc_luc(lambda: dr, kho, cay, so_luong=2)
    assert (kq['loi_tat_moi'], kq['chua_len_drive'], kq['bo_vao_thung_rac'], kq['loi']) == (3, 1, 0, [])
    assert kq['thu_muc_moi'] == 6                                     # Cẩm Lý, Hồ sơ OCR, ocr_an_duc, CQ 1, Báo cáo, Cả xã
    assert dr.loi_tat() == {k: f'drive_{v[:6]}' for k, v in cay.items() if v != d}
    goc = [f for f in dr.con().values() if f['name'] == ML.TEN_GOC]
    assert len(goc) == 1 and 'parents' not in goc[0]                  # gốc My Drive

    # lượt sau không đổi gì
    so = dr.so_tao
    kq = ML.dong_bo_muc_luc(lambda: dr, kho, cay, so_luong=2)
    assert (kq['thu_muc_moi'], kq['loi_tat_moi'], kq['bo_vao_thung_rac']) == (0, 0, 0) and dr.so_tao == so

    # d lên Drive, b đổi nội dung (trỏ tệp khác), báo cáo bị xóa khỏi CSDL
    kho.ghi_dau(d, 'drive_d')
    e = _sha('e')
    kho.ghi_dau(e, 'drive_e')
    cay2 = dict(cay)
    cay2[('Cẩm Lý', 'Hồ sơ OCR', 'ocr_an_duc', 'CQ 1', 'CQ 1 - GT.pdf')] = e
    del cay2[('Cẩm Lý', 'Báo cáo', 'Cả xã', 'BaoCao.xlsx')]
    kq = ML.dong_bo_muc_luc(lambda: dr, kho, cay2, so_luong=2)
    assert kq['loi'] == [] and kq['loi_tat_moi'] == 2                 # d mới + b dựng lại trỏ e
    assert dr.loi_tat() == {
        ('Cẩm Lý', 'Hồ sơ OCR', 'ocr_an_duc', 'CQ 1', 'CQ 1 - GCN.pdf'): f'drive_{a[:6]}',
        ('Cẩm Lý', 'Hồ sơ OCR', 'ocr_an_duc', 'CQ 1', 'CQ 1 - GT.pdf'): 'drive_e',
        ('Cẩm Lý', 'Đơn ĐKĐĐ', 'Thôn A', 'X 1 - GCN.pdf'): 'drive_d'}
    ten_tm = {f['name'] for f in dr.con().values() if f.get('mimeType') == ML.MIME_THU_MUC}
    assert 'Báo cáo' not in ten_tm and 'Cả xã' not in ten_tm          # thư mục không còn gì thì vào thùng rác


def test_them_trung_ten_va_ky_tu_la():
    cay = {}
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn  A ', 'X/1 - GCN.pdf'), 'a')
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'b')
    ML._them(cay, ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'), 'a')          # cùng tệp: không thêm bản thứ hai
    assert cay == {('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN.pdf'): 'a', ('Xã', 'Đơn ĐKĐĐ', 'Thôn A', 'X-1 - GCN (2).pdf'): 'b'}


def test_cay_mong_muon_tu_csdl(phien):
    db = M.DiaBan(ma='tinh_t/xa_ml', ten_tinh='T', ten_xa='Xã Mục Lục')
    phien.add(db)
    phien.flush()
    po = M.PhienOcr(dia_ban_id=db.id, ma='ocr_thu')
    phien.add(po)
    phien.flush()
    t = {}
    for ten in ('gcn', 'gt', 'quet', 'don', 'cccd', 'don_huy', 'bao_cao', 'dia_ban'):
        t[ten] = M.Tep(sha256=_sha(ten), co=1)
        phien.add(t[ten])
    phien.flush()
    hs = M.HoSo(phien_ocr_id=po.id, ma='CQ 058645')
    phien.add(hs)
    phien.flush()
    phien.add_all([M.HoSoTep(ho_so_id=hs.id, ten='CQ 058645 - GCN.pdf', tep_id=t['gcn'].id),
                   M.HoSoTep(ho_so_id=hs.id, ten='CQ 058645 - GT.pdf', tep_id=t['gt'].id),
                   M.HoSoQuet(dia_ban_id=db.id, don_vi='Thôn A', duong='CQ 058645/CQ 058645 - GCN.pdf', tep_id=t['quet'].id),
                   M.DonDkdd(dia_ban_id=db.id, ma_khach='k1', ma='X 1', khoa_ma='X1', thon='Thôn A', ngay_luu=date(2026, 11, 18),
                             nguon='may_tinh', tep_don_id=t['don'].id, tep_cccd_id=t['cccd'].id),
                   M.DonDkdd(dia_ban_id=db.id, ma_khach='k2', ma='X 2', khoa_ma='X2', thon='Thôn A', ngay_luu=date(2026, 11, 18),
                             nguon='may_tinh', trang_thai='huy', tep_don_id=t['don_huy'].id),
                   M.BaoCao(dia_ban_id=db.id, ten='BaoCao_ca_xa.xlsx', duong_dan='bao_cao_ocr/BaoCao_ca_xa.xlsx', tep_id=t['bao_cao'].id),
                   M.TepDiaBan(dia_ban_id=db.id, duong='bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', tep_id=t['dia_ban'].id)])
    phien.flush()

    cay = {k: v for k, v in ML.cay_mong_muon(phien.connection()).items() if k[0] == 'Xã Mục Lục'}
    assert cay == {
        ('Xã Mục Lục', 'Hồ sơ OCR', 'ocr_thu', 'CQ 058645', 'CQ 058645 - GCN.pdf'): _sha('gcn'),
        ('Xã Mục Lục', 'Hồ sơ OCR', 'ocr_thu', 'CQ 058645', 'CQ 058645 - GT.pdf'): _sha('gt'),
        ('Xã Mục Lục', 'Bản quét', 'Thôn A', 'CQ 058645', 'CQ 058645 - GCN.pdf'): _sha('quet'),
        ('Xã Mục Lục', 'Đơn ĐKĐĐ', 'Thôn A', 'X 1 - GCN.pdf'): _sha('don'),
        ('Xã Mục Lục', 'Đơn ĐKĐĐ', 'Thôn A', 'X 1 - GT.pdf'): _sha('cccd'),
        ('Xã Mục Lục', 'Báo cáo', 'Cả xã', 'BaoCao_ca_xa.xlsx'): _sha('bao_cao'),
        ('Xã Mục Lục', 'Tệp địa bàn', 'bao_cao_ngay', 'BAO_CAO_CONG_VIEC.xlsx'): _sha('dia_ban')}
