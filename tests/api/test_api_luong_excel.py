"""API trang Chạy bước Excel (url '/', router api/routers/luong_excel.py + api/chay_buoc.py) — danh sách kiểm 03-chay-buoc.md "Bổ sung sau
soát" mục D, nhãn [Excel] và [Chung]. Thay các test AppTest của trang Streamlit: test_ui_pages (lọc phiên theo luồng, việc của luồng kia,
nút Sang bước kế), test_rs_giao_dien TestC2cChayBuoc / TestC4aChayBuoc / TestC4Rv (mã phiên sai, cảnh báo ghi đè + lệnh vừa xong, help),
test_giao_dien_kho (Excel trên kho, chốt Bước 1 trên kho), test_hieu_nang_kho_ui (kiểm lại Bước 1 lúc bấm)."""

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from core import commands, kho_ui, paths
from test_da_lam import bieu1_moi

URL = '/api/luong-excel'
DONG_GIA = [('XX 000001', '7', '302', '136', '302', 'Người A', 'Thôn 1'), ('XX 000002', '7', '303', '136', '303', 'Người B', 'Thôn 2')]


def _goi_start(dv, monkeypatch):
    """Giả runner.start: ghi (nhãn, script, args, env), đặt nhãn / giờ như runner thật (JobService giữ dữ liệu việc theo giờ bắt đầu)."""
    goi = []
    r = dv.viec.runner

    def start(nhan, script, args, extra_env=None):
        goi.append((nhan, script, list(args), extra_env))
        r.label, r.argv, r.started_at, r.returncode = nhan, [script, *args], datetime.now(), None
    monkeypatch.setattr(r, 'start', start)
    return goi


def gia_viec_xong(dv, nhan, argv, rc=0, dong=(), ket_qua_duong_dan='', du_lieu=None):
    """Runner như vừa chạy xong một việc (không chạy tiến trình thật): nhãn, argv, mã thoát, log; JobService giữ đường dẫn kết quả."""
    r = dv.viec.runner
    with r._lock:
        r.label, r.argv, r.returncode = nhan, list(argv), rc
        r.started_at, r.ended_at = datetime.now(), datetime.now()
        r._lines.clear()
        for x in dong:
            r._lines.append(x)
    dv.viec._viec[r.started_at] = {'loai': 'chay_buoc', 'du_lieu': du_lieu or {}, 'ket_qua_duong_dan': ket_qua_duong_dan, 'dung': False}


def config_ten_xa(cfg):
    return cfg.ten_co_dau(cfg.DIA_BAN)[1]


def _excel(cfg, *ten):
    cfg.INPUT_EXCEL.mkdir(parents=True, exist_ok=True)
    for t in ten:
        (cfg.INPUT_EXCEL / t).write_bytes(b'excel')


def _buoc1(cfg, ma, tdp=None):
    import json
    pl = cfg.thu_muc_dot(ma)['PHAN_LOAI']
    pl.mkdir(parents=True, exist_ok=True)
    (pl / cfg.PHAN_LOAI_FILE).write_bytes(b'x')
    if tdp:
        (pl / 'phan_loai.json').write_text(json.dumps({'tdp': tdp}, ensure_ascii=False), encoding='utf-8')


def _yc(buoc, **ts):
    return {'buoc': buoc, 'tham_so': ts}


# ------------------------------------------------------------------------------------------------ đọc
def test_ngu_canh_trang_trong(dia_ban_tam, may):
    d = may.get(f'{URL}/ngu-canh').json()
    assert d['che_do'] == 'local' and d['tep_excel'] == [] and d['loi_kho'] == '' and d['thu_muc_excel'].endswith('dau_vao/excel')
    # 22/11/2026: địa bàn chưa có Bước 1 → một danh sách, phiên mới mã cố định, TDP = tên xã / phường
    assert [(x['phien'], x['tdp'], x['co']) for x in d['danh_sach']] == [('buoc_1', config_ten_xa(dia_ban_tam), False)]
    assert [(b['so'], b['ten'], b['nhan']) for b in d['buoc']] == [
        (0, 'Kiểm tra', 'Bước 0 — Kiểm tra · Luồng Excel đất đai'), (1, 'Phân loại', 'Bước 1 — Gộp, lọc, phân loại')]   # 16/11/2026


