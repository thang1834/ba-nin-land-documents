"""Trang Nhập đơn đăng ký (10/11/2026, người dùng yêu cầu: nhập nhanh thông tin và in đơn luôn cho đỡ viết tay): gõ thông tin người
kê khai và thửa đất, máy điền vào một trong ba mẫu Word có sẵn (data/templates/word/, cùng mẫu Bước 3 — core/don_dang_ky.py) và in
ngay từ trình duyệt; người dân chỉ còn ký. Kính gửi và địa danh dòng ký theo địa bàn ở thanh bên, ngày làm đơn là hôm nay — không có
ô nhập (người dùng bỏ 10/11/2026: đã theo địa bàn, thừa); Địa chỉ / Địa chỉ thửa đất chọn theo thôn của địa bàn
(thon.json → "Thôn …, Xã …, Tỉnh …"; mục "Khác — gõ tay…" mở ô chữ cho địa chỉ ngoài danh sách — cũng vậy ở Thời hạn, Nguồn gốc);
Mục đích sử dụng chọn một hay nhiều mã loại đất theo mẫu (đất ở + vườn → "ODT+CLN"), mã ngoài danh sách qua mục Khác; Sử dụng từ thời
điểm gõ năm hoặc chọn ngày tháng năm trên lịch; giấy tờ nộp kèm (1) mặc định CCCD. Ô bỏ trống in thành dòng chấm để viết tay.
Cột phải: ba nút chỉ có biểu tượng (tooltip ghi tên) và bản xem trước đúng như khi in (HTML dựng từ chính file Word đã điền). In đơn: lượt chạy của cú bấm vẽ thêm một khung ẩn tự gọi hộp in của trình duyệt — ô vừa gõ chưa Enter vẫn được nhận trước
khi in (nút trong khung xem trước thì in bản cũ). Xuất file: bảng xổ chọn Word (.docx) hoặc PDF. Đơn mới: xóa phần người, thửa, giấy tờ để nhập đơn kế tiếp,
giữ mẫu và địa chỉ thôn (đơn thường thu theo thôn). Dùng được ở cả chế độ máy và chế độ kho.

CCCD + chữ ký từ điện thoại (10/11/2026 — chỉ chế độ máy, như máy chủ tiếp nhận): nút mã QR ở góc trái hàng nút khung xem trước (popover: mã QR kèm
PIN và ?don=1, hoặc nút Mở nhận từ điện thoại); ảnh điện thoại gửi hiện trong bản xem trước (không có hàng ảnh nhỏ riêng). Trang giữ một PHIÊN ĐƠN
(scripts/may_chu/don.py, nd_don_id) và đặt nó là đơn đang mở của máy mỗi lượt vẽ; điện thoại gửi ảnh vào đơn đang mở; một fragment hỏi
phiên mỗi 2 giây, rev đổi thì vẽ lại cả trang. Máy đọc được họ tên + số CCCD (mã QR trên thẻ / chữ in) thì điền vào hai ô (một lần cho
mỗi lần đọc mới — sửa tay sau đó được giữ). Đơn có chữ ký + mặt thẻ: tao_don chèn ảnh chữ ký và thêm trang CCCD. Xuất file → PDF: đơn + trang
CCCD thành một PDF (Edge / Chrome không giao diện). Nút Lưu vào hồ sơ (chỉ hiện khi đã có chữ ký và đủ hai mặt thẻ): hộp thoại chọn
thôn → "<Mã> - GCN.pdf" + "<Mã> - GT.pdf" vào dau_vao/ho_so_quet/<thôn>/<Mã>/ (mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>) để Bước 4 chế độ
OCR đơn ĐKĐĐ đọc — chỗ duy nhất trang ghi vào dữ liệu địa bàn. Nút Đơn mới mở phiên đơn mới (điện thoại tự sang đơn kế tiếp)."""

from datetime import date

import pandas as pd
import streamlit as st

from core import don_dang_ky as DD
from core import kho_ui, paths, ra_soat, thong_bao
from core import tiep_nhan as TN

cfg = paths.config
TREN_KHO = kho_ui.tren_kho()          # chế độ kho: không có máy chủ điện thoại, không lưu vào hồ sơ quét trên máy

COT = {'thua': 'Thửa', 'to': 'Tờ', 'dia_chi': 'Địa chỉ', 'dien_tich': 'DT (m²)', 'loai_dat': 'Mục đích', 'thoi_han': 'Thời hạn',
       'nguon_goc': 'Nguồn gốc'}     # bảng thửa của mẫu nhiều thửa (cột như Danh sách các thửa đất của mẫu; tên ngắn cho vừa cột trái)
KHAC = 'Khác — gõ tay…'
# Tên các nút chỉ có biểu tượng (đầu tooltip; tài liệu gọi nút theo tên này — tests/test_tai_lieu_khop_ma.py dò nhãn trong ui/)
TEN_NUT = {'in': 'In đơn', 'xuat': 'Xuất file', 'luu': 'Lưu vào hồ sơ', 'moi': 'Đơn mới'}
TRONG = '—'                      # chữ hiện của mục trống '' ở đầu mọi ô chọn
CHI_NAM, NGAY_THANG_NAM = 'Chỉ năm', 'Ngày tháng năm'      # kiểu ô Sử dụng từ thời điểm: gõ năm / chọn ngày trên lịch
# Giá trị các ô mà nút Đơn mới đặt lại (ô chữ / ô chọn về '', ô lịch thời điểm về trống; (1) về CCCD, loại đất về mã chọn sẵn). Ô có mặc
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


