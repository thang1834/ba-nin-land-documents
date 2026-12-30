"""Tự dọn theo hạn lưu bằng Rust (`banin-may-chu han-luu [--thu]`, viec_nen/han_luu.rs) so với bản Python
(`python -m trung_tam.han_luu`) trên CSDL thử: cùng dữ liệu gieo như test_han_luu (hồ sơ quá / chưa quá hạn,
ảnh chưa lên Drive, mới chuyển; tn_lich_su + nhat_ky cũ / mới), mỗi bản một lượt `bat` — cùng dòng JSON tóm
tắt, cùng trạng thái CSDL (trang còn lại theo mã hồ sơ, tn_lich_su, nhật ký han_luu/don_anh, sự kiện), cùng
tệp còn trên đĩa. Chế độ `thu` / `tat` hai bản cùng tóm tắt, không xóa gì. Timer vẫn chạy bản Python.
Dữ liệu giả, không gọi Drive thật (token chỉ là tệp rỗng — co_drive chỉ xét có đặt hay không).

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target."""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select, text, update

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.kho_tep import FileStore

from . import http_that
from .test_cua_rust import _nhi_phan
from .test_cua_rust_ghi import sessionmaker_

pytestmark = pytest.mark.nhieu_ket_noi

GOC = Path(__file__).resolve().parents[2]
BAY_GIO = datetime.now(timezone.utc)


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    tm = tmp_path_factory.mktemp('han_luu')
    m = May()
    m.exe, m.tm, m.engine, m.url, m.ten = exe, tm, engine_thu, url_thu, http_that.kiem_csdl_thu(url_thu)
    m.kho = tm / 'kho'
    m.dist = tm / 'dist'
    m.dist.mkdir()
    (m.dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    (tm / 'token.json').write_text('{}', encoding='utf-8')
    try:
        yield m
    finally:
        http_that.don_bang(engine_thu, m.ten)


def _gieo(m):
    """Dọn sạch rồi gieo lại đúng cảnh test_han_luu.du_lieu (commit thật cho tiến trình con)."""
    http_that.don_bang(m.engine, m.ten)
    shutil.rmtree(m.kho, ignore_errors=True)
    kho = FileStore(m.kho)
    out = {'sha': {}}
    with sessionmaker_(m) as phien:
        db = M.Locality(ma='tinh_t/xa_h', ten_tinh='Tỉnh T', ten_xa='Xã H')
        phien.add(db)
        phien.flush()
        hom_nay = TN.today()
        for ten, trang_thai, tuoi, so_trang, tuoi_chuyen, len_drive in (
                ('a', 'da_chuyen', 40, 2, 35, True), ('b', 'huy', 31, 1, 31, True), ('c', 'da_chuyen', 10, 1, 10, True),
                ('d', 'cho_chuyen', 60, 1, 60, True), ('e', 'da_chuyen', 40, 1, 35, False), ('f', 'da_chuyen', 40, 1, 1, True)):
            luc = BAY_GIO - timedelta(days=tuoi_chuyen)
            h = M.IntakeDossier(dia_ban_id=db.id, ngay=hom_nay - timedelta(days=tuoi), thon='Thôn Một', ma=f'AB 1000000{ten}',
                         trang_thai=trang_thai, chuyen={'luc': luc.isoformat()} if trang_thai == 'da_chuyen' else None)
            phien.add(h)
            phien.flush()
            for i in range(so_trang):
                nguon = m.tm / 'nguon.bin'
                nguon.write_bytes(f'anh {ten} {i}'.encode())
                sha, co, _ = kho.import_file(nguon)
                t = M.FileRecord(sha256=sha, co=co)
                phien.add(t)
                phien.flush()
                out['sha'].setdefault(ten, []).append(sha)
                if len_drive:
                    kho.write_stamp(sha, f'id-{ten}-{i}')
                phien.add(M.IntakePage(ho_so_id=h.id, loai='GCN', stt=i + 1, tep_id=t.id, rong=10, cao=10))
            phien.flush()
            phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == h.id).values(sua_luc=luc))
        cu = BAY_GIO - timedelta(days=100)
        phien.add_all([M.IntakeHistory(luc=cu, luot='l1', ho_so_id=987654321, bang='tn_ho_so', viec='sua', ban_ghi_id=1, truoc={}, sau={}),
                       M.IntakeHistory(luc=cu, luot='l2', ho_so_id=987654321, bang='tn_trang', viec='xoa', ban_ghi_id=1, truoc={}),
                       M.IntakeHistory(luc=BAY_GIO - timedelta(days=80), luot='l3', ho_so_id=987654321, bang='tn_trang', viec='xoa',
                                  ban_ghi_id=2, truoc={})])
        phien.add_all([M.AuditLog(luc=BAY_GIO - timedelta(days=760), hanh_dong='xem_giay_to', doi_tuong='don_dkdd',
                                doi_tuong_id='1', sau={'giay': 'PDF đơn'}),
                       M.AuditLog(luc=BAY_GIO - timedelta(days=740), hanh_dong='sua', doi_tuong='ra_soat_dong', doi_tuong_id='2'),
                       M.AuditLog(luc=BAY_GIO - timedelta(days=700), hanh_dong='sua', doi_tuong='ra_soat_dong', doi_tuong_id='3')])
        phien.commit()
    return out


