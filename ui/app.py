"""
Giao diện web cục bộ cho bộ công cụ GTDD (Streamlit, chỉ lắng nghe 127.0.0.1).

Khởi động: chay_giao_dien.bat  hoặc  python -X utf8 -m streamlit run ui/app.py
Mười một trang gom theo luồng: Tiến độ | Chạy bước Excel · Sổ theo dõi · Bản đồ · Báo cáo ngày | Nhập đơn đăng ký · Tiếp nhận hồ sơ · Đổi tên theo mã GCN · Chạy bước OCR · Rà soát OCR | Hỏi đáp (câu hỏi thường gặp +
hướng dẫn chi tiết); chế độ kho thêm trang Quản trị kho (mục Quản trị — chỉ máy quản trị dùng được) — tất cả làm việc trên
ĐỊA BÀN đang chọn ở thanh bên
(data/<tinh>/<phuong>/, ghi vào data/cau_hinh.json; script chạy từ giao diện nhận địa bàn qua biến GTDD_DIA_BAN).
Khóa OCR chỉ đọc từ biến môi trường / .secrets/khoa_api.env (scripts/config.py nạp khi khởi động), không nhập trên giao diện.
Chế độ kho Drive (KHO_BACKEND=drive): thanh bên có khối Kho Drive (đăng nhập Gmail, dung lượng, …) và danh sách địa bàn lấy từ kho —
core/kho_ui.py; chưa đăng nhập thì các trang (trừ Hỏi đáp) dừng ở lời nhắc đăng nhập.
Bản chỉ Rà soát OCR (config.CHI_RA_SOAT, dong_goi --chi-ra-soat): chỉ trang Rà soát OCR, luôn đọc data/ trên máy, không ô Thôn / TDP.
Bản chỉ Đổi tên theo mã GCN (config.CHI_DOI_TEN, dong_goi --chi-doi-ten): chỉ trang Đổi tên theo mã GCN, thanh bên không có khối địa
bàn; trang này không cần địa bàn ở mọi bản (làm trên thư mục bất kỳ của máy).
Logic nghiệp vụ vẫn nằm trong scripts/; UI chỉ gọi script (tiến trình con) hoặc hàm đọc/ghi Excel trong ui/core/.
"""

import re
import unicodedata

import streamlit as st

from core import nap_lai                     # TRƯỚC mọi import core/scripts khác: file đổi → gỡ module cũ, import bên dưới lấy bản mới
_code_doi = nap_lai.kiem_tra()

from core import paths, thong_bao  # noqa: E402
from core.runner import get_runner  # noqa: E402

config = paths.config
import da_lam  # noqa: E402  (scripts/ đã vào sys.path qua core.paths)
CA_XA = '(cả xã)'

# Thanh bên luôn thu gọn khi mở / tải lại trang (04/11/2026, người dùng yêu cầu — trước: chưa có địa bàn thì mở sẵn); thu gọn thì còn
# dải biểu tượng trang (CSS bên dưới). Streamlit nhớ lần thu/mở gần nhất trong localStorage["stSidebarCollapsed-…"] và ưu tiên nó hơn
# initial_sidebar_state → THU_GON_JS bên dưới.
st.set_page_config(page_title=f'GTDD — {paths.ten_hien_dia_ban()}' if config.DIA_BAN else 'GTDD', page_icon='🗂️', layout='wide',
                   initial_sidebar_state='collapsed')
from core import khoa_giao_dien  # noqa: E402
if khoa_giao_dien.dang_giu(config.DATA_ROOT):    # máy chủ giao diện mới (FastAPI) đang chạy trên cùng data/: không chạy song song
    st.error(khoa_giao_dien.CAU)
    st.stop()
