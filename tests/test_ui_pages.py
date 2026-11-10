"""Khói thử các trang Streamlit bằng AppTest: trang chạy không lỗi với thư mục dữ liệu trống hoặc có dữ liệu giả."""

import re
import sys
from datetime import date
from pathlib import Path

import pytest

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, paths, tien_trinh  # noqa: E402
from conftest import pdf_gia  # noqa: E402

PAGES = ROOT / 'ui' / 'views'
TRANG_BUOC = (('1_luong_excel.py', 'excel'), ('2_luong_ocr.py', 'ocr'))      # hai trang Chạy bước, thân chung ui/trang/chay_buoc.py


def _run(page):
    at = AppTest.from_file(str(PAGES / page), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _tieu_de_buoc(at):
    """Tiêu đề khối tham số bên trái ('#### <nhãn bước>') — mỗi lượt đúng một khối."""
    return [m.value for m in at.markdown if m.value.startswith('#### ')]


def test_pages_render_on_empty_project(dia_ban_tam, monkeypatch):
    from ocr import llm_ocr
    from test_giao_dien_kho import lenh_khi_chay
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda: [])          # máy test không có khóa OCR
    for trang, luong in TRANG_BUOC:
        L = commands.LUONG[luong]
        at = _run(trang)
        assert not at.title                              # không còn tiêu đề đầu trang
        assert any(b.label == '▶ Chạy' for b in at.button)
        # luồng Excel chọn / đặt mã phiên; luồng OCR theo đơn vị (ô Tổ dân phố, "(cả xã)" → phường) — không ô mã phiên
        assert any(sb.label == 'Mã phiên đang làm' for sb in at.selectbox) == (luong == 'excel')
        assert not any(m.value.startswith('**Đơn vị OCR:**') for m in at.markdown)      # bỏ 04/11/2026
        # thanh bước của luồng (key theo luồng để hai trang không giẫm nhau), mở ở bước đầu của luồng: Excel Bước 0 (tên luồng trong
        # tiêu đề khối), OCR Bước 4 — luồng OCR không còn Bước 0 (02/11/2026)
        assert at.session_state[f'{luong}_stage_sel'] == L['buoc'][0]
        thanh = at.segmented_control(key=f'{luong}_stage_sel')
        assert len(thanh.options) == len(L['buoc']) and all(f'{s} · ' in o for s, o in zip(L['buoc'], thanh.options))
        assert _tieu_de_buoc(at) == [f'#### {commands.nhan_buoc(L["buoc"][0], luong)}']
        assert not any(m.value.startswith(('✅', '❌', '**Sẵn sàng?**', '**Địa bàn**')) for m in at.markdown)   # bỏ 03/11/2026
        assert not any(e.label in ('Bước này làm gì', 'Chi tiết kỹ thuật (cho quản trị)', 'Lịch sử chạy') for e in at.expander)
        if luong == 'excel':                             # luồng Excel: chỉ ô Excel, không đòi khóa OCR
            assert any(w.value.startswith('Chưa có Excel') for w in at.warning)
            assert not any(sb.label == 'Hồ sơ quét định OCR' for sb in at.selectbox)
            lenh = lenh_khi_chay(at, monkeypatch, 'excel')
            assert lenh.startswith('0_kiem_tra.py') and '--luong excel' in lenh, lenh          # lệnh Bước 0 của luồng
        else:                                            # luồng OCR: khung tải hồ sơ của đơn vị; máy không gọi được model → ▶ Chạy khóa
            assert any('không gọi được model OCR' in i.value for i in at.info) and at.button(key='ocr_chay').disabled
            assert at.file_uploader(key='ocr_tai_len_0').label == 'Chọn File'
            assert not any(sb.label == 'File TDP mới' for sb in at.selectbox)
        thanh.set_value(L['buoc'][1]).run()              # sang bước thứ hai của luồng: tiêu đề đổi, không lỗi
        assert not at.exception, at.exception
        assert _tieu_de_buoc(at) == [f'#### {commands.nhan_buoc(L["buoc"][1], luong)}']
        assert at.session_state[f'{luong}_stage_sel'] == L['buoc'][1]
    at = _run('3_ra_soat_ocr.py')
    assert any('Chưa có phiên Bước 4' in w.value and 'trang Chạy bước OCR' in w.value for w in at.warning)
    at = _run('4_so_theo_doi.py')
    assert any('Chưa có sổ theo dõi' in w.value and 'trang Chạy bước Excel' in w.value for w in at.warning)
    at = _run('5_ban_do.py')
    assert any('Chưa có bộ bản đồ nào' in i.value for i in at.info)       # một câu trong khối .dgn (T6-110: không thêm khung vàng)
    at = _run('6_huong_dan.py')                          # trang Hỏi đáp: câu hỏi theo nhóm + hướng dẫn chi tiết gập bên dưới
    assert any(e.label == 'Hai luồng là gì, bắt đầu ở trang nào?' for e in at.expander)
    assert any('Quy trình một phiên' in m.value for m in at.markdown)
    at = _run('7_bao_cao_ngay.py')                      # chưa có thon.json → không tạo được file theo mẫu
    assert any('Chưa có thôn / TDP' in w.value for w in at.warning) and not at.button and not dia_ban_tam.BAO_CAO_NGAY_PATH.exists()
    at = _run('9_tien_do.py')                           # trang Tiến độ: địa bàn trống vẫn có dòng ở bảng mọi địa bàn, không số liệu
    assert at.dataframe and 'chưa có dữ liệu' in str(at.dataframe[0].value)
    assert any('chưa có kết quả bước nào' in i.value for i in at.info) and not at.metric
    assert not (dia_ban_tam.DIA_BAN_DIR / 'tien_do').exists()           # không chụp mốc khi chưa có gì


