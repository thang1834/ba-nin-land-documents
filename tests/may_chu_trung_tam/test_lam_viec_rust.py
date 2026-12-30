"""Vòng nhận việc bản Rust (`banin-may-chu lam-viec`, rust/crates/may_chu/src/viec_nen/lam_viec.rs) so với bản Python
(`python -m trung_tam.lam_viec`): cùng hàng đợi trên CSDL thử, chạy `--mot-lan` bản Python, dọn bảng + kho tệp, dựng lại, chạy bản Rust —
bảng viec, sự kiện, nhật ký, sổ theo dõi và kho tệp sau khi chạy phải trùng. Thân cả tám loại `bao_cao` / `buoc_1` / `buoc_2` / `update_number` / `delete_image` / `sheet_bcn` / `do_gt` / `doc_bia` bản Rust tự làm (lát 5 gỡ
Python; `bao_cao` xuất kèm hồ sơ / đánh dấu bàn giao khi xuất xong vẫn giao Python), dạng thân bản Rust nhường giao lại bản Python (`--viec <id> --lan <n>`); việc Bước 2 thật thân Rust dựng vùng tạm + áp sổ,
bước tracker vẫn chạy scripts/2_gcn_tracker.py (BANIN_LENH_RUST không bật trong test) như khi bản Python tự nhận. Việc Bước 5 thật: một test so hai bản trên script thật. Riêng `sheet_bcn` có Drive: một test so hai bản trên máy chủ Google giả (google_gia.py), kể cả file đổi
trong lúc đưa → xếp lượt mới; `doc_bia`: một test so hai bản với OCR giả (kết quả cố định theo nội dung ảnh), kể cả bìa
đổi trong lúc đọc → xếp lượt mới.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import buoc_2 as B2
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import viec as V
from trung_tam import viec_tam as VT
from trung_tam.kho_tep import FileStore

from .http_that import don_bang, kiem_csdl_thu
from .test_buoc_2 import _ghi_nguon, _thua
from .test_quan_tri_rust import GOC, _nhi_phan

pytestmark = [pytest.mark.chi_python, pytest.mark.nhieu_ket_noi]
PHIEU = ('a' * 64, 'b' * 64, 'c' * 64)
GIO = ('han_thue', 'khong_truoc', 'tao_luc', 'bat_dau_luc', 'xong_luc')


@pytest.fixture
def rust():
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    return exe


def _env(url, kho):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TRUNG_TAM_', 'BANIN_'))}
    env.update(TRUNG_TAM_DB_URL=url, PYTHONUTF8='1', BANIN_VIEC_PYTHON=sys.executable)
    if kho:
        env['TRUNG_TAM_KHO_TEP'] = str(kho)
    return env


def _chay(lenh, args, url, kho):
    goi = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.lam_viec', *args] if lenh == 'py' else [lenh, 'lam-viec', *args]
    return subprocess.run(goi, cwd=GOC, env=_env(url, kho), capture_output=True, timeout=600)


def _dung(phien, kho, tmp_path):
    """Hàng đợi mẫu → {id việc: nhãn}."""
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    nd = M.User(email='xep@gmail.com', vai='admin')
    phien.add_all([db, nd])
    phien.flush()
    nguon = tmp_path / 'p1.xlsx'                                # một file cho mọi lượt (openpyxl ghi giờ tạo vào file)
    if not nguon.is_file():
        _ghi_nguon(nguon, {'Đất ở - Có chủ': [_thua('1_2', 'Người Một')], 'NN - Có chủ': [_thua('3_4', 'Người Hai')]})
    sha256, co, _ = FileStore(kho).import_file(nguon)
    TDB.write(phien, db.id, [(B2.source_path('p1'), sha256, co)])
    qua = text("now() - interval '1 hour'")
    viec = {
        'buoc_2_that': M.Job(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p1'}, nguoi_tao_id=nd.id),
        'so_nen_khong_phien': M.Job(dia_ban_id=db.id, loai='cap_nhat_so', tham_so={'bang': 'ra_soat.xlsx'}, khoa_trung='so_nen:x'),
        'bao_cao_khong_phien': M.Job(dia_ban_id=db.id, loai='bao_cao', tham_so={'xuat_ho_so': 'khong', 'so': 1.5}, nguoi_tao_id=nd.id),
        'buoc_2_thieu_tep': M.Job(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p2'}),
        'qua_han_3_lan': M.Job(dia_ban_id=db.id, loai='bao_cao', trang_thai='dang_lam', so_lan_nhan=3, han_thue=qua, bat_dau_luc=qua),
        'qua_han_nhan_lai': M.Job(dia_ban_id=db.id, loai='cap_nhat_so', trang_thai='dang_lam', so_lan_nhan=1, han_thue=qua,
                                   bat_dau_luc=qua, tien_do=40, thong_bao='đang ghi', nhat_ky_truc_tiep={'tong': 1, 'dong': ['dòng cũ']}),
        'hen_gio': M.Job(dia_ban_id=db.id, loai='cap_nhat_so', khong_truoc=text("now() + interval '1 hour'")),
        # đọc mã bìa (KT-5) ở làn ngắn: hồ sơ không còn → không đọc gì, việc xong thì xóa khỏi bảng (chỉ còn sự kiện)
        'doc_bia_khong_ho_so': M.Job(dia_ban_id=db.id, loai='doc_bia', tham_so={'ho_so_id': 999999}, khoa_trung='doc_bia:999999'),
        'nham_may_tho': M.Job(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p1', 'may_tho': 999}),
        'nham_may_tho_cua': M.Job(dia_ban_id=db.id, loai='bao_cao', tham_so={'may_tho_cua': 999999}),
        'loai_khac': M.Job(dia_ban_id=db.id, loai='ocr', tham_so={}),
        'dang_lam_con_han': M.Job(dia_ban_id=db.id, loai='buoc_2', trang_thai='dang_lam', so_lan_nhan=1,
                                   han_thue=text("now() + interval '1 hour'")),
        # lượt quét (KT-4): việc máy thợ quá hạn lâu về hàng dù máy làm việc của máy chủ không nhận loại đó; quá hạn chưa lâu thì để nguyên
        'tho_qua_han_lau': M.Job(dia_ban_id=db.id, loai='ocr', trang_thai='dang_lam', so_lan_nhan=1, han_thue=qua, tien_do=30,
                                  thong_bao='đang đọc'),
        'tho_qua_han_moi': M.Job(dia_ban_id=db.id, loai='ocr', trang_thai='dang_lam', so_lan_nhan=2,
                                  han_thue=text("now() - interval '10 minutes'")),
        # thư mục tạm của việc đọc phiếu (viec_tam, 02/12/2026): chờ / đang đọc quá 1 giờ → lỗi; việc mới giữ tệp; tệp mồ côi cũ → xóa
        'phieu_cho_lau': M.Job(dia_ban_id=db.id, loai='doc_phieu', tham_so={'tep': [PHIEU[0]]}, tao_luc=text("now() - interval '2 hours'")),
        'phieu_dang_doc_lau': M.Job(dia_ban_id=db.id, loai='doc_phieu', tham_so={'tep': [PHIEU[1]]}, trang_thai='dang_lam', so_lan_nhan=1,
                                     han_thue=text("now() + interval '5 minutes'"), tao_luc=text("now() - interval '2 hours'")),
        'phieu_moi': M.Job(dia_ban_id=db.id, loai='doc_phieu', tham_so={'tep': [PHIEU[2]]}),
        # thân việc bản Rust (lát 5): delete_image xóa tệp '1…' (+ bản làm rõ .jpg), giữ tệp '2…' đã có lại dòng tep, sha lạ hỏng →
        # báo lỗi thử lại đủ 3 lượt thành loi; sheet_bcn chưa nối Drive (env không có token) → xong, xóa việc, không xếp lượt mới
        'xoa_anh_hong': M.Job(dia_ban_id=db.id, loai='xoa_anh',
                               tham_so={'sha256': ['1' * 64, '2' * 64, 'khong-phai-sha']}),
        'sheet_bcn_khong_drive': M.Job(dia_ban_id=db.id, loai='sheet_bcn', tham_so={},
                                        khoa_trung=f'sheet_bcn:{db.id}'),
        # thân buoc_1 bản Rust (lát 5): tệp TDP của kế hoạch có trong cây tệp nhưng thiếu trong kho → báo lỗi đúng câu
        # bản Python (KhongChayDuoc), không chạy script
        'buoc_1_thieu_tep': M.Job(dia_ban_id=db.id, loai='buoc_1', nguoi_tao_id=nd.id,
                                   tham_so={'kieu': 'phan_loai', 'dot': 'p1', 'moi': 'dau_vao/excel/tdp.xlsx'}),
    }
    phien.add(M.FileRecord(sha256='2' * 64, co=3))
    TDB.write(phien, db.id, [('bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', '3' * 64, 4),
                            ('dau_vao/excel/tdp.xlsx', '4' * 64, 4)])
    for sha in ('1' * 64, '2' * 64, '3' * 64):
        f = kho / sha[:2] / sha[2:4] / sha
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b'anh')
    lam_ro = kho / '.lam_ro_gt' / '11'
    lam_ro.mkdir(parents=True, exist_ok=True)
    (lam_ro / f"{'1' * 64}_nguyen.jpg").write_bytes(b'ro')
    (lam_ro / f"{'1' * 64}_khac.png").write_bytes(b'giu')
    cu = time.time() - 600
    for sha in (*PHIEU, 'e' * 64):                              # 'e…': tệp mồ côi
        f = VT.path(kho, sha)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b'anh phieu')
        os.utime(f, (cu, cu))
    for v in viec.values():                                     # thêm lần lượt: id tăng theo thứ tự trên (thứ tự nhận)
        phien.add(v)
        phien.flush()
    phien.commit()
    return {v.id: k for k, v in viec.items()}, db.id


def _anh(phien, nhan, db_id, kho):
    phien.rollback()
    q = lambda sql: [list(r) for r in phien.execute(text(sql))]      # noqa: E731

    def chuan(v, k=''):
        # id/giờ hai lượt lệch theo bộ đếm + đồng hồ (don_bang giữ bộ đếm): chuẩn hóa đệ quy mọi khóa *_id,
        # khoa_trung hậu tố id, mốc giờ trong chuỗi (tên file báo cáo theo phút); còn lại so nguyên văn
        if k in GIO:
            return v is not None
        if isinstance(v, dict):
            return {kk: chuan(vv, kk) for kk, vv in v.items()}
        if isinstance(v, list):
            return [chuan(x, k) for x in v]
        if isinstance(v, int) and (k == 'id' or k.endswith('_id')):
            return nhan.get(v, 'id') if k in ('id', 'doi_tuong_id') else 'id'
        if isinstance(v, str):
            v = v.replace('\r\n', '\n')
            if k == 'khoa_trung':
                # hậu tố id (sheet_bcn:<id>, bao_cao:<id>…) và id ở giữa (so_nen:<id phiên>:<bảng>) đều theo bộ đếm
                v = re.sub(r':\d+(?=:|$)', ':id', v)
            return re.sub(r'\d{4}-\d{2}-\d{2}[ _]\d{2}[:.]\d{2}([:.]\d{2})?', 'gio', v)
        return v

    def gon(d):
        d = chuan(d)
        if d.get('dia_ban_id') == db_id:
            d['dia_ban_id'] = 'db'
        if d.get('nguoi_tao_id') is not None:
            d['nguoi_tao_id'] = 'nd'
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    cot = ', '.join(c.name for c in M.Job.__table__.columns)
    return {
        'viec': sorted(gon(dict(zip(cot.split(', '), r))) for r in q(f'SELECT {cot} FROM viec')),
        # doi_tuong_id là varchar (id việc dạng chuỗi, hai lượt lệch theo bộ đếm don_bang giữ) → nhãn việc như id trong du_lieu
        'su_kien': [gon({'loai': r[0], 'doi_tuong': r[1],
                         'doi_tuong_id': nhan.get(int(r[2]), r[2]) if r[1] == 'viec' and (r[2] or '').isdigit() else 'db',
                         'dia_ban_id': r[3],
                         'du_lieu': json.loads(gon(r[4])) if r[1] == 'viec' else r[4]})
                    for r in q('SELECT loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu FROM su_kien ORDER BY id')],
        'nhat_ky': [gon({'hanh_dong': r[0], 'doi_tuong': r[1], 'sau': r[2], 'dia_ban_id': r[3], 'nguon': r[4]})
                    for r in q('SELECT hanh_dong, doi_tuong, sau, dia_ban_id, nguon FROM nhat_ky ORDER BY id')],
        'theo_doi': sorted(json.dumps(r[0], ensure_ascii=False, sort_keys=True) for r in
                           q("SELECT to_jsonb(t) - 'id' - 'dia_ban_id' - 'tao_luc' - 'sua_luc' FROM theo_doi_thua t")),
        'kho': sorted(p.relative_to(kho).as_posix() for p in kho.rglob('*') if p.is_file()),
    }


def test_lam_viec_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        nhan, db_id = _dung(phien, kho, tmp_path)
        r = _chay(lenh, ['--mot-lan'], url_thu, kho)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        kq.append((_anh(phien, nhan, db_id, kho), r.stderr.decode('utf-8', 'replace')[-2000:]))
    (py, loi_py), (rs, loi_rs) = kq
    viec = {json.loads(v)['id']: json.loads(v) for v in py['viec']}
    assert viec['buoc_2_that']['trang_thai'] == 'xong' and viec['qua_han_3_lan']['trang_thai'] == 'loi'
    assert viec['qua_han_nhan_lai']['so_lan_nhan'] == 2 and viec['qua_han_nhan_lai']['trang_thai'] == 'loi'
    assert {viec[k]['trang_thai'] for k in ('hen_gio', 'nham_may_tho', 'nham_may_tho_cua', 'loai_khac')} == {'cho'}
    assert (viec['tho_qua_han_lau']['trang_thai'], viec['tho_qua_han_lau']['thong_bao']) == ('cho', V.RETURN_TO_QUEUE_MESSAGE)
    assert viec['tho_qua_han_moi']['trang_thai'] == 'dang_lam'
    for k in ('phieu_cho_lau', 'phieu_dang_doc_lau'):
        assert (viec[k]['trang_thai'], viec[k]['loi']) == ('loi', VT.OVERTIME_MESSAGE), k
    assert viec['phieu_moi']['trang_thai'] == 'cho'
    tam = [x for x in py['kho'] if x.startswith(VT.FOLDER)]
    assert tam == [f'{VT.FOLDER}/cc/cc/{PHIEU[2]}'], tam               # tệp của việc lỗi + mồ côi xóa, việc còn chờ giữ
    assert 'doc_bia_khong_ho_so' not in viec and any('"doc_bia_khong_ho_so"' in s for s in py['su_kien'])
    xa = viec['xoa_anh_hong']
    assert (xa['trang_thai'], xa['so_lan_nhan']) == ('loi', 3)
    assert xa['loi'] == ('Máy chủ không xóa được 1 tệp ảnh đã dọn khỏi đĩa — báo quản trị viên '
                         '(docs/loi-thuong-gap.md).')
    assert f"11/11/{'1' * 64}" not in py['kho'] and f"22/22/{'2' * 64}" in py['kho']
    assert f".lam_ro_gt/11/{'1' * 64}_nguyen.jpg" not in py['kho']
    assert f".lam_ro_gt/11/{'1' * 64}_khac.png" in py['kho']
    assert 'sheet_bcn_khong_drive' not in viec
    b1 = viec['buoc_1_thieu_tep']
    assert (b1['trang_thai'], b1['loi']) == (
        'loi', 'Máy chủ thiếu tệp tdp.xlsx của địa bàn — đưa file đó lên lại rồi chạy lại Bước 1.')
    assert len(py['theo_doi']) == 2 and len(py['su_kien']) > 10
    for k in py:
        assert rs[k] == py[k], (k, loi_py, loi_rs)


def _mo(goi, url, kho, cwd=GOC, them=None):
    """Chạy vòng nhận việc không --mot-lan trong nhóm tiến trình riêng — để gửi tín hiệu dừng cho CẢ nhóm như systemd gửi mọi tiến trình
    của dịch vụ."""
    env = {**_env(url, kho), **(them or {})}
    kw = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == 'win32' else {'start_new_session': True}
    return subprocess.Popen(goi, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)


def _dung_nhom(p):
    """systemctl stop: SIGTERM cho cả nhóm (Linux); Windows: Ctrl+Break cho cả nhóm (bản Python nghe SIGBREAK, bản Rust nghe Ctrl+Break)."""
    import signal
    if sys.platform == 'win32':
        p.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        os.killpg(p.pid, signal.SIGTERM)


def _cho(dieu_kien, giay=120):
    het = time.monotonic() + giay
    while time.monotonic() < het:
        if dieu_kien():
            return True
        time.sleep(0.2)
    return False


def _trang_thai(phien, ids):
    phien.rollback()
    return {i: tuple(r) for i in ids for r in phien.execute(text('SELECT trang_thai, so_lan_nhan, thong_bao FROM viec WHERE id = :i'), {'i': i})}


def test_python_hai_lan_chay_that_dung_em(phien, engine_thu, url_thu, tmp_path):
    """KT-4 (b)(c) chạy thật `python -m trung_tam.lam_viec` như banin-tho (không --mot-lan): việc Bước 2 / ghi sổ nền chỉ tiến trình con
    làn ngắn nhận được — chúng xong nghĩa là làn ngắn chạy; lượt quét đầu đưa việc quá hạn lâu về hàng; tín hiệu dừng cho cả nhóm → thoát
    mã 0, việc của máy khác không bị đụng."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    kho = tmp_path / 'kho_tep'
    nhan, _ = _dung(phien, kho, tmp_path)
    id_ = {v: k for k, v in nhan.items()}
    p = _mo([sys.executable, '-X', 'utf8', '-m', 'trung_tam.lam_viec', '--nghi', '0.2'], url_thu, kho)
    try:
        xong = ('buoc_2_that', 'so_nen_khong_phien', 'buoc_2_thieu_tep', 'bao_cao_khong_phien', 'qua_han_nhan_lai', 'qua_han_3_lan')
        assert _cho(lambda: all(t[0] in ('xong', 'loi') for t in _trang_thai(phien, [id_[k] for k in xong]).values())), \
            _trang_thai(phien, list(nhan))
    finally:
        _dung_nhom(p)
        _, loi = p.communicate(timeout=90)
    assert p.returncode == 0, loi.decode('utf-8', 'replace')[-3000:]
    tt = _trang_thai(phien, list(nhan))
    assert tt[id_['buoc_2_that']][0] == 'xong' and tt[id_['qua_han_nhan_lai']][:2] == ('loi', 2)
    assert tt[id_['dang_lam_con_han']][0] == 'dang_lam' and tt[id_['hen_gio']][0] == 'cho'


