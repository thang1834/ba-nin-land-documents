"""Trang Rà soát OCR: xem từng dòng người–thửa cạnh ảnh trang (khung ảnh core/image_viewer: phóng, kéo, ◀ ▶, toàn màn hình),
sửa giá trị, đặt trạng thái, lưu vào ra_soat.xlsx. Logic thuần Python ở core/ra_soat.py.
Chế độ kho Drive (KHO_BACKEND=drive): phiên và bảng (Google Sheet) liệt kê từ kho, ảnh trang + JSON hồ sơ tải vào bộ nhớ (không ghi
đĩa), lưu thẳng lên Sheet kèm giá trị lúc nạp — ô người khác vừa sửa không bị đè mà báo trùng ngay trên form.
Form nạp lại (khóa widget đổi) chỉ khi chính người kiểm Lưu, Thêm dòng hay bấm ↻ Đọc lại (bộ đếm rs_nap) — người khác sửa bảng, Excel ghi
file không làm mất ô đang gõ; thay đổi so với dòng lúc vẽ form (rs_goc), không so với bản vừa nạp lại."""

import html
from datetime import date

import streamlit as st

from core import image_viewer, images, paths, ra_soat, thong_bao
from core.runner import get_runner
from kho.loi import KhoLoi
from ocr import review
from trang import nhung

KHO = ra_soat.tren_kho()
CANH_BAO = 'rs_canh_bao'                       # cảnh báo lớp bảng của lần Lưu / Thêm dòng trước trên kho (dòng khác bị ghi nhầm…)
if flash := st.session_state.pop('ra_soat_flash', None):
    st.toast(flash, icon='✅')
for _c in st.session_state.get(CANH_BAO, []):  # bền qua st.rerun() tới lần Lưu / Thêm dòng / ↻ Đọc lại sau (như BAO của Sổ theo dõi)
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
# Gọn phía trên để form + ảnh nằm trọn một màn: bớt đệm trên của trang, khoảng cách khối, vấn đề dạng chip
st.markdown("""<style>
.block-container { padding-top: 1.2rem; padding-bottom: .5rem; }
div[data-testid="stVerticalBlock"] { gap: .55rem; }
.vd-chips { display: flex; flex-wrap: wrap; gap: 4px 6px; margin: 0 0 4px; }
.vd-chips span { background: #fff8e1; border: 1px solid #f0d77a; color: #6d4c00; border-radius: 6px; padding: 2px 8px; font-size: 13px; line-height: 1.35; }
</style>""", unsafe_allow_html=True)
# một hàng: Đợt · Bảng · Hồ sơ · Dòng (hai ô sau điền khi đã lọc) · 🗑 xóa dòng (điền khi đã chọn dòng); ➕ thêm dòng chép ở trong form
s1, s2, s3, s4, s5 = st.columns([2, 2, 3, 4, 0.5], vertical_alignment='bottom')
batch_id = s1.selectbox('Phiên', [b for b, _ in batches], format_func=lambda b: b + ('' if dict(batches)[b] else ' (đang chạy / dở dang)'))
sheets = phien[batch_id] if KHO else paths.list_ra_soat(batch_id)
if not sheets:
    st.warning('Phiên này chưa có bảng rà soát — Bước 4 đang chạy thì chờ xong; không thì chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" '
               'ở trang Chạy bước OCR.')
    st.stop()
sheet = s2.selectbox('Bảng rà soát', sheets, format_func=ra_soat.ten_bang)
ten_bang = ra_soat.ten_bang(sheet)
H = 620                                          # khung ảnh + cột form vừa màn 1080 cùng phần đầu trang; toàn màn hình thật: F / ⛶ trên ảnh
bdir = images.batch_dir(batch_id)


@st.cache_data(max_entries=2, show_spinner='Đang đọc bảng rà soát…')     # bảng đổi ngoài trang (mtime mới) không giữ thêm bản cũ (T5-103)
def _rows(path_str, mtime):
    return review.read_review(path_str, full=True)


@st.cache_data(max_entries=120, show_spinner=False)
def _jpeg(path_str, mtime, rotate, side):
    return images.thumb_bytes(path_str, max_side=side, rotate=rotate)


