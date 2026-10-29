"""Trang Báo cáo ngày: điền số liệu hôm nay của từng tổ dân phố vào file mẫu BÁO CÁO HẰNG NGÀY của phường (scripts/bao_cao_ngay.py) —
lần đầu tải mẫu lên; bảng tiến độ tính thử; nút Cập nhật hôm nay chạy script qua JobRunner (chế độ kho: script đọc / ghi thẳng trên
kho, file kèm Google Sheet bản xem); tải file về, mở trên Drive. Máy quản trị đặt lịch 2 giờ/lần bằng dòng lệnh (--cai-lich)."""

from datetime import datetime

import streamlit as st

from core import paths, tien_trinh
from core.runner import get_runner

cfg = paths.config
BC = paths.load_script('bao_cao_ngay.py')
KHO = paths.tren_kho()
NHAN = 'Báo cáo ngày'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
runner = get_runner()
status = runner.status()
dang_chay = status['running'] and status['label'] == NHAN
LOI = (ValueError,)

if KHO:
    from core import kho_ui
    from kho.loi import KhoLoi
    LOI = (ValueError, KhoLoi)
    kho_ui.xoa_loi()
    kho_ui.lam_moi_sau_viec(runner)         # lần cập nhật vừa xong: đọc lại file / tóm tắt trên kho (app.py làm trước thanh bên)
    LAN = ('bao_cao_ngay', cfg.DIA_BAN, runner.finished_count())    # file báo cáo + tóm tắt nhớ theo số việc đã xong (đổi khi cập nhật)
    try:
        k, b = kho_ui.ket_noi()
        ng = BC.NguonKho(k, b, cfg.DIA_BAN)
        ng.t = kho_ui.nho(LAN + ('tep',), lambda: ng.t if ng.co_bao_cao() else None)   # trước 29/10/2026 hỏi kho mỗi lượt vẽ
        co = ng.t is not None
    except KhoLoi as e:
        st.error(f'Không đọc được kho Drive: {e} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm "Đăng nhập lại" ở '
                 'thanh bên.')
        st.stop()
else:
    ng = BC.NguonMay(cfg.DIA_BAN)
    co = ng.co_bao_cao()

st.caption('Điền số liệu hôm nay của từng tổ dân phố vào file mẫu **BÁO CÁO HẰNG NGÀY** của phường: *đã thu thập* = số thửa Bước 1, '
           '*cần quy chủ* / *đã quy chủ* như tab Cần quy chủ của trang Bản đồ (bảng cập nhật thửa). Tổng số hồ sơ (B4) và cột Không sử dụng '
           'nhập tay trong file; tổ chưa chạy Bước 1 giữ nguyên.')

if not co:
    st.warning('Chưa có file báo cáo ngày của địa bàn này — tải file mẫu BÁO CÁO HẰNG NGÀY (.xlsx, mỗi tổ dân phố một sheet) lên để bắt đầu.')
    tep = st.file_uploader('Tải mẫu BÁO CÁO HẰNG NGÀY (.xlsx) lên', type=['xlsx'], key='bcn_mau',
                           help='Kéo thả file vào khung, hoặc bấm Upload để chọn file trên máy (chữ tiếng Anh của Streamlit, không đổi '
                                'được: "Drag and drop files here" = kéo thả file vào đây, "… per file" = dung lượng tối đa mỗi file); chọn '
                                'xong bấm Dùng file này làm báo cáo của địa bàn.')
    if tep is not None and st.button('Dùng file này làm báo cáo của địa bàn', type='primary', key='bcn_dung_mau'):
        nd = tep.getvalue()
        if KHO:
            loi = kho_ui.tai_len_bao_cao_ngay(nd)
            if loi:
                st.error(loi)
                st.stop()
        else:
            ng.tep.parent.mkdir(parents=True, exist_ok=True)
            ng.tep.write_bytes(nd)
        from core import kho_ui
        kho_ui.bo_file_tai_len([tep])         # đã dùng xong: bỏ khỏi bộ nhớ Streamlit (giữ tới khi đóng tab nếu không bỏ)
        st.rerun()
    st.stop()

# ---- file hiện có: mô tả, liên kết, tải về
c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment='center')
if KHO:
    t = ng.t                                    # sua_luc = modifiedTime của Drive (UTC) → giờ máy, cùng dạng với chế độ máy (T6-105)
    c1.caption(f'File báo cáo trên kho: `{t.duong_dan}` — phiên bản {t.phien_ban}, sửa {tien_trinh.gio_may(t.sua_luc)}')
    try:
        url, url_xem = kho_ui.link(ng.p_bao_cao), kho_ui.link(ng.p_xem)
    except KhoLoi:
        url = url_xem = None
    if url:
        c2.link_button('Mở trên Drive', url, width='stretch')
    if url_xem:
        c3.link_button('Mở bản xem (Sheet)', url_xem, width='stretch')

    @st.cache_data(ttl=600, show_spinner='Đang tải file báo cáo từ kho…')
    def _tai_kho(file_id, phien_ban):
        return kho_ui.ket_noi()[0].dr.doc_noi_dung(file_id)

    def _nd():
        return _tai_kho(t.id, t.phien_ban)
else:
    c1.caption(f'File báo cáo: `{paths.rel(ng.tep)}` — sửa {datetime.fromtimestamp(ng.tep.stat().st_mtime):%d/%m/%Y %H:%M}')

    def _nd():
        return ng.tep.read_bytes()