def test_huong_dan_moi_muc_co_dung_mot_tieu_de():
    """Hướng dẫn chi tiết (trong trang Hỏi đáp) cắt nội dung theo '## <tiêu đề>' của mục chọn ở ô Mục: mỗi mục trong MUC (cả mục kho
    dữ liệu chung và Hỏi đáp) có đúng một tiêu đề như vậy; mục kho nói đủ việc người vận hành cần; mục Hỏi đáp dựng từ HOI_DAP có các
    câu chính của từng nhóm và giống từng chữ mục Hỏi đáp của HUONG_DAN_SU_DUNG.md; hoi_dap=False bỏ mục đó (trang đã vẽ riêng)."""
    from core import huong_dan
    md = huong_dan.noi_dung('t/p')
    for _, tieu_de in huong_dan.MUC:
        assert md.count(f'\n## {tieu_de}\n') == 1, tieu_de
    kho = md.split('\n## 3b. ')[1].split('\n## ')[0]
    for y in ('Đăng nhập Google', 'Giải phóng khóa của máy này', 'Tải lên kho hồ sơ đơn vị', 'Chọn Thư mục',
              'chỉ kéo PDF của hồ sơ chưa OCR', 'đã được sửa ở trình duyệt', 'không đổi tên, di chuyển, xóa file', '⬇ Tải về', tien_trinh.thanh_pha_kho('chay')):
        assert y in kho, y
    for y in ('Tiếp nhận cho nhiều máy', 'Tham gia OCR phiên đang chạy', 'Bảng điều phối', 'Chấm điểm theo bộ chuẩn'):
        assert y not in kho, y                                             # chế độ đã gỡ khỏi giao diện (29/10/2026)
    md_2c =(ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8').split('\n## 2c. ')[1].split('\n## ')[0]
    for dau in ('- **Đang chạy**: ', '- **Chạy xong**: '):                 # chạy bước trên kho: mục 2c và mục 3b cùng câu
        assert next(ln for ln in kho.split('\n') if ln.startswith(dau)) in md_2c.split('\n'), dau
    hoi_dap = md.split(f'\n## {dict(huong_dan.MUC)["hoi_dap"]}\n')[1].split('\n## ')[0]
    assert [h[4:] for h in hoi_dap.split('\n') if h.startswith('### ')] == huong_dan.NHOM_HOI_DAP == [
        'Chung', 'Luồng Excel đất đai (Bước 0–3, Sổ theo dõi)', 'Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)', 'Bản đồ',
        'Kho dữ liệu chung (Google Drive)']
    for y in ('**Mỗi bước cần gì, ra gì, chạy được khi nào?**\n\n| Bước |', '**Bước 1 gộp, lọc, phân loại thế nào?** Theo thứ tự:\n\n1. ',
              '**Khi nào một thửa được in đơn (Bước 3)?**', '**Máy nào chạy được OCR?**', '**Máy ghép người với thửa thế nào?**',
              '**Trang Bản đồ đọc file .dgn thế nào?**', '**Tờ bản đồ tải lên theo phường hay theo tổ dân phố?**',
              '**Vùng tạm là gì, có phải dọn không?**',
              '**Máy quản trị là máy nào, tạo địa bàn mới thế nào?**', 'bieu_mau/_cu_<giờ chạy>/', 'Tách: dòng chưa đạt sang sheet riêng'):
        assert y in hoi_dap, y
    assert all(f'**{q}**' in hoi_dap for _, q, _ in huong_dan.HOI_DAP) and hoi_dap.strip() == huong_dan.hoi_dap_markdown()
    tai_lieu = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    assert hoi_dap.strip() == tai_lieu.split('\n## 8. Hỏi đáp\n')[1].split('\n## ')[0].strip()
    khong = huong_dan.noi_dung('t/p', hoi_dap=False)
    assert '## 9. Hỏi đáp' not in khong and khong == md.split('\n## 9. Hỏi đáp\n')[0]


def test_hoi_dap_trang_tim_nhom_va_huong_dan_chi_tiet():
    """Trang Hỏi đáp: mỗi nhóm một subheader, mỗi câu một expander gập; ô Tìm câu hỏi lọc như tim_hoi_dap (không dấu), câu khớp mở
    sẵn, nhóm không còn câu biến mất, không khớp thì báo; hướng dẫn chi tiết nằm trong expander gập với ô Mục dạng danh sách thả
    xuống (mục đầu "Toàn bộ hướng dẫn", không có mục Hỏi đáp), chuyển qua lại các mục được, không còn nút tải .md, nội dung không
    lặp lại Hỏi đáp. Bản đóng gói (config.BAN_PHAT_HANH — bộ test cũng chạy trên đó) ẩn các câu chỉ cho quản trị."""
    import config
    from core import huong_dan
    quan_tri = not config.BAN_PHAT_HANH
    at = _run('6_huong_dan.py')
    assert [s.value for s in at.subheader] == huong_dan.NHOM_HOI_DAP
    assert [e.label for e in at.expander[:-1]] == [q for _, q, _ in huong_dan.tim_hoi_dap('', quan_tri)]
    assert not any(e.proto.expanded for e in at.expander)
    assert at.expander[0].markdown[0].value.startswith('| Bước |')
    hd = at.expander[-1]
    assert hd.label.startswith('📖 Hướng dẫn chi tiết') and not at.get('download_button')       # không còn nút tải .md
    assert list(at.selectbox(key='hd_muc').options) == ['Toàn bộ hướng dẫn'] + [t for k, t in huong_dan.MUC if k != 'hoi_dap']
    assert at.selectbox(key='hd_muc').value == 'Toàn bộ hướng dẫn' and not at.segmented_control
    assert any('Quy trình một phiên' in m.value for m in hd.markdown) and not any('## 9. Hỏi đáp' in m.value for m in hd.markdown)
    at.text_input(key='hd_tim').set_value('ep chay lai').run()
    assert not at.exception, at.exception
    khop = huong_dan.tim_hoi_dap('ep chay lai', quan_tri)
    assert [e.label for e in at.expander[:-1]] == [q for _, q, _ in khop] and all(e.proto.expanded for e in at.expander[:-1])
    assert [s.value for s in at.subheader] == [n for n, _ in huong_dan.hoi_dap_theo_nhom(khop)]
    assert at.caption[0].value == f'{len(khop)} câu khớp "ep chay lai"'
    at.text_input(key='hd_tim').set_value('xyz không có').run()
    assert len(at.expander) == 1 and not at.subheader and at.caption[0].value.startswith('Không có câu nào khớp')
    at.text_input(key='hd_tim').set_value('').run()
    at.selectbox(key='hd_muc').set_value('2. Chuẩn bị: quét và đặt tên file').run()
    assert not at.exception, at.exception
    md = [m.value for m in at.expander[-1].markdown]
    assert md[-1].startswith('## 2. Chuẩn bị') and not any('Quy trình một phiên' in m for m in md)
    at.selectbox(key='hd_muc').set_value('8. Lỗi thường gặp').run()                   # sang mục khác rồi quay lại được
    assert [m.value for m in at.expander[-1].markdown][-1].startswith('## 8. Lỗi thường gặp')
    at.selectbox(key='hd_muc').set_value('Toàn bộ hướng dẫn').run()
    md = [m.value for m in at.expander[-1].markdown]
    assert any('Quy trình một phiên' in m for m in md) and any('## 8. Lỗi thường gặp' in m for m in md)


def test_app_thanh_ben_thu_gon_con_bieu_tuong(dia_ban_tam, monkeypatch):
    """app.py: thanh bên luôn thu gọn khi tải trang (có hay chưa có địa bàn); CSS (st.html chỉ có <style>, không chiếm chỗ) giữ dải biểu tượng trang."""
    import streamlit as st
    goi, goc = [], st.set_page_config
    monkeypatch.setattr(st, 'set_page_config', lambda **kw: (goi.append(kw), goc(**kw)))
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert goi[-1]['initial_sidebar_state'] == 'collapsed'
    css = [h.proto.body for h in at.get('html')]
    assert any('[data-collapsed="true"]' in c and 'stSidebarNavLink' in c for c in css)
    assert any('stNavSectionHeader' in c and 'display: none' in c for c in css)     # tiêu đề mục luồng ẩn khi thu gọn
    # nút » mở thanh bên đặt vào dải thu gọn; header trong suốt, không che hàng đầu trang (03/11/2026)
    assert any('stExpandSidebarButton' in c and 'position: fixed' in c and 'stHeader' in c for c in css)
    # hai nút mở / thu thanh bên vẽ biểu tượng thanh bên bằng CSS thay mũi tên kép » « (10/11/2026): ẩn chữ ligature, khung + vạch dọc ::after
    assert any(re.search(r'stExpandSidebarButton"\], \[data-testid="stSidebarCollapseButton"\]\) \[data-testid="stIconMaterial"\] \{ font-size: 0;', c)
               and 'stIconMaterial"]::after { content: "";' in c for c in css)
    # thanh bên mở gọn để không phải cuộn (10/11/2026): mục trang đệm 3 px, vùng Địa bàn đệm 8 / 12 px thay 24 / 96 px — chỉ khi mở
    assert any('section[data-testid="stSidebar"]:not([data-collapsed="true"]) [data-testid="stSidebarUserContent"] { padding: 8px 0 12px; }' in c
               and ':not([data-collapsed="true"]) [data-testid="stSidebarNavLink"] { padding: 3px 10px; }' in c for c in css)
    # toast kiểu sonner (10/11/2026): thẻ trắng viền mảnh rộng 356 px, chữ đen — không còn nền tối #2f2f2f
    assert any('[data-testid="stToast"] { background: #fff; color: #0d0d0d; border: 1px solid #ececec;' in c and 'width: 356px' in c for c in css)
    assert not any('#2f2f2f' in c for c in css)
    # biểu tượng, chữ và nút × của toast thẳng tâm: bỏ lề âm của khối chữ, bỏ lề ô biểu tượng, canh giữa hàng nội dung và nút ×
    assert any('[data-testid="stToast"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }' in c
               and '[data-testid="stToast"] span:has(> [data-testid="stToastDynamicIcon"]) { margin: 0; }' in c
               and '[data-testid="stToast"] > div:first-child { align-items: center; }' in c and 'align-self: center; margin: 0; }' in c for c in css)
    # DOMPurify của frontend gỡ cả thẻ <style> khi nội dung (kể cả chú thích) có '<' liền chữ / '/' / '!' — rà soát T6-101
    assert not [s for c in css for s in re.findall(r'<style[^>]*>(.*?)</style>', c, flags=re.S) if re.search(r'<[/\w!]', s)]
    # luôn thu gọn khi tải trang dù trình duyệt nhớ lần mở trước (04/11/2026): script ghi đè stSidebarCollapsed-… và bấm « nếu đang mở
    js = [h for h in at.get('html') if h.proto.unsafe_allow_javascript]
    assert any('stSidebarCollapsed-' in h.proto.body and 'stSidebarCollapseButton' in h.proto.body for h in js)
    # cùng luật DOMPurify với <script>: bản đầu có "i<localStorage", "n<40" nên script bị gỡ, thanh bên vẫn mở (04/11/2026)
    from core import ra_soat
    kich_ban = [h.proto.body for h in js] + [ra_soat.BO_CUC_JS, ra_soat.DAN_NGAY_JS]
    assert not [s for c in kich_ban for s in re.findall(r'<script[^>]*>(.*?)</script>', c, flags=re.S) if re.search(r'<[/\w!]', s)]
    monkeypatch.setattr(dia_ban_tam, 'DIA_BAN', '')                 # chưa có địa bàn: trước 04/11/2026 mở sẵn, nay cũng thu gọn
    AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60).run()
    assert goi[-1]['initial_sidebar_state'] == 'collapsed'


@pytest.mark.ma_nguon
def test_ban_do_toan_man_hinh_bo_chieu_cao_khung_cot_phai():
    """Toàn màn hình (datFull trong JS bản đồ, không chạy được trong AppTest): cột phải ghim cao 100vh, khung st.container(height=560)
    bên trong (key cot_phai) phải bỏ chiều cao cố định — không thì nội dung cắt ở 560 px và cuộn riêng dù dưới còn trống (04/11/2026).
    Đọc chữ trong file trang → bỏ qua trên bản đóng gói (chỉ còn vỏ)."""
    src = (ROOT / 'ui' / 'views' / '5_ban_do.py').read_text(encoding='utf-8')
    assert "container(height=560, border=False, key='cot_phai')" in src
    assert "html.bdk-full.bdk-full-cot .st-key-cot_phai{height:auto!important;max-height:none!important" in src
    # ghim bằng lớp trên <html> trang cha (không gắn style lên frameElement): iframe mới khi đổi tờ ghim ngay lúc chèn, không lộ
    # thanh bên trái ~0,4 s (04/11/2026)
    assert "GOC.classList.toggle('bdk-full', !!bat)" in src and "fr.style.setProperty('position'" not in src
    # phần tử chứa bản đồ không mờ khi trang chạy lại: opacity < 1 nhốt iframe trong tầng xếp riêng, thanh bên trái nổi lên (04/11/2026)
    assert "'html.bdk-full [data-stale]:has(' + SEL_FR + '){opacity:1!important;transition:none!important}'" in src

def test_app_bao_doc_ban_do_xong_o_trang_khac(dia_ban_tam, monkeypatch, tmp_path):
    """Đọc bản đồ xong lúc đang ở trang khác: thông báo nổi một lần + khối nhắc ở thanh bên kèm link sang trang Bản đồ; trang Bản đồ
    đã hiện kết quả (doc_xong_da_xem) thì thôi; việc xong quá 30 phút trước thì không nhắc."""
    from datetime import datetime, timedelta
    from core import runner as R
    from test_ban_do import LOG_DOC_KHO
    r = R.JobRunner(log_dir=tmp_path)
    r.label, r.returncode, r._finished = 'Đọc bản đồ', 0, 3
    r.started_at, r.ended_at = datetime.now() - timedelta(minutes=6), datetime.now()
    r._lines.extend(LOG_DOC_KHO.splitlines())
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert [s.value for s in at.sidebar.success] == ['Đọc bản đồ xong: Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo']
    assert [t.value for t in at.toast] == ['Đọc bản đồ xong — Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo']
    at.run()
    assert not at.toast and at.sidebar.success                                      # thông báo nổi một lần, khối nhắc còn
    at.session_state['doc_xong_da_xem'] = 3                                         # trang Bản đồ đã hiện kết quả
    at.run()
    assert not at.sidebar.success
    r.ended_at, r._finished = datetime.now() - timedelta(hours=1), 4
    at.run()
    assert not at.sidebar.success and not at.toast


