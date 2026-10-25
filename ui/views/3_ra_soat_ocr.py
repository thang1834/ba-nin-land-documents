"""Trang Rà soát OCR: xem từng dòng người–thửa cạnh ảnh trang (khung ảnh core/image_viewer: phóng, kéo, ◀ ▶, toàn màn hình),
sửa giá trị, đặt trạng thái, lưu vào ra_soat.xlsx. Logic thuần Python ở core/ra_soat.py."""

import html

import streamlit as st
import streamlit.components.v1 as components

from core import image_viewer, images, paths, ra_soat
from core.runner import get_runner
from ocr import review

if flash := st.session_state.pop('ra_soat_flash', None):
    st.toast(flash, icon='✅')
batches = paths.list_batches()
if not batches:
    st.warning('Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR.')
    st.stop()
# Gọn phía trên để form + ảnh nằm trọn một màn: bớt đệm trên của trang, khoảng cách khối, vấn đề dạng chip
st.markdown("""<style>
.block-container { padding-top: 1.2rem; padding-bottom: .5rem; }
div[data-testid="stVerticalBlock"] { gap: .55rem; }
.vd-chips { display: flex; flex-wrap: wrap; gap: 4px 6px; margin: 0 0 4px; }
.vd-chips span { background: #fff8e1; border: 1px solid #f0d77a; color: #6d4c00; border-radius: 6px; padding: 2px 8px; font-size: 13px; line-height: 1.35; }
</style>""", unsafe_allow_html=True)
s1, s2, s3, s4 = st.columns([2, 2, 3, 4])                 # một hàng: Đợt · Bảng · Hồ sơ · Dòng (hai ô sau điền khi đã lọc)
batch_id = s1.selectbox('Phiên', [b for b, _ in batches], format_func=lambda b: b + ('' if dict(batches)[b] else ' (đang chạy / dở dang)'))
sheets = paths.list_ra_soat(batch_id)
if not sheets:
    st.warning('Phiên này chưa có bảng rà soát.')
    st.stop()
sheet = s2.selectbox('Bảng rà soát', sheets, format_func=lambda p: p.name)
H = 620                                          # khung ảnh + cột form vừa màn 1080 cùng phần đầu trang; toàn màn hình thật: F / ⛶ trên ảnh
bdir = images.batch_dir(batch_id)


@st.cache_data(show_spinner='Đang đọc bảng rà soát…')
def _rows(path_str, mtime):
    return review.read_review(path_str, full=True)


@st.cache_data(max_entries=120, show_spinner=False)
def _jpeg(path_str, mtime, rotate, side):
    return images.thumb_bytes(path_str, max_side=side, rotate=rotate)


@st.cache_data(show_spinner=False)
def _ho_so(json_str, mtime):
    return images.ho_so_pages(json_str)


@st.cache_data(max_entries=8, show_spinner='Đang dựng ảnh…')
def _viewer_html(key, row_id, spec):
    # spec: tuple((label, kind, k, path, mtime, rotate, text, text_focus), …) — rerun cùng dòng không base64 lại
    pages = [{'label': a, 'kind': b, 'k': c, 'jpeg': _jpeg(p, m, r, image_viewer.SIDE), 'text': t, 'text_focus': f}
             for a, b, c, p, m, r, t, f in spec]
    return image_viewer.render(pages, key, row_id)


mtime = sheet.stat().st_mtime
rows = _rows(str(sheet), mtime)
if not rows:
    st.info('Bảng trống.')
    st.stop()

# ---- bộ lọc (popover), thống kê, làm mới
f0, f1, f2, f3 = st.columns([1, 8, 1, 0.35], vertical_alignment='center')
with f3.popover('?', help='Hướng dẫn và phím tắt', width='stretch'):
    st.markdown(ra_soat.HUONG_DAN_NGAN)
with f0.popover('Bộ lọc', width='stretch'):
    f_status = st.multiselect('Trạng thái', review.STATUSES, default=[review.STATUS_CHUA], key='ra_soat_f_status')
    f_ma = st.selectbox('Mã hồ sơ', ['(tất cả)'] + sorted({r['_ma_ho_so'] for r in rows}), key='ra_soat_f_ma')
    f_thieu = st.checkbox('Chỉ dòng thiếu C/D/I/J', key='ra_soat_f_thieu')
view = [r for r in rows if (not f_status or r['_trang_thai'] in f_status) and (f_ma == '(tất cả)' or r['_ma_ho_so'] == f_ma)
        and (not f_thieu or not r['_phan_loai'].startswith('Đủ'))]