def _kho_don():
    from may_chu import don as DON
    return DON.KhoDon(cfg.HE_THONG_TIEP_NHAN)


def _loai_dat(mau, ten):
    """Ô Mục đích sử dụng của mẫu một thửa (10/11/2026, người dùng yêu cầu): chọn được nhiều mã (ten: {mã: tên} theo thứ tự hiện) —
    đất ở + vườn in "ODT+CLN", theo thứ tự chọn — và mục "Khác — gõ tay…" mở ô gõ mã ngoài danh sách (ghép sau các mã đã chọn; không
    dùng accept_new_options, như _chon_hoac_go). → chuỗi ghép '+' ('' khi chưa chọn gì → đơn in dòng chấm)."""
    k, tuy_chon = f'nd_loai_ds_{mau}', [*ten, KHAC]
    if any(m not in tuy_chon for m in st.session_state.get(k, ())):     # mã cũ không còn trong danh mục (file mã loại đất đổi)
        st.session_state[k] = [m for m in st.session_state[k] if m in tuy_chon]
    # placeholder='': không chữ gợi ý mờ (người dùng 11/11/2026: "bỏ placeholder đi"; mặc định Streamlit là "Choose options")
    # select_all=False: bỏ mục "Select all / Select N matches" mà Streamlit tự thêm vào danh sách (gõ "lu" rồi Enter không chọn cả loạt);
    # wrap=True: thẻ mã xuống dòng khi không vừa (mặc định trong cột là một hàng cuộn ngang, thẻ đầu bị che)
    chon = st.multiselect('Mục đích sử dụng (loại đất)', tuy_chon, key=k, placeholder='', select_all=False,
                          wrap=True, format_func=lambda m: f'{m} — {ten[m]}' if m in ten else m)
    go = st.text_input('Mã loại đất khác (gõ tay)', key=f'{k}_go') if KHAC in chon else ''
    return '+'.join(x for x in (*(m for m in chon if m != KHAC), go.strip()) if x)


def _thoi_diem():
    """Ô Sử dụng từ thời điểm (10/11/2026, người dùng yêu cầu chọn được ngày tháng năm, hoặc chỉ năm): nút chọn kiểu ngay dưới ô —
    Chỉ năm: ô chữ (gõ tự do: 1993, trước 1980…); Ngày tháng năm: ô lịch DD/MM/YYYY (gõ ngày hoặc chọn trên lịch; đơn in 15/10/1993).
    Ô vẽ trước nút (phím Tab: ô → nút → ô kế) nên kiểu đọc từ session_state — lượt chạy sau cú đổi kiểu đã có giá trị mới."""
    if st.session_state.get('nd_thoi_diem_kieu') == NGAY_THANG_NAM:
        v = st.date_input('Sử dụng từ thời điểm', value=None, min_value=date(1900, 1, 1), max_value=date.today(), format='DD/MM/YYYY',
                          key='nd_thoi_diem_ngay')
    else:
        v = st.text_input('Sử dụng từ thời điểm', key='nd_thoi_diem')
    st.radio('Kiểu thời điểm', (CHI_NAM, NGAY_THANG_NAM), horizontal=True, key='nd_thoi_diem_kieu', label_visibility='collapsed')
    return v


def _don_moi():
    """Nút Đơn mới (chạy trước lượt vẽ): các ô người / thửa / giấy tờ về DON_MOI ((1) CCCD, loại đất chọn sẵn của mẫu đất ở) và đổi
    khóa bảng nhiều thửa để bảng trống lại; giữ mẫu, địa chỉ thôn, kiểu thời điểm (Chỉ năm / Ngày tháng năm). Chế độ máy: phiên
    đơn mới (ảnh CCCD, chữ ký của người trước không còn; điện thoại tự sang đơn này)."""
    st.session_state.update(DON_MOI)
    lan = st.session_state.get('nd_lan_bang', 0)
    st.session_state.pop(f'nd_bang_{lan}', None)
    st.session_state['nd_lan_bang'] = lan + 1
    if not TREN_KHO:
        st.session_state['nd_don_id'] = _kho_don().tao_phien()
        st.session_state.pop('nd_da_dien', None)