def test_chay_buoc_loc_phien_theo_luong(dia_ban_tam):
    """Ô 'Mã phiên đang làm' (trang Excel) chỉ liệt kê phiên của luồng (có Bước 1; phiên OCR không vào; phiên trống có); caption 'Đã có'
    chỉ kể bước của luồng đó. Trang OCR không có ô này: phiên là ocr_<đơn vị>, caption 'Đã có' kể bước của phiên đó."""
    td = dia_ban_tam.thu_muc_dot('dot_x')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / dia_ban_tam.PHAN_LOAI_FILE).write_bytes(b'')
    td = dia_ban_tam.thu_muc_dot('dot_o')
    td['HO_SO'].mkdir(parents=True)
    td['MANIFEST'].write_text('{}', encoding='utf-8')
    dia_ban_tam.thu_muc_dot('dot_trong')['DOT'].mkdir()
    at = _run('1_luong_excel.py')
    chon = next(sb for sb in at.selectbox if sb.label == 'Mã phiên đang làm')
    assert 'dot_x' in chon.options and 'dot_trong' in chon.options and 'dot_o' not in chon.options
    chon.select('dot_x').run()
    assert not at.exception, at.exception
    assert any('Đã có: Bước 1' in c.value for c in at.caption)
    at = _run('2_luong_ocr.py')
    assert not any(sb.label == 'Mã phiên đang làm' for sb in at.selectbox)
    td = dia_ban_tam.thu_muc_dot('ocr_p')                 # đơn vị "(cả xã)" của địa bàn t/p (chưa nhớ tên có dấu) → p
    td['HO_SO'].mkdir(parents=True)
    td['MANIFEST'].write_text('{}', encoding='utf-8')
    at.run()
    assert not any('Đã có:' in c.value for c in at.caption), [c.value for c in at.caption]      # trang OCR bỏ dòng Đã có 04/11/2026


def test_chay_buoc_viec_cua_luong_kia(dia_ban_tam, monkeypatch):
    """Một việc một lúc cho cả ứng dụng: bước của luồng kia đang chạy → trang này chỉ cảnh báo (link sang trang kia), nút Chạy khóa;
    xong rồi → khung kết quả + "Tiếp theo" chỉ ở trang của luồng đó, trang kia nhắc một dòng. Nhận diện việc từ argv (commands.viec_thuoc)."""
    from core.runner import get_runner
    r = get_runner()
    monkeypatch.setattr(r, 'tail', lambda n=400: '✅ xong\n--- kết thúc, mã thoát 0 ---')
    monkeypatch.setattr(r, 'is_running', lambda: True)
    monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 4 — OCR hồ sơ quét', 'argv': ['4_ocr_processor.py', '--dot', 'b1'],
                                              'elapsed': '0 phút 5 giây', 'returncode': None, 'log_file': ''})
    at = _run('1_luong_excel.py')
    assert any(w.value.startswith('Đang chạy Bước 4') and '[Chạy bước OCR](luong_ocr)' in w.value for w in at.warning)
    assert all(b.disabled for b in at.button if b.label == '▶ Chạy') and not at.status
    at = _run('2_luong_ocr.py')
    assert any(s.label.startswith('Đang chạy Bước 4') for s in at.status) and not any(w.value.startswith('Đang chạy') for w in at.warning)
    monkeypatch.setattr(r, 'is_running', lambda: False)
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 2 — Sổ theo dõi', 'argv': ['2_gcn_tracker.py', '--input', 'x'],
                                              'elapsed': '0 phút 9 giây', 'returncode': 0, 'log_file': ''})
    at = _run('1_luong_excel.py')
    assert any(s.value.startswith('Bước 2 — Sổ theo dõi — xong') for s in at.success)
    assert any('[Sổ theo dõi](so_theo_doi)' in m.value and 'Bước 3' in m.value for m in at.markdown)
    assert at.button(key='excel_sang_buoc').label == 'Sang Bước 3 — Đơn Word'          # nút sang bước kế (03/11/2026)
    at = _run('2_luong_ocr.py')
    assert not at.success and any('Việc gần nhất là "Bước 2 — Sổ theo dõi"' in c.value and 'Chạy bước Excel' in c.value for c in at.caption)
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 4 — OCR hồ sơ quét', 'argv': ['4_ocr_processor.py', '--dot', 'b1', '--chi-tao-ra-soat'],
                                              'elapsed': '0 phút 2 giây', 'returncode': 0, 'log_file': ''})
    at = _run('2_luong_ocr.py')                       # chỉ tạo lại bảng rà soát: không gợi Rà soát OCR, trỏ sang Bước 5
    assert not any('Rà soát OCR' in m.value for m in at.markdown if m.value.startswith('Tiếp theo'))   # (mô tả Bước 4 cũng có chữ)
    assert at.button(key='ocr_sang_buoc').label == 'Sang Bước 5 — Báo cáo Excel'       # trước: câu "Tiếp theo: chọn **Bước 5…"
    # OCR theo đơn vị xong: câu "Đã OCR thêm K hồ sơ, bỏ qua M đã có" đọc từ khối ✅ của log + gợi ý Rà soát rồi Bước 5
    log4 = ('[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên)\n   • 3 hồ sơ đã OCR ở phiên ocr_p — bỏ qua: HS1, HS2, HS3\n'
            '✅ HOÀN THÀNH OCR ĐƠN VỊ P: 2 hồ sơ mới (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)\n📁 x\n'
            '   Bỏ qua 3 hồ sơ đã OCR (1 có file khác bản đã OCR); phiên ocr_p có 5 hồ sơ, 7 dòng người–thửa\n--- kết thúc, mã thoát 0 ---')
    monkeypatch.setattr(r, 'tail', lambda n=400: log4)
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 4 — OCR hồ sơ quét', 'argv': ['4_ocr_processor.py', '--don-vi', 'p'],
                                              'elapsed': '0 phút 7 giây', 'returncode': 0, 'log_file': ''})
    at = _run('2_luong_ocr.py')
    assert any(m.value.startswith('Đã OCR thêm 2 hồ sơ, bỏ qua 3 đã có — phiên ocr_p có 5 hồ sơ. 1 hồ sơ đã OCR có PDF khác') for m in at.markdown)
    assert any('Rà soát OCR' in m.value and 'Bước 5 — Báo cáo Excel' in m.value for m in at.markdown if m.value.startswith('Tiếp theo'))
    monkeypatch.setattr(r, 'tail', lambda n=400: log4.split('✅')[0] + '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị p; tải hồ sơ vào x rồi chạy lại)\n')
    at = _run('2_luong_ocr.py')
    assert any(m.value.startswith('Không có hồ sơ mới cần OCR — bỏ qua 3 hồ sơ đã có.') for m in at.markdown)


TEP_PDF = 'application/pdf'


def test_chay_buoc_ocr_ten_don_vi_khong_dung_duoc(dia_ban_tam):
    """Tên tổ không đặt được tên thư mục / mã phiên (config.loi_don_vi — ví dụ có '/'): trang OCR báo đỏ kèm cách đổi, không vẽ tiếp
    (không lệnh nào chạy với tên đó), không traceback."""
    dia_ban_tam.luu_tdp('t/p', 'Xóm 1/2')
    at = _run('2_luong_ocr.py')
    assert any('không dùng được' in e.value and 'ô "Thôn / TDP"' in e.value for e in at.error), [e.value for e in at.error]
    assert not any(b.label == '▶ Chạy' for b in at.button)


def test_chay_buoc_ocr_theo_don_vi_tren_may(dia_ban_tam, monkeypatch):
    """Chế độ máy, OCR theo đơn vị tổ (ô Tổ dân phố ở thanh bên): tải lên nhiều PDF + ZIP và cả thư mục (tên kèm đường dẫn tương đối) →
    data/<địa bàn>/dau_vao/ho_so_quet/<đơn vị>/<Mã>/ trên máy, tên sai bị từ chối kèm lý do, tải thêm lần sau cũng vào đơn vị đó;
    chú thích Bước 4 đếm hồ sơ / đã OCR / sẽ OCR; Bước 4 chỉ "OCR mới" + "Chỉ tạo lại bảng rà soát", không chữ của chế độ đã ẩn; ▶ Chạy có
    --don-vi, tích Ép chạy lại thì có --ghi-de và câu OCR lại tất cả."""
    import io
    import zipfile
    from test_giao_dien_kho import CHU_CHE_DO_AN, chu_tren_trang, lenh_khi_chay
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    cfg = dia_ban_tam
    cfg.luu_tdp('t/p', 'Bích Động')
    nguon = cfg.thu_muc_nguon_ocr('Bích Động')
    at = _run('2_luong_ocr.py')
    assert not any('Tải hồ sơ' in e.label for e in at.expander)            # nút 📎 thay khung gập, bỏ đoạn hướng dẫn (04/11/2026)
    assert [f.label for f in at.file_uploader] == ['Chọn File', 'Chọn Thư mục']   # menu 📎 (04/11/2026)
    assert at.selectbox(key='ocr_mode4').label == 'Chế độ'              # cùng hàng với nút 📎 (help: Tải lên hồ sơ đơn vị …)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('HS3/GT.pdf', b'%PDF 3t')
        z.writestr('HS3/HS3 - GCN.pdf', b'%PDF 3g')
    at.file_uploader(key='ocr_tai_len_0').set_value([('HS1 - GCN.pdf', b'%PDF 1g', TEP_PDF), ('bo.zip', buf.getvalue(), 'application/zip'),
                                                     ('scan_001.pdf', b'%PDF sai', TEP_PDF)])
    at.file_uploader(key='ocr_tai_len_tm_0').set_value([('Quét 29-10/HS2/GCN.pdf', b'%PDF 2g', TEP_PDF),
                                                        ('Quét 29-10/HS2/GT_1.pdf', b'%PDF 2t', TEP_PDF)])
    at.run()                                                              # chọn xong là tải luôn
    assert not at.exception, at.exception
    assert [s.value for s in at.success] == ['Đã nhận 5 file của 3 hồ sơ vào dau_vao/ho_so_quet/Bích Động/: HS1, HS2, HS3']
    assert any(w.value.startswith('Bỏ qua 1 file:\n- `scan_001.pdf`: tên file không đúng cú pháp') for w in at.warning)
    assert sorted(p.relative_to(nguon).as_posix() for p in nguon.rglob('*.pdf')) == [
        'HS1/HS1 - GCN.pdf', 'HS2/HS2 - GCN.pdf', 'HS2/HS2 - GT_1.pdf', 'HS3/HS3 - GCN.pdf', 'HS3/HS3 - GT.pdf']
    assert any(c.value.startswith('Đơn vị có 3 hồ sơ, 0 đã OCR — lần này OCR 3 hồ sơ chưa OCR') for c in at.caption)
    assert '4_ocr_processor.py --don-vi Bích Động --engine llm' in lenh_khi_chay(at, monkeypatch, 'ocr')   # mở ở Bước 4 (không còn Bước 0)
    at.file_uploader(key='ocr_tai_len_1').set_value([('HS1 - GCN.pdf', b'%PDF khac', TEP_PDF), ('HS4 - GT.pdf', b'%PDF 4t', TEP_PDF)])
    at.run()                                                              # tải thêm: vào cùng đơn vị, file đã có không bị đè
    assert [s.value for s in at.success] == ['Đã nhận 1 file của 1 hồ sơ vào dau_vao/ho_so_quet/Bích Động/: HS4']
    assert any('KHÁC nội dung — không đè' in w.value for w in at.warning)
    assert (nguon / 'HS1' / 'HS1 - GCN.pdf').read_bytes() == b'%PDF 1g'

    da = cfg.thu_muc_dot('ocr_bich_dong')['HO_SO'] / 'HS1'                   # HS1 đã OCR ở phiên của đơn vị
    da.mkdir(parents=True)
    (da / 'HS1.json').write_text('{}', encoding='utf-8')
    cfg.thu_muc_dot('ocr_bich_dong')['MANIFEST'].write_text('{}', encoding='utf-8')
    at.segmented_control(key='ocr_stage_sel').set_value(4).run()
    assert not at.exception, at.exception
    assert list(at.selectbox(key='ocr_mode4').options) == ['OCR mới', 'OCR đơn ĐKĐĐ (chưa có GCN)', 'Chỉ tạo lại bảng rà soát']
    chu = chu_tren_trang(at)
    assert not [x for x in CHU_CHE_DO_AN if x in chu], [x for x in CHU_CHE_DO_AN if x in chu]
    assert any(c.value.startswith('Đơn vị có 4 hồ sơ, 1 đã OCR — lần này OCR 3 hồ sơ chưa OCR') for c in at.caption)
    lenh = lenh_khi_chay(at, monkeypatch, 'ocr')
    assert '4_ocr_processor.py --don-vi Bích Động --engine llm' in lenh and '--dot' not in lenh and '--ghi-de' not in lenh
    at.checkbox(key='ocr_ghi_de4_ocr_bich_dong').check().run()
    assert any('Ép chạy lại: OCR lại tất cả 4 hồ sơ (cả 1 đã OCR)' in c.value for c in at.caption)
    assert any(w.value.startswith('Ép chạy lại: kết quả OCR cũ của phiên "ocr_bich_dong"') for w in at.warning)
    assert '--ghi-de' in lenh_khi_chay(at, monkeypatch, 'ocr')
    at.selectbox(key='ocr_mode4').set_value('Chỉ tạo lại bảng rà soát').run()
    assert not at.exception, at.exception
    assert next(s for s in at.selectbox if s.label == 'Phiên cần dựng lại bảng rà soát').value == 'ocr_bich_dong'
    assert '4_ocr_processor.py --dot ocr_bich_dong --chi-tao-ra-soat' in lenh_khi_chay(at, monkeypatch, 'ocr')


