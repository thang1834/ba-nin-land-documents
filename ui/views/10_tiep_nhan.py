"""Trang Tiếp nhận hồ sơ (09/11/2026): điện thoại trong mạng LAN chụp GCN/GT gửi về máy chủ tiếp nhận (scripts/may_chu, cổng
config.MAY_CHU_CONG). Khối Nhận hồ sơ từ điện thoại: nút Mở nhận hồ sơ (tự mở tường lửa, khởi động máy chủ, PIN dùng chung) → QR + PIN
cho mọi điện thoại, thiết bị đang ghép nối (Thu hồi), Đóng nhận hồ sơ (thu hồi tất cả). Khối theo ngày: số hồ sơ thu được
theo thôn / thiết bị, bảng hồ sơ (sửa cột Mã hồ sơ — mã do RapidOCR đọc, hàng cần kiểm lên đầu), ảnh bìa để đối chiếu, nút Chuyển vào thư
mục quét và OCR: dựng <Mã> - GCN.pdf / GT.pdf vào dau_vao/ho_so_quet/<thôn>/<Mã>/ rồi chạy Bước 4 từng thôn qua JobRunner. Chỉ chế độ máy."""

from datetime import date

import pandas as pd
import streamlit as st

from core import commands, paths, thong_bao
from core import tiep_nhan as TN
from core.runner import get_runner

cfg = paths.config
NHAN_CHUYEN = 'Chuyển vào thư mục quét và OCR'
LOI = (OSError, ValueError, KeyError, TypeError)

if paths.tren_kho():
    st.info('Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy: ảnh chụp từ điện thoại lưu trên máy chủ rồi ghép thành PDF; chế độ kho Drive '
            'chưa hỗ trợ.')
    st.stop()
if not paths.co_dia_ban():
    st.warning('Chưa chọn địa bàn — chọn ở thanh bên rồi tải lại trang.')
    st.stop()

runner = get_runner()
status = runner.status()
sk = TN.suc_khoe()

# ==================================================================================================================
# 1. Máy chủ: trạng thái, QR + PIN, thiết bị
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
if sk and phien.get('mo'):
    # ---- đang mở: QR + PIN dùng chung cho mọi điện thoại, danh sách máy, nút Đóng
    c1, c2 = st.columns([3, 2], vertical_alignment='top')
    with c1:
        st.success(f'**Đang nhận hồ sơ** từ {str(phien.get("mo_luc", ""))[11:16]} — PIN dùng chung: **`{phien.get("pin")}`** · '
                   f'{phien.get("so_thiet_bi", 0)} điện thoại đang ghép nối' + (f' · địa bàn {sk["ten"]}' if sk.get('ten') else ''))
        st.markdown(f'Điện thoại cùng Wi-Fi: mở app Camera quét QR bên phải → bấm liên kết hiện ra → trang chụp hồ sơ mở trong trình duyệt với PIN '
                    f'điền sẵn → bấm **Ghép nối**. Hoặc gõ tay `{sk["url"]}` rồi nhập PIN. Mỗi điện thoại ghép một lần, giữ 12 giờ.')
        if not sk.get('goi_y_ma'):
            st.caption('Máy chủ không đọc mã tự động (RapidOCR tắt hoặc chưa cài) — mã hồ sơ sẽ là CHUARO_… chờ sửa ở bảng dưới.')
        with st.popover('Đóng nhận hồ sơ'):
            st.warning('Đóng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; hồ sơ đã nhận vẫn còn. Điện thoại muốn chụp tiếp phải ghép nối lại sau khi mở.')
            if st.button('Xác nhận đóng', type='primary', key='tn_dong_phien'):
                try:
                    kq = TN.dong_phien()
                    st.toast(f'Đã đóng nhận hồ sơ, thu hồi {kq.get("da_thu_hoi", 0)} điện thoại', icon=':material/check:')
                except TN.MayChuTat:
                    st.error('Máy chủ tiếp nhận không trả lời — khởi động lại chay_giao_dien.bat')
                st.rerun()
    with c2:
        try:
            st.image(TN.qr_png(phien.get('pin')), width=200, caption=f'Quét để mở trang chụp hồ sơ (PIN {phien.get("pin")} điền sẵn)')
        except LOI as e:
            st.caption(thong_bao.cau_loi(e))
    try:
        tb = TN.thiet_bi()
    except TN.MayChuTat:
        tb = []
    tb = [t for t in tb if t['con_han']]
    if tb:
        with st.expander(f'Điện thoại đang ghép nối ({len(tb)})', expanded=False):
            for t in tb:
                a, b = st.columns([5, 1], vertical_alignment='center')
                a.markdown(f'**{t["ten"]}** — {t["ip"]} · dùng lần cuối {str(t["lan_cuoi"])[:16].replace("T", " ")}')
                if b.button('Thu hồi', key=f'tn_thu_hoi_{t["id"]}', help='Điện thoại này phải ghép nối lại bằng PIN'):
                    TN.thu_hoi(t['id'])
                    st.rerun()
