"""Trang Đổi tên theo mã GCN — THÍ ĐIỂM (10/11/2026, scripts/doi_ten_gcn.py): mỗi PDF nằm ngay trong một thư mục là một hồ sơ quét
gộp; máy đọc số phát hành GCN ở trang đầu (RapidOCR, tùy chọn LLM đọc lại riêng ảnh cắt dòng mã) rồi đổi tên file thành <Mã>-GCN.pdf,
ghi nhat_ky_doi_ten.xlsx trong thư mục. Không theo địa bàn, không tách file, không sửa nội dung; chưa nối vào Bước 0 / Bước 4.
- Ô Thư mục chứa PDF (key dt_thu_muc, nhớ lần trước) + nút Chọn thư mục (key dt_chon: hộp chọn thư mục của Windows, paths.chon_thu_muc)
  → Đọc mã N file (thanh tiến độ, đọc tới đâu nhớ tới đó). RapidOCR là máy đọc chính; công tắc Đối chiếu bằng model OCR tắt sẵn.
- Bảng (key dt_bang_<lần>): ô tick Đổi, tên hiện tại, ảnh cắt dòng mã, Mã GCN sửa được, tình trạng, ghi chú — dòng cần xem xếp trên.
  Mặc định chỉ dòng Chắc được tick; sửa mã = đồng ý đổi theo mã vừa sửa.
- Đổi tên K file → kết quả + Nhật ký đổi tên."""

from pathlib import Path

import pandas as pd
import streamlit as st

from core import commands, paths, thong_bao
from ocr import toa_do
import doi_ten_gcn as DT                 # scripts/ trong sys.path qua core.paths

LOI = (OSError, ValueError)
THU_TU = {'ma_sai': 0, 'trung': 0, 'khong_ma': 1, 'can_kiem': 1, 'sua_tay': 2, 'chac': 3, 'chua_doc': 4, 'da_dung': 5}

st.html("""<style>
.st-key-dt_hanh_dong { padding: 14px 16px; background: #f9f9f9; border: 1px solid #ececec; border-radius: 14px; }
[data-testid="stMarkdownContainer"] p.dt-phu { font-size: 13px; color: #8f8f8f; margin: 0; }
</style>""")

st.markdown('#### Đổi tên hồ sơ theo mã GCN')
st.markdown('<p class="dt-phu">Thí điểm. Mỗi PDF trong thư mục là một hồ sơ quét: máy đọc số phát hành GCN ở trang đầu rồi đổi tên file '
            'thành <b>&lt;Mã&gt;-GCN.pdf</b> (ví dụ 061.pdf → CI116241-GCN.pdf). Không tách file, không sửa nội dung; mọi lần đổi '
            f'ghi vào {DT.TEN_NHAT_KY} trong chính thư mục đó.</p>', unsafe_allow_html=True)

def _chon_thu_muc():
    """Nút Chọn thư mục (on_click — chạy trước lượt vẽ nên gán được giá trị ô): hộp chọn thư mục của Windows mở trên máy này."""
    hien = (st.session_state.get('dt_thu_muc') or '').strip().strip('"').strip()
    p = paths.chon_thu_muc('Chọn thư mục chứa PDF hồ sơ quét', hien if hien and Path(hien).is_dir() else DT.thu_muc_gan_nhat())
    if p is None:
        st.session_state['dt_kq'] = [('warning', 'Máy này không mở được hộp chọn thư mục — dán đường dẫn thư mục vào ô Thư mục chứa PDF.')]
    elif p:
        st.session_state['dt_thu_muc'] = p


if 'dt_thu_muc' not in st.session_state:
    st.session_state['dt_thu_muc'] = DT.thu_muc_gan_nhat()
hang_tm = st.container(horizontal=True, vertical_alignment='bottom')
go = hang_tm.text_input('Thư mục chứa PDF', key='dt_thu_muc', placeholder='Bấm Chọn thư mục, hoặc dán đường dẫn thư mục vào đây', width='stretch')
go = go.strip().strip('"').strip()
hang_tm.button('Chọn thư mục', key='dt_chon', icon=':material/folder_open:', type='secondary' if go else 'primary', on_click=_chon_thu_muc,
               help='Mở hộp chọn thư mục của Windows trên máy này. Không thấy hộp thoại thì nó đang nằm sau cửa sổ trình duyệt — xem thanh tác vụ.')
for kieu, cau in st.session_state.pop('dt_kq', None) or []:                 # kết quả lần bấm vừa rồi
    getattr(st, kieu)(cau)
if not go:
    st.stop()
