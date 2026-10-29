"""Rà soát C5a — VÙNG TẠM (chép từ hunter T3a, T4b): `chay_tren_kho.py --tiep-tuc` (= nút ⬆ Đẩy tiếp lên kho) đụng vào job chạy ngoài
runner (CLI, --tham-gia ở terminal) — T3-101, T4-210; khóa của job vừa bị Dừng chặn chính Đẩy tiếp — T3-105. Drive giả, không mạng,
không time.sleep làm bằng chứng."""

import subprocess
import sys

import pytest

import chay_tren_kho
import config
from kho import khoa, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from test_giao_dien_kho import kg  # noqa: F401 — fixture kg (Drive + Sheets giả, chế độ kho, thanh bên)

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    """Drive giả: địa bàn t/p + _he_thong chia (sửa) cho An và Bình; vùng tạm dưới tmp_path; GiuKhoa không nhịp tim, không chờ."""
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
    return m


@pytest.fixture
def tien_trinh_song():
    """Tiến trình con còn sống suốt test — thay cho script bước đang chạy ngoài runner (PID ghi ở pid_script của vùng tạm)."""
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
    yield p
    p.kill()
    p.wait()


def _pid_chet():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait()
    return p.pid


def _job_dang_chay(buoc, ma_phien, script, tham_so, pid):
    vt = vung_tam.tao(buoc, ma_phien, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', dia_ban=DB, vai='nguoi', script=script, tham_so=tham_so, pid_script=pid)
    return vt


# ---------------------------------------------------------------- T3-101: --tiep-tuc đụng job đang sống
def test_t3_101a_tiep_tuc_khong_xoa_vung_tam_cua_job_dang_song_buoc_khong_khoa(mc, tien_trinh_song, capsys):
    """T3-101 (A.xung_dot_luong#10; vung_tam.py:129-135, chay_tren_kho.py:251-277,294-306 @6e7ed15). Bước 4 --tham-gia chạy ở
    terminal (kế hoạch không khóa, không đẩy) đang OCR trong vùng tạm; trên giao diện cùng máy bấm ⬆ Đẩy tiếp lên kho
    (= chay_tren_kho.py --tiep-tuc; nút chỉ bị khóa theo runner nên vẫn bấm được). ĐÚNG mong đợi: job còn PID sống (pid_script)
    thì bỏ qua / từ chối, vùng tạm còn nguyên. SAI hiện tại: đẩy rỗng, kiểm, rồi xóa cả vùng tạm đang OCR."""
    vt = _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
    f = vt.cuc_bo(f'{DB}/dot/p1/ho_so/HS1/HS1.json')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'{"dang": "ocr"}')
    ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
    out = capsys.readouterr().out
    assert tien_trinh_song.poll() is None                                   # script vẫn đang chạy
    assert vt.goc.exists() and f.exists(), (f'vùng tạm của job đang sống (PID {tien_trinh_song.pid}) bị xóa — '
                                            f'mã thoát {ma}; log:\n{out}')
    assert [v.job for v in vung_tam.con_sot()] == [vt.job]


def test_t3_101b_tiep_tuc_khong_de_trang_thai_cua_job_dang_song_buoc_co_khoa(mc, tien_trinh_song, capsys):
    """T3-101 (A.xung_dot_luong#10; chay_tren_kho.py:181-193 @6e7ed15). Bước 1 chạy bằng CLI (ngoài runner) đang ở pha 'chay' và
    còn giữ khóa phiên; --tiep-tuc trên cùng máy gặp KhoDangGiu → _xu_ly_loi ghi pha='loi' + câu lỗi vào trang_thai.json CỦA JOB
    ĐANG SỐNG (đọc-sửa-ghi không khóa, đua với ghi_trang_thai của job đó). ĐÚNG mong đợi: không đụng vào job còn PID sống."""
    vt = _job_dang_chay(1, 'p1', '1_process_land_data.py', ['--moi', 'x.xlsx', '--dot', 'p1'], tien_trinh_song.pid)
    cli = kho_cua(mc, AN, viec=vt.job)
    k = khoa.gianh_khoa(cli, f'{DB}:phien_p1_excel', cho=0)
    assert k is not None
    ma = chay_tren_kho.main(['--tiep-tuc', vt.job], kho=kho_cua(mc, AN))
    out = capsys.readouterr().out
    st = vt.trang_thai()
    assert khoa.con_giu(cli, k)                                              # khóa của job sống vẫn còn (không bị đụng)
    assert st.get('pha') == 'chay' and 'loi' not in st, (f'trang_thai.json của job đang sống bị ghi đè: pha={st.get("pha")!r}, '
                                                          f'loi={st.get("loi")!r} (mã {ma});\n{out}')