def _python_gia(tmp_path, than):
    """Thư mục chạy có trung_tam/lam_viec.py giả (thân việc mà bản Rust giao Python): `than` chạy với `i` = id việc; ghi(chữ) thêm một
    dòng vào tệp RIÊNG của việc đó (<GHI_RA>/<id>.txt) — hai tiến trình nối chung một tệp thì trên Windows không nguyên tử (mất dòng)."""
    gia, ghi = tmp_path / 'gia', tmp_path / 'ghi'
    (gia / 'trung_tam').mkdir(parents=True)
    ghi.mkdir()
    (gia / 'trung_tam' / '__init__.py').write_text('', encoding='utf-8')
    (gia / 'trung_tam' / 'lam_viec.py').write_text(
        'import os, signal, sys, time\n'
        "i = sys.argv[sys.argv.index('--viec') + 1]\n"
        'def ghi(chu):\n'
        "    with open(os.path.join(os.environ['GHI_RA'], i + '.txt'), 'a') as f: f.write(chu + '\\n')\n" + than, encoding='utf-8')
    return gia, ghi


def _da_ghi(ghi, id_):
    f = ghi / f'{id_}.txt'
    return f.read_text(encoding='utf-8').split('\n') if f.is_file() else []


def test_rust_hai_lan_dung_em_tra_viec_ve_hang(rust, phien, engine_thu, url_thu, tmp_path):
    """KT-4 (b)(c) bản Rust: hai làn cùng lúc — việc làn ngắn (Bước 2, thân còn giao Python) xếp SAU một Bước 5 đang chạy vẫn được làm trong lúc Bước 5 chạy; dừng
    dịch vụ giữa Bước 5 (tiến trình Python của việc chết theo tín hiệu) → bản Rust trả việc về hàng `cho` ngay (không chờ hết thuê
    30 phút), thoát mã 0. Thân việc ở đây là bản Python giả (trung_tam/lam_viec.py giả trong thư mục chạy): ghi lúc bắt đầu / xong."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    db = M.Locality(ma='tinh_t/xa_r', ten_tinh='Tỉnh T', ten_xa='Xã R')
    phien.add(db)
    phien.flush()
    dai = M.Job(dia_ban_id=db.id, loai='bao_cao', tham_so={})
    phien.add(dai)
    phien.flush()
    ngan = M.Job(dia_ban_id=db.id, loai='buoc_2', tham_so={})
    phien.add(ngan)
    phien.commit()
    gia, ghi = _python_gia(tmp_path, f"ghi('bat_dau')\ntime.sleep(120 if i == '{dai.id}' else 0)\nghi('xong')\n")
    (kho := tmp_path / 'kho_tep').mkdir()
    p = _mo([rust, 'lam-viec', '--nghi', '0.2'], url_thu, kho, cwd=gia, them={'GHI_RA': str(ghi)})
    try:
        assert _cho(lambda: 'bat_dau' in _da_ghi(ghi, dai.id) and 'xong' in _da_ghi(ghi, ngan.id), 60), \
            (_da_ghi(ghi, dai.id), _da_ghi(ghi, ngan.id))
        assert _trang_thai(phien, [dai.id])[dai.id][:2] == ('dang_lam', 1)
    finally:
        _dung_nhom(p)
        _, loi = p.communicate(timeout=90)
    assert p.returncode == 0, loi.decode('utf-8', 'replace')[-3000:]
    assert 'xong' not in _da_ghi(ghi, dai.id)
    assert _trang_thai(phien, [dai.id])[dai.id] == ('cho', 1, V.STOP_MESSAGE)
    assert 'đã trả về hàng đợi' in loi.decode('utf-8', 'replace')


def _viec_dai(phien, url_thu, engine_thu, **kw):
    """CSDL thử trống + một việc Bước 5 đang chờ (+ một việc `kw` xếp sau nếu có) → việc Bước 5."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    db = M.Locality(ma='tinh_t/xa_r', ten_tinh='Tỉnh T', ten_xa='Xã R')
    phien.add(db)
    phien.flush()
    dai = M.Job(dia_ban_id=db.id, loai='bao_cao', tham_so={})
    phien.add(dai)
    phien.flush()
    if kw:
        phien.add(M.Job(dia_ban_id=db.id, **kw))
    phien.commit()
    return dai


