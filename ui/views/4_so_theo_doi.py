"""Trang Sổ theo dõi: lọc, sửa cột vàng trên bảng, lưu lại (ui/core/tracker_io.py) — file xlsx giữ định dạng trên máy, hoặc Google
Sheet trên kho khi KHO_BACKEND=drive (ghi kèm giá trị lúc nạp: ô người khác vừa sửa trên trình duyệt không bị đè)."""

import streamlit as st

from core import paths, tracker_io
from core.runner import get_runner

T = tracker_io.T
PAGE = 500
KHO = tracker_io.tren_kho()
BAO = 'so_theo_doi_bao'

if KHO:
    from kho.dinh_danh import SHEET
    from kho.loi import KhoLoi

    @st.cache_resource(show_spinner='Đang kết nối kho Drive…', ttl=1800)
    def _ket_noi():
        return tracker_io.ket_noi_kho()

    @st.cache_data(show_spinner='Đang đọc sổ trên kho…', ttl=600)
    def _load_kho(file_id, phien_ban, _b, _t):
        rows = tracker_io.load_kho(_b, _t)
        return rows, [tracker_io.khoa_tim(r) for r in rows]      # khóa tìm không dấu tính sẵn cùng lượt nạp

    try:
        k, b = _ket_noi()
        t = tracker_io.so_kho(k, paths.config.DIA_BAN)
    except KhoLoi as e:
        st.error(f'Không đọc được sổ trên kho Drive: {e}')
        st.stop()
    if t is None:
        st.warning('Chưa có sổ theo dõi trên kho. Chạy Bước 2 ở trang Chạy bước Excel.')
        st.stop()
    if t.kieu != SHEET:
        st.warning('Sổ theo dõi trên kho còn là file .xlsx — chạy Bước 2 một lần để chuyển thành Google Sheet rồi sửa ở đây.')
        st.stop()
    (rows, tim), nhan = _load_kho(t.id, t.phien_ban, b, t), t.phien_ban
    c1, c2 = st.columns([5, 1])
    c1.caption(f'Google Sheet {t.duong_dan} trên kho — {len(rows)} thửa; cột xanh từ Bước 1 (khóa), cột vàng sửa được; ô người khác '
               'vừa sửa trên trình duyệt không bị đè. Lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet.')
    c2.link_button('Mở Google Sheet', f'https://docs.google.com/spreadsheets/d/{t.id}/edit')
else:
    path = paths.tracker_path()
    if not path.exists():
        st.warning('Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.')
        st.stop()

    @st.cache_data(show_spinner='Đang đọc sổ…')
    def _load(path_str, mtime):
        rows, m = tracker_io.load(path_str)
        return rows, m, [tracker_io.khoa_tim(r) for r in rows]   # khóa tìm không dấu tính sẵn cùng lượt nạp

    rows, nhan, tim = _load(str(path), path.stat().st_mtime)
    st.caption(f'{paths.rel(path)} — {len(rows)} thửa; cột xanh từ Bước 1 (khóa), cột vàng sửa được; sao lưu trước mỗi lần ghi.')

khung_bao = st.container()       # kết quả lần Lưu trước trên kho: giữ qua các lượt chạy lại tới khi người dùng sửa tiếp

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

# ---- bảng
col_cfg = {c: st.column_config.TextColumn(c, disabled=True) for c in ['STT'] + T.SOURCE_COLUMNS + [T.CHECK_COLUMN]}
for c in T.MANUAL_COLUMNS:
    if c in T.DROPDOWNS:
        col_cfg[c] = st.column_config.SelectboxColumn(c, options=T.DROPDOWNS[c], required=False)
    else:
        col_cfg[c] = st.column_config.TextColumn(c)
edited = st.data_editor(chunk, column_config=col_cfg, num_rows='fixed', use_container_width=True, height=560,
                        key=f'editor_{page}_{nhan}_{f_xm}_{f_gcn}_{f_txt}_{f_canh_bao}')
changes = tracker_io.diff(chunk, edited)
bao = st.session_state.pop(BAO, None) if changes else st.session_state.get(BAO)
if bao and not changes:
    with khung_bao:
        if bao['ghi']:
            st.success(f'Đã lưu {len({x[0] for x in bao["ghi"]})} thửa lên Google Sheet.')
        for x in bao['xung_dot']:
            st.warning(f'{x["khoa"]} — "{x["cot"]}": {x["ly_do"]}' + (f' (trên Sheet giờ là "{x.get("hien_tai")}")' if 'hien_tai' in x else '')
                       + ' — không ghi đè, xem lại rồi sửa nếu cần.')
        if bao['khong_co']:
            st.error(f'Không còn trong sổ (ai đó đã xóa dòng?): {", ".join(bao["khong_co"])}')
        for c in bao['canh_bao']:
            st.warning(c)
if changes:
    st.info(f'{len(changes)} thửa có thay đổi chưa lưu: ' + ', '.join(list(changes)[:10]) + (' …' if len(changes) > 10 else ''))
    for key, d in changes.items():
        warn = tracker_io.check_rules({**next(r for r in chunk if r['Mã tờ-thửa'] == key), **d})
        if warn:
            st.warning(f'{key}: {warn}')
    errors = tracker_io.validate(changes)
    for e in errors:
        st.error(e)
    if st.button('Lưu vào sổ theo dõi', type='primary', disabled=bool(errors)):
        if KHO:                                 # Bước 2 chỉ thêm dòng và ghi cột của máy → lưu được cả khi Bước 2 đang chạy
            try:
                kq = tracker_io.apply_changes_kho(b, t, changes, {r['Mã tờ-thửa']: r for r in chunk})
            except (KhoLoi, ValueError) as e:
                st.error(f'Không lưu được lên kho: {e} (thay đổi vẫn còn trên bảng)')
            else:
                _load_kho.clear()
                st.session_state[BAO] = {'ghi': kq.ghi, 'xung_dot': kq.xung_dot, 'khong_co': kq.khong_co, 'canh_bao': kq.canh_bao}
                st.rerun()
        elif path.stat().st_mtime != nhan:
            st.error('File đã bị sửa ngoài (Excel?) sau khi nạp — bấm Làm mới rồi sửa lại.')
        elif get_runner().is_running() and '2_gcn_tracker' in ' '.join(get_runner().status()['argv']):
            st.error('Bước 2 đang chạy trên sổ này, chờ xong.')
        else:
            try:
                n = tracker_io.apply_changes(path, changes)
                _load.clear()
                st.success(f'Đã lưu {n} thửa (bản sao lưu ở theo_doi/sao_luu/ của địa bàn).')
                st.rerun()
            except PermissionError:
                st.error('Không ghi được: file đang mở trong Excel. Đóng Excel rồi bấm Lưu lại (thay đổi vẫn còn trên bảng).')
if st.button('Làm mới từ kho' if KHO else 'Làm mới từ file'):
    (_load_kho if KHO else _load).clear()
    st.session_state.pop(BAO, None)
    st.rerun()
