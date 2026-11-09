"""Trang Tiến độ: địa bàn đang chọn lên đầu (ô số, thanh tiến độ), rồi bốn tab — Quy chủ và phân loại (Bước 1, theo thôn / tờ), Hồ sơ OCR
theo thôn (hồ sơ nguồn / đã OCR / rà soát / báo cáo, việc tiếp theo, các phiên), Theo thời gian (biểu đồ theo tuần / tháng từ lần chạy
Bước 4, báo cáo Bước 5 và từ mốc chụp hàng ngày), Mọi địa bàn (bảng các địa bàn trong data/). Số liệu tính ở core/tien_do.py; chỉ chế
độ máy. Bố cục tab + thanh tiến độ từ 09/11/2026 (người dùng yêu cầu trang trực quan hơn, bỏ biểu đồ Thửa phân loại Bước 1 theo kỳ)."""

from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from core import paths, thong_bao, tien_trinh
from core import tien_do as TD

cfg = paths.config
# Màu biểu đồ theo giao diện đen / trắng / xám (04/11/2026): không dùng bảng màu mặc định của Streamlit
MAU_XAM = ['#0d0d0d', '#6e6e6e', '#a3a3a3', '#cfcfcf', '#3d3d3d', '#8f8f8f', '#bdbdbd', '#e0e0e0', '#555555']
MAU_TRANG_THAI = {'Đã kiểm': '#0d0d0d', 'Loại bỏ': '#a3a3a3', 'Chưa kiểm': '#e0e0e0', 'Đã OCR': '#0d0d0d', 'Chưa OCR': '#e0e0e0',
                  'Có chủ': '#0d0d0d', 'Đã quy chủ': '#6e6e6e', 'Còn quy chủ': '#e0e0e0',
                  'Đã thu GCN': '#0d0d0d', 'Đã nộp đơn ĐKĐĐ': '#6e6e6e', 'Còn thu hồ sơ / đơn': '#bdbdbd'}
LOI = (OSError, ValueError, TypeError, KeyError)
CHUA_GAN = '(chưa gán thôn)'

if paths.tren_kho():
    st.info('Trang Tiến độ hiện chỉ đọc dữ liệu trên máy (chế độ máy). Chế độ kho Drive chưa hỗ trợ — xem tiến độ trên máy quản trị '
            'hoặc máy đã kéo dữ liệu về.')
    st.stop()


@st.cache_data(show_spinner='Đang tính tiến độ…', max_entries=8)
def _tinh(dia_ban, dau_vet):
    """Số liệu một địa bàn; khóa theo dấu vết mtime (sổ, thư mục nguồn, từng phiên) nên đổi dữ liệu là tính lại, không thì nhớ."""
    return TD.tinh(dia_ban)


def _gio(luc, dang='%d/%m/%Y %H:%M'):
    return tien_trinh.gio_may(luc.isoformat(timespec='seconds'), dang) if luc else ''


def _ty_le(a, b):
    return f'{a}/{b} ({round(100 * a / b)} %)' if b else '—'


def _cot_chong(bang, x, y, mau, truc_x, truc_y, thu_tu=None, ngang=False):
    """Cột chồng Altair (giữ thứ tự kỳ / thôn như danh sách, không để Vega xếp chữ cái)."""
    df = pd.DataFrame(bang)
    truc = alt.X(f'{x}:N', sort=thu_tu, title=truc_x, axis=alt.Axis(labelAngle=0))
    gia = alt.Y(f'{y}:Q', title=truc_y, stack='zero')
    if ngang:
        truc, gia = alt.Y(f'{x}:N', sort=thu_tu, title=truc_x), alt.X(f'{y}:Q', title=truc_y, stack='zero')
    loai = sorted(df[mau].unique(), key=str.casefold) if mau not in ('Trạng thái',) else list(MAU_TRANG_THAI)
    loai = [t for t in loai if t in set(df[mau])]
    mau_sac = [MAU_TRANG_THAI.get(t, MAU_XAM[i % len(MAU_XAM)]) for i, t in enumerate(loai)]
    ch = alt.Chart(df).mark_bar().encode(truc, gia, color=alt.Color(f'{mau}:N', sort=loai, title=None,
                                                                   scale=alt.Scale(domain=loai, range=mau_sac),
                                                                   legend=alt.Legend(orient='bottom')),
                                          tooltip=[x, mau, y])
    st.altair_chart(ch.properties(height=max(220, 28 * len(thu_tu or [])) if ngang else 260), width='stretch')