# Streamlit thu gọn = section[data-collapsed=true] trượt hẳn ra ngoài (translateX, rộng 0). Giữ lại dải 60px: nút » mở thanh bên ở trên
# cùng rồi biểu tượng trang, rê chuột hiện tên trang (bản chỉ Rà soát OCR không có danh sách trang: dải chỉ có »). Dải nằm dưới header
# (z 999990) — nút » thuộc header, đặt cố định vào giữa dải (03/11/2026; trước nằm ngoài dải, đầu vùng trang).
# Header của Streamlit nền trắng cao 60 px đè lên hàng đầu trang có đệm trên nhỏ (nhãn Phiên / Bảng rà soát… của Rà soát OCR bị che):
# trong suốt, không nhận chuột trừ nút » và ô Running/Stop (thanh công cụ con tự bật lại chuột nên tắt cho mọi phần tử con); đệm trang
# mặc định (6rem trên, 5rem hai bên) bớt cho trang có thêm chỗ.
# Trong <style> không viết dấu nhỏ hơn liền chữ, '/' hay '!' (kể cả trong chú thích): DOMPurify của frontend gỡ cả thẻ style, CSS
# không vào trang (lỗi 25–29/10/2026, rà soát T6-101; test_rs_giao_dien.py::TestC4aChayBuoc canh).
# Nút mở / thu thanh bên (10/11/2026, người dùng gửi ảnh mẫu: "đổi mũi tên thành icon kiểu này"): hai mũi tên kép » « của Streamlit
# (chữ ligature keyboard_double_arrow_right / _left trong stIconMaterial) ẩn bằng font-size 0, vẽ thay bằng CSS biểu tượng thanh bên —
# khung chữ nhật bo góc 20 × 16 px có một vạch dọc ngắn sát mép trái (::after), cùng màu chữ của nút. Chú thích khác còn ghi » / « là
# nói hai nút này.
# Thanh bên mở gọn để KHÔNG PHẢI CUỘN (10/11/2026, người dùng: "sidebar phải kéo xuống, cho nó gọn lại không cần kéo nữa" — ở cửa sổ cao
# 900 px nội dung dài 1061 px): mục trang đệm 3 px (cao 34 px thay 40), tiêu đề mục đệm 8 / 2 px (31 px thay 39), đường kẻ đệm 8 px, vùng
# Địa bàn đệm 8 px trên / 12 px dưới (Streamlit để 24 / 96 px) và khe giữa các ô 8 px → còn khoảng 855 px. Chỉ áp khi thanh bên mở.
# Thanh bên mở kiểu ChatGPT (03/11/2026): đầu thanh bên (stSidebarHeader — ô logo trống + nút «, cao 60 px + lề 16 px) nổi ở góc phải
# trên, không chiếm chỗ, danh sách trang bắt đầu sát đầu (đệm 12 px; tiêu đề mục chừa 36 px bên phải cho nút «); nền xám nhạt, tiêu đề mục
# chữ nhỏ xám, mục trang bo góc 8 px (rê chuột / trang đang mở nền xám),
# biểu tượng Material nét mảnh (FILL 0, wght 300) màu xám đậm; nhãn ô chọn ở phần dưới cùng cỡ với tiêu đề mục, ô chọn nền trắng viền xám.
# Thanh bước của trang Chạy bước (key excel_stage_sel / ocr_stage_sel) cao 44 px, chữ 15 px, biểu tượng trạng thái 20 px (03/11/2026).
# Thanh bước kiểu ChatGPT (04/11/2026): rãnh xám #f4f4f4 bo tròn hẳn, các bước không viền; bước đang chọn là viên trắng có bóng nhẹ.
# Nút ▶ Chạy của trang Chạy bước (key excel_chay / ocr_chay): viên đen theo theme, cao 40 px, đệm ngang 22 px (04/11/2026).
# Hàng bộ của khối File bản đồ (key hang_bo_dgn, trang Bản đồ): nút biểu tượng ＋ / ⚙ / ? (popover) bỏ mũi tên ▾, cao 40 px bằng ô chọn
# (04/11/2026). Đặt ở đây, không st.html trong trang: st.html chỉ có style nằm cùng vùng với toast nên lượt vẽ sau "Đã lưu thửa …" sẽ đè toast.
# Khối "Địa bàn làm việc" ở thanh bên (key khoi_dia_ban, 05/11/2026 — trước: nút ＋ / ✎ đứng lệch cạnh ô chọn, ? lơ lửng cạnh nhãn,
# chú thích nổi "Thêm địa bàn" che nhãn): tiêu đề đậm 13 px có biểu tượng; ba ô chọn không nút ?. Làm lại 09/11/2026 (thanh bên hẹp
# ~280 px: nút ghim position absolute / margin âm đè lên nhãn và dòng Mã xã): ô Phường / xã và ô Thôn / TDP mỗi ô một hàng ngang
# (container o_xa / o_thon, horizontal, canh đáy) gồm ô chọn giãn hết chỗ + nút chữ tertiary cao bằng ô ("Thêm" ＋ / "Danh sách" ✎, viên
# thuốc, rê chuột nền xám); dưới ô Phường / xã một dòng phụ (container o_khai_bao) "Mã xã: … · Đã làm: …" + nút bánh răng (popover
# dia_ban_khai_bao) chứa hai nút mở hộp Mã xã / Danh sách đã làm. Không CSS định vị — không chồng chữ ở mọi bề rộng thanh bên.
# Gợi ý chữ Anh của Streamlit trong ô nhập (InputInstructions: "Press Enter to apply" / "Press Enter to submit form") ẩn mọi trang —
# đè lên chữ trong ô hẹp (03/11/2026, người dùng yêu cầu); Enter vẫn nhận giá trị / gửi form như cũ.
# Toast kiểu sonner (10/11/2026, người dùng: "fix luôn cả cái toast noti, đang quá xấu, tìm repo nào có sẵn thì dùng không thì sửa lại" —
# đã rà PyPI: không thư viện Streamlit nào cho toast nổi đẹp hơn mà chạy không cần Internet / không nằm trong iframe, nên vẫn là st.toast,
# chỉ viết lại CSS theo thẻ mặc định của sonner — toast của shadcn/ui): thẻ trắng rộng 356 px, viền 1 px #ececec, bo 12 px, bóng
# 0 4px 12px 10 %, chữ đen 13,5 px đậm vừa, biểu tượng Material nét đen 18 px (font biểu tượng Streamlit kèm không có trục FILL nên không có bản đặc
# như sonner — đã thử trên trình duyệt), nút × xám. Vẫn sát góc
# trên phải cách mép 14 px (03/11/2026, người dùng yêu cầu toast nằm sát góc trên; bản 03/11 là nền tối #2f2f2f chữ trắng kiểu ChatGPT).
# Biểu tượng, chữ và nút × thẳng tâm một hàng (người dùng: "sao toast icon với message text nằm lệch nhau"): khối chữ của toast là
# stMarkdownContainer có lề dưới âm 16 px để bù lề của đoạn văn — ở đây đoạn văn lề 0 nên khối chỉ còn cao 4 px, chữ tụt xuống 8 px; ô
# biểu tượng lại có lề trên 4 px và nút × bám mép trên. Sửa: bỏ lề âm, bỏ lề ô biểu tượng, hàng nội dung và nút × canh giữa.
st.html("""<style>
header[data-testid="stHeader"] { background: transparent; }
header[data-testid="stHeader"], header[data-testid="stHeader"] * { pointer-events: none; }
header[data-testid="stHeader"] :is([data-testid="stExpandSidebarButton"], [data-testid="stStatusWidget"]),
header[data-testid="stHeader"] :is([data-testid="stExpandSidebarButton"], [data-testid="stStatusWidget"]) * { pointer-events: auto; }
[data-testid="stExpandSidebarButton"] { position: fixed; top: 16px; left: 16px; }
:is([data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"]) [data-testid="stIconMaterial"] { font-size: 0; position: relative;
    box-sizing: border-box; width: 20px; height: 16px; margin: 4px 2px; border: 1.8px solid currentColor; border-radius: 5px; }
:is([data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"]) [data-testid="stIconMaterial"]::after { content: "";
    position: absolute; left: 3.5px; top: 3px; bottom: 3px; width: 1.8px; border-radius: 1px; background: currentColor; }
[data-testid="stMainBlockContainer"] { padding: 1.5rem 1.5rem 2rem; }
section[data-testid="stSidebar"][data-collapsed="true"] { transform: none !important; width: 60px !important; min-width: 60px !important;
    max-width: 60px !important; z-index: 999989; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"] { overflow: visible; padding: 60px 8px 0; }
section[data-testid="stSidebar"][data-collapsed="true"] :is([data-testid="stSidebarHeader"], [data-testid="stSidebarNavSeparator"],
    [data-testid="stSidebarUserContent"]) { display: none; }
/* tiêu đề mục luồng (thẻ header data-testid="stNavSectionHeader") ẩn khi thu gọn để dải 60 px chỉ còn biểu tượng trang */
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stNavSectionHeader"] { display: none; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNav"] { padding: 0; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"] { position: relative; justify-content: center; padding: 8px 0; gap: 0; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"] > span:first-child { width: auto; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] { font-size: 20px; width: auto; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"] > span:last-child { display: none; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"]:hover > span:last-child {
    display: block; position: absolute; left: calc(100% + 10px); top: 50%; transform: translateY(-50%); padding: 4px 10px;
    border-radius: 6px; background: #1f2937; white-space: nowrap; pointer-events: none; z-index: 1; }
section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarNavLink"]:hover > span:last-child p { color: #fff; }
section[data-testid="stSidebar"] { background: #f9f9f9; border-right: 1px solid #ececec; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarContent"] { padding-top: 12px; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarHeader"] { position: absolute; top: 6px; right: 6px;
    height: auto; margin: 0; z-index: 2; }
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] { padding-right: 36px; }
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] { padding-top: 4px; }
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] { padding: 14px 10px 4px; min-height: 0; }
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] p { font-size: 12px; font-weight: 500; color: #8f8f8f; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] { gap: 10px; padding: 6px 10px; margin: 1px 0; border-radius: 8px;
    background: transparent; min-height: 0; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover { background: #ececec; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] { background: #e6e6e6; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] p { font-size: 14px; color: #0d0d0d; font-weight: 400; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] p { font-weight: 500; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] { font-size: 18px; color: #5d5d5d;
    font-variation-settings: 'FILL' 0, 'wght' 300, 'GRAD' 0, 'opsz' 20; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] { color: #0d0d0d; }
section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"] { border-color: #ececec; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stNavSectionHeader"] { padding: 8px 10px 2px; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarNavLink"] { padding: 3px 10px; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarNavSeparator"] { padding-top: 8px; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarUserContent"] { padding: 8px 0 12px; }
section[data-testid="stSidebar"]:not([data-collapsed="true"]) .st-key-khoi_dia_ban { gap: 8px; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stWidgetLabel"] p { font-size: 12px; font-weight: 500;
    color: #8f8f8f; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-baseweb="select"] > div { background: #fff;
    border-color: #e5e5e5; }
.st-key-khoi_dia_ban { gap: 12px; }
.st-key-khoi_dia_ban > [data-testid="stElementContainer"]:first-child [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
.st-key-khoi_dia_ban > [data-testid="stElementContainer"]:first-child p { font-size: 13px; font-weight: 600; color: #0d0d0d; margin: 0; }
.st-key-khoi_dia_ban > [data-testid="stElementContainer"]:first-child [data-testid="stIconMaterial"] { font-size: 16px; color: #5d5d5d;
    vertical-align: -3px; font-variation-settings: 'FILL' 0, 'wght' 300; }
:is(.st-key-o_xa, .st-key-o_thon) > [data-testid="stElementContainer"]:first-child { flex: 1 1 0; min-width: 0; }
:is(.st-key-dia_ban_them, .st-key-thon_mo) button { min-height: 40px; height: 40px; padding: 0 12px 0 8px; border-radius: 999px;
    color: #5d5d5d; gap: 2px; white-space: nowrap; }
:is(.st-key-dia_ban_them, .st-key-thon_mo) button p { font-size: 13px; }
:is(.st-key-dia_ban_them, .st-key-thon_mo) [data-testid="stIconMaterial"] { font-size: 17px; }
:is(.st-key-dia_ban_them, .st-key-thon_mo) button:hover { background: #ececec; color: #0d0d0d; }
.st-key-o_khai_bao { margin-top: -8px; gap: 4px; }
.st-key-o_khai_bao > [data-testid="stElementContainer"]:first-child { flex: 1 1 0; min-width: 0; }
.st-key-o_khai_bao [data-testid="stCaptionContainer"] { overflow: hidden; }
.st-key-o_khai_bao [data-testid="stCaptionContainer"] p { font-size: 12px; color: #8f8f8f; margin: 0; white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; }
.st-key-dia_ban_khai_bao [data-testid="stPopoverButton"] { min-height: 0; height: 24px; width: 28px; padding: 0; border-radius: 999px;
    color: #5d5d5d; justify-content: center; }
.st-key-dia_ban_khai_bao [data-testid="stPopoverButton"] div[aria-hidden="true"] { display: none; }
.st-key-dia_ban_khai_bao [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] { font-size: 16px; }
.st-key-dia_ban_khai_bao [data-testid="stPopoverButton"]:hover { background: #ececec; color: #0d0d0d; }
:is(.st-key-ma_xa_mo, .st-key-da_lam_mo) button { color: #0d0d0d; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] div:has(> button) { background: #f4f4f4;
    border-radius: 999px; padding: 4px; gap: 4px; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] button { min-height: 40px; border: none;
    border-radius: 999px; background: transparent; color: #5d5d5d; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] button:hover { background: #ececec; color: #0d0d0d; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] button[aria-checked="true"] { background: #fff;
    color: #0d0d0d; box-shadow: 0 1px 3px rgba(0, 0, 0, .12); }
[data-testid="InputInstructions"] { display: none; }
[data-testid="stToastContainer"] { top: 14px; right: 16px; left: auto; bottom: auto; width: auto; max-width: min(420px, 92vw); }
[data-testid="stToast"] { background: #fff; color: #0d0d0d; border: 1px solid #ececec; border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, .1);
    padding: 12px 12px 12px 14px; min-height: 0; width: 356px; max-width: 92vw; gap: 10px; align-items: center; }
[data-testid="stToast"] > div:first-child { align-items: center; }
[data-testid="stToast"] span:has(> [data-testid="stToastDynamicIcon"]) { margin: 0; }
[data-testid="stToast"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[data-testid="stToast"] [data-testid="stToastText"] p { color: #0d0d0d; font-size: 13.5px; font-weight: 500; line-height: 1.5; margin: 0; }
[data-testid="stToast"] [data-testid="stToastDynamicIcon"] { color: #0d0d0d; font-size: 18px; font-variation-settings: 'FILL' 0, 'wght' 400; }
[data-testid="stToast"] button { color: #b4b4b4; align-self: center; margin: 0; }
[data-testid="stToast"] button:hover { color: #0d0d0d; background: transparent; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] button p { font-size: 15px; }
:is(.st-key-excel_stage_sel, .st-key-ocr_stage_sel) [data-testid="stButtonGroup"] [data-testid="stIconMaterial"] { font-size: 20px; }
:is(.st-key-excel_chay, .st-key-ocr_chay) button { min-height: 40px; padding: 8px 22px; font-weight: 500; }
.st-key-hang_bo_dgn [data-testid="stPopoverButton"] div[aria-hidden="true"] { display: none; }
.st-key-hang_bo_dgn :is([data-testid="stPopoverButton"], [data-testid="stBaseButton-secondary"], [data-testid="stBaseLinkButton-secondary"]) {
    min-height: 40px; min-width: 40px; padding: 4px 10px; }
.st-key-thanh_ben_js { display: none; }
</style>""")
# Chạy một lần mỗi lần tải trang (cờ window — chuyển trang trong app không tải lại nên giữ lựa chọn của người dùng): ghi "đã thu" vào
# mọi khóa stSidebarCollapsed-… ngay và lúc rời trang (pagehide) để lần tải sau frontend đọc ra thu gọn ngay, không nháy; thanh bên vẫn
# đang mở (khóa cũ là "mở") thì bấm nút « của Streamlit. Khối chứa ẩn bằng CSS (.st-key-thanh_ben_js) — script vẫn chạy.
# Script st.html qua DOMPurify: có "<" dính liền chữ/số/"/"/"!" (vd. i<n, n<40) là cả thẻ <script> bị xóa, không chạy, không báo lỗi
# (04/11/2026: bản đầu dính lỗi này nên thanh bên vẫn mở) — không viết "<" như thế trong script (test_ui_pages kiểm).
THU_GON_JS = """<script>(function(){
 if(window.__gtddThuGon) return; window.__gtddThuGon=true;
 const P='stSidebarCollapsed-';
 const ghi=()=>{try{const ks=[P, ...Object.keys(localStorage).filter(k=>k.startsWith(P))];
   ks.forEach(k=>localStorage.setItem(k,'true'));}catch(e){}};
 ghi(); window.addEventListener('pagehide',ghi);
 let n=40; const thu=()=>{const s=document.querySelector('section[data-testid=stSidebar]');
   if(s&&s.getAttribute('data-collapsed')==='true') return;
   const b=s&&document.querySelector('[data-testid=stSidebarCollapseButton] button'); if(b){b.click(); return;}
   if(--n) setTimeout(thu,50);};
 thu();
})();</script>"""
with st.container(key='thanh_ben_js'):
    st.html(THU_GON_JS, unsafe_allow_javascript=True)
