"""Trang Sổ theo dõi: lọc, sửa cột vàng trên bảng, lưu lại (ui/core/tracker_io.py) — file xlsx giữ định dạng trên máy, hoặc Google
Sheet trên kho khi KHO_BACKEND=drive (ghi kèm giá trị lúc nạp: ô người khác vừa sửa trên trình duyệt không bị đè). Ô đã sửa chưa lưu
nằm ở đệm theo Mã tờ-thửa (session_state, tracker_io.gop_sua): đổi lọc / ô Tìm / trang, sổ được ghi ở nơi khác không xóa ô đang sửa."""

import hashlib
from urllib.parse import quote, urlencode

import streamlit as st
import streamlit.components.v1 as components

from core import paths, thong_bao, tracker_io
from core.runner import get_runner

T = tracker_io.T
PAGE = 500
KHO = tracker_io.tren_kho()
BAO = 'so_theo_doi_bao'
SUA = 'so_sua_cho'      # {sổ: đệm tracker_io.gop_sua} — ô vàng đã sửa chưa lưu, giữ qua lọc / tìm / trang / nạp lại tới khi Lưu, ↻ Đọc lại
NAP = 'so_nap'          # số lần Lưu / ↻ Đọc lại: nằm trong key bảng → bảng vẽ mới, bỏ ô sửa của bảng cũ (đệm đã ghi hoặc đã bỏ)
BANG = 'so_bang_truoc'  # {sổ: (so_nap, key bảng, Mã tờ-thửa theo vị trí dòng)} của bảng vẽ lượt trước — đọc ô sửa khi tập dòng đổi
TRANG = 'so_trang'      # trang đang xem (ô chọn của thanh phân trang dưới bảng)
LOC = 'so_loc_truoc'    # bộ lọc + ô Tìm của lượt trước: đổi → về trang 1
SHEET = 'so_sheet'      # sheet thửa đang xem (THEO DÕI / HỒ SƠ OCR — chế độ máy, khi sổ có sheet HỒ SƠ OCR)
TEN_SHEET = {T.TRACKER_SHEET: 'Thửa phân loại', T.OCR_SHEET: 'Hồ sơ OCR'}
MO_COT = 'Mở hồ sơ'     # cột liên kết đầu bảng (09/11/2026, người dùng yêu cầu): bấm → mở bộ hồ sơ của dòng (thư mục trên máy / trên Drive)
MO = 'mo_ho_so'         # tham số URL của cột đó ở chế độ máy: ?mo_ho_so=<mã>&phien=<phiên> mở tab mới, trang mở thư mục rồi tự đóng tab

if not KHO and (ma_mo := st.query_params.get(MO)):
    # Tab mới do ô Mở hồ sơ mở ra (trình duyệt không cho trang web mở thư mục trên máy; st.data_editor chỉ có ô liên kết, không có nút
    # mỗi dòng): mở thư mục trong Explorer, báo một câu, rồi tự đóng tab (window.close — trình duyệt chặn thì câu báo nhắc đóng tay)
    phien_mo = st.query_params.get('phien') or ''
    st.query_params.clear()
    d = paths.thu_muc_ho_so(ma_mo, phien_mo)
    if d:
        paths.mo_thu_muc(d)
        st.success(f'Đã mở thư mục hồ sơ {ma_mo} (phiên {d.parent.parent.name}) trong Explorer — tab này tự đóng, không đóng thì đóng tay.')
    else:
        st.error(f'Không thấy thư mục hồ sơ {ma_mo}' + (f' trong phiên {phien_mo}' if phien_mo else '') + ' trên máy này (dot/<phiên>/ho_so/): '
                 'hồ sơ chưa OCR, đã dời / xóa, hoặc mã gõ tay trong sổ sai — kiểm lại mã ở cột Hồ sơ GCN/GT / Đơn ĐKĐĐ.')
    components.html('<script>setTimeout(function () { window.top.close(); }, 1500);</script>', height=0)
    st.stop()