@st.cache_data(max_entries=64, show_spinner=False)
def _ho_so(json_str, mtime):
    return images.ho_so_pages(json_str)


@st.cache_data(show_spinner=False)
def _ma_loai_dat():
    return ra_soat.ma_loai_dat_mau()


@st.cache_data(max_entries=2, show_spinner='Đang đọc bảng rà soát trên kho…')     # mỗi phiên bản Drive mới không giữ thêm bản cũ
def _rows_kho(file_id, phien_ban, _b):
    return ra_soat.xep_dong(review.doc_ra_soat_sheets(_b, BangRef(file_id, review.SHEET), full=True))


@st.cache_data(max_entries=120, show_spinner=False)
def _jpeg_kho(duong_dan, phien_ban, rotate, side):
    return images.thumb_bytes(_ket_noi()[0].doc_bytes(duong_dan), max_side=side, rotate=rotate)


@st.cache_data(max_entries=64, show_spinner=False)
def _ho_so_kho(duong_dan, phien_ban):
    return images.ho_so_pages(_ket_noi()[0].doc_bytes(duong_dan))


@st.cache_data(ttl=300, max_entries=64, show_spinner='Đang tìm ảnh trang trên kho…')
def _trang_kho(dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt):
    return ra_soat.trang_kho(_ket_noi()[0], dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt)


@st.cache_data(max_entries=8, show_spinner='Đang dựng ảnh…')
def _viewer_html(key, row_id, spec):
    # spec: tuple((label, kind, k, path, mtime, rotate, text, text_focus), …) — rerun cùng dòng không base64 lại; trên kho path là
    # đường dẫn logic, mtime là phiên bản Drive
    anh = _jpeg_kho if KHO else _jpeg
    pages = [{'label': a, 'kind': b, 'k': c, 'jpeg': anh(p, m, r, image_viewer.SIDE), 'text': t, 'text_focus': f}
             for a, b, c, p, m, r, t, f in spec]
    return image_viewer.render(pages, key, row_id)


mtime = sheet.phien_ban if KHO else sheet.stat().st_mtime        # nhãn phiên bản của bảng: khóa cache
try:
    rows = _rows_kho(sheet.id, mtime, b) if KHO else _rows(str(sheet), mtime)
except KhoLoi as e:
    _dung_vi_loi_kho(e)
except SystemExit as e:              # bảng cụt / ghi dở / thiếu sheet, cột (review.read_review): báo cách dựng lại, không cụt trang
    st.error(thong_bao.cau_loi(e))
    st.stop()
if not rows:
    st.info('Bảng rà soát trống — Bước 4 không ghi dòng nào cho phiên này; xem log Bước 4 (trang Chạy bước OCR → Lịch sử chạy).')
    st.stop()

# ---- bộ lọc (popover), thống kê, làm mới
NAP = 'rs_nap'          # bộ đếm nạp form: tăng khi chính người này Lưu / Thêm dòng / ↻ Đọc lại → widget nạp lại giá trị trong bảng
f0, f1, f2, f3 = st.columns([1, 8, 1, 0.35], vertical_alignment='center')
with f3.popover('?', help='Hướng dẫn và phím tắt', width='stretch'):
    st.markdown(ra_soat.HUONG_DAN_NGAN)
with f0.popover('Bộ lọc', width='stretch'):
    f_status = st.multiselect('Trạng thái', review.STATUSES, default=[review.STATUS_CHUA], key='ra_soat_f_status',
                              placeholder='Chọn trạng thái')        # không đặt thì bỏ hết lựa chọn hiện chữ Anh 'Choose options'
    f_ma = st.selectbox('Mã hồ sơ', ['(tất cả)'] + sorted({r['_ma_ho_so'] for r in rows}), key='ra_soat_f_ma')
    f_thieu = st.checkbox('Chỉ dòng thiếu C/D/I/J', key='ra_soat_f_thieu')
view = [r for r in rows if (not f_status or r['_trang_thai'] in f_status) and (f_ma == '(tất cả)' or r['_ma_ho_so'] == f_ma)
        and (not f_thieu or not r['_phan_loai'].startswith('Đủ'))]
