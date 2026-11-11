"""Trang Đổi tên theo mã GCN — THÍ ĐIỂM (10/11/2026, scripts/doi_ten_gcn.py): mỗi PDF nằm ngay trong một thư mục là một hồ sơ quét
gộp; máy đọc số phát hành GCN ở trang đầu (RapidOCR, tùy chọn LLM đọc lại riêng ảnh cắt dòng mã) rồi đổi tên file thành <Mã>.pdf (bật
Nối -GCN vào tên thì <Mã>-GCN.pdf); mỗi lần bấm Đổi tên ghi một file nhật ký riêng nhat_ky_doi_ten_<ngày>_<giờ>.xlsx trong thư mục. Không
theo địa bàn, không tách file, không sửa nội dung; chưa nối vào Bước 0 / Bước 4.
- Ô Thư mục chứa PDF (key dt_thu_muc, nhớ lần trước) + nút Chọn thư mục (key dt_chon: hộp chọn thư mục của Windows, paths.chon_thu_muc)
  → dòng cấu hình máy + thanh trượt Số luồng đọc song song (dt_song_song: gợi ý và tối đa theo CPU / RAM, doi_ten_gcn.goi_y_song_song)
  → Đọc mã N file (thanh tiến độ + bảng chạy trực tiếp, đọc tới đâu nhớ tới đó). RapidOCR là máy đọc chính; công tắc Đối chiếu bằng model
  OCR (dt_llm) và Nối -GCN vào tên (dt_gcn) đều tắt sẵn.
- Bảng (key dt_bang_<lần>_<kiểu tên>): ô tick Đổi, tên hiện tại, ảnh cắt dòng mã, Mã GCN sửa được, tình trạng, ghi chú — dòng cần xem
  xếp trên. Mặc định chỉ dòng Chắc được tick; sửa mã = đồng ý đổi theo mã vừa sửa.
- Đổi tên K file → kết quả; Nhật ký đọc mã (đọc được bao nhiêu, mất bao lâu, từng file ra gì) + Nhật ký đổi tên. Bản đóng gói
  (config.BAN_PHAT_HANH) không hiện cột Nguồn mã / Máy đọc (người dùng chốt 10/11/2026) — file nhật ký xlsx vẫn đủ cột."""

import time
from pathlib import Path

import pandas as pd
import streamlit as st

from core import commands, paths, thong_bao
from ocr import toa_do
import doi_ten_gcn as DT                 # scripts/ trong sys.path qua core.paths

LOI = (OSError, ValueError)
THU_TU = {'ma_sai': 0, 'trung': 0, 'khong_ma': 1, 'can_kiem': 1, 'sua_tay': 2, 'trung_chuyen': 2, 'chac': 3, 'chua_doc': 4, 'da_dung': 5}
COT_AN_KHI_DONG_GOI = ['Nguồn mã', 'Máy đọc'] if paths.config.BAN_PHAT_HANH else []
SO_DONG_TRUC_TIEP = 15                  # bảng chạy trực tiếp lúc đang đọc: chỉ các file vừa xong

st.html("""<style>
.st-key-dt_hanh_dong { padding: 14px 16px; background: #f9f9f9; border: 1px solid #ececec; border-radius: 14px; }
[data-testid="stMarkdownContainer"] p.dt-phu { font-size: 13px; color: #8f8f8f; margin: 0; }
</style>""")

st.markdown('#### Đổi tên hồ sơ theo mã GCN')
st.markdown('<p class="dt-phu">Thí điểm. Mỗi PDF trong thư mục là một hồ sơ quét: máy đọc số phát hành GCN ở trang đầu rồi đổi tên file '
            'thành <b>&lt;Mã&gt;.pdf</b> (ví dụ 061.pdf → CI116241.pdf; bật Nối -GCN vào tên thì CI116241-GCN.pdf). Không tách file, '
            'không sửa nội dung; mỗi lần bấm Đổi tên ghi một file nhật ký riêng trong chính thư mục đó.</p>', unsafe_allow_html=True)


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

gcn = bool(st.session_state.get('dt_gcn', False))                            # công tắc vẽ ở hàng dưới; nền của bảng theo kiểu tên này
kho = DT.doc_kho_nho(tm)
goc = DT.ke_hoach(tm, kho, gcn=gcn)                                          # kế hoạch trước khi người dùng sửa — nền của bảng
dem = {k: sum(1 for d in goc if d['tinh_trang'] == k) for k in DT.TEN_TINH_TRANG}
co_llm, ly_do_llm = commands.ket_noi_ocr()

