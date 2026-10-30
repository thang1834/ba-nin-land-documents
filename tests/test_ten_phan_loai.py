"""Tên người dùng nhìn thấy của kết quả Bước 1 — '<phường/xã> phân loại đất' (người dùng chốt 30/10/2026): config.ten_phan_loai
(bảng tra địa chỉ 2 cấp → TDP của phiên trùng tên thư mục địa bàn → tên thư mục; không lấy tên riêng từng máy), tên Google Sheet khi
bộ chạy kho đẩy kết quả Bước 1 (tạo mới, đổi tên mặc định một lần, giữ tên người dùng tự đặt). Tên logic vẫn PHAN_LOAI_DAT.xlsx nên
Bước 2 vẫn kéo đúng file. Drive giả, không mạng. Nút ⬇ Tải về: test_giao_dien_kho."""

import json
import unicodedata
from pathlib import Path

import openpyxl
import pytest

import chay_tren_kho
import config
from kho import chuyen_doi, dinh_danh as dd, khoa
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

KHO, AN = 'kho.gtdd@gmail.com', 'an@gmail.com'
DB = 'bac_ninh/cam_ly'
PL = f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}'
ARGV1 = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py', '--moi', 'kho:dau_vao/excel/Cẩm Lý.xlsx',
         '--dot', 'p1', '--tdp', 'Cẩm Lý']


# ---------------------------------------------------------------- tên phường/xã
def test_ten_phan_loai_bang_tra_roi_tdp_roi_thu_muc():
    # (1) bảng tra địa chỉ 2 cấp đi theo mã nguồn: 'Phường Việt Yên' bỏ tiền tố; TDP một tổ của phiên không đổi gì
    assert config.ten_phan_loai('bac_ninh/viet_yen') == 'Việt Yên phân loại đất'
    assert config.ten_phan_loai('bac_ninh/viet_yen', ['Bích Động']) == 'Việt Yên phân loại đất'
    # (2) không có trong bảng: TDP của phiên trùng tên thư mục khi bỏ dấu (xã 2 cấp) — gõ dấu rời, khoảng trắng thừa vẫn ra NFC gọn
    assert config.ten_phan_loai('bac_ninh/cam_ly', ['Cẩm Lý']) == 'Cẩm Lý phân loại đất'
    assert config.ten_phan_loai('bac_ninh/cam_ly', [unicodedata.normalize('NFD', ' Cẩm  Lý ')]) == 'Cẩm Lý phân loại đất'
    # (3) TDP khác tên / không có TDP / địa bàn giả → tên thư mục
    assert config.ten_phan_loai('bac_ninh/cam_ly', ['Thôn Mai']) == 'cam_ly phân loại đất'
    assert config.ten_phan_loai('t/xa_gia') == 'xa_gia phân loại đất'


def test_ten_phan_loai_bang_tra_bo_tien_to_va_thieu_bang(tmp_path, monkeypatch):
    f = tmp_path / 'dia_chi_2_cap.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['Mã', '1996', '2003', '2024', 'Sau sáp nhập 2025'])
    ws.append(['07800', 'Xã A', 'Xã A', 'Xã A', 'Thị trấn Đồi Ngô'])
    ws.append(['07801', None, None, None, 'Xã Cẩm Lý'])
    ws.append(['Ghi chú: dòng không có mã', None, None, None, 'Phường Không Mã'])
    wb.save(f)
    monkeypatch.setattr(config, 'DIA_CHI_2_CAP_XLSX', f)
    assert config.ten_phan_loai('bac_ninh/doi_ngo') == 'Đồi Ngô phân loại đất'
    assert config.ten_phan_loai('bac_ninh/cam_ly', ['Thôn Mai']) == 'Cẩm Lý phân loại đất'        # bảng có thì không cần TDP
    assert config.ten_phan_loai('bac_ninh/khong_ma') == 'khong_ma phân loại đất'                  # dòng ghi chú không tính
    monkeypatch.setattr(config, 'DIA_CHI_2_CAP_XLSX', tmp_path / 'khong_co.xlsx')
    assert config.ten_phan_loai('bac_ninh/viet_yen', ['Việt Yên']) == 'Việt Yên phân loại đất'     # thiếu bảng: rơi về TDP
    assert config.ten_phan_loai('bac_ninh/viet_yen') == 'viet_yen phân loại đất'


def test_ten_phan_loai_khong_lay_ten_rieng_tung_may(tmp_path):
    """Tên có dấu gõ lúc tạo địa bàn (data/cau_hinh.json["ten_dia_ban"]) chỉ máy tạo có — không dùng, để mọi máy ra cùng một tên
    (bài học RV-2 của OCR theo tổ)."""
    cu = config.DATA_ROOT, config.MAU_ROOT, config.DIA_BAN
    db = config.tao_dia_ban('Bắc Ninh', 'Xã Giả', root=tmp_path)
    config.dat_dia_ban(db, root=tmp_path, root_mau=config.PROJECT_ROOT)
    try:
        assert config.ten_dia_ban() == {'bac_ninh/xa_gia': ('Bắc Ninh', 'Xã Giả')}
        assert config.ten_phan_loai(db) == 'xa_gia phân loại đất'
    finally:
        config.dat_dia_ban(cu[2], root=cu[0], root_mau=cu[1])