tm = Path(go)
if not tm.is_dir():
    st.warning('Không thấy thư mục này trên máy — kiểm tra lại đường dẫn.')
    st.stop()
if go != DT.thu_muc_gan_nhat():
    DT.thu_muc_gan_nhat(go)

try:
    tep = DT.ds_pdf(tm)
except OSError as e:
    st.error(f'Không đọc được thư mục: {thong_bao.cau_loi(e)}')
    st.stop()
if not tep:
    st.info('Thư mục chưa có file PDF nào nằm ngay bên trong (trang không đọc thư mục con).')
    st.stop()

kho = DT.doc_kho_nho(tm)
goc = DT.ke_hoach(tm, kho)                                                   # kế hoạch trước khi người dùng sửa — nền của bảng
dem = {k: sum(1 for d in goc if d['tinh_trang'] == k) for k in DT.TEN_TINH_TRANG}
co_llm, ly_do_llm = commands.ket_noi_ocr()

# ==================================================================================================================
# 1. Đọc mã
# ==================================================================================================================
hang = st.container(horizontal=True, vertical_alignment='center')
hang.markdown(f'**{len(tep)}** file PDF · đã đọc **{len(tep) - dem["chua_doc"]}**', width='stretch')
llm = hang.toggle('Đối chiếu bằng model OCR', value=False, disabled=not co_llm, key='dt_llm',     # tắt sẵn: RapidOCR là máy đọc chính
                  help='Tắt: chỉ máy này đọc mã (RapidOCR, không gửi gì ra ngoài). Bật để so sánh: gửi RIÊNG ảnh cắt dòng mã (chỉ có số '
                       'sê-ri, không có tên hay số CCCD) cho model OCR đọc lại — trùng nhau thì Chắc, khác nhau thì Cần kiểm và Ghi chú ghi mã '
                       'model đọc; mã đề xuất vẫn là mã máy đọc. ' + ('' if co_llm else f'Máy này chưa gọi được model OCR ({ly_do_llm}).'))
llm = llm and co_llm
if hang.button('Mở thư mục', key='dt_mo'):
    paths.mo_thu_muc(tm)
chua_hoi = sum(1 for d in goc if d['tinh_trang'] != 'chua_doc' and (kho.get(d['ten']) or {}).get('khung')
               and (kho.get(d['ten']) or {}).get('llm') is None) if llm else 0
can_doc = dem['chua_doc'] + chua_hoi
if can_doc:
    if not toa_do.co_rapidocr() and dem['chua_doc']:
        st.error('Máy này chưa cài bộ đọc chữ RapidOCR nên không đọc được mã — báo quản trị cài rồi mở lại trang.')
    elif st.button(f'Đọc mã {can_doc} file' if dem['chua_doc'] else f'Đối chiếu {chua_hoi} file bằng model OCR', type='primary', key='dt_doc',
                   help='Khoảng 5 giây mỗi file; đọc tới đâu nhớ tới đó — rời trang giữa chừng thì lần sau đọc tiếp phần còn lại.'):
        thanh = st.progress(0.0, text='Đang chuẩn bị…')
        try:
            _, hong = DT.doc_thu_muc(tm, llm=llm, tien_do=lambda i, n, ten: thanh.progress(i / n, text=f'Đang đọc {ten} ({i + 1}/{n})'))
        except LOI as e:
            st.error(f'Đọc mã dừng giữa chừng: {thong_bao.cau_loi(e)}')
            st.stop()
        if hong:
            st.session_state['dt_kq'] = [('warning', f'Model OCR không trả lời nên {hong} file chưa được đối chiếu — các file đó chỉ có '
                                                     'kết quả máy đọc; khi model OCR gọi lại được thì bấm nút đối chiếu để hỏi tiếp.')]
        st.rerun()

if dem['chua_doc'] == len(tep):
    st.stop()

# ==================================================================================================================
# 2. Bảng: xem ảnh mã, sửa mã, tick dòng cần đổi
# ==================================================================================================================
goc.sort(key=lambda d: THU_TU[d['tinh_trang']])                              # sort ổn định: trong nhóm giữ thứ tự tên
bang = pd.DataFrame({'Đổi': [d['doi'] for d in goc], 'Tên hiện tại': [d['ten'] for d in goc],
                     'Ảnh mã': [f'data:image/jpeg;base64,{d["anh"]}' if d['anh'] else None for d in goc],
                     'Mã GCN': [d['ma_may'] for d in goc], 'Tình trạng': [DT.TEN_TINH_TRANG[d['tinh_trang']] for d in goc],
                     'Ghi chú': [d['ghi_chu'] for d in goc]})
