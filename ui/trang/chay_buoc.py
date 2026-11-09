"""Thân trang Chạy bước dùng chung cho hai luồng — ve(luong): chọn phiên một lần (luồng Excel), thanh bước của luồng (Excel: 0 · 1 · 2 ·
3; OCR: 4 · 5 — bỏ Bước 0 từ 02/11/2026) có trạng thái, khung tham số + Chạy/Dừng rộng cả trang (bỏ cột Sẵn sàng? / Bước này làm gì, dòng
Địa bàn, đường dẫn dưới ô chọn file, lệnh dòng lệnh và Lịch sử chạy — 03/11/2026), thanh tiến độ khi đang chạy, kết quả + log. Luồng OCR
theo ĐƠN VỊ (người dùng chốt 29/10/2026, theo thôn 02/11/2026): đơn vị = thôn / TDP ở ô "Thôn / TDP" của thanh bên, hồ sơ ở
dau_vao/ho_so_quet/<đơn vị>/, phiên lâu dài ocr_<đơn vị> (config.phien_ocr_cua) — không ô gõ mã phiên hay tên bộ. Địa bàn có thon.json mà
chọn "(cả xã)": Bước 4 OCR mới bị khóa (chọn một thôn), Bước 5 chọn nhiều thôn → một báo cáo gom. Khung tải hồ sơ (nhiều PDF / ảnh / ZIP,
hoặc cả thư mục) ở Bước 4, cả chế độ máy lẫn kho; Bước 4 chỉ còn "OCR mới" và "Chỉ tạo lại bảng rà soát" (OCR nhiều máy và chấm điểm theo
bộ chuẩn chỉ còn ở dòng lệnh). Chế độ kho: khung đang chạy thêm pha của bộ chạy (Kéo về → Chạy → Đẩy lên → Kiểm), khung kết quả có Mở trên
Drive và ⬇ Tải về (đọc từ kho vào RAM).
Trang gọi: ui/views/1_luong_excel.py → ve('excel'); ui/views/2_luong_ocr.py → ve('ocr'). Logic ở ui/core/commands.py (luồng, lệnh),
ui/core/tien_trinh.py (tiến độ).
Module sống lâu trong tiến trình (không chạy lại mỗi lượt như file trang) nên mọi giá trị theo lượt (hôm nay, runner, config, trạng thái)
tính trong ve(); mức module chỉ có hằng chữ và hàm con.
Key widget đều mang tiền tố luồng ('excel_moi', 'ocr_stage_sel'…): Streamlit bỏ trạng thái widget không được vẽ trong lượt, và hai
segmented_control cùng key nhưng khác danh sách lựa chọn sẽ giẫm nhau. Trạng thái chung hai trang (không phải widget):
st.session_state['viec_cuoi'] = {'luong', 'stage', 'ket_qua', 'chi_tao_ra_soat'} của lần bấm Chạy gần nhất."""

import functools
import os
import subprocess
from datetime import datetime
from pathlib import Path

import streamlit as st

from core import commands, logview, paths, thong_bao, tien_trinh
from core.runner import get_runner
from trang import nhung

import da_lam  # noqa: E402  (scripts/ đã vào sys.path qua core.paths)

NONE = '— không —'
MOI = '＋ Phiên mới…'
OCR_MOI = 'OCR mới'
OCR_DON = 'OCR đơn ĐKĐĐ (chưa có GCN)'
CHE_DO4 = {OCR_MOI: 'Chỉ OCR hồ sơ chưa OCR của đơn vị (đọc bằng AI, tốn hạn mức); dòng mới nối vào bảng rà soát, chỉnh sửa cũ giữ nguyên.',
           OCR_DON: 'Đơn đăng ký đất đai đã ký + CCCD của thửa chưa có GCN, mỗi hồ sơ một thư mục con trong dau_vao/bieu_mau_da_ky/<thôn>/; '
                    'máy đọc tờ / thửa trên đơn, đặt mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, phiên ddk_<thôn> riêng.',
           'Chỉ tạo lại bảng rà soát': 'Không OCR: dựng bảng rà soát mới từ kết quả đã có của một phiên (bảng hỏng, lỡ xóa).'}
XUAT_HO_SO5 = {'Không xuất': None, 'Mỗi hồ sơ một thư mục': 'theo-ho-so', 'Chung một thư mục': 'chung'}   # Bước 5 → --xuat-ho-so
HELP_CU = ('File Excel khác của cùng tổ dân phố để gộp với File TDP mới (trùng thửa thì lấy dòng của file mới); để trống (— không —) '
           'khi tổ chỉ có một file: Bước 1 bỏ bước gộp.')
HELP_DA_XU_LY = ('Bảng tổng hợp các thửa đã xử lý (sheet mặc định BIEU 01, đối chiếu theo số tờ / số thửa): thửa có trong bảng bị bỏ '
                 'khỏi kết quả Bước 1; để trống (— không —) thì Bước 1 KHÔNG lọc thửa đã xử lý.')
HELP_TAI_LEN = ('Kéo thả file vào khung, hoặc bấm Upload để chọn file trên máy (chữ tiếng Anh của Streamlit, không đổi được: "Drag and '
                'drop files here" = kéo thả file vào đây, "… per file" = dung lượng tối đa mỗi file); chọn xong bấm ⬆ Tải lên kho.')
HELP_PHIEN = ('Một mã phiên dùng chung cho Bước 1–3 của luồng này; mỗi tổ dân phố một phiên. Mọi kết quả nằm trong dot/<mã phiên>/. '
              'Chọn phiên đã có hoặc đặt mã mới.')


def _ten_hien(p, files):
    """Chỉ tên file/thư mục; trùng tên thì kèm thư mục cha để phân biệt; thư mục có dấu '/' cuối."""
    p = Path(p)
    ten = p.name + ('/' if paths.la_thu_muc(p) else '')
    if sum(1 for f in files if Path(f).name == p.name) > 1:
        ten = f'{p.parent.name}/{ten}'
    return ten


def _pick_file(label, files, key, allow_none=True, help=None):
    """Ô chọn file: hiện tên ngắn, giá trị là đường dẫn tuyệt đối (không ghi đường dẫn dưới ô — 03/11/2026)."""
    files = [Path(f) for f in files]
    opts = ([None] if allow_none else []) + files
    cu = st.session_state.get(key)
    if not allow_none and files and (cu is None or Path(cu) not in files):
        st.session_state.pop(key, None)          # ô bắt buộc vẽ lúc danh sách rỗng (vừa tải file lên) / file đã mất: về file đầu
    # placeholder: ô bắt buộc lúc chưa có file nào (danh sách rỗng) — không đặt thì frontend hiện chữ Anh 'No options to select'
    choice = st.selectbox(label, opts, format_func=lambda p: NONE if p is None else _ten_hien(p, files), key=key, help=help,
                          placeholder='(chưa có file)')
    return None if choice is None else str(Path(choice))     # session_state có thể giữ str từ lần chạy trước


def _ket_qua_tai_len(k):
    """Kết quả lần tải lên vừa rồi (giữ qua một lượt vẽ lại); cả lần tải bị từ chối (kho ≥ 95 %, tên bộ sai…) báo đỏ."""
    loi = st.session_state.pop(k('tai_len_loi'), None)
    if loi:
        st.error(loi)
    for ten, dich, ghi_chu in st.session_state.pop(k('tai_len_kq'), None) or []:
        (st.success if dich else st.warning)(f'{ten} → `{dich}`' if dich else f'{ten}: {ghi_chu}')


def _tai_len(k, nhan, loai, ham, them=None):
    """Khung tải file từ máy này lên kho (chế độ kho): chọn file → Tải lên kho → báo từng file; ô chọn file làm trống sau khi tải và
    file được bỏ khỏi bộ nhớ Streamlit (kho_ui.bo_file_tai_len — không thì nằm trong RAM tới khi đóng tab)."""
    from core import kho_ui
    from kho.loi import KhoLoi
    n = st.session_state.get(k('tai_len_n'), 0)
    tep = st.file_uploader(nhan, type=loai, accept_multiple_files=True, key=k(f'tai_len_{n}'), help=HELP_TAI_LEN)
    if st.button('⬆ Tải lên kho', disabled=not tep, key=k('tai_len_nut')):
        with st.spinner(f'Đang tải {len(tep)} file lên kho…'):
            try:
                st.session_state[k('tai_len_kq')] = ham([(f.name, f.getvalue()) for f in tep])
            except (KhoLoi, ValueError) as e:
                st.session_state[k('tai_len_loi')] = f'Không tải lên kho được: {thong_bao.cau_loi(e)}'
        kho_ui.bo_file_tai_len(tep)
        st.session_state[k('tai_len_n')] = n + 1
        st.rerun()
    _ket_qua_tai_len(k)


