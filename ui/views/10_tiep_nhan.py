"""Trang Tiếp nhận hồ sơ (09/11/2026): điện thoại trong mạng LAN chụp GCN/GT gửi về máy chủ tiếp nhận (scripts/may_chu, cổng
config.MAY_CHU_CONG). Bố cục làm lại 10/11/2026 theo cửa sổ chính của SmartDoc Scanner (người dùng gửi ảnh chụp app Mac: "UI trên mac
như này") — ba cột ngày · hồ sơ · chi tiết sát mép trên trang (thanh tiêu đề trên cùng bỏ cùng ngày: "bỏ phần thừa này đi, cho phần dưới
kịch lên trên"):
- Cột Theo ngày (key tn_cot_ngay, khung viền như hai cột bên — 11/11/2026): ô Tìm theo mã (mọi ngày), mỗi ngày có hồ sơ một hàng + số hồ sơ; hôm nay luôn có.
- Cột hồ sơ (key tn_giua): khung Nhận từ điện thoại (một hàng: trạng thái + nút ở góc phải — Mở nhận hồ sơ, hoặc nút biểu tượng mã QR bấm mở bảng QR · liên kết · PIN · điện thoại · Đóng nhận hồ sơ), danh sách hồ sơ của ngày
  (mỗi hàng một nút key tn_chon_<id>: dấu trạng thái, mã chữ đơn cách, thôn, GCN n, GT n), thanh đáy "N hồ sơ, M trang" + Cần kiểm mã,
  cuối cột là nút Chuyển vào thư mục quét và OCR (key tn_hanh_dong; dựng <Mã> - GCN.pdf / GT.pdf vào dau_vao/ho_so_quet/<thôn>/<Mã>/,
  Bước 4 từng thôn qua JobRunner) kèm lý do khi khóa — chỉ hiện khi ngày còn hồ sơ chờ chuyển hoặc đang chụp.
- Khe giữa các cột kéo được để đổi độ rộng (TN.KEO_COT_JS, nhớ theo trình duyệt, nhấp đúp về mặc định).
- Khung chi tiết (key tn_chi_tiet): câu trạng thái, ô mã + Xác nhận / Lưu mã (Enter, tự sang hồ sơ cần kiểm kế tiếp), tab GCN (n) / GT (n),
  ảnh trang, thanh đáy lật trang liền GCN → GT.
Chỉ chế độ máy."""

from html import escape

import pandas as pd
import streamlit as st

from core import commands, paths, thong_bao
from core import tiep_nhan as TN
from core.runner import get_runner

cfg = paths.config
NHAN_CHUYEN = 'Chuyển vào thư mục quét và OCR'
LOI = (OSError, ValueError, KeyError, TypeError)
# Dấu trạng thái: biểu tượng + chữ khi rê chuột (hình khác nhau, không chỉ dựa vào màu) — theo StatusBadge của SmartDoc
DAU = {'co_ma': (':green[:material/check_circle:]', 'Đã có mã'),
       'cho_xac_nhan': (':orange[:material/help:]', 'Chờ xác nhận mã'),
       'chua_co_ma': (':red[:material/warning:]', 'Chưa có mã'),
       'loi': (':red[:material/error:]', 'Trùng mã hoặc lỗi chuyển'),
       'dang_chup': (':gray[:material/photo_camera:]', 'Đang chụp trên điện thoại'),
       'dang_doc': (':gray[:material/hourglass_top:]', 'Đang đọc mã'),
       'cho_gcn': (':gray[:material/schedule:]', 'Chờ GCN'),
       'da_chuyen': (':gray[:material/done_all:]', 'Đã chuyển vào thư mục quét')}
TEN_THAY = {'chua_co_ma': 'Chưa có mã', 'cho_gcn': 'Chờ GCN', 'dang_doc': 'Đang đọc mã…'}      # hàng chưa có mã thật: chữ trạng thái thay mã
GCN_LA = 'GCN thường có 2 trang: mặt ngoài và mặt trong.'
GT_LA = 'GT thường có số trang chẵn: hai mặt mỗi thẻ.'

if paths.tren_kho():
    st.info('Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy: ảnh chụp từ điện thoại lưu trên máy chủ rồi ghép thành PDF; chế độ kho Drive '
            'chưa hỗ trợ.')
    st.stop()
if not paths.co_dia_ban():
    st.warning('Chưa chọn địa bàn — chọn ở thanh bên rồi tải lại trang.')
    st.stop()

