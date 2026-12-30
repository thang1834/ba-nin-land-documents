"""OCR theo thôn (người dùng chốt 02/11/2026): danh sách thôn thon.json (read_villages / save_villages), thanh bên Tỉnh › Phường / xã › Thôn,
"(cả xã)" khóa Bước 4 và cảnh báo hồ sơ chưa chia, tdp_loc lọc thửa cả xã khi thôn không có phiên Bước 1; Bước 5 gom nhiều phiên
(--dot nhiều mã, --ca-xa) và tự đánh dấu sổ theo dõi "Đã thu GCN" + Hồ sơ GCN/GT + Phiên GCN/GT theo tờ-thửa (--khong-cap-nhat-so để tắt)."""

import json
import sys
from pathlib import Path

import openpyxl
import pytest

import config
from conftest import load_script
from ocr import review


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, paths, tracker_io  # noqa: E402
from test_ocr_theo_don_vi import P, _bang, _chay, _chuan_bi  # noqa: E402
from test_tracker_io import nguon  # noqa: E402

T = load_script('2_gcn_tracker.py')


# ---------------------------------------------------------------- thon.json
def test_doc_luu_thon(dia_ban_tam):
    assert config.read_villages() == [] and paths.list_hamlets() == []
    ds = config.save_villages(['An Đức', '  Chợ  Sa ', '', 'an đức', 'Tứ Sơn'])
    assert ds == ['An Đức', 'Chợ Sa', 'Tứ Sơn'] == config.read_villages() == paths.list_hamlets()       # gộp dấu cách, bỏ trùng, bỏ dòng trống
    assert all((config.INPUT_DOSSIER / t).is_dir() for t in ds)
    assert json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8')) == {'thon': ds}
    with pytest.raises(ValueError):
        config.save_villages(['Xóm 1/2'])
    assert config.read_villages() == ds                                                                # tên sai: không ghi gì
    config.VILLAGE_PATH.write_text('{hỏng', encoding='utf-8')
    assert config.read_villages() == []
    config.VILLAGE_PATH.write_text(json.dumps({'thon': ['A', 'Xóm 1/2', 3]}), encoding='utf-8')
    assert config.read_villages() == ['A']                                                             # sửa tay sai: bỏ tên sai


def test_to_ban_do_cua_thon(dia_ban_tam):
    """09/11/2026: thon.json "to_ban_do" {thôn: [tờ]} — read_sheet_range đọc chuỗi người gõ (dãy, dấu phẩy / chấm phẩy, 0 đầu), sheet_range_string
    gộp lại; save_villages(to_ban_do=) ghi, None giữ tờ cũ của thôn còn lại; read_sheet_villages chỉ trả thôn có trong danh sách."""
    assert config.read_sheet_range(' 232, 234-236; 0240 12a ') == ['232', '234', '235', '236', '240', '12a'] and config.read_sheet_range(None) == []
    assert config.read_sheet_range(['12', '14-15', 12]) == ['12', '14', '15'] and config.read_sheet_range([]) == []      # ô chọn nhiều: danh sách
    assert config.sheet_range_string(['236', '232', '234', '235', '240', '12a', '232']) == '232, 234-236, 240, 12a' and config.sheet_range_string([]) == ''
    with pytest.raises(ValueError, match='không phải số tờ'):
        config.read_sheet_range('232, a-b')
    with pytest.raises(ValueError, match='dãy'):
        config.read_sheet_range('240-232')
    config.save_villages(['An Đức', 'Chợ Sa'], sheet_map={'An Đức': '232, 234-236', 'chợ sa': ['12', '012'], 'Lạ': ['1']})
    assert config.read_sheet_villages() == {'An Đức': ['232', '234', '235', '236'], 'Chợ Sa': ['12']}       # tên khớp theo normalize_tdp; "Lạ" bỏ
    assert json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8'))['to_ban_do'] == {'An Đức': ['232', '234', '235', '236'], 'Chợ Sa': ['12']}
    config.save_villages(['An Đức', 'Tứ Sơn'])                                           # không truyền: giữ tờ của thôn còn lại
    assert config.read_sheet_villages() == {'An Đức': ['232', '234', '235', '236']}
    config.save_villages(['An Đức'], sheet_map={'An Đức': ''})                           # chuỗi trống: bỏ tờ
    assert config.read_sheet_villages() == {} and 'to_ban_do' not in json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8'))
    with pytest.raises(ValueError, match='không phải số tờ'):
        config.save_villages(['An Đức'], sheet_map={'An Đức': 'x-y'})