def _tai_len_excel(k):
    from core import kho_ui
    with st.expander('⬆ Tải Excel TDP từ máy này lên kho', expanded=not paths.list_raw_excel()):
        _tai_len(k, 'Excel tổ dân phố → dau_vao/excel/ trên kho (tên đã có thì không đè)', ['xlsx', 'xls', 'xlsm', 'ods'],
                 kho_ui.tai_len_excel)


def _luu_ho_so(don_vi, tep):
    """[(tên — có thể kèm đường dẫn tương đối khi chọn cả thư mục, bytes)] → dau_vao/ho_so_quet/<đơn vị>/<Mã>/: chế độ kho
    kho_ui.tai_len_ho_so (thẳng lên Drive), chế độ máy ingest.luu_tai_len (đĩa của máy này). Cùng quy tắc tên ở cả hai (ingest.tep_tai_len:
    PDF đúng cú pháp, file chỉ tên loại trong thư mục <Mã>/, ZIP mở trong bộ nhớ; tên sai từ chối kèm lý do; không đè file đã có).
    → [(tên hiện, đích | None, ghi chú)]."""
    if paths.tren_kho():
        from core import kho_ui
        return kho_ui.tai_len_ho_so(don_vi, tep)
    from ocr import ingest
    return ingest.luu_tai_len(tep, paths.config.thu_muc_nguon_ocr(don_vi))


def _ket_qua_tai_len_ho_so(k, don_vi, tt=None):
    """Kết quả lần tải hồ sơ vừa rồi (giữ qua một lượt vẽ lại): hồ sơ đã nhận (theo thư mục <Mã>), hồ sơ vừa nhận file mà đã OCR từ
    trước (tt: tinh_trang_don_vi của lượt này — OCR mới sẽ bỏ qua chúng; hồ sơ chưa OCR xong thì không: OCR mới OCR lại cả hồ sơ với
    file mới) và file bị bỏ qua kèm lý do."""
    loi = st.session_state.pop(k('tai_len_loi'), None)
    if loi:
        st.error(loi)
    kq = st.session_state.pop(k('tai_len_kq'), None)
    if kq is None:
        return
    from ocr import ingest
    ghep = [(t, g) for t, d, g in kq if d and g.startswith(ingest.GHI_CHU_GHEP)]
    nhan = [str(d) for _, d, g in kq if d and not g.startswith(ingest.GHI_CHU_GHEP)]
    bo = [(t, g) for t, d, g in kq if not d]
    if ghep:                                     # ảnh vừa nhận đã ghép thành PDF (chế độ máy — ingest.luu_tai_len)
        st.info(f'Đã ghép ảnh thành {len(ghep)} PDF:\n' + '\n'.join(f'- `{t}`: {g}' for t, g in ghep[:30])
                + (f'\n- … (+{len(ghep) - 30})' if len(ghep) > 30 else ''))
    if nhan:
        hs = sorted({Path(d).parent.name for d in nhan}, key=str.casefold)
        st.success(f'Đã nhận {len(nhan)} file của {len(hs)} hồ sơ vào dau_vao/ho_so_quet/{don_vi}/: ' + ', '.join(hs[:30])
                   + (f' … (+{len(hs) - 30})' if len(hs) > 30 else ''))
        da = {paths.config.khoa_ma_ho_so(m) for m in (tt or {}).get('da_ocr') or {} if m not in ((tt or {}).get('chua_xong') or {})}
        cu = [h for h in hs if paths.config.khoa_ma_ho_so(h) in da]
        if cu:                                   # rà soát RV-6: bổ sung file cho hồ sơ đã OCR — OCR mới không làm lại
            st.warning(f'{len(cu)} hồ sơ vừa nhận file đã OCR từ trước ({", ".join(cu[:10])}{" …" if len(cu) > 10 else ""}): ▶ Chạy (OCR '
                       'mới) KHÔNG OCR lại chúng nên file mới không được đọc — muốn OCR cả file mới: tích Ép chạy lại (OCR lại cả đơn vị).')
    if bo:
        st.warning(f'Bỏ qua {len(bo)} file:\n' + '\n'.join(f'- `{t}`: {g}' for t, g in bo[:30])
                   + (f'\n- … (+{len(bo) - 30} file)' if len(bo) > 30 else ''))


LOAI_ANH = ['jpg', 'jpeg', 'png', 'tif', 'tiff']


# Menu tải hồ sơ kiểu "📎 → Chọn File / Chọn Thư mục" (04/11/2026, người dùng yêu cầu): nút chỉ có biểu tượng 📎 cùng hàng ô Chế độ
# (bỏ mũi tên ▾ của popover; rê chuột hiện "Tải lên hồ sơ đơn vị …"); hai st.file_uploader trong popover được tạo
# kiểu thành hai dòng menu — ẩn khung kéo thả + dòng "1GB per file…", nút Upload / Upload directories của Streamlit phủ cả dòng (bấm là
# mở hộp chọn của Windows), chữ tiếng Anh của nút ẩn, thay bằng biểu tượng Material + chữ "Chọn File" / "Chọn Thư mục" (ô thư mục
# nhận ra qua input[webkitdirectory]). Trong <style> không viết dấu nhỏ hơn liền chữ, '/' hay '!' (DOMPurify gỡ cả thẻ — xem app.py).
CSS_MENU_TAI_LEN = """<style>
.st-key-ocr_nut_tai_len [data-testid="stPopoverButton"] { min-height: 38px; padding: 4px 10px; }
.st-key-ocr_nut_tai_len [data-testid="stPopoverButton"] div[aria-hidden="true"] { display: none; }
.st-key-ocr_menu_tai_len { gap: 2px; min-width: 220px; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] { padding: 0; border: none; background: transparent; min-height: 0; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] > span { width: 100%; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button { width: 100%; justify-content: flex-start; border: none;
  background: transparent; padding: 10px 12px; border-radius: 10px; min-height: 0; color: #0d0d0d; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button:hover { background: #f3f4f6; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button > div { width: 100%; justify-content: flex-start; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button span[data-has-shortcut] :is(span:has([data-testid="stIconMaterial"]),
  [data-testid="stMarkdownContainer"]) { display: none; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button span[data-has-shortcut] { display: flex; align-items: center;
  gap: 12px; font-size: 15px; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button span[data-has-shortcut]::before {
  font-family: "Material Symbols Rounded"; font-size: 22px; font-weight: 300; line-height: 1; content: "draft"; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"] button span[data-has-shortcut]::after { content: "Chọn File"; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"]:has(input[webkitdirectory]) button span[data-has-shortcut]::before {
  content: "folder"; }
.st-key-ocr_menu_tai_len [data-testid="stFileUploaderDropzone"]:has(input[webkitdirectory]) button span[data-has-shortcut]::after {
  content: "Chọn Thư mục"; }
</style>"""

# Ba ô số của Bước 4 (Hồ sơ · Đã OCR · Chờ OCR — st.metric border) gọn hơn mặc định: đệm nhỏ, nhãn xám 13 px (chữ số 26 px đặt
# ở theme.metricValueFontSize). Cùng luật viết <style> như CSS_MENU_TAI_LEN.
CSS_SO_LIEU4 = """<style>
.st-key-ocr_so_lieu4 [data-testid="stMetric"] { padding: 10px 14px; }
.st-key-ocr_so_lieu4 [data-testid="stMetricLabel"] p { font-size: 13px; color: #5d5d5d; }
</style>"""