st.html("""<style>
[data-testid="stLayoutWrapper"]:has(> :is(.st-key-thanh_ben_js, .st-key-tn_keo_js)) { display: none; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) { cursor: col-resize; flex-wrap: nowrap; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"] { cursor: auto; min-width: 0;
    align-self: stretch; position: relative; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"]:nth-child(1) {
    flex: 0 0 clamp(150px, var(--tn-ngay, calc(16.4% - .5rem)), 28%) !important; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"]:nth-child(2) {
    flex: 0 0 clamp(280px, var(--tn-giua, calc(34.3% - .5rem)), 58%) !important; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"]:nth-child(3) { flex: 1 1 0 !important; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"]:not(:last-child)::after {
    content: ""; position: absolute; top: 50%; right: calc(-.5rem - 2px); width: 4px; height: 44px; margin-top: -22px; border-radius: 2px;
    background: #d9d9d9; pointer-events: none; }
html.tn-keo [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-tn_chi_tiet) > [data-testid="stColumn"]:not(:last-child)::after {
    background: #0d0d0d; }
html.tn-keo, html.tn-keo * { cursor: col-resize !important; user-select: none !important; }
:is(.st-key-tn_cot_ngay, .st-key-tn_giua, .st-key-tn_chi_tiet) [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
:is(.st-key-tn_giua, .st-key-tn_chi_tiet) [data-testid="stMarkdownContainer"] > p:last-child { margin-bottom: 0; }
[data-testid="stMarkdownContainer"] p.tn-phu { font-size: 13px; color: #8f8f8f; margin: 2px 0 0; }

[data-testid="stMarkdownContainer"] p.tn-muc { font-size: 12px; font-weight: 600; color: #8f8f8f; margin: 14px 0 4px 10px; }
.st-key-tn_cot_ngay { border-radius: 14px; padding: 12px 10px; gap: 0; flex: none; height: calc(100vh - 76px); min-height: 440px;
    flex-wrap: nowrap; overflow: hidden; }
.st-key-tn_ngay_ds { gap: 2px; flex: none; max-height: calc(100vh - 210px); overflow-y: auto; flex-wrap: nowrap; }
.st-key-tn_ngay_ds > div { flex-shrink: 0; }
.st-key-tn_ngay_ds button, .st-key-tn_ds button { justify-content: flex-start; text-align: left; border: none; background: transparent;
    min-height: 0; width: 100%; }
.st-key-tn_ngay_ds button { padding: 7px 10px; border-radius: 8px; }
.st-key-tn_ngay_ds button:hover, .st-key-tn_ds button:hover { background: #f4f4f4; }
.st-key-tn_ngay_ds :is(.stTooltipIcon, .stTooltipHoverTarget), .st-key-tn_ds :is(.stTooltipIcon, .stTooltipHoverTarget) { display: block; width: 100%; }
.st-key-tn_ngay_ds button > div, .st-key-tn_ds button > div { width: 100%; min-width: 0; }
.st-key-tn_ngay_ds button > div > span, .st-key-tn_ds button > div > span { display: block; width: 100%; min-width: 0; }
.st-key-tn_ngay_ds button [data-testid="stMarkdownContainer"], .st-key-tn_ds button [data-testid="stMarkdownContainer"] { width: 100%; min-width: 0; }
.st-key-tn_ngay_ds button p, .st-key-tn_ds button p { display: flex; align-items: center; gap: 8px; width: 100%; min-width: 0;
    white-space: nowrap; font-size: 14px; }
.st-key-tn_ngay_ds button p strong { font-weight: 500; font-variant-numeric: tabular-nums; }
.st-key-tn_ngay_ds button p em { margin-left: auto; font-style: normal; color: #8f8f8f; font-variant-numeric: tabular-nums; }

.st-key-tn_giua, .st-key-tn_chi_tiet { border-radius: 14px; padding: 0; gap: 0; flex: none; height: calc(100vh - 76px); min-height: 440px;
    flex-wrap: nowrap; overflow: hidden; }
.st-key-tn_giua > div:has(> .st-key-tn_ds), .st-key-tn_chi_tiet > div:has(> .st-key-tn_anh), .st-key-tn_chi_tiet > div:has(> .st-key-tn_rong) {
    flex: 1 1 0; min-height: 0; }
.st-key-tn_nhan { padding: 14px 16px 12px; gap: 10px; border-bottom: 1px solid #ececec; flex: none; }
.st-key-tn_tt { min-height: 32px; flex-wrap: nowrap; }
.st-key-tn_tt > div:first-child { min-width: 0; }
.st-key-tn_tt p.tn-tt { flex-wrap: wrap; row-gap: 0; }
.st-key-tn_tt button { min-height: 0; height: 32px; }
.st-key-tn_qr [data-testid="stPopoverButton"] { position: relative; overflow: visible; width: 40px; min-width: 40px; padding: 0; border-radius: 9px; }
.st-key-tn_qr [data-testid="stPopoverButton"] :is(div[aria-hidden="true"], [data-testid="stMarkdownContainer"]) { display: none; }
.st-key-tn_qr [data-testid="stPopoverButton"] > div { margin: 0; gap: 0; }
.st-key-tn_qr [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] { font-size: 20px; width: 20px; height: 20px; }
.st-key-tn_qr [data-testid="stPopoverButton"]::after { position: absolute; top: -6px; right: -6px; min-width: 17px; height: 17px; padding: 0 4px;
    box-sizing: border-box; border-radius: 999px; background: #10a37f; color: #fff; font-size: 10px; font-weight: 700; line-height: 17px;
    text-align: center; box-shadow: 0 0 0 2px #fff; }
[data-testid="stMarkdownContainer"] p.tn-tt { display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 600; color: #0d0d0d; margin: 0; }
[data-testid="stMarkdownContainer"] .tn-tt small { font-size: 13px; font-weight: 400; color: #8f8f8f; }
.tn-dot { width: 9px; height: 9px; border-radius: 50%; background: #10a37f; box-shadow: 0 0 0 4px rgba(16, 163, 127, .14); flex: none; }
.tn-dot.tat { background: #c4c4c4; box-shadow: none; }
.st-key-tn_ds { gap: 0; padding: 4px 6px; flex: 1 1 0; min-height: 0; overflow-y: auto; flex-wrap: nowrap; }
.st-key-tn_ds > div { flex-shrink: 0; }
.st-key-tn_ds button { padding: 0 10px; border-radius: 8px; }
.st-key-tn_ds button p { padding: 9px 0; border-bottom: 1px solid #f0f0f0; color: #8f8f8f; font-size: 13px; }
.st-key-tn_ds button p code { font-family: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace; font-size: 14px;
    color: #0d0d0d; background: transparent; padding: 0; border: none; }
.st-key-tn_ds button p strong { font-weight: 400; font-size: 14px; color: #8f8f8f; }
.st-key-tn_ds button p del { text-decoration: none; flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.st-key-tn_ds button p em { font-style: normal; flex: none; width: 46px; text-align: right; font-variant-numeric: tabular-nums; }
.st-key-tn_ds button p em:first-of-type { margin-left: auto; }
.st-key-tn_day { flex: none; border-top: 1px solid #ececec; padding: 0 14px; min-height: 46px; flex-wrap: nowrap; gap: 10px; }
.st-key-tn_day > div:first-child { min-width: 0; overflow: hidden; }
.st-key-tn_day [data-testid="stMarkdownContainer"] p { margin: 0; font-size: 13px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.st-key-tn_day button { min-height: 0; padding: 2px 4px; }
.st-key-tn_hanh_dong { flex: none; border-top: 1px solid #ececec; padding: 10px 14px 12px; gap: 6px; }
.st-key-tn_hanh_dong [data-testid="stCaptionContainer"] p { margin: 0; font-size: 12.5px; line-height: 1.4; }
.st-key-tn_trong { padding: 28px 18px; gap: 6px; }
.st-key-tn_trong [data-testid="stMarkdownContainer"] p { color: #8f8f8f; font-size: 14px; text-align: center; }

[data-testid="stPopoverBody"]:has(.st-key-tn_gn) { width: 328px; min-width: 0; padding: 16px; }
.st-key-tn_gn { gap: 8px; }
.st-key-tn_gn [data-testid="stImage"] { border: 1px solid #ececec; border-radius: 12px; padding: 8px; background: #fff; }
.st-key-tn_gn [data-testid="stCode"] pre { padding: 8px 12px; background: #f9f9f9; }
.st-key-tn_gn [data-testid="stCode"] code { font-size: 11.5px; white-space: pre-wrap; word-break: break-all; }
[data-testid="stMarkdownContainer"] p.tn-nhan { font-size: 12px; font-weight: 500; color: #8f8f8f; margin: 0 0 6px; text-align: center; }
[data-testid="stMarkdownContainer"] p.tn-pin { display: flex; gap: 6px; margin: 0; justify-content: center; }
[data-testid="stMarkdownContainer"] .tn-pin span { width: 34px; height: 44px; border: 1px solid #e5e5e5; border-radius: 10px; background: #fff;
    display: inline-flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 600; color: #0d0d0d;
    font-variant-numeric: tabular-nums; }
[data-testid="stMarkdownContainer"] p.tn-chu { font-size: 12.5px; line-height: 1.45; color: #8f8f8f; margin: 12px 0 0; text-align: left; }
[data-testid="stMarkdownContainer"] p.tn-chu b { color: #5d5d5d; font-weight: 600; }
.st-key-tn_may { gap: 2px; border-top: 1px solid #ececec; padding-top: 12px; margin-top: 4px; }
.st-key-tn_may .stHorizontalBlock { flex-wrap: nowrap; }
.st-key-tn_may [data-testid="stMarkdownContainer"] p { margin: 0; font-size: 13px; }
[data-testid="stMarkdownContainer"] p.tn-ten-may { display: flex; flex-direction: column; font-size: 14px; color: #0d0d0d; line-height: 1.35; }
[data-testid="stMarkdownContainer"] .tn-ten-may small { font-size: 12px; color: #8f8f8f; }
.st-key-tn_po_day { padding-top: 8px; }

.st-key-tn_thanh_ma { padding: 12px 16px; gap: 6px; border-bottom: 1px solid #ececec; flex: none; }
[data-testid="stMarkdownContainer"] p.tn-cau { font-size: 13px; color: #5d5d5d; margin: 0; }
.st-key-tn_thanh_ma [data-testid="stForm"] { padding: 0; border: none; }
.st-key-tn_thanh_ma .stHorizontalBlock { flex-wrap: nowrap; }
.st-key-tn_thanh_ma [data-testid="stMarkdownContainer"] span[role="img"] { font-size: 22px; }
.st-key-tn_thanh_ma input { font-family: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace; font-size: 18px; }
[data-testid="stMarkdownContainer"] p.tn-ma { font-family: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace; font-size: 20px;
    font-weight: 500; color: #0d0d0d; margin: 0; }
.st-key-tn_tab { padding: 10px 16px; flex: none; }
.st-key-tn_tab .stHorizontalBlock { flex-wrap: nowrap; }
.st-key-tn_anh { flex: 1 1 0; min-height: 0; padding: 0 16px 12px; overflow: auto; }
.st-key-tn_anh [data-testid="stImage"] { background: #f4f4f4; border-radius: 12px; padding: 8px; }
.st-key-tn_anh [data-testid="stImage"] img { max-height: calc(100vh - 344px); min-height: 180px; width: auto; max-width: 100%; object-fit: contain;
    margin: 0 auto; display: block; border-radius: 6px; }
.st-key-tn_day_ct { flex: none; border-top: 1px solid #ececec; padding: 0 12px 0 16px; min-height: 46px; flex-wrap: nowrap; }
.st-key-tn_day_ct [data-testid="stMarkdownContainer"] p { margin: 0; font-size: 13px; color: #8f8f8f; font-variant-numeric: tabular-nums; }
.st-key-tn_day_ct [data-testid="stCaptionContainer"] p { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st-key-tn_rong { flex: 1 1 0; justify-content: center; padding: 24px; gap: 8px; }
.st-key-tn_rong [data-testid="stMarkdownContainer"] p { color: #8f8f8f; font-size: 16px; font-weight: 600; text-align: center; margin: 0; }
.st-key-tn_rong span[role="img"] { font-size: 44px; color: #b4b4b4; }
</style>""")