if _code_doi:
    st.cache_data.clear()                     # kết quả cache tính bằng code cũ
    st.toast('Đã cập nhật giao diện bản mới', icon=':material/autorenew:')       # không liệt kê file code (người dùng chốt 03/11/2026)

# Biểu tượng trang ở thanh bên: Material Symbols đơn sắc nét mảnh kiểu ChatGPT (03/11/2026, người dùng yêu cầu; trước là emoji 📊 📒 🗺️ …).
ICON = {'excel': ':material/table_chart:', 'so_theo_doi': ':material/menu_book:', 'ban_do': ':material/map:',
        'bao_cao_ngay': ':material/bar_chart:', 'ocr': ':material/document_scanner:', 'ra_soat': ':material/fact_check:',
        'quan_tri': ':material/admin_panel_settings:', 'hoi_dap': ':material/help:', 'tien_do': ':material/monitoring:',
        'tiep_nhan': ':material/photo_camera:', 'doi_ten': ':material/drive_file_rename_outline:',
        'nhap_don': ':material/edit_document:'}

# Thanh bên gom trang theo luồng (dict = mục có tiêu đề; mục khóa '' không vẽ tiêu đề nhưng bị Streamlit xếp lên ĐẦU, nên Hỏi đáp
# đặt dưới mục "Tài liệu" để đứng cuối); expanded=True để không gập thành "View more".
# url của trang suy từ tên file bỏ số đầu (1_luong_excel.py → luong_excel; trang mặc định có url rỗng) — link markdown trong trang dựa vào đó.
pages = {
    'Tổng quan': [st.Page('views/9_tien_do.py', title='Tiến độ', icon=ICON['tien_do'])],      # tiến độ mọi địa bàn (07/11/2026)
    'Luồng Excel đất đai': [
        st.Page('views/1_luong_excel.py', title='Chạy bước Excel', icon=ICON['excel'], default=True),
        st.Page('views/4_so_theo_doi.py', title='Sổ theo dõi', icon=ICON['so_theo_doi']),
        st.Page('views/5_ban_do.py', title='Bản đồ', icon=ICON['ban_do']),
        st.Page('views/7_bao_cao_ngay.py', title='Báo cáo ngày', icon=ICON['bao_cao_ngay']),
    ],
    'Luồng hồ sơ quét (OCR)': [
        st.Page('views/12_nhap_don.py', title='Nhập đơn đăng ký', icon=ICON['nhap_don']),     # gõ rồi in đơn ĐKĐĐ cho dân ký (10/11/2026)
        st.Page('views/10_tiep_nhan.py', title='Tiếp nhận hồ sơ', icon=ICON['tiep_nhan']),   # điện thoại chụp → máy chủ LAN (09/11/2026)
        st.Page('views/11_doi_ten_gcn.py', title='Đổi tên theo mã GCN', icon=ICON['doi_ten']),   # thí điểm 10/11/2026
        st.Page('views/2_luong_ocr.py', title='Chạy bước OCR', icon=ICON['ocr']),
        st.Page('views/3_ra_soat_ocr.py', title='Rà soát OCR', icon=ICON['ra_soat']),
    ],
}
if paths.tren_kho() and not config.BAN_PHAT_HANH:  # chế độ kho: trang quản trị (chỉ máy quản trị dùng được, máy khác thấy lời
    pages['Quản trị'] = [st.Page('views/8_quan_tri_kho.py', title='Quản trị kho', icon=ICON['quan_tri'])]   # nhắc); bản đóng gói không có trang