def _tai_len_ho_so(k, don_vi, tt, khoa=None, o=st):
    """Nút 📎 tải hồ sơ quét của đơn vị (Bước 4 OCR mới, cả chế độ máy lẫn kho; người dùng gộp 04/11/2026: một nút chỉ biểu tượng
    kiểu menu, vẽ vào o — hàng của ô Chế độ —, bỏ khung gập, đoạn chữ hướng dẫn và nút ⬆ Tải lên): bấm mở menu hai dòng Chọn File (nhiều PDF / ảnh /
    ZIP) và Chọn Thư mục (CSS_MENU_TAI_LEN); chọn xong là tải luôn (Streamlit chỉ gửi giá trị ô khi mọi file đã lên xong)
    (ảnh chỉ ở chế độ máy — ingest.luu_tai_len ghép ảnh của từng <Mã>/ thành PDF ngay khi nhận; trên kho chưa ghép)
    (st.file_uploader accept_multiple_files="directory" — chọn bằng hộp chọn thư mục thì tên file gửi lên giữ đường dẫn tương đối trong
    thư mục đã chọn, nên file chỉ tên loại "GCN.pdf" trong thư mục <Mã>/ lấy được mã; kéo thả thư mục thì Streamlit 1.66 chỉ gửi tên
    file — rà soát RV-5). Tải xong hai ô làm trống và file được bỏ khỏi bộ nhớ Streamlit (kho_ui.bo_file_tai_len).
    khoa: lý do khóa nút (Bước 0 / 4 của đơn vị này đang chạy — rà soát RV-7): nút và hai ô tắt, file lỡ chọn không được lưu."""
    from core import kho_ui
    from kho.loi import KhoLoi
    kho_md = paths.tren_kho()
    n = st.session_state.get(k('tai_len_n'), 0)
    loai = ['pdf', 'zip'] + ([] if kho_md else LOAI_ANH)
    st.html(CSS_MENU_TAI_LEN)
    with o.popover('', icon=':material/attach_file:', help=f'Tải lên {"kho " if kho_md else ""}hồ sơ đơn vị {don_vi}',
                   disabled=bool(khoa), key=k('nut_tai_len')), st.container(key=k('menu_tai_len')):
        tep = st.file_uploader('Chọn File', type=loai, accept_multiple_files=True, key=k(f'tai_len_{n}'),
                               label_visibility='collapsed', disabled=bool(khoa))
        thu_muc = st.file_uploader('Chọn Thư mục', type=loai, accept_multiple_files='directory', key=k(f'tai_len_tm_{n}'),
                                   label_visibility='collapsed', disabled=bool(khoa))
        chon = [*(tep or []), *(thu_muc or [])]
        if chon and not khoa:
            with st.spinner(f'Đang tải {len(chon)} file{" lên kho" if kho_md else ""}…'):
                try:
                    st.session_state[k('tai_len_kq')] = _luu_ho_so(don_vi, [(f.name, f.getvalue()) for f in chon])
                except (KhoLoi, ValueError, OSError) as e:
                    st.session_state[k('tai_len_loi')] = f'Không tải lên {"kho " if kho_md else ""}được: {thong_bao.cau_loi(e)}'
            kho_ui.bo_file_tai_len(chon)
            st.session_state[k('tai_len_n')] = n + 1
            st.rerun()
    if khoa:
        st.caption(khoa)
    _ket_qua_tai_len_ho_so(k, don_vi, tt)


def _mo_thu_muc(duong_dan):
    p = paths.ROOT / duong_dan
    p = p if p.is_dir() else p.parent
    if p.exists():
        subprocess.Popen(['explorer', str(p)])


def _tai_log(runner, path):
    """Nội dung nút tải log (gọi lúc bấm): file trên đĩa; là log của việc hiện tại thì so với log trong bộ nhớ của bộ chạy
    (logview.noi_dung_tai)."""
    return logview.noi_dung_tai(path, runner.tail(5000) if runner.status()['log_file'] == str(path) else '')


def _ten_trang(luong):
    """Tên trang Chạy bước của một luồng để nhắc trong câu: trang OCR có link markdown; trang Excel là trang mặc định (url rỗng,
    link tương đối không trỏ được) nên chỉ ghi chữ."""
    L = commands.LUONG[luong]
    return f'[{L["trang"]}]({L["url"]})' if luong == 'ocr' else f'{L["trang"]} (biểu tượng bảng ở thanh bên)'


GHI_DE_B1 = 'đã có kết quả Bước 1'


def _sang_buoc(khoa, buoc):
    """Nút "Sang Bước N" của khung kết quả: đặt thanh bước trong callback (chạy trước khi vẽ lại, nên gán được key của segmented_control)."""
    st.session_state[khoa] = buoc


def _ghi_de_buoc1_moi(p, warns, bao_truoc):
    """Chế độ kho, vừa bấm ▶ Chạy Bước 1: kết quả Bước 1 của phiên nhớ NHO_NGAN_GIAY giây (kho_ui.co_ket_qua_buoc1). "Đã cảnh báo" xét
    theo lượt vẽ người dùng đã thấy khi bấm (bao_truoc: mã phiên lượt đó cảnh báo ghi đè, giữ trong session_state), không theo warns
    của chính lượt bấm — nhớ hết hạn giữa hai lượt thì lượt bấm mới đọc kho (rà soát RV-2 của Đợt A). Đã cảnh báo phiên này → chạy.
    Chưa: cảnh báo của lượt bấm, không có thì kiểm lại thẳng kho; máy khác vừa chạy Bước 1 phiên này → báo, KHÔNG chạy (bấm lại là
    chạy, cảnh báo đã hiện). → True nếu chặn lần bấm này."""
    if bao_truoc == p['run_id']:
        return False
    moi = [w for w in warns if GHI_DE_B1 in w]
    if not moi:
        from core import kho_ui
        kho_ui.quen_buoc1()
        try:
            moi = [w for w in commands.build_argv(1, p)[2] if GHI_DE_B1 in w]
        except ValueError:
            return False
    if moi:
        st.warning(moi[0] + ' (máy khác vừa chạy Bước 1 phiên này) — chưa chạy; kiểm lại rồi bấm ▶ Chạy lần nữa nếu vẫn muốn ghi đè.')
    return bool(moi)


