"""Trang Tiếp nhận hồ sơ (09/11/2026): điện thoại trong mạng LAN chụp GCN/GT gửi về máy chủ tiếp nhận (scripts/may_chu, cổng
config.MAY_CHU_CONG). Bố cục làm lại tối 09/11/2026 (người dùng: "sửa UI xong nhìn không khác gì") theo SmartDoc Scanner — danh sách hồ
sơ + khung chi tiết:
- Thẻ Kết nối (key tn_ket_noi): chấm trạng thái + PIN dạng 6 ô số + 3 bước đánh số + QR + điện thoại đang ghép nối (Thu hồi từng máy) +
  Đóng nhận hồ sơ; chưa mở thì nút Mở nhận hồ sơ (tự mở tường lửa, khởi động máy chủ, PIN dùng chung).
- Hồ sơ nhận được: ô Ngày, dải số, dải lọc trạng thái (key tn_loc); trái là danh sách hồ sơ (mỗi hàng một nút key tn_chon_<id>, hàng
  đang mở tô xám), phải là khung chi tiết (key tn_chi_tiet): mã to + trạng thái + lý do cần kiểm, ảnh trang lớn (chuyển trang GCN / GT),
  ô Mã hồ sơ trong form — Enter / Lưu mã ghi rồi tự sang hồ sơ cần kiểm kế tiếp; ‹ Trước / Sau › đi lần lượt.
- Thanh hành động: Chuyển vào thư mục quét và OCR (dựng <Mã> - GCN.pdf / GT.pdf vào dau_vao/ho_so_quet/<thôn>/<Mã>/, Bước 4 từng thôn
  qua JobRunner). Chỉ chế độ máy."""

from html import escape

import pandas as pd
import streamlit as st

from core import commands, paths, thong_bao
from core import tiep_nhan as TN
from core.runner import get_runner

cfg = paths.config
NHAN_CHUYEN = 'Chuyển vào thư mục quét và OCR'
LOI = (OSError, ValueError, KeyError, TypeError)
# Trạng thái: chữ + kiểu viên (không chỉ dựa vào màu) — cần kiểm là tín hiệu chính nên viên đen đặc
VIEN = {'Đang chụp': 'chup', 'Chờ chuyển': 'cho', 'Đã chuyển': 'xong', 'Trùng mã': 'loi', 'Lỗi chuyển': 'loi'}
LOC = {'tat_ca': 'Tất cả', 'can_kiem': 'Cần kiểm mã', 'cho_chuyen': 'Chờ chuyển', 'dang_chup': 'Đang chụp', 'da_chuyen': 'Đã chuyển'}

if paths.tren_kho():
    st.info('Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy: ảnh chụp từ điện thoại lưu trên máy chủ rồi ghép thành PDF; chế độ kho Drive '
            'chưa hỗ trợ.')
    st.stop()
if not paths.co_dia_ban():
    st.warning('Chưa chọn địa bàn — chọn ở thanh bên rồi tải lại trang.')
    st.stop()

