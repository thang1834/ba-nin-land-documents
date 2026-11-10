"""Trang Nhập đơn đăng ký (10/11/2026, người dùng yêu cầu: nhập nhanh thông tin và in đơn luôn cho đỡ viết tay): gõ thông tin người
kê khai và thửa đất, máy điền vào một trong ba mẫu Word có sẵn (data/templates/word/, cùng mẫu Bước 3 — core/don_dang_ky.py) và in
ngay từ trình duyệt; người dân chỉ còn ký. Ngày làm đơn điền sẵn hôm nay; Địa chỉ / Địa chỉ thửa đất chọn theo thôn của địa bàn
(thon.json → "Thôn …, Xã …, Tỉnh …"; mục "Khác — gõ tay…" mở ô chữ cho địa chỉ ngoài danh sách — cũng vậy ở Thời hạn, Nguồn gốc);
Mục đích sử dụng chọn một hay nhiều mã loại đất theo mẫu (đất ở + vườn → "ODT+CLN"), mã ngoài danh sách qua mục Khác; Sử dụng từ thời
điểm gõ năm hoặc chọn ngày tháng năm trên lịch; giấy tờ nộp kèm (1) mặc định CCCD. Ô bỏ trống in thành dòng chấm để viết tay.
Cột phải: ba nút và bản xem trước đúng như khi in (HTML dựng từ chính file Word đã điền). 🖨 In đơn: lượt chạy của cú bấm vẽ thêm một khung ẩn tự gọi hộp in của trình duyệt — ô vừa gõ chưa Enter vẫn được nhận trước
khi in (nút trong khung xem trước thì in bản cũ). ⬇ Tải Word: file .docx. ↺ Đơn mới: xóa phần người, thửa, giấy tờ để nhập đơn kế tiếp,
giữ mẫu, kính gửi, địa danh, ngày và địa chỉ thôn (đơn thường thu theo thôn). Không ghi gì vào dữ liệu địa bàn; dùng được ở cả chế độ
máy và chế độ kho."""

from datetime import date

import pandas as pd
import streamlit as st

from core import don_dang_ky as DD
from core import ra_soat, thong_bao

COT = {'thua': 'Thửa', 'to': 'Tờ', 'dia_chi': 'Địa chỉ', 'dien_tich': 'DT (m²)', 'loai_dat': 'Mục đích', 'thoi_han': 'Thời hạn',
       'nguon_goc': 'Nguồn gốc'}     # bảng thửa của mẫu nhiều thửa (cột như Danh sách các thửa đất của mẫu; tên ngắn cho vừa cột trái)
KHAC = 'Khác — gõ tay…'
TRONG = '—'                      # chữ hiện của mục trống '' ở đầu mọi ô chọn
CHI_NAM, NGAY_THANG_NAM = 'Chỉ năm', 'Ngày tháng năm'      # kiểu ô Sử dụng từ thời điểm: gõ năm / chọn ngày trên lịch
# Giá trị các ô mà ↺ Đơn mới đặt lại (ô chữ / ô chọn về '', ô lịch thời điểm về trống; (1) về CCCD, loại đất về mã chọn sẵn). Ô có mặc
# định khác trống đặt bằng session_state trước khi vẽ (không truyền value= / default=): gán lại qua session_state mới cập nhật ô trên trình
# duyệt (xóa khóa thì máy về mặc định nhưng ô vẫn hiện chữ cũ), mà ô có value= khác mặc định bị gán qua session_state thì Streamlit hiện
# cảnh báo vàng. Ô loại đất chọn nhiều (danh sách mã) dùng khóa mới nd_loai_ds_<mẫu>: phiên trình duyệt mở từ trước 10/11/2026 còn giữ
# chuỗi một mã ở khóa nd_loai_<mẫu> của ô chọn một mã cũ.
DON_MOI = {**dict.fromkeys(('nd_ho_ten', 'nd_cccd', 'nd_dien_thoai', 'nd_email', 'nd_thua', 'nd_to', 'nd_dien_tich', 'nd_thoi_diem',
                            'nd_thoi_han', 'nd_thoi_han_go', 'nd_nguon_goc', 'nd_nguon_goc_go', 'nd_gt2', 'nd_gt3',
                            *(f'nd_loai_ds_{m}_go' for m in DD.MAU)), ''),
           'nd_thoi_diem_ngay': None, 'nd_gt1': 'CCCD',
           **{f'nd_loai_ds_{m}': list(filter(None, [DD.loai_dat_mac_dinh(m)])) for m in DD.MAU}}