runner = get_runner()
status = runner.status()
sk = TN.suc_khoe()
hom_nay = TN.hom_nay().isoformat()


def _md(chu):
    """Chữ thường đưa vào nhãn markdown của nút: bỏ nghĩa đặc biệt của các dấu định dạng."""
    return ''.join('\\' + c if c in '\\`*_~[]:' else c for c in str(chu))


def _so_trang(nhan, so, la):
    chu = f'{nhan} {so if so else "–"}'
    return f'*:orange[{chu}]*' if la else f'*{chu}*'


def _nhan_hang(h, r, ngay_kem=None):
    """Nhãn một hàng hồ sơ → (markdown, chữ khi rê chuột): dấu trạng thái, mã chữ đơn cách (hoặc chữ trạng thái khi chưa có mã), thôn,
    GCN n, GT n — số trang lạ tô cam (chỉ khi điện thoại đã Hoàn tất)."""
    dau = TN.dau_hieu(h)
    bieu, chu = DAU[dau]
    ten = f'`{str(h["ma"]).replace("`", "")}`' if TN.co_ma_that(h) else f'**{TEN_THAY.get(dau, "Chưa có mã")}**'
    xong = r['trang_thai'] != 'Đang chụp'
    gcn_la, gt_la = xong and r['GCN'] != 2, xong and (r['GT'] == 0 or r['GT'] % 2 == 1)
    phu = ' · '.join(x for x in (TN.nhan_ngay(ngay_kem) if ngay_kem else '', r['thon']) if x)
    ghi = [chu] + ([GCN_LA] if gcn_la else []) + (['Chưa có GT.' if r['GT'] == 0 else GT_LA] if gt_la else [])
    return f'{bieu} {ten} ~~{_md(phu)}~~ {_so_trang("GCN", r["GCN"], gcn_la)} {_so_trang("GT", r["GT"], gt_la)}', ' · '.join(ghi)


