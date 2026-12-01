"""scripts/ty_le_sua.py (CN-8): tỷ lệ người sửa theo trường từ lịch sử Rà soát — đếm đúng, chỉ dòng Đã kiểm, máy đọc ghi đè thì chốt
lần trước, không bao giờ in giá trị ô; đọc thật bảng lich_su do trigger ghi (dữ liệu giả), kết nối chỉ đọc."""

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError

import ty_le_sua as T
from trung_tam import lich_su
from trung_tam import mo_hinh as M

COT = [('C', 'Số phát hành GCN'), ('H', 'Họ và tên'), ('I', 'Số định danh / CCCD'), ('T', 'Số tờ ghi trên GCN')]


def _tinh(cac_lan):
    return T.tinh(cac_lan, COT)


def test_dem_o_may_dien_nguoi_sua_va_nguoi_them():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'AB 123', 'H': 'Nguyễn  Văn A', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'C': 'AB 123', 'trang_thai': 'Chưa kiểm'}, {'C': 'AB 128', 'I': '001', 'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'H': 'Nguyễn  Văn A'}, {'H': ' Nguyễn Văn A'}),     # chỉ khoảng trắng: không tính sửa
    ])
    assert dem.dong_tinh == 1
    assert dem.so['C'] == {'dien': 1, 'sua': 1, 'them': 0, 'hoa': 0}
    assert dem.so['H'] == {'dien': 1, 'sua': 0, 'them': 0, 'hoa': 0}
    assert dem.so['I'] == {'dien': 0, 'sua': 0, 'them': 1, 'hoa': 0}
    assert dem.so['T'] == {'dien': 0, 'sua': 0, 'them': 0, 'hoa': 0}


def test_sua_roi_tra_lai_va_xoa_o():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'x', 'T': '5', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'C': 'x'}, {'C': 'y'}),
        (1, 'b', 'HS1#1', 'sua', 'khoi_phuc', {'C': 'y'}, {'C': 'x'}),      # trả về giá trị máy: không còn là sửa
        (1, 'b', 'HS1#1', 'sua', 'gop', {'T': '5', 'trang_thai': 'Chưa kiểm'}, {'trang_thai': 'Đã kiểm'}),   # xóa ô T
    ])
    assert dem.so['C'] == {'dien': 1, 'sua': 0, 'them': 0, 'hoa': 0}
    assert dem.so['T'] == {'dien': 1, 'sua': 1, 'them': 0, 'hoa': 0}


def test_chi_dong_da_kiem_va_dong_khong_may():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#2', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#2', 'sua', 'tay', {'C': 'x', 'trang_thai': 'Chưa kiểm'}, {'C': 'z', 'trang_thai': 'Loại bỏ'}),
        (1, 'b', 'HS1#tay1', 'them', 'tay', None, {'C': 'q', 'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS2#1', 'sua', 'nhap_don', {'C': 'a'}, {'C': 'b'}),                  # nguồn khác, không có máy đọc
    ])
    assert (dem.dong_tinh, dem.dong_chua_kiem, dem.dong_loai, dem.dong_khong_may) == (0, 1, 1, 2)
    assert dem.so['C'] == {'dien': 0, 'sua': 0, 'them': 0, 'hoa': 0}


def test_may_doc_ghi_de_thi_chot_lan_truoc():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'C': 'x', 'trang_thai': 'Chưa kiểm'}, {'C': 'y', 'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS1#1', 'xoa', 'ocr', {'C': 'y', 'trang_thai': 'Đã kiểm'}, None),
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'y', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'trang_thai': 'Chưa kiểm'}, {'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'ocr', {'C': 'y'}, {'C': 'w'}),           # máy đọc sửa một ô: giá trị máy mới, chưa ai sửa
    ])
    assert dem.dong_tinh == 2
    assert dem.so['C'] == {'dien': 2, 'sua': 1, 'them': 0, 'hoa': 0}


def test_ngay_va_so_so_theo_json():
    assert T.chuan({'ngay': '2020-01-02'}) == T.chuan({'ngay': '2020-01-02'}) != T.chuan({'ngay': '2020-01-03'})
    assert T.chuan(12.5) != T.chuan(12) and T.chuan('') is None and T.chuan('  ') is None and T.chuan({}) is None
    assert T.chuan('Nguyễn') == T.chuan('Nguyễn')