def test_ngu_canh_mot_danh_sach_va_tep(dia_ban_tam, may):
    """22/11/2026: máy chủ tự chọn phiên Bước 1 của địa bàn (phiên OCR, phiên trống không tính), giữ TDP đã gắn, kèm trạng thái bước."""
    cfg = dia_ban_tam
    _buoc1(cfg, 'p_excel', 'Bích Động')
    cfg.thu_muc_dot('ocr_x')['MANIFEST'].parent.mkdir(parents=True)
    cfg.thu_muc_dot('ocr_x')['MANIFEST'].write_text('{}', encoding='utf-8')
    cfg.thu_muc_dot('trong')['DOT'].mkdir(parents=True)
    _excel(cfg, 'TDP Bích Động_1.xlsx', 'Tong hop.xlsx')
    d = may.get(f'{URL}/ngu-canh').json()
    assert [(x['phien'], x['tdp'], x['co']) for x in d['danh_sach']] == [('p_excel', 'Bích Động', True)]
    assert [(t['ten'], t['tdp']) for t in d['tep_excel']] == [('TDP Bích Động_1.xlsx', 'Bích Động'), ('Tong hop.xlsx', '')]
    assert d['phien_buoc1'] == ['p_excel']
    assert [(b['so'], b['trang_thai'], b['bieu_tuong'], b['chu']) for b in d['danh_sach'][0]['buoc']] == [
        (0, None, 'checklist', 'Chỉ kiểm tra, không tạo file'), (1, 'xong', 'check_circle', 'Đã có kết quả')]            # D.41