# ---------------------------------------------------------------- T3-105: Đẩy tiếp sau khi Dừng bị chính khóa của job chết chặn
def test_t3_105_day_tiep_sau_khi_dung_bi_chinh_khoa_cua_job_chet_chan(mc, capsys):
    """T3-105 (láng giềng A.xung_dot_luong#24/#26; chay_tren_kho.py:196-207,271-272 @6e7ed15). Bấm Dừng (taskkill /T /F) lúc bộ chạy
    đang đẩy: GiuKhoa.__exit__ không chạy, khóa của chính job đó còn hạn tới 10 phút; _mo chỉ dọn khóa HẾT HẠN. Thanh bên hiện
    "1 lần chạy chưa đẩy xong" + nút ⬆ Đẩy tiếp → --tiep-tuc giành lại đúng khóa đó → KhoDangGiu 'Đang có người giữ…: an@gmail.com
    (MAY01…)' — chính mình. ĐÚNG mong đợi: khóa mang gj = job này (cùng máy, cùng Gmail, job đã chết) được nhận lại / bỏ rồi đẩy
    tiếp xong (mã 0, kết quả lên kho, vùng tạm xóa)."""
    vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='day', dia_ban=DB, vai='nguoi', script='1_process_land_data.py', tham_so=['--dot', 'p1'], ma_thoat=0,
                      pid_script=_pid_chet())
    f = vt.cuc_bo(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'ket qua')
    chet = kho_cua(mc, AN, viec=vt.job)
    assert khoa.gianh_khoa(chet, f'{DB}:phien_p1_excel', cho=0) is not None     # khóa còn hạn của job vừa bị Dừng
    ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
    out = capsys.readouterr().out
    assert ma == 0 and not vt.goc.exists(), f'Đẩy tiếp thất bại vì khóa của chính job đã chết (mã {ma}):\n{out}'
    assert kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None


# ---------------------------------------------------------------- T4-210: con_sot() trả cả job đang sống
def test_t4_210_con_sot_tra_ca_job_dang_song(kg, tien_trinh_song):
    """T4-210 (bản hunter T4b, sửa tiền đề). Vùng tạm pha 'chay' với pid_script ĐANG SỐNG (Bước 4 --tham-gia ở terminal) không phải
    'dở dang': thanh bên (kho_ui.tom_tat → 'N lần chạy trên máy này chưa đẩy xong' + nút ⬆ Đẩy tiếp) phải bỏ qua job sống. Bản hunter
    đòi chính con_sot() bỏ job sống — sai tiền đề: nút Hủy đọc bản đồ (5_ban_do._huy_doc_kho) và giai_phong_cua_may cần con_sot() thấy
    job sống, nên con_sot() giữ nguyên, lọc ở thanh bên (VungTam.dang_song)."""
    from test_giao_dien_kho import THANH_BEN, AppTest
    from core import kho_ui
    song = _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
    do_dang = vung_tam.tao(1, 'p2', han_che_quyen=False)
    do_dang.ghi_trang_thai(pha='loi', dia_ban=DB, vai='nguoi', pid_script=_pid_chet())
    assert song.dang_song() and not do_dang.dang_song()
    assert sorted(v.job for v in vung_tam.con_sot()) == sorted([song.job, do_dang.job])     # Hủy / giải phóng khóa vẫn thấy job sống
    assert [v.job for v in kho_ui.tom_tat()['vung_tam']] == [do_dang.job], 'thanh bên đếm cả vùng tạm của job đang chạy'
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('1 lần chạy trên máy này chưa đẩy xong' in w.value for w in at.warning), [w.value for w in at.warning]