def test_chay_buoc_ocr_ep_chay_lai_tu_bo_tich_sau_khi_chay(dia_ban_tam, monkeypatch):
    """RV-3: tích "Ép chạy lại" rồi ▶ Chạy → lệnh có --ghi-de một lần; lượt sau ô tự bỏ tích, nên tải thêm rồi ▶ Chạy (luồng khuyến
    khích) không dời bảng đã kiểm vào _cu_ và không OCR lại cả đơn vị."""
    from core.runner import get_runner
    from ocr import ingest
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    cfg = dia_ban_tam
    cfg.luu_tdp('t/p', 'Bích Động')
    ingest.luu_tai_len([('HS1 - GCN.pdf', b'%PDF 1g'), ('HS2 - GCN.pdf', b'%PDF 2g')], cfg.thu_muc_nguon_ocr('Bích Động'))
    da = cfg.thu_muc_dot('ocr_bich_dong')['HO_SO'] / 'HS1'
    da.mkdir(parents=True)
    (da / 'HS1.json').write_text('{}', encoding='utf-8')
    goi = []
    monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
    at = _run('2_luong_ocr.py')
    at.segmented_control(key='ocr_stage_sel').set_value(4).run()
    at.checkbox(key='ocr_ghi_de4_ocr_bich_dong').check().run()
    at.button(key='ocr_chay').click().run()
    assert not at.exception, at.exception
    assert len(goi) == 1 and '--ghi-de' in goi[0]
    assert at.checkbox(key='ocr_ghi_de4_ocr_bich_dong').value is False
    at.button(key='ocr_chay').click().run()
    assert not at.exception, at.exception
    assert len(goi) == 2 and '--ghi-de' not in goi[1]


def test_chay_buoc_ocr_khoa_tai_len_khi_buoc4_cua_don_vi_dang_chay(dia_ban_tam, monkeypatch):
    """RV-7: Bước 4 (hay Bước 0) của đơn vị đang chạy → nút ⬆ Tải lên của đơn vị đó bị khóa kèm lý do (script đã liệt kê nguồn, file tải
    vào giữa chừng không được tính); đơn vị khác vẫn tải được."""
    from core.runner import get_runner
    r = get_runner()
    argv = ['chay_tren_kho.py', '--buoc', '4', '--', '4_ocr_processor.py', '--don-vi', 'Bích Động', '--engine', 'llm']
    monkeypatch.setattr(r, 'is_running', lambda: True)
    monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 4 — OCR', 'argv': argv, 'elapsed': '0 phút 3 giây',
                                              'returncode': None, 'log_file': ''})
    monkeypatch.setattr(r, 'tail', lambda so=400: '')
    assert commands.don_vi_cua_viec(r.status()) == 'Bích Động'
    assert commands.don_vi_cua_viec({**r.status(), 'running': False}) is None
    for tdp, khoa in (('Bích Động', True), ('Tổ 3', False)):
        dia_ban_tam.luu_tdp('t/p', tdp)
        at = _run('2_luong_ocr.py')
        assert at.file_uploader(key='ocr_tai_len_0').disabled == khoa             # chọn xong là tải: đang khóa thì ô tắt
        if not khoa:
            at.file_uploader(key='ocr_tai_len_0').set_value([('HS3 - GCN.pdf', b'%PDF 3', TEP_PDF)])
            at.run()
            assert not at.exception, at.exception
            assert any(s.value.startswith('Đã nhận 1 file') for s in at.success)
        assert any('đang chạy cho đơn vị Bích Động' in c.value for c in at.caption) == khoa


def test_app_tdp_doi_o_tab_khac_theo_tdp_moi_va_bao(dia_ban_tam):
    """RV-11: tab khác vừa đổi Tổ dân phố (cũng là đơn vị OCR) → tab này theo TDP mới, báo rõ thao tác vừa bấm KHÔNG được thực hiện,
    và KHÔNG ghi ngược TDP cũ vào cấu hình (trước đây hai tab giành nhau, cú bấm bị nuốt không một lời). Tab tự đổi thì không báo."""
    cfg = dia_ban_tam
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='tdp_chon').value == '(cả xã)'
    cfg.luu_tdp('t/p', 'Bích Động')                                       # tab khác đổi
    at.run()
    assert not at.exception, at.exception
    assert any(w.value.startswith('Thôn / TDP vừa được đổi ở tab khác: (cả xã) → Bích Động') for w in at.warning), \
        [w.value for w in at.warning]
    assert at.selectbox(key='tdp_chon').value == 'Bích Động' and cfg.chon_tdp('t/p') == 'Bích Động'
    at.run()
    assert not any('Thôn / TDP vừa được đổi' in w.value for w in at.warning)
    at.selectbox(key='tdp_chon').select('(cả xã)').run()                   # tab này tự đổi
    assert not at.exception, at.exception
    assert cfg.chon_tdp('t/p') == '' and not any('Thôn / TDP vừa được đổi' in w.value for w in at.warning)


def _hop_dia_ban(at, tinh=None, phuong=None, bam=None):
    """Hộp Thêm địa bàn (st.dialog, mở bằng nút ＋): trình duyệt chỉ chạy lại hộp khi gõ, còn AppTest chạy lại cả trang — nên đặt ô,
    bấm nút trong hộp và bấm lại ＋ (để hộp còn mở) trong cùng một lượt."""
    if tinh is not None:
        at.text_input(key='dia_ban_tinh').set_value(tinh)
        at.text_input(key='dia_ban_phuong').set_value(phuong)
    if bam:
        at.button(key=bam).click()
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, at.exception