st.html("""<style>
.st-key-tn_ket_noi { border-radius: 16px; padding: 20px 22px; gap: 14px; }
[data-testid="stMarkdownContainer"] p.tn-tt { display: inline-flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 600; color: #0d0d0d; margin: 0; }
[data-testid="stMarkdownContainer"] .tn-tt small { font-size: 13px; font-weight: 400; color: #8f8f8f; }
.tn-dot { width: 9px; height: 9px; border-radius: 50%; background: #10a37f; box-shadow: 0 0 0 4px rgba(16, 163, 127, .14); flex: none; }
.tn-dot.tat { background: #c4c4c4; box-shadow: none; }
[data-testid="stMarkdownContainer"] p.tn-nhan { font-size: 12px; font-weight: 500; color: #8f8f8f; margin: 0 0 8px; letter-spacing: .01em; }
[data-testid="stMarkdownContainer"] p.tn-pin { display: flex; gap: 8px; margin: 0; }
[data-testid="stMarkdownContainer"] .tn-pin span { width: 46px; height: 58px; border: 1px solid #e5e5e5; border-radius: 12px; background: #fff; display: inline-flex;
    align-items: center; justify-content: center; font-size: 30px; font-weight: 600; color: #0d0d0d; font-variant-numeric: tabular-nums; }
.tn-buoc { list-style: none; margin: 18px 0 0; padding: 0; counter-reset: b; }
.tn-buoc li { counter-increment: b; display: flex; gap: 10px; align-items: baseline; font-size: 14px; line-height: 1.5; color: #0d0d0d;
    margin: 0 0 8px; }
.tn-buoc li::before { content: counter(b); flex: none; width: 22px; height: 22px; border-radius: 50%; background: #f4f4f4; color: #5d5d5d;
    font-size: 12px; font-weight: 600; display: inline-flex; align-items: center; justify-content: center; }
[data-testid="stMarkdownContainer"] p.tn-phu { font-size: 13px; color: #8f8f8f; margin: 4px 0 0; }
[data-testid="stMarkdownContainer"] .tn-phu code { font-size: 12px; }
.st-key-tn_qr [data-testid="stImage"] { border: 1px solid #ececec; border-radius: 14px; padding: 10px; background: #fff; }
.st-key-tn_may { gap: 2px; border-top: 1px solid #ececec; padding-top: 14px; margin-top: 4px; }
.st-key-tn_may .stHorizontalBlock { flex-wrap: nowrap; }
.st-key-tn_may [data-testid="stMarkdownContainer"] p { margin: 0; font-size: 13px; }
.st-key-tn_so { border: 1px solid #ececec; border-radius: 14px; padding: 6px 18px; gap: 0; }
.st-key-tn_so [data-testid="stMetric"] { padding: 6px 0; }
.st-key-tn_so [data-testid="stMetricValue"] { font-size: 22px; }
.st-key-tn_so [data-testid="stMetricLabel"] p { font-size: 12px; color: #8f8f8f; }
.st-key-tn_ds { gap: 2px; }
.st-key-tn_ds .stHorizontalBlock { gap: 6px; flex-wrap: nowrap; }
.st-key-tn_ds .stHorizontalBlock > .stElementContainer:first-child { flex: 1 1 0; min-width: 0; }
.st-key-tn_ds .stButton button { justify-content: flex-start; text-align: left; border: none; background: transparent; padding: 9px 12px;
    min-height: 0; border-radius: 10px; }
.st-key-tn_ds .stButton button > div { justify-content: flex-start; width: 100%; min-width: 0; }
.st-key-tn_ds .stButton button [data-testid="stMarkdownContainer"] { width: 100%; min-width: 0; text-align: left; }
.st-key-tn_ds .stButton button:hover { background: #f4f4f4; }
.st-key-tn_ds button p { font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: left; }
.st-key-tn_ds button strong { font-weight: 600; margin-right: 6px; }
.tn-v { display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 500;
    white-space: nowrap; border: 1px solid #e5e5e5; color: #5d5d5d; background: #fff; line-height: 1.5; }
.tn-v.kiem { background: #0d0d0d; border-color: #0d0d0d; color: #fff; }
.tn-v.cho { color: #0d0d0d; border-color: #bdbdbd; }
.tn-v.chup { border-style: dashed; }
.tn-v.xong { background: #f4f4f4; border-color: #f4f4f4; color: #8f8f8f; }
.tn-v.loi { color: #0d0d0d; border-color: #0d0d0d; }
.st-key-tn_chi_tiet { border-radius: 16px; padding: 18px 20px; gap: 12px; }
[data-testid="stMarkdownContainer"] p.tn-ma { font-size: 26px; font-weight: 600; letter-spacing: .02em; color: #0d0d0d; margin: 0; line-height: 1.2; }
[data-testid="stMarkdownContainer"] p.tn-ma.trong { color: #8f8f8f; font-weight: 500; }
[data-testid="stMarkdownContainer"] p.tn-ly-do { font-size: 13px; color: #0d0d0d; background: #f4f4f4; border-radius: 10px; padding: 8px 12px; margin: 0; }
.st-key-tn_anh [data-testid="stImage"] { background: #f4f4f4; border-radius: 12px; padding: 8px; }
.st-key-tn_anh [data-testid="stImage"] img { max-height: 460px; width: auto; max-width: 100%; object-fit: contain; margin: 0 auto;
    display: block; border-radius: 6px; }
.st-key-tn_hanh_dong { padding: 14px 16px; background: #f9f9f9; border: 1px solid #ececec; border-radius: 14px; }
[data-testid="stMarkdownContainer"] p.tn-trong { color: #8f8f8f; font-size: 14px; padding: 24px 4px; margin: 0; }
</style>""")

