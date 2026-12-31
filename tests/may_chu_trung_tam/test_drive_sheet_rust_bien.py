"""Kiểm chéo #753: bản Rust `banin-may-chu kho-drive sheet …` với dữ liệu biên — so với lượt nền Python cùng cách test_drive_sheet_rust.py
(kết quả lượt, Drive cuối gồm dấu banin_sha256, túi yêu cầu, Sheet ô từng ô, sheet_nho, lượt hai không ghi). Không gọi Google thật.

Sổ theo dõi: tên xã dạng NFD (thư mục xã trên Drive theo NFC — thư mục kiểu cũ nhận ra bằng `khoa`), thôn cũ dạng object cũ của JSONB,
to_ban_do có số nguyên / số thực, tên thôn trùng tab Tổng hợp khi casefold / dài / ký tự cấm, thôn không có thửa (tỷ lệ trống), sua_luc
tròn giây (dấu bỏ '.000000'), ô số dạng lạ ('-0', '1.', '1e3', ' 12 ', '00'), ô chữ '=…' (công thức) / '#N/A' / xuống dòng, xếp tờ số
trước chữ; xã không khai thôn nào (một tab Chưa gán thôn). Phân loại: hai TDP (một TDP rỗng → tên Sheet theo phiên), quy chủ cùng lúc
sửa (máy chủ thắng), cũ hơn (giữ máy), TDP khác hoa / thường + NFD, quy chủ không TDP, ngoài danh sách; mã hồ sơ trùng / chỉ một ô."""

import hashlib
import unicodedata

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_drive_sheet_rust import _so, _xa, _xlsx, hai_ban
from .test_kho_drive_rust import _sha, cua, he_thong  # noqa: F401  — cua: fixture
from . import google_gia as GG

pytestmark = pytest.mark.nhieu_ket_noi


def test_so_theo_doi_bien(cua, tmp_path, phien, url_thu):  # noqa: F811
    ten_xa = unicodedata.normalize('NFD', 'Xã Biên Ổn')
    a = _xa(phien, ten_xa, 'tinh_t/xa_bien')
    phien.add_all([
        M.Hamlet(dia_ban_id=a.id, ten='TỔNG HỢP', thu_tu=1, to_ban_do=['1', 2, 3.0], thon_cu={'Cũ X': ['1'], 'Cũ Y': [2]}),
        M.Hamlet(dia_ban_id=a.id, ten='Thôn ' + 'rất dài ' * 5, thu_tu=2, to_ban_do=['12', 'A1']),
        M.Hamlet(dia_ban_id=a.id, ten='Thôn [Trống]', thu_tu=3, to_ban_do=['50']),
        M.Hamlet(dia_ban_id=a.id, ten='Thôn cũ object', thu_tu=4, to_ban_do=['7', '12']),       # tờ 12 chung
    ])
    _so(phien, a, [
        ('1_1', '1', '1', False, False, {'Diện tích': '-0', 'Ghi chú': '=1+1'}),
        ('1_2', '01', '', False, False, {'Diện tích': '1.', 'Ghi chú': '#N/A', 'Thông tin chủ': 'Dòng 1\nDòng 2'}),
        ('2_1', '2', '2', True, True, {}),
        ('3_9', '3', '', False, False, {'Diện tích': '1e3', 'Số thứ tự thửa đất (3 cấp)': ' 12 '}),
        ('12_1', ' 12 ', '', False, False, {'Diện tích': '00'}),
        ('A1_1', 'A1', '', False, False, {}),
        ('10_1', '10', '', False, False, {'Loại đất': 'ONT'}),
        ('7_1', '7', '7', False, True, {}),
        ('7_2', '7', '', False, False, {'Xã 3 cấp': 'Y'}),
    ])
    b = _xa(phien, 'Xã Không Thôn', 'tinh_t/xa_khong_thon')
    _so(phien, b, [('5_1', '5', '', False, False, {}), ('5_2', '5', '', True, False, {})])
    phien.commit()
    # thôn cũ dạng object (CSDL chưa nâng cấp) — JSONB tự xếp khóa; sua_luc tròn giây
    phien.execute(text("""UPDATE thon SET thon_cu = '{"Cũ BB": ["9"], "Cũ A": ["7"]}'::jsonb WHERE ten = 'Thôn cũ object'"""))
    phien.execute(text("UPDATE theo_doi_thua SET sua_luc = date_trunc('second', sua_luc)"))
    phien.commit()
    ten_nfc = unicodedata.normalize('NFC', ten_xa)

    def dung(goc, dr):
        he_thong(dr)
        g = dr.thu_muc('Bá Nin — Dữ liệu', banin_muc_luc='goc')
        dr.thu_muc('Người dùng đổi tên', g, banin_muc_luc='1', khoa=hashlib.sha1(ten_nfc.encode()).hexdigest())
        dr.them('Sổ theo dõi theo thôn — Xã Không Thôn', 'my_drive', loai=GG.SHEET,
                thuoc_tinh={'banin_so_theo_doi': str(b.id), 'banin_sha256': 'cu'})
    kq = hai_ban(cua, tmp_path, url_thu, phien, dung, 'so-theo-doi', nho=[('banin_so_theo_doi', a.id, 'xoa_roi', 'cu')])
    ra = dict((x[0], x[1]) for x in kq['ra'])
    assert ra[a.id] == f'id:Sổ theo dõi theo thôn — {ten_xa}' and ra[b.id] == 'id:Sổ theo dõi theo thôn — Xã Không Thôn', ra
    # thư mục xã cũ được dùng lại (không tạo thư mục xã thứ hai), Bảng theo dõi tạo trong đó
    tm = sorted(x[0] for x in kq['drive'] if x[1] == GG.THU_MUC and x[0].startswith('Bá Nin — Dữ liệu'))
    assert tm == ['Bá Nin — Dữ liệu', 'Bá Nin — Dữ liệu/Người dùng đổi tên', 'Bá Nin — Dữ liệu/Người dùng đổi tên/0. Bảng theo dõi'], tm
    s = kq['sheet'][f'Sổ theo dõi theo thôn — {ten_xa}']
    assert s['tab'][:2] == ['Tổng hợp', 'TỔNG HỢP (2)'], s['tab']
    assert all(len(t) <= 31 for t in s['tab'])
    assert 'Thôn _Trống_' in s['tab'] and 'Chưa gán thôn' in s['tab']        # tờ 01 / A1 … không thôn nào khai đủ
    k = kq['sheet']['Sổ theo dõi theo thôn — Xã Không Thôn']
    assert k['tab'] == ['Tổng hợp', 'Chưa gán thôn'], k['tab']


