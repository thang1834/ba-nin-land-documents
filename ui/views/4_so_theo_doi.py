"""Trang Sổ theo dõi: lọc, sửa cột vàng trên bảng, lưu lại file giữ định dạng (ui/core/tracker_io.py)."""

import streamlit as st

from core import paths, tracker_io
from core.runner import get_runner

T = tracker_io.T
PAGE = 500

path = paths.tracker_path()
if not path.exists():
    st.warning('Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel.')
    st.stop()


@st.cache_data(show_spinner='Đang đọc sổ…')
def _load(path_str, mtime):
    rows, m = tracker_io.load(path_str)
    return rows, m


rows, mtime = _load(str(path), path.stat().st_mtime)
st.caption(f'{paths.rel(path)} — {len(rows)} thửa; cột xanh từ Bước 1 (khóa), cột vàng sửa được; sao lưu trước mỗi lần ghi.')

# ---- bộ lọc
c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
f_xm = c1.selectbox('Xác minh chủ', ['(tất cả)'] + T.DROPDOWNS['Xác minh chủ'])
f_gcn = c2.selectbox('Tình trạng cấp GCN', ['(tất cả)'] + T.DROPDOWNS['Tình trạng cấp GCN'])
f_txt = c3.text_input('Tìm Mã tờ-thửa / Tên chủ / Thông tin chủ')
f_canh_bao = c4.checkbox('Chỉ dòng có cảnh báo')
view = [r for r in rows
        if (f_xm == '(tất cả)' or r['Xác minh chủ'] == f_xm) and (f_gcn == '(tất cả)' or r['Tình trạng cấp GCN'] == f_gcn)
        and (not f_txt or f_txt.lower() in f"{r['Mã tờ-thửa']} {r['Tên chủ']} {r['Thông tin chủ']}".lower())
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
                        key=f'editor_{page}_{mtime}_{f_xm}_{f_gcn}_{f_txt}_{f_canh_bao}')
changes = tracker_io.diff(chunk, edited)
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
        if path.stat().st_mtime != mtime:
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
if st.button('Làm mới từ file'):
    _load.clear()
    st.rerun()