def test_ten_hien_thi_bang_loai_b(tmp_path):
    d = tmp_path / 'phan_loai'
    d.mkdir()
    f = d / config.PHAN_LOAI_FILE
    f.write_bytes(b'x')
    assert chuyen_doi.ten_hien_thi(PL, f) == 'cam_ly phân loại đất'                         # chưa có phan_loai.json
    (d / 'phan_loai.json').write_text(json.dumps({'tdp': 'Cẩm Lý'}, ensure_ascii=False), encoding='utf-8')
    assert chuyen_doi.ten_hien_thi(PL, f) == 'Cẩm Lý phân loại đất'
    assert chuyen_doi.ten_hien_thi(PL, b'noi dung') == 'cam_ly phân loại đất'                # nguồn bytes: không có TDP
    assert chuyen_doi.ten_hien_thi(f'{DB}/dot/p1/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx', f) is None   # bảng khác: tên mặc định
    assert chuyen_doi.ten_hien_thi(f'{DB}/dot/p1/_cu_1/{config.PHAN_LOAI_FILE}', f) is None


# ---------------------------------------------------------------- Google Sheet trên kho (bộ chạy)
def _kho(mc, email):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAY01', email=email), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = _kho(m, KHO)
    for p in (DB, '_he_thong'):
        m.chia_se(k.dam_bao_diem_vao(p).id, AN, 'writer')
    k.ghi_bytes(f'{DB}/dau_vao/excel/Cẩm Lý.xlsx', b'excel')
    return m


def _buoc1(noi_dung):
    """Thay Bước 1: ghi PHAN_LOAI_DAT.xlsx + phan_loai.json (TDP của phiên theo --tdp) vào vùng tạm như script thật."""
    def chay(script, tham_so, vt, dia_ban):
        d = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai')
        d.mkdir(parents=True, exist_ok=True)
        (d / config.PHAN_LOAI_FILE).write_bytes(noi_dung)
        (d / 'phan_loai.json').write_text(json.dumps({'tdp': tham_so[tham_so.index('--tdp') + 1]}, ensure_ascii=False), encoding='utf-8')
        return 0
    return chay


def test_buoc1_tren_kho_tao_sheet_ten_phuong_xa_buoc2_van_keo_duoc(mc):
    assert chay_tren_kho.main(ARGV1, kho=_kho(mc, AN), chay=_buoc1(b'lan 1')) == 0
    ky = _kho(mc, KHO)
    t = ky.thong_tin(PL)                                                       # nhận theo tên logic (thuộc tính gp / gn)
    assert t.kieu == dd.SHEET and t.ten_drive == 'Cẩm Lý phân loại đất' and t.thuoc_tinh['gn'] == config.PHAN_LOAI_FILE
    assert {dd.ten(x.duong_dan) for x in ky.liet_ke(f'{DB}/dot/p1/phan_loai')} == {config.PHAN_LOAI_FILE, 'phan_loai.json'}
    keo = []

    def buoc2(script, tham_so, vt, dia_ban):
        f = Path(tham_so[tham_so.index('--input') + 1])
        keo.append((f.name, f.read_bytes()))
        return 0
    argv2 = ['--buoc', '2', '--dia-ban', DB, '--', '2_gcn_tracker.py', '--input', f'kho:dot/p1/phan_loai/{config.PHAN_LOAI_FILE}']
    assert chay_tren_kho.main(argv2, kho=_kho(mc, AN), chay=buoc2) == 0
    assert keo == [(config.PHAN_LOAI_FILE, b'lan 1')]                          # Bước 2 kéo về đúng tên nội bộ


def test_buoc1_tren_kho_doi_ten_mac_dinh_mot_lan_giu_ten_tu_dat(mc):
    ky = _kho(mc, KHO)
    cu = ky.tai_len(b'ban cu', PL, kieu=dd.SHEET)                              # Sheet đẩy trước 30/10/2026: tên mặc định
    assert cu.ten_drive == 'PHAN_LOAI_DAT'
    assert chay_tren_kho.main(ARGV1, kho=_kho(mc, AN), chay=_buoc1(b'lan 1')) == 0
    t = ky.thong_tin(PL)
    assert (t.id, t.ten_drive, ky.doc_bytes(PL)) == (cu.id, 'Cẩm Lý phân loại đất', b'lan 1')
    ky.dr.sua(t.id, {'name': 'Bảng phân loại của tổ'})                         # người dùng tự đặt tên trên Drive
    assert chay_tren_kho.main(ARGV1, kho=_kho(mc, AN), chay=_buoc1(b'lan 2')) == 0
    t = ky.thong_tin(PL)
    assert (t.id, t.ten_drive, ky.doc_bytes(PL)) == (cu.id, 'Bảng phân loại của tổ', b'lan 2')   # nội dung mới, tên giữ nguyên