def test_ngu_canh_phien_moi_nhat_va_nhieu_to_dan_pho(dia_ban_tam, may):
    """22/11/2026: nhiều phiên của một TDP → phiên Bước 1 chạy gần nhất (theo PHAN_LOAI_DAT.xlsx, không theo thư mục); phiên chưa gắn
    TDP → tên xã / phường; từ hai TDP → mỗi tổ một mục (trang hỏi ô Tổ dân phố), file mang tên tổ nào thì gợi ý tổ đó."""
    cfg = dia_ban_tam
    xa = config_ten_xa(cfg)
    for i, (ma, tdp) in enumerate([('p_cu', xa), ('p_moi', xa.upper()), ('p_khong_tdp', None)]):
        _buoc1(cfg, ma, tdp)
        f = cfg.thu_muc_dot(ma)['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE
        os.utime(f, (1_700_000_000 + i, 1_700_000_000 + i))
    os.utime(cfg.thu_muc_dot('p_khong_tdp')['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE, (1_600_000_000, 1_600_000_000))
    assert [(x['phien'], x['tdp']) for x in may.get(f'{URL}/ngu-canh').json()['danh_sach']] == [('p_moi', xa.upper())]
    _buoc1(cfg, 'p_to', 'Dục Quang')
    _excel(cfg, 'TDP dục quang_2.xlsx', 'abc_1.xlsx')
    d = may.get(f'{URL}/ngu-canh').json()
    assert [(x['phien'], x['tdp']) for x in d['danh_sach']] == [('p_to', 'Dục Quang'), ('p_moi', xa.upper())]
    assert {t['ten']: t['tdp'] for t in d['tep_excel']} == {'TDP dục quang_2.xlsx': 'Dục Quang', 'abc_1.xlsx': ''}
    # file mang tên tổ khác danh sách sắp ghi đè → thêm câu cảnh báo; đúng tổ, hay danh sách cả xã thì không
    def lech(phien, tdp, moi):
        cb = may.post(f'{URL}/kiem-lenh', json=_yc(1, phien=phien, moi=moi, tdp=tdp)).json()['canh_bao']
        return [c for c in cb if 'kiểm lại đúng file' in c]
    assert lech('p_to', 'Dục Quang', 'TDP dục quang_2.xlsx') == [] and lech('p_moi', xa, 'TDP dục quang_2.xlsx') == []
    assert lech('p_to', 'Dục Quang', 'abc_1.xlsx') == [
        'Tên File TDP mới ("abc") khác tổ dân phố của danh sách phân loại đang có ("Dục Quang") — kiểm lại đúng file trước khi chạy']


@pytest.mark.parametrize('ma', ['', '..', '.', '29/10', 'C:\\x', 'a.', 'a*b'])
def test_ma_phien_sai(dia_ban_tam, may, monkeypatch, dv, ma):
    """D.16 (TestC2cChayBuoc 6 mã sai): mã phiên sai (API vẫn nhận mã phiên) → kiểm lệnh / chạy 422, không chạy, không tạo thư mục."""
    goi = _goi_start(dv, monkeypatch)
    for u in ('kiem-lenh', 'chay'):
        r = may.post(f'{URL}/{u}', json=_yc(0, phien=ma))
        assert r.status_code == 422 and r.json()['truong'] == 'phien', (u, r.json())
    assert goi == [] and not any(dia_ban_tam.DOT_DIR.glob('*')) if dia_ban_tam.DOT_DIR.exists() else goi == []


# ------------------------------------------------------------------------------------------------ kiểm lệnh
def test_kiem_lenh_canh_bao_va_loi(dia_ban_tam, may):
    cfg = dia_ban_tam
    _excel(cfg, 'TDP A.xlsx')
    d = may.post(f'{URL}/kiem-lenh', json=_yc(0, phien='p1')).json()
    assert d['loi'] == '' and d['canh_bao'] == ['Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)']
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1')).json()['loi'] == 'Bước 1 cần file TDP mới'
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', moi='TDP A.xlsx')).json()['loi'] == 'Bước 1 cần tên tổ dân phố'
    d = may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', moi='TDP A.xlsx', tdp='A')).json()
    assert d['loi'] == '' and d['canh_bao'] == [
        'Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên, bản cũ tự sao lưu',
        'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp',
        'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý'] and not d['ghi_de_buoc1']
    # 16/11/2026: Bước 2 chạy kèm Bước 1, Bước 3 gỡ hẳn — cả hai không còn trên trang
    for b in (2, 3):
        r = may.post(f'{URL}/kiem-lenh', json=_yc(b, phien='p1', phien_buoc1='p1'))
        assert r.status_code == 422 and r.json()['truong'] == 'buoc' and r.json()['loi'] == f'Bước {b} không thuộc trang Chạy bước Excel.'


@pytest.mark.parametrize('than,truong', [
    (_yc(1, phien='p1', moi='khong_co.xlsx', tdp='A'), 'moi'),                # tên lạ (D.1)
    (_yc(1, phien='p1', moi='..\\TDP A.xlsx', tdp='A'), 'moi'),
    (_yc(1, phien='p1', moi='C:\\Windows\\a.xlsx', tdp='A'), 'moi'),
    (_yc(2, phien='p1', phien_buoc1='p1'), 'buoc'),                           # Bước 2 / 3 không còn trên trang (16/11/2026)
    (_yc(3, phien='p1'), 'buoc'),
    (_yc(1, phien='p1', moi='TDP A.xlsx', tdp='a/b'), 'tdp'),
    (_yc(4, phien='p1'), 'buoc'),                                             # bước của trang kia
])
def test_dinh_danh_sai_422(dia_ban_tam, may, dv, monkeypatch, than, truong):
    _excel(dia_ban_tam, 'TDP A.xlsx')
    goi = _goi_start(dv, monkeypatch)
    for u in ('kiem-lenh', 'chay'):
        r = may.post(f'{URL}/{u}', json=than)
        assert r.status_code == 422 and r.json()['truong'] == truong, (u, r.json())
    assert goi == []


def test_than_la_va_truong_thua_422(dia_ban_tam, may):
    r = may.post(f'{URL}/kiem-lenh', json={'buoc': 0, 'tham_so': {'argv': ['x.py']}})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'                                  # không nhận argv từ trình duyệt


# ------------------------------------------------------------------------------------------------ chạy
def test_chay_buoc1_dung_lenh_va_tdp_go_tay(dia_ban_tam, may, dv, monkeypatch):
    """D.1, D.18, D.25: máy chủ dựng lệnh; TDP gõ tay khác hoa / thường quy về TDP đã có; GTDD_DATA_ROOT cây tạm + GTDD_DIA_BAN."""
    cfg = dia_ban_tam
    _buoc1(cfg, 'p0', 'Bích Động')
    _excel(cfg, 'TDP Bích Động.xlsx', 'cu.xlsx', 'tong.xlsx')
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{URL}/chay', json=_yc(1, phien='p_moi', moi='TDP Bích Động.xlsx', cu='cu.xlsx', da_xu_ly='tong.xlsx',
                                         da_xu_ly_sheet='Sheet 2', tdp='  bích   động '))
    assert r.status_code == 202, r.json()
    nhan, script, args, env = goi[0]
    assert nhan == 'Bước 1 — Gộp, lọc, phân loại' and script == '1_process_land_data.py'
    x = cfg.INPUT_EXCEL
    assert args == ['--moi', str(x / 'TDP Bích Động.xlsx'), '--cu', str(x / 'cu.xlsx'), '--da-xu-ly', str(x / 'tong.xlsx'),
                    '--da-xu-ly-sheet', 'Sheet 2', '--dot', 'p_moi', '--tdp', 'Bích Động', '--roi-buoc-2']
    assert env == {'GTDD_DATA_ROOT': str(cfg.DATA_ROOT), 'GTDD_DIA_BAN': 't/p'}
    v = dv.viec.viec_hien_tai()
    assert v['du_lieu']['luong'] == 'excel' and v['du_lieu']['phien'] == 'p_moi'
    assert v['ket_qua_duong_dan'].replace('\\', '/').endswith('dot/p_moi/phan_loai/PHAN_LOAI_DAT.xlsx')          # máy chủ giữ (T21)
    assert r.json()['phien_moi'] == 'p_moi'


def test_chay_buoc0_lenh_buoc2_buoc3_tu_choi(dia_ban_tam, may, dv, monkeypatch):
    """Bước 0 dựng lệnh như cũ; Bước 2 (chạy kèm Bước 1) và Bước 3 (gỡ hẳn) không chạy được từ trang nữa (16/11/2026)."""
    cfg = dia_ban_tam
    _buoc1(cfg, 'p1')
    _excel(cfg, 'a.xlsx')
    cfg.THEO_DOI_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.THEO_DOI_PATH.write_bytes(b'x')
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/chay', json=_yc(0, phien='p1', moi='a.xlsx')).status_code == 202
    assert goi[-1][:3] == ('Bước 0 — Kiểm tra · Luồng Excel đất đai', '0_kiem_tra.py',
                           ['--luong', 'excel', '--moi', str(cfg.INPUT_EXCEL / 'a.xlsx'), '--dot', 'p1'])
    for yc in (_yc(2, phien='khac', phien_buoc1='p1'), _yc(3, phien='p1')):
        r = may.post(f'{URL}/chay', json=yc)
        assert r.status_code == 422 and r.json()['truong'] == 'buoc', r.json()
    assert len(goi) == 1


def test_chay_dang_co_viec_423(dia_ban_tam, may, dv, kich_ban):
    """D.24, D.27: một việc một lúc cho cả tiến trình — câu của runner; không chạy gì thêm."""
    _excel(dia_ban_tam, 'a.xlsx')
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{URL}/chay', json=_yc(0, phien='p1', moi='a.xlsx'))
        assert r.status_code == 423 and r.json() == {'loi': 'Đang chạy: Đọc bản đồ. Dừng việc đó hoặc chờ xong.', 'ma': 'dang_chay_viec'}
        assert dv.viec.runner.label == 'Đọc bản đồ'
        k = may.get(f'{URL}/ket-qua').json()                                         # việc không phải bước: trỏ trang, không khung kết quả
        assert k['loai'] == 'khong_phai_buoc' and k['dang_chay']
    finally:
        dv.viec.runner.stop()


def test_ngu_canh_lech_409_va_thieu_header_422(dia_ban_tam, may, may_khac, dv, monkeypatch):
    """D.2, D.39: tab cũ (địa bàn đã đổi ở tab khác) → 409 với câu "… vừa được đổi ở tab khác…", không chạy; thiếu header → 422."""
    cfg = dia_ban_tam
    _excel(cfg, 'a.xlsx')
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    goi = _goi_start(dv, monkeypatch)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    r = may_khac.post(f'{URL}/chay', json=_yc(0, phien='p1', moi='a.xlsx'))
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and 'vừa được đổi ở tab khác' in r.json()['loi']
    r = may.c.post(f'{URL}/chay', headers={'X-GTDD': '1'}, json=_yc(0, phien='p1'))
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    assert goi == []


def test_canh_bao_ghi_de_buoc1_va_lenh_vua_xong(dia_ban_tam, may, dv):
    """D.14 (TestC4Rv RV-1): phiên đã có PHAN_LOAI_DAT → cảnh báo ghi đè; chỉ bỏ khi lệnh trùng hẳn lệnh Bước 1 vừa xong mã 0 (lấy từ
    runner ở máy chủ); đổi file / TDP thì vẫn cảnh báo."""
    cfg = dia_ban_tam
    _excel(cfg, 'a.xlsx', 'b.xlsx')
    _buoc1(cfg, 'p1', 'A')
    yc = _yc(1, phien='p1', moi='a.xlsx', tdp='A')
    d = may.post(f'{URL}/kiem-lenh', json=yc).json()
    assert d['ghi_de_buoc1'] and 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè' in d['canh_bao']
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại', ['1_process_land_data.py', '--moi', str(cfg.INPUT_EXCEL / 'a.xlsx'),
                                                      '--dot', 'p1', '--tdp', 'A', '--roi-buoc-2'])
    assert not may.post(f'{URL}/kiem-lenh', json=yc).json()['ghi_de_buoc1']
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', moi='b.xlsx', tdp='A')).json()['ghi_de_buoc1']
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', moi='a.xlsx', tdp='B')).json()['ghi_de_buoc1']
    dv.viec.runner.returncode = 1                                                     # Bước 1 vừa xong nhưng lỗi: vẫn cảnh báo
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['ghi_de_buoc1']