def ve(luong):
    """Vẽ trang Chạy bước của một luồng ('excel' | 'ocr' — khóa của commands.LUONG)."""
    L = commands.LUONG[luong]

    def k(ten):
        return f'{luong}_{ten}'

    runner = get_runner()
    cfg = paths.config
    today = datetime.now().strftime('%Y-%m-%d')
    kho_md = paths.tren_kho()
    if kho_md:
        from core import kho_ui
        kho_ui.lam_moi_sau_viec(runner)              # việc vừa xong: app.py đã bỏ nhớ phần việc đó đổi (trang chạy riêng thì ở đây)
        kho_ui.xoa_loi()

    # ==================================================================================================================
    # 1. Ngữ cảnh: mã phiên đang làm (một lần cho cả trang) — chỉ phiên thuộc luồng này; địa bàn chỉ ở thanh bên (bỏ dòng Địa bàn ở đây
    #    03/11/2026), chế độ kho thêm cột nút ↻ Đọc lại kho. Luồng OCR: đơn vị
    #    OCR theo ô Thôn / TDP của thanh bên, phiên ocr_<đơn vị> — không ô chọn / gõ mã phiên. Có thon.json mà chọn "(cả xã)" (ca_xa):
    #    OCR mới bị khóa, Bước 5 gom nhiều thôn
    # ==================================================================================================================
    dots = commands.loc_dot_theo_luong(paths.list_dot(), luong)
    ma_dots = [m for m, _ in dots]
    cot = st.columns(([2] if kho_md else []) + ([7] if luong == 'ocr' else [3, 4]), vertical_alignment='bottom')
    h1 = cot.pop(0) if kho_md else None
    h2, h3 = (cot[0], cot[0]) if luong == 'ocr' else cot
    if kho_md:
        if h1.button('↻ Đọc lại kho', key=k('doc_lai_kho'), help='Danh sách lấy từ kho nhớ 60 giây; bấm để đọc lại ngay'):
            kho_ui.doc_lai()
            st.rerun()
        if kho_ui.loi_gan_nhat():
            st.error(f'Kho Drive: {kho_ui.loi_gan_nhat()}')
    don_vi = None
    thon_ds = paths.list_thon() if luong == 'ocr' else []
    ca_xa = bool(thon_ds) and not paths.tdp_hien()
    if luong == 'ocr':
        don_vi = cfg.ten_don_vi(paths.don_vi_ocr())
        if cfg.loi_don_vi(don_vi):                # tên là một thư mục trong dau_vao/ho_so_quet/ và cho ra mã phiên — không vẽ tiếp
            st.error(cfg.loi_don_vi(don_vi) + ' — chọn thôn / TDP khác ở ô "Thôn / TDP" của thanh bên')
            st.stop()
        ma_dot = chon = cfg.phien_ocr_cua(don_vi)
        if ca_xa:
            h2.markdown(f'**Cả xã** — {len(thon_ds)} thôn: {", ".join(thon_ds)}. OCR theo từng thôn (chọn thôn ở ô "Thôn / TDP" của '
                        'thanh bên); ở đây xuất báo cáo gom nhiều thôn.')
        # dòng "Đơn vị OCR: … phiên …" và "Đổi đơn vị … · Đã có:" bỏ 04/11/2026 (người dùng yêu cầu): thanh bước đã có ✓ bước xong
        trung = paths.don_vi_trung_phien(don_vi)     # rà soát RV-1: tên chỉ khác dấu / ký tự → cùng phiên, hai thư mục nguồn
        if trung:
            st.warning(f'Đơn vị {", ".join(trung)} cũng ra mã phiên `{ma_dot}` (tên chỉ khác dấu / ký tự) nhưng hồ sơ nằm ở thư mục '
                       f'khác — hai đơn vị không dùng chung được một phiên: đơn vị nào OCR trước giữ phiên, Bước 4 của đơn vị kia sẽ dừng. '
                       'Đổi tên một thôn / tổ cho khác chữ (nút ✎ Danh sách ở ô Thôn / TDP của thanh bên, hoặc ô Tổ dân phố của phiên Bước 1).')
        if st.session_state.pop(k('bo_ghi_de4'), False):     # vừa chạy với Ép chạy lại: bỏ tích TRƯỚC khi vẽ ô (rà soát RV-3) — lần
            st.session_state[k(f'ghi_de4_{ma_dot}')] = False  # ▶ Chạy sau (tải thêm rồi chạy) không dời bảng đã kiểm, không OCR lại cả đơn vị
    else:
        # Vừa bấm Chạy với '＋ Phiên mới…' (cờ chon_dot_sau = mã vừa chạy): phiên đã có trong danh sách thì ô chuyển sang phiên đó — gán
        # TRƯỚC khi vẽ ô (docs/bao-tri.md mục 4), không thì ô còn ở Phiên mới và build_argv cảnh báo 'sẽ bị ghi đè' về chính phiên vừa
        # tạo (rà soát T6-202). Người dùng đã chọn ô khác, hoặc việc xong mà không tạo phiên (Bước 0, lỗi) → bỏ cờ.
        sau = st.session_state.get(k('chon_dot_sau'))
        if sau and st.session_state.get(k('chon_dot'), MOI) != MOI:
            st.session_state.pop(k('chon_dot_sau'))
        elif sau in ma_dots:
            st.session_state[k('chon_dot')] = st.session_state.pop(k('chon_dot_sau'))
        elif sau and not runner.is_running():
            st.session_state.pop(k('chon_dot_sau'))
        chon = h2.selectbox('Mã phiên đang làm', [MOI] + ma_dots, key=k('chon_dot'), help=HELP_PHIEN)
        if chon == MOI:
            ma_dot = cfg.nfc(h3.text_input('Mã phiên mới', st.session_state.get(k('ma_dot_moi'), f'phien_{today}'), key=k('ma_dot_moi'),
                                           help='Chữ, số, gạch dưới/gạch ngang; không dùng / \\ : (ngày gõ 29-10). Phiên đã có của luồng '
                                                'này thì chọn ở ô Mã phiên đang làm. Mặc định phien_<ngày>. Luồng hồ sơ quét không dùng '
                                                'mã này: mỗi đơn vị OCR có phiên riêng ocr_<đơn vị>, hai luồng không đè kết quả của nhau'))
            if cfg.loi_ma_phien(ma_dot):              # mã là tên một thư mục trong dot/ — thu_muc_dot từ chối, không vẽ tiếp với mã đó
                st.error(cfg.loi_ma_phien(ma_dot))
                st.stop()
        else:
            ma_dot = chon
    trang_thai = tien_trinh.trang_thai_dot(ma_dot)
    if chon != MOI and luong != 'ocr':
        tt0 = dict(dots).get(ma_dot, {})
        tdp = (f'TDP {tt0["tdp"]}' + (' (suy từ tên file)' if tt0.get('tdp_suy') else '') + ' · ') if luong == 'excel' and tt0.get('tdp') else ''
        da_co = ', '.join(f'Bước {s}' + (' (dở dang)' if trang_thai[s] == 'dang' else '')
                          for s in L['buoc'] if s != 0 and trang_thai[s] in ('xong', 'dang'))
        h3.caption(tdp + 'Đã có: ' + (da_co or '(trống)'))

    def _nhan_buoc(s):
        return tien_trinh.nhan_thanh_buoc(s, trang_thai[s])

    # default chỉ ở lượt đầu (key chưa có trong session_state); các lượt sau widget giữ giá trị người dùng chọn
    # nhãn "Bước" + nút ? ẩn (03/11/2026, người dùng yêu cầu bỏ): màu biểu tượng đã có nhãn trạng thái cạnh tiêu đề khung bước giải thích
    stage = st.segmented_control('Bước', list(L['buoc']), format_func=_nhan_buoc, key=k('stage_sel'),
                                 default=None if k('stage_sel') in st.session_state else L['buoc'][0], width='stretch',
                                 label_visibility='collapsed')
    if stage is None:                            # bỏ chọn hết → bước đầu của luồng
        stage = L['buoc'][0]
    status = runner.status()
    vt = commands.viec_thuoc(status)             # (luồng, bước) của việc đang chạy / gần nhất; None = không phải một bước (Bản đồ…)
    cua_trang = vt is not None and vt[0] in (luong, None)      # việc của luồng này (Bước 0 kiểm cả hai cũng tính)
    dv_chay = commands.don_vi_cua_viec(status) if don_vi else None     # Bước 0 / 4 của đơn vị này đang chạy → khóa tải lên (RV-7)
    khoa_tai = (f'Bước {vt[1]} đang chạy cho đơn vị {don_vi} — chờ xong rồi mới tải thêm: script đã liệt kê hồ sơ, file tải vào giữa chừng '
                'không được tính.' if dv_chay and cfg.chuan_tdp(dv_chay) == cfg.chuan_tdp(don_vi) else None)

    # ==================================================================================================================
    # 2. Đang chạy: thanh tiến độ tự làm mới (việc của luồng này); việc của luồng kia chỉ báo — xem/dừng ở trang kia
    # ==================================================================================================================
    if status['running'] and cua_trang:
        @st.fragment(run_every=1.0)
        def _tien_do():
            s = runner.status()
            if not s['running']:
                st.rerun()
            troi = (datetime.now() - runner.started_at).total_seconds() if runner.started_at else None
            qua_kho = Path(str((s.get('argv') or [''])[0])).stem == 'chay_tren_kho'     # bộ chạy kho: kéo về → chạy → đẩy lên → kiểm
            td = tien_trinh.doc_tien_do(runner.tail(400), giay_troi=troi, kho=qua_kho)
            with st.status(f'Đang chạy {s["label"]} — {td["thong_diep"]} — {s["elapsed"]}', state='running', expanded=True):
                if td['pha_kho']:
                    st.caption(tien_trinh.thanh_pha_kho(td['pha_kho']))
                if td['pha_kho'] in (None, 'chay'):      # đang kéo / đẩy / kiểm: i/N và pha cuối của script đã cũ (N/N trông như xong)
                    if td['i'] is not None and td['n']:
                        st.progress(min(1.0, td['i'] / td['n']), text=f'{td["i"]} / {td["n"]} hồ sơ')
                    elif td['pha']:
                        st.caption(td['pha'])
                with st.popover('⏹ Dừng'):             # nhãn chung mọi trang, luôn qua hộp xác nhận
                    st.warning('Dừng sẽ giết cả tiến trình con. Bước 4 dừng giữa chừng: bấm ▶ Chạy (OCR mới) lần nữa — chỉ hồ sơ chưa '
                               'có kết quả hoặc chưa OCR xong (kể cả hồ sơ đang OCR lại dở) được OCR; dòng mới đánh số tiếp, không trùng '
                               'dòng cũ.')
                    if st.button('Xác nhận dừng', type='primary', key=k('xac_nhan_dung')):
                        runner.stop()
                        st.rerun()
        _tien_do()
    elif status['running'] and vt is not None:
        st.warning(f'Đang chạy {status["label"]} — xem/dừng ở trang {_ten_trang(vt[0])}.')

    # ==================================================================================================================
    # 3. Thân trang: khung tham số + Chạy rộng cả trang
    # ==================================================================================================================
    p = {}
    raw = paths.list_raw_excel()
    runs = paths.list_runs()
    batches = paths.list_batches()

    with st.container(border=True):
        t1, t2 = st.columns([5, 2], vertical_alignment='center')
        t1.markdown(f'#### {commands.nhan_buoc(stage, luong)}')
        mau, ten_bt, chu = tien_trinh.TRANG_THAI_BUOC.get(trang_thai[stage], tien_trinh.TRANG_THAI_BUOC[None])
        with t2, st.container(horizontal=True, horizontal_alignment='right'):    # nhãn trạng thái ở góc phải tiêu đề (03/11/2026)
            st.badge(chu, icon=f':material/{ten_bt}:', color=mau)
        if luong == 'excel' and stage in (0, 1):     # Bước 0 và 1 dùng chung ô Excel: chọn ở Bước 0 giữ sang Bước 1
            if kho_md:
                _tai_len_excel(k)
            if not raw:
                st.warning('Chưa có Excel trong `dau_vao/excel/` trên kho — tải lên ở khung trên.' if kho_md
                           else f'Chưa có Excel trong `{paths.rel(cfg.INPUT_EXCEL)}`.')
            # Bước 1: File TDP mới + Tổ dân phố của phiên một hàng (04/11/2026); Bước 0 không có ô TDP
            c_moi, c_tdp = st.columns(2) if stage == 1 else (st.container(), None)
            with c_moi:
                p['moi'] = _pick_file('File TDP mới', raw, k('moi'), allow_none=False, help='Ưu tiên khi trùng thửa với file cũ')
            c1, c2 = st.columns(2)
            with c1:
                p['cu'] = _pick_file('File TDP cũ để gộp', raw, k('cu'), help=HELP_CU)
            with c2:
                p['da_xu_ly'] = _pick_file('Tổng hợp thửa đã xử lý', raw, k('dxl'), help=HELP_DA_XU_LY)
            p['da_xu_ly_sheet'] = cfg.nfc(st.text_input('Sheet đã xử lý', 'BIEU 01', key=k('dxl_sheet'))) if p['da_xu_ly'] else 'BIEU 01'
        tt_dv = None                             # hồ sơ của đơn vị OCR (Bước 4 OCR mới): có / đã OCR / chưa OCR
        if stage == 0:                           # chỉ luồng Excel (luồng OCR bỏ Bước 0 từ 02/11/2026 — Bước 4 tự kiểm đầu vào)
            p['dot'] = ma_dot
            p['luong'] = luong                   # → --luong: chỉ kiểm phần luồng này cần
        if stage == 1:
            p['run_id'] = ma_dot
            # Việc gần nhất của runner (mọi tab) là Bước 1 xong, mã 0: build_argv chỉ bỏ cảnh báo 'sẽ bị ghi đè' khi lệnh sắp chạy TRÙNG
            # HẲN lệnh đó — chạy lại y hệt, như khi ô vừa chuyển sang phiên vừa tạo (T6-202); khác file / TDP / mã phiên thì vẫn cảnh báo
            # (rà soát RV-1 của C4: trước đó chỉ so mã phiên nên đổi sang file TDP khác ghi đè kết quả TDP trước không một lời)
            p['lenh_vua_xong'] = ([str(a) for a in status.get('argv') or []]
                                  if not status['running'] and status['returncode'] == 0 and vt == (luong, 1) else None)
            # Tổ dân phố của đợt: ghi cột TDP + phan_loai.json; là phạm vi lọc (profile) ở thanh bên. Gợi ý từ tên file TDP mới.
            # Key của ô gắn với file đã chọn: đổi file là ô tạo lại và nhận gợi ý mới (widget có key giữ giá trị cũ, bỏ qua index).
            # Không suy được từ tên file thì mặc định "Khác…" (phải gõ tay), không tự gán TDP của đợt khác.
            goi_y = cfg.tdp_tu_ten_file(p['moi']) if p.get('moi') else ''
            kf = cfg.chuan_hoa_ten(Path(p['moi']).stem) if p.get('moi') else 'none'
            tdp_ds = list(paths.list_tdp())
            KHAC = 'Khác…'
            trung = next((t for t in tdp_ds if cfg.chuan_tdp(t) == cfg.chuan_tdp(goi_y)), '') if goi_y else ''
            ds = ([trung or goi_y] if goi_y else []) + [t for t in tdp_ds if t != trung] + [KHAC]
            o_tdp = c_tdp                            # cạnh ô File TDP mới (Bước 1 chỉ có ở luồng Excel)
            chon_tdp = o_tdp.selectbox('Tổ dân phố của phiên', ds if goi_y else [KHAC] + tdp_ds, key=k(f'tdp1_{kf}'),
                                       help='Mỗi TDP một phiên Bước 1. Tên này ghi vào cột TDP của PHAN_LOAI_DAT và dùng làm phạm vi lọc ở thanh bên. '
                                            'Gợi ý từ tên file TDP mới ("TDP Bích Động_1.xlsx" → Bích Động).')
            if chon_tdp == KHAC:
                # Tên gõ tay: NFC, gộp khoảng trắng; trùng TDP đã có (khác hoa/thường, cách gõ dấu) thì dùng đúng tên đã có — không sinh TDP thứ hai
                go = ' '.join(cfg.nfc(o_tdp.text_input('Tên tổ dân phố', key=k(f'tdp1_khac_{kf}'), placeholder='Bích Động')).split())
                p['tdp'] = next((t for t in tdp_ds if cfg.chuan_tdp(t) == cfg.chuan_tdp(go)), go) if go else ''
            else:
                p['tdp'] = chon_tdp
            if not p['tdp']:
                st.warning('Cần tên tổ dân phố — nút Chạy chỉ bật khi đã có.')
        if stage == 2:
            nguon = ([ma_dot] if ma_dot in runs else []) + [r for r in runs if r != ma_dot]
            if not nguon:
                st.warning('Chưa có phiên nào chạy Bước 1 — chạy Bước 1 (chọn 1 · Phân loại trên thanh bước) trước.')
            p['run_id'] = st.selectbox('Kết quả Bước 1 làm đầu vào', nguon, key=k('run_id2'),
                                       help='Sổ theo dõi của địa bàn dùng chung mọi phiên; chạy lại giữ dữ liệu nhập tay') if nguon else None
        if stage == 3:
            p['run_id'] = ma_dot
            st.caption('Chỉ tạo đơn cho dòng sổ theo dõi: Đã xác minh + Chưa cấp + Đồng sử dụng = Không + đủ chủ/CCCD/địa chỉ.')
        cau4 = None                              # Bước 4 OCR mới: câu "lần này OCR …" cạnh nút ▶ Chạy
        if stage == 4:
            # Bố cục (04/11/2026, người dùng yêu cầu làm lại cho dễ dùng): một hàng thao tác — ô Chế độ hẹp, nút 📎 tải hồ sơ, nút
            # ⚙ Tùy chọn (song song / tự xếp / engine / ép chạy lại — ít khi đổi) —; ba ô số Hồ sơ · Đã OCR · Chờ OCR; câu "lần này
            # OCR …" + ước thời gian nằm cạnh nút ▶ Chạy (trước: thanh trượt rộng cả khung, câu chú thích nhỏ ở cuối).
            hang = st.container(horizontal=True, vertical_alignment='bottom')
            mode = hang.selectbox('Chế độ', list(CHE_DO4), key=k('mode4'), width=300,     # ô chọn thay radio (04/11/2026)
                                  help=' · '.join(f'{m}: {g}' for m, g in CHE_DO4.items()))
            if mode == OCR_MOI and ca_xa:            # cả xã có danh sách thôn: OCR theo từng thôn (không p['don_vi'] → build_argv
                # báo "chọn một thôn để OCR", nút Chạy tắt); thư mục cả xã cũ (dau_vao/ho_so_quet/<xã>/) còn hồ sơ chưa chia vào thôn
                tt_xa = paths.tinh_trang_don_vi(don_vi)
                if tt_xa and tt_xa['ho_so']:
                    st.warning(f'{len(tt_xa["ho_so"])} hồ sơ chưa chia vào thôn (trong `dau_vao/ho_so_quet/{don_vi}/`) — chuyển vào '
                               '`dau_vao/ho_so_quet/<Thôn>/` rồi OCR theo thôn.')
            elif mode == OCR_MOI:                    # theo đơn vị: chỉ hồ sơ chưa OCR (--don-vi), Ép chạy lại = --ghi-de
                tt_dv = paths.tinh_trang_don_vi(don_vi)
                _tai_len_ho_so(k, don_vi, tt_dv, khoa_tai, hang)
                p['don_vi'], p['batch_id'] = don_vi, ma_dot
                ep = st.session_state.get(k(f'ghi_de4_{ma_dot}'))      # ô Ép chạy lại khuất trong popover: tên nút nói đang tích
                with hang.popover('Tùy chọn · ép chạy lại' if ep else 'Tùy chọn', icon=':material/tune:', key=k('tuy_chon4'),
                                  type='primary' if ep else 'secondary',
                                  help='Số hồ sơ xử lý song song, tự xếp hồ sơ vào thư mục, ép chạy lại'):
                    n_cpu = max(1, os.cpu_count() or 1)
                    if n_cpu > 1:                    # slider cần min < max: máy 1 nhân (hoặc cpu_count() None) không vẽ
                        p['workers'] = st.slider('Hồ sơ xử lý song song', 1, n_cpu, n_cpu, key=k('workers'),
                                                 help='Mặc định = số nhân CPU. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm.')
                    else:
                        p['workers'] = 1
                        st.caption('Máy 1 nhân: xử lý 1 hồ sơ một lúc.')
                    p['sap_xep'] = st.checkbox('Tự xếp hồ sơ vào thư mục riêng', value=True, key=k('sap_xep4'),
                                               help='PDF rời trong thư mục của đơn vị được chuyển vào <Mã>/ (giữ tên, không ghi đè; "GCN.pdf" '
                                                    'trong <Mã>/ đổi tên thành "<Mã> - GCN.pdf") trước khi OCR'
                                                    + (' (ngay trên kho)' if kho_md else '; ảnh của từng <Mã>/ được ghép thành PDF'))
                    p['engine'] = (st.radio('Engine', ['llm', 'tesseract'], horizontal=True, key=k('engine'))
                                   if getattr(cfg, 'TESSERACT_ENABLED', False) else 'llm')
                    if tt_dv and (tt_dv['da_ocr'] or dict(dots).get(ma_dot, {}).get('ocr')):     # có kết quả để làm lại
                        p['ghi_de'] = st.checkbox('Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị', value=False, key=k(f'ghi_de4_{ma_dot}'),
                                                  help=f'Dời kết quả OCR cũ của phiên {ma_dot} vào dot/{ma_dot}/_cu_<thời gian>/'
                                                       + (' ngay trên Drive' if kho_md else '') + ' (kể cả bảng rà soát đã kiểm — không xóa, '
                                                       'bỏ tay khi chắc không cần) rồi OCR lại mọi hồ sơ của đơn vị, cả hồ sơ đã OCR ở phiên '
                                                       'cũ theo ngày (phiên cũ để nguyên). Tốn hạn mức. Không đụng kết quả Bước 1 và Bước 3.')
                    dl4, canh_dl4 = (None, '') if kho_md else da_lam.hay_none()     # danh sách đã làm (Biểu 1, 07/11/2026) — chỉ file trên máy
                    if dl4 is not None:
                        p['ke_ca_da_lam'] = st.checkbox('Kể cả hồ sơ đã làm (Biểu 1)', value=False, key=k('ke_ca_da_lam4'),
                                                        help=f'Mặc định hồ sơ có mã trong danh sách đã làm của địa bàn ({dl4.ten}, dòng *Đã làm* ở '
                                                             'thanh bên) không OCR; tích để OCR cả chúng.')
                    elif canh_dl4:
                        st.caption('⚠ ' + canh_dl4)
                if tt_dv and tt_dv['ho_so']:              # ước thời gian tính cả hồ sơ chưa OCR xong (OCR lại cả hồ sơ — RV-4)
                    chua_xong = len(tt_dv.get('chua_xong') or {})
                    lam = tt_dv['ho_so'] if p.get('ghi_de') else tt_dv['chua_ocr'] + list(tt_dv.get('chua_xong') or {})
                    da_lam4 = da_lam.chia_theo_ma(dl4, lam) if dl4 is not None and not p.get('ke_ca_da_lam') else {}
                    lam = [ma for ma in lam if ma not in da_lam4]
                    st.html(CSS_SO_LIEU4)
                    with st.container(horizontal=True, key=k('so_lieu4')):
                        st.metric('Hồ sơ', len(tt_dv['ho_so']), border=True)
                        st.metric('Đã OCR', len(tt_dv['da_ocr']), border=True)
                        if chua_xong:
                            st.metric('Chưa OCR xong', chua_xong, border=True, help='Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ')
                        if da_lam4:
                            st.metric('Đã làm (Biểu 1)', len(da_lam4), border=True,
                                      help=f'Hồ sơ có mã trong {dl4.ten} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)')
                        st.metric('Chờ OCR', len(lam), border=True)
                    n_pdf = sum(len(tt_dv['ho_so'][ma]) for ma in lam)
                    uoc = (f' · {n_pdf} PDF (~{n_pdf * 2.2:.0f} trang) → ước OCR khoảng '
                           f'{tien_trinh.dinh_dang_giay(tien_trinh.uoc_thoi_gian_ocr(n_pdf * 2.2, p["workers"]))} với {p["workers"]} hồ sơ '
                           'song song') if n_pdf else ''
                    cau4 = commands.cau_don_vi(tt_dv, bool(p.get('ghi_de'))) + uoc + '.'
                else:
                    st.info('Đơn vị chưa có hồ sơ — bấm 📎 cạnh ô Chế độ để tải lên.', icon=':material/attach_file:')
            elif mode == OCR_DON and ca_xa:
                st.warning('Chọn một thôn ở ô "Thôn / TDP" của thanh bên — đơn đăng ký cũng OCR theo từng thôn '
                           '(`dau_vao/bieu_mau_da_ky/<Thôn>/`).')
            elif mode == OCR_DON:                    # đơn ĐKĐĐ chưa có GCN (05/11/2026): phiên ddk_<thôn>, mỗi hồ sơ một thư mục con
                ma_ddk = cfg.phien_ddk_cua(don_vi)
                p['don_vi'], p['batch_id'], p['loai'] = don_vi, ma_ddk, 'ddk'
                tt_dk = paths.tinh_trang_ddk(don_vi)
                if kho_md or tt_dk is None:
                    st.error('OCR đơn đăng ký chưa chạy được trên kho Drive — chạy trên máy.')
                else:
                    if not tt_dk['ma_xa']:
                        st.error('Địa bàn chưa khai mã xã — bấm bánh răng ⚙ ở dòng *Mã xã* dưới ô *Phường / xã* của thanh bên → **✎ Mã xã** (5 chữ số, '
                                 'Cẩm Lý `07519`). Mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cần mã này.')
                    with hang.popover('Tùy chọn', icon=':material/tune:', key=k('tuy_chon4d'), help='Ép chạy lại'):
                        p['engine'] = 'llm'
                        if tt_dk['da_ocr'] or dict(dots).get(ma_ddk, {}).get('ocr'):
                            p['ghi_de'] = st.checkbox('Ép chạy lại: OCR lại tất cả hồ sơ đơn của thôn', value=False, key=k(f'ghi_de4d_{ma_ddk}'),
                                                      help=f'Dời kết quả cũ của phiên {ma_ddk} vào dot/{ma_ddk}/_cu_<thời gian>/ (kể cả bảng '
                                                           'rà soát đã kiểm — không xóa) rồi OCR lại mọi hồ sơ đơn của thôn. Tốn hạn mức.')
                        else:
                            st.caption('Chưa có kết quả để chạy lại.')
                    st.caption(f'Đặt mỗi hồ sơ (đơn đã ký + CCCD, PDF hoặc ảnh, tên file tùy ý) vào **một thư mục con** trong '
                               f'`{Path(tt_dk["thu_muc"]).relative_to(paths.ROOT).as_posix() if Path(tt_dk["thu_muc"]).is_relative_to(paths.ROOT) else tt_dk["thu_muc"]}` '
                               f'— máy đọc tờ / thửa trên đơn, đổi tên thư mục và file thành `CHUACOGIAY_{tt_dk["ma_xa"] or "<mã xã>"}_<tờ>_<thửa>`; '
                               f'kết quả ở phiên `{ma_ddk}`.')
                    if tt_dk['roi']:
                        st.warning(f'{len(tt_dk["roi"])} file nằm rời ngay trong thư mục thôn (không thuộc hồ sơ nào) sẽ bị bỏ qua: '
                                   + ', '.join(tt_dk['roi'][:5]) + ('…' if len(tt_dk['roi']) > 5 else ''))
                    if tt_dk['ho_so']:
                        st.html(CSS_SO_LIEU4)
                        with st.container(horizontal=True, key=k('so_lieu4d')):
                            st.metric('Hồ sơ', len(tt_dk['ho_so']), border=True)
                            st.metric('Đã OCR', len(tt_dk['da_ocr']), border=True)
                            st.metric('Chờ OCR', len(tt_dk['ho_so']) if p.get('ghi_de') else len(tt_dk['chua_ocr']), border=True)
                        n_lam = len(tt_dk['ho_so']) if p.get('ghi_de') else len(tt_dk['chua_ocr'])
                        cau4 = (f'Thôn có {len(tt_dk["ho_so"])} hồ sơ đơn, {len(tt_dk["da_ocr"])} đã OCR — lần này OCR {n_lam} hồ sơ'
                                + (' (ép chạy lại)' if p.get('ghi_de') else '') + '.')
                    else:
                        st.info('Thôn chưa có hồ sơ đơn — chép thư mục hồ sơ vào thư mục trên rồi bấm ▶ Chạy.', icon=':material/folder:')
            else:                                    # từ JSON đã có của một phiên (mặc định phiên của đơn vị; phiên cũ theo ngày chọn được)
                co = [b for b, _ in batches]
                p['batch_id'] = hang.selectbox('Phiên cần dựng lại bảng rà soát', ([ma_dot] if ma_dot in co else []) + [b for b in co if b != ma_dot],
                                               key=k('batch_id4b'), width=300) if co else None
                p['chi_tao_ra_soat'] = True
        if stage == 5 and ca_xa:                 # báo cáo gom: thôn đã OCR xong (phiên ocr_<thôn> có tong_ket.json), mặc định chọn hết
            done = {b for b, ok in batches if ok}
            xong = [t for t in thon_ds if cfg.phien_ocr_cua(t) in done]
            chua = [t for t in thon_ds if t not in xong]
            if not xong:
                st.warning('Chưa thôn nào OCR xong — chọn một thôn ở ô "Thôn / TDP" của thanh bên và chạy Bước 4 trước.')
            chon_thon = st.multiselect('Thôn đưa vào báo cáo gom', xong, default=xong, key=k('thon5'),
                                       help='Mỗi thôn dùng bảng ra_soat.xlsx của phiên ocr_<thôn>; một thôn → báo cáo của thôn đó, '
                                            'nhiều thôn → một báo cáo gom ở bao_cao_ocr/ của xã') if xong else []
            if chua:
                st.caption(f'Thôn chưa OCR xong (không có trong báo cáo): {", ".join(chua)}')
            p['batch_ids'] = [cfg.phien_ocr_cua(t) for t in chon_thon]
        elif stage == 5:
            done = [b for b, ok in batches if ok]
            if not done:
                st.warning('Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước.')
            c5a, c5b = st.columns(2)                 # phiên + bảng rà soát một hàng (04/11/2026)
            p['batch_id'] = c5a.selectbox('Phiên OCR đã rà soát', ([ma_dot] if ma_dot in done else []) + [b for b in done if b != ma_dot],
                                          key=k('batch_id5')) if done else None
            if p.get('batch_id'):
                sheets = paths.list_ra_soat(p['batch_id'])
                p['ra_soat'] = str(c5b.selectbox('Bảng rà soát', sheets, format_func=lambda x: x.name, key=k('ra_soat5'))) if sheets else None
        if stage == 5:                           # cả hai cách (một thôn / gom): --tach-chua-dat áp trên tập dòng của báo cáo
            c5c, c5d = st.columns(2)                 # chế độ xuất + xuất kèm hồ sơ một hàng (05/11/2026)
            mode5 = c5c.selectbox('Chế độ xuất', ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng'], key=k('mode5'),
                                  help='Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet "Chưa đạt chuẩn".')
            p['tach_chua_dat'] = mode5.startswith('Tách')
            hs5 = c5d.selectbox('Xuất kèm hồ sơ GCN/GT', list(XUAT_HO_SO5), key=k('xuat_ho_so5'), disabled=kho_md,
                                help='Chép file GCN, GT của các hồ sơ có trong báo cáo vào thư mục "<tên báo cáo>_ho_so" cạnh file '
                                     'báo cáo (file gốc giữ nguyên). Mỗi hồ sơ một thư mục: thư mục con đặt theo mã hồ sơ (ví dụ '
                                     '"AA 123456"). Chung một thư mục: tên file mở đầu bằng mã hồ sơ, không đè nhau.'
                                     + (' Chưa dùng được trên kho Drive.' if kho_md else ''))
            p['xuat_ho_so'] = None if kho_md else XUAT_HO_SO5[hs5]

        if cau4:
            st.caption(cau4)
        # ---- lệnh + nút chạy
        try:
            script, args, warns = commands.build_argv(stage, p)
            cmd_err = None
        except ValueError as e:
            script, args, warns, cmd_err = None, [], [], thong_bao.cau_loi(e)
        if cmd_err:
            st.error(cmd_err)
        for w in warns:
            st.warning(w)
        if kho_md and stage == 1:                # lượt vẽ người dùng thấy khi bấm đã cảnh báo ghi đè phiên nào (_ghi_de_buoc1_moi)
            bao_truoc = st.session_state.get(k('b1_da_bao'))
            st.session_state[k('b1_da_bao')] = p['run_id'] if any(GHI_DE_B1 in w for w in warns) else None
        chan_ocr = None                          # OCR mới gọi model qua 9router: máy không gọi được thì khóa nút, không chạy hỏng
        if stage == 4 and p.get('engine') == 'llm':
            ok, ly_do = commands.ket_noi_ocr()
            if not ok:
                chan_ocr = (f'Máy này không gọi được model OCR ({ly_do}). OCR chỉ chạy ở máy có 9router — chạy chế độ này ở máy đó. '
                            'Máy này vẫn chạy được Chỉ tạo lại bảng rà soát và rà soát.')
                st.info(chan_ocr)
        # Nút ▶ Chạy chỉ còn nút (04/11/2026, người dùng yêu cầu: kiểu ChatGPT — viên thuốc đen, rộng theo chữ, không có chữ bên
        # cạnh): vì sao khóa nằm ở help (rê chuột); câu "lần này OCR …" của Bước 4 ở trên nút.
        if status['running']:                    # một việc một lúc cho cả ứng dụng, kể cả việc của trang kia
            ly_do_khoa = ('Đang có việc chạy — chờ xong hoặc dừng ở thanh trên.' if cua_trang
                          else 'Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó.')
        else:
            ly_do_khoa = 'OCR chỉ chạy ở máy có 9router.' if chan_ocr else None
        run_clicked = st.button('▶ Chạy', type='primary', disabled=bool(cmd_err or chan_ocr) or status['running'], key=k('chay'),
                                help=ly_do_khoa)

    if run_clicked and kho_md and stage == 1 and _ghi_de_buoc1_moi(p, warns, bao_truoc):
        st.session_state[k('b1_da_bao')] = p['run_id']
        run_clicked = False                      # máy khác vừa chạy Bước 1 phiên này: cảnh báo vừa hiện, bấm Chạy lần nữa mới chạy
    if run_clicked:
        # Khóa API: đã nằm trong os.environ của server (từ .secrets/khoa_api.env hoặc biến môi trường)
        # → tiến trình con kế thừa; không truyền qua tham số, không ghi log. Địa bàn truyền qua GTDD_DIA_BAN.
        try:
            runner.start(commands.nhan_buoc(stage, luong), script, args, extra_env=commands.moi_truong_chay())
            st.session_state['viec_cuoi'] = {'luong': luong, 'stage': stage, 'ket_qua': commands.ket_qua_duong_dan(stage, p),
                                             'chi_tao_ra_soat': bool(p.get('chi_tao_ra_soat'))}
            if chon == MOI:                      # xong thì ô Mã phiên chuyển sang mã vừa chạy (đầu mục 1)
                st.session_state[k('chon_dot_sau')] = ma_dot
            if p.get('ghi_de'):                  # Ép chạy lại chỉ cho lần bấm này: lượt sau bỏ tích ô (đầu mục 1, rà soát RV-3)
                st.session_state[k('bo_ghi_de4')] = True
            st.rerun()
        except RuntimeError as e:
            st.error(thong_bao.cau_loi(e))

    # ==================================================================================================================
    # 4. Kết quả lần chạy gần nhất (việc của luồng này); việc của luồng kia / không phải bước chỉ nhắc một dòng
    # ==================================================================================================================
    if status['label'] and cua_trang and not status['running']:
        sc = vt[1]
        tt = tien_trinh.tom_tat_log(runner.tail(400))
        vc = st.session_state.get('viec_cuoi') or {}
        cung = vc.get('luong') == luong and vc.get('stage') == sc      # bấm Chạy ở tab này (việc có thể được bấm ở tab khác)
        ket_qua = (vc.get('ket_qua') or '') if cung else ''
        if status['returncode'] == 0:
            with st.container(border=True):
                k1, k2 = st.columns([4, 1], vertical_alignment='center')
                if kho_md and ket_qua:                   # kết quả nằm trên kho: mở trên Drive / tải về thay cho thư mục trên máy
                    lg = kho_ui.logic(paths.ROOT / ket_qua)
                    k1.success(f'{status["label"]} — xong sau {status["elapsed"]}. Kết quả trên kho: `{lg}`')
                    try:
                        url = kho_ui.link(lg)
                    except Exception:  # noqa: BLE001 — chỉ là nút mở; lỗi kho đã báo ở đầu trang
                        url = None
                    if url:
                        k2.link_button('Mở trên Drive', url, width='stretch')
                        ten, doc = kho_ui.tai_ve(lg)         # doc chỉ chạy khi bấm (luồng riêng của Streamlit), không đọc kho mỗi lượt vẽ
                        k2.download_button('⬇ Tải về', doc, file_name=ten, on_click='ignore', width='stretch', key=k('tai_ve_kho'),
                                           help=f'Lưu {ten} về máy này — đọc thẳng từ kho lúc bấm, không cần mở Drive')
                else:
                    k1.success(f'{status["label"]} — xong sau {status["elapsed"]}' + (f'. Kết quả: `{ket_qua}`' if ket_qua else ''))
                    if ket_qua and k2.button('📂 Mở thư mục', key=k('mo_thu_muc'), width='stretch'):
                        _mo_thu_muc(ket_qua)
                for ln in tt['ket_qua'][1:]:
                    st.caption(kho_ui.bo_vung_tam(ln) if kho_md else ln)      # kho: thư mục tạm trên máy đã xóa
                chi_tao_ra_soat = '--chi-tao-ra-soat' in status['argv'] or bool(cung and vc.get('chi_tao_ra_soat'))
                ke = commands.buoc_ke(sc, luong)
                if sc == 4 and not chi_tao_ra_soat:
                    kq4 = tien_trinh.tom_tat_ocr_don_vi(runner.tail(400))      # OCR theo đơn vị: thêm bao nhiêu, bỏ qua bao nhiêu
                    if kq4:
                        st.markdown(tien_trinh.cau_ket_qua_ocr_don_vi(kq4))
                    st.markdown('Tiếp theo: **[Rà soát OCR](ra_soat_ocr)** đối chiếu từng dòng mới với ảnh, rồi chọn **Bước 5 — Báo cáo '
                                'Excel** trên thanh bước để xuất (báo cáo gồm mọi hồ sơ của phiên; chọn "(cả xã)" ở thanh bên để gom '
                                'nhiều thôn).')
                elif sc == 2:
                    st.markdown('Tiếp theo: nhập cột vàng ở trang [Sổ theo dõi](so_theo_doi) rồi chạy **Bước 3 — Đơn Word**.')
                elif sc == 3:
                    st.caption('Luồng Excel xong — đơn Word trong bieu_mau/ của phiên.')
                elif sc == 5:
                    st.caption('Xong — Bước 5 cũng đánh dấu "Đã thu GCN" vào sổ theo dõi theo mã tờ-thửa (kết quả ở mục [5] của Log). Bàn giao file '
                               'báo cáo và thư mục hồ sơ của phiên (trang Hỏi đáp → Hướng dẫn chi tiết mục 7).')
                if ke is not None and stage != ke:       # sang bước kế một cú bấm (03/11/2026; trước: câu "chọn … trên thanh bước")
                    st.button(f'Sang {commands.nhan_buoc(ke, luong)}', icon=':material/arrow_forward:', key=k('sang_buoc'),
                              on_click=_sang_buoc, args=(k('stage_sel'), ke))
        else:
            with st.container(border=True):
                st.error(f'{status["label"]} — dừng vì lỗi sau {status["elapsed"]}. Dòng lỗi dưới đây và khối Log nói nguyên '
                         'nhân — sửa rồi bấm ▶ Chạy lại.')
                for ln in dict.fromkeys(filter(None, map(thong_bao.dong_log, tt['loi']))):   # bỏ Traceback / tên lỗi Python
                    st.markdown(f'`{ln}`')
    elif status['label'] and vt is None:
        goc = Path(str((status.get('argv') or [''])[0])).stem
        day_tiep = goc == 'chay_tren_kho'                                                   # "Đẩy tiếp lên kho" ở thanh bên
        trang = '[Báo cáo ngày](bao_cao_ngay)' if goc == 'bao_cao_ngay' else 'Bản đồ'      # việc của trang khác, không phải bước
        st.caption(f'Việc {"đang chạy" if status["running"] else "gần nhất"} là "{status["label"]}"'
                   + (' — log ở khối Log bên dưới.' if day_tiep else f' — log ở trang {trang}.'))
    elif status['label'] and not status['running']:      # bước của luồng kia đã xong
        st.caption(f'Việc gần nhất là "{status["label"]}" — kết quả và log ở trang {_ten_trang(vt[0])}.')

    # ==================================================================================================================
    # 5. Log
    # ==================================================================================================================
    if not status['running']:                    # lượt vẽ cả trang lúc rảnh (cả lượt _tien_do gọi khi việc xong): _log không st.rerun()
        st.session_state[k('was_running')] = False     # thêm một lần nữa (T5-106)
    with st.expander('Log', expanded=bool(status['label']) and cua_trang):
        # Log Bước 4 luôn gom theo hồ sơ — bỏ ô tích "Gom theo hồ sơ" (04/11/2026, người dùng: mặc định đã gom, không cần ô chọn)
        l1, l3 = st.columns([4, 1], vertical_alignment='center')
        l1.segmented_control('Hiện', ['Tất cả', 'Chỉ cảnh báo & lỗi'], default='Tất cả', key=k('loc_log'), label_visibility='collapsed')
        if status['log_file']:          # hàm: đọc lúc bấm (nút nằm ngoài fragment _log nên giá trị lúc vẽ là log lúc vừa bấm ▶ Chạy)
            l3.download_button('⬇ Tải log (.txt)', functools.partial(_tai_log, runner, status['log_file']),
                               file_name=logview.ten_tai(status['log_file']), mime='text/plain', on_click='ignore', width='stretch',
                               key=k('tai_log'))

        @st.fragment(run_every=1.0 if runner.is_running() else None)
        def _log():
            text = runner.tail(3000)
            if st.session_state.get(k('loc_log')) == 'Chỉ cảnh báo & lỗi':
                text = logview.chi_canh_bao(text)
            nhung.html(logview.render(text, True), height=520)
            if not runner.is_running() and st.session_state.get(k('was_running')):
                st.session_state[k('was_running')] = False
                st.rerun()
            if runner.is_running():
                st.session_state[k('was_running')] = True

        _log()