def test_t4_210_chi_job_song_thi_thanh_ben_khong_bao(kg, tien_trinh_song):
    """T4-210: chỉ có job đang sống (Bước 4 --tham-gia ở terminal) → thanh bên không báo 'chưa đẩy xong', không có nút ⬆ Đẩy tiếp."""
    from test_giao_dien_kho import THANH_BEN, AppTest
    _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert not [w.value for w in at.warning if 'chưa đẩy xong' in w.value] and not [b for b in at.button if b.key == 'kho_tiep_tuc']


def test_t4_210_vung_tam_biet_job_dang_song(tmp_path, monkeypatch):
    """T4-210 / T3-101: VungTam.dang_song() — PID bộ chạy (pid_bo_chay, ghi lúc tạo) hoặc PID script (pid_script) còn là tiến trình
    python đang chạy; PID đã chết thì không; bộ chạy hiện tại (cùng tiến trình) không tính là job khác đang sống."""
    import os
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
    assert vt.trang_thai()['pid_bo_chay'] == os.getpid() and not vt.dang_song()
    vt.ghi_trang_thai(pha='chay', pid_script=_pid_chet())
    assert not vt.dang_song()
    vt.ghi_trang_thai(pid_script=os.getpid())
    assert vt.dang_song()


def _lui_gio_trang_thai(vt, giay):
    """trang_thai.json như được ghi từ `giay` giây trước (PID ghi lúc đó)."""
    import os
    import time
    p = vt.goc / '_kho' / 'trang_thai.json'
    t = time.time() - giay
    os.utime(p, (t, t))


def test_rv3_pid_script_cap_lai_cho_python_khac_sau_mat_dien_khong_coi_la_dang_chay(tmp_path, monkeypatch, tien_trinh_song):
    """RV-3 (rà soát vung_tam.dang_song): mất điện khi Bước 4 đang ở pha 'chay' (pid_script=P ghi một giờ trước). Khởi động lại máy,
    Windows cấp đúng PID P cho một python khác (máy chủ Streamlit, job runner…) → trước khi sửa dang_song() thấy 'P còn là python' nên
    coi job còn sống mãi: '⬆ Đẩy tiếp lên kho' báo 'đang chạy ở tiến trình khác… chờ nó xong', 'Giải phóng khóa của máy này' giữ khóa.
    MONG ĐỢI: tiến trình mang PID ra đời SAU lúc ghi PID là PID tái dùng — coi như đã chết."""
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_script=tien_trinh_song.pid, dia_ban=DB)
    _lui_gio_trang_thai(vt, 3600)
    assert not vt.dang_song(), f'PID {tien_trinh_song.pid} (python tạo sau lúc ghi PID một giờ) bị coi là job còn chạy'


def test_rv3_bo_chay_moi_mang_dung_pid_script_cu_khong_coi_la_dang_chay(tmp_path, monkeypatch):
    """RV-3 (trường hợp hẹp): bộ chạy --tiep-tuc mới được cấp đúng PID của script cũ — trước khi sửa _pid_song trả True ngay ở nhánh
    pid == os.getpid(). MONG ĐỢI: tiến trình hiện tại ra đời sau lúc ghi pid_script → không tính là job đang sống."""
    import os
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_script=os.getpid(), dia_ban=DB)
    _lui_gio_trang_thai(vt, 30 * 86400)                     # ghi PID từ trước khi tiến trình pytest này ra đời
    assert not vt.dang_song()


def test_control_rv3_pid_script_ghi_sau_khi_tien_trinh_ra_doi_van_song(tmp_path, monkeypatch, tien_trinh_song):
    """CONTROL: script chạy ngoài runner (PID ghi sau khi tiến trình ra đời, như chay_tren_kho._chay_script) → vẫn là job đang sống."""
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_script=tien_trinh_song.pid, dia_ban=DB)
    assert vt.dang_song()
