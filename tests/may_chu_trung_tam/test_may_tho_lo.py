"""Máy thợ — nhiều máy thợ cùng OCR một phiên (may_tho.xep_ocr so_may > 1): hồ sơ của đơn vị chia lô (hồ sơ chưa OCR chia đều), mỗi lô
một việc khóa 'ocr:<phiên>#<lô>' có gói chỉ chứa nguồn của lô; hai lô chạy chồng nhau (cùng dựng gói từ một bản phiên) mà báo xong lần
lượt thì manifest / tong_ket của phiên có phần của cả hai (gộp ba chiều), bảng có dòng của cả hai; đang có lô mở thì không xếp thêm việc
OCR cho phiên, Tiếp nhận không chuyển vào phiên."""

import json
import shutil

import pytest
from sqlalchemy import select

from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tho
from trung_tam import tiep_nhan as TN
from trung_tam.loi import ApiError

from .test_day_len import PHIEN_MAY, goc, kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import _day_nguon, tho_khach  # noqa: F401


def test_chia_lo_hồ_sơ_chưa_ocr_chia_đều_file_rời_vào_lô_đầu():
    assert MT.group_lock('HS1/HS1 - GCN.pdf') == MT.group_lock('HS1 - GCN.pdf') == MT.group_lock('HS1-GT.pdf')
    assert MT.group_lock('anh_001.jpg') == ''

    def k(ma):
        return MT.group_lock(f'{ma}/GCN.pdf')
    ds = ['HS1/HS1-GCN.pdf', 'HS2-GCN.pdf', 'HS2-GT.pdf', 'HS3/GCN.pdf', 'HS4/GCN.pdf', 'anh_001.jpg']
    lo = MT.split_batch(ds, {k('HS1')}, 2)
    assert lo == [['', k('HS2'), k('HS4')], [k('HS3'), k('HS1')]]
    assert MT.split_batch(ds, {k('HS1')}, 8) == [['', k('HS2'), k('HS1')], [k('HS3')], [k('HS4')]]    # không quá số hồ sơ chưa OCR
    assert len(MT.split_batch(ds, {k(x) for x in ('HS1', 'HS2', 'HS3', 'HS4')}, 4)) == 1             # không còn gì mới: một việc


def test_gop_ba_chieu_manifest_va_tong_ket():
    goc = {'files': [{'f': 'a'}, {'f': 'b'}], 'ho_so': 2, 'ho_so_loi': {'X': 'lỗi'}, 'lan_chay': [1], 'ocr_bat_dau': '2026-11-16T08:00'}
    a = {'files': [{'f': 'a'}, {'f': 'b'}, {'f': 'c'}], 'ho_so': 3, 'ho_so_loi': {'X': 'lỗi'}, 'lan_chay': [1, 'A'],
         'ocr_bat_dau': '2026-11-16T08:00', 'ocr_ket_thuc': '2026-11-16T09:10'}
    # lô B (cùng gốc) bỏ mục b (OCR lại), thêm d, gỡ lỗi X, kết thúc sớm hơn — báo xong sau lô A
    b = {'files': [{'f': 'a'}, {'f': 'd'}], 'ho_so': 3, 'lan_chay': [1, 'B'], 'ocr_bat_dau': '2026-11-16T08:00', 'ocr_ket_thuc': '2026-11-16T09:05'}
    hien = MT.merge_summary(goc, a, goc)
    assert hien == a
    out = MT.merge_summary(goc, b, hien)
    assert out == {'files': [{'f': 'a'}, {'f': 'c'}, {'f': 'd'}], 'ho_so': 4, 'lan_chay': [1, 'A', 'B'], 'ocr_bat_dau': '2026-11-16T08:00',
                   'ocr_ket_thuc': '2026-11-16T09:10'}
    assert MT.merge_three_way(None, {'ho_so': 1}, {'ho_so': 2}) == {'ho_so': 3}                     # phiên mới: lô kia ghi trước
    assert MT.merge_three_way({'k': 1, 'x': 'cu'}, {'k': 1, 'x': 'cu'}, {'x': 'moi'}) == {'x': 'moi'}    # lô không đổi: giữ bản đang có


