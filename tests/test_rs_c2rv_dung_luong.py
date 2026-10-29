"""Rà soát C2 (sửa sau review, RV-1 của T7-102): bản ghi _he_thong/dung_luong.json lạ dạng không chỉ làm vỡ thanh bên mà cả bộ chạy
kho (chay_tren_kho._kiem_dung_luong, gọi ở mọi lần chạy bước và ở ⬆ Đẩy tiếp) và Bước 0 (kho/kiem_tra._dung_luong_kho) — hai nơi chỉ
bắt KhoLoi. ĐÚNG mong đợi: dung_luong.doc_ban_ghi_kho bỏ trường lạ (máy quản trị chạy mã mới hơn thêm trường), bản ghi không đọc được
(JSON cụt, thiếu trường / sai kiểu, 'luc' khác dạng) → dung_luong.BanGhiHong (một KhoLoi); bộ chạy không chặn đẩy, Bước 0 báo ⚠.
Drive giả (MayChuGia), không mạng."""

import json
from datetime import datetime, timezone

import pytest

import chay_tren_kho
from kho import dung_luong, kiem_tra, vung_tam
from test_rs_c5a_bo_chay import AN, ARGV1, DB, KHO, chay_buoc1, kho_cua, mc  # noqa: F401 — mc là fixture dùng lại

GB = 1024 ** 3
KQ = f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'


def _ban_ghi(**doi):
    d = {'email': KHO, 'gioi_han': 100 * GB, 'da_dung': 50 * GB, 'trong_drive': 40 * GB, 'thung_rac': 0,
         'luc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    d.update(doi)
    return json.dumps(d).encode()


LA = {
    'them_truong': lambda: _ban_ghi(con_trong=50 * GB),                       # máy quản trị chạy mã mới hơn
    'json_hong': lambda: b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10',     # sửa tay trên Drive / file cụt
    'luc_khac_dang': lambda: _ban_ghi(luc='2026-10-29 08:00:00'),              # giờ không đúng dạng ...Z
    'kieu_sai': lambda: _ban_ghi(gioi_han='100'),                              # số ghi thành chuỗi khi sửa tay
}
HONG = ('json_hong', 'luc_khac_dang', 'kieu_sai')


@pytest.mark.parametrize('ten', list(LA))
def test_rv1_bo_chay_ban_ghi_dung_luong_la_van_day(mc, capsys, ten):
    """Bước 1 chế độ kho chạy xong, tới _day_va_kiem → _kiem_dung_luong: trước bản sửa TypeError / ValueError lọt khỏi main(),
    kết quả kẹt trong vùng tạm. Kho mới dùng 50 % nên phải đẩy bình thường, mã 0."""
    kho_cua(mc, KHO).ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
    ma = chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1)
    out = capsys.readouterr().out
    assert ma == 0 and kho_cua(mc, KHO).thong_tin(KQ) is not None, f'[{ten}] mã {ma}:\n{out}'
    assert vung_tam.con_sot() == []


@pytest.mark.parametrize('ten', list(LA))
def test_rv1_day_tiep_ban_ghi_dung_luong_la_van_day(mc, capsys, ten):
    """Bị chặn vì kho 96 % (vùng tạm giữ lại), rồi bản ghi thành lạ dạng → bấm ⬆ Đẩy tiếp lên kho (--tiep-tuc) phải đẩy được."""
    ky = kho_cua(mc, KHO)
    dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * GB, da_dung=96 * GB, trong_drive=96 * GB,
                                                       thung_rac=0))
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
    ky.ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
    ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
    out = capsys.readouterr().out
    assert ma == 0 and vung_tam.con_sot() == [] and ky.doc_bytes(KQ) == b'phan loai', f'[{ten}] mã {ma}:\n{out}'


@pytest.mark.parametrize('ten', HONG)
def test_rv1_buoc0_ban_ghi_dung_luong_khong_doc_duoc_bao_vang(mc, ten):
    """Bước 0 mục [0]: trước bản sửa _dung_luong_kho ném TypeError / ValueError (kiem_kho chỉ bắt KhoLoi / ImportError) → traceback.
    ĐÚNG: một dòng ⚠ nói bản ghi không đọc được, báo quản trị."""
    kho_cua(mc, KHO).ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
    dong = []
    kiem_tra._dung_luong_kho(lambda lv, msg: dong.append((lv, msg)), kho_cua(mc, AN), None)
    assert [lv for lv, _ in dong] == [kiem_tra.WARN] and 'không đọc được' in dong[0][1] and 'quản trị' in dong[0][1], dong


def test_rv1_ban_ghi_them_truong_doc_duoc_va_van_chan_tu_95(mc, capsys):
    """Trường lạ (mã mới hơn của máy quản trị) bị bỏ qua: số liệu vẫn dùng được — Bước 0 báo dung lượng, bộ chạy vẫn chặn khi ≥ 95 %."""
    ky = kho_cua(mc, KHO)
    ky.ghi_bytes(dung_luong.BAN_GHI_KHO, _ban_ghi(da_dung=96 * GB, con_trong=4 * GB))
    dl = dung_luong.doc_ban_ghi_kho(kho_cua(mc, AN))
    assert (dl.gioi_han, dl.da_dung) == (100 * GB, 96 * GB) and not dung_luong.ban_ghi_cu(dl)
    dong = []
    kiem_tra._dung_luong_kho(lambda lv, msg: dong.append((lv, msg)), kho_cua(mc, AN), None)
    assert dong and dong[0][0] == kiem_tra.ERR and 'Kho gần đầy' in dong[0][1], dong
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
    assert 'Kho gần đầy' in capsys.readouterr().out and ky.thong_tin(KQ) is None