if KHO:
    from core import kho_ui
    from kho.dinh_danh import SHEET, THU_MUC
    from kho.kho import Kho as _Kho
    from kho.loi import KhoLoi
    from ocr import ingest

    @st.cache_data(show_spinner=False, ttl=600)
    def _thu_muc_ho_so_kho(dia_ban, phien, _k):
        """{tên thư mục hồ sơ: id Drive} của dot/<phiên>/ho_so/ trên kho — một lượt liệt kê cho mỗi phiên (cột Mở hồ sơ)."""
        try:
            return {t.duong_dan.rsplit('/', 1)[-1]: t.id for t in _k.liet_ke(f'{dia_ban}/dot/{phien}/ho_so') if t.kieu == THU_MUC}
        except KhoLoi:
            return {}

    @st.cache_resource(show_spinner='Đang kết nối kho Drive…', ttl=1800)
    def _ket_noi(moc, lop_kho):
        """moc = mốc đăng nhập (kho_ui.moc_dang_nhap): đăng xuất / đổi Gmail / đăng nhập lại → kết nối mới. lop_kho = id(lớp Kho đang
        nạp): sửa code + F5 (core/nap_lai gỡ gói kho) → kết nối mới bằng lớp mới, không dùng tiếp Kho của module cũ (như 5_ban_do.py)."""
        return tracker_io.ket_noi_kho()

    @st.cache_data(show_spinner='Đang đọc sổ trên kho…', ttl=600, max_entries=2)   # mỗi phiên bản Drive mới không giữ thêm bản cũ (RV-4)
    def _load_kho(file_id, phien_ban, _b, _t):
        thieu = []                                               # cột Sheet chưa có (cấu trúc cũ — Bước 2 chưa nâng)
        rows = tracker_io.load_kho(_b, _t, thieu)
        return rows, [tracker_io.khoa_tim(r) for r in rows], thieu   # khóa tìm không dấu tính sẵn cùng lượt nạp

    try:                                 # mọi lời đọc kho của lượt (kết nối, tìm sổ, đọc Sheet): lỗi kho → một câu, không traceback
        k, b = _ket_noi(kho_ui.moc_dang_nhap(), id(_Kho))
        t = tracker_io.so_kho_nho(k, paths.config.DIA_BAN)           # phiên bản sổ nhớ 15 s (Lưu / ↻ bỏ nhớ)
        if t is None:
            st.warning('Chưa có sổ theo dõi trên kho. Chạy Bước 2 ở trang Chạy bước Excel.')
            st.stop()
        if t.kieu != SHEET:
            st.warning('Sổ theo dõi trên kho còn là file .xlsx — chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây.')
            st.stop()
        (rows, tim, thieu), so = _load_kho(t.id, t.phien_ban, b, t), t.id
        sheets, sheet = [T.TRACKER_SHEET], T.TRACKER_SHEET          # kho: Bước 5 không ghi sổ trên kho, chưa có sheet HỒ SƠ OCR
    except KhoLoi as e:
        st.error(f'Không đọc được sổ trên kho Drive: {thong_bao.cau_loi(e)} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng '
                 'nhập thì bấm "Đăng nhập lại" ở thanh bên.')
        st.stop()