def test_moi_dang_trong_nhu_nhau():
    for v in (None, '', '   ', {}, [], {'ngay': ''}, {'ngay': None}):
        assert T.chuan(v) is None, v
    assert T.chuan({'ngay': '2020-01-02'}) is not None
    dem = _tinh([(1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': '', 'H': 'x', 'T': '5', 'trang_thai': 'Chưa kiểm'}),
                 (1, 'b', 'HS1#1', 'sua', 'tay', {'C': None, 'H': 'x', 'T': '5', 'trang_thai': 'Chưa kiểm'},
                  {'C': {'ngay': None}, 'H': {'ngay': ''}, 'T': '  ', 'trang_thai': 'Đã kiểm'})])
    assert dem.so['C'] == {'dien': 0, 'sua': 0, 'them': 0, 'hoa': 0}        # trống → trống: không phải sửa giả
    assert dem.so['H']['sua'] == dem.so['T']['sua'] == 1                     # xóa ô thật vẫn là sửa


def test_dong_bi_xoa_khong_vao_so():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'trang_thai': 'Chưa kiểm'}, {'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS1#1', 'xoa', 'gop', {'C': 'x', 'trang_thai': 'Đã kiểm'}, None),     # gộp bảng chia xóa dòng trùng
        (1, 'b', 'HS1#2', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Đã kiểm'}),
        (1, 'b', 'HS1#2', 'xoa', 'tay', {'C': 'x', 'trang_thai': 'Đã kiểm'}, None),
        (1, 'b', 'HS1#2', 'them', 'khoi_phuc', None, {'C': 'y', 'trang_thai': 'Đã kiểm'}),   # khôi phục: lại vào số
        (1, 'b', 'HS1#3', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Đã kiểm'}),
    ])
    assert (dem.dong_bi_xoa, dem.dong_tinh) == (1, 2)
    assert dem.so['C'] == {'dien': 2, 'sua': 1, 'them': 0, 'hoa': 0}


def test_chi_doi_hoa_thuong_dem_rieng_va_nfc():
    nfd = 'Nguyễn'                      # Nguyễn dạng tổ hợp
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'H': 'Nguyễn', 'C': 'ab 1', 'T': '5', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'H': 'Nguyễn', 'C': 'ab 1', 'trang_thai': 'Chưa kiểm'}, {'H': nfd, 'C': 'AB 1', 'trang_thai': 'Đã kiểm'}),
    ])
    assert dem.so['H'] == {'dien': 1, 'sua': 0, 'them': 0, 'hoa': 0}       # chỉ khác cách gõ dấu: không tính
    assert dem.so['C'] == {'dien': 1, 'sua': 0, 'them': 0, 'hoa': 1}       # chỉ đổi hoa / thường: đếm riêng, không vào "sửa"


def test_loai_bo_roi_da_kiem_lai_tinh():
    dem = _tinh([
        (1, 'b', 'HS1#1', 'them', 'ocr', None, {'C': 'x', 'trang_thai': 'Chưa kiểm'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'trang_thai': 'Chưa kiểm'}, {'trang_thai': 'Loại bỏ'}),
        (1, 'b', 'HS1#1', 'sua', 'tay', {'trang_thai': 'Loại bỏ'}, {'trang_thai': 'Đã kiểm'}),
    ])
    assert (dem.dong_tinh, dem.dong_loai) == (1, 0)


def test_bang_chi_co_so_khong_co_gia_tri():
    gia_tri = {'C': 'AB 123456', 'H': 'Trần Thị Bê', 'I': '001234567890', 'T': '17'}
    dem = _tinh([(1, 'b', 'HS9#1', 'them', 'ocr', None, {**gia_tri, 'trang_thai': 'Chưa kiểm'}),
                 (1, 'b', 'HS9#1', 'sua', 'tay', {'I': gia_tri['I'], 'trang_thai': 'Chưa kiểm'}, {'I': '001234567899', 'trang_thai': 'Đã kiểm'})])
    ra = '\n'.join(T.bang(dem, COT))
    for v in (*gia_tri.values(), '001234567899', 'HS9'):
        assert v not in ra
    dong_i = next(d for d in ra.splitlines() if d.startswith('I '))
    assert 'định danh' in dong_i and '100.0 %' in dong_i
    assert any(d.strip().startswith('Nhóm định danh') for d in ra.splitlines())


