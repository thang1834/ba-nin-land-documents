"""So bản Rust `banin-may-chu kho-drive dong-bo | muc-luc` (rust/crates/kho_drive) với `python -m trung_tam.kho_drive` trên cùng kịch bản:
cùng CSDL thử, cùng kho tệp trên đĩa (chép riêng cho mỗi bản), máy chủ Google giả (google_gia.py) dựng lại như nhau cho mỗi bản. So: mã
thoát, dòng in (trừ số giây), cây kho trên đĩa (tệp + dấu .drive/, id Drive đổi thành tên), trạng thái cuối của Drive, túi các yêu cầu
gửi Drive (thứ tự khác được — cả hai bản gửi 6 yêu cầu một lúc). Không gọi Google thật.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> (hay CARGO_TARGET_DIR/release) — `cargo build -p may_chu --release`."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import pytest

from . import google_gia as GG
from trung_tam import mo_hinh as M

pytestmark = pytest.mark.nhieu_ket_noi          # hai tiến trình ngoài đọc CSDL: dữ liệu phải commit thật

GOC = Path(__file__).resolve().parents[2]
TEN = 'banin-may-chu' + ('.exe' if os.name == 'nt' else '')
CHAY_PY = Path(__file__).with_name('chay_python_google.py')


def _nhi_phan():
    ung = [os.environ.get('BANIN_MAY_CHU_RUST')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        ung += [Path(goc) / 'release' / TEN] if goc else []
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture
def cua():
    p = _nhi_phan()
    if not p:
        pytest.skip('chưa có banin-may-chu (BANIN_MAY_CHU_RUST=<đường dẫn>, cargo build -p may_chu --release)')
    return p


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def ghi_tep(kho, noi, gio_truoc=0.0, id_drive=None):
    """Tệp kho `noi` (bytes) trên đĩa, giờ sửa lùi `gio_truoc` giờ; id_drive: có thì ghi dấu đã lên Drive."""
    sha = _sha(noi)
    p = kho / sha[:2] / sha[2:4] / sha
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(noi)
    if gio_truoc:
        t = time.time() - gio_truoc * 3600
        os.utime(p, (t, t))
    if id_drive:
        d = kho / '.drive' / sha[:2] / sha[2:4] / sha
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(id_drive, encoding='ascii')
    return sha


def he_thong(dr, kho=True, ten='Bá Nin — hệ thống (không sửa)'):
    goc = dr.thu_muc(ten, banin_sao_luu='1')
    dr.thu_muc('csdl', goc, banin_sao_luu='1')
    return goc, (dr.thu_muc('kho_tep', goc, banin_sao_luu='1') if kho else None)


def _cay_kho(kho, dr):
    out = []
    for p in sorted(kho.rglob('*')):
        if p.is_file():
            r = p.relative_to(kho).as_posix()
            out.append((r, dr.doi_id(p.read_text(encoding='ascii')) if r.startswith('.drive/') else len(p.read_bytes())))
    return out


def _chuan(s):
    """Bỏ số giây; print của Python trên Windows xuống dòng CRLF (Linux LF như bản Rust)."""
    return re.sub(r'"giay": [0-9.e+-]+', '"giay": 0', s.replace('\r\n', '\n'))


def chay(ban, cua, goc, dr_url, args, url, them=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_', 'TRUNG_TAM_'))}
    env.update(TRUNG_TAM_DB_URL=url, TRUNG_TAM_KHO_TEP=str(goc / 'kho'), TRUNG_TAM_KHO_DRIVE_TOKEN=str(goc / 'token.json'),
               PYTHONIOENCODING='utf-8', **(them or {}))
    if ban == 'py':
        lenh = [sys.executable, '-X', 'utf8', str(CHAY_PY), 'trung_tam.kho_drive', *args]
        env['GOOGLE_GIA'] = dr_url
    else:
        lenh = [cua, 'kho-drive', *args]
        env['BANIN_GOOGLE_GOC_THU'] = dr_url
    r = subprocess.run(lenh, cwd=GOC, env=env, capture_output=True, timeout=180)
    return r.returncode, r.stdout.decode('utf-8'), r.stderr.decode('utf-8', 'replace')


def hai_ban(cua, tmp_path, url, dung, args, them=None):
    """Dựng cùng thế giới cho từng bản (dung(goc, dr)), chạy, trả {'py': kq, 'rs': kq}."""
    kq = {}
    for ban in ('py', 'rs'):
        goc = tmp_path / ban
        (goc / 'kho').mkdir(parents=True)
        GG.token(goc / 'token.json')
        dr = GG.Drive()
        dung(goc, dr)
        sv = GG.may_chu(dr)
        try:
            ma, ra, loi = chay(ban, cua, goc, f'http://127.0.0.1:{sv.server_address[1]}', args, url, them)
        finally:
            sv.shutdown()
        assert ma == 0, (ban, ra, loi)
        kq[ban] = {'ra': _chuan(ra), 'kho': _cay_kho(goc / 'kho', dr), 'drive': dr.anh(), 'yeu_cau': dr.yeu_cau(), 'dr': dr}
    return kq


def so(kq):
    py, rs = kq['py'], kq['rs']
    for k in ('ra', 'kho', 'drive', 'yeu_cau'):
        assert py[k] == rs[k], k


# ------------------------------------------------------------------------------------------------------------------------------ dong-bo
NOI = {k: f'tệp {k}'.encode() for k in 'ABDEFG'}
NOI['C'] = bytes(range(256)) * (6 * 1024 * 4 + 7)          # > 5 MB: tải lên nối tiếp (2 khối 8 MB… → 1 khối) — kiểm Content-Range


def _seed_giu(phien, sha_giu):
    """Đơn đã lưu chưa chuyển trỏ vào sha_giu → tệp của việc còn dở (kho_drive.tep_can_giu)."""
    db = M.Locality(ma='tinh_t/xa_kd', ten_tinh='T', ten_xa='Xã Kho Drive')
    phien.add(db)
    phien.flush()
    t = M.FileRecord(sha256=sha_giu, co=1)
    phien.add(t)
    phien.flush()
    phien.add(M.RegistrationForm(dia_ban_id=db.id, ma_khach='k1', ma='X 1', khoa_ma='x 1', thon='Thôn A', ngay_luu=date(2026, 11, 18),
                        nguon='may_tinh', tep_don_id=t.id, trang_thai='da_luu'))
    phien.commit()


def _the_gioi_dong_bo(loi_tai=False, he_thong_kieu='mot'):
    def dung(goc, dr):
        kho = goc / 'kho'
        if he_thong_kieu == 'mot':
            _, tm = he_thong(dr)
            dr.them(_sha(NOI['A']), tm, NOI['A'], thuoc_tinh={'loai': 'kho_tep'})
            dr.them(_sha(NOI['B']), tm, b'khac', thuoc_tinh={'loai': 'kho_tep'}, sha='0' * 64)   # tên đúng mà nội dung khác: tải lại
        elif he_thong_kieu == 'hai':
            he_thong(dr)
            he_thong(dr, ten='Bá Nin — sao lưu máy chủ')
        elif he_thong_kieu == 'la':
            goc_ht, _ = he_thong(dr, kho=False)
            dr.thu_muc('kho cũ', goc_ht, banin_sao_luu='1')
        f_drive = dr.them('cu', 'my_drive', b'cu')
        for k, gio in (('A', 1), ('B', 1), ('C', 1), ('G', 48)):
            ghi_tep(kho, NOI[k], gio)
        for k, gio in (('D', 48), ('E', 48), ('F', 1)):
            ghi_tep(kho, NOI[k], gio, id_drive=f_drive)
        if loi_tai:
            dr.loi_tai_len[_sha(NOI['B'])] = (403, {'error': {'errors': [{'reason': 'insufficientFilePermissions'}]}})
            dr.loi_tai_len[_sha(NOI['G'])] = (404, {'error': {'errors': [{'reason': 'notFound'}], 'code': 404}})
    return dung


@pytest.mark.parametrize('args', [['dong-bo'], ['dong-bo', '--tran-gb', '0.000001'], ['dong-bo', '--tran-gb=0']])
def test_dong_bo_trung_python(cua, tmp_path, phien, url_thu, args):
    _seed_giu(phien, _sha(NOI['E']))
    kq = hai_ban(cua, tmp_path, url_thu, _the_gioi_dong_bo(), args)
    so(kq)
    ra = json.loads(kq['rs']['ra'])
    assert (ra['chua_len'], ra['co_san_tren_drive'], ra['tai_len'], ra['loi']) == (4, 1, 3, [])
    assert ra['can_giu'] == 1
    assert any('"range": "bytes 0-' in y for y in kq['rs']['yeu_cau'])       # tệp > 5 MB đi đường nối tiếp


def test_dong_bo_cho_may_quan_tri_keo_ban_sao(cua, tmp_path, phien, url_thu):
    """KT-7: có thư mục .ban_sao (máy quản trị đã kéo bản sao thứ hai) → tệp đã xong mà máy quản trị chưa nhận (D) không bị dọn; tệp đã
    nhận mà vẫn là việc còn dở (E) cũng giữ. Hai bản trùng nhau."""
    _seed_giu(phien, _sha(NOI['E']))
    goc_dung = _the_gioi_dong_bo()

    def dung(goc, dr):
        goc_dung(goc, dr)
        sha = _sha(NOI['E'])
        d = goc / 'kho' / '.ban_sao' / sha[:2] / sha[2:4] / sha
        d.parent.mkdir(parents=True)
        d.write_bytes(b'')
    kq = hai_ban(cua, tmp_path, url_thu, dung, ['dong-bo'])
    so(kq)
    ra = json.loads(kq['rs']['ra'])
    assert ra['xoa_da_xong'] == 0, ra
    sha_d = _sha(NOI['D'])
    assert any(r == f'{sha_d[:2]}/{sha_d[2:4]}/{sha_d}' for r, _ in kq['rs']['kho'])


def test_dong_bo_loi_tung_tep_va_thu_muc_he_thong(cua, tmp_path, phien, url_thu):
    _seed_giu(phien, _sha(NOI['E']))
    kq = hai_ban(cua, tmp_path, url_thu, _the_gioi_dong_bo(loi_tai=True), ['dong-bo'])
    so(kq)
    loi = json.loads(kq['rs']['ra'])['loi']
    assert sorted(x.split('…: ', 1)[1] for x in loi) == [
        'Drive HTTP 404 notFound: {"error": {"errors": [{"reason": "notFound"}], "code": 404}}',
        'Tài khoản đang đăng nhập không có quyền (insufficientFilePermissions)']
    for kieu in ('hai', 'la', 'khong'):
        kq = hai_ban(cua, tmp_path / kieu, url_thu, _the_gioi_dong_bo(he_thong_kieu=kieu), ['dong-bo'])
        so(kq)
        ra = json.loads(kq['rs']['ra'])
        if kieu == 'khong':
            assert ra['tai_len'] == 4 and ['Bá Nin — hệ thống (không sửa)', 'kho_tep'] == [
                x[0].rsplit('/', 1)[-1] for x in kq['rs']['drive'] if x[1] == GG.THU_MUC]
        else:
            assert list(ra) == ['loi'] and ra['loi'][0].startswith('SystemFolderError: ')


# ------------------------------------------------------------------------------------------------------------------------------ muc-luc
def _seed_muc_luc(phien):
    """Một xã đủ các nhóm của cây (hồ sơ GCN, đơn, quét, báo cáo, tệp địa bàn, phân loại hai TDP) → {tên: sha256}, id địa bàn."""
    db = M.Locality(ma='tinh_t/xa_ml', ten_tinh='T', ten_xa='Xã Mục Lục')
    phien.add(db)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn A', thu_tu=1))
    t = {}

    def tep(ten):
        if ten not in t:
            t[ten] = M.FileRecord(sha256=_sha(ten.encode()), co=1)
            phien.add(t[ten])
            phien.flush()
        return t[ten].id

    def phien_ocr(ma, **kw):
        po = M.OcrSession(dia_ban_id=db.id, ma=ma, **kw)
        phien.add(po)
        phien.flush()
        return po

    def ho_so(po, ma, **cac):
        hs = M.Dossier(phien_ocr_id=po.id, ma=ma)
        phien.add(hs)
        phien.flush()
        phien.add_all([M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - {loai}.pdf', tep_id=tep(x)) for loai, x in cac.items()])

    ocr = phien_ocr('ocr_thu', manifest={'don_vi': 'Thôn Mới'})
    ho_so(ocr, 'CQ 1', GCN='gcn', GT='gt')
    ho_so(phien_ocr('ocr_thon_a'), 'CQ 2', GCN='gcn2')
    ddk = phien_ocr('ddk_thon_a')
    ho_so(ddk, 'X 1', GCN='don1', GT='cccd1')
    phien.add(M.RegistrationForm(dia_ban_id=db.id, ma_khach='m2', ma='X 2', khoa_ma='x 2', thon='Thôn A', ngay_luu=date(2026, 11, 18),
                        nguon='may_tinh', tep_don_id=tep('don2'), tep_cccd_id=tep('cccd2')))
    phien.add(M.Report(dia_ban_id=db.id, phien_ocr_id=None, ten='ca_xa.xlsx', duong_dan='x', tep_id=tep('ca_xa')))
    phien.add(M.Report(dia_ban_id=db.id, phien_ocr_id=ocr.id, ten='mot_thon.xlsx', duong_dan='y', tep_id=tep('mot_thon')))
    phien.add(M.ScannedDossier(dia_ban_id=db.id, loai='gcn', don_vi='Thôn A', duong='CQ 1/CQ 1 - GCN.pdf', tep_id=tep('gcn')))
    for tdp, p in (('TDP A', 'p_a'), ('TDP B', 'p_b')):
        phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp=tdp, phien=p, ma_to_thua='1_1', gia_tri={}))
    for duong in ('dau_vao/excel/TDP A.xlsx', 'dot/p_a/phan_loai/PHAN_LOAI_DAT.xlsx', 'dot/p_b/phan_loai/theo_thon/Thôn A.xlsx',
                  'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'ban_do/nhat_ky.xlsx', 'chua_len/x.pdf'):
        phien.add(M.LocalityFile(dia_ban_id=db.id, duong=duong, tep_id=tep(duong)))
    phien.commit()
    return {k: _sha(k.encode()) for k in t}, db.id


def _the_gioi_muc_luc(sha, db_id, cu=True):
    import hashlib as H

    def dung(goc, dr):
        kho = goc / 'kho'
        _, tm = he_thong(dr)
        for ten, s in sha.items():
            if ten == 'chua_len/x.pdf':
                continue                        # chưa lên Drive: không có dấu
            fid = dr.them(s, tm, ten.encode(), thuoc_tinh={'loai': 'kho_tep'})
            d = kho / '.drive' / s[:2] / s[2:4] / s
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_text(fid, encoding='ascii')
        if not cu:
            return
        # cây cũ: gốc tên cũ, thư mục xã kiểu cũ (khoa), lối tắt đúng đích sai chỗ, lối tắt thừa, Sheet ở thư mục báo cáo cũ
        goc_ml = dr.thu_muc('Bá Nin — xem theo hồ sơ', banin_muc_luc='goc')
        xa = dr.thu_muc('Xã Mục Lục (cũ)', goc_ml, banin_muc_luc='1', khoa=H.sha1('Xã Mục Lục'.encode()).hexdigest())
        lac = dr.thu_muc('Lạc', xa, banin_muc_luc='1')
        dich = next(i for i, f in dr.tep.items() if f['name'] == sha['gcn'])
        dr.them('CQ 1 - GCN.pdf', lac, loai=GG.LOI_TAT, thuoc_tinh={'banin_muc_luc': '1'}, dich=dich)
        dr.them('thừa.pdf', lac, loai=GG.LOI_TAT, thuoc_tinh={'banin_muc_luc': '1'}, dich=dr.them('không còn trong CSDL', tm))
        dr.thu_muc('Trống', xa, banin_muc_luc='1')
        bc = dr.thu_muc('Bá Nin — báo cáo công việc', banin_bao_cao='1')
        dr.them('Sổ theo dõi — Xã Mục Lục', bc, loai=GG.SHEET, thuoc_tinh={'banin_so_theo_doi': str(db_id)})
        khoa_pl = 'banin_pl_' + H.sha1(b'p_a').hexdigest()[:16]
        dr.them('Danh sách phân loại — Xã Mục Lục', bc, loai=GG.SHEET, thuoc_tinh={khoa_pl: str(db_id)})
        dr.them('Sheet người dùng', 'my_drive', loai=GG.SHEET, thuoc_tinh={'banin_bao_cao_ngay': str(db_id)})
    return dung


@pytest.mark.parametrize('args', [['muc-luc'], ['muc-luc', '--thu']])
@pytest.mark.parametrize('cu', [True, False])
def test_muc_luc_trung_python(cua, tmp_path, phien, url_thu, args, cu):
    sha, db_id = _seed_muc_luc(phien)
    kq = hai_ban(cua, tmp_path, url_thu, _the_gioi_muc_luc(sha, db_id, cu), args)
    so(kq)
    ra = json.loads(kq['rs']['ra'])
    assert ra['chua_len_drive'] == 1 and ra['loi'] == [] and ra['lenh_ghi'] > 0
    if cu:
        assert ra['sheet_doi'] == 2 and ra['bo_vao_thung_rac'] >= 1


def test_muc_luc_loi_ghi_mot_muc_van_lam_tiep(cua, tmp_path, phien, url_thu):
    sha, db_id = _seed_muc_luc(phien)
    cu = _the_gioi_muc_luc(sha, db_id)

    def dung(goc, dr):
        cu(goc, dr)
        so_theo_doi = next(i for i, f in dr.tep.items() if f['name'].startswith('Sổ theo dõi'))
        dr.loi_ghi[so_theo_doi] = (403, {'error': {'errors': [{'reason': 'insufficientFilePermissions'}]}})
    kq = hai_ban(cua, tmp_path, url_thu, dung, ['muc-luc'])
    so(kq)
    assert json.loads(kq['rs']['ra'])['loi'] == ['StoreNoPermission: Tài khoản đang đăng nhập không có quyền (insufficientFilePermissions)']


def test_muc_luc_chay_lai_khong_doi_gi(cua, tmp_path, phien, url_thu):
    sha, db_id = _seed_muc_luc(phien)
    the_gioi = _the_gioi_muc_luc(sha, db_id)
    kq = {}
    for ban in ('py', 'rs'):
        goc = tmp_path / ban
        (goc / 'kho').mkdir(parents=True)
        GG.token(goc / 'token.json')
        dr = GG.Drive()
        the_gioi(goc, dr)
        sv = GG.may_chu(dr)
        try:
            dia = f'http://127.0.0.1:{sv.server_address[1]}'
            chay('py', cua, goc, dia, ['muc-luc'], url_thu)            # lượt đầu bằng Python, lượt sau bằng từng bản
            dr.nhat_ky.clear()
            ma, ra, loi = chay(ban, cua, goc, dia, ['muc-luc'], url_thu)
        finally:
            sv.shutdown()
        assert ma == 0, loi
        kq[ban] = (_chuan(ra), dr.anh(), dr.yeu_cau())
    assert kq['py'] == kq['rs']
    ra = json.loads(kq['rs'][0])
    assert ra['lenh_ghi'] == 0, ra


def test_muc_luc_chua_tep_nao_len_drive(cua, tmp_path, phien, url_thu):
    _seed_muc_luc(phien)
    kq = hai_ban(cua, tmp_path, url_thu, lambda goc, dr: he_thong(dr), ['muc-luc'])
    so(kq)
    assert json.loads(kq['rs']['ra'])['loi'][0].startswith('chưa tệp nào có dấu')


# ------------------------------------------------------------------------------------------------------------------------------ công tắc
def test_cong_tac_va_nhuong(cua, tmp_path, phien, url_thu):
    """BANIN_LENH_RUST có kho-drive: kho_drive.main chạy banin-may-chu cạnh banin; tham số bản Rust chưa chắc đọc như argparse → nhường
    (mã 75, ghi BANIN_LENH_NHUONG), bản Python chạy; không đặt biến → Python."""
    _seed_giu(phien, _sha(NOI['E']))
    bo = tmp_path / 'bo'
    bo.mkdir()
    shutil.copy(cua, bo / TEN)
    (bo / ('banin' + ('.exe' if os.name == 'nt' else ''))).write_bytes(b'')
    nhuong = tmp_path / 'nhuong.txt'
    bien = {'BANIN_LENH_RUST': 'buoc-0,kho-drive', 'BANIN_LENH_RUST_TEP': str(bo / ('banin' + ('.exe' if os.name == 'nt' else ''))),
            'BANIN_LENH_NHUONG': str(nhuong)}
    # qua lớp bọc Python; máy chủ giả nhận cả hai cách đổi địa chỉ (GOOGLE_GIA cho Python, BANIN_GOOGLE_GOC_THU cho Rust). Bản Python làm
    # mới token ở mỗi luồng tải lên (≥ 2 lần /token), bản Rust một lần — nhận ra bản nào đã chạy
    for args, so_nhuong, ban in ((['dong-bo'], 0, 'rs'), (['dong-bo', '--tran-gb', '1e-6'], 1, 'py'), (['danh-dau-lai'], 0, None)):
        goc = tmp_path / f'w{len(args)}{args[0]}'
        (goc / 'kho').mkdir(parents=True)
        GG.token(goc / 'token.json')
        dr = GG.Drive()
        _the_gioi_dong_bo()(goc, dr)
        sv = GG.may_chu(dr)
        try:
            dia = f'http://127.0.0.1:{sv.server_address[1]}'
            ma, ra, loi = chay('py', cua, goc, dia, args, url_thu, {**bien, 'BANIN_GOOGLE_GOC_THU': dia})
        finally:
            sv.shutdown()
        assert ma == 0, loi
        dong = nhuong.read_text(encoding='utf-8').splitlines() if nhuong.exists() else []
        assert [d.split('	')[0] for d in dong] == ['kho-drive'] * so_nhuong, dong
        so_token = sum(1 for x in dr.nhat_ky if x.get('duong') == '/token')
        assert ban is None or (so_token == 1) == (ban == 'rs'), (args, so_token)
        if args[0] == 'dong-bo':
            assert json.loads(_chuan(ra))['tai_len'] == 3
        nhuong.unlink(missing_ok=True)
