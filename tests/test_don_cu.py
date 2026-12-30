"""scripts/don_cu.py: dọn bản cũ (_cu_<giờ>, _xoa, _thu_hoi) quá hạn lưu của địa bàn — mặc định chỉ liệt kê, --xac-nhan mới xóa."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import don_cu as D  # noqa: E402

NGAY = 86400


def _file(p, tuoi_ngay, noi_dung=b'x' * 10):
    """File có giờ sửa lùi `tuoi_ngay` ngày; thư mục cha mới tạo cũng lùi theo (như thư mục cũ thật)."""
    now = time.time() - tuoi_ngay * NGAY
    newest = []
    for parent in reversed(p.parents):
        if not parent.exists():
            parent.mkdir()
            newest.append(parent)
    p.write_bytes(noi_dung)
    for q in [p] + newest:
        os.utime(q, (now, now))
    return p


def _cay(cfg):
    """Địa bàn có đủ kiểu bản cũ, cũ và mới lẫn lộn, cạnh dữ liệu đang dùng."""
    root = cfg.require_locality()['LOCALITY_DIR']
    dot = cfg.batch_folder('ocr_x')['BATCH']
    cu = {
        'buoc4': _file(dot / '_cu_20260101_120000' / 'ho_so' / 'HS1' / 'HS1.json', 200).parents[2],
        'phan_tich': _file(dot / '_cu_phan_tich_lai_20260201_080000' / 'ho_so' / 'HS2' / 'HS2.json', 150).parents[2],
        'don': _file(root / 'nhap_don' / '2026-07-01' / 'a1' / '_cu_20260702_090000' / 'M1' / 'don.pdf', 120).parents[1],
        'xoa': _file(root / 'tiep_nhan' / '2026-07-01' / 'b2' / '_xoa' / 'GCN 1.jpg', 100).parent,
        'thu_hoi': _file(root / 'tiep_nhan' / '_thu_hoi' / '20260705_101010_b2' / 'M2' / 'M2 - GCN.pdf', 95).parents[1],
    }
    newest = {
        'buoc4': _file(dot / '_cu_20261110_120000' / 'ho_so' / 'HS3' / 'HS3.json', 2).parents[2],
        'xoa': _file(root / 'tiep_nhan' / '2026-11-10' / 'c3' / '_xoa' / 'GT 1.jpg', 1).parent,
    }
    dang_dung = [_file(dot / 'ho_so' / 'HS1' / 'HS1.json', 300), _file(dot / 'ra_soat.xlsx', 300),
                 _file(root / 'tiep_nhan' / '2026-07-01' / 'b2' / 'GCN 1.jpg', 300),
                 _file(root / 'nhap_don' / '2026-07-01' / 'a1' / 'don.json', 300)]
    return root, cu, newest, dang_dung


def test_tim_lay_dung_ba_kieu_ban_cu_khong_di_vao_trong(dia_ban_tam):
    root, cu, newest, _ = _cay(dia_ban_tam)
    _file(cu['buoc4'] / 'ho_so' / '_cu_long_ben_trong' / 'f', 200)                 # nằm trong một bản cũ: không tính riêng
    assert D.find_old_copies(root) == sorted([*cu.values(), *newest.values()])


def test_qua_han_theo_lan_ghi_cuoi_khong_theo_tuoi_file_goc(dia_ban_tam):
    root, cu, _, _ = _cay(dia_ban_tam)
    entries = D.expired(root)
    assert [p for p, _, _ in entries] == [cu['buoc4'], cu['phan_tich'], cu['don'], cu['xoa'], cu['thu_hoi']]       # cũ nhất trước
    assert [count for _, count, _ in entries] == [200, 150, 120, 100, 95] and all(b == 10 for _, _, b in entries)
    assert [p for p, _, _ in D.expired(root, 130)] == [cu['buoc4'], cu['phan_tich']]
    # Kết quả 300 ngày tuổi vừa bị dời sang _cu_ hôm nay: file giữ giờ sửa cũ nhưng thư mục mới ghi → chưa quá hạn
    dot = dia_ban_tam.batch_folder('ocr_x')['BATCH']
    vua_doi = dot / '_cu_20261112_150000'
    vua_doi.mkdir()
    os.replace(dot / 'ho_so', vua_doi / 'ho_so')
    assert vua_doi not in [p for p, _, _ in D.expired(root)]


def test_mac_dinh_chi_liet_ke_xac_nhan_moi_xoa(dia_ban_tam, capsys):
    root, cu, newest, dang_dung = _cay(dia_ban_tam)
    assert D.main([]) == 0
    o = capsys.readouterr().out
    assert all(p.exists() for p in cu.values()) and 'Tìm thấy 5 bản cũ quá 90 ngày' in o and 'chạy lại với --xac-nhan' in o
    assert 'dot/ocr_x/_cu_20260101_120000' in o and 'tiep_nhan/_thu_hoi/20260705_101010_b2' in o and '_cu_20261110_120000' not in o
    assert D.main(['--xac-nhan']) == 0
    o = capsys.readouterr().out
    assert '✅ Đã xóa 5 bản cũ quá 90 ngày' in o
    assert not any(p.exists() for p in cu.values())
    assert all(p.exists() for p in newest.values()) and all(p.is_file() for p in dang_dung)
    assert D.main([]) == 0 and 'Tìm thấy 0 bản cũ' in capsys.readouterr().out


def test_han_khac_va_han_sai(dia_ban_tam, capsys):
    root, cu, newest, _ = _cay(dia_ban_tam)
    assert D.main(['--cu-hon', '1', '--xac-nhan']) == 0
    assert 'Đã xóa 7 bản cũ quá 1 ngày' in capsys.readouterr().out
    assert not any(p.exists() for p in [*cu.values(), *newest.values()])
    with pytest.raises(SystemExit):
        D.main(['--cu-hon', '0'])


def test_muc_khong_xoa_duoc_bao_va_tra_ma_loi(dia_ban_tam, capsys, monkeypatch):
    root, cu, _, _ = _cay(dia_ban_tam)

    def hong(p):
        raise PermissionError(13, 'đang mở')
    monkeypatch.setattr(D.shutil, 'rmtree', hong)
    assert D.main(['--xac-nhan']) == 1
    o = capsys.readouterr().out
    assert o.count('⚠ không xóa được') == 5 and '5 mục không xóa được, đã xóa 0' in o and all(p.exists() for p in cu.values())


# ------------------------------------------------------------------------------------------------ tự dọn mỗi tháng (BM-13, mặc định tắt)
def _dat_tu_dong(cfg, **khoa):
    f = Path(cfg.DATA_ROOT) / 'data' / cfg.CONFIG_FILE_NAME
    config_data = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {}
    f.write_text(json.dumps({**config_data, **khoa}, ensure_ascii=False), encoding='utf-8')


def test_tu_dong_mac_dinh_tat_va_gia_tri_la(dia_ban_tam, capsys):
    root, cu, _, _ = _cay(dia_ban_tam)
    sender = []
    assert D.run_auto(sender=lambda *args: sender.append(args)) == 0
    assert 'đang tắt' in capsys.readouterr().out and all(p.exists() for p in cu.values()) and not sender
    _dat_tu_dong(dia_ban_tam, don_cu_tu_dong='xoa', ntfy_url='https://ntfy.example/chu-de')
    assert D.run_auto(sender=lambda *args: sender.append(args)) == 2
    assert 'coi như tắt' in capsys.readouterr().out and all(p.exists() for p in cu.values()) and not sender


def test_tu_dong_chay_thu_chi_liet_ke_va_bao(dia_ban_tam):
    root, cu, newest, _ = _cay(dia_ban_tam)
    _dat_tu_dong(dia_ban_tam, don_cu_tu_dong='thu', ntfy_url='https://ntfy.example/chu-de')
    sender = []
    assert D.run_auto(sender=lambda *args: sender.append(args)) == 0
    assert all(p.exists() for p in [*cu.values(), *newest.values()])
    (url, title, body), = sender
    assert url == 'https://ntfy.example/chu-de' and title == 'Bá Nin: dọn bản cũ — 5 mục sẽ xóa khi bật (chạy thử)'
    assert body.splitlines()[0] == 't/p: dot/ocr_x/_cu_20260101_120000' and len(body.splitlines()) == 5


def test_tu_dong_bat_xoa_moi_dia_ban_va_bao_danh_sach(dia_ban_tam, monkeypatch):
    root, cu, newest, dang_dung = _cay(dia_ban_tam)
    _dat_tu_dong(dia_ban_tam, don_cu_tu_dong='bat')                  # không có ntfy_url: chỉ in
    assert D.run_auto(sender=lambda *args: pytest.fail('không có ntfy_url mà vẫn gửi')) == 0
    assert not any(p.exists() for p in cu.values()) and all(p.exists() for p in newest.values()) and all(p.is_file() for p in dang_dung)
    for p in [*newest.values(), *dang_dung]:
        p.unlink() if p.is_file() else __import__('shutil').rmtree(p)
    _cay(dia_ban_tam)
    _dat_tu_dong(dia_ban_tam, ntfy_url='https://ntfy.example/chu-de')
    sender = []
    monkeypatch.setattr(D, 'send_ntfy', lambda *args: sender.append(args))
    assert D.main(['--tu-dong']) == 0                                   # lịch gọi: in vào data/_he_thong/don_cu/<tháng>.log
    nhat_ky = list((Path(dia_ban_tam.DATA_ROOT) / 'data' / '_he_thong' / 'don_cu').glob('*.log'))
    assert len(nhat_ky) == 1 and '✅ Đã xóa 5 bản cũ quá 90 ngày' in nhat_ky[0].read_text(encoding='utf-8')
    assert [g[1] for g in sender] == ['Bá Nin: dọn bản cũ — 5 mục đã xóa']
    assert D.run_auto() == 0 and len(sender) == 1                           # không còn gì quá hạn: không gửi


def test_gui_ntfy_json_cat_than():
    goi = []

    class Tra:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b''

    def opener(request, timeout):
        goi.append(request)
        return Tra()
    D.send_ntfy('https://ntfy.example/chu-de', 'Bá Nin: thử', '\n'.join(f'dòng số {i}' for i in range(1000)), opener=opener)
    (request,) = goi
    encoded = json.loads(request.data.decode('utf-8'))
    assert request.full_url == 'https://ntfy.example/' and (encoded['topic'], encoded['title']) == ('chu-de', 'Bá Nin: thử')
    assert len(encoded['message'].encode('utf-8')) <= D.NTFY_BODY_LIMIT + 10 and encoded['message'].endswith('\n…')

    def hong(request, timeout):
        raise OSError('mất mạng')
    D.send_ntfy('https://ntfy.example/chu-de', 't', 'x', opener=hong)                      # hỏng chỉ in, không ném


def test_dang_ky_go_lich_va_co_khong_di_chung(dia_ban_tam):
    command = []

    def chay(cac, **kw):
        command.append(cac)
        return type('R', (), {'returncode': 0, 'stdout': '', 'stderr': ''})()
    assert D.main(['--dang-ky-lich'], run_command=chay) == 0
    assert D.main(['--go-lich'], run_command=chay) == 0
    assert command[0][:10] == ['schtasks', '/Create', '/F', '/SC', 'MONTHLY', '/D', '1', '/ST', '02:00', '/TN']
    assert command[0][10] == D.TASK_NAME and command[0][-1].endswith('don_cu.py" --tu-dong')
    assert command[1][0] == 'powershell' and 'StartWhenAvailable = $true' in command[1][-1] and D.TASK_NAME in command[1][-1]
    assert command[2] == ['schtasks', '/Delete', '/F', '/TN', D.TASK_NAME]
    for sai in (['--tu-dong', '--xac-nhan'], ['--dang-ky-lich', '--dia-ban', 't/p'], ['--tu-dong', '--go-lich']):
        with pytest.raises(SystemExit):
            D.main(sai, run_command=chay)