def _chon(hid):
    st.session_state['tn_chon'] = hid
    st.session_state.pop('tn_vt', None)


def _chon_ngay(ngay_iso, hid=None):
    st.session_state['tn_ngay'] = ngay_iso
    st.session_state['tn_tim'] = ''
    st.session_state['tn_chon'] = hid
    st.session_state.pop('tn_vt', None)


# ==================================================================================================================
# Dữ liệu của lượt vẽ: ngày đang xem, hồ sơ của ngày, phiên nhận hồ sơ
# ==================================================================================================================
try:
    ngay_so = TN.dem_theo_ngay()
except LOI as e:
    st.error(thong_bao.cau_loi(e))
    st.stop()
if str(st.session_state.get('tn_ngay')) not in {n for n, _ in ngay_so}:
    st.session_state['tn_ngay'] = hom_nay
ngay = st.session_state['tn_ngay']
tim = (st.session_state.get('tn_tim') or '').strip()
try:
    ds = TN.ho_so_ngay(ngay)
except LOI as e:
    st.error(thong_bao.cau_loi(e))
    st.stop()
st.session_state['tn_vet'] = TN.dau_vet(ngay)             # khối tự cập nhật cuối trang so với dấu này
rows = TN.bang(ds)
theo_id = {h['id']: h for h in ds}
dong = {r['id']: r for r in rows}
tt = TN.tom_tat(ds)
tk = TN.tong_ket(ds)
ids = [r['id'] for r in rows]

phien = {}
if sk:
    try:
        phien = TN.phien()                 # PIN chỉ qua API quản trị cục bộ (/api/suc-khoe công khai không trả PIN)
    except TN.MayChuTat:
        phien = sk.get('phien') or {}
dang_mo = bool(sk and phien.get('mo'))

cho = [h for h in ds if h.get('trang_thai') in ('cho_chuyen', 'trung', 'loi_chuyen')]
can_kiem = [h for h in cho if h.get('can_kiem')]
dang_chup = [h for h in ds if h.get('trang_thai') == 'dang_chup']

def _nut_chuyen():
    """Khối cuối cột hồ sơ: nút Chuyển vào thư mục quét và OCR + một dòng lý do / số hồ sơ sẽ chuyển. Khóa khi runner bận, chưa có hồ sơ
    chờ chuyển, hoặc mọi hồ sơ chờ đều cần kiểm mã mà không tích ô Chuyển cả hồ sơ chưa kiểm mã. Bấm: chuyển từng hồ sơ, ghi kết quả +
    hàng đợi thôn cần OCR rồi vẽ lại trang."""
    with st.container(key='tn_hanh_dong'):
        ca_chua_kiem = bool(can_kiem) and st.checkbox(
            'Chuyển cả hồ sơ chưa kiểm mã', key='tn_ca_chua_kiem', value=False,
            help='Hồ sơ mã CHUARO_… hoặc máy đọc chưa chắc vẫn chuyển — sau này đổi tên thư mục trong ho_so_quet trước khi OCR')
        duoc = [h for h in cho if ca_chua_kiem or not h.get('can_kiem')]
        ly_do = None
        if status['running']:
            ly_do = f'Đang chạy {status["label"]} — chờ xong rồi chuyển.'
        elif not cho:
            ly_do = 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).'
        elif not duoc:
            ly_do = f'Còn {len(can_kiem)} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".'
        bam = st.button(NHAN_CHUYEN, type='primary', key='tn_chuyen', disabled=bool(ly_do), icon=':material/drive_file_move:', width='stretch')
        if ly_do:
            cau = ly_do
        elif len(duoc) < len(cho):
            cau = f'Chuyển {len(duoc)} hồ sơ; {len(cho) - len(duoc)} hồ sơ cần kiểm mã để lại.'
        else:
            cau = f'Chuyển {len(duoc)} hồ sơ vào thư mục quét của thôn rồi chạy Bước 4 cho từng thôn.'
        if dang_chup and cho:
            cau += f' {len(dang_chup)} hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.'
        st.caption(cau)
    if bam:
        kq = []
        for h in duoc:
            cau, tt_sau, ld = TN.chuyen(h['id'])
            kq.append({'Mã': h.get('ma', ''), 'Thôn': h.get('thon', ''), 'Kết quả': cau or {'da_chuyen': '✓ Đã chuyển', 'trung': '✗ Trùng — không chuyển',
                                                                                      'loi_chuyen': '✗ Lỗi'}.get(tt_sau, tt_sau), 'Ghi chú': ld})
        st.session_state['tn_ket_qua'] = kq
        st.session_state['tn_hang_doi'] = TN.thon_can_ocr(TN.ho_so_ngay(ngay))
        st.rerun()


