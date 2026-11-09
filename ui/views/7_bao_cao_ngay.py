"""Trang Báo cáo ngày: file BÁO CÁO HẰNG NGÀY của địa bàn tự tạo theo mẫu trong code (scripts/bao_cao_ngay.py tao_mau — mỗi thôn /
TDP của thon.json một sheet, không còn tải mẫu lên, 09/11/2026); bảng tổng hợp và dòng theo ngày của từng thôn đọc từ file; nút
Cập nhật hôm nay chạy script qua JobRunner; bảng số liệu tính thử; tải file về. Chỉ chế độ máy (như trang Tiến độ). Máy quản trị đặt
lịch 2 giờ/lần bằng dòng lệnh (--cai-lich)."""

from datetime import datetime

import pandas as pd
import streamlit as st

from core import paths, thong_bao, tien_trinh
from core.runner import get_runner

cfg = paths.config
BC = paths.load_script('bao_cao_ngay.py')
NHAN = 'Báo cáo ngày'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
LOI = (ValueError, OSError)
COT = {'don': 'Đơn ĐKĐĐ', 'thu_thap': 'Đã thu thập', 'can_quy_chu': 'Cần quy chủ', 'da_quy_chu': 'Đã quy chủ'}

st.caption('File **BÁO CÁO HẰNG NGÀY** của địa bàn tự tạo theo mẫu (sheet BÁO CÁO TỔNG + mỗi thôn / TDP một sheet, mỗi ngày một dòng). '
           'Mỗi lần **▶ Cập nhật hôm nay** ghi số phát sinh trong ngày của từng thôn, tính như trang Tiến độ (thửa thuộc thôn theo tờ bản '
           'đồ): *đơn ĐKĐĐ* và *đã thu thập* theo sổ theo dõi, *cần quy chủ* / *đã quy chủ* theo Bước 1 và quy chủ trên bản đồ. '
           'Ô *Tổng số hồ sơ* (C4) và cột *Không sử dụng* sửa tay trong file.')

if paths.tren_kho():
    st.info('Trang Báo cáo ngày hiện chỉ đọc dữ liệu trên máy (chế độ máy) — như trang Tiến độ. Chế độ kho Drive chưa hỗ trợ: dùng trên '
            'máy quản trị hoặc máy đã kéo dữ liệu về.')
    st.stop()

runner = get_runner()
status = runner.status()
dang_chay = status['running'] and status['label'] == NHAN
ng = BC.NguonMay(cfg.DIA_BAN)
try:
    thon = ng.danh_sach_thon()
except LOI as e:
    st.error(f'Không đọc được file báo cáo: {thong_bao.cau_loi(e)}')
    st.stop()
if not thon:
    st.warning('Chưa có thôn / TDP nào trong thon.json của địa bàn — khai danh sách thôn (và tờ bản đồ của từng thôn) ở thanh bên '
               '(✎ Danh sách) rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu.')
    st.stop()
if not ng.co_bao_cao():
    try:
        with st.spinner('Đang tạo file báo cáo theo mẫu…'):
            ng.tao_bao_cao(thon)
    except LOI as e:
        st.error(f'Không tạo được file báo cáo: {thong_bao.cau_loi(e)}')
        st.stop()
    st.success(f'Đã tạo file báo cáo theo mẫu BÁO CÁO HẰNG NGÀY: {len(thon)} thôn / TDP ({", ".join(thon)}). Bấm **▶ Cập nhật hôm nay** '
               'để ghi dòng đầu tiên.')

# ---- file hiện có: mô tả, tải về
mtime = ng.tep.stat().st_mtime
c1, c2 = st.columns([4, 1], vertical_alignment='center')
c1.caption(f'File báo cáo: `{paths.rel(ng.tep)}` — sửa {datetime.fromtimestamp(mtime):%d/%m/%Y %H:%M}')
c2.download_button('⬇ Tải file báo cáo', ng.doc_bao_cao, file_name=cfg.BAO_CAO_NGAY_FILE, mime=MIME_XLSX, key='bcn_tai', width='stretch')

# ---- cập nhật: nút chạy / đang chạy / vừa xong
if dang_chay:
    @st.fragment(run_every='3s')
    def _theo_doi():
        s = runner.status()
        if not s['running']:
            st.rerun()
        st.info(f'Đang cập nhật báo cáo… ({s["elapsed"]})')
        st.code(runner.tail(30) or '(chưa có log)')
        with st.popover('⏹ Dừng'):                  # nhãn và hộp xác nhận chung với trang Chạy bước (T6-102)
            st.warning('Dừng giữa chừng: file báo cáo có thể chưa ghi số liệu hôm nay — bấm ▶ Cập nhật hôm nay lại sau.')
            if st.button('Xác nhận dừng', type='primary', key='bcn_dung'):
                runner.stop()
                st.rerun()
    _theo_doi()