def test_app_tao_dia_ban_chuyen_sang_dia_ban_moi(dia_ban_tam):
    """Nút ＋ cạnh ô Địa bàn mở hộp Thêm địa bàn: tạo thư mục rồi chuyển hẳn sang địa bàn mới — ô Địa bàn (nhãn là tên có dấu vừa gõ),
    config, cau_hinh.json, ô Tổ dân phố về "(cả xã)". Trước 25/10/2026 ô Địa bàn (có key) vẫn giữ địa bàn cũ nên lượt sau app "đổi ngược"
    về địa bàn cũ: bấm xong không thấy gì đổi. Đổi lại bằng ô Địa bàn thì ô Tổ dân phố lấy lại TDP đã lưu của địa bàn đó."""
    import json
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('d1')                        # t/p có một phiên Bước 1 gắn TDP "Bích Động", TDP đó đang được chọn
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    (td['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({'tdp': 'Bích Động'}), encoding='utf-8')
    cfg.luu_tdp('t/p', 'Bích Động')
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='dia_ban_chon').value == 't/p' and at.selectbox(key='tdp_chon').value == 'Bích Động'
    assert not any(t.key == 'dia_ban_tinh' for t in at.text_input)   # ô tỉnh / phường chỉ có trong hộp thoại, không nằm sẵn ở thanh bên
    assert at.button(key='dia_ban_them').proto.icon == ':material/add:'   # biểu tượng Material, không dùng ký tự ＋ (hiện sai font)
    _hop_dia_ban(at)
    assert at.button(key='dia_ban_tao').disabled      # chưa gõ tên: nút Tạo khóa
    _hop_dia_ban(at, 'Bắc Ninh $(x)', 'Cẩm Lý')       # ký tự ngoài chữ, số, dấu cách, . , - ( ): báo lỗi, nút khóa
    assert at.button(key='dia_ban_tao').disabled and any('chỉ gồm chữ, số' in e.value for e in at.error)
    _hop_dia_ban(at, 'Bắc  Ninh ', 'Cẩm Lý')
    assert any('data/bac_ninh/cam_ly/dau_vao/' in c.value for c in at.caption) and not at.button(key='dia_ban_tao').disabled
    _hop_dia_ban(at, 'Bắc  Ninh ', 'Cẩm Lý', bam='dia_ban_tao')
    assert not any(t.key == 'dia_ban_tinh' for t in at.text_input)   # tạo xong hộp đóng
    assert cfg.DIA_BAN == 'bac_ninh/cam_ly' and (cfg.DATA_ROOT / 'data' / 'bac_ninh' / 'cam_ly' / 'dau_vao' / 'excel').is_dir()
    assert at.selectbox(key='dia_ban_chon').value == 'bac_ninh/cam_ly'
    # hai ô Tỉnh › Phường / xã (02/11/2026): nhãn có dấu; t/p tạo bằng tên không dấu; ô xã chỉ có xã của tỉnh đang chọn
    assert at.selectbox(key='tinh_chon').options == ['Bắc Ninh', 't'] and at.selectbox(key='dia_ban_chon').options == ['Cẩm Lý']
    assert at.selectbox(key='tdp_chon').value == '(cả xã)' and at.selectbox(key='tdp_chon').options == ['(cả xã)']
    ch = json.loads((cfg.DATA_ROOT / 'data' / 'cau_hinh.json').read_text(encoding='utf-8'))
    assert ch['dia_ban'] == 'bac_ninh/cam_ly' and not ch['tdp'].get('bac_ninh/cam_ly')     # không ghi nhầm TDP của địa bàn cũ
    assert ch['ten_dia_ban'] == {'bac_ninh/cam_ly': ['Bắc Ninh', 'Cẩm Lý']}                # khoảng trắng thừa đã bỏ
    at.run()
    assert not at.exception, at.exception
    assert cfg.DIA_BAN == 'bac_ninh/cam_ly' and at.selectbox(key='dia_ban_chon').value == 'bac_ninh/cam_ly'   # lượt sau không đổi ngược
    at.selectbox(key='tinh_chon').select('t').run()              # đổi tỉnh → sang xã đầu tiên của tỉnh đó
    assert not at.exception, at.exception
    assert cfg.DIA_BAN == 't/p' and at.selectbox(key='dia_ban_chon').value == 't/p' and at.selectbox(key='tdp_chon').value == 'Bích Động'
    assert json.loads((cfg.DATA_ROOT / 'data' / 'cau_hinh.json').read_text(encoding='utf-8'))['dia_ban'] == 't/p'


def test_chay_buoc_thanh_buoc_bieu_tuong_va_nut_sang_buoc_ke(dia_ban_tam, monkeypatch):
    """Thanh bước (03/11/2026): không hiện nhãn "Bước" / nút ? (label_visibility collapsed); mỗi bước một biểu tượng trạng thái có màu
    (tien_trinh.nhan_thanh_buoc — Bước 0 chỉ kiểm, bước chưa chạy vòng xám), tiêu đề bước kèm nhãn trạng thái (st.badge); việc gần nhất là
    Bước 1 xong → khung kết quả có nút "Sang Bước 2 — Sổ theo dõi", bấm là thanh bước chuyển sang Bước 2 (callback gán key trước khi vẽ
    lại) và nút ẩn."""
    from core.runner import get_runner
    r = get_runner()
    monkeypatch.setattr(r, 'is_running', lambda: False)
    monkeypatch.setattr(r, 'tail', lambda n=400: '✅ HOÀN THÀNH\n--- kết thúc, mã thoát 0 ---')
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 1 — Gộp, lọc, phân loại', 'elapsed': '0 phút 3 giây',
                                              'argv': ['1_process_land_data.py', '--dot', 'p1'], 'returncode': 0, 'log_file': ''})
    at = _run('1_luong_excel.py')
    thanh = at.segmented_control(key='excel_stage_sel')
    assert thanh.label == 'Bước' and thanh.proto.label_visibility.value == 2 and not thanh.help     # nhãn "Bước" + ? ẩn (COLLAPSED)
    nhan = list(thanh.options)
    assert nhan == [':gray[:material/checklist:] 0 · Kiểm tra'] + [f':gray[:material/radio_button_unchecked:] {s} · {t}'
                                                                  for s, t in ((1, 'Phân loại'), (2, 'Sổ theo dõi'), (3, 'Đơn Word'))], nhan
    assert any(m.value == ':gray-badge[:material/checklist: Chỉ kiểm tra, không tạo file]' for m in at.markdown)
    assert not [c for c in at.checkbox if c.label == 'Gom theo hồ sơ']     # log luôn gom theo hồ sơ, không còn ô tích (04/11/2026)
    assert not any(m.value.startswith('Tiếp theo: chọn') for m in at.caption)
    nut = at.button(key='excel_sang_buoc')
    assert nut.label == 'Sang Bước 2 — Sổ theo dõi' and nut.proto.icon == ':material/arrow_forward:'
    nut.click().run()
    assert not at.exception, at.exception
    assert at.session_state['excel_stage_sel'] == 2 and _tieu_de_buoc(at) == ['#### Bước 2 — Sổ theo dõi']
    assert any(m.value == ':gray-badge[:material/radio_button_unchecked: Chưa chạy]' for m in at.markdown)
    assert not any(b.key == 'excel_sang_buoc' for b in at.button)
    assert tien_trinh.nhan_thanh_buoc(4, 'xong') == ':green[:material/check_circle:] 4 · OCR'
    assert tien_trinh.nhan_thanh_buoc(5, 'dang') == ':orange[:material/timelapse:] 5 · Báo cáo'