runner = get_runner()
status = runner.status()
sk = TN.suc_khoe()
ten_dia_ban = paths.ten_hien_dia_ban()


def _vien(chu, kieu):
    return f'<span class="tn-v {kieu}">{escape(chu)}</span>'


# ==================================================================================================================
# 1. Thẻ kết nối: trạng thái, PIN + 3 bước + QR, thiết bị, Đóng
# ==================================================================================================================
st.markdown('#### Nhận hồ sơ từ điện thoại')
phien = {}
if sk:
    try:
        phien = TN.phien()                 # PIN chỉ qua API quản trị cục bộ (/api/suc-khoe công khai không trả PIN)
    except TN.MayChuTat:
        phien = sk.get('phien') or {}
for buoc, ok, cau in st.session_state.pop('tn_kq_mo', None) or []:          # kết quả lần bấm Mở nhận hồ sơ vừa rồi
    (st.success if ok else st.error)(f'{buoc}: {cau}')

with st.container(border=True, key='tn_ket_noi'):
    if sk and phien.get('mo'):
        dau = st.container(horizontal=True, vertical_alignment='center')
        dau.markdown(f'<p class="tn-tt"><span class="tn-dot"></span>Đang nhận hồ sơ <small>từ {escape(str(phien.get("mo_luc", ""))[11:16])} · '
                     f'{phien.get("so_thiet_bi", 0)} điện thoại · {escape(ten_dia_ban)}</small></p>', unsafe_allow_html=True, width='stretch')
        with dau.popover('Đóng nhận hồ sơ'):
            st.warning('Đóng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; hồ sơ đã nhận vẫn còn. Điện thoại muốn chụp tiếp phải ghép nối lại sau khi mở.')
            if st.button('Xác nhận đóng', type='primary', key='tn_dong_phien'):
                try:
                    kq = TN.dong_phien()
                    st.toast(f'Đã đóng nhận hồ sơ, thu hồi {kq.get("da_thu_hoi", 0)} điện thoại', icon=':material/check:')
                except TN.MayChuTat:
                    st.error('Máy chủ tiếp nhận không trả lời — khởi động lại chay_giao_dien.bat')
                st.rerun()
        trai, phai = st.columns([3, 1], gap='large', vertical_alignment='top')
        with trai:
            so = ''.join(f'<span>{escape(c)}</span>' for c in str(phien.get('pin', '')))
            st.markdown(f'<p class="tn-nhan">PIN dùng chung cho mọi điện thoại</p><p class="tn-pin">{so}</p>'
                        '<ol class="tn-buoc"><li>Trên điện thoại cùng Wi-Fi, mở app Camera và quét mã QR bên phải</li>'
                        '<li>Bấm liên kết hiện ra — trang chụp hồ sơ mở với PIN điền sẵn</li>'
                        '<li>Đặt tên điện thoại rồi bấm <b>Ghép nối</b> (giữ 12 giờ)</li></ol>'
                        f'<p class="tn-phu">Không quét được: mở <code>{escape(sk["url"])}</code> rồi gõ PIN.</p>', unsafe_allow_html=True)
            if not sk.get('goi_y_ma'):
                st.caption('Máy chủ không đọc mã tự động (RapidOCR tắt hoặc chưa cài) — mã hồ sơ sẽ là CHUARO_… chờ sửa ở dưới.')
        with phai, st.container(key='tn_qr'):
            try:
                st.image(TN.qr_png(phien.get('pin')), width='stretch')
            except LOI as e:
                st.caption(thong_bao.cau_loi(e))
        try:
            tb = TN.thiet_bi()
        except TN.MayChuTat:
            tb = []
        tb = [t for t in tb if t['con_han']]
        if tb:
            with st.container(key='tn_may'):
                st.markdown(f'<p class="tn-nhan">Điện thoại đang ghép nối ({len(tb)})</p>', unsafe_allow_html=True)
                for t in tb:
                    h = st.container(horizontal=True, vertical_alignment='center', gap='small')
                    h.markdown(f'**{t["ten"]}** · {t["ip"]} · dùng lần cuối {str(t["lan_cuoi"])[11:16]}', width='stretch')
                    if h.button('Thu hồi', key=f'tn_thu_hoi_{t["id"]}', type='tertiary', help='Điện thoại này phải ghép nối lại bằng PIN'):
                        TN.thu_hoi(t['id'])
                        st.rerun()
    else:
        # ---- chưa mở: một nút làm cả ba việc (tường lửa → máy chủ → PIN phiên)
        if sk:
            st.markdown(f'<p class="tn-tt"><span class="tn-dot tat"></span>Chưa mở nhận hồ sơ <small>{escape(ten_dia_ban)}</small></p>',
                        unsafe_allow_html=True)
            st.markdown('Máy chủ tiếp nhận đang chạy nhưng điện thoại chưa ghép nối được. Bấm **Mở nhận hồ sơ** để tạo PIN dùng chung và mã QR.')
        else:
            st.markdown(f'<p class="tn-tt"><span class="tn-dot tat"></span>Máy chủ tiếp nhận chưa chạy <small>{escape(ten_dia_ban)}</small></p>',
                        unsafe_allow_html=True)
            st.markdown('Bấm **Mở nhận hồ sơ**: tự mở cổng trên tường lửa Windows (lần đầu Windows hỏi quyền quản trị — bấm Yes), khởi động '
                        'máy chủ và tạo PIN dùng chung cho điện thoại. Hồ sơ đã nhận vẫn xem và chuyển được ở dưới.')
        if st.button('Mở nhận hồ sơ', type='primary', key='tn_mo_phien'):
            with st.spinner('Đang mở cổng tường lửa, khởi động máy chủ…'):
                kq = TN.bat_dau_nhan()
            st.session_state['tn_kq_mo'] = kq
            st.rerun()

