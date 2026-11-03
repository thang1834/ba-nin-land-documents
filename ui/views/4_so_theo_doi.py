"""Trang Sổ theo dõi: lọc, sửa cột vàng trên bảng, lưu lại (ui/core/tracker_io.py) — file xlsx giữ định dạng trên máy, hoặc Google
Sheet trên kho khi KHO_BACKEND=drive (ghi kèm giá trị lúc nạp: ô người khác vừa sửa trên trình duyệt không bị đè). Ô đã sửa chưa lưu
nằm ở đệm theo Mã tờ-thửa (session_state, tracker_io.gop_sua): đổi lọc / ô Tìm / trang, sổ được ghi ở nơi khác không xóa ô đang sửa."""

import hashlib

import streamlit as st

from core import paths, thong_bao, tracker_io
from core.runner import get_runner

T = tracker_io.T
PAGE = 500
KHO = tracker_io.tren_kho()
BAO = 'so_theo_doi_bao'
SUA = 'so_sua_cho'      # {sổ: đệm tracker_io.gop_sua} — ô vàng đã sửa chưa lưu, giữ qua lọc / tìm / trang / nạp lại tới khi Lưu, ↻ Đọc lại
NAP = 'so_nap'          # số lần Lưu / ↻ Đọc lại: nằm trong key bảng → bảng vẽ mới, bỏ ô sửa của bảng cũ (đệm đã ghi hoặc đã bỏ)
# bảng trên trang không tô màu cột (column_config của Streamlit không có màu nền): nói cột nào khóa, màu là của file Excel (T6-204)
CAC_COT = ('cột từ Bước 1 (STT … Sheet nguồn) và cột Kiểm tra bị khóa — xanh trong file Excel; cột nhập tay (Đồng sử dụng … Ghi chú, '
           'vàng trong file Excel) sửa ngay trên bảng;')
BANG = 'so_bang_truoc'  # {sổ: (so_nap, key bảng, Mã tờ-thửa theo vị trí dòng)} của bảng vẽ lượt trước — đọc ô sửa khi tập dòng đổi

if KHO:
    from core import kho_ui
    from kho.dinh_danh import SHEET
    from kho.kho import Kho as _Kho
    from kho.loi import KhoLoi

    @st.cache_resource(show_spinner='Đang kết nối kho Drive…', ttl=1800)
    def _ket_noi(moc, lop_kho):
        """moc = mốc đăng nhập (kho_ui.moc_dang_nhap): đăng xuất / đổi Gmail / đăng nhập lại → kết nối mới. lop_kho = id(lớp Kho đang
        nạp): sửa code + F5 (core/nap_lai gỡ gói kho) → kết nối mới bằng lớp mới, không dùng tiếp Kho của module cũ (như 5_ban_do.py)."""
        return tracker_io.ket_noi_kho()

    @st.cache_data(show_spinner='Đang đọc sổ trên kho…', ttl=600, max_entries=2)   # mỗi phiên bản Drive mới không giữ thêm bản cũ (RV-4)
    def _load_kho(file_id, phien_ban, _b, _t):
        rows = tracker_io.load_kho(_b, _t)
        return rows, [tracker_io.khoa_tim(r) for r in rows]      # khóa tìm không dấu tính sẵn cùng lượt nạp

    try:                                 # mọi lời đọc kho của lượt (kết nối, tìm sổ, đọc Sheet): lỗi kho → một câu, không traceback
        k, b = _ket_noi(kho_ui.moc_dang_nhap(), id(_Kho))
        t = tracker_io.so_kho_nho(k, paths.config.DIA_BAN)           # phiên bản sổ nhớ 15 s (Lưu / ↻ bỏ nhớ)
        if t is None:
            st.warning('Chưa có sổ theo dõi trên kho. Chạy Bước 2 ở trang Chạy bước Excel.')
            st.stop()
        if t.kieu != SHEET:
            st.warning('Sổ theo dõi trên kho còn là file .xlsx — chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây.')
            st.stop()
        (rows, tim), so = _load_kho(t.id, t.phien_ban, b, t), t.id
    except KhoLoi as e:
        st.error(f'Không đọc được sổ trên kho Drive: {thong_bao.cau_loi(e)} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng '
                 'nhập thì bấm "Đăng nhập lại" ở thanh bên.')
        st.stop()
    c1, c2 = st.columns([5, 1])
    c1.caption(f'Google Sheet {t.duong_dan} trên kho — {len(rows)} thửa; {CAC_COT} ô người khác vừa sửa trên trình duyệt không bị đè. '
               'Lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet.')
    c2.link_button('Mở Google Sheet', f'https://docs.google.com/spreadsheets/d/{t.id}/edit')
