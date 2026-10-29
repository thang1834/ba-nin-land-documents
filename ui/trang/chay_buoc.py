"""Thân trang Chạy bước dùng chung cho hai luồng — ve(luong): chọn phiên một lần, thanh bước của luồng (Excel: 0 · 1 · 2 · 3; OCR: 0 · 4 · 5)
có trạng thái, tham số + Chạy/Dừng bên trái, checklist sẵn sàng bên phải, thanh tiến độ khi đang chạy, kết quả + log + lịch sử. Chế độ kho:
khung đang chạy thêm pha của bộ chạy (Kéo về → Chạy → Đẩy lên → Kiểm), khung kết quả có Mở trên Drive và ⬇ Tải về (đọc từ kho vào RAM).
Trang gọi: ui/views/1_luong_excel.py → ve('excel'); ui/views/2_luong_ocr.py → ve('ocr'). Logic ở ui/core/commands.py (luồng, lệnh),
ui/core/tien_trinh.py (tiến độ).
Module sống lâu trong tiến trình (không chạy lại mỗi lượt như file trang) nên mọi giá trị theo lượt (hôm nay, runner, config, trạng thái)
tính trong ve(); mức module chỉ có hằng chữ và hàm con.
Key widget đều mang tiền tố luồng ('excel_moi', 'ocr_stage_sel'…): Streamlit bỏ trạng thái widget không được vẽ trong lượt, và hai
segmented_control cùng key nhưng khác danh sách lựa chọn sẽ giẫm nhau. Trạng thái chung hai trang (không phải widget):
st.session_state['da_xem'] = {(luồng, bước) đã mở mô tả}; ['viec_cuoi'] = {'luong', 'stage', 'ket_qua', 'chi_tao_ra_soat'} của lần bấm Chạy gần nhất."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

import streamlit as st

from core import commands, logview, paths, tien_trinh
from core.runner import get_runner
from trang import nhung

NONE = '— không —'
MOI = '＋ Phiên mới…'
CHAM_DIEM = 'Chấm điểm theo bộ chuẩn'
CHE_DO4 = ['OCR mới', 'Chỉ tạo lại bảng rà soát', CHAM_DIEM]
HELP_CHE_DO4 = ('OCR mới: đọc PDF bằng AI (tốn hạn mức). Chỉ tạo lại bảng: dựng lại ra_soat.xlsx từ kết quả đã có. Chấm điểm: so kết '
                'quả OCR của phiên với bộ chuẩn data/chuan/bo_chuan.json.')
CHE_DO4_KHO = ['OCR mới (một máy)', 'Tiếp nhận cho nhiều máy', 'Tham gia OCR phiên đang chạy', 'Tổng hợp phiên nhiều máy',
               'Chỉ tạo lại bảng rà soát', CHAM_DIEM]
HELP_CHE_DO4_KHO = ('OCR mới: một máy làm hết. Nhiều máy cùng một phiên: một máy "Tiếp nhận" (đưa PDF lên kho), rồi mọi máy "Tham gia" '
                    '(mỗi máy nhận hồ sơ chưa ai làm; máy xong cuối tự tổng hợp). "Tổng hợp" khi cần làm tay. Chỉ tạo lại bảng: dựng lại '
                    'bảng rà soát từ kết quả đã có. Chấm điểm: so kết quả OCR của phiên với bộ chuẩn chuan/bo_chuan.json trên kho.')
HELP_CU = ('File Excel khác của cùng tổ dân phố để gộp với File TDP mới (trùng thửa thì lấy dòng của file mới); để trống (— không —) '
           'khi tổ chỉ có một file: Bước 1 bỏ bước gộp.')
HELP_DA_XU_LY = ('Bảng tổng hợp các thửa đã xử lý (sheet mặc định BIEU 01, đối chiếu theo số tờ / số thửa): thửa có trong bảng bị bỏ '
                 'khỏi kết quả Bước 1; để trống (— không —) thì Bước 1 KHÔNG lọc thửa đã xử lý.')
HELP_TAI_LEN = ('Kéo thả file vào khung, hoặc bấm Upload để chọn file trên máy (chữ tiếng Anh của Streamlit, không đổi được: "Drag and '
                'drop files here" = kéo thả file vào đây, "… per file" = dung lượng tối đa mỗi file); chọn xong bấm ⬆ Tải lên kho.')
HELP_PHIEN = {
    'excel': 'Một mã phiên dùng chung cho Bước 1–3 của luồng này; mỗi tổ dân phố một phiên. Mọi kết quả nằm trong dot/<mã phiên>/. '
             'Chọn phiên đã có hoặc đặt mã mới.',
    'ocr': 'Một mã phiên dùng chung cho Bước 4–5 của luồng này; mỗi bộ hồ sơ quét một phiên. Mọi kết quả nằm trong dot/<mã phiên>/. '
           'Chọn phiên đã có hoặc đặt mã mới.',
}


def _ten_hien(p, files):
    """Chỉ tên file/thư mục; trùng tên thì kèm thư mục cha để phân biệt; thư mục có dấu '/' cuối."""
    p = Path(p)
    ten = p.name + ('/' if paths.la_thu_muc(p) else '')
    if p == paths.config.INPUT_HO_SO:             # đọc lúc gọi: địa bàn có thể đã đổi ở thanh bên
        ten += '  (toàn bộ thư mục hồ sơ quét)'
    elif sum(1 for f in files if Path(f).name == p.name) > 1:
        ten = f'{p.parent.name}/{ten}'
    return ten


def _pick_file(label, files, key, allow_none=True, help=None):
    """Ô chọn file: hiện tên ngắn, giá trị là đường dẫn tuyệt đối; dưới ô ghi đường dẫn tương đối (xuống dòng được khi dài)."""
    files = [Path(f) for f in files]
    opts = ([None] if allow_none else []) + files
    cu = st.session_state.get(key)
    if not allow_none and files and (cu is None or Path(cu) not in files):
        st.session_state.pop(key, None)          # ô bắt buộc vẽ lúc danh sách rỗng (vừa tải file lên) / file đã mất: về file đầu
    # placeholder: ô bắt buộc lúc chưa có file nào (danh sách rỗng) — không đặt thì frontend hiện chữ Anh 'No options to select'
    choice = st.selectbox(label, opts, format_func=lambda p: NONE if p is None else _ten_hien(p, files), key=key, help=help,
                          placeholder='(chưa có file)')
    if choice is not None:
        choice = Path(choice)                    # session_state có thể giữ str từ lần chạy trước
        if paths.tren_kho():                     # đường dẫn ảo: bộ chạy kéo từ kho về vùng tạm
            st.caption(f'☁ `kho:{choice.relative_to(paths.config.DIA_BAN_DIR).as_posix()}`')
        else:
            st.caption(f'📄 `{paths.rel(choice)}`' if choice.is_file() else f'📁 `{paths.rel(choice)}`')
    return None if choice is None else str(choice)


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
                st.session_state[k('tai_len_loi')] = f'Không tải lên kho được: {e}'
        kho_ui.bo_file_tai_len(tep)
        st.session_state[k('tai_len_n')] = n + 1
        st.rerun()
    _ket_qua_tai_len(k)


def _tai_len_excel(k):
    from core import kho_ui
    with st.expander('⬆ Tải Excel TDP từ máy này lên kho', expanded=not paths.list_raw_excel()):
        _tai_len(k, 'Excel tổ dân phố → dau_vao/excel/ trên kho (tên đã có thì không đè)', ['xlsx', 'xls', 'xlsm', 'ods'],
                 kho_ui.tai_len_excel)


def _tai_len_ho_so(k, today):
    from core import kho_ui
    with st.expander('⬆ Tải hồ sơ quét từ máy này lên kho', expanded=len(paths.list_incoming_sources()) <= 1):
        bo = st.text_input('Bộ hồ sơ', value=f'bo_{today}', key=k('tai_len_bo'),
                           help='Thư mục trong dau_vao/ho_so_quet/ trên kho. PDF tên đúng cú pháp vào thẳng <bộ>/<Mã>/ (khỏi sắp xếp); '
                                'ZIP vào dau_vao/ho_so_quet/').strip()
        _tai_len(k, 'PDF (<Mã>-GCN.pdf, <Mã>-GT.pdf) hoặc ZIP', ['pdf', 'zip'], lambda tep: kho_ui.tai_len_ho_so(bo, tep))


def _gio_may(luc):
    """Giờ ISO của Drive (UTC, đuôi Z) → 'HH:MM' theo giờ máy này (tien_trinh.gio_may); trống / sai dạng → ''."""
    return tien_trinh.gio_may(luc, '%H:%M')


def _bang_dieu_phoi(ma_dot):
    """Bảng điều phối phiên nhiều máy (chế độ kho): hồ sơ xong / đang làm / chưa máy nào làm, theo máy — đọc từ dấu hoàn tất và khóa
    hồ sơ trên kho, làm mới 5 giây một lần khi phiên còn hồ sơ chưa xong."""
    from core import kho_ui
    from kho.loi import KhoLoi
    ICON = {'xong': '✓ xong', 'dang': '● đang làm', 'chua': '○ chưa'}

    def ve():
        try:
            rows = kho_ui.dieu_phoi(ma_dot)
        except KhoLoi as e:
            st.warning(f'Chưa đọc được tiến độ phiên {ma_dot} trên kho: {e}')
            return
        dem = {s: sum(1 for r in rows if r['trang_thai'] == s) for s in ICON}
        st.progress(dem['xong'] / len(rows) if rows else 0.0,
                    text=f'Phiên {ma_dot}: {dem["xong"]}/{len(rows)} hồ sơ xong · {dem["dang"]} đang làm · {dem["chua"]} chưa máy nào làm')
        theo_may = {}
        for r in rows:
            if r['may']:
                theo_may.setdefault(r['may'], {'xong': 0, 'dang': 0})[r['trang_thai']] += 1
        if theo_may:
            st.caption(' · '.join(f'**{m}**: {x["xong"]} xong' + (f', {x["dang"]} đang làm' if x['dang'] else '') for m, x in sorted(theo_may.items())))
        st.dataframe([{'Mã hồ sơ': r['ma'], 'Trạng thái': ICON[r['trang_thai']], 'Máy': r['may'], 'Lúc': _gio_may(r['luc'])}
                      for r in rows],
                     hide_index=True, height=min(400, 38 + 35 * len(rows)), width='stretch')
    with st.container(border=True):
        st.markdown(f'**Bảng điều phối** — phiên `{ma_dot}`')
        try:
            xong_het = all(r['trang_thai'] == 'xong' for r in kho_ui.dieu_phoi(ma_dot))
        except KhoLoi:
            xong_het = True
        st.fragment(run_every=None if xong_het else 5)(ve)()


def _lenh_ngan(script, args):
    """Lệnh hiển thị: đường dẫn trong thư mục dự án rút về tương đối cho dễ đọc (lệnh thật vẫn dùng tuyệt đối)."""
    return commands.display_command(script, [paths.rel(a) if os.path.isabs(str(a)) else a for a in args])


def _mo_thu_muc(duong_dan):
    p = paths.ROOT / duong_dan
    p = p if p.is_dir() else p.parent
    if p.exists():
        subprocess.Popen(['explorer', str(p)])


def _ten_trang(luong):
    """Tên trang Chạy bước của một luồng để nhắc trong câu: trang OCR có link markdown; trang Excel là trang mặc định (url rỗng,
    link tương đối không trỏ được) nên chỉ ghi chữ."""
    L = commands.LUONG[luong]
    return f'[{L["trang"]}]({L["url"]})' if luong == 'ocr' else f'{L["trang"]} (biểu tượng 📊 ở thanh bên)'


GHI_DE_B1 = 'đã có kết quả Bước 1'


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
    # 1. Ngữ cảnh: địa bàn (từ thanh bên) + mã phiên đang làm (một lần cho cả trang) — chỉ phiên thuộc luồng này
    # ==================================================================================================================
    dots = commands.loc_dot_theo_luong(paths.list_dot(), luong)
    ma_dots = [m for m, _ in dots]
    h1, h2, h3 = st.columns([2, 3, 4], vertical_alignment='bottom')
    ten_db = paths.ten_hien_dia_ban()                # tên có dấu như ô Địa bàn ở thanh bên; chưa nhớ tên thì mã thư mục
    h1.markdown('**Địa bàn** ' + (ten_db if ten_db != cfg.DIA_BAN else f'`{ten_db}`') + (' ☁ kho Drive' if kho_md else ''))
    if kho_md:
        if h1.button('↻ Đọc lại kho', key=k('doc_lai_kho'), help='Danh sách lấy từ kho nhớ 60 giây; bấm để đọc lại ngay'):
            kho_ui.doc_lai()
            st.rerun()
        if kho_ui.loi_gan_nhat():
            st.error(f'Kho Drive: {kho_ui.loi_gan_nhat()}')
    # Vừa bấm Chạy với '＋ Phiên mới…' (cờ chon_dot_sau = mã vừa chạy): phiên đã có trong danh sách thì ô chuyển sang phiên đó — gán
    # TRƯỚC khi vẽ ô (docs/bao-tri.md mục 4), không thì ô còn ở Phiên mới và build_argv cảnh báo 'sẽ bị ghi đè' về chính phiên vừa tạo
    # (rà soát T6-202). Người dùng đã chọn ô khác, hoặc việc xong mà không tạo phiên (Bước 0, lỗi) → bỏ cờ.
    sau = st.session_state.get(k('chon_dot_sau'))
    if sau and st.session_state.get(k('chon_dot'), MOI) != MOI:
        st.session_state.pop(k('chon_dot_sau'))
    elif sau in ma_dots:
        st.session_state[k('chon_dot')] = st.session_state.pop(k('chon_dot_sau'))
    elif sau and not runner.is_running():
        st.session_state.pop(k('chon_dot_sau'))
    chon = h2.selectbox('Mã phiên đang làm', [MOI] + ma_dots, key=k('chon_dot'), help=HELP_PHIEN[luong])
    if chon == MOI:
        ma_dot = cfg.nfc(h3.text_input('Mã phiên mới', st.session_state.get(k('ma_dot_moi'), f'phien_{today}'), key=k('ma_dot_moi'),
                                       help='Chữ, số, gạch dưới/gạch ngang; không dùng / \\ : (ngày gõ 29-10). Phiên đã có của luồng '
                                            'này thì chọn ở ô Mã phiên đang làm. Mặc định phien_<ngày> như nhau ở hai trang Chạy bước: '
                                            'Bước 1 và Bước 4 chạy cùng ngày thì dùng chung thư mục dot/phien_<ngày>/ — được, hai luồng '
                                            'không đè kết quả của nhau; muốn tách thì gõ mã khác (ví dụ phien_<ngày>_ocr)'))
        if cfg.loi_ma_phien(ma_dot):              # mã là tên một thư mục trong dot/ — thu_muc_dot từ chối, không vẽ tiếp với mã đó
            st.error(cfg.loi_ma_phien(ma_dot))
            st.stop()
    else:
        ma_dot = chon
    trang_thai = tien_trinh.trang_thai_dot(ma_dot)
    if chon != MOI:
        tt0 = dict(dots).get(ma_dot, {})
        tdp = (f'TDP {tt0["tdp"]}' + (' (suy từ tên file)' if tt0.get('tdp_suy') else '') + ' · ') if luong == 'excel' and tt0.get('tdp') else ''
        da_co = ', '.join(f'Bước {s}' + (' (dở dang)' if trang_thai[s] == 'dang' else '')
                          for s in L['buoc'][1:] if trang_thai[s] in ('xong', 'dang'))
        h3.caption(tdp + 'Đã có: ' + (da_co or '(trống)'))

    def _nhan_buoc(s):
        return f'{tien_trinh.bieu_tuong(trang_thai[s])} {s} · {tien_trinh.TEN_BUOC[s]}'

    # default chỉ ở lượt đầu (key chưa có trong session_state); các lượt sau widget giữ giá trị người dùng chọn
    stage = st.segmented_control('Bước', list(L['buoc']), format_func=_nhan_buoc, key=k('stage_sel'),
                                 default=None if k('stage_sel') in st.session_state else L['buoc'][0], width='stretch',
                                 help='✓ đã có kết quả cho phiên này · ● dở dang · ○ chưa chạy')
    if stage is None:                            # bỏ chọn hết → bước đầu của luồng
        stage = L['buoc'][0]
    status = runner.status()
    vt = commands.viec_thuoc(status)             # (luồng, bước) của việc đang chạy / gần nhất; None = không phải một bước (Bản đồ…)
    cua_trang = vt is not None and vt[0] in (luong, None)      # việc của luồng này (Bước 0 kiểm cả hai cũng tính)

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
                    st.warning('Dừng sẽ giết cả tiến trình con; phiên Bước 4 dở dang phải chạy lại với mã phiên mới.')
                    if st.button('Xác nhận dừng', type='primary', key=k('xac_nhan_dung')):
                        runner.stop()
                        st.rerun()
        _tien_do()
    elif status['running'] and vt is not None:
        st.warning(f'Đang chạy {status["label"]} — xem/dừng ở trang {_ten_trang(vt[0])}.')

    # ==================================================================================================================
    # 3. Thân trang: trái = tham số + Chạy; phải = sẵn sàng + mô tả bước
    # ==================================================================================================================
    left, right = st.columns([3, 2], vertical_alignment='top')
    p = {}
    raw = paths.list_raw_excel()
    runs = paths.list_runs()
    batches = paths.list_batches()

    with left, st.container(border=True):
        st.markdown(f'#### {commands.nhan_buoc(stage, luong)}')
        if luong == 'excel' and stage in (0, 1):     # Bước 0 và 1 dùng chung ô Excel: chọn ở Bước 0 giữ sang Bước 1
            if kho_md:
                _tai_len_excel(k)
            if not raw:
                st.warning('Chưa có Excel trong `dau_vao/excel/` trên kho — tải lên ở khung trên.' if kho_md
                           else f'Chưa có Excel trong `{paths.rel(cfg.INPUT_EXCEL)}`.')
            p['moi'] = _pick_file('File TDP mới', raw, k('moi'), allow_none=False, help='Ưu tiên khi trùng thửa với file cũ')
            c1, c2 = st.columns(2)
            with c1:
                p['cu'] = _pick_file('File TDP cũ để gộp', raw, k('cu'), help=HELP_CU)
            with c2:
                p['da_xu_ly'] = _pick_file('Tổng hợp thửa đã xử lý', raw, k('dxl'), help=HELP_DA_XU_LY)
            p['da_xu_ly_sheet'] = cfg.nfc(st.text_input('Sheet đã xử lý', 'BIEU 01', key=k('dxl_sheet'))) if p['da_xu_ly'] else 'BIEU 01'
        if stage == 0:
            if luong == 'ocr':
                if kho_md:
                    _tai_len_ho_so(k, today)
                src0 = paths.list_incoming_sources()
                p['incoming'] = _pick_file('Hồ sơ quét định OCR', src0, k('inc'), allow_none=False,
                                           help='Thư mục bộ hồ sơ trong dau_vao/ho_so_quet/ hoặc file ZIP') if src0 else None
                p['sap_xep'] = st.checkbox('Sắp xếp mỗi hồ sơ vào một thư mục riêng', value=True, key=k('sap_xep'), disabled=not p['incoming'],
                                           help='Di chuyển PDF rời trong thư mục đã chọn vào <Mã>/ (giữ tên, không ghi đè) — việc duy nhất Bước 0 ghi vào đĩa')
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
            chon_tdp = st.selectbox('Tổ dân phố của phiên', ds if goi_y else [KHAC] + tdp_ds, key=k(f'tdp1_{kf}'),
                                    help='Mỗi TDP một phiên Bước 1. Tên này ghi vào cột TDP của PHAN_LOAI_DAT và dùng làm phạm vi lọc ở thanh bên. '
                                         'Gợi ý từ tên file TDP mới ("TDP Bích Động_1.xlsx" → Bích Động).')
            if chon_tdp == KHAC:
                # Tên gõ tay: NFC, gộp khoảng trắng; trùng TDP đã có (khác hoa/thường, cách gõ dấu) thì dùng đúng tên đã có — không sinh TDP thứ hai
                go = ' '.join(cfg.nfc(st.text_input('Tên tổ dân phố', key=k(f'tdp1_khac_{kf}'), placeholder='Bích Động')).split())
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
        if stage == 4:
            if kho_md:                               # kho Drive: thêm các pha của phiên nhiều máy (scripts/kho/dieu_phoi.py)
                mode = st.radio('Chế độ', CHE_DO4_KHO, key=k('mode4_kho'), horizontal=True, help=HELP_CHE_DO4_KHO)
            else:
                mode = st.radio('Chế độ', CHE_DO4, key=k('mode4'), horizontal=True, help=HELP_CHE_DO4)
            tiep_nhan = mode == 'Tiếp nhận cho nhiều máy'
            if mode in ('OCR mới', 'OCR mới (một máy)') or tiep_nhan:
                if kho_md:
                    _tai_len_ho_so(k, today)
                src = paths.list_incoming_sources()
                p['source'] = _pick_file('Nguồn PDF/ZIP', src, k('src'), allow_none=False,
                                         help='Thư mục bộ hồ sơ trong dau_vao/ho_so_quet/ (PDF rời hay đã xếp <Mã>/ đều được) hoặc ZIP') if src else None
                p['batch_id'] = ma_dot
                c1, c2 = st.columns([3, 2], vertical_alignment='bottom')
                n_cpu = max(1, os.cpu_count() or 1)
                if tiep_nhan:
                    p['che_do'] = 'tiep-nhan'
                    c1.caption('Máy này chỉ đưa PDF lên kho và dựng bảng rà soát chưa có dòng, không OCR. Sau đó mỗi máy chọn '
                               '"Tham gia OCR phiên đang chạy" với phiên này.')
                elif n_cpu > 1:                      # slider cần min < max: máy 1 nhân (hoặc cpu_count() None) không vẽ
                    p['workers'] = c1.slider('Hồ sơ xử lý song song', 1, n_cpu, n_cpu, key=k('workers'),
                                             help='Mặc định = số nhân CPU. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm.')
                else:
                    p['workers'] = 1
                    c1.caption('Máy 1 nhân: xử lý 1 hồ sơ một lúc.')
                p['sap_xep'] = c2.checkbox('Tự xếp hồ sơ vào thư mục riêng', value=True, key=k('sap_xep4'),
                                           help='Như Bước 0: PDF rời trong nguồn được chuyển vào <Mã>/ trước khi sao chép'
                                                + (' (ngay trên kho)' if kho_md else ''))
                if not tiep_nhan:
                    p['engine'] = (c2.radio('Engine', ['llm', 'tesseract'], horizontal=True, key=k('engine'))
                                   if getattr(cfg, 'TESSERACT_ENABLED', False) else 'llm')
                cu = dict(dots).get(ma_dot, {}).get('ocr') if kho_md else cfg.ket_qua_ocr_cu(cfg.thu_muc_dot(ma_dot))
                if cu:                                   # cùng mã phiên đã OCR: chỉ chạy được khi dời kết quả cũ vào _cu_
                    p['ghi_de'] = st.checkbox(f'Ép chạy lại: dọn kết quả OCR cũ của phiên {ma_dot}', value=False, key=k(f'ghi_de4_{ma_dot}'),
                                              help=('Dời kết quả OCR cũ của phiên trên kho vào dot/<mã phiên>/_cu_<thời gian>/ ngay trên Drive '
                                                    '(không xóa; từ chối khi máy khác còn đang OCR hồ sơ của phiên)' if kho_md else
                                                    'Chuyển ' + ', '.join(x.name for x in cu) + ' vào dot/<mã phiên>/_cu_<thời gian>/')
                                                   + ' (kể cả bảng rà soát đã kiểm và sao lưu — xóa tay khi chắc không cần) rồi OCR lại từ đầu '
                                                   '(tốn hạn mức). Không đụng kết quả Bước 1 (phan_loai/) và Bước 3 (bieu_mau/).')
                if p['source'] and not tiep_nhan:
                    n_pdf = tien_trinh.dem_pdf(p['source'])
                    if n_pdf:
                        uoc = tien_trinh.uoc_thoi_gian_ocr(n_pdf * 2.2, p['workers'])
                        st.caption(f'{n_pdf} PDF (~{n_pdf * 2.2:.0f} trang) → ước OCR khoảng {tien_trinh.dinh_dang_giay(uoc)} với {p["workers"]} hồ sơ song song.')
            elif mode in ('Tham gia OCR phiên đang chạy', 'Tổng hợp phiên nhiều máy'):
                dang = [b for b, ok in batches if not ok]       # đã tiếp nhận (có manifest), chưa tổng hợp (chưa có tong_ket.json)
                if not dang:
                    st.warning('Chưa có phiên nào đã tiếp nhận mà chưa tổng hợp — chạy "Tiếp nhận cho nhiều máy" trước.')
                p['batch_id'] = st.selectbox('Phiên nhiều máy đang OCR', ([ma_dot] if ma_dot in dang else []) + [b for b in dang if b != ma_dot],
                                             key=k('batch_id4n'), help='Phiên đã tiếp nhận lên kho, chưa có tổng kết') if dang else None
                if mode == 'Tham gia OCR phiên đang chạy':
                    p['che_do'] = 'ocr'
                    c1, c2 = st.columns([3, 2], vertical_alignment='bottom')
                    n_cpu = max(1, os.cpu_count() or 1)
                    if n_cpu > 1:
                        p['workers'] = c1.slider('Hồ sơ xử lý song song', 1, n_cpu, n_cpu, key=k('workers_tg'),
                                                 help='Số hồ sơ máy này làm cùng lúc; mỗi hồ sơ gửi 4 trang cùng lúc, 9router báo 429 thì giảm.')
                    else:
                        p['workers'] = 1
                        c1.caption('Máy 1 nhân: xử lý 1 hồ sơ một lúc.')
                    p['engine'] = (c2.radio('Engine', ['llm', 'tesseract'], horizontal=True, key=k('engine_tg'))
                                   if getattr(cfg, 'TESSERACT_ENABLED', False) else 'llm')
                    st.caption('Máy này nhận từng hồ sơ chưa máy nào làm xong, OCR, đẩy kết quả và thêm dòng vào bảng rà soát ngay (người '
                               'rà soát bắt đầu được luôn); chờ tới khi mọi hồ sơ xong, máy xong cuối tự tổng hợp.')
                else:
                    p['che_do'] = 'tong-hop'
                    p['cho_phep_thieu'] = st.checkbox('Tổng hợp cả khi còn hồ sơ chưa OCR', value=False, key=k('cho_phep_thieu'),
                                                      help='Mặc định từ chối khi còn hồ sơ chưa xong; tích để tổng hợp phần đã xong (tong_ket ghi rõ phần thiếu)')
                    st.caption('Thường không cần: máy "Tham gia" xong cuối tự tổng hợp. Dùng khi một máy treo / bị dừng sau khi mọi hồ sơ đã xong.')
            elif mode == CHAM_DIEM:
                co = [b for b, _ in batches]
                p['batch_id'] = st.selectbox('Phiên cần chấm', ([ma_dot] if ma_dot in co else []) + [b for b in co if b != ma_dot],
                                             key=k('batch_id4c')) if co else None
                p['cham_diem'] = True
                st.caption('So từng trường của phiên với bộ chuẩn → % ô đúng và dòng sai lệch trong danh_gia/<mã phiên>.md. '
                           + ('Bộ chuẩn chuan/bo_chuan.json dùng chung trên kho, do quản trị đưa lên.' if kho_md
                              else 'Bộ chuẩn tạo bằng dòng lệnh (danh_gia_ocr.py --tao-chuan-tu-ra-soat).'))
            else:
                co = [b for b, _ in batches]
                p['batch_id'] = st.selectbox('Phiên cần dựng lại bảng rà soát', ([ma_dot] if ma_dot in co else []) + [b for b in co if b != ma_dot],
                                             key=k('batch_id4b')) if co else None
                p['phan_tich_lai'], p['chi_tao_ra_soat'], p['cham_diem'] = False, True, False
        if stage == 5:
            done = [b for b, ok in batches if ok]
            if not done:
                st.warning('Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước.')
            p['batch_id'] = st.selectbox('Phiên OCR đã rà soát', ([ma_dot] if ma_dot in done else []) + [b for b in done if b != ma_dot],
                                         key=k('batch_id5')) if done else None
            if p.get('batch_id'):
                sheets = paths.list_ra_soat(p['batch_id'])
                p['ra_soat'] = str(st.selectbox('Bảng rà soát', sheets, format_func=lambda x: x.name, key=k('ra_soat5'))) if sheets else None
            mode5 = st.radio('Chế độ xuất', ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng'], key=k('mode5'), horizontal=True,
                             help='Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet "Chưa đạt chuẩn".')
            p['tach_chua_dat'] = mode5.startswith('Tách')

        # ---- lệnh + nút chạy
        try:
            script, args, warns = commands.build_argv(stage, p)
            cmd_err = None
        except ValueError as e:
            script, args, warns, cmd_err = None, [], [], str(e)
        if cmd_err:
            st.error(cmd_err)
        for w in warns:
            st.warning(w)
        if kho_md and stage == 1:                # lượt vẽ người dùng thấy khi bấm đã cảnh báo ghi đè phiên nào (_ghi_de_buoc1_moi)
            bao_truoc = st.session_state.get(k('b1_da_bao'))
            st.session_state[k('b1_da_bao')] = p['run_id'] if any(GHI_DE_B1 in w for w in warns) else None
        chan_ocr = None                          # OCR mới / Tham gia gọi model qua 9router: máy không gọi được thì khóa nút, không chạy hỏng
        if stage == 4 and p.get('engine') == 'llm':
            ok, ly_do = commands.ket_noi_ocr()
            if not ok:
                chan_ocr = (f'Máy này không gọi được model OCR ({ly_do}). OCR chỉ chạy ở máy có 9router — chạy chế độ này ở máy đó. '
                            'Máy này vẫn chạy được ' + ('Tiếp nhận, Tổng hợp, ' if kho_md else '') + 'Chỉ tạo lại bảng rà soát và rà soát.')
                st.info(chan_ocr)
        b1, b2 = st.columns([1, 3], vertical_alignment='center')
        run_clicked = b1.button('▶ Chạy', type='primary', disabled=bool(cmd_err or chan_ocr) or status['running'], width='stretch',
                                key=k('chay'))
        if status['running']:                    # một việc một lúc cho cả ứng dụng, kể cả việc của trang kia
            b2.caption('Đang có việc chạy — chờ xong hoặc dừng ở thanh trên.' if cua_trang
                       else 'Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó.')
        elif chan_ocr:
            b2.caption('OCR chỉ chạy ở máy có 9router.')
        elif not cmd_err:
            b2.caption(f'Lệnh: `{_lenh_ngan(script, args)}`')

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
            st.session_state.setdefault('da_xem', set()).add((luong, stage))
            if chon == MOI:                      # xong thì ô Mã phiên chuyển sang mã vừa chạy (đầu mục 1)
                st.session_state[k('chon_dot_sau')] = ma_dot
            st.rerun()
        except RuntimeError as e:
            st.error(str(e))

    with right:
        with st.container(border=True):
            st.markdown('**Sẵn sàng?**')
            checks = commands.readiness(stage, luong)
            for ok, msg in checks:
                st.markdown(f'{"✅" if ok else "❌"} {msg}')
            if checks and not all(ok for ok, _ in checks):
                st.caption('Vẫn bấm Chạy được, nhưng script có thể dừng hoặc cho kết quả rỗng.')
        info = commands.thong_tin_buoc(stage, luong)
        with st.expander('Bước này làm gì', expanded=(luong, stage) not in st.session_state.get('da_xem', set())):
            st.markdown(info['lam_gi'])
            st.markdown('**Cần làm trước:**\n' + '\n'.join(f'- {x}' for x in info['chuan_bi']))
            st.markdown(f'**Kết quả:** {info["ket_qua"]}')
            st.markdown('[❓ Hỏi đáp và hướng dẫn chi tiết](huong_dan)')

    if kho_md and stage == 4 and p.get('che_do') in ('ocr', 'tong-hop') and p.get('batch_id'):
        _bang_dieu_phoi(p['batch_id'])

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
                if sc == 4 and 'tiep-nhan' in status['argv']:     # phiên nhiều máy mới đưa PDF lên, chưa OCR
                    st.markdown('Tiếp theo: trên mỗi máy chọn chế độ **Tham gia OCR phiên đang chạy** với phiên này; '
                                '[Rà soát OCR](ra_soat_ocr) được ngay khi từng hồ sơ xong.')
                elif sc == 4 and 'danh_gia_ocr.py' in status['argv']:
                    st.caption('Điểm từng trường và các dòng sai lệch: file danh_gia/<mã phiên>.md của phiên (bảng điểm cũng ở cuối log).')
                elif sc == 4 and not chi_tao_ra_soat:
                    st.markdown('Tiếp theo: **[Rà soát OCR](ra_soat_ocr)** đối chiếu từng dòng với ảnh, rồi quay lại chạy Bước 5.')
                elif sc == 2:
                    st.markdown('Tiếp theo: nhập cột vàng ở trang [Sổ theo dõi](so_theo_doi) rồi chạy **Bước 3 — Đơn Word**.')
                elif sc == 3:
                    st.caption('Luồng Excel xong — đơn Word trong bieu_mau/ của phiên.')
                elif sc == 5:
                    st.caption('Xong — bàn giao file báo cáo và thư mục hồ sơ của phiên (trang Hỏi đáp → Hướng dẫn chi tiết mục 7).')
                elif ke is not None:
                    st.caption(f'Tiếp theo: chọn **{commands.nhan_buoc(ke, luong)}** trên thanh bước.')
        else:
            with st.container(border=True):
                st.error(f'{status["label"]} — dừng vì lỗi sau {status["elapsed"]} (mã thoát {status["returncode"]}). Dòng lỗi dưới đây '
                         'và khối Log nói nguyên nhân — sửa rồi bấm ▶ Chạy lại.')
                for ln in tt['loi']:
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
    # 5. Log + lịch sử
    # ==================================================================================================================
    if not status['running']:                    # lượt vẽ cả trang lúc rảnh (cả lượt _tien_do gọi khi việc xong): _log không st.rerun()
        st.session_state[k('was_running')] = False     # thêm một lần nữa (T5-106)
    with st.expander('Log', expanded=bool(status['label']) and cua_trang):
        l1, l2, l3 = st.columns([2, 2, 1], vertical_alignment='center')
        l1.segmented_control('Hiện', ['Tất cả', 'Chỉ cảnh báo & lỗi'], default='Tất cả', key=k('loc_log'), label_visibility='collapsed')
        l2.checkbox('Gom theo hồ sơ', value=True, key=k('gom_ho_so'), help='Bước 4: dòng từng trang gom vào một khối, bấm ▸ để xem')
        if status['log_file']:
            try:
                l3.download_button('⬇ Tải .log', open(status['log_file'], 'rb').read(), file_name=os.path.basename(status['log_file']),
                                   mime='text/plain', width='stretch', key=k('tai_log'))
            except OSError:
                pass

        @st.fragment(run_every=1.0 if runner.is_running() else None)
        def _log():
            text = runner.tail(3000)
            if st.session_state.get(k('loc_log')) == 'Chỉ cảnh báo & lỗi':
                text = '\n'.join(ln for ln in text.split('\n') if logview.classify(ln) in ('err', 'warn', 'step', 'ok', 'done'))
            nhung.html(logview.render(text, True, st.session_state.get(k('gom_ho_so'), True)), height=520)
            if not runner.is_running() and st.session_state.get(k('was_running')):
                st.session_state[k('was_running')] = False
                st.rerun()
            if runner.is_running():
                st.session_state[k('was_running')] = True

        _log()

    with st.expander('Lịch sử chạy', expanded=False):
        ls = tien_trinh.lich_su_log(cfg.HE_THONG_LOG_UI)
        if not ls:
            st.caption('Chưa có lần chạy nào từ giao diện.')
        for x in ls:
            buoc = commands.nhan_buoc(x['buoc'], x['luong']) if x['buoc'] in commands.STAGES else x['script']
            dau = '✅' if x['ma_thoat'] == 0 else ('❌' if x['ma_thoat'] is not None else '⏳')
            c1, c2 = st.columns([6, 1], vertical_alignment='center')
            c1.markdown(f'{dau} {x["luc"]:%d/%m %H:%M} · **{buoc}** — `{x["dong_cuoi"][:90]}`')
            c2.download_button('⬇ Tải', x['file'].read_bytes, file_name=x['file'].name, mime='text/plain', key=k(f'ls_{x["file"].name}'),
                               width='stretch')     # hàm: chỉ đọc khi bấm — vẽ trang không đọc 20 file, log bị xóa giữa chừng không vỡ trang