# ==================================================================================================================
# 1. Thông báo của lượt bấm vừa rồi (chỉ hiện khi có): kết quả Mở nhận hồ sơ, kết quả chuyển, hàng đợi OCR từng thôn
# ==================================================================================================================
# Mở nhận hồ sơ vừa bấm: chỉ báo bước hỏng (tường lửa / máy chủ / phiên) — bước xong không báo, chấm xanh "Đang nhận hồ sơ" đã đủ
# (10/11/2026, người dùng: "bỏ mấy thông báo thừa này đi" về ba hộp xanh Tường lửa / Máy chủ / Phiên).
for buoc, ok, cau in st.session_state.pop('tn_kq_mo', None) or []:
    if not ok:
        st.error(f'{buoc}: {cau}')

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


def _dat_hoi_dong(co):
    st.session_state['tn_hoi_dong'] = co


def _dong_trong_bang():
    """Cuối bảng mã QR (chỗ "Dừng nhận" của SmartDoc): nút Đóng nhận hồ sơ; bấm thì hỏi lại NGAY TRONG BẢNG — Xác nhận đóng / Hủy — vì bảng
    xổ xuống nổi trên st.dialog (đã thử: hộp thoại bị bảng che một nửa). Xác nhận: thu hồi mọi điện thoại + hủy PIN phiên (TN.dong_phien);
    máy chủ không trả lời thì báo tại chỗ."""
    if not st.session_state.get('tn_hoi_dong'):
        hang = st.container(horizontal=True, horizontal_alignment='right', key='tn_po_day')
        hang.button('Đóng nhận hồ sơ', key='tn_dong', icon=':material/stop_circle:', on_click=_dat_hoi_dong, args=(True,),
                    help='Thu hồi mọi điện thoại và hủy PIN dùng chung. Hồ sơ đã nhận vẫn còn.')
        return
    st.caption('Đóng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; hồ sơ đã nhận vẫn còn. Điện thoại muốn chụp tiếp phải '
               'ghép nối lại sau khi mở.')
    hang = st.container(horizontal=True, horizontal_alignment='right', key='tn_po_day')
    hang.button('Hủy', key='tn_dong_huy', on_click=_dat_hoi_dong, args=(False,))
    if hang.button('Xác nhận đóng', type='primary', key='tn_dong_phien'):
        try:
            kq = TN.dong_phien()
        except TN.MayChuTat:
            st.error('Máy chủ tiếp nhận không trả lời — khởi động lại chay_giao_dien.bat')
        else:
            _dat_hoi_dong(False)
            st.toast(f'Đã đóng nhận hồ sơ, thu hồi {kq.get("da_thu_hoi", 0)} điện thoại', icon=':material/check_circle:')
            st.rerun()


def _ghep_noi():
    """Phần trên của bảng mở từ nút mã QR ở góc khung Nhận từ điện thoại (như PhoneLinkPanel của SmartDoc): mã QR, liên kết (ô mã có nút
    chép), PIN dùng chung, một câu hướng dẫn. Chỉ hiện trong bảng đó — bản đầu còn vẽ sẵn giữa danh sách khi hôm nay chưa có hồ sơ, người
    dùng: "không hiển thị ra ngoài" (10/11/2026)."""
    with st.container(key='tn_gn', horizontal_alignment='center'):
        try:
            st.image(TN.qr_png(phien.get('pin')), width=200)
        except LOI as e:
            st.caption(thong_bao.cau_loi(e))
        st.code(TN.url_dien_thoai(phien.get('pin')), language=None, wrap_lines=True)        # rê chuột có nút chép liên kết
        so = ''.join(f'<span>{escape(c)}</span>' for c in str(phien.get('pin', '')))
        st.markdown(f'<p class="tn-nhan">PIN dùng chung cho mọi điện thoại</p><p class="tn-pin">{so}</p>'
                    '<p class="tn-chu">Điện thoại cùng Wi-Fi với máy này: mở Camera, quét mã, bấm liên kết hiện ra (PIN điền sẵn), đặt tên '
                    'rồi bấm <b>Ghép nối</b>. Mỗi máy ghép một lần, giữ 12 giờ.</p>', unsafe_allow_html=True)
        if not sk.get('goi_y_ma'):
            st.caption('Máy chủ không đọc mã tự động (RapidOCR tắt hoặc chưa cài) — mã hồ sơ sẽ là CHUARO_… chờ sửa ở khung chi tiết.')


# ==================================================================================================================
# 2. Ba cột: Theo ngày · hồ sơ của ngày · chi tiết
# ==================================================================================================================
if st.session_state.get('tn_chon') not in ids:          # mở sẵn: hồ sơ cần kiểm đầu tiên, không có thì hồ sơ đầu đã có ảnh
    st.session_state['tn_chon'] = next((r['id'] for r in rows if r['can_kiem']), next((r['id'] for r in rows if r['GCN'] or r['GT']),
                                                                                       ids[0] if ids else None))
    st.session_state.pop('tn_vt', None)
chon = None if tim else st.session_state['tn_chon']

with st.container(key='tn_keo_js'):               # kéo khe giữa các cột để đổi độ rộng (mã tĩnh, không dữ liệu); ô chứa ẩn bằng CSS
    st.html(TN.KEO_COT_JS, unsafe_allow_javascript=True)