thong_ke = (f'{len(view)} / {len(rows)} dòng · Đã kiểm {sum(r["_trang_thai"] == review.STATUS_DA for r in rows)} · '
            f'Loại bỏ {sum(r["_trang_thai"] == review.STATUS_LOAI for r in rows)} · Chưa kiểm {sum(r["_trang_thai"] == review.STATUS_CHUA for r in rows)}')
if f2.button('↻ Đọc lại', help='Đọc lại bảng ' + ('trên kho' if KHO else 'từ file sau khi sửa bằng Excel') + '; bỏ các ô đang gõ chưa lưu',
             width='stretch'):
    for c in ((_rows_kho, _phien_kho, _trang_kho, _ho_so_kho) if KHO else (_rows, _ho_so)):
        c.clear()
    st.session_state[NAP] = st.session_state.get(NAP, 0) + 1
    st.session_state.pop(CANH_BAO, None)
    st.rerun()
if not view:
    f1.caption(thong_ke)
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
    f_gcn, f_gt = ra_soat.file_anh(row, rows)      # dòng tay không ghi File GCN/GT → ảnh của dòng máy đọc cùng hồ sơ
    try:                                 # chế độ kho: ảnh trang + JSON hồ sơ tải từ kho — lỗi kho lúc chuyển dòng thì báo, không traceback
        if KHO:
            pages, jtep = _trang_kho(paths.config.DIA_BAN, batch_id, row['_ma_ho_so'], f_gcn, f_gt)
            hs = _ho_so_kho(jtep.duong_dan, jtep.phien_ban) if jtep else {}
            nguon = [(p['tep'].duong_dan, p['tep'].phien_ban) for p in pages]
        else:
            pages = image_viewer.danh_sach_trang(bdir, {**row, '_file_gcn': f_gcn, '_file_gt': f_gt})
            jpath = images.ho_so_json(bdir, row['_ma_ho_so'])
            hs = _ho_so(str(jpath), jpath.stat().st_mtime if jpath.exists() else 0)
            nguon = [(str(p['path']), p['path'].stat().st_mtime) for p in pages]
        spec = tuple((p['label'], p['kind'], p['k'], duong, nhan,
                      hs.get((p['file'], p['page']), {}).get('rotation', 0),
                      hs.get((p['file'], p['page']), {}).get('text', ''), hs.get((p['file'], p['page']), {}).get('text_focus', ''))
                     for p, (duong, nhan) in zip(pages, nguon))
        html_xem = _viewer_html(f'{batch_id}/{ten_bang}', row['_id'], spec)      # không đè module `html` (html.escape ở trên)
    except KhoLoi as e:
        _dung_vi_loi_kho(e, 'ảnh trang trên kho Drive')
    nhung.html(html_xem, height=H)
    v1, v2 = st.columns([1, 4], vertical_alignment='center')
    if v1.button('⛶ Mở rộng', help='Mở ảnh trong hộp thoại rộng; toàn màn hình thật: bấm vào ảnh rồi F hoặc nút ⛶', width='stretch'):
        @st.dialog(f'Ảnh {row["_id"]}', width='large')
        def _mo_rong():
            nhung.html(html_xem, height=640)     # vừa màn 768 px; muốn lớn hơn dùng F / ⛶ toàn màn hình
        _mo_rong()
    v2.caption('Phím tắt ngoài ảnh: Ctrl+Enter lưu · Ctrl+Shift+Enter lưu và sang dòng kế')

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


# ---- 🗑 xóa dòng thừa (ô nhỏ cạnh ô Dòng): hỏi lại trong popover; xóa xong sang dòng kế và nạp lại form — không cần ↻ Đọc lại
with s5.popover('🗑', help='Xóa hẳn dòng người–thửa đang xem khỏi bảng (dòng thừa, trùng)', width='stretch'):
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

