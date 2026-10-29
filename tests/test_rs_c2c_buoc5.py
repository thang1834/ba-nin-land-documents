"""Rà soát C2c — Bước 5 (scripts/5_export_ocr_report.py) với dữ liệu phiên lệch. Dữ liệu đều bịa, không gọi LibreOffice thật.

T8-204  tong_ket.json cụt / thiếu manifest.json → ✗ nêu file + cách xử lý (trước: traceback JSONDecodeError / FileNotFoundError).
T8-205  bảng rà soát có ID dòng trùng (sao chép dòng trong Excel quên xóa ID) → ⚠ nêu ID; dòng sau coi là thêm tay (không ghi
        'Người kiểm sửa: cũ → mới' so với dòng máy đọc của dòng gốc).
T8-206  dòng có ID máy (<Mã>#<n>) mà không còn JSON hồ sơ → không gắn nhãn 'thêm tay', ⚠ nêu ID (ho_so/ bị xóa / dời?).
T8-207  ô 'Trạng thái rà soát' có giá trị lạ (dán đè qua dropdown) → câu dừng nêu giá trị và ID.
"""
import json
import sys
from datetime import date

import openpyxl
import pytest

import config
from conftest import load_script
from ocr import review

DU = dict(C='AB 000001', D=date(2020, 1, 1), E='CN 1', H='NGUYEN VAN GIA', I='012345678901', J=date(1980, 2, 2), K='Nam', T='5', U='12',
          AA=86.3, AY='Loại 4')


def _dong(ma, n=1, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(DU)
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '2 / 2', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


def _rec(ma, n=1, trang_thai=review.STATUS_DA, **kw):
    """Dòng như review.read_review trả về."""
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(DU)
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_trang_thai': trang_thai, '_ghi_chu_kiem': ''})
    r.update(kw)
    return r


def _phien(cfg, rows, ma_phien='p1', trang_thai=None, them_xlsx=()):
    """Phiên Bước 4 trên máy: ho_so/<Mã>/<Mã>.json, manifest.json, tong_ket.json, ra_soat.xlsx (trạng thái theo `trang_thai`[id],
    mặc định Đã kiểm); `them_xlsx` = dòng ghi thêm vào bảng (trùng ID…)."""
    td = cfg.thu_muc_dot(ma_phien)
    for r in rows:
        d = td['HO_SO'] / r['_ma_ho_so']
        d.mkdir(parents=True, exist_ok=True)
        (d / f'{r["_ma_ho_so"]}.json').write_text(json.dumps({'ma_ho_so': r['_ma_ho_so'], 'documents': [], 'rows': [r], 'issues': []},
                                                             ensure_ascii=False, default=str), encoding='utf-8')
    td['MANIFEST'].write_text(json.dumps({'files': [{'ten_file': f'{r["_ma_ho_so"]}-GCN.pdf', 'ma_ho_so': r['_ma_ho_so'], 'loai': 'GCN',
                                                     'trang_thai': 'ok', 'so_trang': 1} for r in rows]}), encoding='utf-8')
    td['TONG_KET'].write_text(json.dumps({'ho_so': len(rows), 'pdf_hop_le': len(rows), 'pdf_bo_qua': 0, 'pdf_loi': 0}), encoding='utf-8')
    review.write_review(td['RA_SOAT'], list(rows) + list(them_xlsx), [], {r['_ma_ho_so']: (1, 1) for r in rows})
    wb = openpyxl.load_workbook(td['RA_SOAT'])
    ws = wb[review.SHEET]
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 3).value = (trang_thai or {}).get(ws.cell(r, 1).value, review.STATUS_DA)
    wb.save(td['RA_SOAT'])
    return td


def _chay_b5(monkeypatch, *tham_so):
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)             # không gọi LibreOffice thật
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'p1', '--dia-ban', 't/p', *tham_so])
    b5.main()


# ---------------------------------------------------------------- T8-204: JSON phiên hỏng / thiếu
def test_t8_204_tong_ket_cut_bao_ro(dia_ban_tam, monkeypatch):
    """T8-204a: tong_ket.json cụt. ĐÚNG mong đợi: SystemExit '✗ … tong_ket.json … --chi-tao-ra-soat' (trước: traceback JSONDecodeError
    sau khi đã kiểm mẫu và ghép bảng)."""
    td = _phien(dia_ban_tam, [_dong('HS1')])
    td['TONG_KET'].write_text('{"ho_so": 1, "pdf_hop_le"', encoding='utf-8')
    with pytest.raises(SystemExit, match=r'tong_ket\.json.*Chỉ tạo lại bảng rà soát'):
        _chay_b5(monkeypatch)


def test_t8_204_thieu_manifest_bao_ro(dia_ban_tam, monkeypatch):
    """T8-204b: manifest.json không còn (xóa tay / dời dở). ĐÚNG mong đợi: SystemExit nêu manifest.json (trước: FileNotFoundError)."""
    td = _phien(dia_ban_tam, [_dong('HS1')])
    td['MANIFEST'].unlink()
    with pytest.raises(SystemExit, match='manifest'):
        _chay_b5(monkeypatch)


