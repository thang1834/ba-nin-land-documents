"""Chạy việc qua JobService + /api/viec/* (02 D.3–D.4, D.20–D.24, D.75–D.80). Script giả trong thư mục tạm — không chạy script thật."""

import time

from core.runner import wait_until

IN_DONG = 'import os\nprint("✓ một")\nprint("⚠ hai")\nprint("✗ ba")\nprint("GOC=" + os.environ.get("GTDD_DATA_ROOT", ""))\n' \
          'print("DB=" + os.environ.get("GTDD_DIA_BAN", ""))\n'


def _cho_xong(dv):
    assert wait_until(lambda: not dv.viec.dang_chay(), timeout=30)


def test_chay_log_co_so_thu_tu_va_moi_truong_con(dia_ban_tam, dv, may, kich_ban):
    tt = dv.viec.chay('thu', 'Việc thử', kich_ban('in.py', IN_DONG), [], du_lieu={'phien': 'p1'}, dia_ban='t/p')
    assert tt['nhan'] == 'Việc thử' and tt['loai'] == 'thu' and tt['du_lieu'] == {'phien': 'p1', 'dia_ban': 't/p'}
    _cho_xong(dv)
    d = may.get('/api/viec/trang-thai', params={'dong': 3}).json()
    assert d['dang_chay'] is False and d['ket_qua'] == 'xong' and d['so_viec_xong'] == 1 and d['da_chay'].endswith('giây')
    assert d['trang'] == ''                                                 # việc không của trang nào: không trỏ trang
    for k in ('argv', 'log_file', 'returncode', 'pid'):
        assert k not in d                                                   # không lộ lệnh, đường dẫn log, mã thoát, pid (02 D.75)
    assert [x['chu'] for x in d['dong_cuoi']][-1].startswith('--- kết thúc')
    log = may.get('/api/viec/log', params={'sau': 0}).json()
    chu = [x['chu'] for x in log['dong']]
    assert chu[:3] == ['✓ một', '⚠ hai', '✗ ba'] and [x['lop'] for x in log['dong'][:3]] == ['ok', 'warn', 'err']
    assert f'GOC={dia_ban_tam.DATA_ROOT}' in chu and 'DB=t/p' in chu          # con chạy trên đúng cây tạm (02 D.23)
    so = [x['so'] for x in log['dong']]
    assert so == list(range(so[0], so[0] + len(so))) and log['tong'] == so[-1]
    sau = may.get('/api/viec/log', params={'sau': so[2]}).json()
    assert [x['chu'] for x in sau['dong']][0] == chu[3] and not sau['mat']
    assert may.get('/api/viec/log', params={'sau': log['tong']}).json()['dong'] == []


def test_viec_thu_hai_bi_tu_choi_423(dv, may, kich_ban):
    ngu = kich_ban('ngu.py', 'import time\nprint("bắt đầu", flush=True)\ntime.sleep(30)\n')
    dv.viec.chay('thu', 'Việc dài', ngu, [], dia_ban='t/p')
    try:
        from api.loi import LoiApi
        try:
            dv.viec.chay('thu', 'Việc khác', ngu, [], dia_ban='t/p')
            assert False
        except LoiApi as e:
            assert e.status == 423 and e.loi == 'Đang chạy: Việc dài. Dừng việc đó hoặc chờ xong.'
        d = may.get('/api/viec/trang-thai').json()
        assert d['dang_chay'] and d['nhan'] == 'Việc dài' and d['tien_do']['thong_diep'] and d['ket_qua'] is None
    finally:
        r = may.post('/api/viec/dung')
    assert r.status_code == 200 and r.json()['da_dung'] is True
    _cho_xong(dv)
    assert may.get('/api/viec/trang-thai').json()['ket_qua'] == 'dung'
    assert may.post('/api/viec/dung').json()['da_dung'] is False


def test_khong_khoi_chay_duoc_la_503_khong_phai_dang_chay(dv, kich_ban, monkeypatch):
    import subprocess
    from api.loi import LoiApi

    def hong(*a, **k):
        raise OSError('giả: không tạo được tiến trình')
    monkeypatch.setattr(subprocess, 'Popen', hong)
    try:
        dv.viec.chay('thu', 'Việc thử', kich_ban('in.py', IN_DONG), [], dia_ban='t/p')
        assert False
    except LoiApi as e:
        assert e.status == 503 and e.ma == 'khong_khoi_chay' and 'Không khởi chạy được' in e.loi
    assert not dv.viec.dang_chay()


def test_dung_re_theo_loai_viec(dv, may, kich_ban):
    goi = []

    def moc(js, viec):
        goi.append(viec['du_lieu'])
        js.runner.stop()
    dv.viec.dang_ky_dung('doc_ban_do', moc)
    dv.viec.chay('doc_ban_do', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], du_lieu={'bo': 'b1'}, dia_ban='t/p')
    assert may.post('/api/viec/dung').json()['da_dung'] and goi == [{'bo': 'b1', 'dia_ban': 't/p'}]


def test_dung_mang_ngu_canh(dia_ban_tam, dv, may, may_khac, kich_ban):
    """Tab cũ (ngữ cảnh lệch) không dừng được việc."""
    dia_ban_tam.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=dia_ban_tam.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    dv.viec.chay('thu', 'Việc dài', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], dia_ban='bac_ninh/cam_ly')
    try:
        assert may_khac.post('/api/viec/dung').status_code == 409 and dv.viec.dang_chay()
    finally:
        dv.viec.runner.stop()


def test_tai_log_txt_co_bom(dv, may, kich_ban):
    assert may.get('/api/viec/log/tai').status_code == 404
    dv.viec.chay('thu', 'Việc thử', kich_ban('in.py', IN_DONG), [], dia_ban='t/p')
    _cho_xong(dv)
    r = may.get('/api/viec/log/tai')
    assert r.status_code == 200 and r.content.startswith('﻿'.encode('utf-8')) and '✓ một' in r.content.decode('utf-8')
    assert ".txt" in r.headers['content-disposition'] and r.headers['cache-control'] == 'no-store'


def test_dau_tien_trinh_may_chu(dv, may, tmp_path):
    """`may_chu` trong trạng thái việc: dấu của tiến trình máy chủ — giữ nguyên qua lần dựng lại app (nạp lại code sau F5, cùng runner),
    đổi khi là tiến trình khác (runner mới) → SPA nhận ra việc đang chạy đã bị ngắt. Không phải pid."""
    import os

    from api.viec import JobService
    from core.runner import JobRunner
    d = may.get('/api/viec/trang-thai').json()
    assert len(d['may_chu']) == 8 and d['may_chu'] != str(os.getpid())
    assert JobService(dv.viec.runner, dv.viec.root).trang_thai()['may_chu'] == d['may_chu']
    assert JobService(JobRunner(log_dir=tmp_path / '_log_khac'), dv.viec.root).trang_thai()['may_chu'] != d['may_chu']


def test_xong_chi_khi_doc_het_log(dv, kich_ban):
    """Tiến trình thoát mà luồng đọc log chưa xong vẫn tính là đang chạy (10-tong-hop T21)."""
    dv.viec.chay('thu', 'Việc thử', kich_ban('nhieu.py', 'for i in range(3000):\n    print("dòng", i)\n'), [], dia_ban='t/p')
    _cho_xong(dv)
    d = dv.viec.trang_thai()
    assert d['ket_qua'] == 'xong' and dv.viec.log(0)['tong'] >= 3001
    time.sleep(0)
