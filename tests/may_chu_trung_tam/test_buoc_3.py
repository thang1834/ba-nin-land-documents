"""Bước 3 trên máy chủ trung tâm (trung_tam/buoc_3.py): xếp việc → máy làm việc dựng vùng tạm (sổ từ CSDL, đơn đang có của phiên từ
cây tệp) → chạy scripts/3_generate_forms.py THẬT → thư mục bieu_mau/ của phiên vào cây tệp; chạy lại thì đơn không còn đủ điều kiện dời
sang _cu_<giờ>/ như trên máy. Tải cả thư mục đơn thành ZIP."""

import io
import zipfile

import pytest
from docx import Document

from trung_tam import lam_viec
from trung_tam import theo_doi as TD
from trung_tam.kho_tep import KhoTep
from trung_tam.quan_tri import nhap_so_theo_doi

from .test_theo_doi import MA_DB, _doc, _dong_so, _ghi_so, dia_ban  # noqa: F401 — fixture dùng chung

DA = {'Xác minh chủ': 'Đã xác minh', 'Tình trạng cấp GCN': 'Chưa cấp', 'Địa chỉ thửa đất chi tiết': 'Thôn Giả'}
NN = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Sheet nguồn': 'NN - Có chủ'}


@pytest.fixture
def kho(tmp_path, app_thu):
    k = KhoTep(tmp_path / 'kho_tep')
    app_thu.state.kho_tep = k
    return k


@pytest.fixture
def so(phien, dia_ban, tmp_path):
    """Sổ: 12_34 đất ở đủ điều kiện; 5_1 + 5_2 nông nghiệp cùng chủ (một đơn nhiều thửa); 6_1 nông nghiệp một thửa; 7_8 chưa xác minh."""
    g = tmp_path / 'du_an'
    _ghi_so(g / 'data' / 'tinh_t' / 'xa_p' / 'theo_doi' / 'THEO_DOI_GCN.xlsx', [
        _dong_so('12_34', 'Nguyễn Văn Giả', **DA, **{'Chủ sử dụng xác minh': 'Nguyễn Văn Giả'}),
        _dong_so('5_1', 'Trần Thị Giả', **DA, **NN, **{'Chủ sử dụng xác minh': 'Trần Thị Giả'}),
        _dong_so('5_2', 'Trần Thị Giả', **DA, **NN, **{'Chủ sử dụng xác minh': 'Trần Thị Giả'}),
        _dong_so('6_1', 'Lê Văn Giả', **DA, **NN, **{'Chủ sử dụng xác minh': 'Lê Văn Giả'}),
        _dong_so('7_8', 'Phạm Văn Giả')])
    nhap_so_theo_doi(phien, MA_DB, g)
    phien.commit()


def _cay(kh, h, db_id, tien_to='dot/p1/bieu_mau/'):
    r = kh.get(f'/api/v1/dia-ban/{db_id}/tep', headers=h, params={'tien_to': tien_to})
    assert r.status_code == 200, r.text
    return [t['duong'][len(tien_to):] for t in r.json()]