def test_rust_con_chet_vi_tin_hieu_truoc_co_dung_van_tra_viec(rust, phien, engine_thu, url_thu, tmp_path):
    """Tiến trình Python của việc chết vì tín hiệu TRƯỚC khi vòng bản Rust thấy tín hiệu dừng (tín hiệu tới con trước): vòng chờ cờ dừng
    một lúc rồi vẫn trả việc về hàng — không để việc treo tới hết thuê 30 phút. Con giả bỏ qua tín hiệu dừng, chờ tệp `thoat` rồi tự
    thoát như bị tín hiệu giết (Windows: mã STATUS_CONTROL_C_EXIT; Unix: SIGKILL); tín hiệu dừng gửi cho nhóm ngay sau đó."""
    dai = _viec_dai(phien, url_thu, engine_thu)
    gia, ghi = _python_gia(tmp_path, (
        "signal.signal(signal.SIGBREAK if sys.platform == 'win32' else signal.SIGTERM, signal.SIG_IGN)\n"
        "ghi('bat_dau')\n"
        "while not os.path.exists(os.path.join(os.environ['GHI_RA'], 'thoat')): time.sleep(0.05)\n"
        "ghi('thoat')\n"
        "os._exit(-1073741510) if sys.platform == 'win32' else os.kill(os.getpid(), signal.SIGKILL)\n"))
    (kho := tmp_path / 'kho_tep').mkdir()
    p = _mo([rust, 'lam-viec', '--nghi', '0.2'], url_thu, kho, cwd=gia, them={'GHI_RA': str(ghi)})
    try:
        assert _cho(lambda: 'bat_dau' in _da_ghi(ghi, dai.id), 60), _da_ghi(ghi, dai.id)
        (ghi / 'thoat').write_text('', encoding='utf-8')
        assert _cho(lambda: 'thoat' in _da_ghi(ghi, dai.id), 30)
        time.sleep(0.5)                                         # con đã chết, cờ dừng chưa bật
        assert p.poll() is None and _trang_thai(phien, [dai.id])[dai.id][:2] == ('dang_lam', 1)
    finally:
        _dung_nhom(p)
        _, loi = p.communicate(timeout=90)
    assert p.returncode == 0, loi.decode('utf-8', 'replace')[-3000:]
    assert _trang_thai(phien, [dai.id])[dai.id] == ('cho', 1, V.STOP_MESSAGE), loi.decode('utf-8', 'replace')[-3000:]