else:
    path = paths.tracker_path()
    if not path.exists():
        st.warning('Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.')
        st.stop()

    @st.cache_data(show_spinner=False, max_entries=4)
    def _cac_sheet(path_str, mtime):
        return tracker_io.cac_sheet(path_str)

    @st.cache_data(show_spinner='Đang đọc sổ…', max_entries=2)     # sổ đổi ngoài trang (mtime mới) không giữ thêm bản cũ (RV-4)
    def _load(path_str, mtime, sheet):
        thieu = []                                               # cột sổ chưa có (cấu trúc cũ — Bước 2 chưa chuyển)
        rows, m = tracker_io.load(path_str, thieu, sheet)
        return rows, m, [tracker_io.khoa_tim(r) for r in rows], thieu   # khóa tìm không dấu tính sẵn cùng lượt nạp

    try:
        # Ô chọn sheet (06/11/2026): sổ có sheet HỒ SƠ OCR (thửa Bước 5 thêm từ hồ sơ GCN/GT) thì chọn xem / sửa một sheet; giá trị lấy
        # từ session_state trước khi nạp, ô vẽ ở đầu hàng lọc
        sheets = _cac_sheet(str(path), path.stat().st_mtime) or [T.TRACKER_SHEET]
        sheet = st.session_state.get(SHEET) if st.session_state.get(SHEET) in sheets else sheets[0]
        (rows, _, tim, thieu), so = _load(str(path), path.stat().st_mtime, sheet), f'{path}::{sheet}'
    except ValueError as e:              # sổ không có sheet THEO DÕI (đổi tên / xóa trong Excel): tracker_io.load nói cách xử lý
        st.error(thong_bao.cau_loi(e))
        st.stop()

AN_MAC_DINH = ('Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN', T.PHIEN_GCN, T.PHIEN_DKDD)

# Dòng chú thích trên bảng (đường dẫn sổ — N thửa; cột nào khóa / sửa được; sao lưu…) bỏ 03/11/2026 theo yêu cầu người dùng: cột từ
# Bước 1 và cột Kiểm tra vẫn khóa trên bảng (column_config disabled), số dòng ở thanh phân trang dưới bảng.


def _bo_dem():
    """Lưu xong / ↻ Đọc lại: bỏ đệm sửa của sổ này, bảng vẽ mới."""
    st.session_state[SUA].pop(so, None)
    st.session_state[NAP] = st.session_state.get(NAP, 0) + 1


def _doc_lai():
    """Nút ↻ (góc phải hàng lọc): đọc lại sổ (file / kho), bỏ các ô chưa lưu và câu kết quả Lưu — callback, lượt sau vẽ bảng mới."""
    (_load_kho if KHO else _load).clear()
    if KHO:
        tracker_io.quen_so_kho()
    st.session_state.setdefault(SUA, {})
    _bo_dem()
    st.session_state.pop(BAO, None)


if thieu:                        # sổ cấu trúc cũ (trước 06/11/2026): cột mới trống và khóa tới khi Bước 2 chuyển sổ
    st.warning(f'Sổ còn cấu trúc cũ, chưa có cột {", ".join(thieu)} — chạy Bước 2 một lần (trang Chạy bước Excel'
               + (', bằng tài khoản kho' if KHO else '') + ') để chuyển sổ sang cấu trúc mới; tới lúc đó các cột này để trống, không sửa được.')
khung_bao = st.container()       # kết quả lần Lưu trước (máy hoặc kho): giữ qua các lượt chạy lại tới khi người dùng sửa tiếp

# ---- bộ lọc; góc phải: nút ↻ Đọc lại (chỉ biểu tượng, tên ở tooltip — 03/11/2026), chế độ kho thêm ↗ Mở Google Sheet
co_sheet = len(sheets) > 1
c0, c1, c2, c3, c4, c5 = st.columns([1.1, 1, 1, 2, 1.3, 0.3] if co_sheet else [0.001, 1, 1, 2, 1.3, 0.3], vertical_alignment='bottom')
if co_sheet:
    c0.selectbox('Sheet', sheets, key=SHEET, format_func=TEN_SHEET.get,
                 help='Thửa phân loại = sheet THEO DÕI (bảng phân loại Bước 1); Hồ sơ OCR = sheet HỒ SƠ OCR (thửa có hồ sơ GCN/GT mà bảng '
                      'phân loại không có — Bước 5 thêm, Ghi chú ghi khác biệt)')