def test_buoc1_tach_theo_thon(dia_ban_tam, may, dv, monkeypatch):
    """Bước 1 chế độ Tách theo thôn (12/11/2026): không cần file Excel / TDP; phiên chưa có Bước 1, chưa thôn nào khai tờ → lỗi dựng
    lệnh (nút Chạy khóa, /chay 422); đủ thì lệnh --tach-theo-thon --dot <phiên>, kết quả là thư mục theo_thon của phiên, xong không có
    nút Sang bước kế; thôn chưa khai tờ / đã có file tách → cảnh báo."""
    import json
    cfg = dia_ban_tam
    goi = _goi_start(dv, monkeypatch)
    yc = _yc(1, phien='p1', che_do1='theo_thon')
    assert 'Địa bàn chưa có kết quả Bước 1' in may.post(f'{URL}/kiem-lenh', json=yc).json()['loi']
    _buoc1(cfg, 'p1', 'A')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['loi'].startswith('Chưa thôn nào khai tờ bản đồ')
    r = may.post(f'{URL}/chay', json=yc)
    assert r.status_code == 422 and r.json()['ma'] == 'loi_lenh' and goi == []
    cfg.THON_PATH.write_text(json.dumps({'thon': ['Đông', 'Tây'], 'to_ban_do': {'Đông': ['1']}}, ensure_ascii=False), encoding='utf-8')
    d = may.post(f'{URL}/kiem-lenh', json=yc).json()
    assert d['loi'] == '' and d['canh_bao'] == ['Thôn chưa khai tờ bản đồ (không có file): Tây'] and not d['ghi_de_buoc1']
    assert may.post(f'{URL}/chay', json=yc).status_code == 202
    assert goi[-1][:3] == ('Bước 1 — Gộp, lọc, phân loại', '1_process_land_data.py', ['--tach-theo-thon', '--dot', 'p1'])
    kq = dv.viec.viec_hien_tai()['ket_qua_duong_dan']
    assert kq.replace('\\', '/').endswith('dot/p1/phan_loai/theo_thon')
    (Path(kq) / 'Đông phân loại đất.xlsx').parent.mkdir(parents=True)
    (Path(kq) / 'Đông phân loại đất.xlsx').write_bytes(b'x')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['canh_bao'][-1] == 'Đã có file tách theo thôn — chạy lại ghi đè file của từng thôn'
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại', ['1_process_land_data.py', '--tach-theo-thon', '--dot', 'p1'], 0,
                  ['✅ HOÀN THÀNH TÁCH THEO THÔN: 1 file', '--- kết thúc, mã thoát 0 ---'], kq)
    k = may.get(f'{URL}/ket-qua').json()
    assert k['xong'] and k['buoc'] == 1 and k['buoc_ke'] is None and k['duong_dan'].replace('\\', '/') == 'data/t/p/dot/p1/phan_loai/theo_thon'
    assert k['co_buoc_2'] is False                                                    # tách theo thôn không kèm Bước 2
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', moi='khong_co.xlsx', che_do1='theo_thon')).json()['loi'] == ''   # ô Excel không xét
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', che_do1='khac')).status_code == 422