def _thua_b1(t):
    """Ô Thửa Bước 1 (09/11/2026, người dùng chốt: tính cả UBND, kèm có chủ / cần quy chủ): "28631 — 19004 có chủ / 9627 cần quy chủ"."""
    if not t['thua_buoc1']:
        return 0
    if t['b1_co_chu'] is None:
        return t['thua_buoc1']
    return f'{t["thua_buoc1"]} — {t["b1_co_chu"]} có chủ / {t["b1_can_quy_chu"]} cần quy chủ'


def _thanh(cot, nhan, a, b, goi_y):
    """Thanh tiến độ một chỉ số (a / b, phần trăm); không có mẫu số thì không vẽ."""
    if b:
        cot.progress(min(1.0, a / b), text=f'{nhan}: {a}/{b} ({round(100 * a / b)} %)')
        cot.caption(goi_y)


def _bang_dia_ban():
    """Bảng mọi địa bàn trong data/ (tab Mọi địa bàn; cũng hiện khi địa bàn đang chọn chưa có dữ liệu)."""
    if not ket_qua and not loi_db:
        st.info('Chưa có địa bàn nào trong `data/` — tạo địa bàn ở thanh bên.')
    else:
        st.dataframe([{'Địa bàn': k['ten'], 'Thửa Bước 1': _thua_b1(k['tong']), 'Hồ sơ quét': k['tong']['ho_so'],
                       'Đã OCR': k['tong']['da_ocr'], 'Dòng đã kiểm': _ty_le(k['tong']['da_kiem'] + k['tong']['loai_bo'], k['tong']['dong']),
                       'Thôn có báo cáo': f'{k["tong"]["thon_co_bao_cao"]}/{k["tong"]["so_thon"]}',
                       'Đã thu GCN (sổ)': _ty_le(k['tong']['da_thu_gcn'] or 0, k['tong']['so_thua'] or 0) if k['so'] else 'chưa có sổ',
                       'Ngoài phân loại (HỒ SƠ OCR)': f'{k["tong"]["ngoai_so_thua"]} thửa, {k["tong"]["ngoai_da_thu_gcn"]} đã thu GCN'
                       if k['so'] and k['tong']['ngoai_so_thua'] else '',
                       'Cập nhật gần nhất': _gio(k['cap_nhat']) or 'chưa có dữ liệu'} for k in ket_qua.values()],
                     hide_index=True, width='stretch')
    for db, cau in loi_db.items():
        st.warning(f'Không tính được tiến độ của {db}: {cau}')


# ---- số liệu mọi địa bàn + mốc hôm nay
ket_qua, loi_db = {}, {}
for db in cfg.liet_ke_dia_ban(cfg.DATA_ROOT):
    try:
        ket_qua[db] = _tinh(db, TD.dau_vet(db))
    except LOI as e:
        loi_db[db] = thong_bao.cau_loi(e)
hom_nay = date.today()
for db, k in ket_qua.items():                  # mốc hôm nay của từng địa bàn, một lần mỗi ngày mỗi phiên trình duyệt
    khoa = f'td_moc_{db}_{hom_nay:%Y%m%d}'
    if k['co_du_lieu'] and not st.session_state.get(khoa):
        TD.chup_moc(k)
        st.session_state[khoa] = True