# Hai ô lọc theo hồ sơ đã nộp (06/11/2026, người dùng yêu cầu; trước là Xác minh chủ / Tình trạng cấp GCN): đã nộp = có mã hồ sơ hoặc ô
# Đã thu tương ứng đã đánh (tracker_io.da_nop_gcn / da_nop_don)
f_gcn = c1.selectbox('Hồ sơ GCN/GT', tracker_io.LOC_NOP, key='so_loc_gcn',
                     help='Đã nộp = có mã ở cột Hồ sơ GCN/GT hoặc Đã thu GCN = "Đã thu GCN"')
f_don = c2.selectbox('Đơn ĐKĐĐ', tracker_io.LOC_NOP, key='so_loc_don',
                     help='Đã nộp = có mã ở cột Đơn ĐKĐĐ hoặc Đã thu CCCD = "Đã thu CCCD"')
f_txt = c3.text_input('Tìm Mã tờ-thửa / chủ / mã hồ sơ', help='Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã Hồ sơ GCN/GT hoặc '
                      'Đơn ĐKĐĐ. Không cần gõ dấu; dấu gộp hay dấu rời đều khớp')
f_canh_bao = c4.checkbox('Chỉ dòng có cảnh báo')
with c5, st.container(horizontal=True, horizontal_alignment='right'):
    if KHO:
        st.link_button('', f'https://docs.google.com/spreadsheets/d/{t.id}/edit', icon=':material/open_in_new:',
                       help=f'Mở Google Sheet {t.duong_dan} trên kho (lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet)')
    st.button('', icon=':material/refresh:', key='so_doc_lai', on_click=_doc_lai,
              help='Đọc lại sổ ' + ('trên kho' if KHO else 'từ file') + '; bỏ các ô chưa lưu')
tim_go = paths.config.khong_dau(f_txt.strip())              # gấp dấu hai phía như tracker_io.khoa_tim
view = [r for r, khoa in zip(rows, tim)
        if tracker_io.khop_loc_nop(r, f_gcn, f_don)
        and (not tim_go or tim_go in khoa)
        and (not f_canh_bao or r[T.CHECK_COLUMN])]