def test_nhom_truong():
    assert [T.nhom_cua(c) for c in ('C', 'I', 'J', 'P', 'AZ', 'T', 'AA', 'H', 'X')] == [
        'dinh_danh', 'dinh_danh', 'dinh_danh', 'dinh_danh', 'dinh_danh', 'so', 'so', 'chu', 'chu']
    assert {c for c, _ in T.cot_du_lieu()} >= {'C', 'D', 'H', 'I', 'J', 'AZ'} and not any(c.startswith('_') for c, _ in T.cot_du_lieu())


def test_thieu_bien_ket_noi(monkeypatch, capsys):
    monkeypatch.delenv('TRUNG_TAM_DB_URL', raising=False)
    assert T.main([]) == 2
    assert 'TRUNG_TAM_DB_URL' in capsys.readouterr().err


def test_main_loi_khong_lo_chuoi_ket_noi(monkeypatch, capsys):
    mat_khau = 'MatKhauBiMat123'
    for url in (f'postgresql+psycopg://nguoi:{mat_khau}@may-khong-co:99999/khongcodb[',     # sai cú pháp
                f'khonglapdriver+lạ://nguoi:{mat_khau}@may-khong-co/db',                      # driver lạ
                f'postgresql+psycopg://nguoi:{mat_khau}@127.0.0.1:1/khong_co'):               # không nối được
        monkeypatch.setenv('TRUNG_TAM_DB_URL', url)
        assert T.main([]) == 1
        ra = capsys.readouterr()
        gop = ra.out + ra.err
        assert mat_khau not in gop and 'may-khong-co' not in gop and '127.0.0.1' not in gop and 'Traceback' not in gop
        assert 'Không đọc được CSDL (' in ra.err


def test_doi_so_la_va_help(capsys):
    with pytest.raises(SystemExit) as e:
        T.main(['--khong-co-co-nay'])
    assert e.value.code == 2 and 'unrecognized arguments' in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:
        T.main(['--help'])
    assert e.value.code == 0 and 'TRUNG_TAM_DB_URL' in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------------------ CSDL thử
def test_doc_lich_su_do_trigger_ghi(phien):
    db = M.DiaBan(ma='bac_ninh/x', ten_tinh='Bắc Ninh', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    po = M.PhienOcr(dia_ban_id=db.id, ma='p')
    phien.add(po)
    phien.flush()
    phien.info.pop('lich_su', None)
    lich_su.dat(phien, nguon='ocr')
    d = M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='HS1#1', ma_ho_so='HS1',
                     gia_tri={'C': 'AB 1', 'H': 'Lê Văn C', 'I': '001'}, may={'_rel': 'x'})
    d2 = M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='HS1#2', ma_ho_so='HS1', gia_tri={'C': 'AB 1'})
    phien.add_all([d, d2])
    phien.flush()
    lich_su.dat(phien, nguon='tay')
    phien.execute(update(M.RaSoatDong).where(M.RaSoatDong.id == d.id)
                  .values(gia_tri={'C': 'AB 1', 'H': 'Lê Văn Cường', 'I': '001', 'T': '4'}, trang_thai='Đã kiểm', phien_ban=2))
    phien.flush()
    dem = T.tinh(T.doc(phien.connection()), T.cot_du_lieu())
    assert (dem.dong_tinh, dem.dong_chua_kiem) == (1, 1)
    assert dem.so['H'] == {'dien': 1, 'sua': 1, 'them': 0, 'hoa': 0}
    assert dem.so['C'] == dem.so['I'] == {'dien': 1, 'sua': 0, 'them': 0, 'hoa': 0}
    assert dem.so['T'] == {'dien': 0, 'sua': 0, 'them': 1, 'hoa': 0}


@pytest.mark.chi_python('chạy main() của script trên CSDL thử')
def test_main_chi_doc(engine_thu, url_thu, monkeypatch, capsys):
    monkeypatch.setenv('TRUNG_TAM_DB_URL', url_thu)
    assert T.main([]) == 0
    assert capsys.readouterr().out.startswith('Dòng Đã kiểm được tính: ')
    engine = T.engine_chi_doc(url_thu)
    try:
        with engine.connect() as kn:
            assert kn.execute(text('SHOW transaction_read_only')).scalar() == 'on'
            with pytest.raises(DBAPIError, match='read-only'):
                kn.execute(text('CREATE TABLE ty_le_sua_thu (x int)'))
    finally:
        engine.dispose()
