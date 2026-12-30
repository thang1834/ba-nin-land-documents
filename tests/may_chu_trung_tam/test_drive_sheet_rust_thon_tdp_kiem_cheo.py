"""Kiểm chéo #773: Sheet "Sổ theo dõi theo thôn" theo cấp địa bàn — bản Rust `banin-may-chu kho-drive sheet so-theo-doi` so với lượt nền
Python (sheet_thu.py) trên CSDL thử + Google giả (google_gia.py), cách chạy khác test_drive_sheet_rust.py: mỗi bản một CHUỖI lượt trên cùng
một Drive giả, giữa hai lượt đổi cấp xã trong CSDL — so mỗi lượt (kết quả, mã thoát, yêu cầu ghi lên Drive), Drive cuối (gồm dấu
banin_sha256), nội dung Sheet ô từng ô, sheet_nho.

- Chưa biết cấp → Xã, Xã → chưa biết: cột tab Tổng hợp đổi ("Thôn / TDP" ↔ "Thôn") nên Sheet PHẢI dựng lại (cùng Sheet, không tạo trùng);
  xã không đổi cấp không tải lại; lượt sau không ghi gì.
- Phường / đặc khu: bản Rust nhường cả lượt (mã 75, có thể sau khi đã làm xong xã đứng trước) rồi bản Python làm như máy chủ (`_vong`:
  chay_rust() != 0 → chay_mot_luot) — kết quả cuối trùng lượt chỉ Python; Sheet phường mang chữ TDP / Cả phường / Chưa gán TDP."""

import json
import os
import subprocess
import sys

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from . import google_gia as GG
from .test_drive_sheet_rust import SHEET_THU, _nho, _so, _xa
from .test_kho_drive_rust import GOC, cua, he_thong  # noqa: F401  — cua: fixture

pytestmark = pytest.mark.nhieu_ket_noi
MA_NHUONG = 75


def _chay(ban, cua_, goc, dia, url):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_', 'TRUNG_TAM_'))}
    env.update(TRUNG_TAM_DB_URL=url, TRUNG_TAM_KHO_TEP=str(goc / 'kho'), TRUNG_TAM_KHO_DRIVE_TOKEN=str(goc / 'token.json'),
               PYTHONIOENCODING='utf-8', TRUNG_TAM_PHU_RUST='0', BANIN_LENH_NHUONG=str(goc / 'nhuong.txt'))
    if ban == 'py':
        lenh, env['GOOGLE_GIA'] = [sys.executable, '-X', 'utf8', SHEET_THU, 'so-theo-doi'], dia
    else:
        lenh, env['BANIN_GOOGLE_GOC_THU'] = [cua_, 'kho-drive', 'sheet', 'so-theo-doi', '--in-ket-qua'], dia
    r = subprocess.run(lenh, cwd=GOC, env=env, capture_output=True, timeout=300)
    if ban == 'rs' and r.returncode == MA_NHUONG:
        return MA_NHUONG, None
    assert r.returncode == 0, (ban, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace'))
    return 0, json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])


def _chuoi(ban, cua_, tmp_path, url, phien, seed_drive, buoc):
    """buoc: [(sql trước lượt | None)]. ban 'py': mỗi lượt chỉ Python; 'rs': Rust, nhường thì Python (như máy chủ)."""
    phien.execute(text('DELETE FROM sheet_nho'))
    phien.commit()
    goc = tmp_path / ban
    (goc / 'kho').mkdir(parents=True)
    GG.token(goc / 'token.json')
    dr = GG.Drive()
    seed_drive(dr)
    sv = GG.may_chu(dr)
    luot = []
    try:
        dia = f'http://127.0.0.1:{sv.server_address[1]}'
        for sql in buoc:
            if sql:
                phien.execute(text(sql))
                phien.commit()
            moc = len(dr.nhat_ky)
            ma, ra = _chay(ban, cua_, goc, dia, url)
            nhuong = ma == MA_NHUONG
            if nhuong:
                ma, ra = _chay('py', cua_, goc, dia, url)
            ghi = [x for x in dr.nhat_ky[moc:] if x.get('duong') != '/token' and x['method'] != 'GET']
            luot.append({'ra': dr.doi_id(ra), 'nhuong': nhuong,
                         'ghi': sorted(json.dumps({k: v for k, v in x.items() if k != 'sha'}, sort_keys=True, ensure_ascii=False) for x in ghi)})
    finally:
        sv.shutdown()
    phien.expire_all()
    ly_do = (goc / 'nhuong.txt').read_text(encoding='utf-8') if (goc / 'nhuong.txt').exists() else ''
    return {'luot': luot, 'drive': dr.anh(), 'sheet': GG.sheet_xlsx(dr), 'nho': [(k, d, dr.doi_id(i), x) for k, d, i, x in _nho(phien)],
            'ly_do': ly_do}