c_ngay, c_ds, c_ct = st.columns([1.15, 2.4, 3.45], gap='small', vertical_alignment='top')

with c_ngay, st.container(border=True, key='tn_cot_ngay'):     # khung viền như hai cột bên (người dùng 11/11/2026: "thêm cái khung vào")
    st.text_input('Tìm theo mã hồ sơ', key='tn_tim', placeholder='Tìm theo mã', label_visibility='collapsed', icon=':material/search:',
                  help='Tìm hồ sơ theo mã trên mọi ngày')
    st.markdown('<p class="tn-muc">Theo ngày</p>', unsafe_allow_html=True)
    if not tim:
        st.html(f'<style>.st-key-tn_ngay_ds .st-key-tn_ngay_{ngay.replace("-", "")} button, .st-key-tn_ngay_ds .st-key-tn_ngay_{ngay.replace("-", "")} '
                'button:hover { background: #0d0d0d; } '
                f'.st-key-tn_ngay_ds .st-key-tn_ngay_{ngay.replace("-", "")} button :is(p, em) {{ color: #fff; }}</style>')
    with st.container(key='tn_ngay_ds'):
        for n, so in ngay_so:
            st.button(f':material/calendar_month: **{TN.nhan_ngay(n)}** *{so}*', key=f'tn_ngay_{n.replace("-", "")}', on_click=_chon_ngay,
                      args=(n,), width='stretch')

with c_ds, st.container(border=True, key='tn_giua'):
    # ---- khung Nhận từ điện thoại, một hàng: trạng thái bên trái, một nút ở góc phải. Chưa mở → nút Mở nhận hồ sơ (một nút làm cả ba
    # việc: tường lửa → máy chủ → PIN phiên). Đang mở → nút BIỂU TƯỢNG mã QR (có số điện thoại đang ghép nối), bấm mới mở bảng: mã QR,
    # liên kết, PIN, điện thoại, Đóng nhận hồ sơ — như nút mã QR + bảng PhoneLink ở góc khung "Hồ sơ mới" của SmartDoc (10/11/2026, người
    # dùng gửi ảnh: "để UI mã QR ở góc như này xong ấn vào mở ra"; trước đó là nút viên "Mã QR · PIN …" nằm riêng một hàng).
    with st.container(key='tn_nhan'):
        if dang_mo:
            so_may = int(phien.get('so_thiet_bi') or 0)
            if so_may:              # số điện thoại đang ghép nối: chấm số ở góc nút mã QR
                st.html(f'<style>.st-key-tn_qr [data-testid="stPopoverButton"]::after {{ content: "{so_may}"; }}</style>')
            hang_tt = st.container(horizontal=True, vertical_alignment='center', gap='small', key='tn_tt')
            hang_tt.markdown(f'<p class="tn-tt"><span class="tn-dot"></span>Đang nhận hồ sơ <small>từ {escape(str(phien.get("mo_luc", ""))[11:16])} · '
                             f'{so_may} điện thoại</small></p>', unsafe_allow_html=True, width='stretch')
            with hang_tt.popover('', icon=':material/qr_code_2:', type='primary', key='tn_qr', help='Mã QR và PIN ghép nối điện thoại'):
                _ghep_noi()
                try:
                    tb = TN.thiet_bi()
                except TN.MayChuTat:
                    tb = []
                tb = [t for t in tb if t['con_han']]
                with st.container(key='tn_may'):
                    for t in tb:
                        hm = st.container(horizontal=True, vertical_alignment='center', gap='small')
                        hm.markdown(':gray[:material/smartphone:]', width='content')
                        hm.markdown(f'<p class="tn-ten-may">{escape(str(t["ten"]))}<small>{escape(str(t["ip"]))} · dùng lần cuối '
                                    f'{escape(str(t["lan_cuoi"])[11:16])}</small></p>', unsafe_allow_html=True, width='stretch')
                        if hm.button('Thu hồi', key=f'tn_thu_hoi_{t["id"]}', type='tertiary', help='Điện thoại này phải ghép nối lại bằng PIN'):
                            TN.thu_hoi(t['id'])
                            st.rerun()
                    # Đóng nhận hồ sơ cuối bảng. Lịch sử trong ngày: popover ("sao nút đóng lại dùng selection box kiểu này") → nút viên dưới
                    # nút Mã QR ("chả ai làm cái này kiểu này") → nút biểu tượng cuối hàng trạng thái → vào bảng mã QR theo ảnh mẫu SmartDoc.
                    _dong_trong_bang()
        else:
            st.session_state.pop('tn_hoi_dong', None)
            cau_tat = ('Đã tạm ngừng — nhập sai PIN nhiều lần, bấm Mở nhận hồ sơ để tạo PIN mới' if phien.get('khoa_vi_sai_pin') else
                       'Chưa mở nhận hồ sơ') if sk else 'Máy chủ tiếp nhận chưa chạy'
            hang_tt = st.container(horizontal=True, vertical_alignment='center', gap='small', key='tn_tt')
            hang_tt.markdown(f'<p class="tn-tt"><span class="tn-dot tat"></span>Nhận từ điện thoại <small>{cau_tat}</small></p>',
                             unsafe_allow_html=True, width='stretch')
            if hang_tt.button('Mở nhận hồ sơ', type='primary', key='tn_mo_phien', icon=':material/qr_code_2:',
                              help='Tự mở cổng trên tường lửa Windows (lần đầu Windows hỏi quyền quản trị — bấm Yes), khởi động máy chủ và tạo '
                                   'PIN dùng chung cho điện thoại. Hồ sơ đã nhận vẫn xem và chuyển được khi chưa mở.'):
                with st.spinner('Đang mở cổng tường lửa, khởi động máy chủ…'):
                    kq = TN.bat_dau_nhan()
                st.session_state['tn_kq_mo'] = kq
                st.rerun()

    # ---- danh sách: kết quả tìm trên mọi ngày, hoặc hồ sơ của ngày đang xem
    if tim:
        ket_qua = TN.tim_ho_so(tim)
        with st.container(key='tn_ds'):
            if not ket_qua:
                st.markdown(f'<p class="tn-phu" style="padding: 18px 10px;">Không có hồ sơ nào có mã chứa “{escape(tim)}”.</p>', unsafe_allow_html=True)
            for n, h in ket_qua:
                nhan, ghi = _nhan_hang(h, TN.bang([h])[0], ngay_kem=n)
                st.button(nhan, key=f'tn_chon_{h["id"]}', width='stretch', on_click=_chon_ngay, args=(n, h['id']), help=ghi)
        with st.container(horizontal=True, vertical_alignment='center', key='tn_day'):
            st.markdown(f'Tìm “{_md(tim)}”: {len(ket_qua)} hồ sơ trên mọi ngày', width='stretch')
    elif not rows:
        with st.container(key='tn_ds'):
            with st.container(key='tn_trong', horizontal_alignment='center'):
                if ngay != hom_nay:
                    st.markdown('Chưa có hồ sơ nào trong ngày này.')
                elif dang_mo:
                    st.markdown('Chưa có hồ sơ nào hôm nay. Bấm nút mã QR ở góc trên để điện thoại quét và ghép nối, rồi chọn thôn, chụp GCN, GT '
                                'và bấm Hoàn tất.')
                else:
                    st.markdown('Chưa có hồ sơ nào hôm nay. Bấm Mở nhận hồ sơ, điện thoại quét QR để ghép nối, chọn thôn, chụp GCN rồi GT, bấm Hoàn tất.')
    else:
        if chon:
            st.html(f'<style>.st-key-tn_ds .st-key-tn_chon_{chon} button {{ background: #ececec; }} '
                    f'.st-key-tn_ds .st-key-tn_chon_{chon} button p {{ border-bottom-color: transparent; }}</style>')
        with st.container(key='tn_ds'):
            for r in rows:
                nhan, ghi = _nhan_hang(theo_id[r['id']], r)
                st.button(nhan, key=f'tn_chon_{r["id"]}', width='stretch', on_click=_chon, args=(r['id'],), help=ghi)
        with st.container(horizontal=True, vertical_alignment='center', key='tn_day'):
            st.markdown(f'{tk["ho_so"]} hồ sơ, {tk["trang"]} trang', width='stretch',
                        help='Theo thôn: ' + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thon'].items())) + '\n\nTheo điện thoại: '
                             + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thiet_bi'].items()))
                             + (f'\n\n{tt["da_sua_ma"]} mã đã sửa tay' if tt['da_sua_ma'] else ''))
            if tk['dang_chup']:
                st.markdown(f':gray[:material/photo_camera: Đang chụp: {tk["dang_chup"]}]', width='content')
            if tk['can_kiem']:
                st.button(f':orange[:material/error: Cần kiểm mã: {tk["can_kiem"]}]', key='tn_toi_can_kiem', type='tertiary',
                          help='Mở hồ sơ cần kiểm mã đầu tiên', on_click=_chon, args=(next(r['id'] for r in rows if r['can_kiem']),))
            elif not tk['dang_chup']:
                st.markdown(':green[:material/check_circle: Đã có đủ mã]', width='content')
        if cho or dang_chup:              # ngày chỉ còn hồ sơ đã chuyển thì không có gì để chuyển: ẩn cả khối
            _nut_chuyen()

