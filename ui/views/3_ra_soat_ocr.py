"""Trang Rà soát OCR: xem từng dòng người–thửa cạnh ảnh trang (khung ảnh core/image_viewer: phóng, kéo, ◀ ▶, toàn màn hình),
sửa giá trị, đặt trạng thái, lưu vào ra_soat.xlsx. Logic thuần Python ở core/ra_soat.py.
Chế độ kho Drive (KHO_BACKEND=drive): phiên và bảng (Google Sheet) liệt kê từ kho, ảnh trang + JSON hồ sơ tải vào bộ nhớ (không ghi
đĩa), lưu thẳng lên Sheet kèm giá trị lúc nạp — ô người khác vừa sửa không bị đè mà báo trùng ngay trên form.
Form nạp lại (khóa widget đổi) chỉ khi chính người kiểm Lưu, ＋ Thêm dòng chép hay bấm ↻ Đọc lại (bộ đếm rs_nap) — người khác sửa bảng, Excel ghi
file không làm mất ô đang gõ; thay đổi so với dòng lúc vẽ form (rs_goc), không so với bản vừa nạp lại."""

import html
from datetime import date
from pathlib import Path

import streamlit as st

from core import image_viewer, images, paths, ra_soat, so_nen, thong_bao
from core.runner import get_runner
from kho.loi import KhoLoi
from ocr import review
from trang import nhung

KHO = ra_soat.tren_kho()
# Ghi sổ theo dõi ở nền sau mỗi lần lưu Đã kiểm / Loại bỏ (09/11/2026, người dùng chốt: không chờ Bước 5; core/so_nen gom nhịp rồi chạy
# Bước 5 --chi-cap-nhat-so): chỉ chế độ máy (Bước 5 trên kho chưa đánh dấu sổ) và địa bàn đã có sổ theo dõi
SO_NEN = not KHO and bool(paths.config.THEO_DOI_PATH) and Path(paths.config.THEO_DOI_PATH).exists()
CANH_BAO = 'rs_canh_bao'                       # cảnh báo lớp bảng của lần Lưu / ＋ trước trên kho (dòng khác bị ghi nhầm…)
if flash := st.session_state.pop('ra_soat_flash', None):
    st.toast(flash, icon=':material/check_circle:')
for _c in st.session_state.get(CANH_BAO, []):  # bền qua st.rerun() tới lần Lưu / ＋ / ↻ Đọc lại sau (như BAO của Sổ theo dõi)
    st.warning(_c)


def _dung_vi_loi_kho(e, cai='kho Drive'):
    """Lỗi kho (mất mạng, hết hạn đăng nhập…) lúc đọc: một câu có cách xử lý rồi dừng trang, không traceback."""
    st.error(f'Không đọc được {cai}: {thong_bao.cau_loi(e)} — kiểm mạng rồi bấm ↻ Đọc lại hoặc tải lại trang (F5); hết hạn '
             'đăng nhập thì bấm "Đăng nhập lại" ở thanh bên.')
    st.stop()


if KHO:
    from core import kho_ui
    from kho.bang import BangRef
    from kho.kho import Kho as _Kho

    @st.cache_resource(show_spinner='Đang kết nối kho Drive…', ttl=1800)
    def _ket_noi_theo(moc, lop_kho):
        """moc = mốc đăng nhập (kho_ui.moc_dang_nhap): đăng xuất / đổi Gmail / đăng nhập lại → kết nối mới. lop_kho = id(lớp Kho đang
        nạp): sửa code + F5 (core/nap_lai gỡ gói kho) → kết nối mới, TepKho cùng lớp với module vừa nạp — không thì _phien_kho
        (cache_data) không pickle được TepKho của lớp cũ và trang vỡ (như 5_ban_do.py)."""
        return ra_soat.ket_noi_kho()

    def _ket_noi():
        return _ket_noi_theo(kho_ui.moc_dang_nhap(), id(_Kho))

    @st.cache_data(ttl=60, show_spinner='Đang liệt kê phiên trên kho…')
    def _phien_kho(dia_ban, moc):
        return ra_soat.phien_kho(_ket_noi()[0], dia_ban)

    try:
        k, b = _ket_noi()
        phien = dict(_phien_kho(paths.config.DIA_BAN, kho_ui.moc_dang_nhap()))
    except KhoLoi as e:
        _dung_vi_loi_kho(e)
    batches = [(m, True) for m in phien]
else:
    batches = paths.list_batches()
if not batches:
    st.warning(f'Chưa có phiên nào ở `{paths.config.DOT_DIR}` — chép thư mục phiên (`dot/<mã phiên>/` của máy chạy Bước 4) vào đây rồi '
               'tải lại trang (F5).' if paths.config.CHI_RA_SOAT else      # bản chỉ Rà soát OCR: không có trang Chạy bước OCR
               'Chưa có phiên Bước 4 nào' + (' có bảng rà soát trên kho' if KHO else '') + '. Chạy Bước 4 ở trang Chạy bước OCR.')
    st.stop()
