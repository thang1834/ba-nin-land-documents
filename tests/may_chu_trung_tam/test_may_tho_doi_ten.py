"""Máy thợ — Đổi tên theo mã GCN trên thư mục nằm ở máy thợ (người dùng chốt 15/11/2026): máy thợ báo thư mục, app xếp việc đọc mã nhắm
đúng máy đó (máy khác / máy làm việc của máy chủ không nhận), kế hoạch + ảnh cắt dòng mã lên máy chủ, việc đổi tên mang sửa của người
dùng xuống máy thợ; thư mục ngoài thư mục gốc bị từ chối."""

import base64
import hashlib
import json

import pytest
from sqlalchemy import select

from trung_tam import tho, tho_doi_ten
from trung_tam import mo_hinh as M
from trung_tam import viec as V

from .test_day_len import kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401


@pytest.fixture
def thu_muc(tmp_path, monkeypatch):
    goc = tmp_path / 'Ho so quet'
    (goc / 'Lo 1').mkdir(parents=True)
    (goc / 'Lo 1' / '061.pdf').write_bytes(b'%PDF')
    (goc / '_trung').mkdir()
    monkeypatch.setattr(tho, 'THU_MUC_DOI_TEN', tho.cac_goc_doi_ten([goc]))
    return goc


def test_doc_va_doi_ten_tren_may_tho(phien, may_khach, vao, kho, tho_khach, thu_muc, tmp_path):
    admin, kh, tb_id = tho_khach
    db = M.DiaBan(ma='t/x', ten_tinh='T', ten_xa='X')
    phien.add(db)
    phien.commit()
    mc = tho.MayChu(kh)
    tho.bao_thong_tin(mc, ['doi_ten_doc', 'doi_ten_doi'])
    ds = may_khach.get('/api/v1/may-tho/doi-ten', headers=vao('nv@gmail.com', quyen={db.id: 'sua'})).json()
    assert ds[0]['id'] == tb_id and ds[0]['thu_muc'] == [{'goc': 'Ho so quet', 'so_pdf': 0, 'con': [{'ten': 'Lo 1', 'so_pdf': 1}]}]
    nv = vao('nv@gmail.com')
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': '../x'}, headers=nv)
    assert r.status_code == 422
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'llm': True},
                       headers=nv)
    assert r.status_code == 201, r.text
    assert may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doi', json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1'},
                          headers=nv).status_code == 409                                     # đang đọc thì chưa đổi
    # máy làm việc của máy chủ (không thiết bị) và máy khác không nhận việc nhắm máy này
    assert V.nhan(phien, None, ['doi_ten_doc']) is None
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doc']}).json()['viec']
    anh = b'\xff\xd8anh-ma\xff\xd9'
    lenh_da_chay = []

    def chay(lenh, goc, ma_db, giu, moi_dong):
        lenh_da_chay.append(lenh)
        moi_dong('   • [1/1] 061.pdf\n')
        ra = lenh[lenh.index('--ra') + 1]
        with open(ra, 'w', encoding='utf-8') as f:
            json.dump({'ke_hoach': [{'ten': '061.pdf', 'khoa': '061.pdf', 'ma': 'CI 540241', 'tinh_trang': 'chac', 'doi': True,
                                     'anh': base64.b64encode(anh).decode()}], 'nhat_ky': 'nhat_ky_doc_ma.xlsx', 'llm_hong': 0}, f)
        return 0, f'đọc {lenh[lenh.index("--thu-muc") + 1]}'
    assert tho.lam_mot_viec(mc, v, tho.KhoDem(tmp_path / 'dem'), nghi_gia_han=3600,
                            lam=lambda *a, **kw: tho.lam_doi_ten(*a, **kw, chay=chay)) == 'xong'
    assert lenh_da_chay[0][:3] == ['-m', 'trung_tam.tho_doi_ten', 'doc'] and '--llm' in lenh_da_chay[0]
    assert lenh_da_chay[0][lenh_da_chay[0].index('--thu-muc') + 1] == str(thu_muc / 'Lo 1')
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
    sha = hashlib.sha256(anh).hexdigest()
    assert v['ket_qua']['ke_hoach'][0]['anh'] == sha and v['ket_qua']['thu_muc'] == 'Ho so quet/Lo 1'
    assert str(thu_muc) not in v['ket_qua']['nhat_ky_chay']
    assert may_khach.get(f'/api/v1/viec/{v["id"]}/anh/{sha}', headers=nv).content == anh
    assert may_khach.get(f'/api/v1/viec/{v["id"]}/anh/{"0" * 64}', headers=nv).status_code == 404
    # đổi tên mang sửa của người dùng
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doi', headers=nv, json={
        'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'sua': {'061.pdf': {'ma': 'CI 540242', 'doi': True, 'la': 1}}})
    assert r.status_code == 201 and r.json()['tham_so']['sua'] == {'061.pdf': {'ma': 'CI 540242', 'doi': True}}
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doi']}).json()['viec']

    def chay_doi(lenh, goc, ma_db, giu, moi_dong):
        sua = json.loads(open(lenh[lenh.index('--sua') + 1], encoding='utf-8').read())
        assert sua == {'061.pdf': {'ma': 'CI 540242', 'doi': True}}
        with open(lenh[lenh.index('--ra') + 1], 'w', encoding='utf-8') as f:
            json.dump({'ket_qua': [['061.pdf', 'CI540242.pdf', '']], 'nhat_ky': 'nhat_ky_doi_ten.xlsx', 'canh_bao': ''}, f)
        return 0, 'xong'
    assert tho.lam_mot_viec(mc, v, tho.KhoDem(tmp_path / 'dem'), nghi_gia_han=3600,
                            lam=lambda *a, **kw: tho.lam_doi_ten(*a, **kw, chay=chay_doi)) == 'xong'
    assert phien.execute(select(M.Viec.ket_qua).where(M.Viec.id == v['id'])).scalar_one()['ket_qua'] == [['061.pdf', 'CI540242.pdf', '']]


def test_may_khac_khong_nhan_viec_nham_may_nay(phien, tho_khach, thu_muc):
    _, kh, tb_id = tho_khach
    db = M.DiaBan(ma='t/y', ten_tinh='T', ten_xa='Y')
    nd = M.NguoiDung(email='a@b.c', vai='admin')
    phien.add_all([db, nd])
    phien.flush()
    V.tao(phien, nd.id, db.id, 'doi_ten_doc', {'may_tho': tb_id + 999, 'goc': 'x', 'thu_muc': ''})
    phien.commit()
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doc']}).json() == {'viec': None}


def test_thu_muc_viec_khong_ra_ngoai_goc(thu_muc):
    assert tho.thu_muc_viec({'goc': 'Ho so quet', 'thu_muc': 'Lo 1'}) == thu_muc / 'Lo 1'
    for ts in ({'goc': 'Khac', 'thu_muc': ''}, {'goc': 'Ho so quet', 'thu_muc': '..'}, {'goc': 'Ho so quet', 'thu_muc': 'Khong co'}):
        with pytest.raises(ValueError):
            tho.thu_muc_viec(ts)
    assert tho_doi_ten.sua_sach({'a.pdf': {'ma': 'X', 'doi': True, 'khac': 1}, 'a.pdf|1': {'doi': False}, 'b.pdf': {'ma': 'Y'}},
                                {'a.pdf'}) == {'a.pdf': {'ma': 'X', 'doi': True}, 'a.pdf|1': {'doi': False}}