# ==================================================================================================================
# 2. Hồ sơ theo ngày: số liệu, lọc, danh sách + chi tiết
# ==================================================================================================================
c_tieu_de, c_ngay = st.columns([4, 1], vertical_alignment='bottom')
c_tieu_de.markdown('#### Hồ sơ nhận được')
ngay = c_ngay.date_input('Ngày', value=TN.hom_nay(), key='tn_ngay', format='DD/MM/YYYY')
try:
    ds = TN.ho_so_ngay(ngay)
except LOI as e:
    st.error(thong_bao.cau_loi(e))
    st.stop()
tt = TN.tom_tat(ds)
so_cho = tt['trang_thai'].get('cho_chuyen', 0) + tt['trang_thai'].get('trung', 0) + tt['trang_thai'].get('loi_chuyen', 0)
with st.container(horizontal=True, key='tn_so'):
    st.metric('Hồ sơ', tt['tong'], help='Hồ sơ điện thoại tạo trong ngày (không tính đã hủy)')
    st.metric('Chờ chuyển', so_cho, help='Đã Hoàn tất trên điện thoại, chưa vào thư mục quét (kể cả trùng mã / lỗi chuyển)')
    st.metric('Đã chuyển', tt['trang_thai'].get('da_chuyen', 0))
    st.metric('Cần kiểm mã', tt['can_kiem'], help='Máy đọc mã chưa chắc hoặc không đọc được — đối chiếu ảnh bìa rồi sửa')
    st.metric('Điện thoại', len(tt['thiet_bi']))
if tt['tong']:
    st.caption('Theo thôn: ' + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thon'].items())) + '   |   Theo điện thoại: '
               + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thiet_bi'].items()))
               + f'   |   {tt["trang"]["GCN"]} trang GCN, {tt["trang"]["GT"]} trang GT' + (f' · {tt["da_sua_ma"]} mã đã sửa tay' if tt['da_sua_ma'] else ''))
if not ds:
    st.markdown('<p class="tn-trong">' + ('Chưa có hồ sơ nào trong ngày này.' if ngay != TN.hom_nay() else
                'Chưa có hồ sơ nào hôm nay. Bấm Mở nhận hồ sơ, điện thoại quét QR để ghép nối, chọn thôn, chụp GCN rồi GT, bấm Hoàn tất.')
                + '</p>', unsafe_allow_html=True)
    st.stop()

rows = TN.bang(ds)
theo_id = {h['id']: h for h in ds}


def _thuoc(r, loc):
    if loc == 'can_kiem':
        return r['can_kiem']
    if loc == 'cho_chuyen':
        return r['trang_thai'] in ('Chờ chuyển', 'Trùng mã', 'Lỗi chuyển')
    if loc == 'dang_chup':
        return r['trang_thai'] == 'Đang chụp'
    if loc == 'da_chuyen':
        return r['trang_thai'] == 'Đã chuyển'
    return True