def _phien_don():
    """Phiên đơn của tab này (tạo khi chưa có / đã bị dọn) và đặt nó là đơn đang mở của máy → (KhoDon, phien). Đọc được họ tên / số
    CCCD mới (khác lần điền trước) → điền vào hai ô trước khi vẽ ô."""
    from may_chu import don as DON
    kd = _kho_don()
    id_ = st.session_state.get('nd_don_id')
    try:
        ph = kd.doc(id_) if id_ else None
    except DON.KhongCoPhien:
        ph = None
    if ph is None:
        id_ = st.session_state['nd_don_id'] = kd.tao_phien()
        ph = kd.doc(id_)
    elif kd.hien_tai() != id_:
        kd.dat_hien_tai(id_)
    st.session_state['nd_don_rev'] = ph.get('rev', 0)
    c = ph.get('cccd') or {}
    doc_duoc = (c.get('so', ''), c.get('ho_ten', ''))
    if any(doc_duoc) and st.session_state.get('nd_da_dien') != doc_duoc:
        st.session_state['nd_da_dien'] = doc_duoc
        if doc_duoc[1]:
            st.session_state['nd_ho_ten'] = doc_duoc[1]
        if doc_duoc[0]:
            st.session_state['nd_cccd'] = doc_duoc[0]
        st.toast(f'Đã điền họ tên, số CCCD từ {"mã QR" if c.get("nguon") == "qr" else "chữ in"} trên thẻ', icon=':material/badge:')
    return kd, ph


@st.fragment(run_every='2s')
def _theo_doi_dien_thoai():
    """Hỏi phiên đơn mỗi 2 giây (không vẽ gì): điện thoại vừa gửi ảnh (rev đổi) → vẽ lại cả trang."""
    try:
        ph = _kho_don().doc(st.session_state.get('nd_don_id'))
    except LookupError:
        return
    if ph.get('rev', 0) != st.session_state.get('nd_don_rev'):
        st.rerun()


def _url_don(pin):
    """Liên kết trang điện thoại vào thẳng màn CCCD + chữ ký (?don=1), kèm PIN khi đang mở nhận."""
    u = TN.url_dien_thoai(pin)
    return f'{u}&don=1' if '?' in u else f'{u}?don=1'


# Nút "Chép liên kết" của bảng mã QR: chép phía trình duyệt (navigator.clipboard — localhost là secure context; dự phòng execCommand),
# chữ đổi "Đã chép" 1,5 giây. Script st.html qua DOMPurify: không viết dấu nhỏ hơn dính liền chữ / số.
_CHEP_JS = """<button type="button" id="nd-chep" class="nd-chep" data-url="__URL__"><span class="nd-chep-bt">content_copy</span>
<span class="nd-chep-chu">Chép liên kết</span></button>
<script>(function(){const b=document.getElementById('nd-chep'); if(!b||b.dataset.gan) return; b.dataset.gan='1';
 b.addEventListener('click',()=>{const u=b.dataset.url, chu=b.querySelector('.nd-chep-chu');
  const xong=()=>{chu.textContent='Đã chép'; setTimeout(()=>{chu.textContent='Chép liên kết';},1500);};
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(u).then(xong,()=>{}); return;}
  const t=document.createElement('textarea'); t.value=u; document.body.appendChild(t); t.select();
  try{document.execCommand('copy'); xong();}catch(e){} t.remove();});
})();</script>"""


def _hoi_dung(co):
    st.session_state['nd_hoi_dung'] = co


def _nut_qr():
    """Nút mã QR (popover, góc trái hàng nút của khung xem trước — người dùng 10/11/2026, trước đó cạnh ô chọn Mẫu đơn). Bảng như
    PhoneLinkPanel của SmartDoc (người dùng gửi ảnh: "làm UI phần QR clean như này", rồi "nhỏ gọn xinh xinh thôi, to quá" — bảng 296 px,
    mã 176 px, nút cao 32 px): mã QR bo góc, liên kết chữ đơn cách, một dòng
    hướng dẫn xám, hai nút ngang hàng Chép liên kết / Dừng nhận (Dừng hỏi lại ngay trong bảng như trang Tiếp nhận — bảng xổ nổi trên
    st.dialog). Chưa mở nhận → nút Mở nhận từ điện thoại. Ảnh điện thoại gửi chỉ hiện trong bản xem trước."""
    with st.popover('', icon=':material/qr_code_2:', key='nd_qr', type='tertiary', help='Chụp CCCD hai mặt và ký trên điện thoại — mã QR'):
        sk = TN.suc_khoe()
        try:
            tn = TN.phien() if sk else {}
        except TN.MayChuTat:
            tn = {}
        if not (sk and tn.get('mo')):
            st.session_state.pop('nd_hoi_dung', None)
            st.markdown('Máy chủ tiếp nhận chưa chạy.' if not sk else
                        'Đã tạm ngừng nhận vì nhập sai PIN nhiều lần — bấm để tạo PIN mới.' if tn.get('khoa_vi_sai_pin') else
                        'Chưa mở nhận từ điện thoại.')
            if st.button('Mở nhận từ điện thoại', type='primary', key='nd_mo_nhan', width='stretch'):
                with st.spinner('Đang khởi động máy chủ tiếp nhận…'):
                    kq = TN.bat_dau_nhan()
                loi = [c for _, ok, c in kq if not ok]
                if loi:
                    st.error(' · '.join(loi))
                else:
                    st.rerun()
            return
        from html import escape
        from may_chu import mang
        url = _url_don(tn.get('pin'))
        with st.container(key='nd_qr_bang', horizontal_alignment='center', gap='small'):
            st.image(mang.qr_png(url), width=176)
            st.html(f'<p class="nd-qr-url">{escape(url)}</p><p class="nd-qr-chu">Điện thoại cùng Wi-Fi với máy này: mở Camera, quét mã '
                    f'(PIN {escape(str(tn.get("pin", "")))} điền sẵn), chụp CCCD hai mặt rồi ký. Bấm Đơn mới thì điện thoại tự sang người '
                    'kế tiếp.</p>')
            if not st.session_state.get('nd_hoi_dung'):
                c1, c2 = st.columns(2, gap='small')
                with c1:
                    st.html(_CHEP_JS.replace('__URL__', escape(url, quote=True)), unsafe_allow_javascript=True)
                c2.button('Dừng nhận', icon=':material/stop_circle:', key='nd_dung', width='stretch', on_click=_hoi_dung, args=(True,),
                          help='Thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung')
            else:
                st.caption('Dừng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; ảnh đã gửi vẫn còn. Muốn chụp tiếp phải mở '
                           'nhận lại và quét mã mới.')
                c1, c2 = st.columns(2, gap='small')
                c1.button('Hủy', key='nd_dung_huy', width='stretch', on_click=_hoi_dung, args=(False,))
                if c2.button('Xác nhận dừng', type='primary', key='nd_dung_ok', width='stretch'):
                    st.session_state['nd_hoi_dung'] = False
                    try:
                        TN.dong_phien()
                    except TN.MayChuTat as e:
                        st.error(f'Không dừng được: {thong_bao.cau_loi(e)}')
                    else:
                        st.rerun()