pages['Tài liệu'] = [st.Page('views/6_huong_dan.py', title='Hỏi đáp', icon=ICON['hoi_dap'])]   # tên file giữ: url huong_dan (link cũ / đánh dấu)
if config.CHI_RA_SOAT:      # bản chỉ Rà soát OCR (dong_goi --chi-ra-soat): một trang nên Streamlit không vẽ danh sách trang
    pages = [st.Page('views/3_ra_soat_ocr.py', title='Rà soát OCR', icon=ICON['ra_soat'], default=True)]
if config.CHI_DOI_TEN:      # bản chỉ Đổi tên theo mã GCN (dong_goi --chi-doi-ten): một trang, không cần địa bàn
    pages = [st.Page('views/11_doi_ten_gcn.py', title='Đổi tên theo mã GCN', icon=ICON['doi_ten'], default=True)]
nav = st.navigation(pages, expanded=True)

runner = get_runner()


def _trang_thai_chay():
    status = runner.status()
    if status['running']:
        st.warning(f'Đang chạy: {status["label"]} ({status["elapsed"]})')
    elif status['label']:
        st.caption(f'Việc gần nhất: {status["label"]} — {"xong" if status["returncode"] == 0 else "dừng / có lỗi"}')
        if status['label'] == 'Đọc bản đồ' and nav.title != 'Bản đồ':
            _bao_doc_xong(status)


def _bao_doc_xong(status):
    """Đọc bản đồ xong lúc đang ở trang khác: thông báo nổi một lần và khối nhắc ở thanh bên kèm link sang trang Bản đồ, tới khi trang
    Bản đồ hiện kết quả (đặt doc_xong_da_xem). Việc xong quá 30 phút trước (mở app lại sau) thì thôi nhắc."""
    from datetime import datetime, timedelta
    n = runner.finished_count()
    if st.session_state.get('doc_xong_da_xem') == n or not runner.ended_at or datetime.now() - runner.ended_at > timedelta(minutes=30):
        return
    from core import ban_do as BD
    cau, muc = BD.tom_tat_ket_qua(BD.ket_qua_doc(runner.tail(5000)), status['returncode'], kho=paths.tren_kho())
    if st.session_state.get('doc_xong_toast') != n:
        st.toast(f'Đọc bản đồ xong — {cau}', icon=':material/check_circle:' if muc == 'success' else ':material/error:')
        st.session_state['doc_xong_toast'] = n
    (st.success if muc == 'success' else st.warning)(f'Đọc bản đồ xong: {cau}')
    st.page_link('views/5_ban_do.py', label='Xem kết quả ở trang Bản đồ', icon=ICON['ban_do'])


# Đang chạy việc thì khối trạng thái tự làm mới 3 giây/lần (fragment); rảnh thì vẽ một lần như thường
_trang_thai_tu_cap_nhat = st.fragment(run_every='3s')(_trang_thai_chay)


# Hai ô ở thanh bên có key ('dia_ban_chon', 'tdp_chon') nên Streamlit giữ lựa chọn cũ qua các lượt và bỏ qua `index`. Khi địa bàn /
# TDP đổi bằng code (nút Tạo địa bàn, đổi địa bàn kéo theo TDP) thì ô vẫn hiện giá trị cũ, và nhánh "ô ≠ đang làm" bên dưới sẽ đổi
# NGƯỢC về giá trị cũ (lỗi 25/10/2026: bấm Tạo địa bàn xong vẫn ở địa bàn cũ). Cách làm: gán st.session_state[key] TRƯỚC khi vẽ ô
# trong lượt (Streamlit chỉ cấm gán sau khi ô đã vẽ) mỗi khi giá trị "đang làm" đổi so với lúc vẽ ô lần trước; không truyền index.


COT_THON = 'Thôn / TDP'
COT_TO = 'Tờ bản đồ'      # tờ BĐĐC của thôn (thon.json "to_ban_do", 09/11/2026) — trang Tiến độ thống kê còn quy chủ / thu hồ sơ theo thôn, tờ