with c_ct, st.container(border=True, key='tn_chi_tiet'):
    h = theo_id.get(chon)
    r = dong.get(chon)
    if not h:
        with st.container(key='tn_rong', horizontal_alignment='center', vertical_alignment='center'):
            st.markdown(':material/description:', width='content')
            st.markdown('Chọn một hồ sơ để xem', width='content')
    else:
        vi_tri = ids.index(chon)
        dau = TN.dau_hieu(h)
        da_chuyen = h.get('trang_thai') == 'da_chuyen'
        # ---- thanh mã: câu trạng thái, dấu + ô mã + Xác nhận / Lưu mã (Enter) → ghi rồi sang hồ sơ cần kiểm kế tiếp
        with st.container(key='tn_thanh_ma'):
            st.markdown(f'<p class="tn-cau">{escape(TN.cau_trang_thai(h))}</p>', unsafe_allow_html=True)
            if da_chuyen:
                hang_ma = st.container(horizontal=True, vertical_alignment='center', gap='small')
                hang_ma.markdown(DAU[dau][0], width='content')
                hang_ma.markdown(f'<p class="tn-ma">{escape(h.get("ma") or "")}</p>', unsafe_allow_html=True, width='stretch')
                st.caption('Đổi mã sau khi đã chuyển: đổi tên thư mục trong `dau_vao/ho_so_quet/<thôn>/` trước khi OCR; đã OCR rồi thì theo quy tắc '
                           'Ép chạy lại của Bước 4.')
            else:
                goi_y = h.get('ma') if TN.co_ma_that(h) else (h.get('ma_goi_y') or '')
                with st.form(key='tn_form_ma', border=False, enter_to_submit=True):
                    hang_ma = st.container(horizontal=True, vertical_alignment='center', gap='small')
                    hang_ma.markdown(DAU[dau][0], width='content')
                    ma_moi = hang_ma.text_input('Mã hồ sơ', value=goi_y, key=f'tn_ma_{h["id"]}', placeholder='Mã hồ sơ, ví dụ AA 00118474',
                                                width='stretch', label_visibility='collapsed')
                    luu = hang_ma.form_submit_button('Xác nhận' if r['can_kiem'] and goi_y else 'Lưu mã', type='primary', key='tn_luu_ma',
                                                     help='Số phát hành GCN in ở góc bìa (2 chữ cái + 6 hoặc 8 chữ số). Enter để lưu và sang hồ sơ cần kiểm kế tiếp.')
                ung_vien = [u for u in (h.get('ma_ung_vien') or []) if u != h.get('ma_goi_y')]
                st.caption(f'Máy đọc: {h.get("ma_goi_y") or "(không đọc được)"}' + (f' · ứng viên khác: {", ".join(ung_vien)}' if ung_vien else ''))
                if luu:
                    cau, kq = TN.sua_ma(h['id'], ma_moi.strip())
                    if cau:
                        st.error(cau)
                    else:
                        if kq.get('canh_bao'):
                            st.session_state['tn_canh_bao'] = f'{ma_moi.strip()}: {kq["canh_bao"]}'
                        st.toast(f'Đã lưu mã {ma_moi.strip()}', icon=':material/check_circle:')
                        sau = [x['id'] for x in rows[vi_tri + 1:] + rows[:vi_tri] if x['can_kiem']]
                        _chon(sau[0] if sau else ids[min(vi_tri + 1, len(ids) - 1)])
                        st.rerun()
                if st.session_state.get('tn_canh_bao'):
                    st.warning(st.session_state.pop('tn_canh_bao'))

        # ---- tab GCN (n) / GT (n) + đi hồ sơ trước / sau; vị trí trang giữ ở tn_vt để ‹ › lật liền GCN → GT
        trang = TN.trang_theo_loai(h)
        so_gcn, so_gt = len(trang['GCN']), len(trang['GT'])
        vt = st.session_state.get('tn_vt')
        if not vt or vt.get('id') != h['id'] or vt['i'] >= max(len(trang[vt['loai']]), 1):
            vt = {'id': h['id'], 'loai': 'GCN' if so_gcn or not so_gt else 'GT', 'i': 0}
            st.session_state['tn_vt'] = vt
        loai, i = vt['loai'], vt['i']

        def _doi_loai():
            moi = st.session_state.get('tn_loai')
            if moi:
                st.session_state['tn_vt'] = {'id': h['id'], 'loai': moi, 'i': 0}

        def _lat(den):
            st.session_state['tn_vt'] = {'id': h['id'], 'loai': den[0], 'i': den[1]}

        st.session_state['tn_loai'] = loai
        with st.container(horizontal=True, vertical_alignment='center', key='tn_tab'):
            st.segmented_control('Loại giấy', options=['GCN', 'GT'], key='tn_loai', on_change=_doi_loai, label_visibility='collapsed',
                                 format_func=lambda l: f'{l} ({len(trang[l])})')
            st.space('stretch')
            st.button(':material/keyboard_arrow_up:', key='tn_truoc', type='tertiary', disabled=vi_tri == 0, help='Hồ sơ trước',
                      on_click=_chon, args=(ids[max(vi_tri - 1, 0)],))
            st.button(':material/keyboard_arrow_down:', key='tn_sau', type='tertiary', disabled=vi_tri == len(ids) - 1, help='Hồ sơ sau',
                      on_click=_chon, args=(ids[min(vi_tri + 1, len(ids) - 1)],))

        with st.container(key='tn_anh'):
            if not trang[loai]:
                st.markdown(f'<p class="tn-phu" style="padding: 24px 4px; text-align: center;">Chưa có {loai}'
                            + (' — điện thoại chưa gửi trang nào.' if not (so_gcn or so_gt) else '.') + '</p>', unsafe_allow_html=True)
            else:
                t = trang[loai][i]
                p = TN.kho().duong_dan_anh(h, t)
                if not p.is_file():
                    p = TN.kho().duong_dan_thu_nho(h, t)
                if p.is_file():
                    st.image(str(p), width='stretch')
                else:
                    st.caption(f'Không thấy ảnh {t["loai"]} {t["stt"]}')

        with st.container(horizontal=True, vertical_alignment='center', key='tn_day_ct'):
            st.caption(f'{h.get("thon", "")} · {(h.get("thiet_bi") or {}).get("ten", "")} · {str(h.get("tao_luc", ""))[11:16]}', width='stretch',
                       help=f'Ảnh gốc ở `{paths.rel(TN.kho().thu_muc(h["id"]))}`')
            truoc, sau = TN.buoc_trang(loai, i, so_gcn, so_gt, -1), TN.buoc_trang(loai, i, so_gcn, so_gt, 1)
            st.button(':material/chevron_left:', key='tn_trang_truoc', type='tertiary', disabled=not truoc, on_click=_lat, args=(truoc,),
                      help='Trang trước' if not truoc or truoc[0] == loai else f'Sang {truoc[0]}')
            st.button(':material/chevron_right:', key='tn_trang_sau', type='tertiary', disabled=not sau, on_click=_lat, args=(sau,),
                      help='Trang sau' if not sau or sau[0] == loai else f'Sang {sau[0]}')
            st.markdown(f'Trang {i + 1 if trang[loai] else 0}/{len(trang[loai])}', width='content')


# ==================================================================================================================
# 3. Tự cập nhật: điện thoại gửi hồ sơ / trang mới về thì vẽ lại trang (so dấu vết vùng chờ của ngày đang xem mỗi 5 giây)
# ==================================================================================================================
@st.fragment(run_every='5s')
def _tu_cap_nhat():
    if TN.dau_vet(st.session_state.get('tn_ngay') or hom_nay) != st.session_state.get('tn_vet'):
        st.rerun()


_tu_cap_nhat()