def test_thon_cu_gop_vao_thon(dia_ban_tam):
    """11/11/2026: thon.json "old_village" {thôn: {thôn cũ: [tờ trước quy đổi]}} — read_old_villages chỉ trả thôn có trong danh sách (khớp theo
    normalize_tdp), thôn cũ không khai tờ → []; save_villages giữ "old_village" của thôn còn lại dù có truyền to_ban_do hay không."""
    assert config.read_old_villages() == {}
    config.VILLAGE_PATH.write_text(json.dumps({'thon': ['An Đức', 'Vũ Xá'], 'thon_cu': {
        'an đức': {'Triệu': ['026', 27, '27'], ' Bưởi ': ['17']}, 'Vũ Xá': {'Dăm': ['5'], 'Hoàng Lạt (một phần)': []}, 'Lạ': {'X': ['1']},
        }}, ensure_ascii=False), encoding='utf-8')
    cu = {'An Đức': {'Triệu': ['26', '27'], 'Bưởi': ['17']}, 'Vũ Xá': {'Dăm': ['5'], 'Hoàng Lạt (một phần)': []}}
    assert config.read_old_villages() == cu
    config.save_villages(['An Đức', 'Vũ Xá', 'Chợ Sa'], sheet_map={'An Đức': '193'})
    assert config.read_old_villages() == cu and config.read_sheet_villages() == {'An Đức': ['193']}
    config.save_villages(['Chợ Sa', 'An Đức'])                                           # bỏ Vũ Xá: thôn cũ của Vũ Xá bỏ theo
    assert config.read_old_villages() == {'An Đức': cu['An Đức']} and config.read_sheet_villages() == {'An Đức': ['193']}
    config.save_villages(['Chợ Sa'])
    assert 'thon_cu' not in json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8'))
    config.VILLAGE_PATH.write_text(json.dumps({'thon': ['A'], 'thon_cu': ['sai']}), encoding='utf-8')
    assert config.read_old_villages() == {}


def test_luu_thon_ghi_thon_cu(dia_ban_tam):
    """12/11/2026: save_villages(old_village=…) — trang Quản trị địa bàn sửa thôn cũ gộp vào từng thôn (trước đó sửa tay thon.json): ghi thay
    phần đang có, tờ nhận danh sách hoặc chuỗi "1, 3-5", thôn không có trong danh sách / không còn thôn cũ thì bỏ; chuỗi tờ sai →
    ValueError, không ghi."""
    config.save_villages(['An Đức', 'Vũ Xá'], sheet_map={'An Đức': '193'},
                    old_village={'an đức': {' Triệu ': '26, 27', 'Bưởi': ['017', 17]}, 'Vũ Xá': {'Dăm': []}, 'Lạ': {'X': ['1']}})
    cu = {'An Đức': {'Triệu': ['26', '27'], 'Bưởi': ['17']}, 'Vũ Xá': {'Dăm': []}}
    assert config.read_old_villages() == cu and config.read_sheet_villages() == {'An Đức': ['193']}
    assert json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8'))['thon_cu'] == cu
    config.save_villages(['An Đức', 'Vũ Xá'], old_village={'Vũ Xá': {'Dăm': '5'}, 'An Đức': {}})      # An Đức hết thôn cũ; tờ đã khai vẫn giữ
    assert config.read_old_villages() == {'Vũ Xá': {'Dăm': ['5']}} and config.read_sheet_villages() == {'An Đức': ['193']}
    with pytest.raises(ValueError, match='không phải số tờ'):
        config.save_villages(['An Đức', 'Vũ Xá'], old_village={'Vũ Xá': {'Dăm': 'x-y'}})
    assert config.read_old_villages() == {'Vũ Xá': {'Dăm': ['5']}}
    config.save_villages(['An Đức', 'Vũ Xá'], old_village={})
    assert 'thon_cu' not in json.loads(config.VILLAGE_PATH.read_text(encoding='utf-8'))


def test_tdp_loc_ca_xa_khi_thon_khong_co_phien_buoc1(dia_ban_tam):
    td = dia_ban_tam.batch_folder('d1')                   # một phiên Bước 1 gắn TDP "Bích Động"
    td['CLASSIFICATION'].mkdir(parents=True)
    (td['CLASSIFICATION'] / dia_ban_tam.CLASSIFICATION_FILE).write_bytes(b'')
    (td['CLASSIFICATION'] / 'phan_loai.json').write_text(json.dumps({'tdp': 'Bích Động'}), encoding='utf-8')
    config.save_villages(['An Đức', 'Bích Động'])
    config.save_tdp('t/p', 'Bích Động')
    assert paths.filter_tdp() == 'Bích Động'
    config.save_tdp('t/p', 'An Đức')                       # thôn chỉ là đơn vị OCR → lọc thửa cả xã
    assert paths.selected_tdp() == 'An Đức' and paths.filter_tdp() == ''
    assert paths.ocr_unit() == 'An Đức'


# ---------------------------------------------------------------- thanh bên