def test_buoc1_tach_theo_thon_cu(dia_ban_tam, may, dv, monkeypatch):
    """Bước 1 chế độ Tách theo thôn cũ (13/11/2026): như Tách theo thôn, thêm điều kiện đã khai thôn cũ; lệnh --tach-theo-thon-cu,
    kết quả là thư mục theo_thon_cu của phiên, xong không có nút Sang bước kế."""
    import json
    cfg = dia_ban_tam
    goi = _goi_start(dv, monkeypatch)
    yc = _yc(1, phien='p1', che_do1='theo_thon_cu')
    _buoc1(cfg, 'p1', 'A')
    thon = {'thon': ['Đông'], 'to_ban_do': {'Đông': ['1']}}
    cfg.THON_PATH.write_text(json.dumps(thon, ensure_ascii=False), encoding='utf-8')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['loi'].startswith('Chưa thôn nào khai thôn cũ')
    assert may.post(f'{URL}/chay', json=yc).status_code == 422 and goi == []
    cfg.THON_PATH.write_text(json.dumps({**thon, 'thon_cu': {'Đông': {'Xóm Trên': ['1']}}}, ensure_ascii=False), encoding='utf-8')
    d = may.post(f'{URL}/kiem-lenh', json=yc).json()
    assert d['loi'] == '' and d['canh_bao'] == []
    assert may.post(f'{URL}/chay', json=yc).status_code == 202
    assert goi[-1][:3] == ('Bước 1 — Gộp, lọc, phân loại', '1_process_land_data.py', ['--tach-theo-thon-cu', '--dot', 'p1'])
    kq = dv.viec.viec_hien_tai()['ket_qua_duong_dan']
    assert kq.replace('\\', '/').endswith('dot/p1/phan_loai/theo_thon_cu')
    Path(kq).mkdir(parents=True)
    (Path(kq) / 'Xóm Trên phân loại đất.xlsx').write_bytes(b'x')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['canh_bao'] == ['Đã có file tách theo thôn cũ — chạy lại ghi đè file của từng thôn cũ']
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại', ['1_process_land_data.py', '--tach-theo-thon-cu', '--dot', 'p1'], 0,
                  ['✅ HOÀN THÀNH TÁCH THEO THÔN CŨ: 1 file', '--- kết thúc, mã thoát 0 ---'], kq)
    k = may.get(f'{URL}/ket-qua').json()
    assert k['xong'] and k['buoc_ke'] is None and k['duong_dan'].replace('\\', '/') == 'data/t/p/dot/p1/phan_loai/theo_thon_cu'