# ==================================================================================================================
# 1. Đọc mã
# ==================================================================================================================
hang = st.container(horizontal=True, vertical_alignment='center')
hang.markdown(f'**{len(tep)}** file PDF · đã đọc **{len(tep) - dem["chua_doc"]}**', width='stretch')
hang.toggle('Nối -GCN vào tên', value=False, key='dt_gcn',                   # tắt sẵn: tên mới là <Mã>.pdf (người dùng chốt 10/11/2026)
            help='Tắt: tên mới là <Mã>.pdf, ví dụ CI116241.pdf. Bật: thêm đuôi -GCN, ví dụ CI116241-GCN.pdf. Đổi công tắc thì bảng dưới '
                 'tính lại theo kiểu tên mới (các ô vừa sửa trong bảng bị bỏ).')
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
# Cấu hình máy + số luồng đọc song song: LUÔN hiện (người dùng 10/11/2026: thư mục đã đọc hết thì không thấy khối này, tưởng chưa làm)
song_song = 1
may = DT.cau_hinh_may()                                                      # đọc từ chính máy đang chạy, mỗi lượt trang
toc_do = DT.doc_toc_do()                                                     # tốc độ đã đo thật trên máy này (cộng dồn các lượt đọc)
goi_y, toi_da = DT.goi_y_song_song(may, dem['chua_doc'] or len(tep), toc_do)
so = lambda x: f'{x:.1f}'.replace('.', ',').removesuffix(',0')
nhan = f'{may["nhan"]} nhân / ' if may.get('nhan') else ''
ram = f' · RAM {so(may["ram_gb"])} GB (đang trống {so(may["ram_trong_gb"])} GB)' if may['ram_gb'] and may['ram_trong_gb'] is not None else ''
if toc_do:
    da_do = ' · '.join(f'{k} luồng {so(v["giay"] / v["file"])} giây/file ({v["file"]} file)' for k, v in sorted(toc_do.items()))
    cau_do = f' Đã đo trên máy này: {da_do}.' + (' Gợi ý lấy mức nhanh nhất đã đo.' if len(toc_do) > 1 else
                                              ' Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác.')
else:
    cau_do = (f' Máy này chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ {DT.SO_FILE_DO_TOC_DO} file '
              'trở lên trang sẽ ghi tốc độ thật của máy.')
gpu = toa_do.loai_gpu()                                                       # 11/11/2026: gói phát hành có bộ đọc DirectML
gpu = f' · đọc mã bằng **card màn hình (GPU, {gpu})**, CPU nhẹ' if gpu else ''
st.caption(f'Máy này: {may["cpu"] or "CPU"} · {nhan}{may["luong"]} luồng CPU{ram}{gpu}. Gợi ý đọc **{goi_y}** luồng song song, tối đa **{toi_da}** '
           f'(mỗi luồng đọc chiếm khoảng một nhân CPU và {so(DT.RAM_MOI_TIEN_TRINH_GB)} GB RAM — máy cần làm việc khác thì giảm '
           f'xuống, đọc chậm hơn).{cau_do}')
if toi_da > 1:                                                               # slider cần min < max
    if st.session_state.get('dt_song_song', 1) > toi_da:                     # mức tối đa tụt xuống dưới giá trị đang chọn (RAM trống giảm, còn ít file)
        st.session_state['dt_song_song'] = toi_da
    song_song = st.slider('Số luồng đọc song song', 1, toi_da, goi_y, key='dt_song_song',
                          help='Số file được đọc cùng lúc. Mỗi luồng đọc là một tiến trình riêng chiếm khoảng một nhân CPU, nên đây cũng là '
                               'số nhân CPU trang dùng: 1 luồng thì máy gần như rảnh nhưng đọc chậm; tăng quá số nhân thật thường không nhanh '
                               'thêm mà chỉ tốn RAM. Số này dùng cho lần bấm Đọc mã kế tiếp.')
if can_doc and not toa_do.co_rapidocr() and dem['chua_doc']:
    st.error('Máy này chưa cài bộ đọc chữ RapidOCR nên không đọc được mã — báo quản trị cài rồi mở lại trang.')