@st.dialog('Danh sách thôn / TDP', icon=':material/edit:')
def _hop_sua_thon():
    """Hộp thoại mở từ nút "Danh sách" (✎) ở ô Thôn / TDP: bảng mỗi dòng một thôn (thêm dòng ở cuối, chọn dòng rồi bấm thùng rác để
    bỏ, bấm đúp ô để đổi tên; cột Hồ sơ chỉ đọc — paths.so_ho_so_thon) và nút gợi ý (paths.goi_y_thon) → data/<tỉnh>/<xã>/thon.json
    (config.luu_thon — tạo sẵn dau_vao/ho_so_quet/<thôn>/). Bỏ / đổi tên thôn đã có hồ sơ thì báo trước: thư mục và phiên OCR của tên
    cũ giữ nguyên. Xóa hết các dòng = bỏ danh sách, ô quay về theo phiên Bước 1. Trước 05/11/2026 là ô dán văn bản mỗi dòng một thôn.
    Cột Tờ bản đồ (09/11/2026): ô chọn nhiều (MultiselectColumn) từ các tờ đã đọc của mọi bộ bản đồ (paths.list_to_dia_ban) + tờ đã
    khai; gõ số rồi Enter để thêm tờ chưa có trong bộ (accept_new_options, "234-236" = dãy — doc_day_to đọc như chuỗi). Trước đó là ô
    chữ gõ tay "232, 234-236"."""
    import pandas as pd
    goc = paths.list_thon()
    so_hs = {t: paths.so_ho_so_thon(t) for t in goc}
    to_thon = config.doc_to_thon()
    to_chon = paths.sap_xep_to(set(paths.list_to_dia_ban()) | {t for ds in to_thon.values() for t in ds})
    st.caption('Mỗi thôn là một đơn vị OCR: hồ sơ quét để ở `dau_vao/ho_so_quet/<thôn>/`, mỗi thôn một phiên OCR. Thêm ở dòng cuối '
               'bảng, bấm đúp để đổi tên, tích ô đầu dòng rồi bấm thùng rác để bỏ. Cột Tờ bản đồ: bấm ô rồi chọn các tờ BĐĐC của thôn '
               'trong danh sách tờ đã đọc ở trang Bản đồ (tờ chưa có: gõ số rồi Enter, dãy ghi `234-236`) — trang Tiến độ thống kê '
               'còn quy chủ / thu hồ sơ theo thôn và tờ.')
    bang = st.data_editor(
        pd.DataFrame({COT_THON: pd.Series(goc, dtype=object), COT_TO: pd.Series([list(to_thon.get(t, [])) for t in goc], dtype=object),
                      'Hồ sơ': pd.Series([so_hs[t] for t in goc], dtype='Int64')}),
        key='thon_bang', num_rows='dynamic',
        hide_index=True, width='stretch',
        column_config={COT_THON: st.column_config.TextColumn(COT_THON, required=True, width=180),
                       COT_TO: st.column_config.MultiselectColumn(COT_TO, options=to_chon, accept_new_options=True, width=200,
                                                                  help='Các tờ bản đồ của thôn — chọn trong danh sách tờ đã đọc; tờ '
                                                                       'chưa có thì gõ số rồi Enter (dãy liền ghi 234-236).'),
                       'Hồ sơ': st.column_config.NumberColumn('Hồ sơ', disabled=True, width=70, default=0,
                                                              help='Số hồ sơ đã có trong thư mục của thôn')})
    goi_y = paths.goi_y_thon()
    them = st.pills('Gợi ý — bấm để thêm', goi_y, selection_mode='multi', key='thon_goi_y') if goi_y else []
    ten, to_moi, loi_to = [], {}, []
    for _, d in bang.iterrows():
        x = d[COT_THON]
        if not (isinstance(x, str) and x.strip()):
            continue
        t = config.ten_don_vi(x)
        ten.append(t)
        try:
            to_moi[t] = config.doc_day_to(d.get(COT_TO))
        except ValueError as e:
            loi_to.append(f'"{t}" — {COT_TO}: {e}')
    ten += list(them or [])
    loi = [f'"{t}": {e}' for t in ten if (e := config.loi_don_vi(t))] + loi_to
    con = {config.chuan_tdp(t) for t in ten}
    trung = [t for i, t in enumerate(ten) if config.chuan_tdp(t) in {config.chuan_tdp(x) for x in ten[:i]}]
    for x in loi:
        st.error(x)
    if trung:
        st.warning('Trùng tên (chỉ giữ một): ' + ', '.join(dict.fromkeys(trung)))
    for t in goc:
        if config.chuan_tdp(t) not in con and so_hs[t]:
            st.warning(f'Bỏ / đổi tên "{t}": {so_hs[t]} hồ sơ trong `dau_vao/ho_so_quet/{t}/` và phiên OCR của thôn vẫn giữ nguyên, '
                       'chỉ không còn trong ô Thôn / TDP.')
    o_luu, o_huy = st.columns(2)
    if o_luu.button('Lưu', key='thon_luu', type='primary', width='stretch', disabled=bool(loi) or runner.is_running()):
        config.luu_thon(ten, to_ban_do=to_moi)
        st.rerun()
    if o_huy.button('Hủy', key='thon_huy', width='stretch'):
        st.rerun()


def _chon_tdp():
    """Ô Thôn / TDP (profile): đơn vị OCR và phạm vi làm việc cho Bản đồ / Sổ theo dõi — thửa của đợt Bước 1 thuộc TDP đó; '' = cả xã.
    Có thon.json (paths.list_thon, người dùng chốt 02/11/2026) thì danh sách là các thôn trong file, không thì các TDP có phiên Bước 1.
    Lưu theo địa bàn trong data/cau_hinh.json."""
    tdp_ds = paths.list_thon() or list(paths.list_tdp())
    hien = paths.tdp_hien()
    ds = [CA_XA] + tdp_ds + ([hien] if hien and hien not in tdp_ds else [])
    # TDP lưu chung mọi tab (data/cau_hinh.json) và là đơn vị OCR: khác TDP lượt trước của tab này mà không do tab này đổi
    # (tdp_tu_doi, đặt ngay trước luu_tdp) → tab khác vừa đổi: theo TDP mới, báo, st.rerun() bỏ cú bấm của lượt này (vẽ cho TDP cũ) —
    # không ghi ngược TDP cũ vào cấu hình (rà soát RV-11; như địa bàn ở _dia_ban_doi_o_tab_khac)
    ve_cuoi, tu_doi = st.session_state.get('tdp_ve_cuoi'), st.session_state.pop('tdp_tu_doi', None)
    if (st.session_state.get('tdp_chon_cua') == config.DIA_BAN and ve_cuoi is not None
            and config.chuan_tdp(ve_cuoi) != config.chuan_tdp(hien)
            and (tu_doi is None or config.chuan_tdp(tu_doi) != config.chuan_tdp(hien))):
        st.session_state['tdp_chon'] = hien if hien in ds else CA_XA
        st.session_state['tdp_ve_cuoi'] = hien
        st.session_state['tdp_bao_doi'] = (ve_cuoi, hien)
        st.rerun()
    st.session_state['tdp_ve_cuoi'] = hien
    if st.session_state.get('tdp_chon_cua') != config.DIA_BAN or st.session_state.get('tdp_chon') not in ds:
        st.session_state['tdp_chon'] = hien if hien in ds else CA_XA        # địa bàn vừa đổi / lần đầu / TDP biến mất → theo cấu hình
    st.session_state['tdp_chon_cua'] = config.DIA_BAN
    with st.container(key='o_thon', horizontal=True, vertical_alignment='bottom', wrap=False):   # ô chọn + nút ✎ Danh sách một hàng
        chon = st.selectbox('Thôn / TDP', ds, key='tdp_chon', disabled=runner.is_running())
        sua = st.button('Danh sách', icon=':material/edit:', key='thon_mo', type='tertiary', width='content',
                        disabled=runner.is_running())
    if sua:
        _hop_sua_thon()
    # So bằng khóa chuan_tdp và lưu dạng NFC: tên chọn và tên đã lưu chỉ khác cách gõ dấu / hoa thường thì không lưu lại — trước
    # 28/10/2026 TDP dạng NFD trong phan_loai.json làm "chọn ≠ đã lưu" mãi → st.rerun() vô hạn
    moi = '' if chon == CA_XA else config.nfc(chon)
    if config.chuan_tdp(moi) != config.chuan_tdp(hien):
        st.session_state['tdp_tu_doi'] = moi
        config.luu_tdp(config.DIA_BAN, moi)     # không xóa nhớ đệm: khóa cache của các trang đã có TDP / địa bàn / ID + phiên bản
        st.rerun()                              # (trước 29/10/2026 st.cache_data.clear() toàn cục — mọi tab tải lại PHAN_LOAI_DAT, sổ)


KY_TU_TEN = ' .,-()'                            # ngoài chữ và số, tên tỉnh / phường chỉ nhận các ký tự này


def _ten_go(s):
    """Tên tỉnh / phường gõ trong hộp Thêm địa bàn → (tên NFC gọn dấu cách, hợp lệ?). Chỉ nhận chữ (có dấu), số và KY_TU_TEN: tên thành
    tên thư mục trên Drive và nằm trong yêu cầu gửi quản trị, nên không nhận nháy, $, `, ; … (an toàn nếu có lúc dán vào dòng lệnh)."""
    s = ' '.join(unicodedata.normalize('NFC', s or '').split())
    return s, all(c.isalnum() or c in KY_TU_TEN for c in s)