def test_rust_lan_ngan_hong_khong_dung_lan_dai(rust, phien, engine_thu, url_thu, tmp_path):
    """Làn ngắn hỏng (lỗi CSDL lúc nhận việc — ở đây việc ghi sổ nền có so_lan_nhan ở trần int4: nhận là tràn số) thì mở lại sau vài
    giây; làn dài đang chạy Bước 5 (giả) chạy tiếp tới xong, vòng không thoát — như LanNgan của bản Python. Dừng → mã 0."""
    dai = _viec_dai(phien, url_thu, engine_thu, loai='cap_nhat_so', tham_so={}, so_lan_nhan=2 ** 31 - 1)
    gia, ghi = _python_gia(tmp_path, "ghi('bat_dau')\ntime.sleep(8)\nghi('xong')\n")
    (kho := tmp_path / 'kho_tep').mkdir()
    p = _mo([rust, 'lam-viec', '--nghi', '0.2'], url_thu, kho, cwd=gia, them={'GHI_RA': str(ghi)})
    try:
        assert _cho(lambda: 'xong' in _da_ghi(ghi, dai.id), 60), _da_ghi(ghi, dai.id)
        time.sleep(1)
        assert p.poll() is None and _trang_thai(phien, [dai.id])[dai.id][:2] == ('dang_lam', 1)
    finally:
        _dung_nhom(p)
        _, loi = p.communicate(timeout=90)
    loi = loi.decode('utf-8', 'replace')
    assert p.returncode == 0, loi[-3000:]
    assert 'làn việc ngắn hỏng' in loi and 'mở lại' in loi, loi[-3000:]


def test_lam_viec_rust_nhuong(rust, tmp_path):
    """Dạng bản Rust không nhận chắc: thoát 75 trước khi nối CSDL (vỏ chạy bản Python, in đúng câu của nó)."""
    url = 'postgresql+psycopg://khong:co@127.0.0.1:1/khong_thu'
    for args, kho in ((['--nghi', '1e1'], tmp_path), (['-h'], tmp_path), (['--viec', '1', '--lan', '1'], tmp_path), ([], None)):
        r = _chay(rust, args, url, kho)
        assert (r.returncode, r.stdout) == (75, b''), args