st.download_button('⬇ Tải file báo cáo', _nd, file_name=cfg.BAO_CAO_NGAY_FILE, mime=MIME_XLSX, key='bcn_tai')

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
            st.error(str(e))
    if status['running']:
        c2.caption('Đang có việc khác chạy — chờ xong rồi cập nhật.')
    else:
        c2.caption('Lịch 2 giờ/lần ở máy quản trị: `python -X utf8 scripts/bao_cao_ngay.py --cai-lich`'
                   + (' `--vai kho`' if KHO else '') + ' (xem Hướng dẫn).')
    if status['label'] == NHAN and not status['running']:
        (st.success if status['returncode'] == 0 else st.warning)(
            f'Cập nhật {"xong" if status["returncode"] == 0 else "dừng / có lỗi"} sau {status["elapsed"]} (mã thoát {status["returncode"]}).')
        with st.expander('Log lần cập nhật', expanded=status['returncode'] != 0):
            st.code(runner.tail(60) or '(không có log)')

# ---- lần cập nhật gần nhất (bao_cao_ngay.json)
loi_tt = None
try:
    tt = kho_ui.nho(LAN + ('tom_tat',), ng.doc_tom_tat) if KHO else ng.doc_tom_tat()     # lỗi thì không nhớ: lượt sau đọc lại
except LOI as e:                        # file có mà hỏng / lỗi kho: không nói "chưa cập nhật lần nào" (rà soát T2-207)
    tt, loi_tt = None, e
if loi_tt is not None:
    st.warning(f'Không đọc được {BC.TEN_TOM_TAT} (file cụt / hỏng hoặc lỗi kho: {loi_tt}) — bảng lần cập nhật gần nhất không hiện; '
               'bấm **▶ Cập nhật hôm nay** để ghi lại.')
elif tt:
    st.markdown(f'**Lần cập nhật gần nhất:** {tien_trinh.gio_may(tt.get("luc"))} — ngày {tien_trinh.gio_may(tt.get("ngay"), "%d/%m/%Y")} '
                f'— máy {tt.get("may", "")}'
                + (f' ({tt["email"]})' if tt.get('email') else ''))
    st.dataframe([{'Tổ dân phố': ten, 'Phiên Bước 1': r['phien'], 'Dòng': r['dong'],
                   'Thu thập (+)': r['tang']['thu_thap'], 'Cần quy chủ (+)': r['tang']['can_quy_chu'], 'Đã quy chủ (+)': r['tang']['da_quy_chu'],
                   'Lũy kế thu thập': r['luy_ke']['thu_thap'], 'Lũy kế cần quy chủ': r['luy_ke']['can_quy_chu'],
                   'Lũy kế đã quy chủ': r['luy_ke']['da_quy_chu']} for ten, r in tt.get('tdp', {}).items()],
                 hide_index=True, width='stretch')
    if tt.get('bo_qua'):
        st.caption('Chưa có Bước 1, giữ nguyên: ' + ', '.join(tt['bo_qua']))
    for c in tt.get('canh_bao', []):
        st.warning(c)
    if (tt.get('tinh_lai') or {}).get('loi'):
        st.error('Công thức lỗi sau khi điền: ' + '; '.join(tt['tinh_lai']['loi'][:5]))
else:
    st.info('Chưa cập nhật lần nào — bấm **▶ Cập nhật hôm nay**.')

# ---- số liệu hiện tại (tính thử, chưa ghi)
with st.expander('Số liệu hiện tại theo tổ dân phố (tính thử, chưa ghi vào file)', expanded=not tt):
    @st.cache_data(ttl=600, show_spinner='Đang tính số liệu từng tổ dân phố…')
    def _tinh(dia_ban, kho, lan, _ng):
        return BC.so_lieu_hien_tai(_ng)

    if st.button('↻ Tính lại', key='bcn_tinh_lai', help='Tính lại bảng dưới từ kết quả Bước 1 và bảng cập nhật thửa hiện có (bình thường '
                 'nhớ 10 phút); không ghi vào file báo cáo'):
        _tinh.clear()
    try:
        sl = _tinh(cfg.DIA_BAN, KHO, runner.finished_count(), ng)
    except LOI as e:
        st.error(f'Không tính được: {e}')
        sl = None
    if sl:
        if sl['tdp']:
            st.dataframe([{'Tổ dân phố': ten, 'Phiên Bước 1': s['phien'], 'Tổng (nhập tay)': s['tong'], 'Đã thu thập': s['thu_thap'],
                           'Cần quy chủ': s['can_quy_chu'], 'Đã quy chủ': s['da_quy_chu'],
                           'Còn cần quy chủ': max(0, s['can_quy_chu'] - s['da_quy_chu'])} for ten, s in sl['tdp'].items()],
                         hide_index=True, width='stretch')
        else:
            st.warning('Chưa tổ dân phố nào trong mẫu có kết quả Bước 1 — chạy Bước 1 cho các tổ ở trang Chạy bước Excel (sheet của mẫu '
                       'khớp tên tổ dân phố của phiên).')
        if sl['bo_qua']:
            st.caption('Chưa có Bước 1: ' + ', '.join(sl['bo_qua']))
        for c in sl['canh_bao']:
            st.warning(c)