@st.dialog('Mã xã', icon=':material/edit:')
def _hop_ma_xa():
    """Hộp thoại mở từ nút ✎ Mã xã trong popover bánh răng ở dòng "Mã xã: … · Đã làm: …" dưới ô Phường / xã (05/11/2026): một ô mã đơn vị hành chính cấp xã (5 chữ số, giữ số 0
    đầu — Cẩm Lý 07519) → data/<tỉnh>/<xã>/dia_ban.json (config.luu_ma_xa). Máy dùng mã này điền cột B báo cáo BIEU 01 và đặt mã hồ sơ
    CHUACOGIAY_<mã xã>_<tờ>_<thửa> cho đơn đăng ký chưa có GCN. Chế độ kho cũng ghi file trên máy (như thon.json)."""
    hien = config.doc_ma_xa()
    st.caption('Mã đơn vị hành chính cấp xã sau sáp nhập, đúng 5 chữ số (Cẩm Lý `07519`). Máy điền vào cột B *Mã ĐVHC cấp xã* của báo cáo '
               'BIEU 01 và dùng đặt mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cho đơn đăng ký chưa có GCN.')
    if st.session_state.get('ma_xa_o_cua') != (config.DIA_BAN, hien):     # gán trước khi vẽ ô (chú thích ở _chon_tdp); mở lại hộp → mã đang có
        st.session_state['ma_xa_o'] = hien
        st.session_state['ma_xa_o_cua'] = (config.DIA_BAN, hien)
    ma = (st.text_input('Mã xã', key='ma_xa_o', placeholder='', max_chars=5) or '').strip()
    loi = config.loi_ma_xa(ma) if ma else ''
    if loi:
        st.error(loi)
    o_luu, o_huy = st.columns(2)
    if o_luu.button('Lưu', key='ma_xa_luu', type='primary', width='stretch', disabled=not ma or bool(loi) or runner.is_running()):
        try:
            config.luu_ma_xa(ma)
        except (ValueError, OSError) as e:
            st.error(thong_bao.cau_loi(e))
        else:
            st.rerun()
    if o_huy.button('Hủy', key='ma_xa_huy', width='stretch'):
        st.rerun()


@st.dialog('Danh sách đã làm', icon=':material/edit:')
def _hop_da_lam():
    """Hộp thoại mở từ nút ✎ Danh sách đã làm trong popover bánh răng dưới ô Phường / xã (07/11/2026): chọn file Excel trong dau_vao/excel/ (Biểu 1 — BIEU 01 của
    những hồ sơ GCN đã thu, đã nhập trước đây) + tên sheet → dia_ban.json "da_lam" (da_lam.luu_khai_bao). Hồ sơ có mã trong file: Bước 4
    không OCR, Bước 5 không xuất, trang Rà soát báo. "— không —" bỏ khai báo. Chỉ file trên máy (chế độ kho: dau_vao/excel/ của máy)."""
    kb = da_lam.doc_khai_bao() or {}
    d = config.INPUT_EXCEL
    ds = sorted(p.name for p in d.glob('*.xls*')) if d and d.exists() else []
    st.caption('Báo cáo BIEU 01 của những hồ sơ GCN **đã thu, đã nhập trước đây** (Biểu 1), đặt trong `dau_vao/excel/` của địa bàn. Hồ sơ '
               'có mã trong file này: Bước 4 không OCR, Bước 5 không xuất và không đánh dấu sổ, trang Rà soát báo. Chọn *— không —* để bỏ.')
    chon = ['— không —'] + ds
    hien = kb.get('file') if kb.get('file') in ds else '— không —'
    f = st.selectbox('File đã làm (trong dau_vao/excel/)', chon, index=chon.index(hien), key='da_lam_file')
    sheet = (st.text_input('Sheet', kb.get('sheet') or da_lam.SHEET_MAC_DINH, key='da_lam_sheet') or '').strip() or da_lam.SHEET_MAC_DINH
    dl = None
    if f != '— không —':
        try:
            dl = da_lam.doc_file(d / f, sheet)
        except da_lam.DaLamLoi as e:
            st.error(thong_bao.cau_loi(e))
        else:
            st.caption(f'Đọc được {len(dl)} mã GCN và {len(dl.to_thua)} thửa (tờ/thửa bản đồ địa chính) trong {dl.so_dong} dòng.')
    o_luu, o_huy = st.columns(2)
    if o_luu.button('Lưu', key='da_lam_luu', type='primary', width='stretch',
                    disabled=runner.is_running() or (f != '— không —' and dl is None)):
        try:
            da_lam.luu_khai_bao(None if f == '— không —' else f, sheet)
        except OSError as e:
            st.error(thong_bao.cau_loi(e))
        else:
            st.rerun()
    if o_huy.button('Hủy', key='da_lam_huy', width='stretch'):
        st.rerun()


@st.dialog('Thêm địa bàn', icon=':material/add_location_alt:')
def _hop_them_dia_ban(ds, tren_kho):
    """Hộp thoại mở từ nút ＋ Thêm cạnh ô Phường / xã. Máy: tạo data/<tinh>/<phuong>/dau_vao/ rồi chuyển sang; gõ tên một địa bàn đã có thì
    chuyển sang địa bàn đó và nhớ tên có dấu. Kho: máy quản trị (kho_ui.la_quan_tri) tạo luôn trên kho và chia sẻ cho các Gmail
    trong ô Chia sẻ cho; máy thành viên bấm Gửi yêu cầu cho quản trị (kho_ui.gui_yeu_cau_dia_ban — yêu cầu nằm trên kho, quản trị
    làm ở trang Quản trị kho), đã gửi rồi thì báo đang chờ; không gửi được (Gmail chưa được chia sẻ kho) thì ghi điều cần nhắn."""
    tinh, ok_tinh = _ten_go(st.text_input('Tỉnh / thành phố', placeholder='Bắc Ninh', key='dia_ban_tinh'))
    phuong, ok_phuong = _ten_go(st.text_input('Phường / xã', placeholder='Việt Yên', key='dia_ban_phuong'))
    ma_xa_moi = (st.text_input('Mã xã (5 chữ số, bỏ trống nếu chưa biết)', placeholder='', key='dia_ban_ma_xa', max_chars=5) or '').strip()
    if not (ok_tinh and ok_phuong):
        st.error('Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )')
    loi_ma = config.loi_ma_xa(ma_xa_moi) if ma_xa_moi else ''
    if loi_ma:
        st.error(loi_ma)
    du = ok_tinh and ok_phuong and not loi_ma and bool(config.chuan_hoa_ten(tinh) and config.chuan_hoa_ten(phuong))
    moi = f'{config.chuan_hoa_ten(tinh)}/{config.chuan_hoa_ten(phuong)}'
    co_san = du and moi in ds
    if tren_kho:
        from core import kho_ui, tien_trinh
        from kho.loi import KhoLoi
        if co_san:
            st.info('Địa bàn này đã có trong ô Địa bàn — chọn ở đó.')
        elif kho_ui.la_quan_tri():
            st.caption('Máy quản trị: tạo ngay trên kho bằng tài khoản kho, rồi cấp cho các Gmail dưới đây quyền sửa địa bàn và '
                       '`_he_thong`, xem `templates`, `chuan`.')
            chia = st.text_input('Chia sẻ cho Gmail', value=kho_ui.ket_noi()[0].ai.email, key='dia_ban_chia_se',
                                 help='Nhiều Gmail cách nhau dấu phẩy. App Google đang ở chế độ thử: Gmail mới phải có trong Test '
                                      'users (Google Auth Platform → Audience) mới đăng nhập được.')
            if du:
                st.caption(f'Sẽ tạo `{moi}` — tên trên Drive "{tinh}/{phuong}".')
            if st.button('Tạo trên kho', key='dia_ban_tao', type='primary', width='stretch', disabled=not du or runner.is_running()):
                try:
                    moi = kho_ui.tao_dia_ban(f'{tinh}/{phuong}', [e for e in re.split(r'[\s,;]+', chia) if e])
                except (KhoLoi, ValueError) as e:
                    st.error(thong_bao.cau_loi(e))
                else:
                    st.session_state['dia_ban_tu_doi'] = moi
                    config.dat_dia_ban(moi, root=config.DATA_ROOT, root_mau=config.MAU_ROOT, luu=True)
                    if ma_xa_moi:
                        config.luu_ma_xa(ma_xa_moi)       # file trên máy, như thon.json
                    st.rerun()
        else:
            email = kho_ui.ket_noi()[0].ai.email
            st.caption('Chế độ kho: địa bàn mới do quản trị tạo trên kho rồi chia sẻ cho Gmail của bạn, app không tự tạo — bấm gửi yêu '
                       'cầu, quản trị thấy ở trang Quản trị kho.')
            cho = next((y for y in kho_ui.yeu_cau_dia_ban_cua_toi() if y.get('ma') == moi), None) if du else None
            if cho:
                st.info(f'Đã gửi yêu cầu tạo "{cho.get("dia_ban")}" lúc {tien_trinh.gio_may(cho.get("luc"))} — đang chờ quản '
                        'trị. Làm xong thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút.')
            elif du:
                st.caption(f'Sẽ gửi quản trị yêu cầu tạo "{tinh}/{phuong}" và chia sẻ cho Gmail {email}.')
            if st.button('Gửi yêu cầu cho quản trị', key='dia_ban_gui', type='primary', width='stretch',
                         disabled=not du or cho is not None or runner.is_running()):
                try:
                    kho_ui.gui_yeu_cau_dia_ban(f'{tinh}/{phuong}')
                except (KhoLoi, ValueError) as e:
                    st.error(f'Không gửi được yêu cầu ({thong_bao.cau_loi(e)}) — nhắn quản trị tên địa bàn "{tinh}/{phuong}" và '
                             f'Gmail {email}.')
                else:
                    st.success(f'Đã gửi quản trị yêu cầu tạo "{tinh}/{phuong}" cho Gmail {email}. Quản trị tạo và chia sẻ xong thì '
                               'địa bàn hiện trong ô Địa bàn sau tối đa 1 phút.')
        return
    if du:
        st.caption(f'Đã có `data/{moi}/` — chuyển sang địa bàn này; tên vừa gõ sẽ hiện ở ô Địa bàn.' if co_san else
                   f'Thư mục sẽ tạo: `data/{moi}/` — chép thư mục phiên Bước 4 vào `data/{moi}/dot/`.' if config.CHI_RA_SOAT else
                   f'Thư mục sẽ tạo: `data/{moi}/dau_vao/` — nơi đặt Excel TDP, PDF quét, bản đồ .dgn.')
    o_tao, o_huy = st.columns(2)
    if o_tao.button('Chuyển sang' if co_san else 'Tạo địa bàn', key='dia_ban_tao', type='primary', width='stretch',
                    disabled=not du or runner.is_running()):
        moi = config.tao_dia_ban(tinh, phuong, root=config.DATA_ROOT, ma_xa=ma_xa_moi)
        st.session_state['dia_ban_tu_doi'] = moi
        config.dat_dia_ban(moi, root=config.DATA_ROOT, root_mau=config.MAU_ROOT, luu=True)
        st.rerun()
    if o_huy.button('Hủy', key='dia_ban_huy', width='stretch'):
        st.rerun()