loc = st.segmented_control('Lọc hồ sơ', options=list(LOC), format_func=LOC.get, default='tat_ca', key='tn_loc',
                           label_visibility='collapsed') or 'tat_ca'
hang = [r for r in rows if _thuoc(r, loc)]
ids = [r['id'] for r in hang]
if st.session_state.get('tn_chon') not in ids:          # mở sẵn: hồ sơ cần kiểm đầu tiên, không có thì hồ sơ đầu đã có ảnh
    st.session_state['tn_chon'] = next((r['id'] for r in hang if r['can_kiem']), next((r['id'] for r in hang if r['GCN'] or r['GT']),
                                                                                       ids[0] if ids else None))
chon = st.session_state['tn_chon']


def _chon(hid):
    st.session_state['tn_chon'] = hid


c_ds, c_ct = st.columns([2, 3], gap='medium', vertical_alignment='top')
with c_ds:
    if not hang:
        st.markdown(f'<p class="tn-trong">Không có hồ sơ nào ở mục {escape(LOC[loc])}.</p>', unsafe_allow_html=True)
    else:
        if chon:
            st.html(f'<style>.st-key-tn_ds .st-key-tn_chon_{chon} .stButton button {{ background: #ececec; }}</style>')
        with st.container(height=560 if len(hang) > 9 else 'content', border=False, key='tn_ds'):
            for r in hang:
                h = st.container(horizontal=True, vertical_alignment='center', gap='small')
                ma = r['ma'] or '(chưa có mã)'
                trang = f'GCN {r["GCN"]} · GT {r["GT"]}' + (' ⚠' if r['GCN'] not in (0, 2) and r['trang_thai'] != 'Đang chụp' else '')
                h.button(f'**{ma}** {r["thon"]} · {r["gio"]} · {trang}', key=f'tn_chon_{r["id"]}', width='stretch',
                         on_click=_chon, args=(r['id'],))
                h.markdown(_vien('Cần kiểm', 'kiem') if r['can_kiem'] else _vien(r['trang_thai'], VIEN.get(r['trang_thai'], '')),
                           unsafe_allow_html=True, width='content')