def test_buoc1_tach_theo_thon_loc_chu(dia_ban_tam, may, dv, monkeypatch):
    """Ô Lọc theo chủ của hai chế độ tách (13/11/2026): Tất cả → không thêm cờ; Đã có chủ / Cần quy chủ → --loc-chu; cảnh báo ghi đè
    chỉ xét file cùng lựa chọn (bản đủ và bản lọc là file riêng); giá trị lạ → 422."""
    import json
    cfg = dia_ban_tam
    goi = _goi_start(dv, monkeypatch)
    _buoc1(cfg, 'p1', 'A')
    cfg.THON_PATH.write_text(json.dumps({'thon': ['Đông'], 'to_ban_do': {'Đông': ['1']}, 'thon_cu': {'Đông': {'Xóm Trên': ['1']}}},
                                        ensure_ascii=False), encoding='utf-8')
    yc = _yc(1, phien='p1', che_do1='theo_thon', loc_chu1='can_quy_chu')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json() | {'kiem_ocr': 0} == {'loi': '', 'canh_bao': [], 'ghi_de_buoc1': False,
                                                                             'kiem_ocr': 0, 'loi_kho': ''}
    assert may.post(f'{URL}/chay', json=yc).status_code == 202
    assert goi[-1][2] == ['--tach-theo-thon', '--dot', 'p1', '--loc-chu', 'can_quy_chu']
    kq = Path(dv.viec.viec_hien_tai()['ket_qua_duong_dan'])
    assert kq.as_posix().endswith('dot/p1/phan_loai/theo_thon')
    kq.mkdir(parents=True)
    (kq / 'Đông phân loại đất.xlsx').write_bytes(b'x')                                 # bản đủ có sẵn: không phải file sẽ bị đè
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['canh_bao'] == []
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', che_do1='theo_thon')).json()['canh_bao'] == [
        'Đã có file tách theo thôn — chạy lại ghi đè file của từng thôn']
    (kq / 'Đông phân loại đất - cần quy chủ.xlsx').write_bytes(b'x')
    assert may.post(f'{URL}/kiem-lenh', json=yc).json()['canh_bao'] == [
        'Đã có file tách theo thôn (chỉ thửa cần quy chủ) — chạy lại ghi đè file của từng thôn']
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại', goi[-1][2], 0, ['--- kết thúc, mã thoát 0 ---'], str(kq))
    assert may.post(f'{URL}/chay', json=_yc(1, phien='p1', che_do1='theo_thon_cu', loc_chu1='co_chu')).status_code == 202
    assert goi[-1][2] == ['--tach-theo-thon-cu', '--dot', 'p1', '--loc-chu', 'co_chu']
    assert may.post(f'{URL}/kiem-lenh', json=_yc(1, phien='p1', che_do1='theo_thon', loc_chu1='khac')).status_code == 422


