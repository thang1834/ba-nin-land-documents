"""Ghi src/bang_py.rs: các bảng hằng (tên việc, tên cột, câu) mà tuyến Rust lấy nguyên từ mã Python. Đổi bảng ở Python rồi chạy lại:

    python -X utf8 rust/crates/may_chu/bang_py.py

tests/may_chu_trung_tam/test_cua_rust.py báo khi file sinh ra cũ."""

import json
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[3]
TEP = Path(__file__).with_name('src') / 'bang_py.rs'


def _chu(v):
    return json.dumps(v, ensure_ascii=False)


def _ds(ds, sau=1):
    le = '    ' * sau
    return '&[\n' + ''.join(f'{le}{x},\n' for x in ds) + '    ' * (sau - 1) + ']'


def _cap(d):
    return _ds(f'({_chu(k)}, {_chu(v)})' for k, v in d)


def noi_dung():
    for t in ('', 'scripts', 'ui'):
        if str(GOC / t) not in sys.path:
            sys.path.insert(0, str(GOC / t))
    from trung_tam import lich_su_doc as LSD
    from trung_tam import may_tho as MT
    from trung_tam import nhat_ky_xem as NKX
    from trung_tam import ra_soat as RS
    from trung_tam import theo_doi as TD
    from trung_tam import theo_doi_thon as TT
    from trung_tam import tiep_nhan as TN
    _, review = RS.error()
    tio, T = TD.error()
    cfg = TN.error()[0]
    ly_do = TN.mod('goi_y_ma').REASON_NAME
    ra = ['//! Sinh bằng bang_py.py từ mã Python — không sửa tay.', '']

    def hang(ten, kieu, gt):
        ra.append(f'pub const {ten}: {kieu} = {gt};')

    def cap(ten, d):
        hang(ten, '&[(&str, &str)]', _cap(d.items() if isinstance(d, dict) else d))

    def chu(ten, ds):
        hang(ten, '&[&str]', _ds(map(_chu, ds)))
    # nhật ký (trung_tam/nhat_ky_xem.py), lịch sử (trung_tam/lich_su_doc.py)
    cap('TEN_HANH_DONG', NKX.ACTION_NAME)
    cap('TEN_DOI_TUONG', NKX.OBJECT_NAME)
    cap('NHAT_KY_BANG_CUA', NKX.TABLE_OF)
    cap('TEN_O', NKX.CELL_NAME)
    cap('TEN_NGUON', NKX.SOURCE_NAME)
    cap('TEN_VIEC_LICH_SU', NKX.JOB_NAME)
    from trung_tam import nhat_ky as NK
    hang('KHOA_XEM_GIAY_TO', '&str', _chu(NK.KEY_VIEW))
    hang('CAU_XEM_GIAY_TO', '&str', _chu(NK.MESSAGE_VIEW))
    from ocr import validate as VAL
    chu('NGUON_GOC_DANH_SACH', VAL.ORIGIN_LIST)
    chu('DAT_O', VAL.RESIDENTIAL_LAND)
    hang('COT_EXCEL_NHAT_KY', '&[(&str, i64)]', _ds(f'({_chu(t)}, {r})' for t, r in NKX.EXCEL_COLUMN))
    cap('COT_RA_SOAT', review.DATA_COLUMNS)
    chu('COLUMN_DATE', sorted(review.DATE_COLS))
    chu('COT_SO', sorted(review.NUM_COLS))
    cap('TEN_RA_SOAT', LSD.NAME_REVIEW)
    hang('LICH_SU_AN', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, sorted(v)), 2)})' for k, v in LSD.HIDDEN_CELLS.items()))
    cap('TEN_DON', LSD.APPLICATION_LABELS)
    hang('CHU_DON', '&[(&str, &[(&str, &str)])]',
         _ds(f'({_chu(k)}, {_ds((f"({_chu(a)}, {_chu(b)})" for a, b in v.items()), 2)})' for k, v in LSD.APPLICATION_VALUE_LABELS.items()))
    cap('TEN_KHOA_DON', LSD.APPLICATION_FIELD_LABELS)
    # sổ theo dõi (scripts/2_gcn_tracker.py, ui/core/tracker_io.py)
    chu('SO_COT', T.ALL_COLUMNS)
    chu('SO_COT_VANG', T.MANUAL_COLUMNS)
    hang('SO_LUA_CHON', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, v), 2)})' for k, v in T.DROPDOWNS.items()))
    chu('SO_AN_SAN', tio.DEFAULT_HIDDEN_COLUMNS)
    chu('SO_LOC_NOP', tio.SUBMISSION_FILTERS)
    chu('SO_COT_MO', tio.OPEN_RECORD_COLUMNS)
    chu('SO_COT_KIEM_TRA', tio.CHECK_COLUMNS)
    cap('SO_TAB', [(t, tio.SHEET_LABELS.get(t, t)) for t in T.SHEETS_PARCEL])
    cap('SO_CHUA_GAN', [(t, TT.unassigned(t)) for t in TT.FIELDS])
    # tiếp nhận, máy thợ, quản trị địa bàn
    cap('TN_TEN_TRANG_THAI', TN.STATUS_NAME)
    cap('TN_TEN_LY_DO', ly_do)
    hang('TN_LOI_MA', '&str', _chu(TN.error()[3].ERROR_CODE))
    tp = TN.mod('tripod')
    cap('TRIPOD_CAU', [(k, getattr(tp, k)) for k in ('SENTENCE_MISSING', 'SENTENCE_CAPTURING', 'SENTENCE_EXPIRED', 'SENTENCE_NO_CHECK_ERROR', 'SENTENCE_PASSIVE_REPLACE')])
    hang('START_WORKER_COMMAND', '&str', _chu(MT.START_WORKER_COMMAND))
    hang('CAU_BAT_MAY_THO', '&str', _chu(MT.START_WORKER_MESSAGE))
    cap('STANDARD_PROVINCE_NAME', cfg.STANDARD_PROVINCE_NAME)
    cap('SHEET_CONVERSION', {k: json.dumps(v, ensure_ascii=False) for k, v in cfg.SHEET_CONVERSION.items()})
    hang('DIA_CHI_XA_CU', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, v.get("xa_cu") or []), 2)})' for k, v in cfg.ADDRESS_2_LEVEL.items()))
    cap('ADDRESS_2_LEVEL', {k: json.dumps(v, ensure_ascii=False) for k, v in cfg.ADDRESS_2_LEVEL.items()})
    hang('APP_CONFIG_VERSION', 'i64', str(cfg.APP_CONFIG_VERSION))
    # tìm toàn cục của bảng lệnh Ctrl K (trung_tam/tim.py): nhóm, nhãn trạng thái, lớp chữ có dấu của từng chữ không dấu (dựng từ
    # config.unaccented), mẫu dấu rời, đường JSON tờ / thửa trên đơn
    from trung_tam import tim as TIM
    hang('TIM_SO_MOI_NHOM', 'i64', str(TIM.PER_GROUP))
    chu('TIM_NHOM', TIM.GROUP)
    cap('TIM_TT_TIEP_NHAN', TIM.INTAKE_STATUS)
    cap('TIM_TT_DON', TIM.FORM_STATUS)
    cap('TIM_BO_DAU', TIM.unaccented_table())
    hang('TIM_DAU_ROI', '&str', _chu(TIM._COMBINING_MARKS))
    hang('TIM_DUONG_THUA', '&str', _chu(str(TIM._PARCEL_JSONPATH)))
    # kiểm trùng xuyên trang (trung_tam/check_center.py): nhóm, hạn câu SQL, khóa JSON chứa số CCCD trên đơn
    from trung_tam import kiem_trung as KT
    chu('KT_NHOM', KT.GROUP)
    hang('KT_HAN_TRUY_VAN', '&str', _chu(KT.QUERY_LIMIT))
    chu('KT_KHOA_CCCD', KT._KEY_CCCD)
    # phiếu kê thửa của trang Nhập đơn (ui/core/phieu_ke_thua.py): chữ và kích thước của phiếu trắng để in
    from core import phieu_ke_thua as PK
    hang('PHIEU_TIEU_DE', '&str', _chu(PK.TITLE))
    chu('PHIEU_COT', PK.COLUMNS)
    hang('PHIEU_RONG_MM', '&[i64]', _ds(map(str, PK.COLUMN_WIDTHS_MM)))
    for generated, value in (('PHIEU_CAO_DONG_MM', PK.ROW_HEIGHT_MM), ('PHIEU_CO_CHU', PK.FONT_SIZE),
                             ('PHIEU_SO_DONG_TRANG_DAU', PK.FIRST_PAGE_ROWS), ('PHIEU_SO_DONG_TRANG_SAU', PK.LATER_PAGE_ROWS),
                             ('PHIEU_SO_TRANG_TOI_DA', PK.MAX_PAGES), ('PHIEU_SO_TRANG_MAC_DINH', PK.DEFAULT_PAGES)):
        hang(generated, 'i64', str(value))
    hang('PHIEU_CHO_TEN', '&str', _chu(PK.NAME_BLANK))
    hang('PHIEU_LOI_DAN', '&str', _chu(PK.INSTRUCTIONS))
    # phiên đơn của trang Nhập đơn trên bản web (scripts/may_chu/don.py KhoDon, routers/nhap_DON.DIR_NAME_DON_WEB)
    from trung_tam.routers import nhap_don as ND
    DON = TN.mod('don')
    chu('DON_LOAI_ANH', DON.KIND)
    hang('DON_THU_MUC_WEB', '&str', _chu(ND.WEB_FORM_DIR))
    hang('DON_THU_MUC', '&str', _chu(DON.DIR_NAME))
    hang('DON_GIU_GIO', 'u64', str(DON.KEEP_HOUR))
    cap('DON_TEP', DON.FILE_NAMES)
    # mở đơn đã lưu để sửa (routers/nhap_don.mo_da_luu)
    cap('DON_ANH_DA_LUU', ND.SAVED_IMAGE_COLUMNS)
    hang('DON_CAU_DA_CHUYEN', '&str', _chu(ND.TRANSFERRED_NOTE))
    # Lưu vào hồ sơ đơn ĐKĐĐ (routers/nhap_don.luu_ho_so, core/don_phien)
    from core import don_phien as DP
    hang('DON_CAU_DA_CHUYEN_HS', '&str', _chu(ND.ALREADY_IN_OCR_MESSAGE))
    hang('DON_GHI_CHU_NHAP_DON', '&str', _chu(DP.TYPED_FORM_NOTE))
    hang('DON_NGUON_NHAP_DON', '&str', _chu(DP.SOURCE))
    # in PDF của trang Nhập đơn bằng Chromium (core/don_dang_ky.pdf_from_html, routers/nhap_don._html_to_pdf)
    from core import don_dang_ky as DD
    chu('PDF_TRINH_DUYET', DD.BROWSER_PATHS)
    hang('PDF_CHO_GHI_GIAY', 'u64', str(DD.PDF_WRITE_WAIT_SECONDS))
    hang('PDF_CUNG_LUC', 'usize', str(ND.MAX_CONCURRENT_PDF))
    hang('PDF_CHO_GIAY', 'u64', str(ND.PDF_WAIT_SECONDS))
    return '\n'.join(ra) + '\n'


if __name__ == '__main__':
    TEP.write_text(noi_dung(), encoding='utf-8', newline='\n')