def test_phan_loai_bien(cua, tmp_path, phien, url_thu):  # noqa: F811
    db = _xa(phien, 'Xã PL Biên', 'tinh_t/xa_pl_bien')
    noi = _xlsx({'NN - Có chủ': [('1_1', 'Ông A', None), ('1_2', None, 'Bà B'), ('1_3', None, None), ('1_4', 'C', 'D')],
                 'Đất ở': [('3_4', None, None), ('3_5', None, None)]})
    t = M.FileRecord(sha256=_sha(noi), co=len(noi))
    phien.add(t)
    phien.flush()
    for p in ('p_a', 'p_rong'):
        phien.add(M.LocalityFile(dia_ban_id=db.id, duong=f'dot/{p}/phan_loai/PHAN_LOAI_DAT.xlsx', tep_id=t.id))
    nfd = unicodedata.normalize('NFD', 'tdp ă')
    phien.add_all([
        M.ParcelClassification(dia_ban_id=db.id, tdp='TDP Ă', phien='p_a', ma_to_thua='1_1', gia_tri={}),
        M.ParcelClassification(dia_ban_id=db.id, tdp='', phien='p_rong', ma_to_thua='9_9', gia_tri={}),
        # cùng lúc sửa: máy chủ thắng; máy mới hơn: giữ máy
        M.ParcelOwnerAssignment(dia_ban_id=db.id, ma_to_thua='1_1', gia_tri={'TDP': nfd, 'Tên chủ': 'Máy', 'Ghi chú': 'Máy mới',
                                                                   'luc': {'Ghi chú': '2026-11-25 00:00:00'},
                                                                   'Thời điểm': '2026-11-20 10:00:00'}),
        M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='1_1', gia_tri={'Tên chủ': 'Máy chủ', 'Ghi chú': 'Máy chủ cũ',
                                                                  'luc': {'Tên chủ': '2026-11-20 10:00:00', 'Ghi chú': '2026-11-21 00:00:00'}}),
        M.ParcelOwnerAssignment(dia_ban_id=db.id, ma_to_thua='1_3', gia_tri={'Tên chủ': 'Không TDP', 'Thời điểm': ''}),
        M.ParcelOwnerAssignment(dia_ban_id=db.id, ma_to_thua='1_4', gia_tri={'TDP': 'TDP KHÁC', 'Thông tin chủ': 'Bỏ'}),
        M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='3_5', gia_tri={'TDP': '  tdp   Ă ', 'Thông tin chủ': 'Khoảng trắng TDP',
                                                                  'luc': {'Thông tin chủ': '2026-11-22'}}),
        M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='7_7', gia_tri={'Sheet': 'Ngoài danh sách phân loại', 'Tên chủ': 'Ngoài sửa',
                                                                  'luc': {'Tên chủ': '2026-11-23'}}),
        M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua='1_2', thu_tu=0, da_nop_gcn=True,
                      gia_tri={'Hồ sơ GCN/GT': 'AB 1', 'Đơn ĐKĐĐ': 'AB 1'}),
        M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua='3_4', thu_tu=1, da_nop_don=True, gia_tri={'Đơn ĐKĐĐ': ' Đ 2 '}),
        M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua='1_4', thu_tu=2, da_nop_don=True, gia_tri={}),
        M.ParcelTracking(dia_ban_id=db.id, tab='HỒ SƠ OCR', ma_to_thua='1_3', thu_tu=0, da_nop_gcn=True, gia_tri={'Hồ sơ GCN/GT': 'KHÔNG'}),
    ])
    phien.commit()

    def dung(goc, dr):
        he_thong(dr)
        p = goc / 'kho' / t.sha256[:2] / t.sha256[2:4] / t.sha256
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(noi)
    kq = hai_ban(cua, tmp_path, url_thu, phien, dung, 'phan-loai')
    ra = {(x[0], x[1]): x[2] for x in kq['ra']}
    assert ra == {(db.id, 'p_a'): 'id:Danh sách phân loại — Xã PL Biên — TDP Ă',
                  (db.id, 'p_rong'): 'id:Danh sách phân loại — Xã PL Biên — p_rong'}, ra