def test_goi_y_va_so_ho_so_thon(dia_ban_tam):
    td = dia_ban_tam.batch_folder('d1')                   # một phiên Bước 1 gắn TDP "Bích Động"
    td['CLASSIFICATION'].mkdir(parents=True)
    (td['CLASSIFICATION'] / dia_ban_tam.CLASSIFICATION_FILE).write_bytes(b'')
    (td['CLASSIFICATION'] / 'phan_loai.json').write_text(json.dumps({'tdp': 'Bích Động'}), encoding='utf-8')
    base = config.INPUT_DOSSIER
    for d in ('An Đức/HS1', 'An Đức/HS2', 'P/HS3', '_cu_20261105/HS4', 'Rỗng', 'Chợ Sa/HS5'):
        (base / d).mkdir(parents=True)
    (base / 'HS9').mkdir()                                # thư mục hồ sơ để thẳng (chỉ có file) → không gợi ý
    (base / 'HS9' / 'GCN.pdf').write_bytes(b'%PDF')
    config.save_villages(['Chợ Sa'])
    assert paths.hamlet_record_count('An Đức') == 2 and paths.hamlet_record_count('Không Có') == 0 and paths.hamlet_record_count('Xóm 1/2') == 0
    # thư mục có hồ sơ con, rồi TDP của Bước 1; bỏ thôn đã có, thư mục cả xã (P → p), _cu_…, thư mục rỗng / chỉ có file
    assert paths.hamlet_suggestions() == ['An Đức', 'Bích Động']


def test_build_argv_buoc5_nhieu_phien(dia_ban_tam):
    _, a, _ = commands.build_argv(5, {'batch_ids': ['ocr_an_duc', 'ocr_cho_sa', 'ocr_an_duc'], 'tach_chua_dat': True})
    assert a[:3] == ['--dot', 'ocr_an_duc', 'ocr_cho_sa'] and '--tach-chua-dat' in a
    _, a, _ = commands.build_argv(5, {'batch_ids': ['ocr_an_duc'], 'ra_soat': 'x/ra_soat_moi.xlsx'})
    assert a[:2] == ['--dot', 'ocr_an_duc'] and '--ra-soat' in a                               # một thôn: như báo cáo của thôn
    with pytest.raises(ValueError, match='chọn ít nhất một thôn'):
        commands.build_argv(5, {'batch_ids': []})
    with pytest.raises(ValueError, match='chọn một thôn để OCR'):
        commands.build_argv(4, {'engine': 'llm'})
    assert commands.result_path(5, {'batch_ids': ['ocr_an_duc', 'ocr_cho_sa']}) == str(config.OCR_REPORT_DIR)
    assert commands.result_path(5, {'batch_ids': ['ocr_an_duc']}) == str(config.batch_folder('ocr_an_duc')['REPORT'])


# ---------------------------------------------------------------- sổ theo dõi
def _so(cfg, *ma):
    df, cf, _, _ = T.merge(nguon(*[(m, 'X') for m in ma]), None)
    cfg.TRACKING_DIR.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, cf, cfg.TRACKING_PATH)
    return cfg.TRACKING_PATH


def _o(path, ma, cot):
    ws = openpyxl.load_workbook(path)[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    r = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, hm['Mã tờ-thửa']).value == ma)
    return ws.cell(r, hm[cot]).value


def _sua_o(path, ma, cot, v):
    wb = openpyxl.load_workbook(path)
    ws = wb[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    r = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, hm['Mã tờ-thửa']).value == ma)
    ws.cell(r, hm[cot]).value = v
    wb.save(path)


def test_danh_dau_da_thu(dia_ban_tam):
    so = _so(dia_ban_tam, '1_1', '1_2', '1_3', '1_4')
    _sua_o(so, '1_3', 'Đã thu GCN', 'Không áp dụng')
    _sua_o(so, '1_4', 'Hồ sơ GCN/GT', 'HS 900')
    _sua_o(so, '1_4', 'Phiên GCN/GT', 'ocr_cu')
    kq = T.mark_collected(so, {'1_1': ('HS1', 'ocr_a'), '1_3': ('HS3', 'ocr_a'), '1_4': ('HS4', 'ocr_a'), '9_9': ('HS9', 'ocr_a')},
                           dia_ban_tam.TRACKING_BACKUP)
    assert kq == {'danh_dau': ['1_1', '1_4'], 'da_co': [], 'khong_co': ['9_9'], 'xung_dot': [('1_4', 'HS 900', 'HS4')],
                  'khong_ap_dung': ['1_3'], 'them': [], 'ghi_chu': []}       # không có thông tin thửa (thua) → 9_9 chỉ báo, không thêm
    assert (_o(so, '1_1', 'Đã thu GCN'), _o(so, '1_1', 'Hồ sơ GCN/GT'), _o(so, '1_1', 'Phiên GCN/GT')) == ('Đã thu GCN', 'HS1', 'ocr_a')
    assert _o(so, '1_3', 'Đã thu GCN') == 'Không áp dụng' and _o(so, '1_4', 'Hồ sơ GCN/GT') == 'HS 900'  # không đè
    assert _o(so, '1_4', 'Phiên GCN/GT') == 'ocr_cu'                                                  # mã khác: phiên giữ nguyên
    assert _o(so, '1_2', 'Đã thu GCN') == 'Chưa' and not _o(so, '1_2', 'Hồ sơ GCN/GT')                # thửa khác để nguyên
    assert not _o(so, '1_1', 'Đơn ĐKĐĐ') and _o(so, '1_1', 'Đã thu CCCD') == 'Chưa'                   # cột đơn ĐKĐĐ không đụng
    assert list(dia_ban_tam.TRACKING_BACKUP.glob('*.xlsx'))
    n = len(list(dia_ban_tam.TRACKING_BACKUP.glob('*.xlsx')))
    kq = T.mark_collected(so, {'1_1': ('HS1', 'ocr_a')}, dia_ban_tam.TRACKING_BACKUP)               # lần sau: đã đánh dấu, không ghi
    assert kq['da_co'] == ['1_1'] and not kq['danh_dau'] and len(list(dia_ban_tam.TRACKING_BACKUP.glob('*.xlsx'))) == n
    T.mark_collected(so, {'1_1': ('HS1', 'ocr_b')}, dia_ban_tam.TRACKING_BACKUP)                    # cùng mã, phiên mới → cập nhật phiên
    assert (_o(so, '1_1', 'Hồ sơ GCN/GT'), _o(so, '1_1', 'Phiên GCN/GT')) == ('HS1', 'ocr_b')
    kq = T.mark_collected(so, {'1_2': ('CHUACOGIAY_01234_1_2', 'ddk_a')}, dia_ban_tam.TRACKING_BACKUP, kind='ddk')
    assert kq['danh_dau'] == ['1_2']
    assert (_o(so, '1_2', 'Đã thu CCCD'), _o(so, '1_2', 'Đơn ĐKĐĐ'), _o(so, '1_2', 'Phiên ĐKĐĐ'), _o(so, '1_2', 'Đã thu GCN')) == \
        ('Đã thu CCCD', 'CHUACOGIAY_01234_1_2', 'ddk_a', 'Chưa')


