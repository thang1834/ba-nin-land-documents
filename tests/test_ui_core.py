"""Lớp lõi giao diện: dựng lệnh từng bước và chạy/dừng tiến trình con với log trực tiếp."""

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, logview, runner  # noqa: E402


def test_build_argv_each_stage(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    s, a, w = commands.build_argv(0, {'moi': 'a.xlsx', 'incoming': 'dau_vao/ho_so_quet', 'dot': 'd1'})
    assert s == '0_kiem_tra.py' and a == ['--moi', 'a.xlsx', '--incoming', 'dau_vao/ho_so_quet', '--dot', 'd1']
    _, a, _ = commands.build_argv(0, {'incoming': 'dau_vao/ho_so_quet', 'sap_xep': True})
    assert a == ['--incoming', 'dau_vao/ho_so_quet', '--sap-xep']
    assert '--sap-xep' not in commands.build_argv(0, {'sap_xep': True})[1]          # không có incoming thì không sắp xếp
    # Bước 0 theo luồng: --luong đứng đầu, chỉ đầu vào của luồng đó; thiếu đầu vào chính vẫn dựng lệnh, chỉ cảnh báo (script báo ✗)
    _, a, w = commands.build_argv(0, {'luong': 'excel', 'moi': 'a.xlsx', 'incoming': 'x', 'sap_xep': True, 'dot': 'd1'})
    assert a == ['--luong', 'excel', '--moi', 'a.xlsx', '--dot', 'd1'] and not w
    _, a, w = commands.build_argv(0, {'luong': 'ocr', 'moi': 'a', 'incoming': 'x', 'sap_xep': True, 'dot': 'd1'})
    assert a == ['--luong', 'ocr', '--incoming', 'x', '--dot', 'd1', '--sap-xep'] and not w
    _, a, w = commands.build_argv(0, {'luong': 'excel', 'dot': 'd1'})
    assert a == ['--luong', 'excel', '--dot', 'd1'] and any('File TDP mới' in x for x in w)
    _, a, w = commands.build_argv(0, {'luong': 'ocr'})
    assert a == ['--luong', 'ocr'] and any('hồ sơ quét' in x for x in w)
    _, a, w = commands.build_argv(0, {'luong': 'ocr', 'don_vi': ' Bích  Động ', 'sap_xep': True})     # OCR theo đơn vị: script tự suy
    assert a == ['--luong', 'ocr', '--don-vi', 'Bích Động', '--sap-xep'] and not w                  # phiên ocr_<…> và thư mục nguồn
    with pytest.raises(ValueError):
        commands.build_argv(0, {'luong': 'khac'})
    s, a, w = commands.build_argv(1, {'moi': 'dau_vao/excel/a.xlsx', 'run_id': 'dot1', 'tdp': 'A'})
    assert a[:2] == ['--moi', 'dau_vao/excel/a.xlsx'] and a[-5:] == ['--dot', 'dot1', '--tdp', 'A', '--roi-buoc-2']         and any('Chưa chọn File TDP cũ để gộp' in x for x in w)
    assert any(x.startswith('Phân loại xong tự chạy Bước 2') for x in w)     # 16/11/2026: Bước 1 xong tự thêm thửa vào sổ theo dõi
    with pytest.raises(ValueError):
        commands.build_argv(1, {'run_id': 'x'})
    with pytest.raises(ValueError):                                   # giao diện phải đưa tên TDP, không để script tự suy
        commands.build_argv(1, {'moi': 'dau_vao/excel/TDP A_1.xlsx', 'run_id': 'dot1'})
    pl = cfg.thu_muc_dot('dot1')['PHAN_LOAI']
    pl.mkdir(parents=True)
    (pl / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    _, a, w = commands.build_argv(1, {'moi': 'a', 'cu': 'b', 'da_xu_ly': 'c', 'run_id': 'dot1', 'tdp': 'Bích Động'})
    assert any('đã có kết quả' in x for x in w) and a[-3:] == ['--tdp', 'Bích Động', '--roi-buoc-2']
    # đợt Bước 1 mới nhất mỗi TDP: theo lúc chạy Bước 1 (mtime PHAN_LOAI_DAT), không theo mtime thư mục đợt; gom không phân biệt hoa/thường
    import json, os, time
    from core import paths
    for m, tdp, moc in (('dot1', 'Bích Động', 100), ('dot2', 'BÍCH ĐỘNG', 200), ('dot3', 'Dục Quang', 150)):
        td = cfg.thu_muc_dot(m)
        td['PHAN_LOAI'].mkdir(parents=True, exist_ok=True)
        (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
        (td['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({'tdp': tdp}), encoding='utf-8')
        t = time.time() - 1000 + moc
        os.utime(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE, (t, t))
    os.utime(cfg.thu_muc_dot('dot1')['DOT'], None)                        # thư mục dot1 vừa được "chạm" (lưu rà soát…)
    assert paths.list_tdp() == {'BÍCH ĐỘNG': ['dot2', 'dot1'], 'Dục Quang': ['dot3']}
    assert [m for m, _ in paths.list_dot()][0] == 'dot1'                 # danh sách đợt vẫn theo thư mục mới sửa
    s, a, _ = commands.build_argv(2, {'run_id': 'dot1'})
    assert s == '2_gcn_tracker.py' and a[0] == '--input' and a[1] == str(pl / cfg.PHAN_LOAI_FILE)
    # Bước 4 OCR mới theo đơn vị (giao diện chỉ còn OCR mới + Chỉ tạo lại bảng rà soát): --don-vi, phiên do script suy
    s, a, w = commands.build_argv(4, {'don_vi': 'Bích Động', 'batch_id': 'ocr_bich_dong', 'engine': 'llm', 'workers': 4})
    assert s == '4_ocr_processor.py' and a == ['--don-vi', 'Bích Động', '--engine', 'llm', '--workers', '4'] and not w
    _, a, _ = commands.build_argv(4, {'don_vi': 'Bích Động', 'sap_xep': False})
    assert '--khong-sap-xep' in a and '--ghi-de' not in a
    s, a, _ = commands.build_argv(4, {'batch_id': 'b1', 'phan_tich_lai': True})
    assert a == ['--dot', 'b1', '--phan-tich-lai']
    assert commands.build_argv(4, {'batch_id': 'phien_cu', 'chi_tao_ra_soat': True, 'don_vi': 'X'})[1] == ['--dot', 'phien_cu',
                                                                                                         '--chi-tao-ra-soat']
    with pytest.raises(ValueError, match='đơn vị OCR'):
        commands.build_argv(4, {'batch_id': 'b1'})
    with pytest.raises(ValueError, match='không dùng được'):
        commands.build_argv(4, {'don_vi': 'a:b'})
    with pytest.raises(ValueError, match='chọn phiên'):
        commands.build_argv(4, {'chi_tao_ra_soat': True})
    # Ép chạy lại: --ghi-de, cảnh báo nói dời kết quả cũ của phiên ocr_<đơn vị> vào _cu_ (không xóa), OCR lại cả đơn vị
    _, a, w = commands.build_argv(4, {'don_vi': 'Bích Động', 'ghi_de': True})
    assert '--ghi-de' in a and any('Ép chạy lại' in x and 'dot/ocr_bich_dong/_cu_<thời gian>/ (không xóa)' in x
                                   and 'tất cả hồ sơ của đơn vị Bích Động' in x for x in w), w
    assert commands.ket_qua_duong_dan(4, {'batch_id': 'b1'}).replace('\\', '/').endswith('t/p/dot/b1/ra_soat.xlsx')
    s, a, w = commands.build_argv(5, {'batch_id': 'b1', 'ra_soat': str(tmp_path / 'ra_soat_moi_1.xlsx'), 'tach_chua_dat': True})
    assert '--ra-soat' in a and '--tach-chua-dat' in a and any('Chưa đạt chuẩn' in x for x in w)
    s, a, _ = commands.build_argv(5, {'batch_id': 'b1', 'ra_soat': str(tmp_path / 'ra_soat.xlsx')})
    assert '--ra-soat' not in a


def test_runner_streams_log_and_rejects_parallel(tmp_path, monkeypatch):
    r = runner.JobRunner(log_dir=tmp_path / 'logs')
    # script giả in tiếng Việt từng dòng
    script = tmp_path / 'in.py'
    script.write_text("import time\nfor i in range(3):\n    print(f'dòng {i} có dấu')\n    time.sleep(0.2)\n", encoding='utf-8')
    monkeypatch.setattr(runner.paths, 'SCRIPTS', tmp_path)
    r.start('thử', 'in.py', [])
    with pytest.raises(RuntimeError):
        r.start('thử 2', 'in.py', [])
    assert r.wait(timeout=20) == 0
    log = r.tail()
    assert 'dòng 0 có dấu' in log and log.index('dòng 0') < log.index('dòng 2') and 'mã thoát 0' in log
    assert r.finished_count() == 1 and r.status()['running'] is False
    assert (tmp_path / 'logs').glob('*.log')


def test_runner_loi_khoi_chay_khong_doi_trang_thai(tmp_path, monkeypatch):
    """Lỗi 10/11/2026: nhãn / argv / ended_at=None đặt TRƯỚC Popen — Popen ném lỗi thì _proc vẫn là việc cũ, lần _reap kế gán mã thoát
    của việc cũ cho nhãn mới và tăng finished_count (báo "xong" giả). Nay lỗi khởi chạy → RuntimeError câu tiếng Việt, trạng thái giữ."""
    script = tmp_path / 'ok.py'
    script.write_text("print('xong')\n", encoding='utf-8')
    monkeypatch.setattr(runner.paths, 'SCRIPTS', tmp_path)
    r = runner.JobRunner(log_dir=tmp_path / 'logs')
    r.start('việc cũ', 'ok.py', [])
    assert r.wait(timeout=20) == 0
    truoc, dem = r.status(), r.finished_count()
    r.python = str(tmp_path / 'khong_co_python.exe')
    with pytest.raises(RuntimeError, match='Không khởi chạy được "việc mới"'):
        r.start('việc mới', 'ok.py', ['--x'])
    assert r.status() == truoc and r.finished_count() == dem and 'xong' in r.tail()
    with pytest.raises(RuntimeError, match='Không khởi chạy được'):
        r.start('env hỏng', 'ok.py', [], extra_env={'GTDD_DIA_BAN': None})
    assert r.status() == truoc


def test_viec_tren_phien_nhan_ra_buoc4_theo_don_vi():
    """Lỗi 10/11/2026: rào "đang có việc chạy trên phiên" ở trang Rà soát chỉ tìm mã phiên trong argv — Bước 4 OCR theo thôn chỉ có
    --don-vi <thôn> nên Lưu / Xóa dòng không bị chặn và ghi sổ nền không hoãn trong lúc Bước 4 ghi vào chính phiên đó."""
    def st(*argv, running=True):
        return {'running': running, 'argv': list(argv)}
    b4 = st('4_ocr_processor.py', '--don-vi', 'An Đức', '--engine', 'llm')
    assert commands.viec_tren_phien(b4, 'ocr_an_duc')
    assert not commands.viec_tren_phien(b4, 'ocr_tam_kieu') and not commands.viec_tren_phien(b4, 'ddk_an_duc')
    assert commands.viec_tren_phien(st('4_ocr_processor.py', '--don-vi', 'An Đức', '--loai', 'ddk'), 'ddk_an_duc')
    kho = st('chay_tren_kho.py', '--buoc', '4', '--dot', 'ocr_an_duc', '--', '4_ocr_processor.py', '--don-vi', 'An Đức')
    assert commands.viec_tren_phien(kho, 'ocr_an_duc')
    assert commands.viec_tren_phien(st('5_export_ocr_report.py', '--dot', 'ocr_an_duc', 'ocr_tam_kieu'), 'ocr_tam_kieu')   # như trước
    assert not commands.viec_tren_phien({**b4, 'running': False}, 'ocr_an_duc')
    assert not commands.viec_tren_phien(st('0_kiem_tra.py', '--luong', 'ocr', '--don-vi', 'An Đức'), 'ocr_an_duc')
    assert not commands.viec_tren_phien(st('4_ocr_processor.py', '--don-vi', 'a/b'), 'ocr_a_b')     # tên sai: không ném


def test_runner_stop_kills_child_tree(tmp_path, monkeypatch):
    """Tiến trình cha sinh tiến trình cháu ghi nhịp vào file; stop() phải dừng cả cháu."""
    beat = tmp_path / 'beat.txt'
    child = tmp_path / 'child.py'
    child.write_text(f"import time\nwhile True:\n    open(r'{beat}', 'a').write('x')\n    time.sleep(0.1)\n", encoding='utf-8')
    parent = tmp_path / 'parent.py'
    parent.write_text(f"import subprocess, sys, time\nprint('bắt đầu', flush=True)\np = subprocess.Popen([sys.executable, r'{child}'])\np.wait()\n", encoding='utf-8')
    monkeypatch.setattr(runner.paths, 'SCRIPTS', tmp_path)
    r = runner.JobRunner(log_dir=tmp_path / 'logs')
    r.start('cha', 'parent.py', [])
    assert runner.wait_until(lambda: beat.exists() and beat.stat().st_size > 0, timeout=10)
    assert r.stop() is True
    size = beat.stat().st_size
    time.sleep(0.6)
    assert beat.stat().st_size == size, 'tiến trình cháu vẫn chạy sau stop()'
    assert r.status()['running'] is False and 'đã dừng' in r.tail()


def test_cau_don_vi(dia_ban_tam):
    """Câu chú thích Bước 4 (commands.cau_don_vi trên paths.tinh_trang_don_vi): số hồ sơ, đã OCR (cả ở phiên cũ theo ngày), lần này OCR;
    Ép chạy lại → OCR lại tất cả, kết quả cũ dời vào _cu_<giờ>/. Khung Sẵn sàng? bỏ 03/11/2026 — câu này chỉ còn dưới các ô Bước 4."""
    from core import paths
    cfg = dia_ban_tam
    nguon = cfg.thu_muc_nguon_ocr('Bích Động')
    (nguon / 'CV 300012').mkdir(parents=True); (nguon / 'CV 300012' / 'CV 300012 - GT.pdf').write_bytes(b'x')
    (nguon / 'Y 1 - GCN.pdf').write_bytes(b'x'); (nguon / 'ghi chu.pdf').write_bytes(b'x')
    da = cfg.thu_muc_dot('phien_2026-10-28')['HO_SO'] / 'Y 1'                        # đã OCR ở phiên cũ theo ngày
    da.mkdir(parents=True); (da / 'Y 1.json').write_text('{}', encoding='utf-8')
    tt = paths.tinh_trang_don_vi('Bích Động')
    assert commands.cau_don_vi(tt) == 'Đơn vị có 2 hồ sơ, 1 đã OCR — lần này OCR 1 hồ sơ chưa OCR'
    ep = commands.cau_don_vi(tt, ep=True)
    assert 'Ép chạy lại: OCR lại tất cả 2 hồ sơ' in ep and 'dot/ocr_bich_dong/_cu_<giờ>/' in ep, ep
    da2 = cfg.thu_muc_dot('ocr_bich_dong')['HO_SO'] / 'CV 300012'
    da2.mkdir(parents=True); (da2 / 'CV 300012.json').write_text('{}', encoding='utf-8')
    assert commands.cau_don_vi(paths.tinh_trang_don_vi('Bích Động')) == (
        'Đơn vị có 2 hồ sơ, 2 đã OCR — không có hồ sơ nào cần OCR; ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, không OCR, '
        'không tốn hạn mức')


def test_cau_don_vi_tru_ho_so_da_lam():
    """Hồ sơ chưa OCR mà đã có trong Biểu 1 (bỏ qua, ô Chờ OCR không tính) không còn được nói là "lần này OCR" (14/11/2026: ảnh màn hình
    373 hồ sơ = 329 đã OCR + 44 đã làm, Chờ OCR 0 mà câu vẫn "lần này OCR 44 hồ sơ chưa OCR")."""
    tt = {'ho_so': {'A': [], 'B': [], 'C': []}, 'da_ocr': {'A': ['ocr_x']}, 'chua_ocr': ['B', 'C'], 'chua_xong': {}, 'phien': 'ocr_x'}
    assert commands.cau_don_vi(tt, da_lam={'B': 1, 'C': 2}) == (
        'Đơn vị có 3 hồ sơ, 1 đã OCR — không có hồ sơ nào cần OCR (bỏ 2 hồ sơ đã làm — Biểu 1); ▶ Chạy chỉ bù bảng rà soát / tổng kết '
        'còn thiếu, không OCR, không tốn hạn mức')
    assert commands.cau_don_vi(tt, da_lam={'C'}) == 'Đơn vị có 3 hồ sơ, 1 đã OCR — lần này OCR 1 hồ sơ chưa OCR (bỏ 1 hồ sơ đã làm — Biểu 1)'
    ep = commands.cau_don_vi(tt, ep=True, da_lam={'C'})
    assert 'OCR lại 2 hồ sơ (cả 1 đã OCR) (bỏ 1 hồ sơ đã làm — Biểu 1)' in ep, ep


def test_luong_buoc_ke_nhan_viec_thuoc():
    """Hai luồng: thanh bước, bước kế, nhãn Bước 0 theo luồng, nhận diện việc từ argv, lọc phiên theo luồng (thuần Python)."""
    # OCR bỏ Bước 0 (02/11/2026); Excel chỉ còn 0 → 1 (16/11/2026: Bước 1 tự chạy Bước 2, Bước 3 gỡ hẳn)
    assert commands.LUONG['excel']['buoc'] == (0, 1) and commands.LUONG['ocr']['buoc'] == (4, 5)
    assert set(commands.LUONG_CUA_BUOC) == {1, 2, 4, 5} and 3 not in commands.STAGES
    assert commands.buoc_ke(0, 'excel') == 1 and commands.buoc_ke(1, 'excel') is None and commands.buoc_ke(2, 'excel') is None
    assert commands.buoc_ke(4, 'ocr') == 5 and commands.buoc_ke(5, 'ocr') is None and commands.buoc_ke(1, 'ocr') is None
    assert commands.nhan_buoc(0, 'excel') != commands.nhan_buoc(0, 'ocr') and commands.nhan_buoc(0, 'excel').startswith('Bước 0 — Kiểm tra')
    assert commands.nhan_buoc(0) == commands.STAGES[0][1] and commands.nhan_buoc(4, 'ocr') == commands.STAGES[4][1]
    assert commands.viec_thuoc({'argv': ['0_kiem_tra.py', '--luong', 'ocr', '--dot', 'd']}) == ('ocr', 0)
    assert commands.viec_thuoc({'argv': ['0_kiem_tra.py', '--moi', 'a']}) == (None, 0)          # kiểm cả hai: không thuộc riêng luồng nào
    assert commands.viec_thuoc({'argv': ['danh_gia_ocr.py', '--dot', 'd']}) == ('ocr', 4)
    assert commands.viec_thuoc({'argv': ['2_gcn_tracker.py', '--input', 'x']}) == ('excel', 2)
    assert commands.viec_thuoc({'argv': ['xuat_ban_do.py']}) is None and commands.viec_thuoc({'argv': []}) is None
    assert commands.viec_thuoc({}) is None and commands.viec_thuoc(None) is None


def test_danh_sach_buoc_1():
    """Phiên Bước 1 trang Chạy bước Excel làm việc (22/11/2026, chung máy cục bộ và máy chủ trung tâm)."""
    ds = commands.danh_sach_buoc_1
    assert ds([], 'Cẩm Lý') == [{'phien': 'buoc_1', 'tdp': 'Cẩm Lý', 'co': False}]
    assert ds([('p2', 'Cẩm Lý'), ('p1', 'CẨM LÝ')], 'Cẩm Lý') == [{'phien': 'p2', 'tdp': 'Cẩm Lý', 'co': True}]       # mới nhất trước
    assert ds([('p1', '')], 'Cẩm Lý') == [{'phien': 'p1', 'tdp': 'Cẩm Lý', 'co': True}]                              # chưa gắn TDP
    hai = ds([('p3', 'Dục Quang'), ('p2', 'Bích Động'), ('p1', 'dục quang')], 'Việt Yên')
    assert [(d['phien'], d['tdp']) for d in hai] == [('p3', 'Dục Quang'), ('p2', 'Bích Động')]
    assert [d['tdp'] for d in ds([('p1', 'Dục Quang'), ('p1', 'Bích Động')], 'Việt Yên')] == ['Dục Quang']            # một phiên một mục
    assert commands.tdp_theo_file(hai, 'dau_vao/excel/TDP bích động_2.xlsx') == 'Bích Động'
    assert commands.tdp_theo_file(hai, 'Tong hop.xlsx') == commands.tdp_theo_file(hai, '') == commands.tdp_theo_file(hai, None) == ''


def test_build_argv_stage4_tesseract_off(monkeypatch):
    """Tesseract tắt: OCR mới với engine tesseract bị từ chối. Chấm điểm theo bộ chuẩn không còn trên giao diện (29/10/2026) — chỉ
    dòng lệnh danh_gia_ocr.py; cờ cham_diem cũ không đổi lệnh thành danh_gia_ocr.py."""
    monkeypatch.setattr(commands.paths.config, 'TESSERACT_ENABLED', False)
    with pytest.raises(ValueError, match='Tesseract'):
        commands.build_argv(4, {'don_vi': 'Bích Động', 'engine': 'tesseract'})
    assert commands.build_argv(4, {'don_vi': 'Bích Động', 'cham_diem': True})[0] == '4_ocr_processor.py'


def test_huong_dan_noi_dung():
    from core import huong_dan
    md = huong_dan.noi_dung('bac_ninh/viet_yen')
    assert all(f'## {t}' in md for _, t in huong_dan.MUC)                       # đủ mục, đúng tiêu đề để trang cắt theo mục
    assert 'data/bac_ninh/viet_yen/' in md and '<Mã hồ sơ>-GCN.pdf' in md and 'C, D, I, J' in md
    assert 'Ctrl+Shift+Enter' in md and 'theo phường sau sáp nhập' in md        # khác tài liệu nghiệp vụ cũ: ghi rõ


def test_hoi_dap_tim_khong_dau():
    """tim_hoi_dap: chuỗi trống → mọi câu; mọi từ gõ phải có trong câu hỏi hoặc trả lời, không phân biệt hoa thường / dấu (đ → d);
    hoi_dap_theo_nhom giữ thứ tự nhóm và bỏ nhóm không còn câu sau khi lọc."""
    from core import huong_dan
    tat_ca = huong_dan.tim_hoi_dap('')
    assert tat_ca == huong_dan.HOI_DAP == huong_dan.tim_hoi_dap(None) and len(tat_ca) > 50
    assert all(q.endswith('?') and n in huong_dan.NHOM_HOI_DAP for n, q, _ in tat_ca)
    ep = huong_dan.tim_hoi_dap('ep chay lai')
    assert ep == huong_dan.tim_hoi_dap('ÉP CHẠY LẠI') and 'Phiên đã OCR rồi, muốn chạy lại?' in [q for _, q, _ in ep]
    assert all(all(t in huong_dan._khong_dau(q + ' ' + a) for t in ('ep', 'chay', 'lai')) for _, q, a in ep)   # từng từ, không cần liền
    dgn = huong_dan.tim_hoi_dap('ban do dgn')                                     # cả hai từ phải có
    cau_dgn = [q for _, q, _ in dgn]
    assert 'Đọc file .dgn bản đồ thế nào?' in cau_dgn and 'Bước 1 gộp, lọc, phân loại thế nào?' not in cau_dgn
    def chua(m, *tu):
        return all(t in huong_dan._khong_dau(m[1] + ' ' + m[2]) for t in tu)
    assert huong_dan.tim_hoi_dap('ep chay lai microstation') == [m for m in huong_dan.HOI_DAP if chua(m, 'ep', 'chay', 'lai', 'microstation')]
    assert huong_dan.tim_hoi_dap('xyz không có') == []
    nhom_dgn = [n for n, _ in huong_dan.hoi_dap_theo_nhom(dgn)]                   # chỉ nhóm còn câu, giữ thứ tự nhóm
    assert 'Bản đồ' in nhom_dgn and nhom_dgn == [n for n in huong_dan.NHOM_HOI_DAP if n in nhom_dgn]
    assert all(m in dgn for _, ds in huong_dan.hoi_dap_theo_nhom(dgn) for m in ds)
    assert [n for n, _ in huong_dan.hoi_dap_theo_nhom()] == huong_dan.NHOM_HOI_DAP
    assert huong_dan._khong_dau('Ép CHẠY lại Đ') == 'ep chay lai d'


def test_phien_ban_ma(monkeypatch, tmp_path):
    """Dòng "Mã nguồn" cuối thanh bên = commit đang chạy; không có git / không phải kho → dòng "Mã nguồn:" của PHIEN_BAN.txt
    (bản đóng gói), không có cả hai → '' (không vỡ trang)."""
    import subprocess
    from core import paths
    mong = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%h %cd', '--date=short'], capture_output=True, text=True).stdout.strip()
    if mong:                                                 # bộ test chạy trên cây đã biên dịch của dong_goi thì không có git
        monkeypatch.setattr(paths, '_PHIEN_BAN', None)
        pb = paths.phien_ban_ma()
        assert pb == mong and len(pb.split()) == 2
        assert paths.phien_ban_ma() is pb                   # tính một lần mỗi tiến trình
    monkeypatch.setattr(paths, 'ROOT', tmp_path)
    monkeypatch.setattr(paths.subprocess, 'run', lambda *a, **k: (_ for _ in ()).throw(OSError('no git')))
    monkeypatch.setattr(paths, '_PHIEN_BAN', None)
    assert paths.phien_ban_ma() == ''
    (tmp_path / 'PHIEN_BAN.txt').write_text('Mã nguồn: abc1234 2026-10-28\nDựng: 28/10/2026 21:05\n', encoding='utf-8')
    monkeypatch.setattr(paths, '_PHIEN_BAN', None)
    assert paths.phien_ban_ma() == 'abc1234 2026-10-28'


def test_rel_chi_de_hien_thi(dia_ban_tam):
    """paths.rel: trong thư mục dự án → tương đối dự án; gốc dữ liệu NGOÀI dự án (--data-root / GTDD_DATA_ROOT = thư mục chứa data/) →
    tương đối gốc đó, vẫn `data/<tỉnh>/<xã>/…` (12/11/2026: từng ra `data/data/…`); ngoài cả hai → chỉ tên file. Không lần nào lộ đường
    dẫn tuyệt đối. commands.ket_qua_duong_dan thì giữ đường dẫn thật (máy chủ mở thư mục / đổi sang đường dẫn kho từ đó)."""
    import tempfile
    from core import paths
    cfg = dia_ban_tam
    assert not cfg.DATA_ROOT.resolve().is_relative_to(paths.ROOT)
    assert Path(paths.rel(paths.ROOT / 'scripts' / 'config.py')) == Path('scripts/config.py')
    f = cfg.thu_muc_dot('p1')['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE
    assert Path(paths.rel(f)) == Path('data/t/p/dot/p1/phan_loai') / cfg.PHAN_LOAI_FILE
    assert Path(paths.rel(cfg.THEO_DOI_PATH)) == Path('data/t/p/theo_doi') / cfg.THEO_DOI_FILE
    with tempfile.TemporaryDirectory() as ngoai:
        assert paths.rel(Path(ngoai) / 'x' / 'a.xlsx') == 'a.xlsx'
    for buoc, p in [(1, {'run_id': 'p1'}), (2, {}), (4, {'batch_id': 'b1'}), (5, {'batch_id': 'b1'}),
                    (5, {'batch_ids': ['b1', 'b2']})]:
        kq = commands.ket_qua_duong_dan(buoc, p)
        assert Path(kq).is_absolute() and Path(kq).is_relative_to(cfg.DATA_ROOT / 'data'), (buoc, kq)
        assert not Path(paths.rel(kq)).is_absolute() and Path(paths.rel(kq)).parts[0] == 'data'
    assert Path(commands.ket_qua_duong_dan(1, {'run_id': 'p1'})) == f and commands.ket_qua_duong_dan(1, {}) == ''


def test_duong_dan_la_nguon_duy_nhat(tmp_path):
    """config.duong_dan(root, dia_ban) là nguồn duy nhất của cây dữ liệu (script chuyển cấu trúc: tests/test_chuyen_cau_truc.py)."""
    cfg = commands.paths.config
    dd = cfg.duong_dan(tmp_path, 'bac_ninh/viet_yen')
    assert dd['INPUT_EXCEL'] == tmp_path / 'data' / 'bac_ninh' / 'viet_yen' / 'dau_vao' / 'excel'
    assert dd['LAND_CODES_JSON'].parent == dd['TEMPLATES_REFERENCE'] and dd['THEO_DOI_PATH'].name == cfg.THEO_DOI_FILE
    assert cfg.TEMPLATES_DIR == cfg.duong_dan(cfg.PROJECT_ROOT)['TEMPLATES_DIR']


def test_logview_gom_dong_theo_ho_so():
    """Dòng của một hồ sơ (số trang cần đọc, trang đọc được / không đọc được, dòng ✗ 'K/N trang chưa OCR — nguyên nhân', dòng • tổng
    kết) gom vào một khối; tiêu đề khi đang chạy 'đang đọc… x/y trang, z trang lỗi', khi xong kèm '(K/N trang chưa OCR — nguyên nhân)'
    (31/10/2026). Sau khối không có dòng xuống thừa (trong pre-wrap thành dòng trống sau mỗi dòng tiến độ)."""
    log = """[2] Đọc và OCR 3 hồ sơ (4 tiến trình song song)...
   · P 684191: 2 trang cần đọc (1 file GCN, 1 file GT)
   · P 684102: 3 trang cần đọc (1 file GCN, 1 file GT)
   · P 684191- GCN.pdf trang 1: 12.0s combo-9router:bat-lin
   · P 684102-GT.pdf trang 1: 18.4s combo-9router:bat-lin
   · P 684191- GT.pdf trang 2: 32.4s combo-9router:bat-lin, xoay 180°
   · P 684102-GCN.pdf trang 2: 75.0s ✗ LLM không đọc được — hết giờ chờ / lỗi mạng
   ✗ P 684191: 1/2 trang chưa OCR — 9router lỗi máy chủ HTTP 503
   • [1/2] P 684191: GCN 1 file, GT 1 file → 1 dòng người–thửa; vấn đề: 5  (44 s, tổng 0.7 phút)
   ✗ [2/3] P 9: lỗi khi OCR — RuntimeError: x
   ⏱ 2 hồ sơ trong 0.7 phút"""
    items = logview.nhom_ho_so(log.splitlines())
    kinds = [k for k, _ in items]
    assert kinds == ['line', 'group', 'group', 'line', 'line']   # hai hồ sơ đặt tại dòng đầu tiên của mỗi hồ sơ; ✗ [i/N] là dòng chung
    g1, g2 = items[1][1], items[2][1]
    assert g1['ma'] == 'P 684191' and g1['pages'] == 2 and g1['done'] and g1['err'] == 1 and g1['tong'] == 2
    assert g1['err_tail'] == '1/2 trang chưa OCR — 9router lỗi máy chủ HTTP 503'
    assert g2['ma'] == 'P 684102' and (g2['pages'], g2['loi'], g2['tong'], g2['err']) == (1, 1, 3, 0) and g2['done'] is None
    html = logview.render(log)
    assert html.count('<details') == 2 and 'đang đọc… 2/3 trang</span><span class="err">, 1 trang lỗi' in html
    assert '(1/2 trang chưa OCR — 9router lỗi máy chủ HTTP 503)</span></summary>' in html
    assert '</details>\n' not in html and '</details><span' in html
    assert 'sessionStorage' in html and 'id="gtdd-log"' in html
    assert '<details' not in logview.render(log, gom_ho_so=False)
    chi_loi = [ln for ln in log.splitlines() if logview.classify(ln) in ('err', 'warn', 'step', 'ok', 'done')]
    assert [ln.strip()[:12] for ln in chi_loi] == ['[2] Đọc và O', '✗ P 684191: ', '✗ [2/3] P 9:', '⏱ 2 hồ sơ tr']
    loc = logview.render('\n'.join(chi_loi))                        # "Chỉ cảnh báo & lỗi": dòng ✗ của hồ sơ là dòng thường, không khối
    assert '<details' not in loc and 'đang đọc' not in loc and '1/2 trang chưa OCR — 9router lỗi máy chủ HTTP 503' in loc


def test_logview_danh_sach_duoi_canh_bao_thu_gon():
    """Bước 5 (02/11/2026): danh sách đủ dưới dòng ⚠ (dòng '↳') gom vào khối thu gọn có số mục (bộ lọc "Chỉ cảnh
    báo & lỗi" nay ở SPA: ui/web/tests/nhom-log.test.ts)."""
    log = """[5] Cập nhật sổ theo dõi
   ⚠ 2 mã tờ-thửa (V/W) không có trong sổ — kiểm V/W trong bảng rà soát (mã tờ-thửa — hồ sơ):
      ↳ 246_53 — CU 618310
      ↳ 246_152 — CU 618304, CU 618305
   - 1 thửa sổ ghi "Không áp dụng" — giữ nguyên (mã tờ-thửa — hồ sơ):
      ↳ 5_1 — HS9
   ✓ xong"""
    html = logview.render(log)
    assert html.count('<details') == 2 and '(2 mục — bấm ▸ để xem)' in html and '(1 mục — bấm ▸ để xem)' in html
    assert '<span class="page">↳ 246_152 — CU 618304, CU 618305</span>' in html and '</details><span class="ok">' in html
    assert logview.render('   ↳ lẻ').count('<details') == 0                  # dòng ↳ không có dòng trên: dòng thường