elif not can_doc:                                                            # đã đọc hết: cho đọc lại để thử số luồng khác / đo lại thời gian
    with st.popover('Đọc lại từ đầu', help='Thư mục này đã đọc hết. Đọc lại cả thư mục — để thử số luồng đọc song song khác hay đo lại thời gian.'):
        st.caption(f'Bỏ kết quả máy đọc đã nhớ của {len(tep)} file trong thư mục này rồi cho đọc lại. Không đổi tên file nào; mã bạn đã '
                   'duyệt khi đổi tên vẫn được giữ.')
        if st.button(f'Xác nhận đọc lại {len(tep)} file', type='primary', key='dt_doc_lai'):
            DT.doc_lai_tu_dau(tm)
            st.rerun()
else:
    if st.button(f'Đọc mã {can_doc} file' if dem['chua_doc'] else f'Đối chiếu {chua_hoi} file bằng model OCR', type='primary', key='dt_doc',
                 help='Khoảng 5 giây mỗi file; đọc tới đâu nhớ tới đó — rời trang giữa chừng thì lần sau đọc tiếp phần còn lại.'):
        thanh = st.progress(0.0, text='Đang đọc… (bắt đầu các luồng đọc mất vài giây)' if song_song > 1 else 'Đang đọc file đầu tiên…')
        khung_truc_tiep = st.empty()
        vua_xong, bat_dau, thong_ke = [], time.monotonic(), {}

        def _sau(i, n, ten, muc):
            con = f' · còn khoảng {DT.thoi_gian((time.monotonic() - bat_dau) / (i + 1) * (n - i - 1))}' if i + 1 != n else ''
            thanh.progress((i + 1) / n, text=f'Đã đọc {i + 1}/{n} file (vừa xong {ten}){con}')
            vua_xong.insert(0, DT.dong_doc(ten, muc))                        # mới nhất trên cùng
            khung_truc_tiep.dataframe(pd.DataFrame(vua_xong[:SO_DONG_TRUC_TIEP]).drop(columns=['Đọc lúc']), hide_index=True, width='stretch')

        try:
            _, hong = DT.doc_thu_muc(tm, llm=llm, sau=_sau, song_song=song_song, thong_ke=thong_ke)
        except LOI as e:
            st.error(f'Đọc mã dừng giữa chừng: {thong_bao.cau_loi(e)}')
            st.stop()
        bao = []
        if hong:
            bao.append(('warning', f'Model OCR không trả lời nên {hong} file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi '
                                   'model OCR gọi lại được thì bấm nút đối chiếu để hỏi tiếp.'))
        if thong_ke.get('song_song_hong'):
            bao.append(('warning', 'Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.'))
        st.session_state['dt_kq'] = bao
        st.session_state['dt_vua_doc'] = True                                # lượt sau mở sẵn bảng kết quả đọc từng file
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
    bang, key=f'dt_bang_{lan}_{int(gcn)}', hide_index=True, width='stretch', height=min(620, 60 + 56 * len(bang)), row_height=56,
    num_rows='fixed', disabled=['Tên hiện tại', 'Ảnh mã', 'Tình trạng', 'Ghi chú'],
    column_config={'Đổi': st.column_config.CheckboxColumn(width='small', help='Tick dòng sẽ được đổi tên. Dòng Cần kiểm: so ảnh với mã rồi mới tick.'),
                   'Ảnh mã': st.column_config.ImageColumn(width='large', help='Ảnh cắt dòng mã trên trang GCN — bấm đúp để phóng to. Không ra mã thì là ảnh cả trang.'),
                   'Mã GCN': st.column_config.TextColumn(help='Sửa được: gõ mã đúng (ví dụ CI 116241). Sửa mã là đồng ý đổi tên theo mã vừa sửa.'),
                   'Ghi chú': st.column_config.TextColumn(width='large')})
sua = {r['Tên hiện tại']: {'ma': r['Mã GCN'] or '', 'doi': bool(r['Đổi'])} for r in sua_bang.to_dict('records')}
ke_hoach = DT.ke_hoach(tm, kho, sua, gcn)
se_doi = [d for d in ke_hoach if d['doi']]
dem2 = {k: sum(1 for d in ke_hoach if d['tinh_trang'] == k) for k in DT.TEN_TINH_TRANG}
chua_tick = sum(1 for d in ke_hoach if d['tinh_trang'] == 'can_kiem' and not d['doi'])