def test_danh_dau_tep_ghi_ten_file_va_da_thu_cccd(dia_ban_tam):
    """Người dùng hỏi 09/11/2026: hồ sơ có cả -GCN.pdf và -GT.pdf mà sổ ghi Đã thu CCCD = Chưa, Tên file trống. tep= {khóa: (file GCN,
    file GT)}: ô mã đúng hồ sơ → Tên file GCN / Tên file CCCD điền vào ô trống (không đè), có file GT → Đã thu CCCD; dòng đã đánh dấu từ
    trước (sổ An Đức 140 dòng) chạy lại được điền bù; mã khác trong sổ không ghi; dòng thêm vào HỒ SƠ OCR cũng có; đơn ĐKĐĐ chỉ Tên
    file CCCD."""
    so = _so(dia_ban_tam, '1_1', '1_2', '1_3', '1_4', '1_5')
    _sua_o(so, '1_2', 'Tên file GCN', 'cu.pdf')
    _sua_o(so, '1_4', 'Hồ sơ GCN/GT', 'HS 900')
    tep = {'1_1': ('HS1-GCN.pdf', 'HS1-GT.pdf'), '1_2': ('HS2-GCN.pdf, HS2-GCN thửa 2.pdf', 'HS2-GT.pdf'), '1_3': ('HS3-GCN.pdf', ''),
           '1_4': ('HS4-GCN.pdf', 'HS4-GT.pdf'), '9_9': ('HS9-GCN.pdf', 'HS9-GT.pdf')}
    cap = {k: (f'HS{k[-1]}', 'ocr_a') for k in tep}
    thua = {'9_9': {'V': '9', 'W': '9', 'T': '9', 'U': '9', 'xa_cu': '', 'chu': ['A'], 'dien_tich': 1, 'ma_loai': 'ONT', 'dia_chi': ''}}
    kq = T.mark_collected(so, cap, dia_ban_tam.TRACKING_BACKUP, parcel=thua, file=tep)
    assert kq['danh_dau'] == ['1_1', '1_2', '1_3', '1_4'] and kq['them'] == ['9_9'] and kq['xung_dot'] == [('1_4', 'HS 900', 'HS4')]
    assert (_o(so, '1_1', 'Tên file GCN'), _o(so, '1_1', 'Tên file CCCD'), _o(so, '1_1', 'Đã thu CCCD')) ==         ('HS1-GCN.pdf', 'HS1-GT.pdf', 'Đã thu CCCD')
    assert (_o(so, '1_2', 'Tên file GCN'), _o(so, '1_2', 'Tên file CCCD')) == ('cu.pdf', 'HS2-GT.pdf')           # ô đã có: không đè
    assert (_o(so, '1_3', 'Tên file GCN'), _o(so, '1_3', 'Tên file CCCD'), _o(so, '1_3', 'Đã thu CCCD')) == ('HS3-GCN.pdf', None, 'Chưa')
    assert not _o(so, '1_4', 'Tên file GCN') and _o(so, '1_4', 'Đã thu CCCD') == 'Chưa'                        # mã khác: không ghi file
    assert (_o(so, '1_5', 'Tên file GCN'), _o(so, '1_5', 'Đã thu CCCD')) == (None, 'Chưa')
    rows, _ = tracker_io.load(so, sheet=T.OCR_SHEET)
    assert (rows[0]['Tên file GCN'], rows[0]['Tên file CCCD'], rows[0]['Đã thu CCCD']) == ('HS9-GCN.pdf', 'HS9-GT.pdf', 'Đã thu CCCD')
    kq = T.mark_collected(so, {'1_3': ('HS3', 'ocr_a')}, dia_ban_tam.TRACKING_BACKUP, file={'1_3': ('HS3-GCN.pdf', 'HS3-GT.pdf')})
    assert kq['da_co'] == ['1_3'] and (_o(so, '1_3', 'Tên file CCCD'), _o(so, '1_3', 'Đã thu CCCD')) == ('HS3-GT.pdf', 'Đã thu CCCD')
    kq = T.mark_collected(so, {'1_5': ('CHUACOGIAY_01234_1_5', 'ddk_a')}, dia_ban_tam.TRACKING_BACKUP, kind='ddk',
                           file={'1_5': ('CHUACOGIAY_01234_1_5-GCN.pdf', 'CHUACOGIAY_01234_1_5-GT.pdf')})
    assert kq['danh_dau'] == ['1_5']
    assert (_o(so, '1_5', 'Tên file GCN'), _o(so, '1_5', 'Tên file CCCD'), _o(so, '1_5', 'Đã thu CCCD'), _o(so, '1_5', 'Đã thu GCN')) ==         (None, 'CHUACOGIAY_01234_1_5-GT.pdf', 'Đã thu CCCD', 'Chưa')