def test_python_viec_khong_con_giu_thi_khong_lam(phien, engine_thu, url_thu, tmp_path):
    """`--viec/--lan` của bản Python: lần nhận không khớp (việc đã sang lần khác, đã xong, máy thợ giữ) → không làm, mã 0."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    nhan, db_id = _dung(phien, tmp_path / 'kho_tep', tmp_path)
    truoc = _anh(phien, nhan, db_id, tmp_path / 'kho_tep')
    theo_nhan = {v: k for k, v in nhan.items()}
    for id_, lan in ((theo_nhan['dang_lam_con_han'], 2), (theo_nhan['buoc_2_that'], 0), (theo_nhan['loai_khac'], 0), (10 ** 9, 1)):
        r = _chay('py', ['--viec', str(id_), '--lan', str(lan)], url_thu, tmp_path / 'kho_tep')
        assert r.returncode == 0 and 'không còn giữ' in r.stderr.decode('utf-8'), r.stderr
    assert _anh(phien, nhan, db_id, tmp_path / 'kho_tep') == truoc


@pytest.mark.parametrize('bat, co_rust, ma_rust, mong, ma', [
    ('', True, 0, 'py:-m trung_tam.lam_viec', 0),
    ('1', False, 0, 'py:-m trung_tam.lam_viec', 0),
    ('1', True, 0, 'rs:lam-viec|PY', 0),
    ('1', True, 1, 'rs:lam-viec|PY', 1),
    ('1', True, 75, 'rs:lam-viec|PY|py:-m trung_tam.lam_viec', 0),
    ('1', True, 'cu', 'rs:lam-viec --help||py:-m trung_tam.lam_viec', 0)])      # bản Rust cũ chưa có lam-viec (thoát 1 mọi tham số)
def test_vo_banin_lam_viec(tmp_path, bat, co_rust, ma_rust, mong, ma):
    """Vỏ trung_tam/trien_khai/banin-lam-viec (ExecStart của banin-tho.service): BANIN_VIEC_RUST=1 và có nhị phân → vòng bản Rust (biết
    Python của máy qua BANIN_VIEC_PYTHON), giữ mã thoát; 75 → bản Python; mặc định bản Python."""
    ung_vien = [p for p in [shutil.which('bash')] if p and 'system32' not in p.lower()]
    if sys.platform == 'win32' and shutil.which('git'):
        ung_vien += [str(g / d / 'bash.exe') for g in Path(shutil.which('git')).resolve().parents for d in ('bin', 'usr/bin')]
    bash = next((b for b in ung_vien if os.path.isfile(b)), None)
    if not bash:
        pytest.skip('không có bash')
    vo = (GOC / 'trung_tam' / 'trien_khai' / 'banin-lam-viec').read_text(encoding='utf-8')
    ghi_ra, rs, py = tmp_path / 'ra.txt', tmp_path / 'rs.sh', tmp_path / 'py.sh'
    # vỏ hỏi `lam-viec --help` trước: bản biết lệnh trả 75 (không ghi gì ở đây), bản cũ ('cu') thoát 1 với mọi tham số
    hoi = '' if ma_rust == 'cu' else 'case "$*" in *--help) exit 75;; esac\n'
    rs.write_text(f'#!/bin/sh\n{hoi}printf "rs:%s|%s|" "$*" "$BANIN_VIEC_PYTHON" >> "{ghi_ra.as_posix()}"\n'
                  f'exit {1 if ma_rust == "cu" else ma_rust}\n', encoding='utf-8', newline='\n')
    py.write_text(f'#!/bin/sh\nprintf "py:%s|" "$*" >> "{ghi_ra.as_posix()}"\n', encoding='utf-8', newline='\n')
    os.chmod(py, 0o755)
    if co_rust:
        os.chmod(rs, 0o755)
    for cu, moi in (('/opt/banin/rust/hien_tai/banin-may-chu', rs.as_posix() if co_rust else (tmp_path / 'khong-co').as_posix()),
                    ('PY=/opt/banin/venv/bin/python', f'PY={py.as_posix()}')):
        assert cu in vo, cu
        vo = vo.replace(cu, moi)
    tep = tmp_path / 'vo.sh'
    tep.write_text(vo, encoding='utf-8', newline='\n')
    r = subprocess.run([bash, str(tep)], capture_output=True, text=True, env={**os.environ, 'BANIN_VIEC_RUST': bat})
    assert r.returncode == ma, r.stderr
    assert ghi_ra.read_text(encoding='utf-8').rstrip('|') == mong.replace('PY', py.as_posix())


def test_quy_tac_thue_mot_noi_rust():
    """KT-3: câu nhận / gia hạn / trả về hàng / quét quá hạn của hàng việc phía Rust chỉ có ở rust/crates/may_chu/src/viec_chung.rs —
    tuyến ghi của cửa (tuyen_ghi/viec.rs) và máy làm việc của máy chủ (viec_nen/lam_viec.rs) cùng gọi nó. Đổi quy tắc thuê: sửa
    trung_tam/viec.py (chuẩn) + mô-đun đó; không chép lại câu ở nơi khác."""
    src = GOC / 'rust' / 'crates' / 'may_chu' / 'src'
    mau = ('so_lan_nhan = so_lan_nhan + 1', "trang_thai = 'cho', thiet_bi_nhan_id = NULL", 'han_thue = now() + make_interval',
           "tham_so ->> 'may_tho'", 'so_lan_nhan >= ')
    for p in sorted((GOC / 'rust' / 'crates').rglob('*.rs')):
        ma = '\n'.join(d.split('//')[0] for d in p.read_text(encoding='utf-8').splitlines())
        thay = [m for m in mau if m in ma]
        assert thay == (list(mau) if p == src / 'viec_chung.rs' else []), p.relative_to(GOC).as_posix()
    for p, goi in (('tuyen_ghi/viec.rs', ('nhan', 'lui_han', 've_hang')),
                   ('viec_nen/lam_viec.rs', ('nhan', 'tra_lai', 'tra_qua_han', 'bao_loi_thu_lai', 'xong_va_xoa', 'xong_ket_qua',
                                          'bao_loi_ket_thuc', 'tao'))):
        ma = (src / p).read_text(encoding='utf-8')
        assert all(f'viec_chung::{h}(' in ma for h in goi), p


def test_sheet_bcn_co_drive_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    """sheet_bcn khi máy chủ nối Drive (máy chủ Google giả, dữ liệu giả): đưa file Báo cáo ngày lên Google Sheet rồi xóa việc; file
    đổi đúng lúc đang đưa bản cũ (Drive giả đổi sha256 trong cây tệp ngay lần tạo tệp đầu tiên) → tự xếp lượt mới, lượt mới đưa bản
    mới. Bản Python và bản Rust phải trùng: bảng viec, sự kiện viec, sheet_nho, trạng thái + yêu cầu Drive, kho tệp."""
    import hashlib
    import re

    from . import google_gia as GG
    duong = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx'
    sha = {ten: hashlib.sha256(ten.encode()).hexdigest() for ten in ('ban cu', 'ban moi')}
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
        phien.add(db)
        phien.flush()
        for s in sha.values():
            f = kho / s[:2] / s[2:4] / s
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b'noi dung ' + s[:8].encode())
        TDB.write(phien, db.id, [(duong, sha['ban cu'], 17)])
        phien.add(M.Job(dia_ban_id=db.id, loai='sheet_bcn', tham_so={}, khoa_trung=f'sheet_bcn:{db.id}'))
        phien.commit()
        dr = GG.Drive()
        sv = GG.may_chu(dr)
        da_doi, them_that = [], dr.them

        def them(ten, *a, **k):
            if not da_doi:                      # người dùng lưu bản mới đúng lúc máy làm việc đang đưa bản cũ lên
                da_doi.append(ten)
                with engine_thu.begin() as kn:
                    tep_id = kn.execute(text('INSERT INTO tep (sha256, co) VALUES (:s, 17) RETURNING id'),
                                        {'s': sha['ban moi']}).scalar()
                    kn.execute(text('UPDATE tep_dia_ban SET tep_id = :t WHERE dia_ban_id = :d AND duong = :u'),
                               {'t': tep_id, 'd': db.id, 'u': duong})
            return them_that(ten, *a, **k)
        dr.them = them
        dia = f'http://127.0.0.1:{sv.server_address[1]}'
        env = _env(url_thu, kho)
        env.update(TRUNG_TAM_KHO_DRIVE_TOKEN=str(GG.token(tmp_path / 'token.json')), GOOGLE_GIA=dia,
                   BANIN_GOOGLE_GOC_THU=dia,
                   PYTHONPATH=os.pathsep.join([str(Path(__file__).parent / 'google_gia_site'),
                                               *filter(None, [os.environ.get('PYTHONPATH')])]))
        goi = ([sys.executable, '-X', 'utf8', '-m', 'trung_tam.lam_viec', '--mot-lan'] if lenh == 'py'
               else [rust, 'lam-viec', '--mot-lan'])
        try:
            r = subprocess.run(goi, cwd=GOC, env=env, capture_output=True, timeout=300)
        finally:
            sv.shutdown()
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        phien.rollback()
        q = lambda sql: [list(x) for x in phien.execute(text(sql))]      # noqa: E731

        def chuan_db(s):
            # id địa bàn của lượt này (don_bang giữ bộ đếm nên hai lượt lệch 1) chỉ ở hai dạng thật: thuộc tính Drive
            # {"banin_bang_theo_doi": "<id>", "banin_bao_cao_ngay": "<id>"} trong ảnh Drive + thân yêu cầu tạo thư mục/Sheet,
            # và truy vấn tìm theo thuộc tính key='banin_…' and value='<id>' trong yeu_cau — thay đúng id đó, còn lại nguyên văn
            s = re.sub(rf'"(banin_(?:bang_theo_doi|bao_cao_ngay))": "{db.id}"', r'"\1": "db"', s or '')
            return re.sub(rf"(key='banin_(?:bang_theo_doi|bao_cao_ngay)' and value='){db.id}'", r"\1db'", s)
        kq.append({
            'viec': q('SELECT loai, trang_thai, khoa_trung, tham_so FROM viec ORDER BY id'),
            'su_kien': [(loai, json.loads(dl)['loai'], json.loads(dl)['trang_thai'],
                         re.sub(r'sheet_bcn:\d+', 'sheet_bcn:db', json.loads(dl)['khoa_trung'] or ''))   # id địa bàn hai lượt khác nhau (don_bang giữ bộ đếm)
                        for loai, dl in q("SELECT loai, du_lieu::text FROM su_kien WHERE doi_tuong = 'viec' ORDER BY id")],
            'sheet_nho': [(khoa, dau) for khoa, dau in q('SELECT khoa, dau FROM sheet_nho ORDER BY khoa')],
            'drive': [(a, b, chuan_db(c), *rest) for a, b, c, *rest in dr.anh()],
            'yeu_cau': sorted(chuan_db(s) for s in dr.yeu_cau()),
            'kho': sorted(p.relative_to(kho).as_posix() for p in kho.rglob('*') if p.is_file()),
        })
    py, rs = kq
    assert py['viec'] == [] and py['sheet_nho'] == [('banin_bao_cao_ngay', sha['ban moi']), ('thu_muc_bang', None)]
    assert py['su_kien'] == [('sua', 'sheet_bcn', 'dang_lam', py['su_kien'][0][3]),
                             ('sua', 'sheet_bcn', 'xong', py['su_kien'][0][3]),
                             ('them', 'sheet_bcn', 'cho', py['su_kien'][0][3]),
                             ('sua', 'sheet_bcn', 'dang_lam', py['su_kien'][0][3]),
                             ('sua', 'sheet_bcn', 'xong', py['su_kien'][0][3])]
    assert any(sha['ban moi'] in tt for _, _, tt, *_ in py['drive'])
    for k in py:
        assert rs[k] == py[k], k


def test_bao_cao_that_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    """Thân `bao_cao` bản Rust (lát 5 gỡ Python): một việc Bước 5 thật (script 5_export_ocr_report.py chạy
    trên vùng tạm cả hai bản dựng) — bảng bao_cao (kiem, tên dạng, đường dẫn dạng), việc xong kèm ket_qua,
    nhật ký, sự kiện và kho tệp (số tệp) của bản Python và bản Rust phải trùng sau khi bỏ id/giờ/tên theo phút."""
    from datetime import date

    from sqlalchemy import select

    import config as _cfg
    from trung_tam import ra_soat as RS
    if _cfg.find_libreoffice() is None:
        pytest.skip('máy không có LibreOffice (Bước 5 tính lại công thức cần soffice)')

    def dung():
        db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234',
                      cau_hinh={'ma_xa': '01234', 'quy_doi_to': {'cu': {'12': '5'}}})
        nd = M.User(email='xep@gmail.com', vai='admin')
        phien.add_all([db, nd])
        phien.flush()
        phien.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn A', thu_tu=0, to_ban_do=['5', '6']))
        _, review = RS.error()

        def dong(_id, ma, **kw):
            r = {c: '' for c, _ in review.DATA_COLUMNS}
            r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '',
                      '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
            r.update(kw)
            return r

        RS.import_table(phien, db, 'ocr_thon_a', 'ra_soat.xlsx', [
            dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901',
                 J=date(1974, 11, 2), AA=86.3, _trang_thai='Đã kiểm', _ghi_chu_kiem='đã xem ảnh'),
            dong('HS2#1', 'HS2', C='XX 1', T='012', U='5')])
        po = phien.execute(select(M.OcrSession)).scalar_one()
        po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'files': []}, {'ho_so': 2, 'pdf_hop_le': 4}
        phien.add_all([M.Dossier(phien_ocr_id=po.id, ma='HS1',
                              ket_qua={'ma_ho_so': 'HS1', 'rows': [{'_id': 'HS1#1', 'C': 'AB 400400'}]}),
                       M.Dossier(phien_ocr_id=po.id, ma='HS2', ket_qua={'ma_ho_so': 'HS2', 'rows': []})])
        v = M.Job(dia_ban_id=db.id, phien_ocr_id=po.id, loai='bao_cao',
                   tham_so={'bang': 'ra_soat.xlsx', 'tach_chua_dat': True, 'pham_vi': 'tat-ca'},
                   khoa_trung=f'bao_cao:{po.id}', nguoi_tao_id=nd.id)
        phien.add(v)
        phien.commit()
        return v.id

    def anh(kho):
        phien.rollback()
        q = lambda sql: [list(r) for r in phien.execute(text(sql))]      # noqa: E731
        bc = q("SELECT ten, duong_dan, cac_phien, tham_so, kiem FROM bao_cao")
        assert len(bc) == 1, (bc, q("SELECT trang_thai, loi, ket_qua FROM viec WHERE loai = 'bao_cao'"))
        ten, duong, cac_phien, tham_so, kiem = bc[0]
        kiem = {k: v for k, v in kiem.items() if k not in ('bao_cao',)}
        viec = q("SELECT trang_thai, thong_bao, ket_qua FROM viec WHERE loai = 'bao_cao'")
        assert len(viec) == 1 and viec[0][0] == 'xong', viec
        ket_qua = {k: v for k, v in viec[0][2].items() if k not in ('bao_cao_id', 'ten', 'nhat_ky')}
        return {
            'ten_dang': ten.rsplit('_', 2)[0], 'duong_dang': duong.rsplit('_', 2)[0],
            'cac_phien': cac_phien, 'tham_so': tham_so, 'kiem': kiem,
            'thong_bao': viec[0][1], 'ket_qua': ket_qua,
            'nhat_ky': [(r[0], r[1], {k: v for k, v in (r[2] or {}).items() if k != 'ten'})
                        for r in q("SELECT hanh_dong, doi_tuong, sau FROM nhat_ky WHERE doi_tuong = 'bao_cao' ORDER BY id")],
            'su_kien_bc': [(r[0], {k: v for k, v in r[1].items() if k not in ('id', 'ten', 'duong_dan', 'tao_luc')})
                           for r in q("SELECT loai, du_lieu FROM su_kien WHERE doi_tuong = 'bao_cao' ORDER BY id")],
            'kho_so_tep': len([p for p in kho.rglob('*') if p.is_file()]),
        }



    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        kho.mkdir(parents=True)
        dung()
        r = _chay(lenh, ['--mot-lan'], url_thu, kho)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        kq.append(anh(kho))
    py, rs = kq
    assert py['kiem'].get('dong') == 1 and py['ket_qua'].get('so_theo_doi') is None, py
    for k in py:
        assert rs[k] == py[k], (k, rs[k], py[k])


def test_do_gt_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    """do_gt thân bản Rust (lát 5 gỡ Python) so bản Python trên cùng hàng đợi: thẻ nghiêng / thẻ lộn ngược (dò góc, xoay,
    bản làm rõ cache, nhật ký tu_do_gt, sự kiện tn_ho_so), trang đã chỉnh góc tay, tệp không còn trong kho, tham_so lạ,
    hồ sơ đã chuyển (bỏ kết quả nhưng bản làm rõ vẫn ghi). Góc hai bên so lệch ≤ 0,5 % cạnh như việc so anh_so (bộ giải
    nén JPEG thuần Rust khác libjpeg-turbo vài phần trăm điểm ảnh); khóa cache làm rõ suy từ góc nên chuẩn hóa tên tệp
    khi so kho. Còn lại phải trùng từng dòng."""
    import hashlib
    import re
    from datetime import date

    from .test_tho_anh_rust import _the_gia
    # QR rõ cho thẻ lộn ngược: dò chiều chắc trên mọi bản OpenCV hosted
    anh_the = {'nghieng': _the_gia(7), 'lon_nguoc': _the_gia(0, quay=180, qr='sach')}
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        kho.mkdir(parents=True)
        db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
        phien.add(db)
        phien.flush()

        def trang(ma, jpeg, trang_thai='dang_chup', goc=None, ghi_tep=True):
            h = M.IntakeDossier(dia_ban_id=db.id, ngay=date(2026, 12, 1), thon='Alpha', ma=ma, trang_thai=trang_thai)
            phien.add(h)
            phien.flush()
            sha = hashlib.sha256(jpeg).hexdigest()
            if ghi_tep:
                f = kho / sha[:2] / sha[2:4] / sha
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(jpeg)
            tep = phien.query(M.FileRecord).filter_by(sha256=sha).one_or_none() or M.FileRecord(sha256=sha, co=len(jpeg))
            phien.add(tep)
            phien.flush()
            t = M.IntakePage(ho_so_id=h.id, loai='GT', stt=1, tep_id=tep.id, rong=1600, cao=1200, goc=goc)
            phien.add(t)
            phien.flush()
            phien.add(M.Job(dia_ban_id=db.id, loai='do_gt', tham_so={'ho_so_id': h.id, 'trang_id': t.id},
                             khoa_trung=f'do_gt:{t.id}'))
            phien.flush()
            return h, t

        trang('NGHIENG', anh_the['nghieng'])
        trang('LON', anh_the['lon_nguoc'])
        trang('DA_CHINH', anh_the['nghieng'], goc=[[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]])
        trang('THIEU_TEP', b'anh khong co trong kho', ghi_tep=False)
        trang('CONVERTED', anh_the['nghieng'], trang_thai='da_chuyen')
        phien.add(M.Job(dia_ban_id=db.id, loai='do_gt', tham_so={'ho_so_id': 'x', 'trang_id': 1}))
        phien.commit()
        r = _chay(lenh, ['--mot-lan'], url_thu, kho)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        phien.rollback()
        q = lambda sql: [list(x) for x in phien.execute(text(sql))]      # noqa: E731
        kq.append({
            'trang': q("SELECT h.ma, t.xoay, t.goc FROM tn_trang t JOIN tn_ho_so h ON h.id = t.ho_so_id ORDER BY h.ma"),
            'ho_so': q('SELECT ma, trang_thai, phien_ban FROM tn_ho_so ORDER BY ma'),
            'nhat_ky': [(hanh_dong, sau) for hanh_dong, sau in
                        q("SELECT hanh_dong, sau FROM nhat_ky WHERE hanh_dong = 'tu_do_gt' ORDER BY id")],
            'su_kien': q("SELECT loai, du_lieu FROM su_kien WHERE doi_tuong = 'tn_ho_so' ORDER BY id"),
            'viec': q('SELECT loai, trang_thai, tham_so FROM viec ORDER BY id'),
            'kho': sorted(re.sub(r'_[0-9a-f]{12}\.jpg$', '_KHOA.jpg', p.relative_to(kho).as_posix())
                          for p in kho.rglob('*') if p.is_file()),
        })
    py, rs = kq
    assert py['viec'] == [] and len(py['nhat_ky']) == 2, py
    trang = {ma: (xoay, goc) for ma, xoay, goc in py['trang']}
    assert trang['NGHIENG'][0] == 0 and trang['NGHIENG'][1] is not None
    assert trang['LON'][0] == 180 and trang['LON'][1] is not None
    assert trang['DA_CHINH'][1] == [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]
    assert trang['THIEU_TEP'] == (0, None) and trang['CONVERTED'] == (0, None)
    assert sum(1 for f in py['kho'] if f.startswith('.lam_ro_gt/')) == 2, py['kho']   # nghiêng (+ đã chuyển cùng ảnh/góc), lộn ngược

    def gan(a, b):
        if isinstance(a, float) or isinstance(b, float):
            return abs(a - b) <= 0.005
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            return len(a) == len(b) and all(gan(x, y) for x, y in zip(a, b))
        if isinstance(a, dict) and isinstance(b, dict):
            return a.keys() == b.keys() and all(gan(a[k], b[k]) for k in a if k != 'trang')   # id trang hai lượt khác nhau
        return a == b
    for k in py:
        assert gan(py[k], rs[k]), (k, py[k], rs[k])

def test_doc_bia_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    """doc_bia thân Rust (banin-ocr --bia tiến trình con, ở đây OCR giả trả kết quả cố định theo nội dung ảnh) so bản Python
    (read_code giả cùng kết quả): đặt mã từ bìa, mã người đặt không bị đè, hồ sơ không bìa, tham_so lạ, biến thể lỗi, bìa đổi
    trong lúc đọc → bỏ kết quả + xếp lượt mới rồi lượt mới ghi. So tn_ho_so, viec, nhật ký, sự kiện, số dòng lịch sử."""
    import hashlib
    from datetime import date

    kq_aa = {'ma': 'AA 00305474', 'can_kiem': False, 'ung_vien': ['AA 00305474'], 'ly_do': ''}
    kq_loi = {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi'}
    dem = tmp_path / 'dem_doi_bia.txt'
    gia = tmp_path / 'banin_ocr_gia.py'
    gia.write_text(
        'import json, sys\n'
        'from pathlib import Path\n'
        f'dem = Path({str(dem)!r})\n'
        'du = Path(sys.argv[-1]).read_bytes()\n'
        "if b'DOI_BIA' in du and not dem.exists():\n"
        "    dem.write_text('1')\n"
        '    from sqlalchemy import create_engine, text\n'
        f'    e = create_engine({url_thu!r})\n'
        '    with e.begin() as c:\n'
        '        c.execute(text("UPDATE tn_ho_so SET bia_rev = bia_rev + 1 WHERE thon = \'F\'"))\n'
        f"kq = {kq_loi!r} if b'LOI' in du else {kq_aa!r}\n"
        "print(json.dumps({'tep': sys.argv[-1], **kq}))\n", encoding='utf-8')
    if os.name == 'nt':
        vo = tmp_path / 'banin-ocr-gia.bat'
        vo.write_text(f'@"{sys.executable}" "{gia}" %*\n', encoding='utf-8')
    else:
        vo = tmp_path / 'banin-ocr-gia'
        vo.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{gia}" "$@"\n', encoding='utf-8')
        vo.chmod(0o755)

    def dung(kho):
        db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
        phien.add(db)
        phien.flush()
        ho_so = {}
        for thon, kw in (('A', {}), ('B', {'ma': 'XX 111111', 'khoa_ma': 'XX 111111', 'ma_nguon': 'tay'}),
                         ('C', {'trang_thai': 'cho_chuyen'}),
                         ('E', {'ma_goi_y': 'ZZ 999999', 'ma_ung_vien': ['ZZ 999999']}),
                         ('F', {'bia_rev': 3})):
            h = M.IntakeDossier(dia_ban_id=db.id, ngay=date(2026, 12, 24), thon=thon, **kw)
            phien.add(h)
            phien.flush()
            ho_so[thon] = h
        for thon, noi in (('A', b'BIA A'), ('B', b'BIA B'), ('E', b'LOI'), ('F', b'DOI_BIA')):
            sha = hashlib.sha256(noi).hexdigest()
            tep = M.FileRecord(sha256=sha, co=len(noi))
            phien.add(tep)
            phien.flush()
            phien.add(M.IntakePage(ho_so_id=ho_so[thon].id, loai='GCN', stt=1, tep_id=tep.id, rong=100, cao=140))
            f = kho / sha[:2] / sha[2:4] / sha
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(noi)
        for thon in ('A', 'B', 'C', 'E', 'F'):
            phien.add(M.Job(dia_ban_id=db.id, loai='doc_bia', tham_so={'ho_so_id': ho_so[thon].id},
                             khoa_trung=f"doc_bia:{ho_so[thon].id}"))
            phien.flush()
        phien.add(M.Job(dia_ban_id=db.id, loai='doc_bia', tham_so={'ho_so_id': 'chu'}))
        phien.commit()

    def anh():
        phien.rollback()
        q = lambda sql: [list(x) for x in phien.execute(text(sql))]      # noqa: E731
        return {
            'ho_so': q('SELECT thon, ma, khoa_ma, ma_nguon, can_kiem, ly_do_kiem, trang_thai, ma_goi_y, ma_ung_vien,'
                       ' bia_rev, phien_ban FROM tn_ho_so ORDER BY thon'),
            'viec': [(a, b, re.sub(r':\d+$', ':id', c or ''), {k: 'id' if k.endswith('_id') and isinstance(v, int) else v for k, v in (d or {}).items()}) for a, b, c, d in q('SELECT loai, trang_thai, khoa_trung, tham_so FROM viec ORDER BY id')],
            'nhat_ky': q('SELECT hanh_dong, doi_tuong, sau, nguon FROM nhat_ky ORDER BY id'),
            'su_kien': [(loai, dt, {k: re.sub(r':\d+$', ':id', json.loads(dl).get(k) or '') if k == 'khoa_trung' else json.loads(dl).get(k) for k in
                                   ('loai', 'trang_thai', 'khoa_trung', 'ngay', 'phien_ban') if k in json.loads(dl)})
                        for loai, dt, dl in q('SELECT loai, doi_tuong, du_lieu::text FROM su_kien ORDER BY id')],
            'lich_su': q('SELECT count(*) FROM tn_lich_su'),
        }

    ma_py = (
        'import sys\n'
        'from trung_tam import tiep_nhan as TN\n'
        'dem = []\n'
        'def doc_ma(jpeg):\n'
        "    if b'DOI_BIA' in jpeg and not dem:\n"
        '        dem.append(1)\n'
        '        from sqlalchemy import create_engine, text\n'
        f'        e = create_engine({url_thu!r})\n'
        '        with e.begin() as c:\n'
        '            c.execute(text("UPDATE tn_ho_so SET bia_rev = bia_rev + 1 WHERE thon = \'F\'"))\n'
        f"    return {kq_loi!r} if b'LOI' in jpeg else {kq_aa!r}\n"
        "TN.mod('goi_y_ma').read_code = doc_ma\n"
        'from trung_tam import lam_viec\n'
        "sys.exit(lam_viec.main(['--mot-lan']))\n")
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        dem.unlink(missing_ok=True)
        dung(kho)
        env = _env(url_thu, kho)
        if lenh == 'py':
            goi = [sys.executable, '-X', 'utf8', '-c', ma_py]
        else:
            env.update(BANIN_CUA_OCR=str(vo), BANIN_CUA_OCR_ORT=str(tmp_path / 'ort.so'),
                       BANIN_CUA_OCR_MO_HINH=str(tmp_path / 'mo_hinh'))
            goi = [rust, 'lam-viec', '--mot-lan']
        r = subprocess.run(goi, cwd=GOC, env=env, capture_output=True, timeout=300)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        kq.append(anh())
    py, rs = kq
    theo_thon = {h[0]: h for h in py['ho_so']}
    assert theo_thon['A'][1:6] == ['AA 00305474', 'aa 00305474', 'rapidocr', False, '']  # key_code casefold (config.dossier_code_key)
    assert theo_thon['B'][1:4] == ['XX 111111', 'XX 111111', 'tay'] and theo_thon['B'][7] == 'AA 00305474'
    assert theo_thon['C'][1] is None and theo_thon['C'][7] is None
    assert theo_thon['E'][4:8] == [True, 'bien_the_loi', 'dang_chup', None]
    assert theo_thon['F'][1] == 'AA 00305474' and theo_thon['F'][9] == 4 and theo_thon['F'][10] == 2   # phien_ban mặc định 1 + _sua khi ghi mã
    assert py['viec'] == []
    assert [n[0] for n in py['nhat_ky']] == ['goi_y_ma'] * 4
    for k in py:
        assert rs[k] == py[k], k