def _env(m, che_do):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_', 'TRUNG_TAM_'))}
    env.update(TRUNG_TAM_DB_URL=m.url, TRUNG_TAM_KHO_TEP=str(m.kho),
               TRUNG_TAM_KHO_DRIVE_TOKEN=str(m.tm / 'token.json'), TRUNG_TAM_WEB_DIST=str(m.dist),
               TRUNG_TAM_HAN_LUU=che_do, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    return env


def _chay(m, ban, che_do, thu=False):
    lenh = ([sys.executable, '-X', 'utf8', '-m', 'trung_tam.han_luu'] if ban == 'py'
            else [str(m.exe), 'han-luu']) + (['--thu'] if thu else [])
    r = subprocess.run(lenh, cwd=GOC, env=_env(m, che_do), capture_output=True, timeout=300)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    dong = r.stdout.decode('utf-8').strip().splitlines()
    assert len(dong) == 1, dong
    return json.loads(dong[0])


def _trang_thai(m, gieo):
    kho = FileStore(m.kho)
    with sessionmaker_(m) as phien:
        trang = {h.ma[-1]: phien.execute(select(func.count()).select_from(M.IntakePage)
                                         .where(M.IntakePage.ho_so_id == h.id)).scalar()
                 for h in phien.execute(select(M.IntakeDossier)).scalars()}
        don_anh = {h.ma[-1]: bool((h.chuyen or {}).get('don_anh')) for h in phien.execute(select(M.IntakeDossier)).scalars()}
        nk = [(x.hanh_dong, x.doi_tuong, x.doi_tuong_id, x.sau)
              for x in phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong.in_(('han_luu', 'don_anh')))
                                     .order_by(M.AuditLog.hanh_dong)).scalars()]
        return {'trang': trang, 'don_anh': don_anh,
                'tep_con': [kho.path_of(s).is_file() for h in 'abcdef' for s in gieo['sha'][h]],
                # chỉ lượt gieo tay l1/l2/l3: trigger tự ghi tn_lich_su khi gieo/xóa, luot sinh theo giao dịch — số dòng/câu lệnh hai bản khác nhau (Kiểm tổng #753)
                'tn_lich_su': sorted(x.luot for x in phien.execute(select(M.IntakeHistory)).scalars() if x.luot in ('l1', 'l2', 'l3')),
                'nhat_ky_cu': sorted(x.doi_tuong_id for x in phien.execute(
                    select(M.AuditLog).where(M.AuditLog.luc < BAY_GIO - timedelta(days=600))).scalars()),
                'nhat_ky_don': nk,
                'su_kien': phien.execute(text("SELECT count(*) FROM su_kien WHERE doi_tuong = 'tn_ho_so'")).scalar()}


def test_bat_ban_rust_trung_ban_python(may):
    kq = {}
    for ban in ('py', 'rs'):
        gieo = _gieo(may)
        tom = _chay(may, ban, 'bat')
        kq[ban] = (tom, _trang_thai(may, gieo))
    assert kq['py'] == kq['rs']
    tom, tt = kq['rs']
    assert (tom['anh_tiep_nhan']['ho_so'], tom['anh_tiep_nhan']['trang'], tom['anh_tiep_nhan']['tep_xoa']) == (2, 3, 3)
    assert (tom['tn_lich_su'], tom['nhat_ky']) == (2, 2)
    assert tt['trang'] == {'a': 0, 'b': 0, 'c': 1, 'd': 1, 'e': 1, 'f': 1}
    assert tt['tep_con'] == [False, False, False, True, True, True, True]
    assert tt['tn_lich_su'] == ['l3'] and tt['nhat_ky_cu'] == ['3']


def test_thu_va_tat_khong_xoa_gi(may):
    for che_do, thu in (('bat', True), ('thu', False), ('tat', False), ('la', False)):
        tom = {}
        for ban in ('py', 'rs'):
            gieo = _gieo(may)
            tom[ban] = _chay(may, ban, che_do, thu)
            tt = _trang_thai(may, gieo)
            assert sum(tt['trang'].values()) == 7 and all(tt['tep_con']) and tt['nhat_ky_don'] == []
        assert tom['py'] == tom['rs'], che_do