else:
    path = paths.tracker_path()
    if not path.exists():
        st.warning('Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.')
        st.stop()

    @st.cache_data(show_spinner='Đang đọc sổ…', max_entries=2)     # sổ đổi ngoài trang (mtime mới) không giữ thêm bản cũ (RV-4)
    def _load(path_str, mtime):
        rows, m = tracker_io.load(path_str)
        return rows, m, [tracker_io.khoa_tim(r) for r in rows]   # khóa tìm không dấu tính sẵn cùng lượt nạp

    try:
        (rows, _, tim), so = _load(str(path), path.stat().st_mtime), str(path)
    except ValueError as e:              # sổ không có sheet THEO DÕI (đổi tên / xóa trong Excel): tracker_io.load nói cách xử lý
        st.error(thong_bao.cau_loi(e))
        st.stop()
    st.caption(f'{paths.rel(path)} — {len(rows)} thửa; {CAC_COT} sao lưu trước mỗi lần ghi.')

khung_bao = st.container()       # kết quả lần Lưu trước (máy hoặc kho): giữ qua các lượt chạy lại tới khi người dùng sửa tiếp

# ---- bộ lọc
c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
f_xm = c1.selectbox('Xác minh chủ', ['(tất cả)'] + T.DROPDOWNS['Xác minh chủ'])
f_gcn = c2.selectbox('Tình trạng cấp GCN', ['(tất cả)'] + T.DROPDOWNS['Tình trạng cấp GCN'])
f_txt = c3.text_input('Tìm Mã tờ-thửa / Tên chủ / Thông tin chủ', help='Không cần gõ dấu; dấu gộp hay dấu rời đều khớp')
f_canh_bao = c4.checkbox('Chỉ dòng có cảnh báo')
tim_go = paths.config.khong_dau(f_txt.strip())              # gấp dấu hai phía như tracker_io.khoa_tim
view = [r for r, khoa in zip(rows, tim)
        if (f_xm == '(tất cả)' or r['Xác minh chủ'] == f_xm) and (f_gcn == '(tất cả)' or r['Tình trạng cấp GCN'] == f_gcn)
        and (not tim_go or tim_go in khoa)
        and (not f_canh_bao or r[T.CHECK_COLUMN])]
n_pages = max(1, (len(view) + PAGE - 1) // PAGE)
page = st.number_input(f'Trang (mỗi trang {PAGE} dòng, {len(view)} dòng khớp)', 1, n_pages, 1) if n_pages > 1 else 1
chunk = view[(page - 1) * PAGE: page * PAGE]


def _bo_dem():
    """Lưu xong / ↻ Đọc lại: bỏ đệm sửa của sổ này, bảng vẽ mới."""
    st.session_state[SUA].pop(so, None)
    st.session_state[NAP] = st.session_state.get(NAP, 0) + 1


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
hien = [{**r, **{c: m for c, (_, m) in sua.get(r['Mã tờ-thửa'], {}).items()}} for r in chunk]
col_cfg = {c: st.column_config.TextColumn(c, disabled=True) for c in ['STT'] + T.SOURCE_COLUMNS + [T.CHECK_COLUMN]}
for c in T.MANUAL_COLUMNS:
    if c in T.DROPDOWNS:
        col_cfg[c] = st.column_config.SelectboxColumn(c, options=T.DROPDOWNS[c], required=False)
    else:
        col_cfg[c] = st.column_config.TextColumn(c)
edited = st.data_editor(hien, column_config=col_cfg, num_rows='fixed', width='stretch', height=560, key=key_bang)
st.session_state[BANG][so] = (nap, key_bang, [r['Mã tờ-thửa'] for r in chunk])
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
                n = tracker_io.apply_changes(path, con) if con else 0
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
if st.button('↻ Đọc lại', help='Đọc lại sổ ' + ('trên kho' if KHO else 'từ file') + '; bỏ các ô chưa lưu'):
    (_load_kho if KHO else _load).clear()
    if KHO:
        tracker_io.quen_so_kho()
    _bo_dem()
    st.session_state.pop(BAO, None)
    st.rerun()