def _chon_dia_ban(tren_kho=False):
    """Ô chọn địa bàn ở thanh bên (nhãn là tên có dấu — config.ten_co_dau: tên đã nhớ, không có thì bảng tên chuẩn) và nút ＋ Thêm cạnh ô mở hộp Thêm
    địa bàn: đổi là cập nhật config của tiến trình và ghi data/cau_hinh.json. Khóa khi đang chạy việc. Gốc cây data/ là config.DATA_ROOT
    (= thư mục dự án khi chạy thật; test trỏ sang thư mục tạm). Chế độ kho: danh sách là địa bàn Gmail đang đăng nhập được chia sẻ trên
    kho — liệt kê lỗi (mất mạng, hết hạn đăng nhập) thì báo đúng lỗi kho, không nói 'chưa được chia sẻ'. → False khi địa bàn đang làm
    không nằm trong danh sách địa bàn Gmail này được chia sẻ (đổi Gmail, quản trị vừa thu quyền): app chặn trang như chưa đăng nhập."""
    loi = ''
    if tren_kho:
        from core import kho_ui
        kho_ui.xoa_loi()                        # lỗi của lượt trước / trang khác không đọng lại thành nguyên nhân sai
        ds = [d for d, _, _ in kho_ui.ds_dia_ban()]
        loi = kho_ui.loi_gan_nhat()
    else:
        ds = config.liet_ke_dia_ban(config.DATA_ROOT)
    hien = config.DIA_BAN
    chua_chia_se = tren_kho and bool(hien) and hien not in ds and not loi
    if hien and hien not in ds:
        ds = [hien] + ds
    if ds:
        # Hai ô nối nhau (người dùng chốt 02/11/2026): Tỉnh / thành phố → Phường / xã; ô Phường / xã (dia_ban_chon) vẫn mang giá trị
        # 'tinh/xa' nhưng chỉ liệt kê địa bàn của tỉnh đang chọn. Đổi tỉnh → địa bàn đầu tiên của tỉnh đó.
        da_nho = config.ten_dia_ban(config.DATA_ROOT)
        ten = {d: config.ten_co_dau(d, da_nho) for d in ds}      # tên đã nhớ, không có thì bảng tên chuẩn (Bắc Ninh › Cẩm Lý)
        cac_tinh = list(dict.fromkeys(d.split('/')[0] for d in ds))
        ten_tinh = {t: next(ten[d][0] for d in ds if d.split('/')[0] == t) for t in cac_tinh}
        tinh_hien = (hien if hien in ds else ds[0]).split('/')[0]
        if st.session_state.get('tinh_chon') not in cac_tinh or st.session_state.get('dia_ban_chon_cua') != hien:
            st.session_state['tinh_chon'] = tinh_hien
        tinh = st.selectbox('Tỉnh / thành phố', cac_tinh, key='tinh_chon', disabled=runner.is_running(),
                            format_func=lambda t: ten_tinh.get(t, t))
        ds_xa = [d for d in ds if d.split('/')[0] == tinh]
        if st.session_state.get('dia_ban_chon') not in ds_xa or st.session_state.get('dia_ban_chon_cua') != hien:
            st.session_state['dia_ban_chon'] = hien if hien in ds_xa else ds_xa[0]   # vừa tạo địa bàn / lần đầu / đổi tỉnh → theo đang làm
        st.session_state['dia_ban_chon_cua'] = hien
        with st.container(key='o_xa', horizontal=True, vertical_alignment='bottom', wrap=False):   # ô chọn + nút ＋ Thêm một hàng
            chon = st.selectbox('Phường / xã', ds_xa, key='dia_ban_chon', disabled=runner.is_running(),
                                format_func=lambda d: ten[d][1])
            them = st.button('Thêm', icon=':material/add:', key='dia_ban_them', type='tertiary', width='content',
                             disabled=runner.is_running())
        # Dòng phụ: mã ĐVHC cấp xã (05/11/2026) · danh sách đã làm — Biểu 1 (07/11/2026) + nút bánh răng mở popover chứa hai nút
        # ✎ Mã xã / ✎ Danh sách đã làm (09/11/2026 — trước là hai dòng, mỗi dòng một nút Sửa, chồng nhau khi thanh bên hẹp)
        with st.container(key='o_khai_bao', horizontal=True, vertical_alignment='center', wrap=False):
            ma = config.doc_ma_xa() if hien and hien == chon else ''
            kb_dl = da_lam.doc_khai_bao() if hien and hien == chon else None
            st.caption((f'Mã xã: {ma}' if ma else 'Mã xã: chưa khai') + ' · ' + (f'Đã làm: {kb_dl["file"]}' if kb_dl else 'Đã làm: chưa khai'))
            with st.popover('', icon=':material/settings:', type='tertiary', key='dia_ban_khai_bao', width='content',
                            disabled=runner.is_running() or not hien):
                sua_ma = st.button('Mã xã', icon=':material/edit:', key='ma_xa_mo', type='tertiary', width='stretch')
                sua_dl = st.button('Danh sách đã làm', icon=':material/edit:', key='da_lam_mo', type='tertiary', width='stretch')
        if sua_ma:
            _hop_ma_xa()
        if sua_dl:
            _hop_da_lam()
        if loi:
            st.warning(f'Không đọc được danh sách địa bàn trên kho: {loi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm '
                       '"Đăng nhập lại".')
        elif chua_chia_se:
            st.warning(f'Gmail này chưa được chia sẻ địa bàn {hien} trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền.')
        if chon != hien:
            st.session_state['dia_ban_tu_doi'] = chon
            config.dat_dia_ban(chon, root=config.DATA_ROOT, root_mau=config.MAU_ROOT, luu=True)
            st.rerun()                          # nhớ đệm giữ nguyên: khóa đã có địa bàn (đường dẫn, ID file) — tab khác không mất đệm
    else:
        if loi:
            st.error(f'Không đọc được danh sách địa bàn trên kho: {loi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm '
                     '"Đăng nhập lại".')
        elif tren_kho:
            st.error('Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu cho quản trị, hoặc nhờ '
                     'quản trị cấp quyền.')
        else:
            st.info('Chưa có địa bàn nào — tạo địa bàn đầu tiên.')
        them = st.button('Thêm địa bàn', icon=':material/add:', key='dia_ban_them', type='primary', width='stretch',
                         disabled=runner.is_running())
    if them:
        _hop_them_dia_ban(ds, tren_kho)
    return not chua_chia_se