thong_ke = (f'{len(view)} / {len(rows)} dòng · Đã kiểm {sum(r["_trang_thai"] == review.STATUS_DA for r in rows)} · '
            f'Loại bỏ {sum(r["_trang_thai"] == review.STATUS_LOAI for r in rows)} · Chưa kiểm {sum(r["_trang_thai"] == review.STATUS_CHUA for r in rows)}')
if f2.button('Làm mới', help='Đọc lại bảng từ file sau khi sửa bằng Excel', width='stretch'):
    _rows.clear()
    _ho_so.clear()
    st.rerun()
if not view:
    f1.caption(thong_ke)
    st.info('Không có dòng khớp bộ lọc.')
    st.stop()

# ---- chọn dòng: nhớ theo _id (không theo vị trí) nên lưu xong dòng rời bộ lọc vẫn sang đúng dòng kế
key_cur, key_pos = f'cur_{batch_id}_{sheet.name}', f'pos_{batch_id}_{sheet.name}'
idx = ra_soat.chi_so_dong(view, st.session_state.get(key_cur), st.session_state.get(key_pos, 0))
# Hai ô có key (Hồ sơ → Dòng trong hồ sơ). Ô không key lấy id từ (nhãn, lựa chọn, index) nên khi index trùng lại sẽ trả về lựa chọn
# cũ của người dùng (bật ngược về dòng vừa lưu). Ở đây: sau khi lưu (cờ rs_nhay) hoặc giá trị ô không còn hợp lệ → đặt ô theo dòng
# hiện tại TRƯỚC khi tạo widget; còn lại ô dẫn: người dùng đổi ô là dòng hiện tại đổi theo.
theo_ho_so = {}
for i, r in enumerate(view):
    theo_ho_so.setdefault(r['_ma_ho_so'], []).append(i)
ma_ds = list(theo_ho_so)
k_hs, k_dong = f'rs_hs_{batch_id}_{sheet.name}', f'rs_dong_{batch_id}_{sheet.name}'
nhay = st.session_state.pop('rs_nhay', False)
if nhay or st.session_state.get(k_hs) not in ma_ds:
    st.session_state[k_hs] = view[idx]['_ma_ho_so']
    st.session_state[k_dong] = idx
ma = s3.selectbox('Hồ sơ', ma_ds, key=k_hs, format_func=lambda m: ra_soat.nhan_ho_so(m, [view[i] for i in theo_ho_so[m]]))
dong = theo_ho_so[ma]
if ma != view[idx]['_ma_ho_so']:                      # người dùng đổi hồ sơ → dòng đầu của hồ sơ đó
    st.session_state[k_dong] = dong[0]
elif st.session_state.get(k_dong) not in dong:
    st.session_state[k_dong] = idx if idx in dong else dong[0]
idx = s4.selectbox('Dòng người–thửa trong hồ sơ', dong, key=k_dong, format_func=lambda i: ra_soat.nhan_dong(view[i]))
st.session_state[key_cur], st.session_state[key_pos] = view[idx]['_id'], idx
row = view[idx]

# ---- tiêu đề dòng + vấn đề Bước 4 phát hiện: trải ngang phía trên để cột form bên dưới thoáng
f1.markdown(f'<span style="color:#808495;font-size:14px">{html.escape(str(thong_ke))} &nbsp;·&nbsp;</span> **{html.escape(str(row["_id"]))}** · '
            f'{html.escape(str(row["_rel"]))} · {html.escape(str(row["_phan_loai"]))}',
            unsafe_allow_html=True)
if row['_issues']:                       # chip gọn, trải ngang (thay hộp warning cao) để form + ảnh nằm trọn màn hình
    st.markdown('<div class="vd-chips">' + ''.join(f'<span>{html.escape(v)}</span>' for v in row['_issues'].split(' | ')) + '</div>',
                unsafe_allow_html=True)

left, right = st.columns([2, 3], vertical_alignment='top')

# ---- ảnh: mọi trang GCN rồi GT của dòng trong một khung, xoay sẵn theo góc Bước 4
with right:
    pages = image_viewer.danh_sach_trang(bdir, row)
    jpath = images.ho_so_json(bdir, row['_ma_ho_so'])
    hs = _ho_so(str(jpath), jpath.stat().st_mtime if jpath.exists() else 0)
    spec = tuple((p['label'], p['kind'], p['k'], str(p['path']), p['path'].stat().st_mtime,
                  hs.get((p['file'], p['page']), {}).get('rotation', 0),
                  hs.get((p['file'], p['page']), {}).get('text', ''), hs.get((p['file'], p['page']), {}).get('text_focus', ''))
                 for p in pages)
    html_xem = _viewer_html(f'{batch_id}/{sheet.name}', row['_id'], spec)      # không đè module `html` (html.escape ở trên)
    components.html(html_xem, height=H, scrolling=False)
    v1, v2 = st.columns([1, 4], vertical_alignment='center')
    if v1.button('⛶ Mở rộng', help='Mở ảnh trong hộp thoại rộng; toàn màn hình thật: bấm vào ảnh rồi F hoặc nút ⛶', width='stretch'):
        @st.dialog(f'Ảnh {row["_id"]}', width='large')
        def _mo_rong():
            components.html(html_xem, height=640, scrolling=False)     # vừa màn 768 px; muốn lớn hơn dùng F / ⛶ toàn màn hình
        _mo_rong()
    v2.caption('Phím tắt ngoài ảnh: Ctrl+Enter lưu · Ctrl+Shift+Enter lưu và sang dòng kế')