else:
    c1, c2 = st.columns([1, 3], vertical_alignment='center')
    if c1.button('▶ Cập nhật hôm nay', type='primary', disabled=status['running'], key='bcn_chay', width='stretch'):
        try:
            runner.start(NHAN, 'bao_cao_ngay.py', ['--dia-ban', cfg.DIA_BAN], extra_env={'GTDD_DIA_BAN': cfg.DIA_BAN})
            st.rerun()
        except RuntimeError as e:
            st.error(thong_bao.cau_loi(e))
    if status['running']:
        c2.caption('Đang có việc khác chạy — chờ xong rồi cập nhật.')
    else:
        c2.caption('Máy quản trị có thể đặt lịch tự cập nhật 2 giờ/lần (xem Hướng dẫn).')
    if status['label'] == NHAN and not status['running']:
        (st.success if status['returncode'] == 0 else st.warning)(
            f'Cập nhật {"xong" if status["returncode"] == 0 else "dừng / có lỗi"} sau {status["elapsed"]}.')
        with st.expander('Log lần cập nhật', expanded=status['returncode'] != 0):
            st.code(runner.tail(60) or '(không có log)')


# ---- nội dung file: bảng tổng hợp + theo ngày của từng thôn
@st.cache_data(show_spinner='Đang đọc file báo cáo…', max_entries=4)
def _doc(tep, mtime):
    return BC.doc_tong_hop(tep.read_bytes())


def _ty_le(a, b):
    return f'{round(100 * a / b)} %' if b else '—'


try:
    th = _doc(ng.tep, mtime)
except LOI as e:
    st.error(f'Không đọc được file báo cáo ({thong_bao.cau_loi(e)}) — file hỏng hoặc đang được ghi: xóa file để tạo lại theo mẫu, '
             'hoặc tải lại trang (F5).')
    th = None
if th:
    tong = {k: sum(r[k] for r in th['thon']) for k in list(COT) + ['khong_su_dung']}
    tong['tong'] = sum(r['tong'] or 0 for r in th['thon'])
    tong['con'] = max(0, tong['can_quy_chu'] - tong['da_quy_chu'])
    muc_tieu = th['muc_tieu'] or tong['tong']
    st.markdown('#### Báo cáo tổng (lũy kế đến dòng ngày cuối)')
    m = st.columns(6)
    m[0].metric('Mục tiêu (tổng số thửa)', f'{muc_tieu:,}'.replace(',', '.') if muc_tieu else '—')
    m[1].metric('Đã thu thập', f'{tong["thu_thap"]:,}'.replace(',', '.'), _ty_le(tong['thu_thap'], muc_tieu) + ' mục tiêu')
    m[2].metric('Đơn ĐKĐĐ', f'{tong["don"]:,}'.replace(',', '.'))
    m[3].metric('Cần quy chủ', f'{tong["can_quy_chu"]:,}'.replace(',', '.'))
    m[4].metric('Đã quy chủ', f'{tong["da_quy_chu"]:,}'.replace(',', '.'), _ty_le(tong['da_quy_chu'], tong['can_quy_chu']) + ' cần quy chủ')
    m[5].metric('Còn cần quy chủ', f'{tong["con"]:,}'.replace(',', '.'))
    bang = [{'STT': i, 'Thôn / TDP': r['thon'], 'Tổng hồ sơ': r['tong'], 'Đã thu thập': r['thu_thap'], 'Đơn ĐKĐĐ': r['don'],
             'Cần quy chủ': r['can_quy_chu'], 'Đã quy chủ': r['da_quy_chu'], 'Không sử dụng': r['khong_su_dung'],
             'Còn cần quy chủ': max(0, r['can_quy_chu'] - r['da_quy_chu']), 'Tỷ lệ thu thập': _ty_le(r['thu_thap'], r['tong'] or 0),
             'Tỷ lệ quy chủ': _ty_le(r['da_quy_chu'], r['can_quy_chu']),
             'Ngày cuối': f'{r["ngay"][-1][0]:%d/%m/%Y}' if r['ngay'] else ''} for i, r in enumerate(th['thon'], 1)]
    bang.append({'STT': None, 'Thôn / TDP': 'TỔNG CỘNG', 'Tổng hồ sơ': tong['tong'] or None, 'Đã thu thập': tong['thu_thap'],
                 'Đơn ĐKĐĐ': tong['don'], 'Cần quy chủ': tong['can_quy_chu'], 'Đã quy chủ': tong['da_quy_chu'],
                 'Không sử dụng': tong['khong_su_dung'], 'Còn cần quy chủ': tong['con'],
                 'Tỷ lệ thu thập': _ty_le(tong['thu_thap'], tong['tong']), 'Tỷ lệ quy chủ': _ty_le(tong['da_quy_chu'], tong['can_quy_chu']),
                 'Ngày cuối': ''})
    st.dataframe(pd.DataFrame(bang), hide_index=True, width='stretch')
    if not any(r['ngay'] for r in th['thon']):
        st.caption('File chưa có dòng ngày nào — bấm **▶ Cập nhật hôm nay**.')
    c1, c2 = st.columns([1, 3], vertical_alignment='center')
    ten = c1.selectbox('Theo ngày của thôn / TDP', [r['thon'] for r in th['thon']], key='bcn_thon')
    r = next((x for x in th['thon'] if x['thon'] == ten), None)
    if r and r['ngay']:
        luy = {k: 0 for k in list(COT) + ['khong_su_dung']}
        dong = []
        for ngay, don, thu, can, da, ksd in r['ngay']:
            for k, v in zip(luy, (don, thu, can, da, ksd)):
                luy[k] += v
            dong.append({'Ngày': f'{ngay:%d/%m/%Y}', 'Đơn ĐKĐĐ (+)': don, 'Đã thu thập (+)': thu, 'Cần quy chủ (+)': can,
                         'Đã quy chủ (+)': da, 'Không sử dụng': ksd, 'Lũy kế đơn': luy['don'], 'Lũy kế thu thập': luy['thu_thap'],
                         'Lũy kế cần quy chủ': luy['can_quy_chu'], 'Lũy kế đã quy chủ': luy['da_quy_chu'],
                         'Còn cần quy chủ': max(0, luy['can_quy_chu'] - luy['da_quy_chu'])})
        c2.caption(f'{len(dong)} dòng ngày, tổng số hồ sơ (C4): {r["tong"] if r["tong"] is not None else "chưa điền"}')
        st.dataframe(pd.DataFrame(dong[::-1]), hide_index=True, width='stretch', height=min(400, 38 + 35 * len(dong)))
    elif r:
        c2.caption('Sheet chưa có dòng ngày nào.')