# Gọn phía trên để form + ảnh nằm trọn một màn: bớt đệm trên của trang, khoảng cách khối, vấn đề dạng chip. Khung form cao bằng khung
# ảnh: khung ảnh tự cao vừa cửa sổ và ghi chiều cao vào biến --rs-cao (image_viewer bien_cao); lớp bọc khung form (Streamlit đặt cao
# bằng flex-basis H) theo biến đó. Cột form rộng theo --rs-trai (kéo khe giữa hai cột — ra_soat.BO_CUC_JS; chưa kéo: 40 %), khe có
# vạch nắm và con trỏ ↔; html.rs-doi (nút ⇄) đổi bên bằng row-reverse — thứ tự DOM (và phím Tab) giữ form trước
# Thanh trạng thái thẳng hàng với nút biểu tượng: bỏ margin-bottom −1rem của khối markdown chứa nó (khung tính thấp hơn 16 px nên căn
# giữa lệch) và ẩn ô chứa script của st.html (cao 0 nhưng thêm khoảng cách khối) — script đã chạy, ẩn không ảnh hưởng.
# Ô chọn của form: ô chữ bên trong thấp 30 px trong khung 40 px — canh giữa dọc (role=group), không thì mã loại đất lệch lên trên (03/11/2026)
# Trạng thái rà soát (radio key _tt_…) vẽ thành ba ô đều nhau rộng hết hàng, cao 40 px như ô nhập, bỏ vòng tròn; ô đang chọn tô đặc
# xám (Chưa kiểm) / xanh (Đã kiểm) / đỏ (Loại bỏ), chữ trắng — thứ tự review.STATUSES (04/11/2026; bản thanh xám nhỏ 03/11 người dùng không chọn)
st.markdown("""<style>
[data-testid="stMainBlockContainer"].block-container { padding-top: 1.2rem; padding-bottom: .5rem; }
div[data-testid="stLayoutWrapper"]:has(> [class*="st-key-rs_khung_form"]) { flex: 0 0 var(--rs-cao, 620px) !important;
    height: var(--rs-cao, 620px) !important; }
div[data-testid="stVerticalBlock"] { gap: .55rem; }
.vd-chips { margin: 0 0 calc(1rem + 6px); }
[class*="st-key-rs_khung_form"] [data-testid^="stBaseButton"] kbd { display: none; }
[class*="st-key-rs_khung_form"] [data-testid="stForm"] { padding: 10px 12px; }
[class*="st-key-rs_khung_form"] [data-testid="stWidgetLabel"] { min-height: 0; margin-bottom: 2px; }
[class*="st-key-rs_khung_form"] [data-testid="stWidgetLabel"] p { font-size: 13px; line-height: 1.3; }
[class*="st-key-rs_khung_form"] [data-testid="stTextInputField"] { padding-top: 5px; padding-bottom: 5px; }
[class*="st-key-rs_khung_form"] [data-testid="stSelectbox"] input { height: 30px; }
[class*="st-key-rs_khung_form"] [data-testid="stSelectbox"] [role="group"] { align-items: center; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0;
    border: 1px solid #dbe3ef; border-radius: 8px; overflow: hidden; background: #f3f6fb; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] > div { min-width: 0; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] > div + div { border-left: 1px solid #dbe3ef; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"] { display: flex; justify-content: center; align-items: center; width: 100%;
    height: 38px; margin: 0; padding: 0 8px; cursor: pointer; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"]:hover { background: #e6ebf3; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"][data-focus-visible="true"] { outline: 2px solid #1d4ed8; outline-offset: -2px; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"] > div > div:first-child { display: none; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"] p { display: flex; align-items: center; gap: 6px; font-size: 14px; color: #4b5563;
    white-space: nowrap; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"] [data-testid="stIconMaterial"], [class*="st-key-_tt_"] [data-testid="stRadioOption"] [role="img"] {
    font-size: 18px; }
[class*="st-key-_tt_"] [data-testid="stRadioOption"][data-selected="true"] p { color: #fff; font-weight: 600; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"][data-selected="true"] { background: #64748b; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"][data-selected="true"] { background: #16a34a; }
[class*="st-key-_tt_"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"][data-selected="true"] { background: #dc2626; }
.rs-tt { display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 4px 12px; border: 1px solid #dbe3ef; border-radius: 8px;
    background: #f3f6fb; font-size: 14px; white-space: nowrap; overflow: hidden; }
[data-testid="stMarkdownContainer"]:has(.rs-tt) { margin-bottom: 0; }
[data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > script) { display: none; }
.rs-tt-thanh { flex: none; display: flex; width: 140px; height: 8px; border-radius: 4px; background: #dbe3ef; overflow: hidden; }
.rs-tt-thanh i { display: block; height: 100%; }
.rs-tt-thanh i.da { background: #16a34a; }
.rs-tt-thanh i.loai { background: #9ca3af; }
.rs-tt b.rs-tt-xong { color: #15803d; }
.rs-tt-pt { color: #1d4ed8; font-weight: 600; }
.rs-tt-so { color: #4b5563; font-size: 13px; }
.rs-tt-so em { font-style: normal; font-weight: 600; }
.rs-tt-so em.da { color: #15803d; }
.rs-tt-so em.loai { color: #6b7280; }
.rs-tt-so em.chua { color: #b45309; }
.rs-tt-so.rs-tt-so-nen { min-width: 0; overflow: hidden; text-overflow: ellipsis; color: #6b7280; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) { cursor: col-resize; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"] { cursor: auto; min-width: 0; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"]:first-child {
    flex: 0 0 var(--rs-trai, calc(40% - .5rem)) !important; position: relative; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"]:last-child {
    flex: 1 1 0 !important; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"]:first-child::after {
    content: ""; position: absolute; top: 50%; right: calc(-.5rem - 2px); width: 4px; height: 44px; margin-top: -22px; border-radius: 2px;
    background: #cbd5e1; pointer-events: none; }
html.rs-keo [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"]:first-child::after {
    background: #1d4ed8; }
html.rs-doi [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) { flex-direction: row-reverse; }
html.rs-doi [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-rs_khung_form"]) > [data-testid="stColumn"]:first-child::after {
    right: auto; left: calc(-.5rem - 2px); }
html.rs-keo, html.rs-keo * { cursor: col-resize !important; user-select: none !important; }
html.rs-keo iframe { pointer-events: none; }
.vd-chips summary { display: flex; flex-wrap: nowrap; gap: 4px 6px; overflow: hidden; list-style: none; cursor: pointer;
    -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); }
.vd-chips summary::-webkit-details-marker { display: none; }
.vd-chips[open] summary { flex-wrap: wrap; -webkit-mask-image: none; mask-image: none; }
.vd-chips span, .vd-chips b { flex: none; white-space: nowrap; border-radius: 6px; padding: 1px 8px; font-size: 12.5px; line-height: 1.4; }
.vd-chips[open] span { white-space: normal; }
.vd-chips span { background: #fff8e1; border: 1px solid #f0d77a; color: #6d4c00; }
.vd-chips b { background: #f0d77a; border: 1px solid #e0c35a; color: #4a3400; font-weight: 600; }
.vd-chips b::before { content: "▸ "; }
.vd-chips[open] b::before { content: "▾ "; }
</style>""", unsafe_allow_html=True)
# một hàng: Đợt · Bảng · Hồ sơ · Dòng (hai ô sau điền khi đã lọc); nút xóa dòng ở hàng nút biểu tượng bên dưới, ➕ thêm dòng chép trong form
s1, s2, s3, s4 = st.columns([2, 2, 3, 4], vertical_alignment='bottom')
# Hai ô có key (07/11/2026): ô không key lấy danh tính từ danh sách lựa chọn, mà danh sách phiên xếp theo mtime thư mục phiên — Bước 4/5
# hay phân tích lại chạm thư mục phiên khác giữa hai lượt vẽ là thứ tự đổi, ô thành ô mới và về phiên đầu (người dùng chọn ocr_tam_kieu
# mà trang hiện bảng ocr_an_duc). Lựa chọn không còn trong danh sách (phiên / bảng bị dời) → bỏ, ô về mặc định.
ds_phien = [b for b, _ in batches]
if st.session_state.get('rs_phien') not in ds_phien:
    st.session_state.pop('rs_phien', None)
batch_id = s1.selectbox('Phiên', ds_phien, key='rs_phien',
                        format_func=lambda b: b + ('' if dict(batches)[b] else ' (đang chạy / dở dang)'))
sheets = phien[batch_id] if KHO else paths.list_ra_soat(batch_id)
if not sheets:
    st.warning('Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" '
               'ở trang Chạy bước OCR.')
    st.stop()