with left.container(height=H, border=False):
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
        vals = {}
        ten_cot = dict(review.DATA_COLUMNS)
        # mỗi hàng một st.columns: hàng đôi, bộ ba Loại đất / Diện tích / Nguồn gốc, ô lẻ (X, AY) cả bề ngang
        o_form = [(c, w) for hang in ra_soat.hang_o_form(c for c, _ in review.DATA_COLUMNS if not c.startswith('_'))
                  for c, w in zip(hang, st.columns(len(hang)))]
        for c, w in o_form:
            name = ten_cot[c]
            label = f'{c} · {name}' + (' 🟨' if c in row['_yellow'] else '')
            v = ra_soat.gia_tri_widget(c, goc.get(c, ''))
            if c in review.DATE_COLS:       # ô chữ: dán được, gõ được mọi năm (date_input chỉ cho ±10 năm, không dán) — đọc khi Lưu
                vals[c] = w.text_input(label, value=v, placeholder='dd/mm/yyyy', key=wk(c))
            elif c in review.NUM_COLS:
                vals[c] = w.number_input(label, value=v, step=0.1, format='%.1f', key=wk(c))
            elif c in ('Z', 'AE'):          # chọn mã (phổ biến trước) hoặc gõ mã khác — accept_new_options (02/11/2026)
                ds = ra_soat.lua_chon_loai_dat(v, _ma_loai_dat())
                vals[c] = w.selectbox(label, ds, index=ds.index(v), accept_new_options=True, key=wk(c)) or ''
            elif c == 'K':
                ds = ra_soat.lua_chon_gioi_tinh(v)
                vals[c] = w.selectbox(label, ds, index=ds.index(v), key=wk(c)) or ''
            else:
                vals[c] = w.text_input(label, value=v, key=wk(c))
        # Trạng thái + Ghi chú cuối form (người dùng yêu cầu 02/11/2026: sửa ô xong mới đặt trạng thái), các nút Lưu dưới cùng (03/11/2026)
        # Trạng thái ngoài danh mục (gõ tay trong Excel) → coi là Chưa kiểm, không vỡ trang; lưu lần tới ghi lại giá trị đúng
        tt_hien = goc['_trang_thai'] if goc['_trang_thai'] in review.STATUSES else review.STATUS_CHUA
        status = st.radio('Trạng thái rà soát', review.STATUSES, index=review.STATUSES.index(tt_hien), horizontal=True, key=wk('_tt'))
        note = st.text_input('Ghi chú người kiểm', value=goc['_ghi_chu_kiem'], key=wk('_gc'))
        s1, s2 = st.columns(2)
        # wrap=True: ở 1366×768 nửa cột form còn ~66 px cho nhãn (gợi ý phím tắt chiếm chỗ) — nhãn xuống dòng thay vì cắt 'Lưu và s…' (T6-108)
        save = s1.form_submit_button('Lưu', type='primary', shortcut='Ctrl+Enter', width='stretch', wrap=True)
        save_next = s2.form_submit_button('Lưu và sang dòng kế', shortcut='Ctrl+Shift+Enter', width='stretch', wrap=True)
        # ➕ trong form (02/11/2026): chép đủ mọi ô đang hiện trên form, kể cả ô vừa gõ chưa Lưu (nút ngoài form chỉ thấy giá trị đã lưu)
        them = st.form_submit_button('➕ Thêm dòng chép', width='stretch',
                                     help='Lưu ô đã sửa của dòng này (nếu có) rồi thêm dòng mới chép mọi ô đang hiện trên form (cùng hồ sơ, '
                                          'cùng ảnh, Chưa kiểm) và chuyển sang dòng đó để sửa — người thứ hai cùng thửa, thửa thứ hai cùng người')
    if save or save_next or them:
        loi_ngay = []
        for c in review.DATE_COLS & vals.keys():
            try:
                vals[c] = ra_soat.doc_ngay(vals[c])
            except ValueError as e:
                loi_ngay.append(f'{c}: {thong_bao.cau_loi(e)}')
        changes = {} if loi_ngay else ra_soat.tinh_thay_doi(goc, vals, status, note)
        if loi_ngay:
            st.error('Chưa lưu — ô ngày sai: ' + '; '.join(loi_ngay) + '. Sửa lại rồi Lưu (các ô đã gõ còn trên form).')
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
                st.session_state[NAP] = nap + 1
                if save_next and next_id:
                    st.session_state[key_cur] = next_id
                st.session_state['rs_nhay'] = True                # lượt sau đặt ô Hồ sơ/Dòng theo dòng hiện tại (➕: dòng mới)
                st.session_state['ra_soat_flash'] = f'Đã lưu {row["_id"]}' + (' (có ô không lưu — xem cảnh báo)' if KHO and kq.xung_dot else '')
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
    with st.expander('Thêm dòng tay (người/thửa máy không đọc được)'):
        with st.form('them_dong', enter_to_submit=False):     # Enter trong ô không bấm Thêm dòng (dòng tay mặc định Đã kiểm — T1-206)
            ma = st.text_input('Mã hồ sơ', value=row['_ma_ho_so'])
            h = st.text_input('H · Họ và tên')
            i_ = st.text_input('I · Số định danh / CCCD')
            j_chu = st.text_input('J · Ngày sinh', placeholder='dd/mm/yyyy')
            ghi = st.text_input('Ghi chú người kiểm', value='Thêm tay theo ảnh')
            if st.form_submit_button('Thêm dòng'):
                try:
                    j, loi_j = ra_soat.doc_ngay(j_chu), None
                except ValueError as e:
                    j, loi_j = None, e
                if loi_j:
                    st.error(f'Không thêm được dòng: ô J · Ngày sinh sai — {loi_j}.')
                elif not ma.strip():                       # rào trước khi ghi (cùng rào runner như nút Lưu); form giữ các ô đã gõ
                    st.error('Không thêm được dòng: ô Mã hồ sơ trống — nhập mã hồ sơ của người/thửa (mặc định là mã dòng đang xem) rồi '
                             'bấm Thêm dòng.')
                elif not h.strip() and not i_.strip() and j is None:     # dòng không người: không vào bảng (và báo cáo Bước 5) như Đã kiểm
                    st.error('Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh — điền ít nhất một ô (H, I hoặc J) rồi bấm '
                             'Thêm dòng.')
                elif get_runner().is_running() and batch_id in get_runner().status()['argv']:
                    st.error('Đang có việc chạy trên phiên này (Bước 4/5), chờ xong.')
                else:
                    # cùng hồ sơ: chép đủ mọi ô đã lưu + ảnh của dòng đang xem như ➕, thay H/I/J vừa nhập; hồ sơ khác: chỉ ô vừa nhập
                    moi = ({**ra_soat.dong_chep(row, rows), '_trang_thai': review.STATUS_DA} if ma.strip() == row['_ma_ho_so']
                           else {'_ma_ho_so': ma, 'AY': 'Loại 4'})
                    moi = [{**moi, 'H': h, 'I': i_, 'J': j, '_ghi_chu': ghi}]
                    try:
                        if KHO:
                            _bang_con_cho()
                            kq, _ = review.sua_ra_soat_sheets(b, BangRef(sheet.id, review.SHEET), {}, {}, new_rows=moi)
                            _rows_kho.clear(sheet.id, mtime, b)
                            st.session_state[CANH_BAO] = [f'Lần thêm dòng cho {ma} ({ten_bang}, phiên {batch_id}): {c}' for c in kq.canh_bao]
                        else:
                            review.update_review(sheet, {}, new_rows=moi, backup_dir=paths.thu_muc_dot(batch_id)['RA_SOAT_BACKUP'])
                            _rows.clear()
                        st.session_state[NAP] = nap + 1
                        st.session_state['ra_soat_flash'] = f'Đã thêm dòng cho {ma}'
                        st.rerun()
                    except PermissionError:
                        st.error('Không thêm được dòng: bảng đang mở trong Excel. Đóng Excel rồi bấm Thêm dòng lại.')
                    except (KhoLoi, ValueError) as e:         # lỗi kho (mất mạng, hết hạn đăng nhập…): báo, giữ các ô đã gõ trên form
                        st.error(f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (dòng vẫn còn trên form)' if KHO
                                 else f'Không thêm được dòng: {thong_bao.cau_loi(e)}')
                    except OSError as e:
                        st.error(f'Không thêm được dòng: {thong_bao.cau_loi(e)} — dòng vẫn còn trên form, bấm Thêm dòng '
                                 'lại.')
