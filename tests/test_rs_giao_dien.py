"""Rà soát — giao diện chung (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): runner đếm việc xong một lần, build_argv so cả lệnh vừa xong,
chữ trên giao diện / tài liệu khớp hành vi, bảng lỗi của trang Hướng dẫn, mã chết.

Gộp ngày 02/11/2026 từ 11 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên test, docstring và mốc ngày của
file đó (docstring của lớp = docstring của file cũ). Các test AppTest của trang Streamlit đã bỏ cùng giao diện cũ (phần còn giá trị đã có
test API ở tests/api/)."""

import re
import shutil
import sys
import threading
from datetime import datetime
from pathlib import Path

import pytest

from conftest import load_script, ROOT
from test_rs_cac_buoc import _chay_b5, _dong_c2c_buoc5 as _dong, _phien

sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, huong_dan, runner  # noqa: E402


# ======================================================================== từ test_rs_c2b_khoi_dong_lai.py
# ---------------------------------------------------------------- T4-109: _reap từ hai luồng
def _chay_song_song(*viec):
    loi = {}

    def boc(i, f):
        def _():
            try:
                f()
            except BaseException as e:      # noqa: BLE001
                loi[i] = e
        return _

    ts = [threading.Thread(target=boc(i, f), daemon=True) for i, f in enumerate(viec)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in ts), 'luồng treo'
    return loi


class _HaiLanDau:
    """Barrier chỉ chặn HAI lượt gọi đầu (hai luồng đua), các lượt sau đi thẳng; quá hạn chờ thì đi tiếp (khi đã có khóa, luồng
    thứ hai không vào được tới đây trong lúc luồng đầu chờ)."""

    def __init__(self):
        self.rao, self.dem, self.khoa = threading.Barrier(2), 0, threading.Lock()

    def __call__(self):
        with self.khoa:
            self.dem += 1
            cho = self.dem <= 2
        if cho:
            try:
                self.rao.wait(timeout=2)
            except threading.BrokenBarrierError:
                pass


class TestC2bKhoiDongLai:
    """Rà soát 29/10 — cụm C2b: runner._reap đếm một việc hai lần (T4-109)."""

    def test_t4_109_reap_tu_hai_luong_chi_dem_mot_lan(self, tmp_path, monkeypatch):
        """_reap() được gọi từ luồng _pump và luồng giao diện (status()/finished_count()); kiểm `ended_at is None` rồi mới gán ở câu sau
        nên hai luồng cùng qua kiểm thì _finished tăng hai lần. Mong đợi: một việc kết thúc → finished_count() == 1."""
        r = runner.JobRunner(log_dir=tmp_path / 'logs')
        cho_poll, cho_now = _HaiLanDau(), _HaiLanDau()

        class ProcGia:
            returncode = 0
            pid = 1

            def poll(self):
                cho_poll()
                return 0

        class GioGia(datetime):
            @classmethod
            def now(cls, tz=None):
                cho_now()
                return datetime.now(tz)

        r._proc, r.started_at = ProcGia(), datetime.now()
        monkeypatch.setattr(runner, 'datetime', GioGia)
        loi = _chay_song_song(r.finished_count, r.status)
        assert not loi, f'luồng lỗi: {loi}'
        assert r.finished_count() == 1, f'_finished = {r._finished} cho MỘT việc'


# ======================================================================== từ test_rs_c4_rv.py (phần A: test_rv1_…)
GHI_DE = 'sẽ bị ghi đè'


