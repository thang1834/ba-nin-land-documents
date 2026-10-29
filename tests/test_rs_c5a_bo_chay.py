"""Rà soát C5a — BỘ CHẠY (chép từ hunter T3a): kho ≥ 95 % dung lượng thì bộ chạy CHẶN đẩy (quyết định người dùng 29/10 — T3-106):
báo 'Kho gần đầy', giữ vùng tạm, Đẩy tiếp sau khi quản trị dọn. CONTROL: ngưỡng báo 80 % / 95 %. Drive giả, không mạng."""

import pytest

import chay_tren_kho
import config
from kho import dung_luong, khoa, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'
ARGV1 = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py',
         '--moi', 'kho:dau_vao/excel/TDP X.xlsx', '--dot', 'p1']


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO)
    for p in (DB, '_he_thong'):
        fid = k.dam_bao_diem_vao(p).id
        m.chia_se(fid, AN, 'writer')
        m.chia_se(fid, BINH, 'writer')
    k.ghi_bytes(f'{DB}/dau_vao/excel/TDP X.xlsx', b'excel tdp')
    return m


def chay_buoc1(script, tham_so, vt, dia_ban):
    f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b'phan loai')
    return 0


# ---------------------------------------------------------------- T3-106: kho ≥ 95 % chỉ báo, bộ chạy vẫn đẩy
def test_t3_106_kho_tu_95_phan_tram_bo_chay_phai_chan_day(mc, capsys):
    """T3-106 (A.mau_rui_ro dung_luong.py:12,53-62; chay_tren_kho.py:104-139 @6e7ed15). Tài liệu hứa kho ≥ 95 % 'chặn đẩy thêm'
    (HUONG_DAN_SU_DUNG.md:72,492; docs/kho-drive.md:120,465; ui/core/huong_dan.py:89,449) và hằng số tên NGUONG_CHAN 'chặn đẩy thêm'.
    Máy quản trị đã ghi _he_thong/dung_luong.json = 96 %, mọi máy đọc ra mức ✗. ĐÚNG theo tài liệu: bộ chạy không đẩy, báo 'Kho gần
    đầy', giữ vùng tạm để Đẩy tiếp sau khi quản trị dọn. SAI hiện tại: đẩy bình thường, mã 0 (không nơi nào gọi danh_gia_kho trong
    bộ chạy)."""
    ky = kho_cua(mc, KHO)
    gb = 1024 ** 3
    dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=96 * gb, trong_drive=96 * gb,
                                                       thung_rac=0))
    muc, cau = dung_luong.danh_gia_kho(dung_luong.doc_ban_ghi_kho(kho_cua(mc, AN)))
    assert muc == dung_luong.ERR and 'Kho gần đầy' in cau            # tiền đề: máy An đọc ra mức 'chặn'
    ma = chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1)
    out = capsys.readouterr().out
    da_day = ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None
    assert ma != 0 and 'Kho gần đầy' in out and not da_day, f'kho 96 % mà bộ chạy vẫn đẩy (mã {ma}, đã lên kho: {da_day}):\n{out}'


def test_control_danh_gia_kho_bao_vang_tu_80_do_tu_95(mc):
    """CONTROL (dung_luong.py:53-62): hàm đánh giá trả đúng mức; thanh bên (kho_ui.py:724-726) và Bước 0 (kiem_tra.py:130) hiện câu
    này — phần 'báo' có thật, chỉ phần 'chặn' là chưa (T3-106)."""
    gb = 1024 ** 3
    dl = lambda pt: dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=pt * gb, trong_drive=pt * gb, thung_rac=0)   # noqa: E731
    assert dung_luong.danh_gia_kho(dl(79))[0] == dung_luong.OK
    assert dung_luong.danh_gia_kho(dl(80))[0] == dung_luong.WARN
    assert dung_luong.danh_gia_kho(dl(95))[0] == dung_luong.ERR
    assert dung_luong.danh_gia_kho(dl(90), them=5 * gb)[0] == dung_luong.ERR     # tính cả phần sắp đẩy


def test_t3_106_day_tiep_sau_khi_quan_tri_don(mc, capsys):
    """T3-106 (chốt người dùng): bị chặn vì kho ≥ 95 % thì vùng tạm giữ lại; quản trị dọn xong (bản ghi dung lượng mới < 95 %) bấm
    ⬆ Đẩy tiếp (--tiep-tuc) → đẩy, kiểm, xóa vùng tạm, mã 0."""
    ky = kho_cua(mc, KHO)
    gb = 1024 ** 3
    dl = lambda pt: dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=pt * gb, trong_drive=pt * gb, thung_rac=0)   # noqa: E731
    dung_luong.ghi_ban_ghi_kho(ky, dl(96))
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
    con = vung_tam.con_sot()
    assert [v.trang_thai()['pha'] for v in con] == ['loi'] and 'Kho gần đầy' in capsys.readouterr().out
    dung_luong.ghi_ban_ghi_kho(ky, dl(60))                                         # quản trị dọn _cu_* / thùng rác
    assert chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN)) == 0
    assert vung_tam.con_sot() == [] and ky.doc_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') == b'phan loai'


def test_t3_106_ban_ghi_cu_khong_chan(mc, capsys, monkeypatch):
    """T3-106: bản ghi dung lượng cũ quá 1 giờ (việc nền máy quản trị dừng) không đủ căn cứ để chặn — bộ chạy vẫn đẩy (Bước 0 và thanh
    bên đã báo việc nền không cập nhật)."""
    ky = kho_cua(mc, KHO)
    gb = 1024 ** 3
    dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=96 * gb, trong_drive=96 * gb, thung_rac=0))
    monkeypatch.setattr(dung_luong, 'ban_ghi_cu', lambda dl, bay_gio=None: True)
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 0
    assert ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None