if st.session_state.get('rs_bang') not in sheets:          # đổi phiên: bảng của phiên cũ không thuộc danh sách → bảng mới nhất của phiên này
    st.session_state.pop('rs_bang', None)
sheet = s2.selectbox('Bảng rà soát', sheets, key='rs_bang', format_func=ra_soat.ten_bang)
ten_bang = ra_soat.ten_bang(sheet)
H = 620                                          # cao lúc vẽ; khung ảnh rồi tự cao vừa cửa sổ, form theo (--rs-cao); toàn màn hình thật: F / ⛶
bdir = images.batch_dir(batch_id)


@st.cache_data(max_entries=2, show_spinner='Đang đọc bảng rà soát…')     # bảng đổi ngoài trang (mtime mới) không giữ thêm bản cũ (T5-103)
def _rows(path_str, mtime):
    return review.read_review(path_str, full=True)


def _jpeg(path_str, mtime, page, rotate, side):
    return images.jpeg_nho(path_str, mtime, page, rotate, side)      # trang `page` của PDF trong ho_so/<Mã>/; nhớ chung với lượt tải trước


@st.cache_data(max_entries=64, show_spinner=False)
def _ho_so(json_str, mtime):
    # (trang: góc, text; trang đã đọc mỗi ô theo ID dòng; hộp thật của ô theo ID dòng; còn trang chưa tính tọa độ?)
    return images.ho_so_pages(json_str), images.ho_so_nguon_o(json_str), images.ho_so_khung_o(json_str), images.thieu_khung(json_str)


@st.cache_data(show_spinner=False)
def _ma_loai_dat():
    return ra_soat.ma_loai_dat_mau()


@st.cache_data(max_entries=2, show_spinner='Đang đọc bảng rà soát trên kho…')     # mỗi phiên bản Drive mới không giữ thêm bản cũ
def _rows_kho(file_id, phien_ban, _b):
    return ra_soat.xep_dong(review.doc_ra_soat_sheets(_b, BangRef(file_id, review.SHEET), full=True))


@st.cache_data(max_entries=16, show_spinner=False)
def _pdf_kho(duong_dan, phien_ban):
    return _ket_noi()[0].doc_bytes(duong_dan)          # một PDF tải một lần cho mọi trang của nó


@st.cache_data(max_entries=120, show_spinner=False)
def _jpeg_kho(duong_dan, phien_ban, page, rotate, side):
    return images.thumb_bytes(_pdf_kho(duong_dan, phien_ban), max_side=side, rotate=rotate, page=page)


@st.cache_data(max_entries=64, show_spinner=False)
def _ho_so_kho(duong_dan, phien_ban):
    noi_dung = _ket_noi()[0].doc_bytes(duong_dan)          # JSON tải một lần cho cả ba; kho không tính tọa độ (không ghi lên kho)
    return images.ho_so_pages(noi_dung), images.ho_so_nguon_o(noi_dung), images.ho_so_khung_o(noi_dung), False


@st.cache_data(ttl=300, max_entries=64, show_spinner='Đang tìm ảnh trang trên kho…')
def _trang_kho(dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt):
    return ra_soat.trang_kho(_ket_noi()[0], dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt)


@st.cache_data(max_entries=8, show_spinner='Đang dựng ảnh…')
def _viewer_html(key, row_id, spec, vi_tri):
    # spec: tuple((label, kind, k, path PDF, mtime, page, rotate, text, text_focus), …) — rerun cùng dòng không base64 lại; trên kho
    # path là đường dẫn logic, mtime là phiên bản Drive. vi_tri: ra_soat.vi_tri_o của dòng (bấm ô form → ảnh tới vị trí)
    anh = _jpeg_kho if KHO else _jpeg
    pages = [{'label': a, 'kind': b, 'k': c, 'jpeg': anh(p, m, n, r, image_viewer.SIDE), 'text': t, 'text_focus': f}
             for a, b, c, p, m, n, r, t, f in spec]
    return image_viewer.render(pages, key, row_id, bien_cao='--rs-cao', vi_tri=vi_tri)


mtime = sheet.phien_ban if KHO else sheet.stat().st_mtime        # nhãn phiên bản của bảng: khóa cache
try:
    rows = _rows_kho(sheet.id, mtime, b) if KHO else _rows(str(sheet), mtime)
except KhoLoi as e:
    _dung_vi_loi_kho(e)
except SystemExit as e:              # bảng cụt / ghi dở / thiếu sheet, cột (review.read_review): báo cách dựng lại, không cụt trang
    st.error(thong_bao.cau_loi(e))
    st.stop()
if not rows:
    st.info('Bảng rà soát trống — Bước 4 không ghi dòng nào cho phiên này; xem log Bước 4 (trang Chạy bước OCR → khối Log, hoặc '
            'file trong data/_he_thong/log_giao_dien/).')
    st.stop()
if not KHO:                                      # danh sách đã làm (Biểu 1, 07/11/2026): hồ sơ của phiên đã có trong đó — Bước 5 không xuất
    dl_rs = ra_soat.da_lam_cua_phien(rows)
    if dl_rs['canh_bao']:
        st.caption('⚠ ' + dl_rs['canh_bao'])
    elif dl_rs['ma'] or dl_rs['to_thua']:
        with st.expander(f'{len(dl_rs["ma"])} hồ sơ của phiên đã có trong {dl_rs["ten"]} (đã làm) — Bước 5 không xuất, không đánh dấu sổ'
                         + (f'; {len(dl_rs["to_thua"])} dòng có tờ/thửa trùng dưới mã khác' if dl_rs['to_thua'] else ''),
                         icon=':material/task_alt:'):
            if dl_rs['ma']:
                st.markdown('\n'.join(f'- `{m}` — dòng {", ".join(map(str, dong[:5]))}{" …" if len(dong) > 5 else ""} của {dl_rs["ten"]}'
                                      for m, dong in sorted(dl_rs['ma'].items())))
            if dl_rs['to_thua']:
                st.markdown('Tờ/thửa V/W trùng một dòng của danh sách dưới **mã khác** (GCN cấp đổi? quy đổi tờ sai?) — vẫn xuất, chỉ báo:\n'
                            + '\n'.join(f'- `{i}`: thửa {k} — `{m}` (dòng {dong})' for i, k, m, dong in dl_rs['to_thua']))