class TestC4Rv:
    """Rà soát C4 — RV-1: cờ T6-202 chỉ bỏ cảnh báo 'sẽ bị ghi đè' khi lệnh Bước 1 sắp chạy trùng hẳn lệnh vừa xong. Chỉ dữ liệu giả."""

    def test_rv1_build_argv_so_ca_lenh_khong_chi_ma_phien(self, dia_ban_tam):
        """build_argv nhận lenh_vua_xong (argv của việc vừa xong trong runner): chỉ bỏ cảnh báo khi [script, *args] dựng ra trùng hẳn;
        khác --moi, --tdp hay --cu là cảnh báo như thường."""
        from core import commands
        cfg = dia_ban_tam
        td = cfg.thu_muc_dot('p1')
        td['PHAN_LOAI'].mkdir(parents=True)
        (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
        p = {'moi': 'a.xlsx', 'run_id': 'p1', 'tdp': 'A'}
        script, args, w = commands.build_argv(1, p)
        assert any(GHI_DE in x for x in w)
        lenh = [script, *args]
        assert not any(GHI_DE in x for x in commands.build_argv(1, {**p, 'lenh_vua_xong': lenh})[2])
        for doi in ({'moi': 'b.xlsx'}, {'tdp': 'B'}, {'cu': 'c.xlsx'}):
            assert any(GHI_DE in x for x in commands.build_argv(1, {**p, **doi, 'lenh_vua_xong': lenh})[2]), doi


# ======================================================================== từ test_rs_c3_chu_giao_dien.py
HD = ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md'


def _hoi_dap(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


class TestC3ChuGiaoDien:
    """Rà soát C3 (29/10/2026) — chữ trên giao diện / dòng lệnh khớp hành vi, và cảnh báo bảng rà soát cũ sau --phan-tich-lai.
    Dữ liệu đều bịa (địa bàn giả 't/p'), không gọi LibreOffice, Google hay 9router thật.

    T2-106  hai luồng không đè kết quả của nhau; từ 22/11/2026 cả hai không có ô mã phiên (Excel: máy tự chọn phiên Bước 1; hồ sơ quét:
            ocr_<đơn vị>) — tài liệu nói rõ.
    T2-107  cảnh báo Bước 4 Ép chạy lại nói "dời … _cu_ (không xóa)" (trước: "tích Ép chạy lại để xóa kết quả cũ" — trái help ô tích).
    T10-112 HUONG_DAN trỏ quy tắc cột sang câu Hỏi đáp (trước: README trong dau_vao/excel/ — không ai tạo).
    T8-903  --phan-tich-lai tạo ra_soat_moi_<giờ>, bảng cũ không đổi: lệnh in nhắc chọn bảng mới; Bước 5 trên bảng cũ in ⚠.
    """

    # ---------------------------------------------------------------- T2-106: phiên của hai luồng
    def test_t2_106_tai_lieu_khong_phai_dat_ma_phien(self):
        """Câu Hỏi đáp 'Có phải đặt mã phiên không?' (trang Hỏi đáp = HUONG_DAN mục 8) và Hướng dẫn chi tiết mục 4 nói cùng ý: luồng Excel
        máy tự chọn phiên, luồng hồ sơ quét ocr_<đơn vị>."""
        tl = _hoi_dap('Có phải đặt mã phiên không?')
        assert '`buoc_1`' in tl and '`ocr_<đơn vị>`' in tl and 'không đè kết quả của nhau' in tl, tl
        assert tl in HD.read_text(encoding='utf-8')
        muc4 = huong_dan.noi_dung('t/p').split('\n## 4. ')[1].split('\n## ')[0]
        assert 'không có ô mã phiên' in muc4 and '`ocr_<tên dạng mã>`' in muc4

    # ---------------------------------------------------------------- T2-107: Ép chạy lại dời, không xóa
    def test_t2_107_canh_bao_ep_chay_lai_noi_doi_khong_xoa(self, dia_ban_tam):
        _, a, w = commands.build_argv(4, {'don_vi': 'Bích Động', 'ghi_de': True})
        canh_bao = next(x for x in w if x.startswith('Ép chạy lại'))
        assert '--ghi-de' in a
        assert 'để xóa kết quả cũ' not in canh_bao and '_cu_<thời gian>/ (không xóa)' in canh_bao, canh_bao
        assert not [x for x in commands.build_argv(4, {'don_vi': 'Bích Động'})[2] if 'script sẽ từ chối' in x]   # theo đơn vị: không từ chối

    # ---------------------------------------------------------------- T10-112: không trỏ README trong dau_vao/
    def test_t10_112_huong_dan_khong_tro_readme_dau_vao(self):
        md = HD.read_text(encoding='utf-8')
        assert 'dau_vao/excel/README' not in md and 'README của thư mục đó' not in md
        assert '*Quét và đặt tên file thế nào?*' in md and '*Excel của tổ cần những gì?*' in md
        for p in (ROOT / 'docs' / 'loi-thuong-gap.md', ROOT / 'docs' / 'kien-truc.md'):
            t = p.read_text(encoding='utf-8')
            assert 'dau_vao/excel/README.md`' not in t.replace('`dau_vao/excel/` không có README', ''), p.name
        assert 'Mỗi thư mục dữ liệu có `README.md`' not in (ROOT / 'docs' / 'kien-truc.md').read_text(encoding='utf-8')

    # ---------------------------------------------------------------- T8-903: bảng rà soát cũ sau --phan-tich-lai
    def test_t8_903_bang_tao_sau_theo_gio_trong_ten(self):
        b5 = load_script('5_export_ocr_report.py')
        ten = ['ra_soat.xlsx', 'ra_soat_moi_20261029_090000.xlsx', 'ra_soat_moi_20261029_120000', 'ra_soat_cu_tay.xlsx']
        assert b5.bang_tao_sau('ra_soat.xlsx', ten) == ['ra_soat_moi_20261029_120000', 'ra_soat_moi_20261029_090000.xlsx']
        assert b5.bang_tao_sau(Path('x') / 'ra_soat_moi_20261029_090000.xlsx', ten) == ['ra_soat_moi_20261029_120000']
        assert b5.bang_tao_sau('ra_soat_moi_20261029_120000.xlsx', ten) == []
        assert b5.bang_tao_sau('ra_soat', ['ra_soat.xlsx']) == []
        assert b5.bang_tao_sau('bang_tu_dat.xlsx', ten) == []                 # bảng người dùng tự đặt tên: không biết thứ tự

    def test_t8_903_buoc5_tren_bang_cu_canh_bao_chon_bang_moi(self, dia_ban_tam, monkeypatch, capsys):
        """Phiên có ra_soat_moi_<giờ> (sau --phan-tich-lai) mà Bước 5 vẫn dùng ra_soat.xlsx mặc định → dòng ⚠ nêu bảng mới và cách chọn;
        chọn đúng bảng mới (--ra-soat) thì không cảnh báo."""
        td = _phien(dia_ban_tam, [_dong('HS1')])
        moi = td['DOT'] / 'ra_soat_moi_20261029_120000.xlsx'
        shutil.copy(td['RA_SOAT'], moi)
        _chay_b5(monkeypatch)
        out = capsys.readouterr().out
        assert '⚠ Phiên có bảng rà soát tạo sau bảng đang dùng (ra_soat_moi_20261029_120000.xlsx)' in out, out[-800:]
        assert f'--ra-soat "{moi}"' in out and 'Người kiểm sửa' in out
        # ra_soat.xlsx tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng) thì mới hơn ra_soat_moi_* mà tên không cho biết: câu dặn bỏ qua
        assert 'ra_soat.xlsx vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua' in out
        _chay_b5(monkeypatch, '--ra-soat', str(moi), '--out-dir', str(td['DOT'] / 'bao_cao_2'))   # cùng phút: thư mục báo cáo khác
        assert 'tạo sau bảng đang dùng' not in capsys.readouterr().out

    def test_t8_903_phan_tich_lai_in_nhac_chon_bang_moi(self, dia_ban_tam, monkeypatch, capsys):
        b4 = load_script('4_ocr_processor.py')
        monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat_moi_20261029_120000.xlsx', 3))
        monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--phan-tich-lai'])
        b4.main()
        out = capsys.readouterr().out
        assert 'Bước 5 chọn bảng ra_soat_moi_20261029_120000.xlsx' in out and '--ra-soat "' in out, out[-600:]
        monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat.xlsx', 3))      # phiên chưa có bảng: bảng đầu, không nhắc
        b4.main()
        assert 'Bước 5 chọn bảng' not in capsys.readouterr().out

    @pytest.mark.parametrize('tep', ['docs/HUONG_DAN_SU_DUNG.md', 'docs/cac-buoc.md', 'docs/bao-tri.md', 'docs/loi-thuong-gap.md'])
    def test_t8_903_tai_lieu_nhac_chon_bang_moi_sau_phan_tich_lai(self, tep):
        assert 'Phiên có bảng rà soát tạo sau bảng đang dùng' in (ROOT / tep).read_text(encoding='utf-8'), tep


# ======================================================================== từ test_rs_c2rv_tai_lieu.py
CAU = (
    'Không đọc được tong_ket.json',                        # Bước 5, T8-204
    'Không đọc được manifest.json',                        # Bước 5, T8-204
)


class TestC2rvTaiLieu:
    """Rà soát C2 (sửa sau review, RV-3): bảng lỗi của trang Hướng dẫn trong app (ui/core/huong_dan.py) và HUONG_DAN_SU_DUNG.md cùng nêu
    các thông báo mới của C2a / C2c mà người vận hành gặp (CLAUDE.md của dự án: hai bản phải khớp)."""

    def test_rv3_hai_ban_huong_dan_cung_neu_thong_bao_moi(self):
        app = huong_dan.noi_dung('t/p')
        md = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        thieu = [(ten, c) for ten, nd in (('ui/core/huong_dan.py', app), ('HUONG_DAN_SU_DUNG.md', md)) for c in CAU if c not in nd]
        assert not thieu, thieu


# ======================================================================== từ test_rs_c6_giao_dien.py
# ---------------------------------------------------------------- T9-104: mã chết
NGHI = [('ui/core/images.py', 'crop_bytes'), ('ui/core/images.py', 'zoom_box'),
        ('ui/core/image_viewer.py', 'HEIGHTS'), ('ui/core/paths.py', 'list_dgn')]


def _so_lan(ten):
    pat = re.compile(r'\b' + re.escape(ten) + r'\b')
    return sum(len(pat.findall(p.read_text(encoding='utf-8', errors='replace')))
               for p in ROOT.rglob('*.py')      # bỏ worktree (.claude/), thư mục dựng gói (.dong_goi/: bản sao Python, tests/)
               # và ba-nin-quet/ (app Bá Nin Quét riêng, build/ của nó có thể rất lớn)
               if not {'.claude', '.dong_goi', 'ba-nin-quet'} & set(p.relative_to(ROOT).parts) and p.name != Path(__file__).name)


class TestC6GiaoDien:
    """Rà soát C6 — mã chết (T9-104). Chép từ hunter T9.

    Khác bản hunter:
    - T9-104: hunter đếm bốn tên mã chết phải có nơi gọi (> 1 lần); bản sửa xóa chúng, nên test kiểm "tên nào còn định nghĩa thì phải có
      nơi dùng" — chặn tái phát, không đòi tên phải tồn tại."""

    @pytest.mark.ma_nguon
    def test_control_ham_dang_dung_co_nguoi_goi(self):
        """CONTROL: images.jpeg_size và paths.list_ban_do (cùng file) có nơi gọi — cách đếm không sai."""
        assert _so_lan('jpeg_size') > 1 and _so_lan('list_ban_do') > 1

    @pytest.mark.ma_nguon
    @pytest.mark.parametrize('file,ten', NGHI)
    def test_t9_104_ten_khong_ai_goi(self, file, ten):
        """T9-104. Bốn tên chỉ xuất hiện ở dòng định nghĩa (không ai gọi, không test) — tên nào còn định nghĩa thì phải có nơi dùng."""
        if not re.search(r'^(def ' + re.escape(ten) + r'\b|' + re.escape(ten) + r'\s*=)', (ROOT / file).read_text(encoding='utf-8'), re.M):
            return
        n = _so_lan(ten)
        assert n > 1, f'{file}: {ten} chỉ xuất hiện {n} lần (chính dòng định nghĩa) — không ai gọi, không test'