lan = st.session_state.setdefault('dt_lan', 0)
sua_bang = st.data_editor(
    bang, key=f'dt_bang_{lan}', hide_index=True, width='stretch', height=min(620, 60 + 56 * len(bang)), row_height=56, num_rows='fixed',
    disabled=['Tên hiện tại', 'Ảnh mã', 'Tình trạng', 'Ghi chú'],
    column_config={'Đổi': st.column_config.CheckboxColumn(width='small', help='Tick dòng sẽ được đổi tên. Dòng Cần kiểm: so ảnh với mã rồi mới tick.'),
                   'Ảnh mã': st.column_config.ImageColumn(width='large', help='Ảnh cắt dòng mã trên trang GCN — bấm đúp để phóng to. Không ra mã thì là ảnh cả trang.'),
                   'Mã GCN': st.column_config.TextColumn(help='Sửa được: gõ mã đúng (ví dụ CI 116241). Sửa mã là đồng ý đổi tên theo mã vừa sửa.'),
                   'Ghi chú': st.column_config.TextColumn(width='large')})
sua = {r['Tên hiện tại']: {'ma': r['Mã GCN'] or '', 'doi': bool(r['Đổi'])} for r in sua_bang.to_dict('records')}
ke_hoach = DT.ke_hoach(tm, kho, sua)
se_doi = [d for d in ke_hoach if d['doi']]
dem2 = {k: sum(1 for d in ke_hoach if d['tinh_trang'] == k) for k in DT.TEN_TINH_TRANG}
chua_tick = sum(1 for d in ke_hoach if d['tinh_trang'] == 'can_kiem' and not d['doi'])

# ==================================================================================================================
# 3. Đổi tên
# ==================================================================================================================
with st.container(key='dt_hanh_dong'):
    phan = [f'Sẽ đổi tên **{len(se_doi)}** file']
    if chua_tick:
        phan.append(f'{chua_tick} dòng Cần kiểm chưa tick')
    for k, cau in (('khong_ma', 'chưa có mã'), ('ma_sai', 'mã gõ sai dạng'), ('trung', 'trùng tên mới'), ('da_dung', 'đã đúng tên'),
                   ('chua_doc', 'chưa đọc')):
        if dem2[k]:
            phan.append(f'{dem2[k]} {cau}')
    st.markdown(' · '.join(phan))
    for d in ke_hoach:
        if d['tinh_trang'] in ('ma_sai', 'trung'):
            st.caption(f'{d["ten"]}: {d["ghi_chu"]}')
    if se_doi:
        with st.expander(f'Xem trước {len(se_doi)} tên mới'):
            st.dataframe(pd.DataFrame({'Tên hiện tại': [d['ten'] for d in se_doi], 'Tên mới': [d['ten_moi'] for d in se_doi],
                                       'Nguồn mã': [d['nguon'] for d in se_doi]}), hide_index=True, width='stretch')
    if st.button(f'Đổi tên {len(se_doi)} file', type='primary', key='dt_doi', disabled=not se_doi):
        try:
            kq = DT.doi_ten(tm, ke_hoach)
        except PermissionError:
            st.error(f'{DT.TEN_NHAT_KY} đang mở trong Excel — đóng file đó rồi bấm lại. Chưa file nào bị đổi tên.')
            st.stop()
        except LOI as e:
            st.error(f'Chưa đổi tên file nào: {thong_bao.cau_loi(e)}')
            st.stop()
        xong, loi = [k for k in kq if not k[2]], [k for k in kq if k[2]]
        st.session_state['dt_kq'] = ([('success', f'Đã đổi tên {len(xong)} file — xem Nhật ký đổi tên bên dưới.')] if xong else []) + \
            [('error', f'Không đổi được {cu} → {moi}: {ly_do}.') for cu, moi, ly_do in loi]
        st.session_state['dt_lan'] = lan + 1                                 # bảng mới: bỏ các ô đã sửa của lần trước
        st.rerun()

# ==================================================================================================================
# 4. Nhật ký
# ==================================================================================================================
try:
    nhat_ky = DT.doc_nhat_ky(tm)
except LOI as e:
    st.warning(thong_bao.cau_loi(e))
    nhat_ky = []
if nhat_ky:
    with st.expander(f'Nhật ký đổi tên ({len(nhat_ky)} dòng, mới nhất trước)'):
        st.dataframe(pd.DataFrame(nhat_ky), hide_index=True, width='stretch')
        st.caption(f'File nhật ký: {tm / DT.TEN_NHAT_KY}')