# ---- thống kê + tiêu đề dòng (chiếm phần còn lại) rồi hàng nút biểu tượng bên phải — Bộ lọc · 🗑 xóa dòng · ↻ Đọc lại · ⇄ đổi bên ·
# ? hướng dẫn (03/11/2026, người dùng yêu cầu: chỉ biểu tượng, tên ở tooltip; trước nút chữ ở hai đầu hàng, 🗑 cuối hàng ô chọn)
NAP = 'rs_nap'          # bộ đếm nạp form: tăng khi chính người này Lưu / ＋ / ↻ Đọc lại → widget nạp lại giá trị trong bảng
hang_nut = st.container(horizontal=True, gap='small', vertical_alignment='center')
f1 = hang_nut.container()
with hang_nut.popover('', icon=':material/filter_alt:', help='Bộ lọc'):
    f_status = st.multiselect('Trạng thái', review.STATUSES, default=[review.STATUS_CHUA], key='ra_soat_f_status',
                              placeholder='Chọn trạng thái')        # không đặt thì bỏ hết lựa chọn hiện chữ Anh 'Choose options'
    f_ma = st.selectbox('Mã hồ sơ', ['(tất cả)'] + sorted({r['_ma_ho_so'] for r in rows}), key='ra_soat_f_ma')
    f_thieu = st.checkbox('Chỉ dòng thiếu C/D/I/J', key='ra_soat_f_thieu')
view = [r for r in rows if (not f_status or r['_trang_thai'] in f_status) and (f_ma == '(tất cả)' or r['_ma_ho_so'] == f_ma)
        and (not f_thieu or not r['_phan_loai'].startswith('Đủ'))]
p_xoa = hang_nut.popover('', icon=':material/delete:', disabled=not view,       # nội dung vẽ sau khi chọn dòng (mục 🗑 bên dưới)
                         help='Xóa hẳn dòng người–thửa đang xem khỏi bảng (dòng thừa, trùng)')
if hang_nut.button('', icon=':material/refresh:', key='rs_doc_lai',
                   help='Đọc lại bảng ' + ('trên kho' if KHO else 'từ file sau khi sửa bằng Excel') + '; bỏ các ô đang gõ chưa lưu'):
    for c in ((_rows_kho, _phien_kho, _trang_kho, _ho_so_kho) if KHO else (_rows, _ho_so)):
        c.clear()
    st.session_state[NAP] = st.session_state.get(NAP, 0) + 1
    st.session_state.pop(CANH_BAO, None)
    st.rerun()
# ⇄ đổi bên form / khung ảnh: BO_CUC_JS chặn cú bấm trước Streamlit và đổi ngay phía trình duyệt (không chạy lại trang, nhớ localStorage);
# JS chưa nạp thì bấm chỉ chạy lại trang, không đổi gì
hang_nut.button('', icon=':material/swap_horiz:', key='rs_doi_ben', help='Đổi bên form ↔ khung ảnh (trình duyệt nhớ)')
with hang_nut.popover('', icon=':material/help:', help='Hướng dẫn và phím tắt'):
    st.markdown(ra_soat.HUONG_DAN_NGAN)
if not view:
    f1.markdown(ra_soat.thanh_trang_thai(rows), unsafe_allow_html=True)
    st.info('Không có dòng khớp bộ lọc.')
    st.stop()

# ---- chọn dòng: nhớ theo _id (không theo vị trí) nên lưu xong dòng rời bộ lọc vẫn sang đúng dòng kế
key_cur, key_pos = f'cur_{batch_id}_{ten_bang}', f'pos_{batch_id}_{ten_bang}'
idx = ra_soat.chi_so_dong(view, st.session_state.get(key_cur), st.session_state.get(key_pos, 0))
# Hai ô có key (Hồ sơ → Dòng trong hồ sơ). Ô không key lấy id từ (nhãn, lựa chọn, index) nên khi index trùng lại sẽ trả về lựa chọn
# cũ của người dùng (bật ngược về dòng vừa lưu). Ở đây: sau khi lưu (cờ rs_nhay) hoặc giá trị ô không còn hợp lệ → đặt ô theo dòng
# hiện tại TRƯỚC khi tạo widget; còn lại ô dẫn: người dùng đổi ô là dòng hiện tại đổi theo.
theo_ho_so = {}
for i, r in enumerate(view):
    theo_ho_so.setdefault(r['_ma_ho_so'], []).append(i)
ma_ds = list(theo_ho_so)
k_hs, k_dong = f'rs_hs_{batch_id}_{ten_bang}', f'rs_dong_{batch_id}_{ten_bang}'
nhay = st.session_state.pop('rs_nhay', False)
if nhay or st.session_state.get(k_hs) not in ma_ds:
    st.session_state[k_hs] = view[idx]['_ma_ho_so']
    st.session_state[k_dong] = idx
# 👉 trên hồ sơ đang chọn: đọc giá trị ô TRƯỚC khi vẽ (ở trên) nên lựa chọn vừa bấm đã giải mã theo nhãn lượt trước; ô có key là danh
# tính (Streamlit 1.66) nên nhãn đổi theo lựa chọn không làm ô mất giá trị. Gán lại mỗi lượt: trình duyệt giữ chữ của mục vừa bấm (chưa
# có 👉) tới khi script đặt giá trị — không gán thì ô đóng hiện nhãn cũ, danh sách mở ra không tô mục đang chọn
dang_xem = st.session_state[k_hs]
st.session_state[k_hs] = dang_xem
ma = s3.selectbox('Hồ sơ', ma_ds, key=k_hs,
                  format_func=lambda m: ra_soat.nhan_ho_so(m, [view[i] for i in theo_ho_so[m]], dang_xem=m == dang_xem))
dong = theo_ho_so[ma]
if ma != view[idx]['_ma_ho_so']:                      # người dùng đổi hồ sơ → dòng đầu của hồ sơ đó
    st.session_state[k_dong] = dong[0]
elif st.session_state.get(k_dong) not in dong:
    st.session_state[k_dong] = idx if idx in dong else dong[0]
idx = s4.selectbox('Dòng người–thửa trong hồ sơ', dong, key=k_dong, format_func=lambda i: ra_soat.nhan_dong(view[i]))
st.session_state[key_cur], st.session_state[key_pos] = view[idx]['_id'], idx
row = view[idx]

# ---- thanh trạng thái (tiến độ cả bảng) + vấn đề Bước 4 phát hiện: trải ngang phía trên để cột form bên dưới thoáng
f1.markdown(ra_soat.thanh_trang_thai(rows, so_nen.cau_trang_thai(so_nen.bo().trang_thai(batch_id), so_nen.doc_tom_tat(batch_id))
                                     if SO_NEN else None), unsafe_allow_html=True)
f1.html(ra_soat.BO_CUC_JS + ra_soat.TIEU_DIEM_JS + ra_soat.DAN_NGAY_JS, unsafe_allow_javascript=True)     # kéo khe form | ảnh, nút ⇄ đổi
# bên, bấm ô form → ảnh tới vị trí, dán ngày vào ô J → tự định dạng (mã tĩnh, không dữ liệu); cao 0
# Chip gọn (thay hộp warning cao) để form + ảnh nằm trọn màn hình. 03/11/2026: một hàng, chip tràn mờ dần ở mép phải; bấm "▸ N vấn đề"
# (<details>, không cần JS) mở hết, bấm lại thu — lề dưới bù margin-bottom −1rem của khối markdown (trước chip dính khung bên dưới)
if row['_issues']:
    vd = row['_issues'].split(' | ')
    st.markdown(f'<details class="vd-chips"><summary title="Bấm để xem hết / thu gọn"><b>{len(vd)} vấn đề</b>'
                + ''.join(f'<span>{html.escape(v)}</span>' for v in vd) + '</summary></details>', unsafe_allow_html=True)