# ---- đầu trang: tên địa bàn + ↻ Đọc lại (chỉ biểu tượng, như các trang khác)
kq = ket_qua.get(cfg.DIA_BAN)
h1, h2 = st.columns([6, 0.4], vertical_alignment='center')
h1.markdown(f'#### {kq["ten"] if kq else "Tiến độ"}')
if h2.button('', icon=':material/refresh:', key='td_doc_lai', help='Đọc lại: tính lại từ file trên đĩa (bình thường trang tự tính lại khi file đổi)'):
    _tinh.clear()
if kq is None or not kq['co_du_lieu']:
    if kq is not None:
        st.info('Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay lại.')
    _bang_dia_ban()
    st.stop()

# ---- ô số + thanh tiến độ của địa bàn đang chọn
t = kq['tong']
m = st.columns(6)
# Thửa Bước 1 (09/11/2026, người dùng chốt): tổng kể cả UBND; có chủ (Đất ở + NN có chủ) = đã xử lý, đi tiếp luồng scan GCN / đơn ĐKĐĐ;
# cần quy chủ = Ở / NN chưa có chủ + UBND + Đất khác (tien_do._thua_buoc1)
m[0].metric('Thửa Bước 1', t['thua_buoc1'] or '—',
            delta=f'còn {t["b1_can_quy_chu"]} cần quy chủ' if t['b1_can_quy_chu'] else None, delta_color='inverse',
            help='Thửa trong kết quả Bước 1, kể cả thửa UBND'
            + (f': {t["b1_co_chu"]} có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), {t["b1_can_quy_chu"]} cần quy chủ (đất ở / nông '
               'nghiệp chưa có chủ + UBND + đất khác)' if t['b1_co_chu'] is not None else ''))
m[1].metric('Hồ sơ quét', t['ho_so'], help='Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/')
m[2].metric('Đã OCR', t['da_ocr'], delta=f'còn {t["ho_so"] - t["da_ocr"]}' if t['ho_so'] > t['da_ocr'] else None, delta_color='inverse',
            help='Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)')
m[3].metric('Dòng đã kiểm', f'{t["da_kiem"] + t["loai_bo"]}/{t["dong"]}', delta=f'còn {t["chua_kiem"]}' if t['chua_kiem'] else None,
            delta_color='inverse', help='Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát')
m[4].metric('Báo cáo Bước 5', t['so_bao_cao'], help=f'Số file báo cáo đã xuất; {t["thon_co_bao_cao"]}/{t["so_thon"]} thôn đã có báo cáo')
m[5].metric('Đã thu GCN (sổ)', t['da_thu_gcn'] if kq['so'] else '—',
            delta=f'+{t["ngoai_da_thu_gcn"]} ngoài phân loại' if kq['so'] and t['ngoai_da_thu_gcn'] else None, delta_color='off',
            help='Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu)'
            + (f'; sổ {t["so_thua"]} thửa, {t["don_da_nop"]} đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh '
               f'sách phân loại, tính riêng: {t["ngoai_so_thua"]} thửa, {t["ngoai_da_thu_gcn"]} đã thu GCN' if kq['so']
               else ' — chưa có sổ theo dõi'))
# Bốn thanh tiến độ (09/11/2026): nhìn một hàng biết còn bao nhiêu — quy chủ, nộp hồ sơ, OCR, rà soát
p = st.columns(4)
_thanh(p[0], 'Quy chủ', t['b1_da_quy_chu'] or 0, t['b1_can_quy_chu'] or 0, 'thửa cần quy chủ đã có tên chủ')
_thanh(p[1], 'Hồ sơ đã nộp', (t['da_thu_gcn'] or 0) + (t['don_da_nop'] or 0), t['b1_co_chu'] or 0,
       'thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)')
_thanh(p[2], 'OCR hồ sơ', t['da_ocr'], t['ho_so'], 'hồ sơ quét đã có kết quả Bước 4')
_thanh(p[3], 'Rà soát OCR', t['da_kiem'] + t['loai_bo'], t['dong'], 'dòng rà soát đã kiểm hoặc loại bỏ')

tab_qc, tab_ocr, tab_tg, tab_db = st.tabs(['Quy chủ và phân loại', 'Hồ sơ OCR theo thôn', 'Theo thời gian', 'Mọi địa bàn'])
with tab_db:
    _bang_dia_ban()