else:
    # ---- chưa mở: một nút làm cả ba việc (tường lửa → máy chủ → PIN phiên)
    if sk:
        st.info('Máy chủ tiếp nhận đang chạy nhưng **chưa mở nhận hồ sơ** — điện thoại chưa ghép nối được.' + (f' Địa bàn {sk["ten"]}.' if sk.get('ten') else ''))
    else:
        st.info('Máy chủ tiếp nhận chưa chạy. Bấm **Mở nhận hồ sơ**: tự mở cổng trên tường lửa Windows (lần đầu Windows hỏi quyền quản trị — bấm Yes), '
                'khởi động máy chủ và tạo PIN dùng chung cho điện thoại. Hồ sơ đã nhận vẫn xem và chuyển được ở dưới.')
    if st.button('Mở nhận hồ sơ', type='primary', key='tn_mo_phien'):
        with st.spinner('Đang mở cổng tường lửa, khởi động máy chủ…'):
            kq = TN.bat_dau_nhan()
        st.session_state['tn_kq_mo'] = kq
        st.rerun()

# ==================================================================================================================
# 2. Hồ sơ theo ngày
# ==================================================================================================================
st.markdown('#### Hồ sơ nhận được')
c_ngay, c_tom = st.columns([1, 4], vertical_alignment='bottom')
ngay = c_ngay.date_input('Ngày', value=TN.hom_nay(), key='tn_ngay', format='DD/MM/YYYY')
try:
    ds = TN.ho_so_ngay(ngay)
except LOI as e:
    st.error(thong_bao.cau_loi(e))
    st.stop()
tt = TN.tom_tat(ds)
m = c_tom.columns(5)
m[0].metric('Hồ sơ', tt['tong'])
m[1].metric('Chờ chuyển', tt['trang_thai'].get('cho_chuyen', 0) + tt['trang_thai'].get('trung', 0) + tt['trang_thai'].get('loi_chuyen', 0))
m[2].metric('Đã chuyển', tt['trang_thai'].get('da_chuyen', 0))
m[3].metric('Cần kiểm mã', tt['can_kiem'])
m[4].metric('Điện thoại', len(tt['thiet_bi']))
if tt['tong']:
    st.caption('Theo thôn: ' + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thon'].items())) + '   |   Theo điện thoại: '
               + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thiet_bi'].items()))
               + f'   |   {tt["trang"]["GCN"]} trang GCN, {tt["trang"]["GT"]} trang GT' + (f' · {tt["da_sua_ma"]} mã đã sửa tay' if tt['da_sua_ma'] else ''))
if not ds:
    st.info('Chưa có hồ sơ nào trong ngày này.' if ngay != TN.hom_nay() else
            'Chưa có hồ sơ nào hôm nay. Bấm Mở nhận hồ sơ, điện thoại quét QR để ghép nối, chọn thôn, chụp GCN rồi GT, bấm Hoàn tất.')
    st.stop()

rows = TN.bang(ds)
df = pd.DataFrame(rows)
sua_duoc = [r['trang_thai'] != 'Đã chuyển' for r in rows]
df_hien = df.rename(columns=TN.TIEU_DE)
bang = st.data_editor(
    df_hien, key='tn_bang', hide_index=True, width='stretch',
    disabled=[v for k, v in TN.TIEU_DE.items() if k != 'ma'],
    column_order=[TN.TIEU_DE[k] for k in ('gio', 'thon', 'thiet_bi', 'ma', 'ma_goi_y', 'can_kiem', 'GCN', 'GT', 'trang_thai', 'ghi_chu')],
    column_config={TN.TIEU_DE['ma']: st.column_config.TextColumn(help='Mã hồ sơ (số phát hành GCN, ví dụ AA 00118474) — sửa rồi bấm Lưu mã'),
                   TN.TIEU_DE['can_kiem']: st.column_config.CheckboxColumn(help='Máy đọc mã chưa chắc hoặc không đọc được'),
                   TN.TIEU_DE['ghi_chu']: st.column_config.TextColumn(width='large')})
doi = [(rows[i]['id'], str(bang.iloc[i][TN.TIEU_DE['ma']]).strip()) for i in range(len(rows))
       if sua_duoc[i] and str(bang.iloc[i][TN.TIEU_DE['ma']]).strip() != rows[i]['ma']]