with c_ct:
    h = theo_id.get(chon)
    r = next((x for x in hang if x['id'] == chon), None)
    with st.container(border=True, key='tn_chi_tiet'):
        if not h:
            st.markdown('<p class="tn-trong">Chọn một hồ sơ ở danh sách bên trái.</p>', unsafe_allow_html=True)
        else:
            vi_tri = ids.index(chon)
            dau = st.container(horizontal=True, vertical_alignment='center', gap='small')
            dau.markdown(f'<p class="tn-ma{"" if h.get("ma") else " trong"}">{escape(h.get("ma") or "(chưa có mã)")}</p>',
                         unsafe_allow_html=True, width='stretch')
            dau.markdown(_vien(r['trang_thai'], VIEN.get(r['trang_thai'], '')), unsafe_allow_html=True, width='content')
            dau.button('‹ Trước', key='tn_truoc', type='tertiary', disabled=vi_tri == 0, on_click=_chon, args=(ids[max(vi_tri - 1, 0)],))
            dau.button('Sau ›', key='tn_sau', type='tertiary', disabled=vi_tri == len(ids) - 1,
                       on_click=_chon, args=(ids[min(vi_tri + 1, len(ids) - 1)],))
            if r['can_kiem'] or (r['ghi_chu'] and r['trang_thai'] != 'Đã chuyển'):
                st.markdown(f'<p class="tn-ly-do">{escape(r["ghi_chu"] or "Cần kiểm mã")}</p>', unsafe_allow_html=True)
            # ---- ảnh trang: GCN 1 mặc định, chuyển trang GCN / GT
            trang = sorted(h.get('trang', []), key=lambda t: (t['loai'] != 'GCN', t['stt']))
            if trang:
                tid = trang[0]['id']
                if len(trang) > 1:
                    tid = st.segmented_control('Trang', options=[t['id'] for t in trang], key=f'tn_trang_{h["id"]}', default=tid,
                                               format_func=lambda i: next(f'{t["loai"]} {t["stt"]}' for t in trang if t['id'] == i),
                                               label_visibility='collapsed') or tid
                t = next(t for t in trang if t['id'] == tid)
                p = TN.kho().duong_dan_anh(h, t)
                if not p.is_file():
                    p = TN.kho().duong_dan_thu_nho(h, t)
                with st.container(key='tn_anh'):
                    if p.is_file():
                        st.image(str(p), width='stretch')
                    else:
                        st.caption(f'Không thấy ảnh {t["loai"]} {t["stt"]}')
            else:
                st.markdown('<p class="tn-trong">Điện thoại chưa gửi trang nào.</p>', unsafe_allow_html=True)
            # ---- sửa mã: Enter hoặc Lưu mã → ghi rồi sang hồ sơ cần kiểm kế tiếp
            if h.get('trang_thai') == 'da_chuyen':
                st.caption(f'Đã chuyển vào `{(h.get("chuyen") or {}).get("dich", "")}` — đổi mã sau khi chuyển: đổi tên thư mục trong '
                           '`dau_vao/ho_so_quet/<thôn>/` trước khi OCR.')
            else:
                goi_y = h.get('ma') if h.get('ma') and not str(h['ma']).startswith('CHUARO_') else (h.get('ma_goi_y') or '')
                with st.form(key='tn_form_ma', border=False, enter_to_submit=True):
                    hang_ma = st.container(horizontal=True, vertical_alignment='bottom', gap='small')
                    ma_moi = hang_ma.text_input('Mã hồ sơ', value=goi_y, key=f'tn_ma_{h["id"]}', placeholder='Ví dụ: AA 00118474',
                                                width='stretch', help='Số phát hành GCN in ở góc bìa (2 chữ cái + 6 hoặc 8 chữ số)')
                    luu = hang_ma.form_submit_button('Lưu mã', type='primary', key='tn_luu_ma')
                ung_vien = [u for u in (h.get('ma_ung_vien') or []) if u != h.get('ma_goi_y')]
                st.caption(f'Máy đọc: {h.get("ma_goi_y") or "(không đọc được)"}' + (f' · ứng viên khác: {", ".join(ung_vien)}' if ung_vien else '')
                           + ' · Enter để lưu và sang hồ sơ cần kiểm kế tiếp')
                if luu:
                    cau, kq = TN.sua_ma(h['id'], ma_moi.strip())
                    if cau:
                        st.error(cau)
                    else:
                        if kq.get('canh_bao'):
                            st.session_state['tn_canh_bao'] = f'{ma_moi.strip()}: {kq["canh_bao"]}'
                        st.toast(f'Đã lưu mã {ma_moi.strip()}', icon=':material/check:')
                        sau = [x['id'] for x in hang[vi_tri + 1:] + hang[:vi_tri] if x['can_kiem']]
                        st.session_state['tn_chon'] = sau[0] if sau else ids[min(vi_tri + 1, len(ids) - 1)]
                        st.rerun()
                if st.session_state.get('tn_canh_bao'):
                    st.warning(st.session_state.pop('tn_canh_bao'))
            st.caption(f'{(h.get("thiet_bi") or {}).get("ten", "")} · {str(h.get("tao_luc", ""))[11:16]} · {len(h.get("trang", []))} trang · '
                       f'ảnh ở `{paths.rel(TN.kho().thu_muc(h["id"]))}`')