# ================================================================ tab Quy chủ và phân loại
with tab_qc:
    # Phân loại Bước 1 đủ các nhóm (09/11/2026, người dùng yêu cầu): bảng + cột ngang; cần quy chủ = chưa có chủ + UBND + đất khác; đã
    # quy chủ = đã điền Thông tin chủ / Tên chủ (quy chủ trên Bản đồ), thửa giữ nguyên sheet (tien_do.phan_loai_dia_ban)
    pl = kq['phan_loai']
    if pl:
        st.markdown('##### Phân loại Bước 1')
        c1, c2 = st.columns([3, 2], vertical_alignment='center')
        dong = pl['nhom'] + [{'nhom': 'Tổng', **pl['tong']}]
        c1.dataframe([{'Nhóm': r['nhom'], 'Thửa': r['so_thua'], 'Có chủ': r['co_chu'], 'Cần quy chủ': r['can_quy_chu'],
                       'Đã quy chủ': r['da_quy_chu'], 'Còn quy chủ': r['can_quy_chu'] - r['da_quy_chu']} for r in dong],
                     hide_index=True, width='stretch')
        with c2:
            _cot_chong([{'Nhóm': r['nhom'], 'Trạng thái': tt, 'Số': n} for r in pl['nhom']
                        for tt, n in (('Có chủ', r['co_chu']), ('Đã quy chủ', r['da_quy_chu']), ('Còn quy chủ', r['can_quy_chu'] - r['da_quy_chu']))],
                       'Nhóm', 'Số', 'Trạng thái', None, 'Thửa', thu_tu=[r['nhom'] for r in pl['nhom']], ngang=True)
        st.caption('Có chủ: sheet *Đất ở / NN - Có chủ* của file Bước 1 — đi tiếp luồng scan GCN / đơn ĐKĐĐ. Cần quy chủ: *Đất ở / NN - Chưa có '
                   'chủ* + *Đất UBND* (UBND và đất của dân) + *Đất khác*. Đã quy chủ: thửa cần quy chủ đã có tên ở ô *Thông tin chủ* hoặc *Tên '
                   'chủ* (quy chủ trên trang Bản đồ) — thửa vẫn ở nguyên sheet, không chuyển sang sheet có chủ.')
    else:
        st.caption('Chưa có kết quả Bước 1 — chạy Bước 1 ở trang Chạy bước Excel.')

    # Theo thôn và tờ bản đồ (09/11/2026, người dùng yêu cầu: mỗi thôn có danh sách tờ để quy chủ — thôn này, tờ này còn bao nhiêu thửa
    # cần quy chủ, thu hồ sơ, đơn ĐKĐĐ): tờ gán cho thôn ở hộp ✎ Danh sách của ô Thôn / TDP (cột Tờ bản đồ, thon.json "to_ban_do")
    tt = kq['theo_to']
    if tt:
        st.markdown('##### Theo thôn và tờ bản đồ')
        co_thon = any(r['to'] for r in tt['thon'] if r['thon'])      # đã có thôn gán tờ (thôn chưa gán vẫn có dòng 0)

        def _cot_tt(r):
            return {'Thửa': r['so_thua'], 'Còn quy chủ': r['con_quy_chu'], 'Đã thu GCN': r['da_thu_gcn'], 'Đã nộp đơn ĐKĐĐ': r['da_nop_don'],
                    'Còn thu hồ sơ / đơn': r['con_ho_so']}
        if not co_thon:
            st.info('Chưa gán tờ bản đồ cho thôn nào: bấm ✎ Danh sách cạnh ô Thôn / TDP của thanh bên, chọn tờ ở cột Tờ bản đồ của từng thôn '
                    'để có thống kê theo thôn; dưới đây là theo tờ.')
        else:
            c1, c2 = st.columns([3, 2], vertical_alignment='center')
            c1.dataframe([{'Thôn': r['thon'] or CHUA_GAN, 'Tờ 2 cấp (sau quy đổi)': cfg.chuoi_day_to(r['to']),
                           'Tờ 3 cấp (trước quy đổi)': TD.chuoi_to3(r['to3']), **_cot_tt(r)} for r in tt['thon']],
                         hide_index=True, width='stretch')
            with c2:
                _cot_chong([{'Thôn': r['thon'] or CHUA_GAN, 'Trạng thái': s, 'Số': n} for r in tt['thon']
                            for s, n in (('Đã thu GCN', r['da_thu_gcn']), ('Đã nộp đơn ĐKĐĐ', r['da_nop_don']),
                                         ('Còn thu hồ sơ / đơn', r['con_ho_so']), ('Còn quy chủ', r['con_quy_chu']))],
                           'Thôn', 'Số', 'Trạng thái', None, 'Thửa', thu_tu=[r['thon'] or CHUA_GAN for r in tt['thon']], ngang=True)
        chon = st.selectbox('Tờ bản đồ của thôn', ['(tất cả)'] + [r['thon'] or CHUA_GAN for r in tt['thon']], key='td_thon_to') if co_thon else '(tất cả)'
        dong_to = [r for r in tt['to'] if chon == '(tất cả)' or (r['thon'] or CHUA_GAN) == chon]
        st.dataframe([{'Tờ 2 cấp': r['to'], 'Tờ 3 cấp (xã cũ)': TD.chuoi_to3(r['to3']), 'Thôn': r['thon'], **_cot_tt(r)} for r in dong_to],
                     hide_index=True, width='stretch',
                     height=min(420, 38 + 35 * max(1, len(dong_to))))
        st.caption('Tờ 2 cấp = phần đầu Mã tờ-thửa (tờ BĐĐC hiện hành, sau quy đổi); tờ 3 cấp = số tờ theo xã cũ trước quy đổi (cột Xã 3 cấp, '
                   'Số tờ bản đồ (3 cấp) của file Bước 1 / sổ) của các thửa trong tờ. Thửa theo file Bước 1 (danh sách phân loại). Còn quy chủ: thửa cần quy chủ chưa '
                   'có tên. Đã thu GCN / Đã nộp đơn ĐKĐĐ: theo sổ theo dõi. Còn thu hồ sơ / đơn: thửa đã có chủ (có chủ hoặc đã quy chủ) mà sổ '
                   'chưa ghi thu GCN hay nộp đơn.')
        ng = tt['ngoai']
        if ng['to']:                                # thửa chỉ có trong sổ (sheet HỒ SƠ OCR): bảng riêng, không cộng vào trên (09/11/2026)
            st.markdown('###### Ngoài phân loại (sheet HỒ SƠ OCR)')
            dong_ng = [r for r in ng['to'] if chon == '(tất cả)' or (r['thon'] or CHUA_GAN) == chon]
            st.dataframe([{'Tờ 2 cấp': r['to'], 'Tờ 3 cấp (xã cũ)': TD.chuoi_to3(r['to3']), 'Thôn': r['thon'], 'Thửa': r['so_thua'],
                           'Đã thu GCN': r['da_thu_gcn'], 'Đã nộp đơn ĐKĐĐ': r['da_nop_don']}
                          for r in dong_ng], hide_index=True, width='stretch', height=min(300, 38 + 35 * max(1, len(dong_ng))))
            st.caption(f'{sum(r["so_thua"] for r in ng["to"])} thửa có hồ sơ mà bảng phân loại Bước 1 không có — Bước 5 thêm vào sheet HỒ SƠ OCR của '
                       'sổ; đếm riêng, không cộng vào tổng thửa và các nhóm phân loại.')

