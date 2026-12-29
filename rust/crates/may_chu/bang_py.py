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
    _, review = RS.loi()
    tio, T = TD.loi()
    cfg = TN.loi()[0]
    ly_do = TN.mod('goi_y_ma').TEN_LY_DO
    ra = ['//! Sinh bằng bang_py.py từ mã Python — không sửa tay.', '']

    def hang(ten, kieu, gt):
        ra.append(f'pub const {ten}: {kieu} = {gt};')

    def cap(ten, d):
        hang(ten, '&[(&str, &str)]', _cap(d.items() if isinstance(d, dict) else d))

    def chu(ten, ds):
        hang(ten, '&[&str]', _ds(map(_chu, ds)))
    # nhật ký (trung_tam/nhat_ky_xem.py), lịch sử (trung_tam/lich_su_doc.py)
    cap('TEN_HANH_DONG', NKX.TEN_HANH_DONG)
    cap('TEN_DOI_TUONG', NKX.TEN_DOI_TUONG)
    cap('NHAT_KY_BANG_CUA', NKX.BANG_CUA)
    cap('TEN_O', NKX.TEN_O)
    cap('TEN_NGUON', NKX.TEN_NGUON)
    cap('TEN_VIEC_LICH_SU', NKX.TEN_VIEC)
    from trung_tam import nhat_ky as NK
    hang('KHOA_XEM_GIAY_TO', '&str', _chu(NK.KHOA_XEM))
    hang('CAU_XEM_GIAY_TO', '&str', _chu(NK.CAU_XEM))
    from ocr import validate as VAL
    chu('NGUON_GOC_DANH_SACH', VAL.NGUON_GOC_DANH_SACH)
    chu('DAT_O', VAL.DAT_O)
    hang('COT_EXCEL_NHAT_KY', '&[(&str, i64)]', _ds(f'({_chu(t)}, {r})' for t, r in NKX.COT_EXCEL))
    cap('COT_RA_SOAT', review.DATA_COLUMNS)
    chu('COT_NGAY', sorted(review.DATE_COLS))
    chu('COT_SO', sorted(review.NUM_COLS))
    cap('TEN_RA_SOAT', LSD.TEN_RA_SOAT)
    hang('LICH_SU_AN', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, sorted(v)), 2)})' for k, v in LSD.HIDDEN_CELLS.items()))
    cap('TEN_DON', LSD.APPLICATION_LABELS)
    hang('CHU_DON', '&[(&str, &[(&str, &str)])]',
         _ds(f'({_chu(k)}, {_ds((f"({_chu(a)}, {_chu(b)})" for a, b in v.items()), 2)})' for k, v in LSD.APPLICATION_VALUE_LABELS.items()))
    cap('TEN_KHOA_DON', LSD.APPLICATION_FIELD_LABELS)
    # sổ theo dõi (scripts/2_gcn_tracker.py, ui/core/tracker_io.py)
    chu('SO_COT', T.ALL_COLUMNS)
    chu('SO_COT_VANG', T.MANUAL_COLUMNS)
    hang('SO_LUA_CHON', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, v), 2)})' for k, v in T.DROPDOWNS.items()))
    chu('SO_AN_SAN', tio.AN_MAC_DINH)
    chu('SO_LOC_NOP', tio.LOC_NOP)
    chu('SO_COT_MO', tio.COT_MO_HO_SO)
    chu('SO_COT_KIEM_TRA', tio.COT_KIEM_TRA)
    cap('SO_TAB', [(t, tio.TEN_SHEET.get(t, t)) for t in T.CAC_SHEET_THUA])
    cap('SO_CHUA_GAN', [(t, TT.chua_gan(t)) for t in TT.THEO])
    # tiếp nhận, máy thợ, quản trị địa bàn
    cap('TN_TEN_TRANG_THAI', TN.TEN_TRANG_THAI)
    cap('TN_TEN_LY_DO', ly_do)
    hang('TN_LOI_MA', '&str', _chu(TN.loi()[3].LOI_MA))
    tp = TN.mod('tripod')
    cap('TRIPOD_CAU', [(k, getattr(tp, k)) for k in ('CAU_CHUA_CO', 'CAU_DANG_CHUP', 'CAU_HET_HAN', 'CAU_KHONG_TRA_LOI', 'CAU_BI_THAY')])
    hang('START_WORKER_COMMAND', '&str', _chu(MT.START_WORKER_COMMAND))
    hang('CAU_BAT_MAY_THO', '&str', _chu(MT.START_WORKER_MESSAGE))
    cap('TEN_TINH_CHUAN', cfg.TEN_TINH_CHUAN)
    cap('QUY_DOI_TO', {k: json.dumps(v, ensure_ascii=False) for k, v in cfg.QUY_DOI_TO.items()})
    hang('DIA_CHI_XA_CU', '&[(&str, &[&str])]', _ds(f'({_chu(k)}, {_ds(map(_chu, v.get("xa_cu") or []), 2)})' for k, v in cfg.DIA_CHI_2_CAP.items()))
    cap('DIA_CHI_2_CAP', {k: json.dumps(v, ensure_ascii=False) for k, v in cfg.DIA_CHI_2_CAP.items()})
    hang('CAU_HINH_APP_PHIEN_BAN', 'i64', str(cfg.CAU_HINH_APP_PHIEN_BAN))
    # tìm toàn cục của bảng lệnh Ctrl K (trung_tam/tim.py): nhóm, nhãn trạng thái, lớp chữ có dấu của từng chữ không dấu (dựng từ
    # config.khong_dau), mẫu dấu rời, đường JSON tờ / thửa trên đơn
    from trung_tam import tim as TIM
    hang('TIM_SO_MOI_NHOM', 'i64', str(TIM.SO_MOI_NHOM))
    chu('TIM_NHOM', TIM.NHOM)
    cap('TIM_TT_TIEP_NHAN', TIM.TT_TIEP_NHAN)
    cap('TIM_TT_DON', TIM.TT_DON)
    cap('TIM_BO_DAU', TIM.bang_bo_dau())
    hang('TIM_DAU_ROI', '&str', _chu(TIM._COMBINING_MARKS))
    hang('TIM_DUONG_THUA', '&str', _chu(str(TIM._PARCEL_JSONPATH)))
    # kiểm trùng xuyên trang (trung_tam/kiem_trung.py): nhóm, hạn câu SQL, khóa JSON chứa số CCCD trên đơn
    from trung_tam import kiem_trung as KT
    chu('KT_NHOM', KT.NHOM)
    hang('KT_HAN_TRUY_VAN', '&str', _chu(KT.HAN_TRUY_VAN))
    chu('KT_KHOA_CCCD', KT._KHOA_CCCD)
    # trang Hỏi đáp của bản web (ui/core/huong_dan.py, routers/hoi_dap.py): câu không phải của quản trị kèm chữ để tìm đã bỏ dấu (_strip_diacritics
    # của câu hỏi + trả lời); thân Hướng dẫn chi tiết viết sẵn như JSONResponse
    from core import huong_dan as HD
    hang('HD_MO_DAU', '&str', _chu(HD.WEB_FAQ_INTRO))
    chu('HD_NHOM', HD.FAQ_GROUPS)
    hang('HD_CAU', '&[(&str, &str, &str, &str)]',
         _ds(f'({_chu(n)}, {_chu(q)}, {_chu(a)}, {_chu(HD._strip_diacritics(q + " " + a))})' for n, q, a in HD.search_web_faq('')))
    hang('HD_HUONG_DAN', '&str', _chu(json.dumps({'muc': HD.web_sections()}, ensure_ascii=False, separators=(',', ':'))))
    # phiếu kê thửa của trang Nhập đơn (ui/core/phieu_ke_thua.py): chữ và kích thước của phiếu trắng để in
    from core import phieu_ke_thua as PK
    hang('PHIEU_TIEU_DE', '&str', _chu(PK.TIEU_DE))
    chu('PHIEU_COT', PK.COT)
    hang('PHIEU_RONG_MM', '&[i64]', _ds(map(str, PK.RONG_MM)))
    for k in ('CAO_DONG_MM', 'CO_CHU', 'SO_DONG_TRANG_DAU', 'SO_DONG_TRANG_SAU', 'SO_TRANG_TOI_DA', 'SO_TRANG_MAC_DINH'):
        hang(f'PHIEU_{k}', 'i64', str(getattr(PK, k)))
    hang('PHIEU_CHO_TEN', '&str', _chu(PK.CHO_TEN))
    hang('PHIEU_LOI_DAN', '&str', _chu(PK.LOI_DAN))
    # phiên đơn của trang Nhập đơn trên bản web (scripts/may_chu/don.py KhoDon, routers/nhap_DON.DIR_NAME_DON_WEB)
    from trung_tam.routers import nhap_don as ND
    DON = TN.mod('don')
    chu('DON_LOAI_ANH', DON.LOAI)
    hang('DON_THU_MUC_WEB', '&str', _chu(ND.THU_MUC_DON_WEB))
    hang('DON_THU_MUC', '&str', _chu(DON.DIR_NAME))
    hang('DON_GIU_GIO', 'u64', str(DON.GIU_GIO))
    cap('DON_TEP', DON.FILE_NAMES)
    # mở đơn đã lưu để sửa (routers/nhap_don.mo_da_luu)
    cap('DON_ANH_DA_LUU', ND.ANH_DA_LUU)
    hang('DON_CAU_DA_CHUYEN', '&str', _chu(ND.CAU_DA_CHUYEN))
    # Lưu vào hồ sơ đơn ĐKĐĐ (routers/nhap_don.luu_ho_so, core/don_phien)
    from core import don_phien as DP
    hang('DON_CAU_DA_CHUYEN_HS', '&str', _chu(ND.CAU_DA_CHUYEN_HS))
    hang('DON_GHI_CHU_NHAP_DON', '&str', _chu(DP.GHI_CHU_NHAP_DON))
    hang('DON_NGUON_NHAP_DON', '&str', _chu(DP.NGUON))
    # in PDF của trang Nhập đơn bằng Chromium (core/don_dang_ky.pdf_from_html, routers/nhap_don._pdf)
    from core import don_dang_ky as DD
    chu('PDF_TRINH_DUYET', DD.BROWSER_PATHS)
    hang('PDF_CHO_GHI_GIAY', 'u64', str(DD.PDF_WRITE_WAIT_SECONDS))
    hang('PDF_CUNG_LUC', 'usize', str(ND.PDF_CUNG_LUC))
    hang('PDF_CHO_GIAY', 'u64', str(ND.PDF_CHO_GIAY))
    return '\n'.join(ra) + '\n'


if __name__ == '__main__':
    TEP.write_text(noi_dung(), encoding='utf-8', newline='\n')