def _dia_ban_doi_o_tab_khac():
    """Địa bàn là biến của cả tiến trình (config.dat_dia_ban): mọi tab của một giao diện dùng chung. Lượt chạy thấy địa bàn khác lượt
    trước của tab này mà không do tab này đổi (dia_ban_tu_doi, đặt ngay trước dat_dia_ban) → tab khác vừa đổi: đặt ô Địa bàn theo
    địa bàn mới, nhớ cảnh báo rồi st.rerun() trước khi vẽ thanh bên / trang — cú bấm của lượt này (vẽ cho địa bàn cũ) bị bỏ, không chạy
    trên địa bàn mới. Lỗi 29/10/2026 (rà soát T5-101): 'Xóa hẳn bộ' ở tab cũ xóa bộ cùng mã của địa bàn tab kia vừa chọn."""
    cua, tu_doi = st.session_state.get('dia_ban_chon_cua'), st.session_state.pop('dia_ban_tu_doi', None)
    if cua is None or cua == config.DIA_BAN or tu_doi == config.DIA_BAN:
        return
    st.session_state['dia_ban_chon'] = st.session_state['dia_ban_chon_cua'] = config.DIA_BAN
    st.session_state['tinh_chon'] = config.DIA_BAN.split('/')[0]
    st.session_state['dia_ban_bao_doi'] = (cua, config.DIA_BAN)
    st.rerun()


from core import kho_ui  # noqa: E402

_dia_ban_doi_o_tab_khac()
_tren_kho = kho_ui.tren_kho()                   # KHO_BACKEND=drive: dữ liệu trên kho Drive chung, đăng nhập Gmail của mình
if _tren_kho:                                   # việc vừa xong: bỏ nhớ phần việc đó đổi TRƯỚC khi vẽ thanh bên — thanh bên và trang
    kho_ui.lam_moi_sau_viec(runner)             # cùng thấy danh sách mới ngay lượt này, không đọc thanh bên hai lần
_kho_ok = _dia_ban_ok = None
with st.sidebar:
    if _tren_kho:
        _kho_ok = kho_ui.ve_thanh_ben(runner)
    if _kho_ok is not False and not config.CHI_DOI_TEN:      # bản chỉ Đổi tên theo mã GCN không làm theo địa bàn
        with st.container(key='khoi_dia_ban'):  # tiêu đề như tiêu đề mục trang; nút Thêm / Danh sách cùng hàng ô chọn (CSS đầu file)
            st.markdown(':material/location_on: Địa bàn làm việc')
            _dia_ban_ok = _chon_dia_ban(_tren_kho)
            if config.DIA_BAN and not config.CHI_RA_SOAT:     # Rà soát OCR không lọc phiên theo tổ
                _chon_tdp()
    if runner.is_running():
        _trang_thai_tu_cap_nhat()
    else:
        _trang_thai_chay()
    if pb := paths.phien_ban_ma():              # bản mã đang chạy — sau git pull + khởi động lại, dòng này phải đổi
        st.caption(f'GTDD · phiên bản {pb}')

_doi = st.session_state.pop('dia_ban_bao_doi', None)
st.session_state['dia_ban_doi_luot_nay'] = _doi     # lượt nạp lại vì tab khác đổi địa bàn: trang bỏ việc chờ của lượt trước
if _doi:
    _ten = config.ten_dia_ban(config.DATA_ROOT)
    st.warning('Địa bàn vừa được đổi ở tab khác: {} → {}. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; '
               'kiểm lại rồi làm lại nếu cần.'.format(*(' › '.join(config.ten_co_dau(d, _ten)) if d else d for d in _doi)))
_tdp_doi = st.session_state.pop('tdp_bao_doi', None)
if _tdp_doi:                                        # _chon_tdp: tab khác vừa đổi Thôn / TDP (cũng là đơn vị OCR)
    st.warning('Thôn / TDP vừa được đổi ở tab khác: {} → {}. Trang đã nạp lại theo thôn mới — thao tác vừa bấm KHÔNG được thực hiện; '
               'kiểm lại rồi làm lại nếu cần.'.format(*(t or CA_XA for t in _tdp_doi)))

if _kho_ok is False and nav.title != 'Hỏi đáp':
    st.info('Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — Google mở trang đăng nhập trong trình duyệt, mật khẩu '
            'chỉ gõ trên trang của Google.')
    st.stop()

if _dia_ban_ok is False and nav.title != 'Hỏi đáp':     # trang nói "chưa có sổ / chưa có phiên" là sai nguyên nhân (T7-104)
    st.warning(f'Gmail này chưa được chia sẻ địa bàn {config.DIA_BAN} trên kho (vừa đổi Gmail, hoặc quản trị vừa thu quyền) — chọn '
               'địa bàn khác ở thanh bên, hoặc nhờ quản trị cấp quyền rồi tải lại trang.')
    st.stop()

if not config.DIA_BAN and nav.title not in ('Hỏi đáp', 'Đổi tên theo mã GCN'):      # trang Đổi tên làm trên thư mục bất kỳ, không cần địa bàn
    st.info(f'Chép thư mục phiên Bước 4 của máy chạy OCR vào `{config.DATA_ROOT / "data"}`, giữ nguyên đường dẫn '
            '`<tinh>/<phuong>/dot/<mã phiên>/` như trên máy đó, rồi tải lại trang (F5).' if config.CHI_RA_SOAT else
            'Chọn địa bàn ở thanh bên (bấm biểu tượng thanh bên ở góc trên bên trái để mở), hoặc bấm **Thêm địa bàn** ở thanh bên để tạo. Mỗi địa bàn là một thư mục data/<tinh>/<phuong>/ gồm dau_vao/ '
            '(Excel TDP, PDF quét, bản đồ .dgn) và kết quả từng phiên trong dot/<mã phiên>/.')
    st.stop()

try:
    nav.run()
finally:
    nap_lai.chup()                            # module trang vừa import có ảnh chụp ngay → sửa file rồi F5 là được nạp lại