c_luu, c_xem = st.columns([1, 3], vertical_alignment='center')
if c_luu.button('Lưu mã', key='tn_luu_ma', disabled=not doi, help='Ghi các ô Mã hồ sơ vừa sửa trong bảng'):
    loi = []
    for hid, ma in doi:
        cau, kq = TN.sua_ma(hid, ma)
        if cau:
            loi.append(f'{ma}: {cau}')
        elif kq.get('canh_bao'):
            loi.append(f'{ma}: {kq["canh_bao"]}')
    if loi:
        st.warning('\n\n'.join(loi))
    else:
        st.toast(f'Đã lưu {len(doi)} mã', icon=':material/check:')
    st.rerun()
chon = c_xem.selectbox('Xem ảnh bìa của hồ sơ', options=[''] + [r['id'] for r in rows], key='tn_xem',
                       format_func=lambda i: '(chọn hồ sơ)' if not i else next(f'{r["gio"]} · {r["thon"]} · {r["ma"] or "(chưa có mã)"}' for r in rows if r['id'] == i))
if chon:
    h = next(x for x in ds if x['id'] == chon)
    p = TN.anh_bia(h)
    a, b = st.columns([1, 2])
    if p:
        a.image(str(p), caption='Trang GCN 1 (ảnh nhỏ)', width='stretch')
    else:
        a.caption('Chưa có ảnh trang GCN 1')
    with b:
        st.markdown(f'**Mã:** {h.get("ma") or "(chưa có)"} · máy đọc: {h.get("ma_goi_y") or "(không)"}'
                    + (f' · ứng viên khác: {", ".join(h.get("ma_ung_vien", [])[1:])}' if len(h.get('ma_ung_vien') or []) > 1 else ''))
        st.caption(f'Thiết bị {(h.get("thiet_bi") or {}).get("ten", "")} · tạo {str(h.get("tao_luc", ""))[:16].replace("T", " ")} · '
                   f'{len(h.get("trang", []))} trang · ảnh ở `{paths.rel(TN.kho().thu_muc(h["id"]))}`')
        if h.get('chuyen', {}) and h['chuyen'].get('dich'):
            st.caption(f'Đã chuyển vào `{h["chuyen"]["dich"]}`')

# ==================================================================================================================
# 3. Chuyển vào thư mục quét và OCR
# ==================================================================================================================
cho = [h for h in ds if h.get('trang_thai') in ('cho_chuyen', 'trung', 'loi_chuyen')]
can_kiem = [h for h in cho if h.get('can_kiem')]
dang_chup = [h for h in ds if h.get('trang_thai') == 'dang_chup']
ca_chua_kiem = st.checkbox('Chuyển cả hồ sơ chưa kiểm mã', key='tn_ca_chua_kiem', value=False, disabled=not can_kiem,
                           help='Hồ sơ mã CHUARO_… hoặc máy đọc chưa chắc vẫn chuyển — sau này đổi tên thư mục trong ho_so_quet trước khi OCR')
chuyen_duoc = [h for h in cho if ca_chua_kiem or not h.get('can_kiem')]
dv_chay = commands.don_vi_cua_viec(status)
ly_do = None
if status['running']:
    ly_do = f'Đang chạy {status["label"]} — chờ xong rồi chuyển.'
elif not cho:
    ly_do = 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).'
elif not chuyen_duoc:
    ly_do = f'Còn {len(can_kiem)} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".'
if ly_do:
    st.caption(ly_do)
elif len(chuyen_duoc) < len(cho):
    st.caption(f'Chuyển {len(chuyen_duoc)} hồ sơ; {len(cho) - len(chuyen_duoc)} hồ sơ cần kiểm mã để lại.')
if dang_chup:
    st.caption(f'{len(dang_chup)} hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.')
if st.button(NHAN_CHUYEN, type='primary', key='tn_chuyen', disabled=bool(ly_do), help=ly_do):
    kq = []
    for h in chuyen_duoc:
        cau, tt_sau, ld = TN.chuyen(h['id'])
        kq.append({'Mã': h.get('ma', ''), 'Thôn': h.get('thon', ''), 'Kết quả': cau or {'da_chuyen': 'Đã chuyển', 'trung': 'Trùng — không chuyển',
                                                                                  'loi_chuyen': 'Lỗi'}.get(tt_sau, tt_sau), 'Ghi chú': ld})
    st.session_state['tn_ket_qua'] = kq
    st.session_state['tn_hang_doi'] = TN.thon_can_ocr(TN.ho_so_ngay(ngay))
    st.rerun()

if st.session_state.get('tn_ket_qua'):
    st.dataframe(pd.DataFrame(st.session_state['tn_ket_qua']), hide_index=True, width='stretch')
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