def test_buoc5_cap_nhat_so_lay_ten_file_tu_dong_cung_ho_so(dia_ban_tam):
    """update_number gom '_file_gcn' / '_file_gt' theo hồ sơ của thửa: dòng thêm tay (file trống) đứng trước vẫn lấy tên file từ dòng máy
    đọc cùng hồ sơ; dòng đơn ĐKĐĐ lấy file CCCD của đơn."""
    b5 = load_script('5_export_ocr_report.py')
    so = _so(dia_ban_tam, '1_1', '1_2')
    rows = [{'V': '1', 'W': '1', '_ma_ho_so': 'HS1', '_phien': 'ocr_a', '_file_gcn': '', '_file_gt': '', 'H': 'Trần Văn B'},
            {'V': '1', 'W': '1', '_ma_ho_so': 'HS1', '_phien': 'ocr_a', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf', 'H': 'A'},
            {'T': '1', 'U': '2', 'C': 'CHUACOGIAY_01234_1_2', '_loai_ho_so': 'DDK', '_ma_ho_so': 'CHUACOGIAY_01234_1_2', '_phien': 'ddk_a',
             '_file_gcn': 'CHUACOGIAY_01234_1_2-GCN.pdf', '_file_gt': 'CHUACOGIAY_01234_1_2-GT.pdf'}]
    kq, thieu = b5.update_number(rows, so, dia_ban_tam.TRACKING_BACKUP)
    assert kq['danh_dau'] == ['1_1', '1_2'] and not thieu
    assert (_o(so, '1_1', 'Tên file GCN'), _o(so, '1_1', 'Tên file CCCD'), _o(so, '1_1', 'Đã thu CCCD')) ==         ('HS1-GCN.pdf', 'HS1-GT.pdf', 'Đã thu CCCD')
    assert (_o(so, '1_2', 'Tên file GCN'), _o(so, '1_2', 'Tên file CCCD'), _o(so, '1_2', 'Đơn ĐKĐĐ')) ==         (None, 'CHUACOGIAY_01234_1_2-GT.pdf', 'CHUACOGIAY_01234_1_2')


def test_danh_dau_them_thua_gcn_chua_co_va_ghi_chu_khac_biet(dia_ban_tam):
    """Người dùng chốt 06/11/2026: hồ sơ GCN/GT của thửa không có trong sổ (bảng phân loại Bước 1 không có thửa đã cấp GCN) → Bước 5
    thêm dòng (Sheet nguồn "Hồ sơ OCR") và ghi khác biệt vào Ghi chú; thửa có trong sổ mà chủ / diện tích GCN khác → nối Ghi chú.
    Chạy lại không thêm / ghi trùng; Bước 2 chạy lại giữ dòng, không báo "Không còn trong nguồn"."""
    so = _so(dia_ban_tam, '1_1', '1_2', '1_3')
    _sua_o(so, '1_1', 'Ghi chú', 'đã gọi')
    _sua_o(so, '1_3', 'Xã 3 cấp', 'Xã Cẩm Lý')                     # cùng tên chủ nhưng ở xã cũ khác: không kể trong Ghi chú
    thua = {'1_1': {'V': '1', 'W': '1', 'T': '1', 'U': '1', 'xa_cu': '', 'chu': ['Trần Văn B'], 'dien_tich': 120.0, 'ma_loai': 'ODT',
                    'dia_chi': 'TDP X'},
            '232_517': {'V': '232', 'W': '517', 'T': '56', 'U': '517', 'xa_cu': 'Y', 'chu': ['Vũ Văn Phao', 'Nguyễn Văn A'],
                        'dien_tich': 1182.1, 'ma_loai': 'ONT', 'dia_chi': 'Thôn Triệu, xã Đan Hội'}}
    cap = {'1_1': ('HS1', 'ocr_a'), '232_517': ('CP 775321', 'ocr_a')}
    kq = T.mark_collected(so, cap, dia_ban_tam.TRACKING_BACKUP, parcel=thua)
    assert kq['them'] == ['232_517'] and kq['ghi_chu'] == ['1_1'] and kq['danh_dau'] == ['1_1'] and not kq['khong_co'], kq
    wb = openpyxl.load_workbook(so)
    assert wb.sheetnames[:2] == [T.TRACKER_SHEET, T.OCR_SHEET] and wb[T.TRACKER_SHEET].max_row == 4    # dòng thêm: sheet riêng
    ws = wb[T.OCR_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    r = ws.max_row
    assert r == 2 and list(hm) == T.ALL_COLUMNS
    v = {c: ws.cell(r, hm[c]).value for c in hm}
    assert (v['STT'], v['Mã tờ-thửa'], v['Xã 2 cấp'], v['Xã 3 cấp'], v['Số tờ bản đồ'], v['Số thứ tự thửa đất'], v['Số tờ bản đồ (3 cấp)'],
            v['Số thứ tự thửa đất (3 cấp)'], v['Diện tích'], v['Sheet nguồn']) == \
        (1, '232_517', 'Xã X', 'Xã Y', 232, 517, 56, 517, 1182.1, 'Hồ sơ OCR')
    assert (v['Đã thu GCN'], v['Hồ sơ GCN/GT'], v['Phiên GCN/GT'], v['Tình trạng cấp GCN'], v['Xác minh chủ']) == \
        ('Đã thu GCN', 'CP 775321', 'ocr_a', 'Đã cấp', 'Chưa xác minh')
    assert 'không có trong bảng phân loại' in v['Ghi chú'] and 'tờ 56 thửa 517 (Y cũ)' in v['Ghi chú'], v['Ghi chú']
    assert 'chủ Vũ Văn Phao, Nguyễn Văn A, 1182,1 m²' in v['Ghi chú'] and v['Ghi chú'].endswith('Trong sổ, Nguyễn Văn A đứng tên: 1_1 (100 m²), 1_2 (100 m²).')
    assert str(v['Kiểm tra']).startswith('=IF(')
    assert any(_phu(dv.sqref, hm['Xác minh chủ'], r) for dv in ws.data_validations.dataValidation)     # dropdown phủ dòng mới
    assert _o(so, '1_1', 'Ghi chú') == 'đã gọi; GCN HS1: chủ Trần Văn B, 120 m² — khác sổ (sổ ghi chủ Nguyễn Văn A; sổ ghi 100 m²).'
    kq = T.mark_collected(so, cap, dia_ban_tam.TRACKING_BACKUP, parcel=thua)          # chạy lại: không thêm, không ghi chú trùng
    assert not kq['them'] and not kq['ghi_chu'] and sorted(kq['da_co']) == ['1_1', '232_517']
    rows, _ = tracker_io.load(so)
    assert [x['Mã tờ-thửa'] for x in rows] == ['1_1', '1_2', '1_3'] and tracker_io.parcel_sheets(so) == [T.TRACKER_SHEET, T.OCR_SHEET]
    rows, _ = tracker_io.load(so, sheet=T.OCR_SHEET)
    assert [x['Mã tờ-thửa'] for x in rows] == ['232_517'] and tracker_io.certificate_submitted(rows[0])
    df, c, _, _ = T.merge(nguon(('1_1', 'X'), ('1_2', 'X'), ('1_3', 'X')), T.read_existing(so))   # Bước 2 lại, nguồn không có 232_517
    assert [(x['Mã tờ-thửa'], x['Cột']) for x in c] == [('1_3', 'Xã 3 cấp')] and '232_517' in set(df['Mã tờ-thửa'])   # 1_3 do test sửa
    T.write_tracker(df, c, so)                                                      # Bước 2 ghi lại: dòng hồ sơ OCR vẫn ở sheet riêng
    wb = openpyxl.load_workbook(so, read_only=True)
    assert [r[1] for r in wb[T.OCR_SHEET].iter_rows(min_row=2, values_only=True)] == ['232_517']
    assert '232_517' not in [r[1] for r in wb[T.TRACKER_SHEET].iter_rows(min_row=2, values_only=True)]
    wb.close()


def test_buoc2_chuyen_dong_ho_so_ocr_sang_sheet_rieng(dia_ban_tam):
    """Người dùng chốt 06/11/2026: thửa từ hồ sơ OCR chuyển hẳn khỏi THEO DÕI sang sheet HỒ SƠ OCR — sổ ghi chung trước đó (Bước 5
    lúc 14:22) được Bước 2 chạy lại tách ra; STT đánh riêng mỗi sheet, cột Ghi chú / mã hồ sơ giữ nguyên."""
    so = _so(dia_ban_tam, '1_1', '1_2')
    wb = openpyxl.load_workbook(so)
    ws = wb[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    ws.append([{'STT': 3, 'Mã tờ-thửa': '232_517', 'Sheet nguồn': 'Hồ sơ OCR', 'Hồ sơ GCN/GT': 'CP 775321', 'Ghi chú': 'Thêm từ hồ sơ'}
               .get(c) for c in hm])
    wb.save(so)
    df, c, _, _ = T.merge(nguon(('1_1', 'X'), ('1_2', 'X')), T.read_existing(so))
    assert c == []
    T.write_tracker(df, c, so)
    wb = openpyxl.load_workbook(so, read_only=True)
    chinh = [r[:2] for r in wb[T.TRACKER_SHEET].iter_rows(min_row=2, values_only=True)]
    ocr = list(wb[T.OCR_SHEET].iter_rows(min_row=2, values_only=True))
    wb.close()
    hm = {c: i for i, c in enumerate(T.ALL_COLUMNS)}
    assert chinh == [(1, '1_1'), (2, '1_2')]
    assert [(r[0], r[1], r[hm['Hồ sơ GCN/GT']], r[hm['Ghi chú']]) for r in ocr] == [(1, '232_517', 'CP 775321', 'Thêm từ hồ sơ')]


def _phu(sqref, cot, r):
    """Vùng dropdown (sqref) có phủ ô (cột cot, dòng r) không."""
    from openpyxl.worksheet.cell_range import MultiCellRange
    return any(rg.min_col <= cot <= rg.max_col and rg.min_row <= r <= rg.max_row for rg in MultiCellRange(str(sqref)).ranges)


def test_danh_dau_da_thu_so_cau_truc_cu(dia_ban_tam, tmp_path):
    """Sổ còn cấu trúc cũ (chưa có cột Hồ sơ GCN/GT…) → OldRegisterStructure, không ghi; Bước 5 chỉ cảnh báo."""
    from test_tracker_io import _so_cu
    so = _so_cu(tmp_path / 'cu.xlsx', [('1_1', 1, 1, 'Đất ở - Có chủ', '', '')])
    truoc = so.read_bytes()
    with pytest.raises(T.OldRegisterStructure, match='chạy Bước 2 một lần'):
        T.mark_collected(so, {'1_1': ('HS1', 'ocr_a')}, tmp_path / 'sl')
    assert so.read_bytes() == truoc and not (tmp_path / 'sl').exists()


def test_khoa_to_thua():
    b5 = load_script('5_export_ocr_report.py')
    assert b5.key_sheet_parcel('047', 12.0) == '47_12' and b5.key_sheet_parcel('5', '12.0') == '5_12'
    assert b5.key_sheet_parcel('', '12') == '' and b5.key_sheet_parcel(None, '3') == ''


# ---------------------------------------------------------------- Bước 5 gom nhiều thôn
@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def _b5(monkeypatch, capsys, *tham_so):
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)                  # không gọi LibreOffice thật
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', *tham_so])
    capsys.readouterr()
    b5.main()
    return capsys.readouterr().out


def test_buoc5_ca_xa_gom_thon_va_cap_nhat_so(b4, dia_ban_tam, monkeypatch, capsys):
    from ocr import ingest
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    config.save_villages(['An Đức', 'Chợ Sa', 'Tứ Sơn'])
    for thon, ma, vw in (('An Đức', 'HS1', ('5', '12')), ('Chợ Sa', 'HS2', ('', ''))):
        ingest.save_upload([(f'{ma} - GCN.pdf', P(ma + 'g')), (f'{ma} - GT.pdf', P(ma + 't'))], config.ocr_source_folder(thon))
        _chay(b4, monkeypatch, capsys, '--don-vi', thon)
        td = config.batch_folder(config.ocr_session_of(thon))
        review.update_review(td['REVIEW'], {i: {'_trang_thai': review.STATUS_DONE, 'V': vw[0], 'W': vw[1], **({} if vw[0] else {'T': '', 'U': ''})}
                                             for i in _bang(td['REVIEW'])})        # Chợ Sa: không V/W, không T/U để suy
    so = _so(dia_ban_tam, '5_12', '5_13')
    out = _b5(monkeypatch, capsys, '--ca-xa')
    assert 'Thôn chưa có phiên OCR xong, không có trong báo cáo: Tứ Sơn' in out and 'BIEU 01 2 dòng' in out, out[-2500:]
    bc = list(config.date_folder(config.OCR_REPORT_DIR).glob('BaoCao_ThuThap_OCR_p_*.xlsx'))     # mỗi ngày một thư mục (18/11/2026)
    assert len(bc) == 1 and config.report_file(config.OCR_REPORT_DIR) == bc, list(config.OCR_REPORT_DIR.rglob('*'))
    kiem = json.loads(next((config.OCR_REPORT_DIR / 'log').glob('*_kiem.json')).read_text(encoding='utf-8'))
    assert kiem['phien'] == ['ocr_an_duc', 'ocr_cho_sa'] and kiem['thon_chua_xong'] == ['Tứ Sơn']
    assert kiem['cap_nhat_so']['danh_dau'] == 1 and kiem['cap_nhat_so']['thieu_vw'] == 1, kiem['cap_nhat_so']
    assert 'Đánh dấu 1 thửa "Đã thu GCN"' in out and '1 dòng không có Số tờ / Số thửa BĐĐC (V/W)' in out and 'HS2' in out, out[-2500:]
    assert '      ↳ HS2 (HS2#1)' in out, out[-2500:]                     # danh sách đủ, một dòng ↳ / mục (khung log thu gọn)
    assert _o(so, '5_12', 'Đã thu GCN') == 'Đã thu GCN' and _o(so, '5_12', 'Hồ sơ GCN/GT') == 'HS1'
    assert _o(so, '5_12', 'Phiên GCN/GT') == 'ocr_an_duc'                           # báo cáo gom: phiên của đúng thôn
    assert _o(so, '5_13', 'Đã thu GCN') == 'Chưa'
    ws = openpyxl.load_workbook(bc[0])['DoiChieu']
    assert any(isinstance(c, str) and c.startswith('Thôn: Chợ Sa') for r in ws.iter_rows(values_only=True) for c in r)

    _sua_o(so, '5_12', 'Đã thu GCN', 'Chưa')                                        # --khong-cap-nhat-so: sổ không đổi
    out = _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--khong-cap-nhat-so')
    assert 'bỏ qua cập nhật sổ (--khong-cap-nhat-so)' in out and _o(so, '5_12', 'Đã thu GCN') == 'Chưa'
    assert list(config.batch_folder('ocr_an_duc')['REPORT'].glob('BaoCao_ThuThap_OCR_an_duc_*.xlsx'))   # một phiên: báo cáo của thôn


def test_buoc5_cap_nhat_so_liet_ke_du(dia_ban_tam, capsys):
    """Người dùng yêu cầu 02/11/2026: log [5] liệt kê ĐỦ mã tờ-thửa không có trong sổ (không cắt '…' sau 10 mã), kèm hồ sơ, sắp theo
    số tờ / số thửa; mỗi mục một dòng '↳'. Từ 06/11/2026 các thửa GCN/GT đó được thêm vào sổ — danh sách đủ ở dòng "Thêm N thửa"."""
    b5 = load_script('5_export_ocr_report.py')
    _so(dia_ban_tam, '1_1')
    rows = [{'V': '1', 'W': '1', '_ma_ho_so': 'HS0'}] + [{'V': '246', 'W': str(n), '_ma_ho_so': f'HS{n}'} for n in range(20, 0, -1)]
    rows.append({'V': '246', 'W': '3', '_ma_ho_so': 'HS3b'})
    capsys.readouterr()
    kq = b5._update_number(rows, False)
    out = capsys.readouterr().out
    assert kq['them'] == 20 and kq['khong_co'] == 0 and '✓ Thêm 20 thửa có hồ sơ GCN/GT' in out and '…' not in out, out
    ds = [ln.strip() for ln in out.splitlines() if ln.strip().startswith('↳')]
    assert len(ds) == 20 and ds[0] == '↳ 246_1 — HS1' and ds[2] == '↳ 246_3 — HS3, HS3b' and ds[-1] == '↳ 246_20 — HS20', ds


def test_buoc5_ca_xa_khong_co_thon(dia_ban_tam, monkeypatch, capsys):
    with pytest.raises(SystemExit, match='chưa có danh sách thôn'):
        _b5(monkeypatch, capsys, '--ca-xa')
    config.save_villages(['An Đức'])
    with pytest.raises(SystemExit, match='chưa thôn nào OCR xong'):
        _b5(monkeypatch, capsys, '--ca-xa')


def test_buoc5_ca_xa_kem_ddk(dia_ban_tam, monkeypatch, capsys):
    """--kem-ddk (14/11/2026): --ca-xa gom thêm phiên đơn ĐKĐĐ ddk_<thôn> đã xong; chỉ đi với --ca-xa."""
    config.save_villages(['An Đức', 'Chợ Sa'])
    for ph in ('ocr_an_duc', 'ocr_cho_sa', 'ddk_cho_sa'):
        td = config.batch_folder(ph)
        td['BATCH'].mkdir(parents=True)
        td['SUMMARY'].write_text('{}', encoding='utf-8')
    b5 = load_script('5_export_ocr_report.py')
    assert b5.session_case_commune() == (['ocr_an_duc', 'ocr_cho_sa'], [])
    assert b5.session_case_commune(attached_dkdd=True) == (['ocr_an_duc', 'ocr_cho_sa', 'ddk_cho_sa'], [])
    with pytest.raises(SystemExit):
        _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--kem-ddk')
    assert '--kem-ddk chỉ đi với --ca-xa' in capsys.readouterr().err


# ---------------------------------------------------------------- dia_ban.json: mã xã (05/11/2026)
