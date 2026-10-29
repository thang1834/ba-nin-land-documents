"""Rà soát C2c — T8-105: config.thu_muc_dot ghép base/nfc(ma_dot) không kiểm mã phiên ('..', đường dẫn tuyệt đối, '/', '\\', ':',
ký tự Windows cấm, mã rỗng trỏ ra ngoài dot/ của địa bàn); dòng lệnh của mọi script bước báo ✗ thay traceback.
T9-904: dòng 'XONG: n/m tờ ghi vào …' của xuat_ban_do.py trừ cả lỗi giai đoạn 1 (file không đọc được) vào số tờ giai đoạn 2 đã ghi.
Không cần MicroStation: PhienMicroStation / doc_dgn.doc thay bằng bản giả."""

import json
import sys
from pathlib import Path

import pytest

import config
from conftest import load_script
from kho import dinh_danh as dd


# ---------------------------------------------------------------- T8-105
def _kiem(base, ma):
    """Hành vi đúng: ValueError (mã không hợp lệ) hoặc DOT là con trực tiếp của base và khác base."""
    try:
        td = config.thu_muc_dot(ma, dot_dir=base)
    except ValueError:
        return
    d = td['DOT'].resolve()
    assert d != base.resolve() and d.parent == base.resolve(), f'mã phiên {ma!r} → {td["DOT"]} (ngoài dot/ hoặc không phải con trực tiếp của {base})'


@pytest.mark.parametrize('ma', ['..', '../ngoai', 'a/b', 'a\\b', '', 'phien:1', 'a?b', 'phien.'])
def test_t8_105_ma_phien_khong_hop_le_phai_bi_tu_choi(tmp_path, ma):
    """'..' / '../ngoai' thoát khỏi dot/; 'a/b', 'a\\b' lồng thư mục; '' trỏ vào chính dot/; ':', '?' Windows không nhận; dấu chấm cuối
    Windows tự bỏ (hai mã khác nhau thành một thư mục)."""
    base = tmp_path / 'dot'
    base.mkdir()
    _kiem(base, ma)
    with pytest.raises(ValueError, match='Mã phiên'):
        config.thu_muc_dot(ma, dot_dir=base)


def test_t8_105_ma_phien_duong_dan_tuyet_doi_thay_ca_goc(tmp_path):
    """Path(base) / 'C:\\...' bỏ hẳn base → kết quả phiên ghi ra ngoài data/."""
    base = tmp_path / 'dot'
    base.mkdir()
    _kiem(base, str(tmp_path / 'ngoai_data'))
    with pytest.raises(ValueError):
        config.thu_muc_dot(str(tmp_path / 'ngoai_data'), dot_dir=base)


@pytest.mark.parametrize('ma', ['phien_2026-10-29', 'Bích Động 1', 'p1', 'phien_29.10'])
def test_t8_105_ma_phien_hop_le_van_dung_duoc(tmp_path, ma):
    td = config.thu_muc_dot(ma, dot_dir=tmp_path)
    assert td['DOT'].parent == tmp_path and td['DOT'].name == config.nfc(ma)


def test_t8_105_dong_lenh_bao_loi_khong_traceback(dia_ban_tam, monkeypatch):
    """Dòng lệnh: --dot '29/10' → SystemExit '✗ … Mã phiên …' ngay khi chọn địa bàn (config.ap_dung_dia_ban), trước khi ghi gì."""
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', '29/10', '--dia-ban', 't/p'])
    with pytest.raises(SystemExit, match='Mã phiên'):
        b5.main()


def test_t8_105_control_che_do_kho_chan_hai_cham_va_ky_tu_cam():
    """CONTROL: đường dẫn logic trên kho (kho/dinh_danh.chuan_duong_dan) từ chối '.', '..' và ký tự Windows cấm."""
    for xau in ('t/p/dot/..', 't/p/dot/../x', 't/p/dot/a?b'):
        with pytest.raises(ValueError):
            dd.chuan_duong_dan(xau)
    assert dd.chuan_duong_dan('t/p/dot/phien_01') == 't/p/dot/phien_01'


# ---------------------------------------------------------------- T9-904
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

MA_RAW = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [(x + 406503, y + 2351807) for x, y in p]} for p in
                   [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]],
          'texts': [{'level': 'L1', 'lines': ['5', '100', 'ODT'], 'x': 406508, 'y': 2351812}]}


class _PhienGia:
    moi = True

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_t9_904_xong_khong_tru_loi_giai_doan_1_vao_so_to_da_ghi(tmp_path, monkeypatch, capsys):
    """Hai file, DC82.dgn MicroStation không mở được (giai đoạn 1), tờ 81 ghi đủ → 'XONG: 1/1 tờ …, 1 lỗi' (trước: 'XONG: 0/1 tờ')."""
    import xuat_ban_do as X
    from ban_do import doc_dgn

    def doc_gia(path, log=print, cach='dxf', pid_dir=None, ms=None):
        if Path(path).name == 'DC82.dgn':
            raise doc_dgn.LoiMicroStation(f'MicroStation không mở được {path}: (-2147023174, RPC server unavailable)')
        return json.loads(json.dumps(MA_RAW))

    monkeypatch.setattr(doc_dgn, 'PhienMicroStation', _PhienGia)
    monkeypatch.setattr(doc_dgn, 'doc', doc_gia)
    for ten in ('DC81.dgn', 'DC82.dgn'):
        (tmp_path / ten).write_bytes(b'')
    out = tmp_path / 'ban_do'
    ma = X.main(['--dgn', str(tmp_path / 'DC81.dgn'), str(tmp_path / 'DC82.dgn'), '--out', str(out), '--doc-lai',
                 '--song-song', '1', '--phien-ms', '1'])
    o = capsys.readouterr().out
    tj = json.loads((out / '81.json').read_text(encoding='utf-8'))
    assert not tj['loi'] and len(tj['thua']) == 1                 # tờ 81 ghi đủ, không lỗi
    dong = [d for d in o.splitlines() if d.startswith('XONG')]
    assert dong and dong[0].startswith('XONG: 1/1 tờ') and dong[0].endswith(', 1 lỗi'), dong
    assert ma == 1                                                # vẫn báo có lỗi (file DC82 chưa đọc được)


def test_t9_904_doi_chung_khong_loi_giai_doan_1(tmp_path, monkeypatch, capsys):
    """Đối chứng (xanh trước và sau): không có file đọc lỗi thì dòng XONG đếm đúng."""
    import xuat_ban_do as X
    from ban_do import doc_dgn
    monkeypatch.setattr(doc_dgn, 'PhienMicroStation', _PhienGia)
    monkeypatch.setattr(doc_dgn, 'doc', lambda *a, **k: json.loads(json.dumps(MA_RAW)))
    (tmp_path / 'DC81.dgn').write_bytes(b'')
    out = tmp_path / 'ban_do'
    assert X.main(['--dgn', str(tmp_path / 'DC81.dgn'), '--out', str(out), '--doc-lai', '--song-song', '1', '--phien-ms', '1']) == 0
    assert 'XONG: 1/1 tờ' in capsys.readouterr().out