# ------------------------------------------------------------------------------------------------ kết quả
def test_ket_qua_xong_sang_buoc_ke_va_mo_thu_muc(dia_ban_tam, may, dv, monkeypatch):
    """D.44, D.47, D.48: khung xong — đường dẫn kết quả do máy chủ giữ (tab nào cũng thấy), ≤ 3 dòng thống kê, bước kế; 📂 Mở thư mục mở
    đúng thư mục kết quả (paths.mo_thu_muc), không nhận đường dẫn từ trình duyệt. Gốc dữ liệu của test nằm NGOÀI thư mục dự án
    (tmp_path, như --data-root): máy chủ giữ đường dẫn thật nên vẫn mở đúng; ra giao diện chỉ `data/<tỉnh>/<xã>/…`, không đường dẫn
    tuyệt đối (12/11/2026 — trước đó ghép thư mục dự án với đường dẫn hiển thị → 404 "không còn" dù thư mục có)."""
    cfg = dia_ban_tam
    assert may.get(f'{URL}/ket-qua').json() == {'loai': 'trong'}
    assert may.post(f'{URL}/mo-thu-muc').status_code == 404
    assert not cfg.DATA_ROOT.resolve().is_relative_to(paths.ROOT)
    kq = commands.ket_qua_duong_dan(1, {'run_id': 'p1'})                              # đúng thứ JobService.chay nhận ở tuyến /chay
    assert Path(kq) == cfg.thu_muc_dot('p1')['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại', ['1_process_land_data.py', '--dot', 'p1', '--roi-buoc-2'], 0,
                  ['[1] Đọc', '✅ Xong Bước 1', 'Thửa: 12', 'Phân loại: 3', '=====', 'x', '--- kết thúc, mã thoát 0 ---'], kq)
    d = may.get(f'{URL}/ket-qua').json()
    assert d['loai'] == 'cua_luong' and d['xong'] and d['buoc'] == 1
    assert d['duong_dan'].replace('\\', '/') == 'data/t/p/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'
    # 16/11/2026: Bước 2 chạy kèm (--roi-buoc-2) → co_buoc_2, không còn nút Sang bước kế
    assert d['dong_thong_ke'] == ['Thửa: 12', 'Phân loại: 3'] and d['co_buoc_2'] is True
    assert d['buoc_ke'] is None and d['nhan_buoc_ke'] == ''
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', lambda p: mo.append(p))
    r = may.post(f'{URL}/mo-thu-muc')
    assert r.status_code == 404 and 'không còn' in r.json()['loi'] and mo == []                        # 03 B.13: báo, không im lặng
    assert str(cfg.DATA_ROOT) not in r.json()['loi'] and 'data/t/p/dot/p1' in r.json()['loi'].replace('\\', '/')
    _buoc1(cfg, 'p1')
    r = may.post(f'{URL}/mo-thu-muc')
    assert r.status_code == 200 and mo == [cfg.thu_muc_dot('p1')['PHAN_LOAI']]
    assert r.json()['da_mo'].replace('\\', '/') == 'data/t/p/dot/p1/phan_loai'
    assert may.get(f'{URL}/tai-ve-ket-qua').status_code == 409                                          # chế độ máy: không có ⬇ Tải về


def test_ket_qua_loi_khong_lo_code_va_luong_kia(dia_ban_tam, may, dv):
    """D.45, D.35: khung lỗi tối đa 3 dòng lỗi qua thong_bao.dong_log (bỏ Traceback, tên lỗi Python); D.43: việc của luồng OCR → trỏ trang."""
    gia_viec_xong(dv, 'Bước 2 — Sổ theo dõi', ['2_gcn_tracker.py', '--input', 'x'], 1,
                  ['Traceback (most recent call last):', '  File "x.py", line 3', 'PermissionError: [Errno 13] Permission denied: \'a.xlsx\'',
                   '--- kết thúc, mã thoát 1 ---'])
    d = may.get(f'{URL}/ket-qua').json()
    assert d['loai'] == 'cua_luong' and not d['xong'] and d['dong_loi'] and d['da_dung'] is False
    assert not any('Traceback' in x or 'PermissionError' in x for x in d['dong_loi'])
    assert may.get('/api/viec/trang-thai').json()['trang'] == 'luong_excel'           # trang của việc: thanh bên thu gọn / thông báo nổi
    dv.viec._viec[dv.viec.runner.started_at] = {'dung': True}          # người dùng bấm ⏹ Dừng: khung ghi đã dừng theo yêu cầu, không phải lỗi
    assert may.get(f'{URL}/ket-qua').json()['da_dung'] is True
    dv.viec._viec.pop(dv.viec.runner.started_at)
    gia_viec_xong(dv, 'Bước 4 — OCR hồ sơ quét', ['4_ocr_processor.py', '--don-vi', 'A'], 0)
    assert may.get(f'{URL}/ket-qua').json() == {**may.get(f'{URL}/ket-qua').json(), 'loai': 'luong_kia', 'trang': 'luong_ocr'}
    assert may.post(f'{URL}/mo-thu-muc').status_code == 404                                            # không phải việc của trang này
    assert may.get('/api/viec/trang-thai').json()['trang'] == 'luong_ocr'
    gia_viec_xong(dv, 'Báo cáo ngày', ['bao_cao_ngay.py', '--dia-ban', 't/p'], 0)                     # không phải bước: theo script
    assert may.get('/api/viec/trang-thai').json()['trang'] == 'tien_do'