def _chon(nhan, ds, key):
    """Ô chọn có mục trống '' (hiện "—") đứng đầu thay cho index=None: ô để trống được (index=None) thì Streamlit thêm nút "Clear
    value" — thêm một điểm dừng của phím Tab, Tab sau khi chọn không sang ô kế. Gõ để lọc rồi Enter chọn mục khớp đầu tiên."""
    return st.selectbox(nhan, ['', *ds], key=key, format_func=lambda x: x or TRONG)


def _chon_hoac_go(nhan, ds, key):
    """_chon + mục "Khác — gõ tay…" mở ô chữ ngay dưới. Không dùng accept_new_options: khi đang gõ để lọc, Enter của ô đó chọn mục
    "Add: <chữ đang gõ>" (gõ "an" + Enter thành địa chỉ "an")."""
    v = _chon(nhan, [*ds, KHAC], key)
    return st.text_input(f'{nhan} (gõ tay)', key=f'{key}_go') if v == KHAC else v


def _loai_dat(mau, ten):
    """Ô Mục đích sử dụng của mẫu một thửa (10/11/2026, người dùng yêu cầu): chọn được nhiều mã (ten: {mã: tên} theo thứ tự hiện) —
    đất ở + vườn in "ODT+CLN", theo thứ tự chọn — và mục "Khác — gõ tay…" mở ô gõ mã ngoài danh sách (ghép sau các mã đã chọn; không
    dùng accept_new_options, như _chon_hoac_go). → chuỗi ghép '+' ('' khi chưa chọn gì → đơn in dòng chấm)."""
    k, tuy_chon = f'nd_loai_ds_{mau}', [*ten, KHAC]
    if any(m not in tuy_chon for m in st.session_state.get(k, ())):     # mã cũ không còn trong danh mục (file mã loại đất đổi)
        st.session_state[k] = [m for m in st.session_state[k] if m in tuy_chon]
    # select_all=False: bỏ mục "Select all / Select N matches" mà Streamlit tự thêm vào danh sách (gõ "lu" rồi Enter không chọn cả loạt);
    # wrap=True: thẻ mã xuống dòng khi không vừa (mặc định trong cột là một hàng cuộn ngang, thẻ đầu bị che)
    chon = st.multiselect('Mục đích sử dụng (loại đất)', tuy_chon, key=k, placeholder='Chọn một hay nhiều mã', select_all=False,
                          wrap=True, format_func=lambda m: f'{m} — {ten[m]}' if m in ten else m)
    go = st.text_input('Mã loại đất khác (gõ tay)', key=f'{k}_go', placeholder='Ví dụ: TMD') if KHAC in chon else ''
    return '+'.join(x for x in (*(m for m in chon if m != KHAC), go.strip()) if x)


def _thoi_diem():
    """Ô Sử dụng từ thời điểm (10/11/2026, người dùng yêu cầu chọn được ngày tháng năm, hoặc chỉ năm): nút chọn kiểu ngay dưới ô —
    Chỉ năm: ô chữ (gõ tự do: 1993, trước 1980…); Ngày tháng năm: ô lịch DD/MM/YYYY (gõ ngày hoặc chọn trên lịch; đơn in 15/10/1993).
    Ô vẽ trước nút (phím Tab: ô → nút → ô kế) nên kiểu đọc từ session_state — lượt chạy sau cú đổi kiểu đã có giá trị mới."""
    if st.session_state.get('nd_thoi_diem_kieu') == NGAY_THANG_NAM:
        v = st.date_input('Sử dụng từ thời điểm', value=None, min_value=date(1900, 1, 1), max_value=date.today(), format='DD/MM/YYYY',
                          key='nd_thoi_diem_ngay')
    else:
        v = st.text_input('Sử dụng từ thời điểm', key='nd_thoi_diem', placeholder='Ví dụ: 1993')
    st.radio('Kiểu thời điểm', (CHI_NAM, NGAY_THANG_NAM), horizontal=True, key='nd_thoi_diem_kieu', label_visibility='collapsed')
    return v


def _don_moi():
    """↺ Đơn mới (chạy trước lượt vẽ): các ô người / thửa / giấy tờ về DON_MOI ((1) CCCD, loại đất chọn sẵn của mẫu đất ở) và đổi
    khóa bảng nhiều thửa để bảng trống lại; giữ mẫu, kính gửi, địa danh, ngày, địa chỉ thôn, kiểu thời điểm (Chỉ năm / Ngày tháng năm)."""
    st.session_state.update(DON_MOI)
    lan = st.session_state.get('nd_lan_bang', 0)
    st.session_state.pop(f'nd_bang_{lan}', None)
    st.session_state['nd_lan_bang'] = lan + 1