left, right = st.columns([2, 3], vertical_alignment='top')

# ---- ảnh: mọi trang GCN rồi GT của dòng trong một khung, xoay sẵn theo góc Bước 4
with right:
    f_gcn, f_gt = ra_soat.file_anh(row, rows)      # dòng tay không ghi File GCN/GT → ảnh của dòng máy đọc cùng hồ sơ
    try:                                 # chế độ kho: ảnh trang + JSON hồ sơ tải từ kho — lỗi kho lúc chuyển dòng thì báo, không traceback
        if KHO:
            pages, jtep = _trang_kho(paths.config.DIA_BAN, batch_id, row['_ma_ho_so'], f_gcn, f_gt)
            hs, nguon_o, khung_o, thieu_td = _ho_so_kho(jtep.duong_dan, jtep.phien_ban) if jtep else ({}, {}, {}, False)
            nguon = [(p['tep'].duong_dan, p['tep'].phien_ban) for p in pages]
        else:
            pages = image_viewer.danh_sach_trang(bdir, {**row, '_file_gcn': f_gcn, '_file_gt': f_gt})
            jpath = images.ho_so_json(bdir, row['_ma_ho_so'])
            hs, nguon_o, khung_o, thieu_td = _ho_so(str(jpath), jpath.stat().st_mtime if jpath.exists() else 0)
            nguon = [(str(p['path']), p['path'].stat().st_mtime) for p in pages]
            # Hồ sơ OCR trước khi có tọa độ ô (08/11/2026): tính ở luồng nền (RapidOCR ~2 s/trang) rồi ghi lại JSON — lượt xem sau có
            # khung đỏ; lượt này dải ước lượng. Mỗi (JSON, mtime) một lần; máy không có rapidocr → None, không nhắc
            if thieu_td:
                images.tinh_toa_do_nen(str(jpath), jpath.stat().st_mtime)
        spec = tuple((p['label'], p['kind'], p['k'], duong, nhan, p['page'],
                      hs.get((p['file'], p['page']), {}).get('rotation', 0),
                      hs.get((p['file'], p['page']), {}).get('text', ''), hs.get((p['file'], p['page']), {}).get('text_focus', ''))
                     for p, (duong, nhan) in zip(pages, nguon))
        # Bấm ô của form → ảnh tới vị trí (08/11/2026): trang đã đọc ô theo JSON hồ sơ (dòng tay / chép không có → chỉ theo văn bản)
        vi_tri = ra_soat.vi_tri_o(row, [(s[2], s[1], s[7]) for s in spec], nguon_o.get(row['_id']), khung_o.get(row['_id']))
        html_xem = _viewer_html(f'{batch_id}/{ten_bang}', row['_id'], spec, vi_tri)      # không đè module `html` (html.escape ở trên)
        # Tải trước (07/11/2026): dựng sẵn ảnh của hồ sơ KẾ TIẾP trong danh sách ở luồng nền (chỉ trên máy; cùng hồ sơ thì ảnh đã có)
        # — bấm "Lưu và sang dòng kế" là khung ảnh có ngay. Mỗi hồ sơ chỉ tải trước một lần (nhớ mã trong session).
        ke = ma_ds[ma_ds.index(row['_ma_ho_so']) + 1] if not KHO and row['_ma_ho_so'] in ma_ds[:-1] else None
        if ke and st.session_state.get('rs_tai_truoc') != (batch_id, ten_bang, ke):
            st.session_state['rs_tai_truoc'] = (batch_id, ten_bang, ke)
            r_ke = view[theo_ho_so[ke][0]]
            g_ke, t_ke = ra_soat.file_anh(r_ke, rows)
            j_ke = images.ho_so_json(bdir, ke)
            hs_ke, _, _, thieu_ke = _ho_so(str(j_ke), j_ke.stat().st_mtime if j_ke.exists() else 0)
            if thieu_ke:                                 # tọa độ ô của hồ sơ kế cũng tính trước ở nền
                images.tinh_toa_do_nen(str(j_ke), j_ke.stat().st_mtime)
            images.tai_truoc([(str(p['path']), p['path'].stat().st_mtime, p['page'],
                               hs_ke.get((p['file'], p['page']), {}).get('rotation', 0), image_viewer.SIDE)
                              for p in image_viewer.danh_sach_trang(bdir, {**r_ke, '_file_gcn': g_ke, '_file_gt': t_ke})])
    except KhoLoi as e:
        _dung_vi_loi_kho(e, 'ảnh trang trên kho Drive')
    # khung ảnh một mình trong cột (03/11/2026: bỏ hàng ⛶ Mở rộng — hộp thoại st.dialog — và chú thích phím tắt dưới khung; Mở rộng nay
    # là nút ⤢ trên thanh công cụ của khung, phím tắt ở nút ?)
    nhung.html(html_xem, height=H)

# ---- form dòng (cuộn riêng, cao bằng khung ảnh)
XUNG_DOT = 'rs_xung_dot'                       # ô bị người khác sửa trên Sheet khi lưu (chế độ kho): báo tới khi dòng lưu được sạch
GOC = 'rs_goc'                                 # (khóa form, dòng lúc vẽ form, mtime lúc đó): widget giữ giá trị lúc vẽ tới khi nạp lại


def _chu(v):
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else '' if v is None else v


def _bang_con_cho():
    """Chế độ kho, ngay trước khi ghi theo ID: bảng còn ở dot/<phiên>/ với đúng ID. Máy khác chạy lại Bước 4 (Ép chạy lại) dời bảng cũ
    vào _cu_<giờ>/ mà Google Sheet giữ ID — ghi theo ID vẫn được, danh sách phiên nhớ 60 s nên trang chưa biết. Một files.get (ID thư
    mục quá hạn thì kiểm thêm) thay cho liệt kê lại mọi phiên sau mỗi lần Lưu (trước 29/10/2026). Đã dời → bỏ nhớ danh sách phiên,
    KhoLoi, không ghi gì."""
    t = k.thong_tin(sheet.duong_dan)
    if t is None or t.id != sheet.id:
        _phien_kho.clear()
        raise KhoLoi(f'bảng {ten_bang} không còn ở phiên {batch_id} (máy khác vừa chạy lại Bước 4, bảng cũ đã dời vào _cu_…) — chưa '
                     'ghi gì; bấm ↻ Đọc lại để mở bảng hiện tại')