def _buoc_4_lo(nhan, chen=None):
    """Hàm thay Bước 4 cho một lô: hồ sơ chưa có JSON trong nguồn → JSON + dòng '<Mã>#1' + mục manifest; tong_ket cộng dồn như Bước 4.
    nhan[...] ghi lại nguồn gói thấy; chen(): chạy giữa chừng (lô kia làm trọn trong lúc lô này đang chạy)."""
    def chay(goc_, tho_, ts, giu, workers):
        from trung_tam import so_sach as SS
        cfg, _, _ = SS.error()
        _, review = RS.error()
        nguon = goc_ / tho_['thu_muc_nguon']
        nhan[ts['lo']] = sorted(p.relative_to(nguon).as_posix() for p in nguon.rglob('*.pdf'))
        dot = cfg.batch_folder(tho_['ma_phien'], batch_dir=cfg.paths(goc_, tho_['ma_dia_ban'])['BATCH_DIR'])['BATCH']
        mf = json.loads((dot / 'manifest.json').read_text(encoding='utf-8')) if (dot / 'manifest.json').is_file() else {'files': []}
        tk = json.loads((dot / 'tong_ket.json').read_text(encoding='utf-8')) if (dot / 'tong_ket.json').is_file() else {}
        if chen:
            chen()
        for p in sorted(nguon.rglob('*.pdf')):
            ma = p.parent.name if p.parent != nguon else p.name.split('-')[0]
            if (dot / 'ho_so' / ma / f'{ma}.json').is_file():
                continue
            (dot / 'ho_so' / ma).mkdir(parents=True)
            shutil.copyfile(p, dot / 'ho_so' / ma / p.name)
            (dot / 'ho_so' / ma / f'{ma}.json').write_text(json.dumps({'ma_ho_so': ma, 'documents': [], 'rows': [{'_id': f'{ma}#1'}]}),
                                                           encoding='utf-8')
            moi = {c: '' for c, _ in review.DATA_COLUMNS}
            moi.update({'_id': f'{ma}#1', '_ma_ho_so': ma, 'H': f'CHỦ {ma}', '_file_gcn': p.name, '_phan_loai': 'Thiếu', '_issues': [],
                        '_fields_src': {}})
            review.append_review(dot / 'ra_soat.xlsx', [moi], [], {ma: (1, 0)})
            mf.setdefault('files', []).append({'ten_file': p.name, 'duong_dan': f'ho_so/{ma}/{p.name}', 'ma_ho_so': ma})
            tk['ho_so'] = int(tk.get('ho_so') or 0) + 1
            tk['dong_sau_tach'] = int(tk.get('dong_sau_tach') or 0) + 1
        tk['lan_chay'] = list(tk.get('lan_chay') or []) + [{'lo': ts['lo']}]
        (dot / 'manifest.json').write_text(json.dumps(mf, ensure_ascii=False), encoding='utf-8')
        (dot / 'tong_ket.json').write_text(json.dumps(tk, ensure_ascii=False), encoding='utf-8')
        return 0, '✅ HOÀN THÀNH'
    return chay


def test_hai_lo_chay_chong_nhau_bao_xong_lan_luot_giu_phan_cua_ca_hai(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (1, 'white'), 'HS2-GCN.pdf': (1, 'red'), 'HS3/HS3-GCN.pdf': (1, 'blue')})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'so_may': 2, 'ghi_de': True}, headers=admin)
    assert r.status_code == 422                                                       # Ép chạy lại không chia lô
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.ma == PHIEN_MAY)).scalar_one()
    mf0, tk0 = po.manifest, po.tong_ket
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'so_may': 3, 'ten_may': 'MAY-A'}, headers=admin)
    assert r.status_code == 201, r.text
    cac = r.json()['cac_viec']
    nd_admin = phien.execute(select(M.User).where(M.User.email == 'admin@gmail.com')).scalar_one()
    assert all(v['tham_so']['may_tho_cua'] == nd_admin.id and 'may_tho' not in v['tham_so'] for v in cac)   # chia trong máy thợ của người xếp
    assert [(v['khoa_trung'], v['tham_so']['lo'], v['tham_so']['so_lo']) for v in cac] == [
        (f'ocr:{PHIEN_MAY}#1', 1, 2), (f'ocr:{PHIEN_MAY}#2', 2, 2)]                      # 2 hồ sơ chưa OCR → 2 lô dù xin 3
    assert r.json()['id'] == cac[0]['id'] and all(v['phien_ocr_id'] == po.id for v in cac)
    # đang có lô mở: không xếp thêm (cả phiên hay chia lô), Tiếp nhận không chuyển vào phiên
    for than in ({'don_vi': 'Thôn A'}, {'don_vi': 'Thôn A', 'so_may': 2}):
        r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json=than, headers=admin)
        assert (r.status_code, r.json()['ma'], r.json()['hien_tai']['id']) == (409, 'da_co', cac[0]['id'])
    with pytest.raises(ApiError) as e:
        TN.check_ocring(phien, db_id, ['Thôn A'], 'gcn')
    assert e.value.code == 'dang_ocr'

    v1 = kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']
    v2 = kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']
    assert (v1['tham_so']['lo'], v2['tham_so']['lo']) == (1, 2)
    nhan, mc = {}, tho.Server(kh)

    def lam(v, chen=None):
        return tho.run_one_job(mc, v, tho.CountStore(tmp_path / f'dem{v["id"]}'), work=lambda *a, **kw: tho.run_ocr(*a, **kw, run=_buoc_4_lo(nhan, chen)),
                                pause_extend_lease=3600)
    # lô 1 dựng gói, rồi trong lúc nó chạy lô 2 làm trọn và báo xong trước
    assert lam(v1, chen=lambda: lam(v2)) == 'xong'
    assert nhan == {1: ['HS1/HS1-GCN.pdf', 'HS2-GCN.pdf'], 2: ['HS3/HS3-GCN.pdf']}     # gói của mỗi lô chỉ có nguồn của lô đó
    phien.expire_all()
    po = phien.get(M.OcrSession, po.id)
    them = sorted(f['ma_ho_so'] for f in po.manifest['files'] if f not in (mf0 or {}).get('files', []))
    assert them == ['HS2', 'HS3']
    assert po.tong_ket['ho_so'] == int((tk0 or {}).get('ho_so') or 0) + 2
    assert po.tong_ket['dong_sau_tach'] == int((tk0 or {}).get('dong_sau_tach') or 0) + 2
    assert sorted(x['lo'] for x in po.tong_ket['lan_chay'] if isinstance(x, dict) and 'lo' in x) == [1, 2]
    ma_dong = [b.ma_dong for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')]
    assert {'HS2#1', 'HS3#1'} <= set(ma_dong)
    assert sorted(h for h in phien.execute(select(M.Dossier.ma).where(M.Dossier.phien_ocr_id == po.id)).scalars()) == ['HS1', 'HS2', 'HS3']
    for v in (v1, v2):
        x = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
        assert x['trang_thai'] == 'xong' and x['tham_so']['goc_lo']['lan_nhan'] == 1
    # xong hết: xếp lại được
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 201