@st.dialog('Lưu vào hồ sơ quét')
def _hop_luu(html_in, ma, thon_ds, thon_mac_dinh, thieu):
    """Hộp thoại nút Lưu vào hồ sơ: thiếu gì thì liệt kê (không có nút Lưu); đủ thì chọn thôn rồi Lưu."""
    if thieu:
        st.markdown('Chưa lưu được:\n' + '\n'.join(f'- {x}' for x in thieu))
        return
    st.markdown(f'Mã hồ sơ `{ma}`')
    thon = st.selectbox('Thôn', thon_ds, index=thon_ds.index(thon_mac_dinh) if thon_mac_dinh in thon_ds else 0, key='nd_luu_thon')
    st.caption(f'Ghi «{ma} - GCN.pdf» (đơn đã ký) và «{ma} - GT.pdf» (CCCD) vào dau_vao/ho_so_quet/{thon}/{ma}/ — '
               'Bước 4 chế độ OCR đơn ĐKĐĐ đọc như hồ sơ quét.')
    c1, c2 = st.columns(2)
    if c1.button('Thôi', key='nd_luu_thoi', width='stretch'):
        st.rerun()
    if c2.button('Lưu', type='primary', key='nd_luu_ok', width='stretch'):
        try:
            with st.spinner('Đang tạo PDF…'):
                don_pdf, gt_pdf = DD.tach_pdf(DD.pdf_tu_html(html_in))
                rel = DD.luu_ho_so(don_pdf, gt_pdf, ma, thon, cfg.can_dia_ban())
        except (DD.LoiPdf, ValueError, OSError) as e:
            st.error(thong_bao.cau_loi(e))
            return
        st.session_state['nd_da_luu'] = rel
        st.rerun()


for _k in ('nd_gt1', *(f'nd_loai_ds_{m}' for m in DD.MAU)):      # mặc định khác trống: đặt trước khi vẽ ô (xem DON_MOI)
    st.session_state.setdefault(_k, DON_MOI[_k])