# ================================================================ tab Hồ sơ OCR theo thôn
with tab_ocr:
    thon = kq['thon']
    if thon:
        bang_thon = [{'Thôn': r['thon'], 'Hồ sơ quét': r['ho_so'], 'Đã OCR': r['da_ocr'], 'Dòng': r['dong'], 'Đã kiểm': r['da_kiem'],
                      'Loại bỏ': r['loai_bo'], 'Chưa kiểm': r['chua_kiem'],
                      'Đơn ĐKĐĐ': f'{r["don"]["ho_so"]} hồ sơ, {r["don"]["chua_kiem"]} dòng chưa kiểm' if r['don'] else '',
                      'Báo cáo gần nhất': (_gio(r['bao_cao']['luc']) + (' · đạt' if r['bao_cao']['dat'] else ' · chưa đạt' if r['bao_cao']['dat'] is False else ''))
                      if r['bao_cao'] else '', 'OCR gần nhất': _gio(r['ocr_luc']), 'Việc tiếp theo': r['viec']} for r in thon]
        st.dataframe(bang_thon, hide_index=True, width='stretch')
        co_viec = [r for r in thon if r['ho_so'] or r['da_ocr']]
        if co_viec:
            c1, c2 = st.columns(2)
            ten_thon = [r['thon'] for r in co_viec]
            with c1:
                _cot_chong([{'Thôn': r['thon'], 'Trạng thái': tt, 'Số': n} for r in co_viec
                            for tt, n in (('Đã OCR', r['da_ocr']), ('Chưa OCR', max(0, r['ho_so'] - r['da_ocr'])))],
                           'Thôn', 'Số', 'Trạng thái', None, 'Hồ sơ quét', thu_tu=ten_thon, ngang=True)
            with c2:
                _cot_chong([{'Thôn': r['thon'], 'Trạng thái': tt, 'Số': n} for r in co_viec
                            for tt, n in (('Đã kiểm', r['da_kiem']), ('Loại bỏ', r['loai_bo']), ('Chưa kiểm', r['chua_kiem']))],
                           'Thôn', 'Số', 'Trạng thái', None, 'Dòng rà soát', thu_tu=ten_thon, ngang=True)
        with st.expander('Việc tiếp theo theo thôn', expanded=True):
            for r in thon:
                if r['ho_so'] or r['da_ocr'] or r['don']:
                    st.markdown(f'- **{r["thon"]}**: {r["viec"]}' + (f' Đơn ĐKĐĐ: {r["don"]["chua_kiem"]} dòng chưa kiểm.' if r['don'] and r['don']['chua_kiem'] else ''))
            chua = [r['thon'] for r in thon if not (r['ho_so'] or r['da_ocr'] or r['don'])]
            if chua:
                st.caption('Chưa có hồ sơ quét: ' + ', '.join(chua))
    else:
        st.caption('Địa bàn chưa có thôn / TDP và chưa có hồ sơ quét — luồng OCR chưa bắt đầu.')

    with st.expander('Các phiên của địa bàn'):
        st.dataframe([{'Phiên': p['ma'], 'Thôn / TDP': p['don_vi'], 'Loại': {'ocr': 'OCR hồ sơ', 'ddk': 'OCR đơn ĐKĐĐ', 'phan_loai': 'Bước 1'}[p['loai']],
                       'Hồ sơ / thửa': p['ho_so'] if p['loai'] != 'phan_loai' else (p['phan_loai']['so_thua'] or 0),
                       'Lần chạy': len(p['lan_chay']) if p['loai'] != 'phan_loai' else 1,
                       'Xong lúc': _gio(p['ocr_luc'] if p['loai'] != 'phan_loai' else p['phan_loai']['luc']) + (' (đang chạy)' if p['dang_chay'] else ''),
                       'Rà soát': f'{p["ra_soat"][TD.DA_KIEM] + p["ra_soat"][TD.LOAI_BO]}/{p["ra_soat"]["dong"]} đã kiểm' if p['ra_soat'] else '',
                       'Báo cáo': f'{len(p["bao_cao"])} lần, gần nhất {_gio(p["bao_cao"][-1]["luc"])}' if p['bao_cao'] else ''} for p in kq['phien']],
                     hide_index=True, width='stretch')
        if kq['bao_cao_gom']:
            st.caption('Báo cáo gom cả xã (`bao_cao_ocr/`): ' + '; '.join(f'{b["file"].name} ({_gio(b["luc"])})' for b in kq['bao_cao_gom']))