for _k in ('nd_gt1', *(f'nd_loai_ds_{m}' for m in DD.MAU)):      # mặc định khác trống: đặt trước khi vẽ ô (xem DON_MOI)
    st.session_state.setdefault(_k, DON_MOI[_k])


dia_chi_ds = ra_soat.dia_chi_thon()          # "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh" theo thon.json của địa bàn

# Ô loại đất chọn nhiều: ẩn nút "Clear all" của Streamlit — nút đó là một điểm dừng phím Tab (Tab sau khi chọn mã dừng ở nút, không sang ô
# thời điểm; như nút "Clear value" mà _chon tránh). Bỏ mã bằng dấu × trên thẻ mã hoặc Backspace trong ô.
st.html('<style>[class*="st-key-nd_loai_ds_"] button[aria-label="Clear all"] { display: none; }</style>')

st.caption('Gõ thông tin người kê khai và thửa đất — máy điền vào mẫu **đơn đăng ký đất đai** (ba mẫu Word của Bước 3) để in ngay, '
           'người dân chỉ còn ký. Ô bỏ trống in thành dòng chấm để viết tay. Ô chọn: gõ vài chữ để lọc rồi Enter; Tab sang ô kế.')
trai, phai = st.columns([6, 5], gap='medium')      # cột trái đủ chỗ bảng 7 cột của mẫu nhiều thửa; bản xem trước tự thu nhỏ vừa cột
with trai:
    mau = st.segmented_control('Mẫu đơn', list(DD.MAU), format_func=DD.nhan_mau, default='dat_o', required=True, key='nd_mau',
                               width='stretch')
    c1, c2, c3 = st.columns([5, 3, 3])
    kinh_gui = c1.text_input('Kính gửi', value=DD.kinh_gui_mac_dinh(), key='nd_kinh_gui')
    dia_danh = c2.text_input('Địa danh (dòng ký)', value=DD.dia_danh_mac_dinh(), key='nd_dia_danh')
    ngay = c3.date_input('Ngày làm đơn', value=date.today(), format='DD/MM/YYYY', key='nd_ngay')

    st.markdown('**1. Người sử dụng đất**')
    c1, c2 = st.columns([3, 2])
    # Ô trong form không có help= : nút "?" cạnh nhãn là một điểm dừng của phím Tab (Tab từ ô Tờ vào "?" của ô Diện tích chứ không vào ô)
    ho_ten = c1.text_input('Họ và tên', key='nd_ho_ten', placeholder='Gõ thường, đơn tự in hoa')
    cccd = c2.text_input('Số CCCD', key='nd_cccd')
    dia_chi = _chon_hoac_go('Địa chỉ', dia_chi_ds, 'nd_dia_chi')
    c1, c2 = st.columns(2)
    dien_thoai = c1.text_input('Điện thoại', key='nd_dien_thoai')
    email = c2.text_input('Hộp thư điện tử', key='nd_email')

    st.markdown('**2. Thửa đất đăng ký**')
    ds_loai = DD.loai_dat(mau)
    ten_loai = dict(ds_loai)
    du_lieu = {}
    if mau == 'nnN':
        lan = st.session_state.get('nd_lan_bang', 0)
        bang = st.data_editor(
            pd.DataFrame({c: pd.Series([None, None], dtype=object) for c in COT.values()}), key=f'nd_bang_{lan}', num_rows='dynamic',
            hide_index=True, width='stretch', placeholder='',
            column_config={COT['thua']: st.column_config.TextColumn(COT['thua'], width=60, help='Thửa đất số'),
                           COT['to']: st.column_config.TextColumn(COT['to'], width=50, help='Tờ bản đồ số'),
                           # ô chọn hiện "Thôn An Đức" cho gọn, đơn in đủ "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"
                           COT['dia_chi']: (st.column_config.SelectboxColumn(COT['dia_chi'], options=dia_chi_ds, width=125,
                                                                             format_func=lambda a: a.split(',')[0],
                                                                             help='Địa chỉ thửa đất (chọn thôn)')
                                            if dia_chi_ds else st.column_config.TextColumn(COT['dia_chi'], width=125)),
                           COT['dien_tich']: st.column_config.TextColumn(COT['dien_tich'], width=80, help='Diện tích (m²)'),
                           COT['loai_dat']: st.column_config.SelectboxColumn(
                               COT['loai_dat'], options=list(ten_loai), width=85, help='Mã loại đất: ' + ', '.join(
                                   f'{m} — {t}' for m, t in ds_loai)),
                           COT['thoi_han']: st.column_config.TextColumn(COT['thoi_han'], width=85,
                                                                        help='Thời hạn đề nghị, ví dụ: ' + ', '.join(DD.THOI_HAN)),
                           COT['nguon_goc']: st.column_config.TextColumn(COT['nguon_goc'], width=150, help='Nguồn gốc sử dụng')})
        st.caption('Mỗi dòng một thửa; thêm dòng ở cuối bảng. Thửa ghi ở trang **Danh sách các thửa đất** của đơn, tổng số thửa tự đếm.')
        du_lieu['cac_thua'] = [{k: r.get(c) for k, c in COT.items()} for r in bang.to_dict('records')]
    else:
        c1, c2, c3 = st.columns(3)
        du_lieu['thua'] = c1.text_input('Thửa đất số', key='nd_thua')
        du_lieu['to'] = c2.text_input('Tờ bản đồ số', key='nd_to')
        du_lieu['dien_tich'] = c3.text_input('Diện tích (m²)', key='nd_dien_tich', placeholder='Ví dụ: 150,5')
        du_lieu['dia_chi_thua'] = _chon_hoac_go('Địa chỉ thửa đất', dia_chi_ds, 'nd_dia_chi_thua')
        c1, c2 = st.columns(2)
        with c1:
            du_lieu['loai_dat'] = _loai_dat(mau, ten_loai)
        with c2:
            du_lieu['thoi_diem'] = _thoi_diem()
        c1, c2 = st.columns([2, 3])
        with c1:
            du_lieu['thoi_han'] = _chon_hoac_go('Thời hạn đề nghị', DD.THOI_HAN, 'nd_thoi_han')
        with c2:
            du_lieu['nguon_goc'] = _chon_hoac_go('Nguồn gốc sử dụng', DD.NGUON_GOC, 'nd_nguon_goc')
    if not dia_chi_ds:
        st.caption('Địa bàn chưa có danh sách thôn — khai ở thanh bên (ô Thôn / TDP → ✎ Danh sách) để chọn địa chỉ theo thôn.')

    st.markdown('**3. Giấy tờ nộp kèm**')
    c1, c2, c3 = st.columns(3)
    giay_to = [c1.text_input('(1)', key='nd_gt1'), c2.text_input('(2)', key='nd_gt2'), c3.text_input('(3)', key='nd_gt3')]