@pytest.mark.parametrize('ts,truong', [({'phien': '-x'}, 'phien'), ({'phien': 'p1', 'tdp': '-A'}, 'tdp'),
                                       ({'phien': 'p1', 'da_xu_ly': 'a.xlsx', 'da_xu_ly_sheet': '--h'}, 'da_xu_ly_sheet')])
def test_gach_dau_bi_chan_422(dia_ban_tam, may, dv, monkeypatch, ts, truong):
    """Soát PR #145 điểm 4: mã phiên / tên TDP / tên sheet bắt đầu bằng '-' vào argv sau một cờ thì argparse dừng với câu tiếng Anh → 422."""
    _excel(dia_ban_tam, 'a.xlsx')
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{URL}/chay', json=_yc(1, moi='a.xlsx', **{'tdp': 'A', **ts}))
    assert r.status_code == 422 and r.json()['truong'] == truong and 'dấu "-"' in r.json()['loi'] and goi == []


# ---------------------------------------------------------------- danh sách đã làm ở ô Tổng hợp thửa đã xử lý (13/11/2026)
def test_da_lam_luu_o_tong_hop_thua_da_xu_ly(dia_ban_tam, may, may_khac, dv, kich_ban):
    """Người dùng: "Gộp về Bước 1, bỏ ở Quản trị" — ô Tổng hợp thửa đã xử lý lưu danh sách đã làm của địa bàn: GET /ngu-canh trả bản đang
    lưu (da_lam); PUT /da-lam đọc thử rồi ghi dia_ban.json "da_lam" (giữ khóa khác); file không đọc được / ngoài danh sách / tên có đường
    dẫn → 422 không ghi; đang chạy việc → 423; file None = bỏ danh sách; tab ngữ cảnh cũ → 409 (dữ liệu giả)."""
    cfg = dia_ban_tam
    f = cfg.DIA_BAN_PATH
    bieu1_moi(cfg.INPUT_EXCEL / 'b1.xlsx', DONG_GIA)
    (cfg.INPUT_EXCEL / 'khac.xlsx').write_bytes(b'khong phai zip')
    assert may.get(f'{URL}/ngu-canh').json()['da_lam'] is None
    for than in ({'file': 'khac.xlsx'}, {'file': 'b1.xlsx', 'sheet': 'Không có'}, {'file': '../b1.xlsx'}, {'file': 'C:/x.xlsx'},
                 {'file': 'khong_co.xlsx'}):
        r = may.put(f'{URL}/da-lam', json=than)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', than
    assert not f.exists()
    dv.viec.chay('thu', 'Việc thử', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], dia_ban='t/p')
    try:
        assert may.put(f'{URL}/da-lam', json={'file': 'b1.xlsx'}).status_code == 423 and not f.exists()
    finally:
        dv.viec.runner.stop()
    f.write_text('{"ma_xa": "07519"}', encoding='utf-8')
    r = may.put(f'{URL}/da-lam', json={'file': 'b1.xlsx', 'sheet': ''})
    assert r.status_code == 200 and r.json() == {'khai_bao': {'file': 'b1.xlsx', 'sheet': 'BIEU 01'},
                                                 'cau': 'Đọc được 2 mã GCN và 2 thửa (tờ/thửa bản đồ địa chính) trong 2 dòng.'}
    assert json.loads(f.read_text(encoding='utf-8')) == {'ma_xa': '07519', 'da_lam': {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}}
    assert may.get(f'{URL}/ngu-canh').json()['da_lam'] == {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}
    r = may.put(f'{URL}/da-lam', json={'file': None})                                                         # — không — : bỏ danh sách
    assert r.status_code == 200 and r.json()['khai_bao'] is None and json.loads(f.read_text(encoding='utf-8')) == {'ma_xa': '07519'}
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'}).status_code == 200            # tab `may` đổi địa bàn
    r = may_khac.put(f'{URL}/da-lam', json={'file': 'b1.xlsx'})
    assert r.status_code == 409 and json.loads(f.read_text(encoding='utf-8')) == {'ma_xa': '07519'}