# ---- lần cập nhật gần nhất (bao_cao_ngay.json)
loi_tt = None
try:
    tt = ng.doc_tom_tat()
except LOI as e:                        # file có mà hỏng: không nói "chưa cập nhật lần nào" (rà soát T2-207)
    tt, loi_tt = None, e
if loi_tt is not None:
    st.warning(f'Không đọc được {BC.TEN_TOM_TAT} (file cụt / hỏng: {loi_tt}) — bảng lần cập nhật gần nhất không hiện; '
               'bấm **▶ Cập nhật hôm nay** để ghi lại.')
elif tt:
    st.markdown(f'**Lần cập nhật gần nhất:** {tien_trinh.gio_may(tt.get("luc"))} — ngày {tien_trinh.gio_may(tt.get("ngay"), "%d/%m/%Y")} '
                f'— máy {tt.get("may", "")}'
                + (f' ({tt["email"]})' if tt.get('email') else ''))
    with st.expander('Số ghi vào dòng hôm nay của lần đó', expanded=False):
        st.dataframe([{'Thôn / TDP': ten, 'Dòng': r['dong'],
                       **{f'{n} (+)': r['tang'].get(k, 0) for k, n in COT.items()},
                       **{f'Lũy kế {n.lower()}': r['luy_ke'].get(k, 0) for k, n in COT.items()}} for ten, r in tt.get('tdp', {}).items()],
                     hide_index=True, width='stretch')
    if tt.get('bo_qua'):
        st.caption('Chưa có số liệu, giữ nguyên: ' + ', '.join(tt['bo_qua']))
    for c in tt.get('canh_bao', []):
        st.warning(c)
    if (tt.get('tinh_lai') or {}).get('loi'):
        st.error('Công thức lỗi sau khi điền: ' + '; '.join(tt['tinh_lai']['loi'][:5]))
else:
    st.info('Chưa cập nhật lần nào — bấm **▶ Cập nhật hôm nay**.')

# ---- số liệu hiện tại (tính thử, chưa ghi)
with st.expander('Số liệu hiện tại theo thôn / TDP (tính thử, chưa ghi vào file)', expanded=not tt):
    @st.cache_data(ttl=600, show_spinner='Đang tính số liệu từng thôn…', max_entries=4)
    def _tinh(dia_ban, lan, _ng):
        return BC.so_lieu_hien_tai(_ng)

    if st.button('↻ Tính lại', key='bcn_tinh_lai', help='Tính lại bảng dưới từ kết quả Bước 1, sổ theo dõi và quy chủ trên bản đồ hiện có '
                 '(bình thường nhớ 10 phút); không ghi vào file báo cáo'):
        _tinh.clear()
    try:
        sl = _tinh(cfg.DIA_BAN, runner.finished_count(), ng)
    except LOI as e:
        st.error(f'Không tính được: {thong_bao.cau_loi(e)}')
        sl = None
    if sl:
        if sl['tdp']:
            st.dataframe([{'Thôn / TDP': ten, 'Tổng (C4)': s['tong'], **{n: s[k] for k, n in COT.items()},
                           'Còn cần quy chủ': max(0, s['can_quy_chu'] - s['da_quy_chu'])} for ten, s in sl['tdp'].items()],
                         hide_index=True, width='stretch')
        else:
            st.warning('Chưa thôn nào có thửa Bước 1 hay dòng sổ theo dõi — chạy Bước 1 / Bước 2 ở trang Chạy bước Excel và gán tờ bản '
                       'đồ cho từng thôn ở thanh bên (✎ Danh sách).')
        if sl['bo_qua']:
            st.caption('Chưa có số liệu: ' + ', '.join(sl['bo_qua']))
        for c in sl['canh_bao']:
            st.warning(c)
