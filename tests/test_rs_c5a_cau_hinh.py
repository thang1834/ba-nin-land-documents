"""Rà soát C5a (T3-309, chép từ hunter T3c): kho.che_do() của script bước trong bộ chạy — chế độ kho đặt bằng data/cau_hinh.json
["kho"]="drive" (không setx KHO_BACKEND) phải tới được tiến trình con có GTDD_DATA_ROOT = vùng tạm. Mọi file nằm trong tmp_path; tiến
trình con thật. Không gọi Drive thật.

Khác bản hunter: env của tiến trình con lấy từ chính chay_tren_kho.chay_script (Popen giả ghi lại env) thay cho env dựng tay trong test
(bản hunter dựng sẵn env KHÔNG có KHO_BACKEND nên không kiểm được bộ chạy); Bước 0 trong tiến trình test chạy với KHO_BACKEND như env đó."""

import json
import subprocess
import sys

import config
import kho
from conftest import SCRIPTS, load_script
from kho.loi import KhoMatKetNoi


def _chay_con(ma, env):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); {ma}"],
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().splitlines()[-1]


def _env_bo_chay(tmp_path, monkeypatch):
    """env mà chay_tren_kho.chay_script đưa cho script bước (Popen giả: ghi lại env, không chạy gì)."""
    import chay_tren_kho
    from kho import vung_tam
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
    bat = {}

    class _P:
        pid = 0

        def wait(self):
            return 0

    def popen_gia(argv, env=None, cwd=None, **kw):
        bat['env'] = dict(env)
        return _P()
    vt = vung_tam.tao(0, han_che_quyen=False)
    with monkeypatch.context() as m:
        m.setattr(chay_tren_kho.subprocess, 'Popen', popen_gia)
        assert chay_tren_kho.chay_script('0_kiem_tra.py', [], vt, 't/p') == 0
    return bat['env']


def test_T3_309_che_do_trong_vung_tam_bo_chay_thanh_local_buoc0_ha_loi_kho_xuong_canh_bao(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """T3-309: chế độ kho đặt bằng data/cau_hinh.json["kho"]="drive" (nguồn 'cau_hinh' được hỗ trợ). Trong bộ chạy, CAU_HINH_FILE của
    script bước là <vùng tạm>/data/cau_hinh.json (không có khóa "kho"). ĐÚNG mong đợi: tiến trình con thấy chế độ 'drive' như máy đang
    đặt; Bước 0 báo ✗ và thoát 1 khi kho lỗi (không hạ xuống ⚠ rồi '✅ Không có lỗi chặn')."""
    from ocr import llm_ocr
    from kho import kiem_tra, xac_thuc
    may = tmp_path / 'may'
    (may / 'data').mkdir(parents=True)
    (may / 'data' / config.CAU_HINH_FILE_NAME).write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p'}), encoding='utf-8')
    monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(config, 'CAU_HINH_FILE', may / 'data' / config.CAU_HINH_FILE_NAME)
    assert kho.che_do() == 'drive'                               # giao diện / bộ chạy trên máy thấy chế độ drive
    env = _env_bo_chay(tmp_path, monkeypatch)                    # tiến trình con của bộ chạy: GTDD_DATA_ROOT = vùng tạm
    che_do_con = _chay_con('import kho; print(kho.che_do())', env)
    # Bước 0 như trong tiến trình con (config trỏ vùng tạm = dia_ban_tam, env như bộ chạy đặt), máy đã đăng nhập nhưng Drive lỗi
    monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'data' / config.CAU_HINH_FILE_NAME)
    for ten in (config.KHO_BACKEND_ENV, config.DATA_ROOT_ENV, kho.VIEC_ENV, kho.VAI_ENV):     # biến bộ chạy đặt cho script bước
        if env.get(ten):
            monkeypatch.setenv(ten, env[ten])
    monkeypatch.setattr(dia_ban_tam, 'TESSERACT_ENABLED', False)
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)

    def mat_ket_noi(vai='nguoi'):
        raise KhoMatKetNoi('Drive giả: không kết nối được')
    monkeypatch.setattr(kiem_tra, '_mo_drive', mat_ket_noi)
    kt = load_script('0_kiem_tra.py')
    ma_thoat = 0
    try:
        kt.main(['--dia-ban', 't/p'])
    except SystemExit as e:
        ma_thoat = e.code
    out = capsys.readouterr().out
    assert (che_do_con, ma_thoat) == ('drive', 1) and '✗ Kho Drive' in out, \
        f'tiến trình con che_do()={che_do_con!r}; Bước 0 thoát {ma_thoat}\n{out}'