def test_buoc_3_tao_don_vao_cay_tep_chay_lai_doi_don_cu(phien, may_khach, app_thu, vao, dia_ban, so, kho):
    h, xem = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    duong = f'/api/v1/dia-ban/{dia_ban.id}/buoc-3'
    assert may_khach.post(duong, headers=xem, json={'dot': 'p1'}).status_code == 403
    r = may_khach.post(duong, headers=h, json={'dot': 'p1'})
    assert r.status_code == 201 and r.json()['loai'] == 'buoc_3' and r.json()['tham_so'] == {'dot': 'p1'}, r.text
    assert may_khach.post(duong, headers=h, json={'dot': 'p1'}).status_code == 409                # một phiên một việc mở
    assert may_khach.post(duong, headers=h, json={'dot': 'p2'}).status_code == 201                # phiên khác: được
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'xong'                       # script Bước 3 thật
    v = may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()
    kq = v['ket_qua']
    assert v['trang_thai'] == 'xong' and kq['don'] == {'dat_o': 1, 'nn1': 1, 'nnN': 1} and (kq['chua_tao'], kq['loi']) == (1, 0), kq
    assert kq['ly_do'] == 'dot/p1/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx' and kq['tep'] == {'them': 4, 'thay': 0, 'giu': 0, 'bo': 0}
    assert 'HOÀN THÀNH' in kq['nhat_ky'] and 'banin_buoc3_' not in kq['nhat_ky']
    cay = _cay(may_khach, xem, dia_ban.id)
    assert sorted(cay) == ['LY_DO_CHUA_TAO_p1.xlsx', 'dat_o/Don_Nguyễn_Văn_Giả_To12_Thua34.docx',
                           'nong_nghiep_1chu1thua/Don_Lê_Văn_Giả_To6_Thua1.docx', 'nong_nghiep_1chunhieuthua/Don_Trần_Thị_Giả_2_thua.docx']
    tai = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tep/tai', headers=xem,
                        params={'duong': 'dot/p1/bieu_mau/dat_o/Don_Nguyễn_Văn_Giả_To12_Thua34.docx'})
    assert 'NGUYỄN VĂN GIẢ' in '\n'.join(p.text for p in Document(io.BytesIO(tai.content)).paragraphs)
    # sổ đổi: 6_1 về Chưa xác minh → chạy lại thì đơn của nó dời sang _cu_<giờ>/, không còn ở chỗ cũ
    d61 = next(d for d in _doc(may_khach, h, dia_ban.id)['dong'] if d['Mã tờ-thửa'] == '6_1')
    assert may_khach.patch(f'/api/v1/so-theo-doi/{d61["id"]}', headers=h,
                           json={'phien_ban': d61['phien_ban'], 'thay_doi': {'Xác minh chủ': 'Chưa xác minh'}}).status_code == 200
    r2 = may_khach.post(duong, headers=h, json={'dot': 'p1'})
    assert r2.status_code == 201
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'xong'          # việc phiên p2 xếp trước
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'xong'
    kq2 = may_khach.get(f'/api/v1/viec/{r2.json()["id"]}', headers=xem).json()['ket_qua']
    assert kq2['don'] == {'dat_o': 1, 'nn1': 0, 'nnN': 1} and kq2['chua_tao'] == 2 and kq2['tep']['bo'] == 1
    cay2 = _cay(may_khach, xem, dia_ban.id)
    assert 'nong_nghiep_1chu1thua/Don_Lê_Văn_Giả_To6_Thua1.docx' not in cay2
    assert [c for c in cay2 if c.startswith('_cu_')] == [next(c for c in cay2 if c.endswith('/nong_nghiep_1chu1thua/Don_Lê_Văn_Giả_To6_Thua1.docx'))]
    # ZIP: đơn hiện hành + lý do, không kèm _cu_
    z = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tep/zip', headers=xem, params={'tien_to': 'dot/p1/bieu_mau'})
    assert z.status_code == 200 and 'dot_p1_bieu_mau.zip' in z.headers['content-disposition']
    assert sorted(zipfile.ZipFile(io.BytesIO(z.content)).namelist()) == [
        'LY_DO_CHUA_TAO_p1.xlsx', 'dat_o/Don_Nguyễn_Văn_Giả_To12_Thua34.docx', 'nong_nghiep_1chunhieuthua/Don_Trần_Thị_Giả_2_thua.docx']
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tep/zip', headers=xem, params={'tien_to': 'dot/khong_co'}).status_code == 404
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tep/zip', headers=xem, params={'tien_to': '/'}).status_code == 422


def test_buoc_3_chua_co_so_ma_phien_sai_va_script_loi(phien, may_khach, app_thu, vao, dia_ban, kho, tmp_path):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    duong = f'/api/v1/dia-ban/{dia_ban.id}/buoc-3'
    r = may_khach.post(duong, headers=h, json={'dot': 'p1'})
    assert (r.status_code, r.json()['ma']) == (422, 'chua_co_so')
    assert may_khach.post('/api/v1/dia-ban/999999/buoc-3', headers=h, json={'dot': 'p1'}).status_code == 404
    _ghi_so(tmp_path / 'g' / 'data' / 'tinh_t' / 'xa_p' / 'theo_doi' / 'THEO_DOI_GCN.xlsx', [_dong_so('1_2', 'Người Giả', **DA)])
    nhap_so_theo_doi(phien, MA_DB, tmp_path / 'g')
    phien.commit()
    assert may_khach.post(duong, headers=h, json={'dot': '../x'}).status_code == 422
    # script dừng với câu ✗ → việc lỗi kèm đúng câu đó (bỏ đường dẫn vùng tạm), cây tệp không đổi
    v = may_khach.post(duong, headers=h, json={'dot': 'p1'}).json()

    def chay(goc_, ma_dia_ban, dot):
        return 1, f'BƯỚC 3\n✗ Không ghi được {goc_}/LY_DO_CHUA_TAO_p1.xlsx — đang mở trong Excel?'
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'loi'
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=h).json()
    assert v['trang_thai'] == 'loi' and v['loi'] == 'Không ghi được /LY_DO_CHUA_TAO_p1.xlsx — đang mở trong Excel?' and 'BƯỚC 3' in v['ket_qua']['nhat_ky']
    assert _cay(may_khach, h, dia_ban.id) == []
    assert TD.dung_file(phien, dia_ban.id, tmp_path / 'x.xlsx') is not None            # sổ không đổi