def test_t8_204_control_thieu_tong_ket_va_thieu_bang_bao_ro(dia_ban_tam, monkeypatch):
    """Control (xanh trước và sau): thiếu tong_ket → '✗ Chưa có kết quả Bước 4 …'; thiếu bảng → '✗ Không thấy bảng rà soát …'."""
    td = _phien(dia_ban_tam, [_dong('HS1')])
    td['TONG_KET'].unlink()
    with pytest.raises(SystemExit, match='Chưa có kết quả Bước 4 cho batch p1'):
        _chay_b5(monkeypatch)
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    td['RA_SOAT'].unlink()
    with pytest.raises(SystemExit, match='Không thấy bảng rà soát .*--chi-tao-ra-soat'):
        _chay_b5(monkeypatch)


# ---------------------------------------------------------------- T8-205: ID dòng trùng
def test_t8_205_merge_review_id_trung_dong_sau_la_them_tay():
    """T8-205: người kiểm sao chép dòng để thêm đồng chủ mà quên xóa ID. Test hunter đòi ID đầu ra duy nhất — quá chặt (phản bác: hai dòng
    đều hợp lệ). ĐÚNG mong đợi: cả hai dòng xuất; dòng sau không ghi 'Người kiểm sửa' so với dòng máy đọc của dòng gốc, ID được ghi nhận."""
    b5 = load_script('5_export_ocr_report.py')
    lech = {}
    rows, _, _ = b5.merge_review([_dong('HS1')], [_rec('HS1'), _rec('HS1', H='TRAN THI GIA')], lech)
    assert [r['H'] for r in rows] == ['NGUYEN VAN GIA', 'TRAN THI GIA']
    assert rows[1]['_rel'] == 'Dòng người kiểm thêm tay' and not any('Người kiểm sửa: H:' in i for i in rows[1]['_issues']), rows[1]['_issues']
    assert lech['trung_id'] == ['HS1#1']


def test_t8_205_buoc5_id_trung_phai_canh_bao(dia_ban_tam, monkeypatch, capsys):
    """T8-205 đầu-cuối: bảng rà soát có hai dòng HS1#1 (Đã kiểm) → dòng ⚠ nêu 'ID dòng trùng (HS1#1)'."""
    _phien(dia_ban_tam, [_dong('HS1')], them_xlsx=[_dong('HS1', H='TRAN THI GIA')])
    _chay_b5(monkeypatch)
    out = capsys.readouterr().out
    assert 'trùng' in out and 'HS1#1' in out, out[-600:]


# ---------------------------------------------------------------- T8-206: ID máy nhưng không còn JSON hồ sơ
def test_t8_206_merge_review_id_may_thieu_json_khong_thanh_dong_them_tay():
    """T8-206: ho_so/ bị xóa / dời nhưng vẫn xuất với bảng đã kiểm. ĐÚNG mong đợi: dòng ID <Mã>#<n> không có JSON được đếm và báo, không
    coi là thêm tay (không ghi 'C: (trống) → …' như người kiểm sửa)."""
    b5 = load_script('5_export_ocr_report.py')
    lech = {}
    rows, _, _ = b5.merge_review([], [_rec('HS1'), _rec('HS2', 'tay1')], lech)
    assert rows and rows[0]['_rel'] != 'Dòng người kiểm thêm tay', rows[0]['_rel']
    assert not any(i.startswith('Người kiểm sửa') for i in rows[0]['_issues']), rows[0]['_issues']
    assert rows[1]['_rel'] == 'Dòng người kiểm thêm tay'                        # ID '#tay1' vẫn là dòng thêm tay
    assert lech['mat_json'] == ['HS1#1']


def test_t8_206_buoc5_canh_bao_mat_json(dia_ban_tam, monkeypatch, capsys):
    td = _phien(dia_ban_tam, [_dong('HS1')])
    (td['HO_SO'] / 'HS1' / 'HS1.json').unlink()
    _chay_b5(monkeypatch)
    out = capsys.readouterr().out
    assert 'không thấy JSON hồ sơ' in out and 'HS1#1' in out, out[-600:]


# ---------------------------------------------------------------- T8-207: trạng thái lạ
def test_t8_207_trang_thai_la_duoc_neu_ten(dia_ban_tam, monkeypatch):
    """T8-207: ô trạng thái dán đè qua dropdown thành 'Da kiem'. ĐÚNG mong đợi: câu dừng nêu giá trị lạ và dòng."""
    _phien(dia_ban_tam, [_dong('HS1')], trang_thai={'HS1#1': 'Da kiem'})
    with pytest.raises(SystemExit) as e:
        _chay_b5(monkeypatch)
    assert 'Da kiem' in str(e.value) and 'HS1#1' in str(e.value), str(e.value)