# CSS của trang (chỉ chèn ở trang này). B = hàng hai cột chứa hai khung.
# - Nhãn ô to và đậm hơn mặc định một chút (14 px / 400 → 15 px / 500 — người dùng 10/11/2026: "in đậm hơn xíu … cỡ chữ to hơn xíu"),
#   cả nhãn (1) (2) (3) đứng trước ô giấy tờ.
# - Nút biểu tượng vuông 34 px, biểu tượng 19 px (người dùng: "to lên xíu" rồi "thu nhỏ lại xíu"; biểu tượng trong nhãn ':material/…:'
#   ăn cỡ chữ nhãn nên đặt riêng), hàng nút một dòng (nút tertiary mặc định chỉ rộng bằng biểu tượng — 16 px, vùng bấm quá nhỏ), dính đầu khung khi cuộn.
# - Hai khung cao tới đáy cửa sổ ("kéo hết xuống kín trang", "vẫn còn phần thừa trắng ở dưới" → đệm dưới của trang 32 → 16 px): --nd-cao do DD.KEO_DOI_JS tính theo vị trí thật của hàng; Streamlit đặt
#   chiều cao height= ở cả khối bọc ngoài (flex: 0 0 <height>px — flex-basis thắng height, cửa sổ thấp thì khung kẹt ở 600 px, thừa
#   khoảng trắng) nên phải đè cả height lẫn flex-basis.
# - Co giãn (người dùng 10/11/2026: "enhance reponsive"): theo độ rộng thật của từng khung (container query) — khung form < 460 px thì
#   các hàng nhiều ô xếp một cột, nhãn ô một dòng (… khi dài) để ô cùng hàng thẳng nhau; hàng giấy tờ (1)(2)(3) một dòng, khung < 520 px
#   thì mỗi ô một dòng ("CCCD bị che kìa" — ba ô một dòng ở khung hẹp cắt mất chữ); khung
#   xem trước < 470 px thì ẩn cụm − % + (Ctrl + lăn chuột vẫn phóng), hàng nút không gãy dòng; cửa sổ < 860 px thì hai khung xếp trên dưới.
# - Khe giữa hẹp 12 px, thanh kéo 3 px nhạt ("line phân chia cho clean lại hẹp hơn"). Kéo khe đổi độ rộng khung đầu (--nd-trai, chặn 320 px … phần còn lại ≥ 340 px), nút ⇄ đổi chỗ hai khung (html.nd-doi →
#   row-reverse; nút do JS gắn vào đầu hàng nút In, kiểu như hai nút tertiary) — người dùng 10/11/2026: "thêm cả có thể kéo dãn ở giữa và swap vị trí"; cùng cách kéo cột của trang Tiếp nhận.
_B = '[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-nd_khung_trai)'
_COT = f'{_B} > [data-testid="stColumn"]'
st.html(f"""<style>
[data-testid="stLayoutWrapper"]:has(> :is(.st-key-thanh_ben_js, .st-key-nd_keo_js)) {{ display: none; }}
[data-testid="stMainBlockContainer"] {{ padding-bottom: 16px !important; }}
.stMain [data-testid="stWidgetLabel"] p, :is(.st-key-nd_giay_to, .st-key-nd_mau_hang) [data-testid="stMarkdownContainer"] p
    {{ font-size: 15px; font-weight: 500; }}
.st-key-nd_mau_hang {{ flex-wrap: nowrap !important; }}
.st-key-nd_mau_hang > div:has(.stSelectbox) {{ flex: 1 1 auto; min-width: 0; }}
.st-key-nd_mau_hang [data-testid="stMarkdownContainer"] p {{ margin: 0; white-space: nowrap; }}
:is(.st-key-nd_mau_hang, .st-key-nd_giay_to) [data-testid="stMarkdownContainer"] {{ margin-bottom: 0; }}
.st-key-nd_giay_to [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
.st-key-nd_nut {{ position: sticky; top: 0; z-index: 2; background: var(--background-color, #fff); flex-wrap: nowrap; gap: 4px; }}
.st-key-nd_nut button {{ width: 34px; min-width: 34px; height: 34px; min-height: 34px; padding: 0; border-radius: 8px; justify-content: center; }}
.st-key-nd_nut button[kind="tertiary"]:hover {{ background: rgba(0, 0, 0, .06); }}
.st-key-nd_nut button span[role="img"] {{ font-size: 19px; vertical-align: middle !important; }}
:is(.st-key-nd_khung_trai, .st-key-nd_khung_phai), [data-testid="stLayoutWrapper"]:has(> :is(.st-key-nd_khung_trai, .st-key-nd_khung_phai))
    {{ height: var(--nd-cao, calc(100vh - 56px)) !important; }}
[data-testid="stLayoutWrapper"]:has(> :is(.st-key-nd_khung_trai, .st-key-nd_khung_phai))
    {{ flex: 0 0 var(--nd-cao, calc(100vh - 56px)) !important; }}
{_B} {{ flex-wrap: nowrap; cursor: col-resize; gap: 12px; }}
html.nd-doi {_B} {{ flex-direction: row-reverse; }}
{_COT} {{ cursor: auto; min-width: 0; position: relative; }}
{_COT}:nth-child(1) {{ flex: 0 0 clamp(320px, var(--nd-trai, calc(50% - 6px)), calc(100% - 340px)) !important; }}
{_COT}:nth-child(2) {{ flex: 1 1 0 !important; }}
{_COT}:nth-child(1)::after {{ content: ""; position: absolute; top: 50%; right: -7.5px; width: 3px; height: 32px; margin-top: -16px;
    border-radius: 2px; background: #e4e4e4; pointer-events: none; transition: background .15s; }}
html.nd-doi {_COT}:nth-child(1)::after {{ right: auto; left: -7.5px; }}
{_B}:hover > [data-testid="stColumn"]:nth-child(1)::after {{ background: #c4c4c4; }}
html.nd-keo {_COT}:nth-child(1)::after {{ background: #0d0d0d; }}
html.nd-keo, html.nd-keo * {{ cursor: col-resize !important; user-select: none !important; }}
html.nd-keo iframe {{ pointer-events: none; }}
.nd-nut-js {{ flex: none; width: 34px; height: 34px; padding: 0; display: flex; align-items: center; justify-content: center; border: 0;
    border-radius: 8px; background: transparent; color: inherit; cursor: pointer; font-family: "Material Symbols Rounded"; font-size: 19px;
    line-height: 1; }}
.nd-nut-js:hover {{ background: rgba(0, 0, 0, .06); }}
.nd-nut-js.nd-zoom {{ width: 28px; }}
.nd-nut-js.nd-zoom-muc {{ width: auto; min-width: 42px; padding: 0 2px; font-family: inherit; font-size: 12px; font-weight: 500;
    font-variant-numeric: tabular-nums; }}
.nd-nut-js.nd-doi-nut {{ margin-left: 6px; }}
.st-key-nd_khung_trai {{ container: nd-form / inline-size; }}
.st-key-nd_khung_phai {{ container: nd-xem / inline-size; }}
.st-key-nd_khung_trai [data-testid="stWidgetLabel"] p {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.st-key-nd_giay_to {{ flex-wrap: nowrap !important; }}
.st-key-nd_giay_to > div {{ min-width: 0; }}
.st-key-nd_nut {{ overflow-x: auto; scrollbar-width: none; }}
@container nd-form (max-width: 460px) {{
  [data-testid="stHorizontalBlock"]:not(.st-key-nd_giay_to) {{ flex-wrap: wrap !important; }}
  [data-testid="stHorizontalBlock"]:not(.st-key-nd_giay_to) > [data-testid="stColumn"] {{ flex: 1 1 100% !important; min-width: 100% !important; }}
}}
@container nd-form (max-width: 520px) {{
  .st-key-nd_giay_to {{ flex-wrap: wrap !important; row-gap: 8px; }}
  .st-key-nd_giay_to > div:nth-child(odd) {{ flex: 0 0 28px !important; }}
  .st-key-nd_giay_to > div:nth-child(even) {{ flex: 1 1 calc(100% - 44px) !important; }}
}}
@container nd-xem (max-width: 470px) {{
  .nd-nut-js.nd-zoom, .nd-nut-js.nd-zoom-muc {{ display: none; }}
}}
@media (max-width: 860px) {{
  {_B} {{ flex-direction: column !important; cursor: auto; }}
  {_COT} {{ flex: 1 1 auto !important; width: 100% !important; }}
  {_COT}:nth-child(1)::after {{ display: none; }}
  :is(.st-key-nd_khung_trai, .st-key-nd_khung_phai), [data-testid="stLayoutWrapper"]:has(> :is(.st-key-nd_khung_trai, .st-key-nd_khung_phai))
      {{ height: 78vh !important; flex-basis: 78vh !important; }}
}}
:is(.st-key-nd_qr, .st-key-nd_xuat) [data-testid="stPopoverButton"] {{ width: 34px; min-width: 34px; height: 34px; min-height: 34px; padding: 0; border-radius: 8px;
    justify-content: center; }}
:is(.st-key-nd_qr, .st-key-nd_xuat) [data-testid="stPopoverButton"]:hover {{ background: rgba(0, 0, 0, .06); }}
:is(.st-key-nd_qr, .st-key-nd_xuat) [data-testid="stPopoverButton"] > div {{ margin: 0; gap: 0; justify-content: center; }}
:is(.st-key-nd_qr, .st-key-nd_xuat) [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {{ font-size: 19px; width: 19px; height: 19px; }}
[data-testid="stPopoverBody"]:has(.st-key-nd_qr_bang) {{ width: 296px !important; min-width: 0 !important; max-width: 296px !important;
    padding: 16px !important; }}
.st-key-nd_qr_bang {{ gap: 8px; }}
.st-key-nd_qr_bang [data-testid="stImage"] img {{ border-radius: 10px; }}
p.nd-qr-url {{ margin: 0; font-family: "Source Code Pro", ui-monospace, monospace; font-size: 11.5px; text-align: center;
    word-break: break-all; }}
p.nd-qr-chu {{ margin: 2px 0 0; font-size: 12px; line-height: 1.4; color: #8f8f8f; }}
.nd-chep {{ width: 100%; height: 32px; display: flex; align-items: center; justify-content: center; gap: 6px; padding: 0 10px;
    border: 1px solid #e5e5e5; border-radius: 9999px; background: #fff; color: inherit; font: inherit; font-size: 13px; cursor: pointer;
    white-space: nowrap; }}
.nd-chep:hover {{ border-color: #0d0d0d; }}
.nd-chep-bt {{ font-family: "Material Symbols Rounded"; font-size: 16px; line-height: 1; }}
.st-key-nd_qr_bang button {{ min-height: 32px; height: 32px; padding: 0 10px; font-size: 13px; white-space: nowrap; }}
.st-key-nd_qr_bang button [data-testid="stIconMaterial"] {{ font-size: 16px; }}
.st-key-nd_qr_bang [data-testid="stCaptionContainer"] {{ font-size: 12px; }}
:is(.st-key-nd_qr, .st-key-nd_xuat) [data-testid="stPopoverButton"] :is(div[aria-hidden="true"], [data-testid="stMarkdownContainer"])
    {{ display: none; }}
[data-testid="stPopoverBody"]:has(.st-key-nd_xuat_bang) {{ width: 220px !important; min-width: 0 !important; padding: 8px !important; }}
.st-key-nd_xuat_bang button {{ justify-content: flex-start; min-height: 36px; padding: 0 10px; border-radius: 8px; font-size: 14px; }}
.st-key-nd_xuat_bang button:hover {{ background: rgba(0, 0, 0, .06); }}
.st-key-nd_xuat_bang :is(.stTooltipIcon, .stTooltipHoverTarget) {{ display: block; width: 100%; }}
</style>""")
with st.container(key='nd_keo_js'):         # kéo khe / đổi chỗ / chiều cao khung (mã tĩnh, không dữ liệu); ô chứa ẩn bằng CSS
    st.html(DD.KEO_DOI_JS, unsafe_allow_javascript=True)