n_pages = max(1, (len(view) + PAGE - 1) // PAGE)
# Phân trang ở DƯỚI bảng (03/11/2026, người dùng yêu cầu; trước là ô số "Trang (mỗi trang 500 dòng, N dòng khớp)" trên bảng): trang đọc
# từ session_state trước khi vẽ bảng, thanh phân trang vẽ sau bảng (ô chọn key TRANG, nút ⏮ ‹ › ⏭ đổi trang trong callback). Đổi lọc /
# ô Tìm → về trang 1 (như ô cũ: nhãn mang số dòng khớp nên đổi lọc là ô mới); trang vượt số trang (lọc bớt dòng) → trang cuối.
loc = (sheet, f_gcn, f_don, tim_go, f_canh_bao)
if st.session_state.get(LOC) != loc:
    st.session_state[LOC] = loc
    st.session_state[TRANG] = 1
page = min(max(1, st.session_state.get(TRANG) or 1), n_pages)
st.session_state[TRANG] = page
chunk = view[(page - 1) * PAGE: page * PAGE]


def _sang_trang(p):
    st.session_state[TRANG] = p


def _thanh_trang():
    """Thanh phân trang dưới bảng: ⏮ ‹ [Trang p / n] › ⏭ bên trái, "Dòng a–b / N" (N = số dòng khớp lọc) bên phải; một trang thì chỉ
    câu số dòng."""
    def ng(x):                                               # 28 631 — nhóm nghìn bằng dấu cách
        return f'{x:,}'.replace(',', ' ')
    with st.container(horizontal=True, vertical_alignment='center'):
        if n_pages > 1:
            for icon, khoa, goi_y, toi, tat in ((':material/first_page:', 'so_trang_dau', 'Trang đầu', 1, page <= 1),
                                                (':material/chevron_left:', 'so_trang_truoc', 'Trang trước', page - 1, page <= 1)):
                st.button('', icon=icon, key=khoa, help=goi_y, disabled=tat, on_click=_sang_trang, args=(toi,))
            st.selectbox('Trang', range(1, n_pages + 1), key=TRANG, format_func=lambda x: f'Trang {x} / {n_pages}',
                         label_visibility='collapsed', width=170)
            for icon, khoa, goi_y, toi, tat in ((':material/chevron_right:', 'so_trang_sau', 'Trang sau', page + 1, page >= n_pages),
                                                (':material/last_page:', 'so_trang_cuoi', 'Trang cuối', n_pages, page >= n_pages)):
                st.button('', icon=icon, key=khoa, help=goi_y, disabled=tat, on_click=_sang_trang, args=(toi,))
        st.space('stretch')
        if view:
            st.caption(f'Dòng {ng((page - 1) * PAGE + 1)}–{ng((page - 1) * PAGE + len(chunk))} / {ng(len(view))}', width='content')
        else:
            st.caption('Không có dòng nào khớp bộ lọc.', width='content')




def _url_mo(r):
    """Ô Mở hồ sơ của một dòng: theo mã ở Hồ sơ GCN/GT (ưu tiên) hoặc Đơn ĐKĐĐ + cột Phiên tương ứng; không có mã → trống. Máy:
    ?mo_ho_so=<mã>&phien=<phiên> (tab mới chạy khối MO ở đầu trang); kho: thư mục hồ sơ trên Drive (liệt kê ho_so/ của phiên, nhớ 10
    phút), không thấy (phiên trống / mã gõ tay) → trang tìm kiếm Drive theo mã."""
    for cot_ma, cot_phien in ((T.HO_SO_GCN, T.PHIEN_GCN), (T.DON_DKDD, T.PHIEN_DKDD)):
        ma, phien = str(r.get(cot_ma) or '').strip(), str(r.get(cot_phien) or '').strip()
        if not ma:
            continue
        if not KHO:
            return '?' + urlencode({MO: ma, **({'phien': phien} if phien else {})}, quote_via=quote)
        fid = None
        if phien and not paths.config.loi_ma_phien(phien):
            fid = _thu_muc_ho_so_kho(paths.config.DIA_BAN, phien, k).get(ingest.ten_thu_muc_ho_so(ma))
        return f'https://drive.google.com/drive/folders/{fid}' if fid else f'https://drive.google.com/drive/search?q={quote(ma)}'
    return ''          # '' chứ không None: trang toàn dòng không mã → cột toàn None bị Streamlit đổi thành chữ "None"


# ---- bảng: ô đã sửa chưa lưu (đệm) phủ lên dòng đang hiện
sua = st.session_state.setdefault(SUA, {}).setdefault(so, {})
khung_sua = st.container()       # 'Còn n thửa chưa lưu' ngay trên bảng (điền sau khi gộp ô vừa sửa của lượt này)
# key theo đúng các thửa đang hiện (bảng ghi ô sửa theo vị trí dòng): lọc / trang / nạp lại đổi tập dòng → bảng mới, ô đã sửa còn ở đệm
nap = st.session_state.get(NAP, 0)
dau = hashlib.sha1('\n'.join(r['Mã tờ-thửa'] for r in chunk).encode()).hexdigest()[:16]
key_bang = f'editor_{nap}_{dau}'
truoc = st.session_state.setdefault(BANG, {}).get(so)
if truoc and truoc[0] == nap and truoc[1] != key_bang:
    # Tập dòng đổi đúng lượt có ô vừa sửa (Bước 2 / máy khác vừa thêm dòng khớp lọc): ô đó chỉ còn trong trạng thái bảng cũ → gộp vào
    # đệm theo Mã tờ-thửa ở vị trí dòng cũ trước khi vẽ bảng mới (gộp lại ô đã có trong đệm không đổi gì)
    theo_khoa = {r['Mã tờ-thửa']: r for r in rows}
    hien_cu, sua_cu = [], []
    for i, o in ((st.session_state.get(truoc[1]) or {}).get('edited_rows') or {}).items():
        m = truoc[2][int(i)] if int(i) < len(truoc[2]) else None
        if m in theo_khoa:
            hien_cu.append({**theo_khoa[m], **{c: v for c, (_, v) in sua.get(m, {}).items()}})
            sua_cu.append({**hien_cu[-1], **o})
    tracker_io.gop_sua(sua, rows, hien_cu, sua_cu)
hien = [{MO_COT: _url_mo(r), **r, **{c: m for c, (_, m) in sua.get(r['Mã tờ-thửa'], {}).items()}} for r in chunk]
col_cfg = {c: st.column_config.TextColumn(c, disabled=True) for c in ['STT'] + T.SOURCE_COLUMNS + [T.CHECK_COLUMN]}
# Cột Mở hồ sơ ghim đầu bảng, không lưu vào sổ (diff / gop_sua chỉ xét cột vàng); dòng không có mã hồ sơ thì ô trống
col_cfg[MO_COT] = st.column_config.LinkColumn(MO_COT, display_text='Mở', disabled=True, pinned=True, width='small',
                                              help='Bấm để mở bộ hồ sơ của dòng (theo mã ở Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ): '
                                                   + ('thư mục hồ sơ trên Drive' if KHO else 'thư mục dot/<phiên>/ho_so/<mã> trong Explorer'))
for c in T.MANUAL_COLUMNS:
    if c in thieu:                                           # sổ chưa có cột này (cấu trúc cũ): không lưu được → khóa
        col_cfg[c] = st.column_config.TextColumn(c, disabled=True)
    elif c in T.DROPDOWNS:
        col_cfg[c] = st.column_config.SelectboxColumn(c, options=T.DROPDOWNS[c], required=False)
    else:
        col_cfg[c] = st.column_config.TextColumn(c)
# Cột ẩn sẵn (06/11/2026, người dùng yêu cầu): vẫn có trong sổ, bật lại ở menu hiện/ẩn cột trên thanh công cụ của bảng
for c in AN_MAC_DINH:
    col_cfg[c]['hidden'] = True
# Bảng cao lấp hết khung nhìn tới thanh phân trang (03/11/2026, người dùng yêu cầu; trước cố định 560 px để trống nửa dưới màn hình):
# key bảng đổi theo lượt nên chọn theo tiền tố st-key-editor_; khối bao cao theo nội dung, khung bảng + vùng vẽ lưới = khung nhìn trừ
# 200 px (hàng lọc ~108 px + thanh phân trang ~56 px + đệm dưới), tối thiểu 320 px. Lưới (glide) tự vẽ lại theo chiều cao mới.
st.html("""<style>
[class*="st-key-editor_"] { height: auto !important; }
[class*="st-key-editor_"] :is([data-testid="stFullScreenFrame"], [data-testid="stDataFrame"], [data-testid="stDataFrameResizable"]) {
    height: max(320px, calc(100vh - 200px)) !important; }
</style>""")
edited = st.data_editor(hien, column_config=col_cfg, num_rows='fixed', width='stretch', height=560, key=key_bang)
st.session_state[BANG][so] = (nap, key_bang, [r['Mã tờ-thửa'] for r in chunk])
_thanh_trang()
tracker_io.gop_sua(sua, rows, hien, edited)
changes = {key: {c: m for c, (_, m) in o.items()} for key, o in sua.items()}
if changes:
    khung_sua.warning(f'Còn {len(changes)} thửa chưa lưu — đổi lọc, ô Tìm hay trang vẫn giữ; bấm "Lưu vào sổ theo dõi" dưới bảng để ghi, '
                      '"↻ Đọc lại" để bỏ.')
bao = st.session_state.pop(BAO, None) if changes else st.session_state.get(BAO)
if bao and not changes:
    with khung_bao:
        if bao['ghi']:
            st.success(f'Đã lưu {len({x[0] for x in bao["ghi"]})} thửa lên Google Sheet.')
        if bao.get('ghi_may'):
            st.success(f'Đã lưu {bao["ghi_may"]} thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn).')
        for x in bao['xung_dot']:
            st.warning(f'{x["khoa"]} — "{x["cot"]}": {x["ly_do"]}' + (f' (trên Sheet giờ là "{x.get("hien_tai")}")' if 'hien_tai' in x else '')
                       + ' — không ghi đè, xem lại rồi sửa nếu cần.')
        if bao['khong_co']:
            st.error(f'Không còn trong sổ (ai đó đã xóa dòng?): {", ".join(bao["khong_co"])}')
        for c in bao['canh_bao']:
            st.warning(c)
if changes:
    st.info(f'{len(changes)} thửa có thay đổi chưa lưu: ' + ', '.join(list(changes)[:10]) + (' …' if len(changes) > 10 else ''))
    theo_khoa = {r['Mã tờ-thửa']: r for r in rows}
    for key, d in changes.items():
        warn = tracker_io.check_rules({**theo_khoa.get(key, {}), **d})
        if warn:
            st.warning(f'{key}: {warn}')
    errors = tracker_io.validate(changes)
    for e in errors:
        st.error(e)
    if st.button('Lưu vào sổ theo dõi', type='primary', disabled=bool(errors)):
        if KHO:                                 # Bước 2 chỉ thêm dòng và ghi cột của máy → lưu được cả khi Bước 2 đang chạy
            try:
                kq = tracker_io.apply_changes_kho(b, t, changes, {key: {c: g for c, (g, _) in o.items()} for key, o in sua.items()})
            except (KhoLoi, ValueError) as e:
                st.error(f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (thay đổi vẫn còn trên bảng)')
            else:
                _load_kho.clear()
                tracker_io.quen_so_kho()
                _bo_dem()
                st.session_state[BAO] = {'ghi': kq.ghi, 'xung_dot': kq.xung_dot, 'khong_co': kq.khong_co, 'canh_bao': kq.canh_bao}
                st.rerun()
        elif doi := tracker_io.doi_ngoai(sua, rows):     # ô đang sửa đã bị ghi ngoài sau khi bắt đầu sửa (ô khác đổi thì vẫn lưu)
            st.error('File đã bị sửa ngoài (Excel?) sau khi nạp: ' + ', '.join(f'{x} "{c}"' for x, c in doi[:10])
                     + (' …' if len(doi) > 10 else '') + ' — bấm ↻ Đọc lại rồi sửa lại.')
        elif get_runner().is_running() and '2_gcn_tracker' in ' '.join(get_runner().status()['argv']):
            st.error('Bước 2 đang chạy trên sổ này, chờ xong.')
        else:
            khong_co = [key for key in changes if key not in theo_khoa]     # dòng đã bị xóa / đổi mã trong Excel: ghi phần còn lại, báo
            con = {key: d for key, d in changes.items() if key in theo_khoa}
            try:
                n = tracker_io.apply_changes(path, con, sheet=sheet) if con else 0
                _load.clear()
                _bo_dem()
                # Câu 'Đã lưu' qua session_state như chế độ kho: st.success ngay trước st.rerun() không bao giờ tới trình duyệt
                st.session_state[BAO] = {'ghi': [], 'ghi_may': n, 'xung_dot': [], 'khong_co': khong_co, 'canh_bao': []}
                st.rerun()
            except PermissionError:
                st.error('Không ghi được: file đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).')
            except tracker_io.SoDaDoi:
                st.error('Sổ vừa được ghi ở nơi khác (Bước 2 chạy ngoài app, Excel…) trong lúc lưu — chưa ghi gì; bấm Lưu lại '
                         '(thay đổi vẫn còn trên bảng).')
            except (KeyError, ValueError) as e:              # dòng trống Mã tờ-thửa / thửa không còn trong sổ (tracker_io.apply_changes)
                st.error(f'Không lưu được: {e.args[0] if e.args else e} (chưa ghi gì; thay đổi vẫn còn trên bảng).')
            except OSError as e:
                st.error(f'Không ghi được sổ: {thong_bao.cau_loi(e)} — thay đổi vẫn còn trên bảng, bấm Lưu lại.')