@pytest.mark.ma_nguon
def test_bieu_tuong_trang_la_material():
    """Thanh bên kiểu ChatGPT (03/11/2026): mọi st.Page / st.page_link của app.py lấy biểu tượng từ ICON — Material Symbols đơn sắc
    (':material/<tên>:'), không emoji; dải thu gọn 60 px chỉnh cỡ stIconMaterial."""
    import ast
    nguon = (ROOT / 'ui' / 'app.py').read_text(encoding='utf-8')
    t = ast.parse(nguon)
    icon = ast.literal_eval(next(n.value for n in ast.walk(t) if isinstance(n, ast.Assign)
                                 and any(getattr(x, 'id', '') == 'ICON' for x in n.targets)))
    assert icon and all(v.startswith(':material/') and v.endswith(':') for v in icon.values()), icon
    goi = [n for n in ast.walk(t) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') in ('Page', 'page_link')]
    kw = [k.value for n in goi for k in n.keywords if k.arg == 'icon']
    assert goi and len(kw) == len(goi), 'st.Page / st.page_link thiếu icon'
    assert all(isinstance(v, ast.Subscript) and getattr(v.value, 'id', '') == 'ICON' and v.slice.value in icon for v in kw)
    assert '[data-testid="stIconMaterial"] { font-size: 20px' in nguon


def test_app_hop_them_dia_ban_gap_dia_ban_da_co_thi_chuyen_sang(dia_ban_tam):
    """Địa bàn tạo từ trước bằng tên không dấu, không có trong bảng tên chuẩn (config.TEN_TINH_CHUAN / TEN_XA_CHUAN) hiện tên thư mục ở
    ô Địa bàn; có trong bảng thì hiện tên chuẩn (Bắc Ninh › Cẩm Lý — 03/11/2026). Gõ tên có dấu của nó trong hộp Thêm địa bàn → nút
    thành "Chuyển sang": chuyển sang địa bàn đó, không tạo thư mục mới, từ đó ô Địa bàn hiện tên có dấu đã gõ."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('vung_thu', 'xa_moi', root=cfg.DATA_ROOT)
    cfg.tao_dia_ban('bac_ninh', 'cam_ly', root=cfg.DATA_ROOT)
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='tinh_chon').options == ['Bắc Ninh', 't', 'vung_thu'] and at.selectbox(key='dia_ban_chon').options == ['p']
    _hop_dia_ban(at)
    _hop_dia_ban(at, 'Vùng Thử', 'Xã Mới')
    assert at.button(key='dia_ban_tao').label == 'Chuyển sang' and any('Đã có `data/vung_thu/xa_moi/`' in c.value for c in at.caption)
    _hop_dia_ban(at, 'Vùng Thử', 'Xã Mới', bam='dia_ban_tao')
    assert cfg.DIA_BAN == 'vung_thu/xa_moi' and at.selectbox(key='dia_ban_chon').value == 'vung_thu/xa_moi'
    assert at.selectbox(key='tinh_chon').options == ['Bắc Ninh', 't', 'Vùng Thử'] and at.selectbox(key='dia_ban_chon').options == ['Xã Mới']
    at.selectbox(key='tinh_chon').set_value('bac_ninh').run()
    assert not at.exception, at.exception
    assert cfg.DIA_BAN == 'bac_ninh/cam_ly' and at.selectbox(key='dia_ban_chon').options == ['Cẩm Lý']
    assert cfg.liet_ke_dia_ban(cfg.DATA_ROOT) == ['bac_ninh/cam_ly', 't/p', 'vung_thu/xa_moi']


def test_map_page_chi_thay_to_cua_dia_ban_dang_chon(dia_ban_tam):
    """Tờ bản đồ nằm trong data/<địa bàn>/ban_do/<bộ>/ (file .dgn tải lên vào data/<địa bàn>/dau_vao/ban_do/<bộ>/): trang Bản đồ chỉ liệt kê
    tờ của địa bàn đang chọn; đổi địa bàn là danh sách tờ đổi theo, không lẫn tờ địa bàn khác."""
    import json
    cfg = dia_ban_tam
    root, mau = cfg.DATA_ROOT, cfg.PROJECT_ROOT

    def _ghi_to(dia_ban, so):
        cfg.dat_dia_ban(dia_ban, root=root, root_mau=mau)
        tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
        tm['JSON'].mkdir(parents=True, exist_ok=True)
        (tm['JSON'] / f'{so}.json').write_text(json.dumps(_to_json(so, [_thua(1, 0)])), encoding='utf-8')

    cfg.tao_dia_ban('u', 'q', root=root)
    _ghi_to('u/q', 82)
    _ghi_to('t/p', 81)                                 # kết thúc ở t/p — địa bàn của fixture

    def _to(at):
        return [o.split(' ')[0] for o in next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ').options]

    assert _to(_run('5_ban_do.py')) == ['81']
    cfg.dat_dia_ban('u/q', root=root, root_mau=mau)
    assert _to(_run('5_ban_do.py')) == ['82']
    assert cfg.thu_muc_bo_ban_do('sau_quy_hoach')['DGN'] == root / 'data' / 'u' / 'q' / 'dau_vao' / 'ban_do' / 'sau_quy_hoach'


def test_review_page_with_fake_batch(dia_ban_tam):
    """Trang Rà soát OCR với đợt giả (cấu trúc dot/<mã>/ho_so/<Mã>/): dựng không lỗi, có khung ảnh; ▶ đổi dòng nhớ theo _id."""
    import json
    from datetime import date
    from ocr import review
    td = dia_ban_tam.thu_muc_dot('dot1')
    b = td['DOT']
    for ma in ('HS1', 'HS2'):
        (b / 'ho_so' / ma).mkdir(parents=True)
    for name, so in (('HS1-GCN.pdf', 2), ('HS1-GT.pdf', 1), ('HS2-GCN.pdf', 1)):
        pdf_gia(b / 'ho_so' / name.split('-')[0] / name, pages=so)
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    (b / 'ho_so' / 'HS1' / 'HS1.json').write_text(json.dumps({'documents': [
        {'file': 'HS1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'GCN trang 1', 'text_focus': 'Ngày 1'}, {'page': 2, 'text': 'x'}]},
        {'file': 'HS1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'thẻ'}]}]}), encoding='utf-8')

    def _row(_id, ma, **kw):
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
                  '_rel': 'Chủ trên GCN', '_so_trang': '2 / 1', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
        r.update(kw)
        return r
    review.write_review(b / 'ra_soat.xlsx', [_row('HS1#1', 'HS1', C='AB 1', H='A', I='012345678901', J=date(1970, 1, 1), AA=10.0),
                                             _row('HS2#1', 'HS2', _file_gt='', H='B')], [], {'HS1': (1, 1), 'HS2': (1, 0)})
    at = _run('3_ra_soat_ocr.py')
    assert not at.warning or not any('Chưa có phiên' in w.value for w in at.warning)
    # thanh trạng thái (03/11/2026): tiến độ cả bảng; từ 04/11/2026 không còn 'lọc:' và mã dòng đang xem (người dùng yêu cầu)
    assert any('Đã xong 0/2' in m.value and 'HS1#1' not in m.value and 'lọc:' not in m.value for m in at.markdown if 'rs-tt' in m.value)
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS1#1'
    hs = next(sb for sb in at.selectbox if sb.label == 'Hồ sơ')
    assert hs.options[0].startswith('👉 🟡 HS1 — 1 dòng · 0/1 đã kiểm') and not hs.options[1].startswith('👉')   # 👉 = hồ sơ đang xem
    hs.select_index(1).run()                                                    # đổi hồ sơ → dòng đầu của hồ sơ đó
    assert not at.exception, at.exception
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS2#1'
    hs = next(sb for sb in at.selectbox if sb.label == 'Hồ sơ')                 # 👉 dời theo; nhãn đổi không làm ô mất lựa chọn
    assert hs.value == 'HS2' and hs.options[1].startswith('👉 ') and not hs.options[0].startswith('👉')
    at.run()
    assert next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').value == 'HS2'
    # đang ở HS2#1, chọn tay HS1, sửa ghi chú (nhãn ô không đổi) rồi "Lưu và sang dòng kế" → phải sang HS2#1, không bật ngược về HS1#1
    next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(0).run()
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS1#1'
    next(t for t in at.text_input if t.label == 'Ghi chú người kiểm').set_value('đã xem')
    at.button(key='rs_luu_ke').click().run()                         # nút biểu tượng → Lưu và sang dòng kế (03/11/2026)
    assert not at.exception, at.exception
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS2#1'
    assert next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').value == 'HS2'
    # 🗑 (02/11/2026): HS2#1 là dòng máy đọc cuối cùng của HS2 → nút khóa; dòng tay thừa xóa được, trang tự nạp lại sang dòng kế
    assert next(b for b in at.button if b.label == 'Xóa dòng này').disabled
    review.update_review(b / 'ra_soat.xlsx', {}, new_rows=[{'_ma_ho_so': 'HS1', 'H': 'Thừa', '_trang_thai': review.STATUS_CHUA}])
    at.button(key='rs_doc_lai').click().run()
    next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(0).run()
    next(sb for sb in at.selectbox if sb.label == 'Dòng người–thửa trong hồ sơ').select_index(1).run()
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS1#tay1'
    xoa = next(b for b in at.button if b.label == 'Xóa dòng này')
    assert not xoa.disabled
    xoa.click().run()
    assert not at.exception, at.exception
    assert [r['_id'] for r in review.read_review(b / 'ra_soat.xlsx')] == ['HS1#1', 'HS2#1']
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS2#1' and 'HS1#tay1' not in str([m.value for m in at.markdown])
    assert list((b / 'log' / 'sao_luu_ra_soat').glob('*.xlsx'))


def _to_json(so, thua):
    return {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': 'Level 10', 'loi': '', 'to_ung_vien': [so],
            'thong_ke': {'so_da_giac': len(thua), 'co_so_thua': len(thua), 'canh_cut': 0}, 'thua': thua}


def _thua(so, x0, ma='ODT', chu='A'):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': ma, 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': chu,
            'dia_chi': '', 'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)], 'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def test_map_page_flat_layout_offers_migration(dia_ban_tam):
    """Dữ liệu bản đồ còn nằm phẳng (trước bộ bản đồ): trang chỉ hiện cảnh báo + nút chuyển; bấm là chuyển vào bộ mặc định."""
    import json
    dia_ban_tam.BAN_DO_DIR.mkdir(parents=True)
    (dia_ban_tam.BAN_DO_DIR / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    at = _run('5_ban_do.py')
    assert any('nằm phẳng' in w.value for w in at.warning)
    at.button(key='btn_chuyen_bo').click().run()
    assert not at.exception, at.exception
    tm = dia_ban_tam.thu_muc_bo_ban_do(dia_ban_tam.BAN_DO_BO_MAC_DINH)
    assert (tm['JSON'] / '81.json').exists() and not (dia_ban_tam.BAN_DO_DIR / '81.json').exists()
    assert not any('nằm phẳng' in w.value for w in at.warning) and not any('Chưa có tờ nào' in w.value for w in at.warning)


def test_map_page_with_two_sets(dia_ban_tam):
    """Hai bộ: bộ chính sau_quy_hoach (tô màu, cập nhật), bộ phụ truoc_quy_hoach (viền); ô Tờ ghi tờ có ở bộ nào; tờ chỉ ở một bộ vẫn
    mở được. (Dòng số liệu tờ "… N chỗ khác nhau" và khối "Tờ N: thông tin đọc từ bản vẽ…" bỏ 03/11/2026.)"""
    import json
    for ma, thua in (('truoc_quy_hoach', [_thua(1, 0), _thua(2, 10), _thua(9, 40, chu='B')]),
                     ('sau_quy_hoach', [_thua(1, 0), _thua(2, 10, ma='CLN'), _thua(None, 40)])):
        tm = dia_ban_tam.thu_muc_bo_ban_do(ma)
        tm['JSON'].mkdir(parents=True)
        (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, thua)), encoding='utf-8')
    tm = dia_ban_tam.thu_muc_bo_ban_do('truoc_quy_hoach')
    (tm['JSON'] / '82.json').write_text(json.dumps(_to_json(82, [_thua(5, 0)])), encoding='utf-8')
    assert dia_ban_tam.doc_bo_ban_do()['chinh'] == 'sau_quy_hoach'
    at = _run('5_ban_do.py')
    assert not any('Chưa có tờ nào' in w.value for w in at.warning)
    assert not any('chỗ khác nhau' in c.value for c in at.caption) and not any('thông tin đọc từ bản vẽ' in e.label for e in at.expander)
    to = next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ')
    assert to.options == ['81 (cả 2 bộ)', '82 (chỉ Trước quy hoạch)']   # format_func: ghi tờ có ở bộ nào, gọn (T6-109)
    to.select('82').run()
    assert not at.exception, at.exception
    # hàng bộ gọn (04/11/2026): ô chọn bộ nhãn ẩn, mục ghi "tên · N tờ · bộ chính" (cạnh là nút ＋ / ⚙ / ? chỉ biểu tượng)
    bo = at.selectbox(key='bo_dgn')
    assert bo.proto.label_visibility.value == 2 and sorted(bo.options) == ['Sau quy hoạch · 1 tờ · bộ chính', 'Trước quy hoạch · 2 tờ']
    # tạo bộ mới từ popover "Thêm bộ" (khóa ô chọn 'bo_dgn' chỉ được gán trước khi vẽ → đi qua 'bo_dgn_moi')
    at.text_input(key='bo_moi_ten').set_value('Thử Nghiệm Đợt 2').run()
    at.button(key='btn_tao_bo').click().run()
    assert not at.exception, at.exception
    assert at.selectbox(key='bo_dgn').value == 'thu_nghiem_dot_2' and dia_ban_tam.thu_muc_bo_ban_do('thu_nghiem_dot_2')['JSON'].is_dir()
    assert dia_ban_tam.doc_bo_ban_do()['chinh'] == 'sau_quy_hoach'
    # xóa bộ vừa tạo (không phải bộ chính) → radio quay về bộ chính
    at.button(key='btn_xoa_bo_thu_nghiem_dot_2').click().run()
    assert not at.exception, at.exception
    assert at.selectbox(key='bo_dgn').value == 'sau_quy_hoach' and 'thu_nghiem_dot_2' not in dia_ban_tam.doc_bo_ban_do()['bo']


def _hai_bo_ban_do(dia_ban_tam):
    import json
    for ma, cac_to in (('truoc_quy_hoach', (81, 82)), ('sau_quy_hoach', (81,))):
        tm = dia_ban_tam.thu_muc_bo_ban_do(ma)
        tm['JSON'].mkdir(parents=True)
        for so in cac_to:
            (tm['JSON'] / f'{so}.json').write_text(json.dumps(_to_json(so, [_thua(1, 0)])), encoding='utf-8')


def test_ban_do_nhan_o_chon_doi_van_giu_bo_va_to(dia_ban_tam):
    """04/11/2026: tải 46 file vào bộ Vũ Xá, đọc xong ô chọn bộ hiện Cẩm Lý (bộ chính). Trình duyệt gửi lại NHÃN của mục đã chọn
    ("Vũ Xá · 0 tờ"); đọc xong số tờ đổi nên nhãn cũ không khớp mục nào → Streamlit trả chuỗi nhãn, trang về bộ chính. Ô Tờ cùng lỗi
    (nhãn "82 (chỉ …)" đổi khi bộ khác có thêm tờ / đổi TDP). ĐÚNG: giữ bộ / tờ đang chọn. (AppTest không gửi nhãn như trình duyệt và
    không cho đặt giá trị lạ vào ô đã vẽ — đặt khóa trước lượt chạy đầu: ô mang chuỗi nhãn cũ, bộ / tờ vừa xem ở bo_dgn_nho / to_truoc.)"""
    _hai_bo_ban_do(dia_ban_tam)
    at = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
    at.session_state['bo_dgn'], at.session_state['bo_dgn_nho'] = 'Trước quy hoạch · 1 tờ', 'truoc_quy_hoach'
    at.session_state['to_hien'], at.session_state['to_truoc'] = '82 (cả 2 bộ)', '82'
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='bo_dgn').value == 'truoc_quy_hoach' and at.selectbox(key='to_hien').value == '82'


def test_ban_do_so_voi_bo_co_khong_so_sanh(dia_ban_tam):
    """04/11/2026 (người dùng hỏi): ô 'So với bộ' có mục 'Không so sánh' — chỉ bộ chính, không vẽ / ghép bộ phụ. Có từ hai bộ (trước chỉ
    từ ba bộ); mặc định bộ phụ đầu như trước; lựa chọn nhớ qua phiên mới của trang (bo_phu_nho)."""
    _hai_bo_ban_do(dia_ban_tam)
    at = _run('5_ban_do.py')
    o = at.selectbox(key='bo_phu')
    assert o.options == ['Không so sánh', 'Trước quy hoạch'] and o.value == 'truoc_quy_hoach'
    o.set_value('').run()
    assert not at.exception, at.exception
    assert at.selectbox(key='bo_phu').value == '' and at.session_state['bo_phu_nho'] == ''
    lai = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
    lai.session_state['bo_phu_nho'] = ''                          # sang trang khác rồi quay lại: ô bị dọn, khóa nhớ còn
    lai.run()
    assert not lai.exception, lai.exception
    assert lai.selectbox(key='bo_phu').value == ''


def test_ban_do_tai_len_xong_o_trong_va_ket_qua_sap_theo_to(dia_ban_tam, monkeypatch, tmp_path):
    """04/11/2026: tải xong danh sách file vẫn nằm trong ô tải lên (đổi bộ thì nhãn ghi bộ mới cạnh file của bộ cũ). ĐÚNG: lưu vào bộ
    đang chọn rồi ô trống (key up_dgn_<n> mới). Kết quả lần đọc ghi tên bộ đã đọc; bảng Chi tiết N tờ tăng dần theo số tờ (log theo thứ
    tự đọc xong: 11, 4, 15 — trước sắp chuỗi / không sắp)."""
    from datetime import datetime, timedelta
    from core import runner as R
    _hai_bo_ban_do(dia_ban_tam)
    r = R.JobRunner(log_dir=tmp_path)
    goi = []
    monkeypatch.setattr(r, 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    at = _run('5_ban_do.py')
    at.selectbox(key='bo_dgn').set_value('truoc_quy_hoach').run()
    up = next(f for f in at.get('file_uploader') if f.key.startswith('up_dgn_'))
    up.set_value(('DC11.dgn', b'dgn', 'application/octet-stream')).run()
    assert not at.exception, at.exception
    assert (dia_ban_tam.thu_muc_bo_ban_do('truoc_quy_hoach')['DGN'] / 'DC11.dgn').exists() and goi and 'truoc_quy_hoach' in goi[0]
    con = [f for f in at.get('file_uploader') if f.key.startswith('up_dgn_')]
    assert [f.key for f in con] != [up.key] and not con[0].value, 'tải xong mà ô vẫn giữ file vừa tải'
    # lần đọc xong: tờ theo thứ tự đọc xong
    dong = [f'  [{i}/3] tờ {t} (DC{t}.dgn): level "Level 10", {t} thửa, {t} có số thửa, trùng số không, 1 cảnh báo'
            for i, t in enumerate((11, 4, 15), 1)]
    r.label, r.returncode, r._finished = 'Đọc bản đồ', 0, 1
    r.argv = ['--bo', 'truoc_quy_hoach', '--dgn', 'DC11.dgn', 'DC4.dgn', 'DC15.dgn']
    r.started_at, r.ended_at = datetime.now() - timedelta(minutes=1), datetime.now()
    r._lines.extend(['GIAI ĐOẠN 1/2: đọc 3 file DGN', 'GIAI ĐOẠN 2/2: dựng thửa 3 tờ', *dong, 'XONG: 3/3 tờ ghi vào x'])
    at.selectbox(key='bo_dgn').set_value('sau_quy_hoach').run()          # đang xem bộ khác: câu kết quả vẫn ghi bộ đã đọc
    assert not at.exception, at.exception
    assert any(s.value.startswith('Bộ "Trước quy hoạch" — Đọc xong') for s in at.success), [s.value for s in at.success]
    bang = next(d.value for d in at.dataframe if 'Có số thửa' in d.value.columns)
    assert list(bang['Tờ']) == [4, 11, 15]


def test_map_card_prefills_owner_from_step1(dia_ban_tam):
    """Thẻ thửa: Bước 1 đã có chủ → ô "Chủ sử dụng xác minh" điền sẵn tên, chỉ mở thẻ không tự lưu; không có chủ → ô trống, cảnh báo cần điền."""
    import json
    import pandas as pd
    tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
    td = dia_ban_tam.thu_muc_dot('dot1')
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / dia_ban_tam.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_1', None, 'Anh A', 81, 1, 'A', '', 100.0, 'ODT', '']]).to_excel(
            w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    at = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
    at.session_state['to_truoc'] = '81'                                 # trang bỏ thua_truoc khi tờ đổi
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_1'}
    at.run()
    assert not at.exception, at.exception
    chu = lambda: next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh')   # key gồm địa bàn/TDP/thửa/lần lưu
    assert chu().value == 'Anh A' and chu().key.startswith('qc_t/p__81_1_')         # chế độ máy: ghi file phân loại (05/11/2026)
    # thẻ hai tab (04/11/2026): Thông tin trước (mục Bước 1), Quy chủ sau — ô chủ + ghi chú nằm ngay trong đó
    # trang hai tab (04/11/2026): Bản đồ (bản đồ + thẻ thửa) / Quản lý bản đồ (khối File bản đồ .dgn, không còn khối gập)
    trang = [t for t in at.tabs if t.label in (':material/map: Bản đồ', ':material/folder_open: Quản lý bản đồ')]
    assert [t.label for t in trang] == [':material/map: Bản đồ', ':material/folder_open: Quản lý bản đồ']
    assert any(c.value.startswith('File bản đồ (.dgn) của địa bàn — ') for c in trang[1].caption)
    assert not [e for e in at.expander if e.label.startswith('File bản đồ')]
    the = [t for t in at.tabs if t.label in (':material/info: Thông tin', ':material/edit: Quy chủ')]
    assert [t.label for t in the] == [':material/info: Thông tin', ':material/edit: Quy chủ']
    assert [o.label for o in the[1].text_input] == ['Chủ sử dụng xác minh'] and [o.label for o in the[1].text_area] == ['Ghi chú']
    assert not the[0].text_input and not [e for e in at.expander if e.label == 'Cập nhật từ thực địa']      # không còn khối gập
    assert any('Bước 1 đã có chủ' in c.value for c in at.caption)
    assert not dia_ban_tam.BAN_DO_NHAT_KY.exists() and not dia_ban_tam.BAN_DO_CAP_NHAT.exists()   # mở thẻ không tự lưu
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_2'}
    at.run()
    assert not at.exception, at.exception
    assert chu().value == '' and any('chưa có chủ' in w.value for w in at.warning)
    assert any(m.value == '**Cần quy chủ** · 1/1' for m in at.markdown)            # còn / tổng, không thanh tiến độ (04/11/2026)
    assert not at.get('progress')
    assert at.selectbox(key='qc_to').options == ['Tờ 81 · 1 thửa']
    nhan = at.selectbox(key='qc_thua').options
    assert nhan[0] == 'Chọn thửa…' and nhan[1].startswith('2 · ') and 'NN - Chưa có chủ' in nhan[1]
    at.selectbox(key='qc_thua').select('81_2').run()                    # chọn thửa ở tab "Cần quy chủ" → mở thửa đó trên bản đồ
    assert at.session_state['thua_truoc']['ma_to_thua'] == '81_2' and at.session_state['tim_thua'] == {'to': '81', 'thua': '2'}


def test_tracker_page_with_fake_tracker(dia_ban_tam):
    import pandas as pd
    T = paths.load_script('2_gcn_tracker.py')
    src = pd.DataFrame([{'Mã tờ-thửa': '1_1', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Mã loại đất': 'ODT',
                         'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100.0, 'Tên chủ': 'A', 'Thông tin chủ': 'A',
                         'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'}])
    df, conflicts, _, _ = T.merge(src, None)
    dia_ban_tam.THEO_DOI_DIR.mkdir(parents=True)
    T.write_tracker(df, conflicts, dia_ban_tam.THEO_DOI_PATH)
    at = _run('4_so_theo_doi.py')
    assert any(c.value == 'Dòng 1–1 / 1' for c in at.caption)


def test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat(dia_ban_tam, monkeypatch):
    """Trang Báo cáo ngày (chế độ máy): có thon.json mà chưa có file → tự tạo file theo mẫu (st.success, mỗi thôn một sheet), bảng
    tổng hợp đọc từ file, bảng số liệu tính thử từ Bước 1 + sổ, nút ▶ Cập nhật hôm nay chạy bao_cao_ngay.py qua JobRunner (nhãn 'Báo cáo
    ngày'); việc đó ở trang Chạy bước được chỉ sang đúng trang; chạy xong hiện lần cập nhật gần nhất từ bao_cao_ngay.json và dòng ngày."""
    import bao_cao_ngay as BCN
    import openpyxl
    from core.runner import get_runner
    from test_bao_cao_ngay import THUA, _phan_loai_gia, _thon_gia
    cfg = dia_ban_tam
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _thon_gia(cfg, ['Bích Động', 'Tự'])
    r = get_runner()
    goi = []
    monkeypatch.setattr(r, 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args, extra_env)))
    at = _run('7_bao_cao_ngay.py')
    assert any(s.value.startswith('Đã tạo file báo cáo theo mẫu') and '2 thôn / TDP (Bích Động, Tự)' in s.value for s in at.success)
    assert openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH, read_only=True).sheetnames == [BCN.SHEET_TONG, 'Bích Động', 'Tự']
    assert any('Chưa cập nhật lần nào' in i.value for i in at.info) and any(c.value.startswith('File báo cáo: `') for c in at.caption)
    assert at.dataframe and 'Bích Động' in str(at.dataframe[0].value) and any('Chưa có số liệu: Tự' in c.value for c in at.caption)
    assert at.metric[0].label == 'Mục tiêu (tổng số thửa)' and at.metric[0].value == '4' and at.selectbox(key='bcn_thon').options == ['Bích Động', 'Tự']
    assert int(at.dataframe[-1].value['Cần quy chủ'].iloc[0]) == 3                      # bảng tính thử: 1_2, 1_3, 1_4
    at = _run('7_bao_cao_ngay.py')                                                       # lượt sau: file đã có, không tạo lại
    assert not at.success and not at.file_uploader
    next(b for b in at.button if b.label == '▶ Cập nhật hôm nay').click().run()
    assert goi == [('Báo cáo ngày', 'bao_cao_ngay.py', ['--dia-ban', 't/p'], {'GTDD_DIA_BAN': 't/p'})]
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Báo cáo ngày', 'argv': ['bao_cao_ngay.py', '--dia-ban', 't/p'],
                                              'elapsed': '0 phút 4 giây', 'returncode': 0, 'log_file': ''})
    monkeypatch.setattr(r, 'tail', lambda n=400: '✓ Đã ghi')
    at = _run('1_luong_excel.py')                     # trang Chạy bước: việc không thuộc bước nào → chỉ sang trang Báo cáo ngày
    assert any('"Báo cáo ngày"' in c.value and '[Báo cáo ngày](bao_cao_ngay)' in c.value for c in at.caption)
    monkeypatch.setattr(cfg, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0
    at = _run('7_bao_cao_ngay.py')
    assert any(s.value.startswith('Cập nhật xong sau') for s in at.success)
    assert any(m.value.startswith('**Lần cập nhật gần nhất:**') for m in at.markdown) and not at.info
    assert any('Chưa có số liệu, giữ nguyên: Tự' in c.value for c in at.caption)
    assert at.dataframe[1].value['Ngày'].iloc[0] == f'{date.today():%d/%m/%Y}' and int(at.dataframe[1].value['Lũy kế cần quy chủ'].iloc[0]) == 3


def test_buoc4_may_khong_goi_duoc_model_khoa_nut_ocr(dia_ban_tam, monkeypatch):
    """OCR chỉ chạy ở máy có 9router (28/10/2026): máy không gọi được model thì chế độ "OCR mới" khóa nút Chạy kèm lời giải thích,
    không để Bước 4 dừng giữa chừng; máy gọi được thì nút bấm được như cũ."""
    bo = dia_ban_tam.INPUT_HO_SO / 'bo'
    bo.mkdir(parents=True)
    (bo / 'HS1-GCN.pdf').write_bytes(b'%PDF-1.4')
    for ok, ly_do in ((False, 'không kết nối được http://localhost:20128/v1'), (True, 'combo (m @ http://localhost:20128/v1)')):
        monkeypatch.setattr(commands, 'ket_noi_ocr', lambda ok=ok, ly_do=ly_do: (ok, ly_do))
        at = _run('2_luong_ocr.py')
        at.segmented_control(key='ocr_stage_sel').set_value(4).run()
        assert not at.exception, at.exception
        nut = next(b for b in at.button if b.label == '▶ Chạy')
        chan = [i.value for i in at.info if 'không gọi được model OCR' in i.value]
        if ok:
            assert not nut.disabled and not chan
        else:
            assert nut.disabled and chan and 'OCR chỉ chạy ở máy có 9router' in chan[0]


def test_trang_tien_do_so_lieu_bieu_do_va_moc(dia_ban_tam, tmp_path):
    """Trang Tiến độ (chế độ máy, 07/11/2026): bảng mọi địa bàn, năm ô số của địa bàn đang chọn, bảng thôn + hai cột ngang, việc tiếp
    theo không lộ lệnh, biểu đồ theo tuần / tháng từ lần chạy Bước 4 và báo cáo Bước 5, mốc hôm nay chụp một lần mỗi phiên trình duyệt;
    đổi kỳ sang Tháng vẽ lại không lỗi; ↻ Đọc lại tính lại sau khi file đổi."""
    from core import tien_do as TD
    from test_tien_do import _dia_ban_gia, _ra_soat
    cfg = dia_ban_tam
    dd = _dia_ban_gia(cfg, tmp_path)
    at = _run('9_tien_do.py')
    bang_db = at.dataframe[3].value.iloc[0]          # thứ tự theo cây tab: Mọi địa bàn là tab cuối                  # str(DataFrame) cắt bớt cột: đọc từng ô
    # thửa Bước 1; Đã thu GCN / sổ chỉ tính sheet THEO DÕI (danh sách phân loại ban đầu), sheet HỒ SƠ OCR tách cột riêng (07/11/2026)
    assert bang_db['Địa bàn'] == 't › p' and bang_db['Thửa Bước 1'] == '110 — 70 có chủ / 40 cần quy chủ' and bang_db['Đã thu GCN (sổ)'] == '1/3 (33 %)'
    assert bang_db['Ngoài phân loại (HỒ SƠ OCR)'] == '1 thửa, 1 đã thu GCN' and bang_db['Dòng đã kiểm'] == '5/7 (71 %)'
    assert [(m.label, m.value) for m in at.metric] == [('Thửa Bước 1', '110'), ('Hồ sơ quét', '6'), ('Đã OCR', '6'),
                                                        ('Dòng đã kiểm', '5/7'), ('Báo cáo Bước 5', '2'), ('Đã thu GCN (sổ)', '1')]
    assert next(m.delta for m in at.metric if m.label == 'Thửa Bước 1') == 'còn 40 cần quy chủ'   # 09/11/2026: tính cả UBND
    assert next(m.delta for m in at.metric if m.label == 'Dòng đã kiểm') == 'còn 2'
    assert next(m.delta for m in at.metric if m.label == 'Đã thu GCN (sổ)') == '+1 ngoài phân loại'
    bang_thon = str(at.dataframe[1].value)
    assert 'An Đức' in bang_thon and 'Chợ Sa' in bang_thon and 'Tứ Sơn' in bang_thon
    viec = [m.value for m in at.markdown if m.value.startswith('- **')]
    assert len(viec) == 3 and all('.py' not in v and 'python' not in v for v in viec)
    assert any(v.startswith('- **An Đức**: 1 hồ sơ mới chưa OCR') and 'Đơn ĐKĐĐ: 1 dòng chưa kiểm' in v for v in viec)
    assert any(e.label == 'Các phiên của địa bàn' for e in at.expander)
    tieu_de = [m.value for m in at.markdown if m.value.startswith('**')]
    assert tieu_de[:3] == ['**Hồ sơ OCR mới** — cộng dồn 7 hồ sơ', '**Lần xuất báo cáo Bước 5** — cộng dồn 2 lần',
                           '**Rà soát và sổ theo dõi theo mốc chụp hàng ngày**']       # bỏ biểu đồ Thửa phân loại Bước 1 (09/11/2026)
    assert len(at.get('vega_lite_chart')) == 2 + 2 + 2 * 2 and at.segmented_control(key='td_ky').value == 'tuan'
    # bố cục tab + thanh tiến độ (09/11/2026): bốn tab, bốn thanh (quy chủ 13/40, hồ sơ đã nộp 2/70, OCR 6/6, rà soát 5/7)
    assert [t.label for t in at.tabs] == ['Quy chủ và phân loại', 'Hồ sơ OCR theo thôn', 'Theo thời gian', 'Mọi địa bàn']
    assert [p.text for p in at.get('progress')] == ['Quy chủ: 13/40 (32 %)', 'Hồ sơ đã nộp: 2/70 (3 %)', 'OCR hồ sơ: 6/6 (100 %)',
                                                    'Rà soát OCR: 5/7 (71 %)']
    # theo thôn và tờ bản đồ (09/11/2026): một bảng thôn (tờ gán ở thon.json) st.table rộng cả trang, cột số trước cột tờ; tối 09/11 bỏ
    # bảng theo tờ + ô chọn thôn (td_thon_to) và bảng Ngoài phân loại (HỒ SƠ OCR) — chỉ còn 4 dataframe trên trang
    th = at.table[0].value
    assert th['Thôn'].tolist() == ['An Đức', 'Chợ Sa', 'Tứ Sơn', '(chưa gán thôn)'] and th['Tờ 2 cấp (sau quy đổi)'].tolist() == ['1, 3', '2', '', '4-6']
    assert th['Tờ 3 cấp (trước quy đổi)'].tolist() == ['Cũ A: 11, 13', 'Cũ A: 12', '', 'Cũ A: 14-16']   # trước quy đổi (09/11/2026)
    assert list(th.iloc[0][['Thửa', 'Chưa quy chủ', 'Đã thu GCN', 'Đã nộp đơn ĐKĐĐ', 'Còn thu hồ sơ / đơn']]) == [30, 8, 0, 1, 21]
    assert len(at.dataframe) == 4 and len(at.table) == 1 and not any(s.key == 'td_thon_to' for s in at.selectbox)
    assert not any(m.value.startswith('###### Ngoài phân loại') for m in at.markdown)
    # bảng Phân loại Bước 1 (09/11/2026): các nhóm + Tổng, cột ngang có chủ / đã quy chủ / chưa quy chủ
    pl = at.dataframe[0].value
    assert list(pl['Nhóm']) == ['Đất ở', 'Đất nông nghiệp', 'Đất UBND', 'Đất khác', 'Tổng']
    assert list(pl.iloc[4][['Thửa', 'Có chủ', 'Cần quy chủ', 'Đã quy chủ', 'Chưa quy chủ']]) == [110, 70, 40, 13, 27]
    assert any(m.value == '##### Phân loại Bước 1' for m in at.markdown)
    assert any(c.value.startswith('Mới có một mốc') and 'dòng đã kiểm 4' in c.value for c in at.caption)
    moc = TD.doc_moc(dd)
    assert len(moc) == 1 and moc[0][1]['tong']['da_kiem'] == 4
    at.segmented_control(key='td_ky').set_value('thang').run()
    assert not at.exception, at.exception
    assert at.segmented_control(key='td_ky').value == 'thang' and len(at.get('vega_lite_chart')) == 8
    # bảng rà soát đổi ngoài trang → ↻ Đọc lại (hoặc lượt sau, dấu vết mtime đổi) ra số mới; mốc hôm nay không chụp lại trong phiên
    _ra_soat(dd['DOT_DIR'] / 'ocr_cho_sa' / 'ra_soat.xlsx', [TD.DA_KIEM, TD.CHUA_KIEM])
    at.button(key='td_doc_lai').click().run()
    assert not at.exception, at.exception
    assert next(m.value for m in at.metric if m.label == 'Dòng đã kiểm') == '4/7'
    assert TD.doc_moc(dd)[0][1]['tong']['da_kiem'] == 4