# ---- form dòng (cuộn riêng, cao bằng khung ảnh)
with left.container(height=H, border=False):
    wk = lambda c: ra_soat.widget_key(c, row['_id'], mtime)  # noqa: E731  — mtime đổi (lưu / làm mới) → widget nạp lại từ file
    with st.form(f'form_{row["_id"]}'):
        status = st.radio('Trạng thái rà soát', review.STATUSES, index=review.STATUSES.index(row['_trang_thai']), horizontal=True, key=wk('_tt'))
        note = st.text_input('Ghi chú người kiểm', value=row['_ghi_chu_kiem'], key=wk('_gc'))
        s1, s2 = st.columns(2)
        save = s1.form_submit_button('Lưu', type='primary', shortcut='Ctrl+Enter', width='stretch')
        save_next = s2.form_submit_button('Lưu và sang dòng kế', shortcut='Ctrl+Shift+Enter', width='stretch')
        vals = {}
        cols = st.columns(2)
        for i, (c, name) in enumerate(review.DATA_COLUMNS):
            if c.startswith('_'):
                continue
            label = f'{c} · {name}' + (' 🟨' if c in row['_yellow'] else '')
            w, v = cols[i % 2], ra_soat.gia_tri_widget(c, row.get(c, ''))
            if c in review.DATE_COLS:
                vals[c] = w.date_input(label, value=v, format='DD/MM/YYYY', key=wk(c))
            elif c in review.NUM_COLS:
                vals[c] = w.number_input(label, value=v, step=0.1, format='%.1f', key=wk(c))
            else:
                vals[c] = w.text_input(label, value=v, key=wk(c))
    if save or save_next:
        changes = ra_soat.tinh_thay_doi(row, vals, status, note)
        if not changes:
            st.info('Không có gì thay đổi.')
        elif sheet.stat().st_mtime != mtime:
            st.error('Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm Làm mới.')
        elif get_runner().is_running() and batch_id in get_runner().status()['argv']:
            st.error('Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.')
        else:
            next_id = ra_soat.dong_ke_id(view, idx)          # tính trước khi lưu: lưu xong dòng có thể rời bộ lọc
            try:
                review.update_review(sheet, {row['_id']: changes}, backup_dir=paths.thu_muc_dot(batch_id)['RA_SOAT_BACKUP'])
                _rows.clear()
                if save_next and next_id:
                    st.session_state[key_cur] = next_id
                st.session_state['rs_nhay'] = True                # lượt sau đặt ô Hồ sơ/Dòng theo dòng hiện tại
                st.session_state['ra_soat_flash'] = f'Đã lưu {row["_id"]}'
                st.rerun()
            except PermissionError:
                st.error('Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi Lưu lại.')
    with st.expander('Thêm dòng tay (người/thửa máy không đọc được)'):
        with st.form('them_dong'):
            ma = st.text_input('Mã hồ sơ', value=row['_ma_ho_so'])
            h = st.text_input('H · Họ và tên')
            i_ = st.text_input('I · Số định danh / CCCD')
            j = st.date_input('J · Ngày sinh', value=None, format='DD/MM/YYYY')
            ghi = st.text_input('Ghi chú người kiểm', value='Thêm tay theo ảnh')
            if st.form_submit_button('Thêm dòng'):
                try:
                    review.update_review(sheet, {}, new_rows=[{'_ma_ho_so': ma, 'H': h, 'I': i_, 'J': j, 'C': row.get('C', ''), 'D': row.get('D', ''),
                                                               'T': row.get('T', ''), 'U': row.get('U', ''), 'AA': row.get('AA', ''), 'AY': 'Loại 4', '_ghi_chu': ghi}],
                                         backup_dir=paths.thu_muc_dot(batch_id)['RA_SOAT_BACKUP'])
                    _rows.clear()
                    st.session_state['ra_soat_flash'] = f'Đã thêm dòng cho {ma}'
                    st.rerun()
                except PermissionError:
                    st.error('Bảng đang mở trong Excel.')