# ==================================================================================================================
# 3. Đổi tên
# ==================================================================================================================
with st.container(key='dt_hanh_dong'):
    so_chuyen = sum(1 for d in se_doi if d['tinh_trang'] == 'trung_chuyen')
    phan = [f'Sẽ đổi tên **{len(se_doi) - so_chuyen}** file']
    if so_chuyen:
        phan.append(f'chuyển **{so_chuyen}** file trùng mã vào thư mục {DT.THU_MUC_TRUNG}')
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
            xem = pd.DataFrame({'Tên hiện tại': [d['ten'] for d in se_doi], 'Tên mới': [d['ten_moi'] for d in se_doi],
                                'Nguồn mã': [d['nguon'] for d in se_doi]})
            st.dataframe(xem.drop(columns=COT_AN_KHI_DONG_GOI, errors='ignore'), hide_index=True, width='stretch')
    if st.button(f'Đổi tên {len(se_doi)} file', type='primary', key='dt_doi', disabled=not se_doi):
        canh_bao = ''
        try:
            kq, ten_nk = DT.doi_ten(tm, ke_hoach)
        except DT.DaDoiChuaGhiDu as e:           # file đã đổi thật, chỉ phần ghi sau đó lỗi: báo đúng kết quả
            kq, ten_nk, canh_bao = e.kq, e.ten_nk, str(e)
        except LOI as e:
            st.error(f'Chưa đổi tên file nào — không ghi được vào thư mục này: {thong_bao.cau_loi(e)}')
            st.stop()
        xong, loi = [k for k in kq if not k[2]], [k for k in kq if k[2]]
        chuyen = sum(1 for k in xong if k[1].startswith(DT.THU_MUC_TRUNG + '/'))
        cau = f'Đã đổi tên {len(xong) - chuyen} file' + (f', chuyển {chuyen} file trùng mã vào thư mục {DT.THU_MUC_TRUNG}' if chuyen else '')
        st.session_state['dt_kq'] = ([('success', cau + (f' — nhật ký của lần này: {ten_nk}.' if ten_nk else '.'))]
                                     if xong else []) + ([('warning', canh_bao + '.')] if canh_bao else []) + \
            [('error', f'Không đổi được {cu} → {moi}: {ly_do}.') for cu, moi, ly_do in loi]
        st.session_state['dt_lan'] = lan + 1                                 # bảng mới: bỏ các ô đã sửa của lần trước
        st.rerun()

# ==================================================================================================================
# 4. Nhật ký đọc mã: đọc được bao nhiêu, mất bao lâu, từng file ra gì
# ==================================================================================================================
tt, dong_doc = DT.nhat_ky_doc(tm, kho)
phan = [f'đã đọc **{tt["da_doc"]}/{tt["tep"]}** file', f'ra mã **{tt["ra_ma"]}** (Chắc {tt["chac"]}, Cần kiểm {tt["can_kiem"]})',
        f'không ra mã **{tt["khong_ma"]}**']
if tt['co_giay']:
    tb = f'{tt["giay"] / tt["co_giay"]:.1f}'.replace('.', ',')
    phan.append(f'tổng **{DT.thoi_gian(tt["giay"])}**, trung bình {tb} giây/file'
                + (f' ({tt["da_doc"] - tt["co_giay"]} file đọc trước đó chưa đo thời gian)' if tt['co_giay'] != tt['da_doc'] else ''))
else:
    phan.append('thời gian: các file này đọc trước khi có số đo')
st.markdown('**Nhật ký đọc mã** — ' + ' · '.join(phan))
with st.expander(f'Kết quả đọc từng file ({len(dong_doc)})', expanded=bool(st.session_state.pop('dt_vua_doc', False))):
    st.dataframe(pd.DataFrame(dong_doc), hide_index=True, width='stretch')

# ==================================================================================================================
# 5. Nhật ký đổi tên
# ==================================================================================================================
try:
    nhat_ky = DT.doc_nhat_ky(tm)
except OSError as e:
    st.warning(thong_bao.cau_loi(e))
    nhat_ky = []
if nhat_ky:
    so_lan = len({d['File nhật ký'] for d in nhat_ky})
    with st.expander(f'Nhật ký đổi tên ({len(nhat_ky)} dòng, {so_lan} lần đổi, mới nhất trước)'):
        st.dataframe(pd.DataFrame(nhat_ky).drop(columns=COT_AN_KHI_DONG_GOI, errors='ignore'), hide_index=True, width='stretch')
        st.caption(f'Mỗi lần bấm Đổi tên ghi một file {DT.TIEN_TO_NHAT_KY}_<ngày>_<giờ>.xlsx trong thư mục {tm} (cột File nhật ký).')
