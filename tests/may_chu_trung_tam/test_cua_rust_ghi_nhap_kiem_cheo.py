"""Kiểm chéo PR #728 (tuyến máy quản trị đẩy lên qua cửa Rust): đầu vào lạ, nhận tệp đứt giữa chừng, day_len đẩy dở rồi đẩy lại / đẩy hai
lần / hai máy đẩy cùng lúc — so với chỉ máy chủ Python (cùng cách so của test_cua_rust_ghi_nhap.py)."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata

from sqlalchemy import text

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _gieo, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap import DB, N, PO, ROOT, S, TO6, _gieo_nhap, _hs, _kho, _sha, _tq, may_nhap  # noqa: F401
from .test_day_len import MA_DB, PHIEN_MAY, goc  # noqa: F401
from .test_day_len_rust import mau  # noqa: F401
from .test_day_len_so_don import so  # noqa: F401

NFD = unicodedata.normalize('NFD', 'Thôn Đồng')
JSON = {'Content-Type': 'application/json'}
LON = 65 * 1024 * 1024        # > trần thân tuyến thường 64 MB (#1029/#1704): cả hai bản trả 413 qua_lon

BUOC = [
    # khóa lặp trong JSON: dict của Python lấy giá trị sau (chỗ của lần đầu)
    B('moc_khoa_lap', 'admin', 'PUT', DB + '/tien-do-moc', headers=JSON,
      content=b'{"moc": {"2026-11-05": {"tong": {"a": 1}}, "2026-11-05": {"tong": {"b": 2}, "x": 1e5}}}'),
    B('po_khoa_lap', 'admin', 'PUT', PO + 'ocr_lap', headers=JSON,
      content=b'{"manifest": {"a": 1, "b": 2, "a": 3.0}, "manifest": {"c": -0.0, "c": 1E2}}'),
    B('to_khac_lap', 'admin', 'POST', DB + '/ban-do/to-khac', headers=JSON,
      content=('{"theo_bo": {"nam": {"5": "x"}, "nam": {"5": "%s", "9": "y"}}}' % S['s1']).encode()),
    # tên có dấu dạng NFD: lưu nguyên như bản Python
    B('hs_nfd', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', json={'ho_so': [
        _hs('HS' + NFD, {'ten': NFD}, (NFD + ' - GCN.pdf', 's1', 1))]}),
    B('hq_nfd', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': NFD, 'tep': _tq((NFD + '/a.pdf', 's2'))}),
    B('td_nfd', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('dau_vao/excel/' + NFD + '.xlsx', 's2'))}),
    B('po_nfd', 'admin', 'PUT', PO + 'ocr_%C3%B4', 'python', json={}),
    # chữ điều khiển / NUL / số lạ trong ket_qua
    B('hs_nul_gia_tri', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', json={'ho_so': [_hs('HSN', {'a': 'x\u0000y\u001fz'})]}),
    B('hs_nul_khoa', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), json={'ho_so': [_hs('HSK', {'a\u0000': 1})]}),
    B('hs_inf', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), headers=JSON,
      content=b'{"ho_so": [{"ma": "HSI", "ket_qua": {"a": 1e400}}]}'),
    B('hs_nan', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), headers=JSON,
      content=b'{"ho_so": [{"ma": "HSI", "ket_qua": {"a": NaN}}]}'),
    B('hs_so_lon', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', headers=JSON,
      content=b'{"ho_so": [{"ma": "HSL", "ket_qua": {"a": 123456789012345678901234567890}}]}'),
    B('hs_so_trang_lon', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), json={'ho_so': [
        {'ma': 'HST', 'ket_qua': {}, 'tep': [{'ten': 'a.pdf', 'sha256': S['s1'], 'so_trang': 3_000_000_000}]}]}),
    B('hs_trung_ten_tep', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), json={'ho_so': [
        _hs('HSD', {}, ('a.pdf', 's1', 1), ('a.pdf', 's2', 1))]}),
    # lô có chỗ phải nhường ở mục sau: bản Rust không được ghi mục trước rồi mới nhường (tốn số id → id lệch bản Python)
    B('hs_lo_nhuong_giua', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', bo=('loi', 'ma_loi'), json={'ho_so': [
        _hs('HSG1', {'a': 1}, ('g.pdf', 's3', 1)), _hs('HSG2', {'b\u0000': 1})]}),
    B('to_lo_nhuong_giua', 'admin', 'PUT', DB + '/ban-do/to', 'python', json={'to': [
        {'bo': 'nam', 'so_to': '10', 'sha256': TO6[0], 'noi_dung': TO6[1]}, {'bo': 'nam', 'so_to': '11', 'sha256': TO6[0], 'noi_dung': '!!'}]}),
    B('po_nul_moi', 'admin', 'PUT', PO + 'ocr_nul', 'python', bo=('loi', 'ma_loi'), json={'manifest': {'k\u0000': 1}}),
    # Content-Type lạ / thân không phải JSON
    B('hs_ct_text', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', headers={'Content-Type': 'text/plain'},
      content=json.dumps({'ho_so': [_hs('HSC', {})]}).encode()),
    B('hs_ct_charset', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', headers={'Content-Type': 'application/json; charset=utf-8'},
      content=json.dumps({'ho_so': [_hs('HSC', {'a': 1})]}).encode()),
    B('hs_json_hong', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', 'python', headers=JSON, content=b'{"ho_so": [}'),
    # #1704 hạ trần tuyến thường xuống 64 MB: cửa Rust tự trả 413 như lớp ngoài Python, không chuyển sang Python nữa
    B('moc_qua_lon', 'admin', 'PUT', DB + '/tien-do-moc', headers=JSON, content=b'{"moc": {}, "x": "' + b'a' * LON + b'"}'),
    # bản đồ: trùng số tờ trong một lô, base64 thiếu đệm, goc không phải chữ
    B('to_trung_so_to', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [
        {'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': TO6[1]}, {'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': TO6[1]}]}),
    B('to_b64_khong_dem', 'admin', 'PUT', DB + '/ban-do/to', 'python', json={'to': [
        {'bo': 'nam', 'so_to': '9', 'sha256': TO6[0], 'noi_dung': TO6[1].rstrip('=') + 'A'}]}),
    B('to_goc_so', 'admin', 'PUT', DB + '/ban-do/to', 'python', json={'to': [
        {'bo': 'nam', 'so_to': '9', 'sha256': TO6[0], 'noi_dung': TO6[1], 'goc': {'nguon': 5}}]}),
    # cây tệp: cùng đường dẫn hai lần khác nội dung → thêm rồi thay trong một lần gọi
    B('td_trung_khac', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('dau_vao/x.xlsx', 's1'), ('dau_vao/x.xlsx', 's2'))}),
    B('hq_bo_khac_null', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'Alpha', 'tep': [], 'bo_khac': None}),
    # thứ tự kiểm: 404 trước 409 thiếu tệp / 422 mã phiên
    B('hs_khong_po_thieu', 'admin', 'PUT', N + '/phien-ocr/999999/ho-so', json={'ho_so': [_hs('HS6', {}, ('a.pdf', 's9', 1))]}),
    B('hq_khong_db_thieu', 'admin', 'PUT', N + '/dia-ban/999999/ho-so-quet', json={'don_vi': 'Alpha', 'tep': _tq(('a.pdf', 's9'))}),
    B('td_khong_db_thieu', 'admin', 'PUT', N + '/dia-ban/999999/tep', json={'tep': _tq(('a.xlsx', 's9'))}),
    B('po_khong_db_ma_sai', 'admin', 'PUT', N + '/dia-ban/999999/phien-ocr/ocr.', json={}),
    # tệp: mã viết hoa (FastAPI khớp, cửa không) → Python; Content-Type JSON với thân là tệp → vẫn là tệp
    B('tep_hoa', 'admin', 'PUT', N + '/tep/' + S['s9'].upper(), 'python', content=b'chua tai len'),
    B('tep_ct_json', 'admin', 'PUT', N + '/tep/' + S['s9'], headers=JSON, content=b'chua tai len'),
    B('tep_lai_dung', 'admin', 'PUT', N + '/tep/' + S['s9'], content=b'chua tai len'),
    B('tep_lai_sai', 'admin', 'PUT', N + '/tep/' + S['s9'], content=b'chua tai lem'),
]


def _anh_jsonb(m):
    """Chữ JSONB thô của các cột JSON tuyến đẩy lên ghi (NULL khác JSON null, số giữ cách viết)."""
    with m.engine.connect() as kn:
        return {b: kn.execute(text(f'SELECT {c} FROM {b} ORDER BY id')).all() for b, c in (
            ('to_ban_do', 'id, goc::text, goc IS NULL'), ('phien_ocr', 'id, manifest::text, tong_ket::text'),
            ('ho_so', 'id, ket_qua::text'), ('tien_do_moc', 'id, du_lieu::text'), ('nhat_ky', 'id, sau::text, truoc IS NULL'))}


def _chay(m, kh, buoc, sau_gieo=None):
    c = _gieo_nhap(m)
    if sau_gieo:
        with m.engine.begin() as kn:
            kn.execute(text(sau_gieo), {'db': c['db0']})
    ra = []
    for b in buoc:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m), _kho(m), _anh_jsonb(m)


def test_dau_vao_la_nhu_python(may_nhap):  # noqa: F811
    ra_py, anh_py, kho_py, j_py = _chay(may_nhap, may_nhap.py, BUOC)
    ra_rs, anh_rs, kho_rs, j_rs = _chay(may_nhap, may_nhap.rs, BUOC)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        if not kq and not b['bo'] and GIO.sub('GIỜ', a.text) != GIO.sub('GIỜ', r.text):
            lech.append(f'{b["ten"]}: thân khác byte')
        if (ai := r.headers.get('x-banin-cua', 'python')) != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời ({r.status_code}), mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert j_py == j_rs
    assert kho_py == kho_rs and not [f for f in kho_rs if f.endswith('.tam')]
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert j['moc_khoa_lap'].json() == {'them': 1, 'giu': 0}
    assert j['td_trung_khac'].json() == {'them': 1, 'thay': 1, 'giu': 0}
    assert j['tep_lai_sai'].status_code == 422


# bộ chính đặt trên bản web (sua_web_luc): lượt đẩy đổi bộ chính khác thì giữ bản máy chủ, báo 'chinh' (ban_do.ap_bo)
BUOC_CHINH = [
    B('bo_chinh_web', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'nam', 'bo': [
        {'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935', 'to': ['5']}, {'ma': 'web_sua', 'ten': 'Web Sửa', 'mau': '#222'},
        {'ma': 'web_them', 'ten': 'Web Thêm', 'mau': '#444'}]}),
    B('bo_chinh_web_ghi_de', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'nam', 'ghi_de': True, 'bo': [
        {'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935', 'to': ['5']}, {'ma': 'web_sua', 'ten': 'Web Sửa', 'mau': '#222'}]}),
]


def test_bo_chinh_dat_tren_web_nhu_python(may_nhap):  # noqa: F811
    dat = "UPDATE bo_ban_do SET chinh = (ma = 'web_sua') WHERE dia_ban_id = :db AND bo_luc IS NULL"
    ra_py, anh_py, kho_py, j_py = _chay(may_nhap, may_nhap.py, BUOC_CHINH, dat)
    ra_rs, anh_rs, kho_rs, j_rs = _chay(may_nhap, may_nhap.rs, BUOC_CHINH, dat)
    for b, a, r in zip(BUOC_CHINH, ra_py, ra_rs):
        assert not _so_tra_loi(a, r, ()) and a.text == r.text, (b['ten'], a.text, r.text)
        assert r.headers.get('x-banin-cua') == 'rust', b['ten']
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert {'ma': 'web_sua', 'ten': 'Web Sửa', 'ly_do': 'chinh'} in ra_rs[0].json()['giu_may_chu']


def _gui_do(cong, duong, dau, phan, tong):
    """PUT với Content-Length = tong nhưng chỉ gửi `phan` byte rồi đóng kết nối (máy quản trị mất mạng giữa lúc tải tệp)."""
    with socket.create_connection(('127.0.0.1', cong), timeout=10) as s:
        h = ''.join(f'{k}: {v}\r\n' for k, v in dau.items())
        s.sendall(f'PUT {duong} HTTP/1.1\r\n{h}Content-Length: {tong}\r\n\r\n'.encode() + phan)


def test_tai_tep_dut_giua_chung_khong_de_lai_gi(may_nhap):  # noqa: F811
    m = may_nhap
    noi_dung = os.urandom(3 * 1024 * 1024)
    sha = _sha(noi_dung)
    for kh, cong in ((m.py, m.cong_py), (m.rs, int(m.cua.goc.rsplit(':', 1)[1]))):
        c = _gieo_nhap(m)
        dau = {**c['h']['admin'], **so_cua_host()}
        _gui_do(cong, f'{N}/tep/{sha}', dau, noi_dung[:1024 * 1024], len(noi_dung))
        r = kh.get('/api/v1/toi', headers=c['h']['admin'])            # máy chủ vẫn trả lời sau khi khách bỏ dở
        assert r.status_code == 200
        for _ in range(50):                                            # máy chủ dọn tên tạm khi thấy kết nối đứt
            if not [f for f in _kho(m) if sha in f or f.endswith('.tam')]:
                break
            time.sleep(0.1)
        assert not [f for f in _kho(m) if sha in f or f.endswith('.tam')], _kho(m)
        r = kh.put(f'{N}/tep/{sha}', headers=c['h']['admin'], content=noi_dung)
        assert r.status_code == 200 and r.json() == {'sha256': sha, 'co': len(noi_dung), 'moi': True}, r.text
        assert len([f for f in _kho(m) if f.endswith(sha)]) == 1 and not [f for f in _kho(m) if f.endswith('.tam')]


def so_cua_host():
    from . import so_cua
    return so_cua.CUNG_HOST


def _day_len(m, lenh, goc_url, noi, *them, env_them=None):
    from test_banin_lenh import nhi_phan
    c_phien = m._phien_admin
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_RUST', 'TRUNG_TAM_PHIEN'))}
    env.update({'TRUNG_TAM_PHIEN': c_phien, 'GTDD_DATA_ROOT': str(noi), 'PYTHONIOENCODING': 'utf-8', **(env_them or {})})
    cmd = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.day_len'] if lenh == 'py' else [nhi_phan(), 'day-len']
    r = subprocess.run([*cmd, MA_DB, '--may-chu', goc_url, '--goc', str(noi), *them], cwd=ROOT, env=env, capture_output=True, timeout=600)
    return r.returncode, r.stdout.decode('utf-8').replace('\r\n', '\n'), r.stderr.decode('utf-8', errors='replace')


DU = ['--phien', PHIEN_MAY, '--don-ddk', 'Thôn A', '--ho-so-quet', 'Thôn A', '--tep', 'dau_vao/excel', 'bao_cao_ngay']


def _ba_luot(m, lenh, goc_url, mau, noi):
    """Đẩy dở (chỉ JSON, không bản đồ) → đẩy đủ → đẩy lại lần nữa: (mã, dòng in, ảnh CSDL, kho) sau mỗi lượt."""
    kq = []
    for them in (['--phien', PHIEN_MAY, '--bo-qua-tep', '--bo-qua-ban-do'], DU, [*DU, '--keo-khai-bao', '--go-file-khac']):
        ma, ra, loi = _day_len(m, lenh, goc_url, noi, *them)
        ra = re.sub(r'_\d{8}_\d{6}', '_GIỜ', ra)          # thư mục sao lưu khai báo mang giờ chạy
        kq.append((ma, ra, _anh(m), _kho(m), loi[-2000:] if ma else ''))
    return kq


def test_day_len_do_dang_roi_lai_hai_lan(may_nhap, mau, tmp_path):  # noqa: F811
    from test_banin_lenh import nhi_phan
    m = may_nhap
    for lenh in ('py', 'rs') if nhi_phan() else ('py',):
        ket = []
        for goc_url in (f'http://127.0.0.1:{m.cong_py}', m.cua.goc):
            c = _gieo(m)
            m._phien_admin = c['h']['admin']['Authorization'].split(' ', 1)[1]
            for f in m.kho.rglob('*'):
                if f.is_file():
                    f.unlink()
            noi = tmp_path / f'chay_{lenh}'
            if noi.exists():
                shutil.rmtree(noi)
            shutil.copytree(mau, noi)
            ket.append(_ba_luot(m, lenh, goc_url, mau, noi))
        for i, ((ma, ra, anh, kho, loi), (ma2, ra2, anh2, kho2, loi2)) in enumerate(zip(*ket)):
            # lượt đẩy lại không --ghi-de: sổ / bảng đã có trên máy chủ báo "không nhập đè" (mã 1) — như nhau ở hai bên là được
            # (`banin day-len` gặp tham số chưa có bản Rust thì thoát 75 — lệnh vỏ chạy bản Python)
            assert ma == 0 or 'không nhập đè' in ra or (lenh, ma, ra) == ('rs', 75, ''), (lenh, i, ra, loi)
            assert (ma2, ra2) == (ma, ra), (lenh, i, ra2, loi2)
            assert not (lech := _so_anh(anh, anh2)), (lenh, i, lech[:30])
            assert kho2 == kho, (lenh, i)


def _dem(m):
    """Số dòng và nội dung theo khóa tự nhiên (bỏ id / giờ) của các bảng tuyến đẩy lên ghi — so được khi hai lượt chạy xen nhau."""
    with m.engine.connect() as kn:
        q = {
            'phien_ocr': 'SELECT ma, manifest::text, tong_ket::text FROM phien_ocr',
            'ho_so': 'SELECT p.ma, h.ma, h.ket_qua::text FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id',
            'ho_so_tep': 'SELECT h.ma, t.ten, e.sha256, t.so_trang FROM ho_so_tep t JOIN ho_so h ON h.id = t.ho_so_id JOIN tep e ON e.id = t.tep_id',
            'tep': 'SELECT sha256, co FROM tep',
            'bo_ban_do': 'SELECT ma, ten, mau, xa_cu, thu_tu, chinh FROM bo_ban_do',
            'to_ban_do': 'SELECT b.ma, t.so_to, t.sha256, t.so_thua, t.goc::text FROM to_ban_do t JOIN bo_ban_do b ON b.id = t.bo_id',
            'ho_so_quet': 'SELECT q.loai, q.don_vi, q.duong, e.sha256 FROM ho_so_quet q JOIN tep e ON e.id = q.tep_id',
            'tep_dia_ban': 'SELECT d.duong, e.sha256 FROM tep_dia_ban d JOIN tep e ON e.id = d.tep_id',
            'tien_do_moc': 'SELECT ngay::text, du_lieu::text FROM tien_do_moc',
            'phan_loai_thua': 'SELECT tdp, ma_to_thua, gia_tri::text FROM phan_loai_thua',
            'don_dkdd': 'SELECT ma, thon, trang_thai FROM don_dkdd',
            'bao_cao': 'SELECT duong_dan FROM bao_cao',
        }
        return {b: sorted(tuple(str(x) for x in r) for r in kn.execute(text(s))) for b, s in q.items()}


def test_hai_may_day_cung_luc_qua_cua(may_nhap, mau, tmp_path):  # noqa: F811
    """Hai lượt day_len (bản Python và `banin day-len` nếu có) cùng lúc vào cửa, rồi một lượt nữa: CSDL (theo khóa tự nhiên) + kho tệp như
    một lượt rồi lượt nữa chỉ vào Python."""
    from test_banin_lenh import nhi_phan
    m = may_nhap
    ket = []
    for goc_url, song_song in ((f'http://127.0.0.1:{m.cong_py}', False), (m.cua.goc, True)):
        c = _gieo(m)
        m._phien_admin = c['h']['admin']['Authorization'].split(' ', 1)[1]
        for f in m.kho.rglob('*'):
            if f.is_file():
                f.unlink()
        cay = []
        for k in ('a', 'b'):
            noi = tmp_path / f'may_{k}'
            if noi.exists():
                shutil.rmtree(noi)
            shutil.copytree(mau, noi)
            cay.append(noi)
        if song_song:
            ra = {}
            lenh = ['py', 'rs' if nhi_phan() else 'py']
            th = [threading.Thread(target=lambda i=i: ra.__setitem__(i, _day_len(m, lenh[i], goc_url, cay[i], *DU))) for i in (0, 1)]
            for t in th:
                t.start()
            for t in th:
                t.join()
            # lượt xen nhau có thể vấp ràng buộc duy nhất ở bản Python (500) — lượt đẩy lại phải sửa được hết
            _day_len(m, 'py', goc_url, cay[0], *DU)
        else:
            _day_len(m, 'py', goc_url, cay[0], *DU)
            _day_len(m, 'py', goc_url, cay[1], *DU)
        ket.append((_dem(m), _kho(m)))
    (d1, k1), (d2, k2) = ket
    assert k1 == k2
    for b in d1:
        assert d1[b] == d2[b], (b, d1[b][:5], d2[b][:5])