# ================================================================ tab Theo thời gian
with tab_tg:
    ky = st.segmented_control('Kỳ', options=list(TD.KY), format_func=lambda k: TD.KY[k], default='tuan', key='td_ky',
                              label_visibility='collapsed', help='Gom biểu đồ theo tuần (thứ Hai → Chủ nhật, số tuần ISO) hoặc theo tháng')
    ky = ky or 'tuan'
    co_bieu_do = False
    for loai, (nhan, don_vi) in TD.LOAI_SU_KIEN.items():
        if loai == 'phan_loai':                 # Thửa phân loại Bước 1 theo kỳ: người dùng bỏ 09/11/2026 (một cột, không nói gì thêm)
            continue
        g = TD.gom(kq['su_kien'], loai, ky)
        if not g:
            continue
        co_bieu_do = True
        st.markdown(f'**{nhan}** — cộng dồn {g["cong_don"][-1][1]} {don_vi}')
        c1, c2 = st.columns([3, 2])
        with c1:
            _cot_chong(g['bang'], 'Kỳ', 'Số', 'Thôn', None, f'{nhan} ({don_vi})', thu_tu=g['ky'])
        with c2:
            df = pd.DataFrame(g['cong_don'], columns=['Kỳ', 'Cộng dồn'])
            st.altair_chart(alt.Chart(df).mark_line(point=alt.OverlayMarkDef(color='#0d0d0d'), color='#0d0d0d').encode(
                alt.X('Kỳ:N', sort=g['ky'], title=None, axis=alt.Axis(labelAngle=0)), alt.Y('Cộng dồn:Q', title=f'Cộng dồn ({don_vi})'),
                tooltip=['Kỳ', 'Cộng dồn']).properties(height=260), width='stretch')
    if not co_bieu_do:
        st.info('Chưa có lần chạy Bước 4 hay báo cáo Bước 5 nào có mốc giờ để vẽ.')

    st.markdown('**Rà soát và sổ theo dõi theo mốc chụp hàng ngày**')
    st.caption('Rà soát và sổ theo dõi không có giờ, nên trang chụp mốc mỗi ngày khi mở (thư mục `tien_do/` của địa bàn) — đường bắt đầu '
               'từ ngày mốc đầu tiên.')
    moc = TD.doc_moc(TD.duong_dan(cfg.DIA_BAN))
    ch = TD.chuoi_moc(moc, ky)
    if not ch:
        st.caption('Chưa có mốc nào — mốc đầu tiên được chụp khi mở trang lúc địa bàn đã có dữ liệu.')
    elif len(moc) == 1:
        st.caption(f'Mới có một mốc ({moc[0][0]:%d/%m/%Y}): dòng đã kiểm {moc[0][1]["tong"].get("da_kiem", 0)}, đã thu GCN '
                   f'{moc[0][1]["tong"].get("da_thu_gcn") or 0}, hồ sơ đã OCR {moc[0][1]["tong"].get("da_ocr", 0)}. Từ ngày mai mở trang mới có '
                   'đường theo ngày và bảng tăng theo kỳ.')
    else:
        df = pd.DataFrame(ch['ngay']).melt('Ngày', var_name='Chỉ số', value_name='Số')
        chi_so = [nh for _, nh in TD.CHI_SO_MOC]
        st.altair_chart(alt.Chart(df).mark_line(point=True).encode(
            alt.X('Ngày:T', title=None, axis=alt.Axis(format='%d/%m')), alt.Y('Số:Q', title=None),
            color=alt.Color('Chỉ số:N', sort=chi_so, title=None, scale=alt.Scale(domain=chi_so, range=MAU_XAM[:len(chi_so)]),
                            legend=alt.Legend(orient='bottom')), tooltip=['Ngày', 'Chỉ số', 'Số']).properties(height=260), width='stretch')
        st.caption(f'Tăng trong {TD.KY[ky].lower()} (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)')
        st.dataframe(ch['ky'], hide_index=True, width='stretch')