def _dc(xa_moi):
    return json.dumps({'dia_chi_2_cap': {'xa_moi': xa_moi, 'tinh_moi': 'Tỉnh T', 'xa_cu': []}}, ensure_ascii=False)


def _cap_sql(db_id, xa_moi):
    return f"UPDATE dia_ban SET cau_hinh = '{_dc(xa_moi)}'::jsonb WHERE id = {int(db_id)}"


def _gieo(phien, ds):
    """ds: [(tên xã, mã, xa_moi | None)] → [id]; mỗi xã hai thôn, một thửa tờ lạ (Chưa gán …)."""
    out = []
    for ten, ma, xa_moi in ds:
        d = _xa(phien, ten, ma)
        if xa_moi is not None:
            d.cau_hinh = json.loads(_dc(xa_moi))
        phien.add_all([M.Hamlet(dia_ban_id=d.id, ten='Một', thu_tu=1, to_ban_do=['1', '2'], thon_cu={'Cũ A': ['10']}),
                       M.Hamlet(dia_ban_id=d.id, ten='Hai', thu_tu=2, to_ban_do=['2'])])
        _so(phien, d, [('1_1', '1', '10', False, False, {}), ('2_1', '2', '', True, False, {}), ('9_1', '9', '', False, False, {})])
        out.append(d.id)
    phien.commit()
    return out


def _seed(ds):
    def seed(dr):
        he_thong(dr)
        for ten, i in ds:
            dr.them(f'Sổ theo dõi theo thôn — {ten}', 'my_drive', loai=GG.SHEET, thuoc_tinh={'banin_so_theo_doi': str(i), 'banin_sha256': 'cu'})
    return seed


def _cot(sheet, ten):
    o = sheet[f'Sổ theo dõi theo thôn — {ten}']['Tổng hợp']['o']
    return [r[0] for r in o if r and r[1] == 'Số thửa']


def _so_hai(kq):
    for k in ('luot', 'drive', 'sheet', 'nho'):
        assert kq['py'][k] == kq['rs'][k], k


def test_doi_cap_thi_dung_lai_sheet(cua, tmp_path, phien, url_thu):  # noqa: F811
    a, b, x = _gieo(phien, [('Xã Mờ', 'tinh_t/kc_mo', 'Mờ'), ('Xã Rõ', 'tinh_t/kc_ro', 'Xã Rõ'), ('Xã Giữ', 'tinh_t/kc_giu', 'xã Giữ')])
    seed = _seed([('Xã Mờ', a), ('Xã Rõ', b), ('Xã Giữ', x)])
    buoc = [None, _cap_sql(a, 'Xã Mờ') + '; ' + _cap_sql(b, 'Rõ'), None]
    kq = {}
    for ban in ('py', 'rs'):
        # mỗi bản về cùng trạng thái đầu
        phien.execute(text(_cap_sql(a, 'Mờ') + '; ' + _cap_sql(b, 'Xã Rõ')))
        phien.commit()
        kq[ban] = _chuoi(ban, cua, tmp_path, url_thu, phien, seed, buoc)
    _so_hai(kq)
    r = kq['rs']
    assert not any(lt['nhuong'] for lt in r['luot'])
    assert len(r['luot'][0]['ghi']) == 3, r['luot'][0]['ghi']               # lượt đầu: dấu 'cu' → tải lại cả ba
    # lượt hai: chỉ hai xã đổi cấp được tải lại (cập nhật đúng Sheet đã có — PATCH theo id, không tạo Sheet mới)
    ghi2 = [json.loads(g) for g in r['luot'][1]['ghi']]
    assert sorted(g['duong'] for g in ghi2) == ['/upload/drive/v3/files/id:Sổ theo dõi theo thôn — Xã Mờ',
                                                '/upload/drive/v3/files/id:Sổ theo dõi theo thôn — Xã Rõ'], ghi2
    assert r['luot'][2]['ghi'] == []
    assert sum(1 for d in r['drive'] if d[1] == GG.SHEET) == 3              # không Sheet trùng
    assert [_cot(r['sheet'], t)[0] for t in ('Xã Mờ', 'Xã Rõ', 'Xã Giữ')] == ['Thôn', 'Thôn / TDP', 'Thôn']