# ==================================================================================================================
# 3. Chuyển vào thư mục quét và OCR
# ==================================================================================================================
cho = [h for h in ds if h.get('trang_thai') in ('cho_chuyen', 'trung', 'loi_chuyen')]
can_kiem = [h for h in cho if h.get('can_kiem')]
dang_chup = [h for h in ds if h.get('trang_thai') == 'dang_chup']
with st.container(key='tn_hanh_dong'):
    ca_chua_kiem = st.checkbox('Chuyển cả hồ sơ chưa kiểm mã', key='tn_ca_chua_kiem', value=False, disabled=not can_kiem,
                               help='Hồ sơ mã CHUARO_… hoặc máy đọc chưa chắc vẫn chuyển — sau này đổi tên thư mục trong ho_so_quet trước khi OCR')
    chuyen_duoc = [h for h in cho if ca_chua_kiem or not h.get('can_kiem')]
    ly_do = None
    if status['running']:
        ly_do = f'Đang chạy {status["label"]} — chờ xong rồi chuyển.'
    elif not cho:
        ly_do = 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).'
    elif not chuyen_duoc:
        ly_do = f'Còn {len(can_kiem)} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".'
    c_nut, c_ly_do = st.columns([1, 2], vertical_alignment='center')
    if ly_do:
        c_ly_do.caption(ly_do)
    elif len(chuyen_duoc) < len(cho):
        c_ly_do.caption(f'Chuyển {len(chuyen_duoc)} hồ sơ; {len(cho) - len(chuyen_duoc)} hồ sơ cần kiểm mã để lại.')
    else:
        c_ly_do.caption(f'Chuyển {len(chuyen_duoc)} hồ sơ vào thư mục quét của thôn rồi chạy Bước 4 cho từng thôn.')
    if dang_chup:
        c_ly_do.caption(f'{len(dang_chup)} hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.')
    if c_nut.button(NHAN_CHUYEN, type='primary', key='tn_chuyen', disabled=bool(ly_do), help=ly_do, width='stretch'):
        kq = []
        for h in chuyen_duoc:
            cau, tt_sau, ld = TN.chuyen(h['id'])
            kq.append({'Mã': h.get('ma', ''), 'Thôn': h.get('thon', ''), 'Kết quả': cau or {'da_chuyen': '✓ Đã chuyển', 'trung': '✗ Trùng — không chuyển',
                                                                                      'loi_chuyen': '✗ Lỗi'}.get(tt_sau, tt_sau), 'Ghi chú': ld})
        st.session_state['tn_ket_qua'] = kq
        st.session_state['tn_hang_doi'] = TN.thon_can_ocr(TN.ho_so_ngay(ngay))
        st.rerun()

if st.session_state.get('tn_ket_qua'):
    kq = st.session_state['tn_ket_qua']
    so_ok = sum(1 for k in kq if k['Kết quả'].startswith('✓'))
    st.markdown(f'**Kết quả chuyển:** {so_ok} đã chuyển' + (f', {len(kq) - so_ok} không chuyển (xem Ghi chú)' if len(kq) > so_ok else ''))
    st.dataframe(pd.DataFrame(kq), hide_index=True, width='stretch')
    if st.button('Ẩn kết quả', key='tn_an_kq'):
        st.session_state.pop('tn_ket_qua', None)
        st.rerun()

hang_doi = st.session_state.get('tn_hang_doi') or []
if hang_doi:
    @st.fragment(run_every='3s')
    def _ocr_tung_thon():
        s = runner.status()
        hd = st.session_state.get('tn_hang_doi') or []
        if not hd:
            return
        if s['running']:
            st.info(f'Đang chạy {s["label"]} — {s["elapsed"]}; còn {len(hd)} thôn chờ OCR: {", ".join(hd)}. Xem chi tiết ở trang Chạy bước OCR.')
            return
        thon = hd[0]
        ok, vi_sao = commands.ket_noi_ocr()
        if not ok:
            st.session_state['tn_hang_doi'] = []
            st.warning(f'Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR ({thong_bao.cau_chuoi(vi_sao)}) — chạy Bước 4 '
                       f'cho thôn {", ".join(hd)} ở trang Chạy bước OCR khi có kết nối.')
            return
        try:
            script, args, _ = commands.build_argv(4, {'don_vi': thon, 'engine': 'llm'})
            runner.start(commands.nhan_buoc(4, 'ocr'), script, args, extra_env=commands.moi_truong_chay())
            st.session_state['tn_hang_doi'] = hd[1:]
            st.rerun()
        except (RuntimeError, ValueError) as e:
            st.session_state['tn_hang_doi'] = []
            st.error(thong_bao.cau_loi(e))
    _ocr_tung_thon()

da = [h for h in ds if h.get('trang_thai') == 'da_chuyen']
if da:
    with st.expander(f'Hồ sơ đã chuyển trong ngày ({len(da)})', expanded=False):
        st.dataframe(pd.DataFrame([{'Mã': h.get('ma'), 'Thôn': h.get('thon'), 'Thư mục': (h.get('chuyen') or {}).get('dich', ''),
                                    'Lúc': str((h.get('chuyen') or {}).get('luc', ''))[11:16]} for h in da]), hide_index=True, width='stretch')
        st.caption('Đổi mã sau khi đã chuyển: đổi tên thư mục trong `dau_vao/ho_so_quet/<thôn>/` trước khi OCR; đã OCR rồi thì theo quy tắc '
                   'Ép chạy lại của Bước 4.')