# ---- 🗑 xóa dòng thừa (nút thùng rác ở hàng nút biểu tượng): hỏi lại trong popover; xóa xong sang dòng kế và nạp lại form — không cần
# ↻ Đọc lại
with p_xoa:
    khong_xoa = ra_soat.ly_do_khong_xoa(rows, row)
    st.markdown(f'Xóa hẳn dòng **{html.escape(row["_id"] or "(không ID)")}** — {html.escape(str(row.get("H") or "(chưa có tên)"))} '
                'khỏi bảng rà soát?')
    st.caption('Chỉ cho dòng thừa (trùng): dòng đã xóa không còn trong bảng và không vào báo cáo Bước 5 — muốn giữ dấu vết trong báo '
               'cáo thì đặt Loại bỏ. ' + ('Nội dung dòng ghi vào tab _NHAT_KY của Sheet.' if KHO
                                           else 'Bảng được sao lưu vào log/sao_luu_ra_soat/ trước khi xóa.'))
    if khong_xoa:
        st.warning(khong_xoa)
    if st.button('Xóa dòng này', key='rs_xoa_dong', type='primary', disabled=bool(khong_xoa), width='stretch'):
        if get_runner().is_running() and batch_id in get_runner().status()['argv']:
            st.error('Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.')
        else:
            ke = ra_soat.dong_ke_id(view, idx) or (view[idx - 1]['_id'] if idx > 0 else None)     # tính trước khi xóa
            try:
                if KHO:
                    _bang_con_cho()
                    kq, _ = review.xoa_dong_ra_soat_sheets(b, BangRef(sheet.id, review.SHEET), row['_id'])
                    _rows_kho.clear(sheet.id, mtime, b)
                    st.session_state[CANH_BAO] = [f'Lần xóa dòng {row["_id"]} ({ten_bang}, phiên {batch_id}): {c}' for c in kq.canh_bao]
                else:
                    review.xoa_dong_review(sheet, row['_id'], backup_dir=paths.thu_muc_dot(batch_id)['RA_SOAT_BACKUP'], mtime=mtime)
                    _rows.clear()
                st.session_state[NAP] = st.session_state.get(NAP, 0) + 1
                if ke:
                    st.session_state[key_cur] = ke
                st.session_state['rs_nhay'] = True                # lượt sau đặt ô Hồ sơ/Dòng theo dòng kế
                st.session_state['ra_soat_flash'] = f'Đã xóa dòng {row["_id"]}'
                st.rerun()
            except review.BangDaDoi:
                st.error('Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại rồi xóa lại.')
            except PermissionError:
                st.error('Không xóa được: bảng đang mở trong Excel. Đóng Excel rồi bấm Xóa dòng này lại.')
            except (KhoLoi, ValueError, KeyError) as e:          # ID không còn / trùng; lỗi kho (mất mạng, bảng đổi chỗ dòng lúc xóa…)
                st.error(f'Không xóa được dòng: {e.args[0] if e.args else e}')
            except OSError as e:
                st.error(f'Không xóa được dòng: {thong_bao.cau_loi(e)}')