dia_chi_ds = ra_soat.dia_chi_thon()          # "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh" theo thon.json của địa bàn
kd, ph = _phien_don() if not TREN_KHO else (None, None)
if st.session_state.get('nd_da_luu'):
    st.toast(f'Đã lưu vào hồ sơ quét: {st.session_state.pop("nd_da_luu")}', icon=':material/check_circle:')

# Ô loại đất chọn nhiều: ẩn nút "Clear all" của Streamlit — nút đó là một điểm dừng phím Tab (Tab sau khi chọn mã dừng ở nút, không sang ô
# thời điểm; như nút "Clear value" mà _chon tránh). Bỏ mã bằng dấu × trên thẻ mã hoặc Backspace trong ô.
st.html('<style>[class*="st-key-nd_loai_ds_"] button[aria-label="Clear all"] { display: none; }</style>')

# Hai khung có viền chia đôi, cao tới đáy cửa sổ (CSS ở đầu trang), mỗi khung tự cuộn — cả trang không kéo xuống (người dùng
# 10/11/2026: "cho nó vào 1 cái khung, bên kia cũng vậy chia đôi và chiếm hết màn hình ko được kéo xuống"). height= chỉ để Streamlit
# bật cuộn trong khung; chiều cao thật do CSS. Bảng 7 cột của mẫu nhiều thửa rộng hơn nửa màn hình thì tự cuộn ngang.
_cot_trai, _cot_phai = st.columns(2, gap='medium')
trai = _cot_trai.container(border=True, height=600, key='nd_khung_trai')
phai = _cot_phai.container(border=True, height=600, key='nd_khung_phai')        # đổi chỗ: CSS row-reverse, thứ tự trong mã giữ nguyên
with trai:
    # Ô chọn (người dùng 10/11/2026: "using selection box" — trước là nút chia đoạn); không có mục trống, mặc định Đất ở
    # Một dòng: nhãn đứng trước ô (người dùng 11/11/2026: "1 line"), ô giãn kín bề ngang khung ("selection box kéo kịch khung")
    with st.container(horizontal=True, vertical_alignment='center', gap='small', key='nd_mau_hang'):
        st.markdown('Mẫu đơn', width='content')
        mau = st.selectbox('Mẫu đơn', list(DD.MAU), format_func=DD.nhan_mau, key='nd_mau', label_visibility='collapsed')
    if ph is not None:
        _theo_doi_dien_thoai()
        c = ph.get('cccd') or {}
        if (ph.get('anh') or {}).get('truoc') and not (c.get('so') or c.get('ho_ten')):
            st.caption('Chưa đọc được họ tên / số CCCD từ ảnh — gõ tay, hoặc chụp lại mặt trước rõ hơn (đủ mã QR, không lóa).')

    st.markdown('**1. Người sử dụng đất**')
    c1, c2 = st.columns([3, 2])
    # Ô trong form không có help= : nút "?" cạnh nhãn là một điểm dừng của phím Tab (Tab từ ô Tờ vào "?" của ô Diện tích chứ không vào ô)
    ho_ten = c1.text_input('Họ và tên', key='nd_ho_ten')          # không chữ gợi ý mờ trong ô (người dùng 11/11/2026: "bỏ placeholder đi")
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
        du_lieu['dien_tich'] = c3.text_input('Diện tích (m²)', key='nd_dien_tich')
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
    # Một dòng: nhãn (1) (2) (3) đứng trước ô, không thành hàng nhãn riêng (người dùng 10/11/2026: "1 line")
    giay_to = []
    with st.container(horizontal=True, vertical_alignment='center', gap='small', key='nd_giay_to'):
        for i in (1, 2, 3):
            st.markdown(f'({i})', width='content')
            giay_to.append(st.text_input(f'({i})', key=f'nd_gt{i}', label_visibility='collapsed'))

