"""Quy chủ trên trang Bản đồ, chế độ máy (người dùng chốt 05/11/2026): ghi thẳng cột Tên chủ / Ghi chú của file phân loại Bước 1 kèm
nhật ký ban_do/nhat_ky_quy_chu.xlsx (scripts/quy_chu.py); chạy lại Bước 1 áp lại từ nhật ký; Bản đồ / Báo cáo ngày đếm đã quy chủ theo
nhật ký."""

import sys

import openpyxl
import pandas as pd
import pytest

from conftest import ROOT, load_script

import quy_chu as QC  # noqa: E402  (scripts/ trong sys.path qua conftest)

sys.path.insert(0, str(ROOT / 'ui'))           # core.ban_do (trang Bản đồ), như test_ban_do.py

COT_B1 = ['STT', 'Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Diện tích', 'Mã loại đất', 'Ghi chú', 'Tên chủ']


def _phan_loai(path, sheets):
    """PHAN_LOAI_DAT giả như Bước 1 ghi: mỗi sheet dòng 1 nhóm cột, dòng 2 tiêu đề, rồi các dòng {cột: giá trị}."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten, dong in sheets.items():
        ws = wb.create_sheet(ten)
        ws.append(['Thửa đất 2 cấp'] + [None] * (len(COT_B1) - 1))
        ws.append(COT_B1)
        for d in dong:
            ws.append([d.get(c) for c in COT_B1])
    wb.save(path)


def _o(path, sheet, ma, cot):
    df = pd.read_excel(path, sheet_name=sheet, header=1, dtype=str).fillna('')
    return df.loc[df['Mã tờ-thửa'] == ma, cot].tolist()


def _ban_python(monkeypatch, *ten):
    """Test thay openpyxl / datetime của quy_chu: chạy thân bản Python cả khi bật lõi Rust (BANIN_LOI_RUST=1 — bản Rust không qua
    openpyxl; ca tương ứng của bản Rust ở tests/test_so_sach_rust.py)."""
    for t in ten:
        monkeypatch.setattr(QC, t, getattr(getattr(QC, t), '__wrapped__', getattr(QC, t)))


def _sua(nk, ma, cot, cu, moi, tdp='Bích Động', sheet='Đất ở - Chưa có chủ'):
    QC.write_journal(nk, [{'TDP': tdp, 'Phiên': 'p1', 'Sheet': sheet, 'Mã tờ-thửa': ma, 'Cột': cot, 'Cũ': cu, 'Mới': moi}])


def test_nhat_ky_ghi_ngay_doc_lai_va_lay_gia_tri_moi_nhat(tmp_path, monkeypatch):
    """Mỗi ô sửa một dòng nhật ký (Thời điểm, Máy tự điền); moi_nhat lấy giá trị sửa sau cùng theo (thửa, cột); lọc theo TDP (dòng chưa
    gắn TDP coi là khớp); ghi chú bắt đầu bằng '=' vẫn là chữ, không thành công thức."""
    monkeypatch.setenv('GTDD_MAY', 'MAY_THU')
    nk = tmp_path / 'ban_do' / 'nhat_ky_quy_chu.xlsx'
    _sua(nk, '1_2', 'Tên chủ', '', 'Nguyễn Văn A')
    _sua(nk, '1_2', 'Tên chủ', 'Nguyễn Văn A', 'Nguyễn Văn B')
    _sua(nk, '1_3', 'Ghi chú', '', '=> hẹn lại', tdp='Tổ 3')
    _sua(nk, '1_4', 'Tên chủ', '', 'Bà C', tdp='')
    dong = QC.read_journal(nk)
    assert [d['Mới'] for d in dong] == ['Nguyễn Văn A', 'Nguyễn Văn B', '=> hẹn lại', 'Bà C']
    assert all(d['Máy'] == 'MAY_THU' and d['Thời điểm'] for d in dong) and dong[1]['Cũ'] == 'Nguyễn Văn A'
    assert openpyxl.load_workbook(nk)[QC.SHEET].cell(4, 9).data_type == 's'
    moi = QC.latest(dong)
    assert moi['1_2']['Tên chủ'] == 'Nguyễn Văn B' and 'Ghi chú' not in moi['1_2'] and moi['1_3']['Ghi chú'] == '=> hẹn lại'
    assert set(QC.latest(dong, 'Bích Động')) == {'1_2', '1_4'}            # 1_3 của Tổ 3; 1_4 chưa gắn TDP vẫn khớp


def test_ap_dung_ghi_vao_sheet_cua_thua_va_tong_hop_goi_lai_khong_doi(tmp_path):
    """ap_dung ghi giá trị mới nhất vào mọi sheet có thửa (sheet của thửa + TỔNG HỢP), dòng giữ nguyên sheet; gọi lại không ghi file
    (không có ô đổi); thửa không còn trong file → 'thieu'; sao lưu bản trước lần ghi đầu trong ngày."""
    pl, nk = tmp_path / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx', tmp_path / 'nk.xlsx'
    pl.parent.mkdir()
    dong = [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động', 'Ghi chú': 'ghi chú Bước 1'}, {'Mã tờ-thửa': '1_5', 'TDP': 'Bích Động', 'Tên chủ': 'Ông D'}]
    _phan_loai(pl, {'TỔNG HỢP': dong, 'Đất ở - Chưa có chủ': dong[:1], 'Đất ở - Có chủ': dong[1:]})
    _sua(nk, '1_2', 'Tên chủ', '', 'Nguyễn Văn A')
    _sua(nk, '1_2', 'Ghi chú', 'ghi chú Bước 1', 'đi vắng')
    _sua(nk, '9_9', 'Tên chủ', '', 'X')
    kq = QC.apply_use(pl, nk, 'Bích Động')
    assert kq == {'o': 4, 'thua': 1, 'thieu': ['9_9']}
    for sheet in ('TỔNG HỢP', 'Đất ở - Chưa có chủ'):
        assert _o(pl, sheet, '1_2', 'Tên chủ') == ['Nguyễn Văn A'] and _o(pl, sheet, '1_2', 'Ghi chú') == ['đi vắng']
    assert _o(pl, 'Đất ở - Có chủ', '1_5', 'Tên chủ') == ['Ông D'] and _o(pl, 'Đất ở - Chưa có chủ', '1_5', 'Tên chủ') == []
    sl = list((pl.parent / 'sao_luu').glob('*.xlsx'))
    assert len(sl) == 1 and _o(sl[0], 'TỔNG HỢP', '1_2', 'Tên chủ') == ['']           # bản trước khi ghi
    mt = pl.stat().st_mtime_ns
    assert QC.apply_use(pl, nk, 'Bích Động') == {'o': 0, 'thua': 0, 'thieu': ['9_9']} and pl.stat().st_mtime_ns == mt
    _sua(nk, '1_2', 'Tên chủ', 'Nguyễn Văn A', '')                                      # xóa tên → ô trống
    QC.apply_use(pl, nk, 'Bích Động')
    assert _o(pl, 'TỔNG HỢP', '1_2', 'Tên chủ') == [''] and len(list((pl.parent / 'sao_luu').glob('*.xlsx'))) == 1
    assert QC.apply_use(pl, nk, 'Tổ 3')['o'] == 0                                         # nhật ký của TDP khác không áp


def test_moc_doc_khoi_doc_lai_file_vua_do_luong_quy_chu_ghi(tmp_path):
    """File vừa do ap_dung ghi → marker_read trả mtime trước lần ghi (trang Bản đồ giữ dữ liệu đã đọc, phủ nhật ký); file đổi vì việc
    khác (Bước 1 chạy lại) → mtime mới."""
    pl, nk = tmp_path / 'PHAN_LOAI_DAT.xlsx', tmp_path / 'nk.xlsx'
    _phan_loai(pl, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động'}]})
    goc = pl.stat().st_mtime
    _sua(nk, '1_2', 'Tên chủ', '', 'A')
    QC.apply_use(pl, nk, 'Bích Động')
    _sua(nk, '1_2', 'Tên chủ', 'A', 'B')
    QC.apply_use(pl, nk, 'Bích Động')
    assert pl.stat().st_mtime != goc and QC.marker_read(pl, pl.stat().st_mtime) == goc
    assert QC.marker_read(pl, 12345.0) == 12345.0


def test_ap_dung_khong_de_file_vua_bi_ghi_lai(tmp_path, monkeypatch):
    """File phân loại bị ghi lại (Bước 1 chạy lại) giữa lúc ap_dung đọc và lưu → RuntimeError, không đè file mới bằng bản cũ."""
    pl, nk = tmp_path / 'PHAN_LOAI_DAT.xlsx', tmp_path / 'nk.xlsx'
    _phan_loai(pl, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động'}]})
    _sua(nk, '1_2', 'Tên chủ', '', 'A')
    tai = openpyxl.load_workbook

    def tai_roi_ghi_lai(p, *a, **k):
        wb = tai(p, *a, **k)
        _phan_loai(pl, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động', 'Ghi chú': 'bản Bước 1 mới'}, {'Mã tờ-thửa': '1_3'}]})
        return wb
    _ban_python(monkeypatch, '_apply_file')
    monkeypatch.setattr(QC.openpyxl, 'load_workbook', tai_roi_ghi_lai)
    with pytest.raises(RuntimeError):
        QC.apply_use(pl, nk, 'Bích Động')
    monkeypatch.undo()
    assert _o(pl, 'TỔNG HỢP', '1_2', 'Ghi chú') == ['bản Bước 1 mới'] and _o(pl, 'TỔNG HỢP', '1_3', 'Mã tờ-thửa') == ['1_3']


def test_buoc1_chay_lai_ap_lai_nhat_ky(dia_ban_tam, tmp_path, monkeypatch):
    """Chạy lại Bước 1 dựng lại file phân loại từ Excel TDP → tên đã quy chủ trên bản đồ (nhật ký) được áp lại vào file mới, log báo số
    ô; thửa không còn trong kết quả mới thì báo, không lỗi."""
    from test_stage1 import make_tdp
    cfg = dia_ban_tam
    moi = tmp_path / 'TDP Bích Động_1.xlsx'
    make_tdp(moi, [('1_1', 1, 1, 1, 'Nguyễn Văn A', 'Bích Động', 100, 'ODT', None), ('1_2', 2, 1, 2, '', 'Bích Động', 50, 'ODT', None)])
    _sua(cfg.MAP_JOURNAL, '1_2', 'Tên chủ', '', 'Trần Thị B')
    _sua(cfg.MAP_JOURNAL, '7_7', 'Tên chủ', '', 'Không còn')
    out = tmp_path / 'out'
    s1 = load_script('1_process_land_data.py')
    monkeypatch.setattr(sys, 'argv', ['1_process_land_data.py', '--moi', str(moi), '--run-id', 'p1', '--tdp', 'Bích Động',
                                      '--out-dir', str(out), '--log-dir', str(out)])
    s1.main()
    pl = out / 'PHAN_LOAI_DAT.xlsx'
    assert _o(pl, 'Đất ở - Chưa có chủ', '1_2', 'Tên chủ') == ['Trần Thị B'] and _o(pl, 'TỔNG HỢP', '1_2', 'Tên chủ') == ['Trần Thị B']
    assert _o(pl, 'Đất ở - Có chủ', '1_1', 'Thông tin chủ') == ['Nguyễn Văn A']


def test_ban_do_phu_nhat_ky_va_danh_sach_quy_chu():
    """Trang Bản đồ: phủ giá trị nhật ký lên Bước 1 (cùng TDP); Cần quy chủ đếm 'Đã quy chủ' theo cột Tên chủ, thửa
    'Đất khác' quy chủ trên bản đồ vẫn trong danh sách dù giờ đã có Tên chủ; cap_nhat_tu_nhat_ky cho viền / giờ sửa."""
    from core import ban_do as BD
    gd1 = {'1_2': {'Mã tờ-thửa': '1_2', 'Sheet nguồn': 'Đất ở - Chưa có chủ', 'TDP': 'Bích Động', 'Tên chủ': ''},
           '1_3': {'Mã tờ-thửa': '1_3', 'Sheet nguồn': 'Đất khác', 'TDP': 'Bích Động', 'Tên chủ': ''},
           '1_4': {'Mã tờ-thửa': '1_4', 'Sheet nguồn': 'NN - Chưa có chủ', 'TDP': 'Tổ 3', 'Tên chủ': ''}}
    moi = {'1_2': {'Tên chủ': 'A', 'Thời điểm': 't1', 'TDP': 'Bích Động'}, '1_3': {'Tên chủ': 'B', 'Thời điểm': 't2', 'TDP': 'Bích Động'},
           '1_4': {'Tên chủ': 'C', 'Thời điểm': 't3', 'TDP': 'Bích Động'}}
    phu = BD.overlay_journal(gd1, moi)
    assert [phu[m]['Tên chủ'] for m in ('1_2', '1_3', '1_4')] == ['A', 'B', ''] and gd1['1_2']['Tên chủ'] == ''   # 1_4 khác TDP
    ds = BD.owner_assignment_list(phu, BD.updates_from_journal(moi), map_edited={'1_2', '1_3'})
    assert [(r['Mã tờ-thửa'], r['Đã quy chủ'], r['Cập nhật lúc']) for r in ds] == [('1_2', True, 't1'), ('1_3', True, 't2'), ('1_4', False, 't3')]
    assert [r['Mã tờ-thửa'] for r in BD.owner_assignment_list(phu, {})] == ['1_2', '1_4']   # Đất khác có tên, không sửa trên bản đồ → bỏ
    # 12/11/2026: lưu đơn ở trang Nhập đơn tự điền Thông tin chủ qua cùng nhật ký — phủ lên Bước 1, không tính là sửa trên bản đồ
    don = {'1_2': {'Thông tin chủ': 'Đ', 'Thời điểm': 't4', 'TDP': 'Bích Động'}}
    assert BD.overlay_journal(gd1, don)['1_2']['Thông tin chủ'] == 'Đ' and BD.updates_from_journal(don) == {}
    assert 'Thông tin chủ' in QC.COLUMN_EDIT and QC.latest([{'Mã tờ-thửa': '1_2', 'Cột': 'Thông tin chủ', 'Mới': 'Đ'}])['1_2']['Thông tin chủ'] == 'Đ'


def test_luong_ghi_nen_khong_chet_voi_loi_la(tmp_path, monkeypatch, capsys):
    """Lỗi 10/11/2026: luồng ghi nền chỉ bắt PermissionError / RuntimeError / OSError — lỗi khác (nhật ký hỏng → ValueError, KeyError…)
    làm luồng chết im: trang vẫn báo "chờ ghi", mọi ô sửa sau đó không bao giờ vào file phân loại. Nay báo lỗi, ghi chi tiết ra stderr,
    luồng sống và ghi được lần kế."""
    import time
    monkeypatch.setattr(QC, 'BATCH_WAIT_SECONDS', 0.01)
    lan = []

    def ap_dung(path, nk, tdp=''):
        lan.append(path)
        if len(lan) == 1:
            raise ValueError('nhat_ky_quy_chu.xlsx hỏng — mở bản sao lưu')
        if len(lan) == 2:
            raise KeyError('Tên chủ')
        return {'o': 1, 'thua': 1, 'thieu': []}
    monkeypatch.setattr(QC, 'apply_use', ap_dung)

    def cho(dk):
        het = time.monotonic() + 5
        while not dk() and time.monotonic() < het:
            time.sleep(0.01)
        assert dk()
    f = str(tmp_path / 'PHAN_LOAI_DAT.xlsx')
    QC.arrange_write(f, tmp_path / 'nk.xlsx')
    cho(lambda: len(lan) == 1 and not QC.status()['dang'])
    tt = QC.status()
    assert tt['loi'].startswith('Chưa ghi được vào PHAN_LOAI_DAT.xlsx: nhat_ky_quy_chu.xlsx hỏng') and tt['cho'] == 0
    assert QC._THREAD[0].is_alive()
    QC.arrange_write(f, tmp_path / 'nk.xlsx')
    cho(lambda: len(lan) == 2 and not QC.status()['dang'])
    assert 'lỗi không lường trước' in QC.status()['loi'] and QC._THREAD[0].is_alive()
    assert 'KeyError' in capsys.readouterr().err
    QC.arrange_write(f, tmp_path / 'nk.xlsx')
    cho(lambda: len(lan) == 3 and QC.status()['xong_luc'] and not QC.status()['loi'])


def test_ap_dung_khong_de_file_bi_thay_trong_luc_save(tmp_path, monkeypatch):
    """Rà soát 12/11/2026: ap_dung so dấu file TRƯỚC khi save (~15 giây với Cẩm Lý) — Bước 1 (tiến trình con) thay file đúng lúc đang
    save thì bản cũ đè lên kết quả Bước 1. Nay save ra file tạm, so dấu ngay trước os.replace: khác → RuntimeError, không đè, file tạm
    được dọn; gọi lại thì áp lên bản mới."""
    import os
    pl, nk, moi = tmp_path / 'PHAN_LOAI_DAT.xlsx', tmp_path / 'nk.xlsx', tmp_path / 'buoc1' / 'moi.tmp'
    moi.parent.mkdir()
    _phan_loai(pl, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động'}]})
    _phan_loai(moi, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động', 'Ghi chú': 'bản Bước 1 mới'}, {'Mã tờ-thửa': '1_3'}]})
    _sua(nk, '1_2', 'Tên chủ', '', 'A')
    luu = openpyxl.Workbook.save

    def luu_roi_buoc1_thay_file(wb, ten):
        luu(wb, ten)
        os.replace(moi, pl)                                                # Bước 1 ghi xong file mới giữa lúc save và lúc đổi tên
    _ban_python(monkeypatch, '_apply_file')
    monkeypatch.setattr(openpyxl.Workbook, 'save', luu_roi_buoc1_thay_file)
    with pytest.raises(RuntimeError, match='thử lại'):
        QC.apply_use(pl, nk, 'Bích Động')
    monkeypatch.undo()
    assert _o(pl, 'TỔNG HỢP', '1_2', 'Ghi chú') == ['bản Bước 1 mới'] and _o(pl, 'TỔNG HỢP', '1_3', 'Mã tờ-thửa') == ['1_3']
    assert not list(tmp_path.glob('*.tmp')) and str(pl) not in QC._MARKS
    assert QC.apply_use(pl, nk, 'Bích Động')['o'] == 1                       # luồng nền thử lại: áp lên bản Bước 1 mới
    assert _o(pl, 'TỔNG HỢP', '1_2', 'Tên chủ') == ['A'] and _o(pl, 'TỔNG HỢP', '1_2', 'Ghi chú') == ['bản Bước 1 mới']


def test_moi_nhat_theo_thoi_diem_khong_theo_thu_tu_dong(tmp_path):
    """Rà soát 12/11/2026: moi_nhat lấy dòng CUỐI file — mở nhật ký trong Excel, sắp xếp rồi lưu thì tên cũ bị áp trở lại. Nay chọn theo
    cột Thời điểm (sắp ổn định: cùng thời điểm giữ thứ tự file; dòng không đọc được thời điểm đi theo dòng đọc được đứng ngay trước)."""
    from datetime import datetime

    def d(luc, moi, cot='Tên chủ', ma='1_2'):
        return {'Thời điểm': luc, 'Mã tờ-thửa': ma, 'Cột': cot, 'Mới': moi, 'TDP': '', 'Phiên': moi}
    moi = QC.latest([d('2026-11-12 09:00:00', 'B'), d('2026-11-11 10:00:00', 'hẹn lại', 'Ghi chú'), d('2026-11-10 08:00:00', 'A')])
    assert moi['1_2'] == {'Tên chủ': 'B', 'Ghi chú': 'hẹn lại', 'Thời điểm': '2026-11-12 09:00:00', 'TDP': '', 'Phiên': 'B'}
    assert QC.latest([d('2026-11-10 08:00:00', 'A'), d('2026-11-10 08:00:00', 'B')])['1_2']['Tên chủ'] == 'B'      # cùng giây: thứ tự file
    assert QC.latest([d('2026-11-10 08:00:00', 'A'), d('', 'B'), d('hôm qua', 'C')])['1_2']['Tên chủ'] == 'C'      # không đọc được: thứ tự file
    assert QC.latest([d('', 'C'), d('2026-11-12 09:00:00', 'B'), d('', 'B2'), d('2026-11-10 08:00:00', 'A')])['1_2']['Tên chủ'] == 'B2'
    # qua file thật: người dùng sắp xếp mới → cũ trong Excel rồi lưu; ô Thời điểm Excel đổi thành kiểu ngày giờ vẫn đọc được
    nk = tmp_path / 'nk.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = QC.SHEET
    ws.append(QC.COLUMN)
    ws.append([datetime(2026, 11, 12, 9, 0, 0), 'MAY', 'Bích Động', 'p1', 's', '1_2', 'Tên chủ', 'Nguyễn Văn A', 'Nguyễn Văn B'])
    ws.append(['2026-11-10 08:00:00', 'MAY', 'Bích Động', 'p1', 's', '1_2', 'Tên chủ', '', 'Nguyễn Văn A'])
    wb.save(nk)
    assert QC.latest(QC.read_journal(nk), 'Bích Động')['1_2']['Tên chủ'] == 'Nguyễn Văn B'
    pl = tmp_path / 'PHAN_LOAI_DAT.xlsx'
    _phan_loai(pl, {'TỔNG HỢP': [{'Mã tờ-thửa': '1_2', 'TDP': 'Bích Động'}]})
    QC.apply_use(pl, nk, 'Bích Động')
    assert _o(pl, 'TỔNG HỢP', '1_2', 'Tên chủ') == ['Nguyễn Văn B']


def test_nhat_ky_sao_luu_truoc_lan_ghi_dau_moi_ngay(tmp_path, monkeypatch):
    """Rà soát 12/11/2026: nhật ký là nguồn duy nhất của tên chủ sửa trên Bản đồ mà không có sao lưu. Nay trước lần ghi đầu tiên của mỗi
    ngày chép bản hiện có vào sao_luu/ cạnh nó (<tên>_<ngày>.xlsx); các lần ghi sau trong ngày không chép lại."""
    from datetime import datetime
    hom = [12]

    class Gio(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, hom[0], 8, 30, 0)
    monkeypatch.setattr(QC, 'datetime', Gio)
    _ban_python(monkeypatch, '_write_journal')
    nk = tmp_path / 'ban_do' / 'nhat_ky_quy_chu.xlsx'
    sl = nk.parent / 'sao_luu'
    _sua(nk, '1_2', 'Tên chủ', '', 'A')                                    # tạo file: chưa có gì để sao lưu
    assert not sl.exists()
    _sua(nk, '1_2', 'Tên chủ', 'A', 'B')
    _sua(nk, '1_2', 'Tên chủ', 'B', 'C')
    assert [p.name for p in sl.iterdir()] == ['nhat_ky_quy_chu_20261112.xlsx']
    assert [d['Mới'] for d in QC.read_journal(sl / 'nhat_ky_quy_chu_20261112.xlsx')] == ['A']       # bản trước lần ghi đầu, không bị chép đè
    hom[0] = 13
    _sua(nk, '1_3', 'Ghi chú', '', 'đi vắng')
    _sua(nk, '1_3', 'Ghi chú', 'đi vắng', '')
    assert sorted(p.name for p in sl.iterdir()) == ['nhat_ky_quy_chu_20261112.xlsx', 'nhat_ky_quy_chu_20261113.xlsx']
    assert [d['Mới'] for d in QC.read_journal(sl / 'nhat_ky_quy_chu_20261113.xlsx')] == ['A', 'B', 'C']
    assert len(QC.read_journal(nk)) == 5