# key theo dòng: đổi dòng (Lưu và sang dòng kế, chọn Hồ sơ / Dòng) thì khung dựng mới, cuộn về ô đầu — nút Lưu ở cuối form, không có
# key khung giữ chỗ cuộn cũ và dòng kế mở ở đáy form; Lưu tại chỗ (cùng dòng) giữ chỗ cuộn
with left.container(height=H, border=False, key=f'rs_khung_form|{batch_id}|{ten_bang}|{row["_id"]}'):
    for x in st.session_state.get(XUNG_DOT, {}).get(row['_id'], []):
        st.warning(f'Không lưu "{x["cot"]}": {x["ly_do"]}' + (f' — trên Sheet giờ là "{x.get("hien_tai")}"' if 'hien_tai' in x else '')
                   + (f', bạn vừa nhập "{_chu(x["moi"])}"' if 'moi' in x else '') + '. Form đã hiện giá trị trên Sheet — sửa lại nếu cần rồi Lưu.')
    nap = st.session_state.get(NAP, 0)
    # nap đổi (lưu / thêm dòng / đọc lại) → widget nạp lại từ bảng; khóa gồm phiên + bảng: đổi bảng có dòng cùng ID không giữ ô bảng trước
    wk = lambda c: ra_soat.widget_key(c, f'{batch_id}|{ten_bang}|{row["_id"]}', nap)  # noqa: E731
    g = st.session_state.get(GOC)
    if g is None or g[0] != (batch_id, ten_bang, row['_id'], nap) or wk('_tt') not in st.session_state:
        g = st.session_state[GOC] = ((batch_id, ten_bang, row['_id'], nap), row, mtime)     # widget sắp tạo mới: nhớ dòng + mtime lúc vẽ
    goc, mtime_nap = g[1], g[2]
    with st.form(f'form_{row["_id"]}'):
        # Ô dữ liệu trước, trạng thái + nút Lưu cuối form (03/11/2026): làm từ trên xuống, xong ô cuối là tới nút; phím tắt vẫn dùng được
        vals = {}
        lich, dau = {}, {}                       # ô ngày D: giá trị ô lịch, ngay_cho_lich(giá trị cũ) — tính khi Lưu
        dem_ld = ra_soat.dem_loai_dat(rows)      # số lần mỗi mã loại đất đã có ở Z / AE / AJ của bảng: mã hay chọn lên đầu ô chọn
        goi_y_x = ra_soat.lua_chon_dia_chi(rows) # ô X: địa chỉ đã có trong bảng rồi địa chỉ theo thôn của địa bàn (07/11/2026)
        names = dict(review.DATA_COLUMNS)
        la_don = ra_soat.la_dong_don(goc)        # dòng đơn ĐKĐĐ chưa có GCN (05/11/2026): bố cục ngắn, ô C khóa (tự tính từ T/U khi Lưu)
        # ô ngắn ba / bốn ô một hàng, ô dài 2/3 hàng (ra_soat.hang_form); phần đất: loại – diện tích – nguồn gốc một hàng ba ô. Mỗi hàng
        # một st.columns nên Tab đi ngang theo hàng (trước một st.columns(2) chung: Tab đi hết cột trái rồi mới sang cột phải)
        for cot, ti_le in ra_soat.hang_form(la_don):
            if 'stretch' in ti_le:      # phần đất: loại đất / diện tích rộng vừa nội dung (px), nguồn gốc giãn — container ngang
                hang = st.container(horizontal=True, gap='small', vertical_alignment='bottom')
                o = [(hang, rong) for rong in ti_le]
            else:                       # tỉ lệ; nhãn dài xuống dòng: ô cùng hàng vẫn thẳng (căn đáy)
                o = [(w, 'stretch') for w in st.columns(ti_le, vertical_alignment='bottom')]
            for (w, rong), c in zip(o, cot):
                label = f'{c} · {names[c]}' + (' 🟨' if c in row['_yellow'] else '')
                v = ra_soat.gia_tri_widget(c, goc.get(c, ''))
                if c == ra_soat.COT_NGAY_SINH:  # ô chữ gõ / dán tự do (10/11/2026, người dùng yêu cầu; 03–09/11 là ô lịch): ngày viết kiểu
                    # nào cũng về dd/mm/yyyy (dán: DAN_NGAY_JS đổi ngay; gõ: khi Lưu), năm trơn giữ năm, chữ khác giữ nguyên — không báo lỗi
                    vals[c] = w.text_input(label, value=v, key=wk(c), width=rong, placeholder='dd/mm/yyyy hoặc năm',
                                           help='Gõ hoặc dán tự do. Ngày viết kiểu nào (15/3/1965, 15-03-1965, 15031965, 1965-03-15) cũng tự '
                                                'thành 15/03/1965; chỉ có năm thì gõ năm (1965); chữ khác giữ nguyên như gõ.')
                elif c in review.DATE_COLS:     # D: ô lịch (03/11/2026, người dùng yêu cầu; trước là ô chữ dd/mm/yyyy), năm 1800–2100. Chữ
                    # cũ không đọc được thành ngày: lịch trống, tooltip nhắc giá trị cũ, Lưu giữ nguyên
                    dau[c] = ngay_dau, nam_dau, chu_cu = ra_soat.ngay_cho_lich(goc.get(c, ''))
                    lich[c] = w.date_input(label, value=ngay_dau, min_value=ra_soat.NGAY_MIN, max_value=ra_soat.NGAY_MAX,
                                           format='DD/MM/YYYY', key=wk(c),
                                           help=(f'Giá trị cũ không đọc được thành ngày: "{nam_dau or chu_cu}" — chọn ngày đúng'
                                                 if nam_dau or chu_cu else None))
                    vals[c] = None
                elif c in review.NUM_COLS:      # ô chữ, dấu chấm thập phân (03/11/2026, người dùng yêu cầu; number_input hiện "3,8" theo
                    vals[c] = w.text_input(label, value=v, key=wk(c), width=rong)   # ngôn ngữ trình duyệt) — đọc khi Lưu; không placeholder
                elif c == ra_soat.COT_GIOI_TINH:    # radio Nam / Nữ; chưa chọn (ô trống, giá trị lạ) thì giữ nguyên giá trị cũ
                    chon = w.radio(label, ra_soat.GIOI_TINH, index=ra_soat.vi_tri_gioi_tinh(v), horizontal=True, key=wk(c))
                    vals[c] = v if chon is None else chon
                elif c == 'C' and la_don:           # mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>: không gõ, tính lại từ T/U khi Lưu
                    vals[c] = w.text_input(label, value=v, key=wk(c), width=rong, disabled=True,
                                           help='Tự tính từ mã xã của địa bàn + T + U khi Lưu (sửa T/U là C đổi theo)')
                elif c in ra_soat.COT_LOAI_DAT:     # chọn mã (phổ biến trước, 02/11/2026) hoặc gõ mã khác rồi Enter (accept_new_options)
                    ds = ra_soat.lua_chon_loai_dat(v, _ma_loai_dat(), dem_ld)     # mã hay dùng trong bảng lên đầu (03/11/2026)
                    vals[c] = ra_soat.chuan_loai_dat(w.selectbox(label, ds, index=ds.index(v), accept_new_options=True, key=wk(c),
                                                                 width=rong, placeholder=''))   # ô trống: không chữ Anh 'Choose an option'
                elif c in ra_soat.COT_CHON:         # X theo thôn + bảng, R / M / N danh mục cố định (07/11/2026); gõ giá trị khác rồi Enter
                    ds = ra_soat.lua_chon(c, v, goi_y_x)
                    vals[c] = str(w.selectbox(label, ds, index=ds.index(v), accept_new_options=True, key=wk(c), width=rong,
                                              placeholder='') or '').strip()
                else:
                    vals[c] = w.text_input(label, value=v, key=wk(c), width=rong)
        # Trạng thái ngoài danh mục (gõ tay trong Excel) → coi là Chưa kiểm, không vỡ trang; lưu lần tới ghi lại giá trị đúng
        tt_hien = goc['_trang_thai'] if goc['_trang_thai'] in review.STATUSES else review.STATUS_CHUA
        # Cuối form gọn hai hàng (03/11/2026, người dùng yêu cầu form đỡ phải cuộn, nút chỉ biểu tượng — tên + phím tắt ở tooltip, gợi ý
        # phím tắt trong nút ẩn bằng CSS): radio trạng thái (nhãn ẩn, ba lựa chọn tự nói), rồi ô ghi chú (nhãn thành placeholder) cạnh
        # 💾 Lưu · → Lưu và sang dòng kế · ＋ Thêm dòng chép. Trước: nhãn riêng dòng, hai nút chữ một hàng (T6-108 wrap) + nút chép một hàng
        status = st.radio('Trạng thái rà soát', review.STATUSES, index=review.STATUSES.index(tt_hien), horizontal=True, key=wk('_tt'),
                          label_visibility='collapsed', format_func=ra_soat.nhan_trang_thai, width='stretch')   # ba ô màu: CSS st-key-_tt_
        g1, g2, g3, g4 = st.columns([5, 1, 1, 1], gap='small', vertical_alignment='center')
        note = g1.text_input('Ghi chú người kiểm', value=goc['_ghi_chu_kiem'], key=wk('_gc'), label_visibility='collapsed',
                             placeholder='Ghi chú người kiểm')
        save = g2.form_submit_button('', icon=':material/save:', type='primary', shortcut='Ctrl+Enter', key='rs_luu', width='stretch',
                                     help='Lưu (Ctrl / ⌘ + Enter)')
        save_next = g3.form_submit_button('', icon=':material/arrow_forward:', shortcut='Ctrl+Shift+Enter', key='rs_luu_ke', width='stretch',
                                          help='Lưu và sang dòng kế (Ctrl / ⌘ + Shift + Enter)')
        # ➕ trong form (02/11/2026): chép đủ mọi ô đang hiện trên form, kể cả ô vừa gõ chưa Lưu (nút ngoài form chỉ thấy giá trị đã lưu)
        them = g4.form_submit_button('', icon=':material/add:', key='rs_chep', width='stretch',
                                     help='Thêm dòng chép: ' + 'lưu ô đã sửa của dòng này (nếu có) rồi thêm dòng mới chép mọi ô đang '
                                          'hiện trên form (cùng hồ sơ, cùng ảnh, Chưa kiểm) và chuyển sang dòng đó để sửa — người thứ hai '
                                          'cùng thửa, thửa thứ hai cùng người')
    if save or save_next or them:
        for c in lich:                                   # ô lịch (D) chỉ cho ngày có thật — không còn câu "ô ngày sai" ở form này
            vals[c] = ra_soat.ngay_tu_lich(lich[c], dau[c])
        if ra_soat.COT_NGAY_SINH in vals:                # ô J gõ tự do: ngày → date, năm → năm, chữ khác giữ nguyên
            vals[ra_soat.COT_NGAY_SINH] = ra_soat.ngay_sinh_tu_o(vals[ra_soat.COT_NGAY_SINH], goc.get(ra_soat.COT_NGAY_SINH))
        loi_so = []
        for c in sorted(review.NUM_COLS & vals.keys()):
            try:
                vals[c] = ra_soat.dien_tich_tu_o(vals[c], goc.get(c))
            except ValueError as e:
                loi_so.append(f'{c}: {e}')
        if la_don and not loi_so:
            vals['C'] = ra_soat.c_dong_don(vals, goc)        # C theo T/U vừa sửa (mã tạm DDK_CHUA_RO_… điền T/U xong là có C)
        changes = {} if loi_so else ra_soat.tinh_thay_doi(goc, vals, status, note)
        if loi_so:
            st.error('Chưa lưu — ô diện tích sai: ' + '; '.join(loi_so) + '. Sửa lại rồi Lưu (các ô đã gõ còn trên form).')
        elif not changes and not them:
            st.info('Không có gì thay đổi.')
        elif not KHO and sheet.stat().st_mtime != mtime_nap:
            st.error('Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.')
        elif get_runner().is_running() and batch_id in get_runner().status()['argv']:
            st.error('Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.')
        else:
            next_id = ra_soat.dong_ke_id(view, idx)          # tính trước khi lưu: lưu xong dòng có thể rời bộ lọc
            # ➕: dòng mới chép mọi ô của form (cả ô chưa Lưu) + ô không có trên form (_thoi_han), ảnh hồ sơ; ghi cùng lần với ô đã sửa
            moi = [ra_soat.dong_chep({**goc, **vals}, rows)] if them else []
            try:
                if KHO:
                    _bang_con_cho()
                    ref, goc_kho = BangRef(sheet.id, review.SHEET), {row['_id']: goc}
                    # Trạng thái chỉ đổi khi các ô cùng dòng ghi sạch: có ô bị người khác sửa thì dòng giữ trạng thái cũ, ở lại bộ lọc
                    tach = '_trang_thai' in changes and len(changes) > 1          # kể cả chỉ Ghi chú người kiểm cùng đổi
                    sua = {c: v for c, v in changes.items() if not (tach and c == '_trang_thai')}
                    kq, _ = review.sua_ra_soat_sheets(b, ref, {row['_id']: sua} if sua else {}, goc_kho, new_rows=moi)
                    if tach and kq.xung_dot:
                        kq.xung_dot.append({'khoa': row['_id'], 'cot': 'Trạng thái rà soát', 'ly_do': 'chưa đổi vì có ô cùng dòng bị trùng',
                                            'moi': changes['_trang_thai']})
                    elif tach:
                        kq2 = review.sua_ra_soat_sheets(b, ref, {row['_id']: {'_trang_thai': changes['_trang_thai']}}, goc_kho)[0]
                        kq.xung_dot += kq2.xung_dot
                        kq.canh_bao += kq2.canh_bao
                    _rows_kho.clear(sheet.id, mtime, b)     # chỉ bảng này đọc lại; danh sách phiên giữ (trước 29/10/2026 liệt kê lại mọi phiên)
                    st.session_state[CANH_BAO] = [f'Lần lưu {row["_id"]} ({ten_bang}, phiên {batch_id}): {c}' for c in kq.canh_bao]
                    xd = st.session_state.setdefault(XUNG_DOT, {})
                    xd.pop(row['_id'], None)
                    if kq.xung_dot:                            # ở lại dòng này để người kiểm thấy ô bị trùng
                        xd[row['_id']] = kq.xung_dot
                        save_next = False
                else:
                    review.update_review(sheet, {row['_id']: changes} if changes else {}, new_rows=moi,
                                         backup_dir=paths.thu_muc_dot(batch_id)['RA_SOAT_BACKUP'], mtime=mtime_nap)
                    _rows.clear()
                    if SO_NEN and status != review.STATUS_CHUA:        # hẹn ghi sổ nền; Bước 4/5 đang chạy trên phiên này thì hoãn
                        rn = get_runner()
                        so_nen.bo().hen(batch_id, sheet, ban=lambda rn=rn, b=batch_id: rn.is_running() and b in rn.status()['argv'])
                st.session_state[NAP] = nap + 1
                if save_next and next_id:
                    st.session_state[key_cur] = next_id
                st.session_state['rs_nhay'] = True                # lượt sau đặt ô Hồ sơ/Dòng theo dòng hiện tại (➕: dòng mới)
                st.session_state['ra_soat_flash'] = f'Đã lưu {row["_id"]}' + (' (có ô không lưu — xem cảnh báo)' if KHO and kq.xung_dot else '') \
                    + (f' — C thành {changes["C"] or "(trống: thiếu tờ / thửa)"}' if la_don and 'C' in changes else '')
                if them:
                    moi_id = st.session_state[key_cur] = ra_soat.id_tay_ke(rows, row['_ma_ho_so'])
                    st.session_state['ra_soat_flash'] = (f'Đã thêm dòng {moi_id} (chép đủ các ô của {row["_id"]}' +
                                                         (', ô đã sửa của dòng này cũng đã lưu' if changes else '') + ') — sửa rồi Lưu')
                st.rerun()
            except review.BangDaDoi:                          # tab khác / Excel vừa ghi bảng (kiểm lại trong khóa ghi)
                st.error('Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.')
            except PermissionError:
                st.error('Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên form).')
            # lỗi kho (mất mạng, hết hạn đăng nhập…) / dòng không còn trong bảng (KeyError của update_review): báo, giữ nguyên form
            except (KhoLoi, ValueError, KeyError) as e:
                if KHO:
                    st.error(f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (thay đổi vẫn còn trên form)')
                else:
                    st.error(f'Không lưu được: {e.args[0] if e.args else e} — bấm ↻ Đọc lại rồi sửa lại (thay đổi vẫn còn trên form).')
            except OSError as e:
                st.error(f'Không ghi được bảng: {thong_bao.cau_loi(e)} — thay đổi vẫn còn trên form, bấm Lưu lại.')
    # Khối gập "Thêm dòng tay (người/thửa máy không đọc được)" (form Mã hồ sơ / H / I / J / Ghi chú → Thêm dòng) bỏ 03/11/2026 theo yêu
    # cầu người dùng: thêm người / thửa máy không đọc được bằng nút ＋ Thêm dòng chép cuối form (chép dòng đang xem rồi sửa).