# Kính gửi, địa danh dòng ký, ngày làm đơn: không truyền — tao_don lấy theo địa bàn ở thanh bên và hôm nay
du_lieu.update(ho_ten=ho_ten, cccd=cccd, dia_chi=dia_chi, dien_thoai=dien_thoai, email=email, giay_to=giay_to)
co_anh = {}
if ph is not None:              # chữ ký + hai mặt thẻ điện thoại đã gửi: chèn vào đơn, thêm trang CCCD
    co_anh = {loai: kd.anh(ph['id'], loai) for loai in (ph.get('anh') or {})}
    du_lieu.update(chu_ky=co_anh.get('chu_ky'), anh_cccd=(co_anh.get('truoc'), co_anh.get('sau')))
with phai:
    try:
        doc = DD.tao_don(mau, du_lieu)
    except DD.LOI_MAU as e:
        st.error(f'Không điền được mẫu đơn: {thong_bao.cau_loi(e)} — kiểm ba mẫu Word trong data/templates/word/ (đúng tên như Bước 3, '
                 'còn đủ ô {{…}}).')
        st.stop()
    ten = DD.ten_file(mau, du_lieu)
    html_in = DD.html_don(doc, ten.removesuffix('.docx'))
    # Hàng nút chỉ có biểu tượng + tooltip, canh phải trên bản xem trước (người dùng 10/11/2026: "turn into only icon"); In đơn là nút
    # chính (nền tối), hai nút phụ không khung — quy ước nút biểu tượng của dự án (docs/giao-dien.md). Kiểu nút: CSS ở đầu trang.
    # Nút mã QR cho điện thoại ở góc trái hàng (người dùng: "chuyển qua góc trái bên khung preview, căn icon đỡ lệch") — popover không có
    # mũi tên ▾, biểu tượng giữa nút (CSS ở đầu trang); các nút còn lại dồn phải.
    with st.container(horizontal=True, horizontal_alignment='right', vertical_alignment='center', gap='small', key='nd_nut'):
        if ph is not None:
            _nut_qr()
            st.space('stretch')
        in_don = st.button(':material/print:', type='primary', key='nd_in',
                           help=f'{TEN_NUT["in"]} — mở hộp in của trình duyệt (khổ A4) với đúng bản xem trước bên dưới')
        # Một nút Xuất file (bảng xổ chọn định dạng — người dùng 11/11/2026: "gộp vào 1 icon export cho chọn muốn xuất loại nào");
        # trước là hai nút Tải Word / Tải PDF riêng
        co_cccd = bool(co_anh.get('truoc') or co_anh.get('sau'))
        with st.popover('', icon=':material/download:', key='nd_xuat', type='tertiary', help=f'{TEN_NUT["xuat"]} — Word hoặc PDF'):
            with st.container(key='nd_xuat_bang', gap='small'):
                st.download_button('Word (.docx)', DD.docx_bytes(doc), file_name=ten, mime=DD.MIME_DOCX, key='nd_tai',
                                   icon=':material/description:', type='tertiary', width='stretch',
                                   help='File .docx để sửa thêm trong Word' + (' — kèm chữ ký và trang CCCD' if co_cccd else ''))
                st.download_button('PDF (đơn + CCCD)' if co_cccd else 'PDF', lambda: DD.pdf_tu_html(html_in),
                                   file_name=ten.removesuffix('.docx') + '.pdf', mime='application/pdf', key='nd_pdf',
                                   icon=':material/picture_as_pdf:', type='tertiary', width='stretch',
                                   help='Một file PDF khổ A4, giống hệt bản in' + (' — đơn + trang CCCD hai mặt' if co_cccd else ''))
        if co_anh.get('chu_ky') and co_anh.get('truoc') and co_anh.get('sau') and not TREN_KHO:
            if st.button(':material/drive_file_move:', key='nd_luu', type='tertiary',
                         help=f'{TEN_NUT["luu"]} — đơn đã ký + CCCD thành hồ sơ đơn ĐKĐĐ chưa có GCN trong thư mục quét, cho Bước 4'):
                thon_ds = [t for t in cfg.doc_thon() if t]
                theo_dc = dict(zip(dia_chi_ds, thon_ds))
                dc0 = (DD.cac_thua(du_lieu)[0].get('dia_chi') if mau == 'nnN' and DD.cac_thua(du_lieu) else du_lieu.get('dia_chi_thua'))
                ma_xa = cfg.doc_ma_xa()
                ma = DD.ma_ho_so(mau, du_lieu, ma_xa)
                thieu = ([] if ma_xa else ['Địa bàn chưa khai mã xã — thanh bên → ✎ Mã xã'])
                thieu += [] if ma or not ma_xa else ['Chưa có tờ bản đồ / số thửa' + (' ở dòng đầu bảng thửa' if mau == 'nnN' else '')]
                thieu += [] if thon_ds else ['Địa bàn chưa có danh sách thôn — thanh bên → ô Thôn / TDP → ✎ Danh sách']
                _hop_luu(html_in, ma, thon_ds, theo_dc.get(dc0 or ''), thieu)
        st.button(':material/note_add:', key='nd_moi', on_click=_don_moi, type='tertiary',
                  help=f'{TEN_NUT["moi"]} — xóa thông tin người, thửa, giấy tờ, ảnh CCCD và chữ ký để nhập đơn tiếp theo; giữ mẫu và địa chỉ thôn')
    st.iframe(html_in, height='content')
    if in_don:            # khung ẩn tự mở hộp in; số lần in làm chuỗi khác đi để bấm lại (cùng nội dung) vẫn nạp lại khung
        st.session_state['nd_lan_in'] = st.session_state.get('nd_lan_in', 0) + 1
        st.iframe(DD.html_don(doc, ten.removesuffix('.docx'), tu_in=True) + f'<!-- {st.session_state["nd_lan_in"]} -->', height=1)