du_lieu.update(kinh_gui=kinh_gui, dia_danh=dia_danh, ngay=ngay or date.today(), ho_ten=ho_ten, cccd=cccd, dia_chi=dia_chi,
               dien_thoai=dien_thoai, email=email, giay_to=giay_to)
with phai:
    try:
        doc = DD.tao_don(mau, du_lieu)
    except DD.LOI_MAU as e:
        st.error(f'Không điền được mẫu đơn: {thong_bao.cau_loi(e)} — kiểm ba mẫu Word trong data/templates/word/ (đúng tên như Bước 3, '
                 'còn đủ ô {{…}}).')
        st.stop()
    ten = DD.ten_file(mau, du_lieu)
    c1, c2, c3 = st.columns(3)
    in_don = c1.button('🖨 In đơn', type='primary', key='nd_in', width='stretch',
                       help='Mở hộp in của trình duyệt (khổ A4) với đúng bản xem trước bên dưới')
    c2.download_button('⬇ Tải Word', DD.docx_bytes(doc), file_name=ten, mime=DD.MIME_DOCX, key='nd_tai', width='stretch',
                       help='Tải file .docx để sửa thêm trong Word')
    c3.button('↺ Đơn mới', key='nd_moi', on_click=_don_moi, width='stretch',
              help='Xóa thông tin người, thửa và giấy tờ để nhập đơn tiếp theo; giữ mẫu, kính gửi, địa danh, ngày và địa chỉ thôn')
    st.iframe(DD.html_don(doc, ten.removesuffix('.docx')), height='content')
    if in_don:            # khung ẩn tự mở hộp in; số lần in làm chuỗi khác đi để bấm lại (cùng nội dung) vẫn nạp lại khung
        st.session_state['nd_lan_in'] = st.session_state.get('nd_lan_in', 0) + 1
        st.iframe(DD.html_don(doc, ten.removesuffix('.docx'), tu_in=True) + f'<!-- {st.session_state["nd_lan_in"]} -->', height=1)