def test_phuong_dac_khu_rust_nhuong_python_lam(cua, tmp_path, phien, url_thu):  # noqa: F811
    x, p, d = _gieo(phien, [('Xã Trước', 'tinh_t/kc_truoc', 'Xã Trước'), ('Phường Q', 'tinh_t/kc_phuong', 'Phường Q'),
                            ('Đặc khu K', 'tinh_t/kc_dac_khu', 'Đặc khu K')])
    seed = _seed([('Xã Trước', x), ('Phường Q', p), ('Đặc khu K', d)])
    kq = {ban: None for ban in ('py', 'rs')}
    for ban in kq:
        kq[ban] = _chuoi(ban, cua, tmp_path, url_thu, phien, seed, [None, None])
    # bản Rust nhường cả lượt; lượt Python sau đó cho kết quả cuối như chỉ Python (xã đứng trước đã do Rust làm — Python thấy dấu đúng)
    for k in ('drive', 'sheet', 'nho'):
        assert kq['py'][k] == kq['rs'][k], k
    assert [lt['ra'] for lt in kq['py']['luot']] == [lt['ra'] for lt in kq['rs']['luot']]
    assert [lt['nhuong'] for lt in kq['rs']['luot']] == [True, True] and 'phường / đặc khu' in kq['rs']['ly_do']
    assert sorted(kq['rs']['luot'][0]['ghi']) == sorted(kq['py']['luot'][0]['ghi'])
    assert kq['rs']['luot'][1]['ghi'] == []
    s = kq['rs']['sheet']
    tong = s['Sổ theo dõi theo thôn — Phường Q']['Tổng hợp']['o']
    assert tong[0][0] == 'SỔ THEO DÕI THEO TDP — PHƯỜNG Q' and 'nhiều TDP được tính cho mọi TDP' in tong[1][0]
    assert _cot(s, 'Phường Q')[0] == 'TDP' and _cot(s, 'Đặc khu K')[0] == 'Thôn / TDP'
    assert any(r[0] == 'Cả phường (mỗi thửa một lần)' for r in tong if r)
    assert 'Chưa gán TDP' in s['Sổ theo dõi theo thôn — Phường Q']['tab']
    dk = s['Sổ theo dõi theo thôn — Đặc khu K']
    assert dk['Tổng hợp']['o'][0][0] == 'SỔ THEO DÕI THEO THÔN / TDP — ĐẶC KHU K' and 'Chưa gán thôn _ TDP' in dk['tab']      # '/' cấm trong tên tab (_ten_tab)
    assert any(r and r[0] == 'Cả xã (mỗi thửa một lần)' for r in dk['Tổng hợp']['o'])
    assert _cot(s, 'Xã Trước')[0] == 'Thôn' and 'Chưa gán thôn' in s['Sổ theo dõi theo thôn — Xã Trước']['tab']
    assert sum(1 for t in kq['rs']['drive'] if t[1] == GG.SHEET) == 3
