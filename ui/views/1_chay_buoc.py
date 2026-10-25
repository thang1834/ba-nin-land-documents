"""Trang Chạy bước: chọn đợt một lần, stepper 6 bước có trạng thái, tham số + Chạy/Dừng bên trái, checklist sẵn sàng bên phải,
thanh tiến độ khi đang chạy, kết quả + log + lịch sử. Logic ở ui/core/commands.py (lệnh), ui/core/tien_trinh.py (tiến độ)."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from core import commands, logview, paths, tien_trinh
from core.runner import get_runner

runner = get_runner()
cfg = paths.config
NONE = '— không —'
MOI = '＋ Phiên mới…'
today = datetime.now().strftime('%Y-%m-%d')


def _ten_hien(p, files):
    """Chỉ tên file/thư mục; trùng tên thì kèm thư mục cha để phân biệt; thư mục có dấu '/' cuối."""
    p = Path(p)
    ten = p.name + ('/' if p.is_dir() else '')
    if p == cfg.INPUT_HO_SO:
        ten += '  (toàn bộ thư mục hồ sơ quét)'
    elif sum(1 for f in files if Path(f).name == p.name) > 1:
        ten = f'{p.parent.name}/{ten}'
    return ten


def _pick_file(label, files, key, allow_none=True, help=None):
    """Ô chọn file: hiện tên ngắn, giá trị là đường dẫn tuyệt đối; dưới ô ghi đường dẫn tương đối (xuống dòng được khi dài)."""
    files = [Path(f) for f in files]
    opts = ([None] if allow_none else []) + files
    choice = st.selectbox(label, opts, format_func=lambda p: NONE if p is None else _ten_hien(p, files), key=key, help=help)
    if choice is not None:
        choice = Path(choice)                    # session_state có thể giữ str từ lần chạy trước
        st.caption(f'📄 `{paths.rel(choice)}`' if choice.is_file() else f'📁 `{paths.rel(choice)}`')
    return None if choice is None else str(choice)


def _lenh_ngan(script, args):
    """Lệnh hiển thị: đường dẫn trong thư mục dự án rút về tương đối cho dễ đọc (lệnh thật vẫn dùng tuyệt đối)."""
    return commands.display_command(script, [paths.rel(a) if os.path.isabs(str(a)) else a for a in args])


def _mo_thu_muc(duong_dan):
    p = paths.ROOT / duong_dan
    p = p if p.is_dir() else p.parent
    if p.exists():
        subprocess.Popen(['explorer', str(p)])


# ======================================================================================================================
# 1. Ngữ cảnh: địa bàn (từ thanh bên) + mã đợt đang làm (một lần cho cả trang)
# ======================================================================================================================
dots = paths.list_dot()
ma_dots = [m for m, _ in dots]
h1, h2, h3 = st.columns([2, 3, 4], vertical_alignment='bottom')
h1.markdown(f'**Địa bàn** `{cfg.DIA_BAN}`')
chon = h2.selectbox('Mã phiên đang làm', [MOI] + ma_dots, key='chon_dot',
                    help='Một mã phiên dùng chung cho Bước 1–5: mọi kết quả nằm trong dot/<mã phiên>/. Chọn phiên đã có hoặc đặt mã mới.')
if chon == MOI:
    ma_dot = h3.text_input('Mã phiên mới', st.session_state.get('ma_dot_moi', f'phien_{today}'), key='ma_dot_moi',
                           help='Chữ, số, gạch dưới/gạch ngang; không trùng phiên đã có').strip()
else:
    ma_dot = chon
    tt0 = dict(dots).get(ma_dot, {})
    h3.caption((f'TDP {tt0["tdp"]}' + (' (suy từ tên file)' if tt0.get('tdp_suy') else '') + ' · ' if tt0.get('tdp') else '')
               + 'Đã có: ' + (', '.join(k for k, v in (('Bước 1', tt0.get('phan_loai')), ('Bước 4', tt0.get('ocr')),
                                                      ('OCR xong', tt0.get('ocr_xong'))) if v) or '(trống)'))
trang_thai = tien_trinh.trang_thai_dot(ma_dot)


def _nhan_buoc(s):
    return f'{tien_trinh.bieu_tuong(trang_thai[s])} {s} · {tien_trinh.TEN_BUOC[s]}'


stage = st.segmented_control('Bước', list(commands.STAGES), format_func=_nhan_buoc, default=st.session_state.get('stage_sel', 0),
                             key='stage_sel', width='stretch', help='✓ đã có kết quả cho phiên này · ● dở dang · ○ chưa chạy')
if stage is None:
    stage = 0
status = runner.status()
la_buoc = status['label'] in {v[1] for v in commands.STAGES.values()}

# ======================================================================================================================
# 2. Đang chạy: thanh tiến độ tự làm mới
# ======================================================================================================================
if status['running'] and la_buoc:
    @st.fragment(run_every=1.0)
    def _tien_do():
        s = runner.status()
        if not s['running']:
            st.rerun()
        troi = (datetime.now() - runner.started_at).total_seconds() if runner.started_at else None
        td = tien_trinh.doc_tien_do(runner.tail(400), giay_troi=troi)
        with st.status(f'Đang chạy {s["label"]} — {td["thong_diep"]} — {s["elapsed"]}', state='running', expanded=True):
            if td['i'] is not None and td['n']:
                st.progress(min(1.0, td['i'] / td['n']), text=f'{td["i"]} / {td["n"]} hồ sơ')
            elif td['pha']:
                st.caption(td['pha'])
            with st.popover('⏹ Dừng việc đang chạy'):
                st.warning('Dừng sẽ giết cả tiến trình con; phiên Bước 4 dở dang phải chạy lại với mã phiên mới.')
                if st.button('Xác nhận dừng', type='primary', key='xac_nhan_dung'):
                    runner.stop()
                    st.rerun()
    _tien_do()

# ======================================================================================================================
# 3. Thân trang: trái = tham số + Chạy; phải = sẵn sàng + mô tả bước
# ======================================================================================================================
left, right = st.columns([3, 2], vertical_alignment='top')
p = {}
raw = paths.list_raw_excel()
runs = paths.list_runs()
batches = paths.list_batches()

with left, st.container(border=True):
    st.markdown(f'#### {commands.STAGES[stage][1]}')
    if stage in (0, 1):
        if not raw:
            st.warning(f'Chưa có Excel trong `{paths.rel(cfg.INPUT_EXCEL)}`.')
        p['moi'] = _pick_file('File TDP mới', raw, 'moi', allow_none=(stage == 0), help='Ưu tiên khi trùng thửa với file cũ')
        c1, c2 = st.columns(2)
        with c1:
            p['cu'] = _pick_file('File TDP cũ để gộp', raw, 'cu')
        with c2:
            p['da_xu_ly'] = _pick_file('Tổng hợp thửa đã xử lý', raw, 'dxl')
        p['da_xu_ly_sheet'] = st.text_input('Sheet đã xử lý', 'BIEU 01', key='dxl_sheet') if p['da_xu_ly'] else 'BIEU 01'
    if stage == 0:
        p['incoming'] = _pick_file('Hồ sơ quét định OCR', paths.list_incoming_sources(), 'inc',
                                   help='Thư mục bộ hồ sơ trong dau_vao/ho_so_quet/ hoặc file ZIP')
        p['sap_xep'] = st.checkbox('Sắp xếp mỗi hồ sơ vào một thư mục riêng', value=True, key='sap_xep', disabled=not p['incoming'],
                                   help='Di chuyển PDF rời trong thư mục đã chọn vào <Mã>/ (giữ tên, không ghi đè) — việc duy nhất Bước 0 ghi vào đĩa')
        p['dot'] = ma_dot
    if stage == 1:
        p['run_id'] = ma_dot
        # Tổ dân phố của đợt: ghi cột TDP + phan_loai.json; là phạm vi lọc (profile) ở thanh bên. Gợi ý từ tên file TDP mới.
        # Key của ô gắn với file đã chọn: đổi file là ô tạo lại và nhận gợi ý mới (widget có key giữ giá trị cũ, bỏ qua index).
        # Không suy được từ tên file thì mặc định "Khác…" (phải gõ tay), không tự gán TDP của đợt khác.
        goi_y = cfg.tdp_tu_ten_file(p['moi']) if p.get('moi') else ''
        kf = cfg.chuan_hoa_ten(Path(p['moi']).stem) if p.get('moi') else 'none'
        tdp_ds = list(paths.list_tdp())
        KHAC = 'Khác…'
        trung = next((t for t in tdp_ds if cfg.chuan_tdp(t) == cfg.chuan_tdp(goi_y)), '') if goi_y else ''
        ds = ([trung or goi_y] if goi_y else []) + [t for t in tdp_ds if t != trung] + [KHAC]
        chon_tdp = st.selectbox('Tổ dân phố của phiên', ds if goi_y else [KHAC] + tdp_ds, key=f'tdp1_{kf}',
                                help='Mỗi TDP một phiên Bước 1. Tên này ghi vào cột TDP của PHAN_LOAI_DAT và dùng làm phạm vi lọc ở thanh bên. '
                                     'Gợi ý từ tên file TDP mới ("TDP Bích Động_1.xlsx" → Bích Động).')
        p['tdp'] = (st.text_input('Tên tổ dân phố', key=f'tdp1_khac_{kf}', placeholder='Bích Động').strip() if chon_tdp == KHAC else chon_tdp)
        if not p['tdp']:
            st.warning('Cần tên tổ dân phố — nút Chạy chỉ bật khi đã có.')
    if stage == 2:
        nguon = ([ma_dot] if ma_dot in runs else []) + [r for r in runs if r != ma_dot]
        if not nguon:
            st.warning('Chưa có phiên nào chạy Bước 1.')
        p['run_id'] = st.selectbox('Kết quả Bước 1 làm đầu vào', nguon, key='run_id2',
                                   help='Sổ theo dõi của địa bàn dùng chung mọi phiên; chạy lại giữ dữ liệu nhập tay') if nguon else None
    if stage == 3:
        p['run_id'] = ma_dot
        st.caption('Chỉ tạo đơn cho dòng sổ theo dõi: Đã xác minh + Chưa cấp + Đồng sử dụng = Không + đủ chủ/CCCD/địa chỉ.')
    if stage == 4:
        mode = st.radio('Chế độ', ['OCR mới', 'Chỉ tạo lại bảng rà soát'], key='mode4', horizontal=True,
                        help='OCR mới: đọc PDF bằng AI (tốn hạn mức). Chỉ tạo lại bảng: dựng lại ra_soat.xlsx từ kết quả đã có.')
        if mode == 'OCR mới':
            src = paths.list_incoming_sources()
            p['source'] = _pick_file('Nguồn PDF/ZIP', src, 'src', allow_none=False,
                                     help='Thư mục bộ hồ sơ trong dau_vao/ho_so_quet/ (PDF rời hay đã xếp <Mã>/ đều được) hoặc ZIP') if src else None
            p['batch_id'] = ma_dot
            c1, c2 = st.columns([3, 2], vertical_alignment='bottom')
            n_cpu = max(1, os.cpu_count() or 1)
            p['workers'] = c1.slider('Hồ sơ xử lý song song', 1, n_cpu, n_cpu, key='workers',
                                     help='Mặc định = số nhân CPU. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm.')
            p['sap_xep'] = c2.checkbox('Tự xếp hồ sơ vào thư mục riêng', value=True, key='sap_xep4',
                                       help='Như Bước 0: PDF rời trong nguồn được chuyển vào <Mã>/ trước khi sao chép')
            p['engine'] = (c2.radio('Engine', ['llm', 'tesseract'], horizontal=True, key='engine')
                           if getattr(cfg, 'TESSERACT_ENABLED', False) else 'llm')
            cu = cfg.ket_qua_ocr_cu(cfg.thu_muc_dot(ma_dot))
            if cu:                                   # cùng mã đợt đã OCR: chỉ chạy được khi chịu xóa kết quả cũ
                p['ghi_de'] = st.checkbox(f'Ép chạy lại: dọn kết quả OCR cũ của phiên {ma_dot}', value=False, key=f'ghi_de4_{ma_dot}',
                                          help='Chuyển ' + ', '.join(x.name for x in cu) + ' vào dot/<mã phiên>/_cu_<thời gian>/ '
                                               '(kể cả bảng rà soát đã kiểm và sao lưu — xóa tay khi chắc không cần) rồi OCR lại từ đầu '
                                               '(tốn hạn mức). Không đụng kết quả Bước 1 (phan_loai/) và Bước 3 (bieu_mau/).')
            if p['source']:
                n_pdf = tien_trinh.dem_pdf(p['source'])
                if n_pdf:
                    uoc = tien_trinh.uoc_thoi_gian_ocr(n_pdf * 2.2, p['workers'])
                    st.caption(f'{n_pdf} PDF (~{n_pdf * 2.2:.0f} trang) → ước OCR khoảng {tien_trinh.dinh_dang_giay(uoc)} với {p["workers"]} hồ sơ song song.')
        else:
            co = [b for b, _ in batches]
            p['batch_id'] = st.selectbox('Phiên cần dựng lại bảng rà soát', ([ma_dot] if ma_dot in co else []) + [b for b in co if b != ma_dot],
                                         key='batch_id4b') if co else None
            p['phan_tich_lai'], p['chi_tao_ra_soat'], p['cham_diem'] = False, True, False
    if stage == 5:
        done = [b for b, ok in batches if ok]
        if not done:
            st.warning('Chưa có phiên OCR (Bước 4) nào xong.')
        p['batch_id'] = st.selectbox('Phiên OCR đã rà soát', ([ma_dot] if ma_dot in done else []) + [b for b in done if b != ma_dot],
                                     key='batch_id5') if done else None
        if p.get('batch_id'):
            sheets = paths.list_ra_soat(p['batch_id'])
            p['ra_soat'] = str(st.selectbox('Bảng rà soát', sheets, format_func=lambda x: x.name, key='ra_soat5')) if sheets else None
        mode5 = st.radio('Chế độ xuất', ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng'], key='mode5', horizontal=True,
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
    b1, b2 = st.columns([1, 3], vertical_alignment='center')
    run_clicked = b1.button('▶ Chạy', type='primary', disabled=bool(cmd_err) or status['running'], width='stretch', key='chay')
    if status['running']:
        b2.caption('Đang có việc chạy — chờ xong hoặc dừng ở thanh trên.')
    elif not cmd_err:
        b2.caption(f'Lệnh: `{_lenh_ngan(script, args)}`')

if run_clicked:
    # Khóa API: đã nằm trong os.environ của server (từ .secrets/khoa_api.env hoặc biến môi trường)
    # → tiến trình con kế thừa; không truyền qua tham số, không ghi log. Địa bàn truyền qua GTDD_DIA_BAN.
    try:
        runner.start(commands.STAGES[stage][1], script, args, extra_env=commands.moi_truong_chay())
        st.session_state['ket_qua_chay'] = commands.ket_qua_duong_dan(stage, p)
        st.session_state['stage_chay'] = stage
        st.session_state.setdefault('da_xem', set()).add(stage)
        st.rerun()
    except RuntimeError as e:
        st.error(str(e))

with right:
    with st.container(border=True):
        st.markdown('**Sẵn sàng?**')
        checks = commands.readiness(stage)
        for ok, msg in checks:
            st.markdown(f'{"✅" if ok else "❌"} {msg}')
        if checks and not all(ok for ok, _ in checks):
            st.caption('Vẫn bấm Chạy được, nhưng script có thể dừng hoặc cho kết quả rỗng.')
    info = commands.STAGE_INFO[stage]
    with st.expander('Bước này làm gì', expanded=stage not in st.session_state.get('da_xem', set())):
        st.markdown(info['lam_gi'])
        st.markdown('**Cần làm trước:**\n' + '\n'.join(f'- {x}' for x in info['chuan_bi']))
        st.markdown(f'**Kết quả:** {info["ket_qua"]}')
        st.markdown('[📖 Hướng dẫn chi tiết](huong_dan)')

# ======================================================================================================================
# 4. Kết quả lần chạy gần nhất (bước của trang này)
# ======================================================================================================================
if status['label'] and la_buoc and not status['running']:
    tt = tien_trinh.tom_tat_log(runner.tail(400))
    ket_qua = st.session_state.get('ket_qua_chay', '')
    if status['returncode'] == 0:
        with st.container(border=True):
            k1, k2 = st.columns([4, 1], vertical_alignment='center')
            k1.success(f'{status["label"]} — xong sau {status["elapsed"]}' + (f'. Kết quả: `{ket_qua}`' if ket_qua else ''))
            if ket_qua and k2.button('📂 Mở thư mục', key='mo_thu_muc', width='stretch'):
                _mo_thu_muc(ket_qua)
            for ln in tt['ket_qua'][1:]:
                st.caption(ln)
            sc = st.session_state.get('stage_chay')
            if sc == 4 and not st.session_state.get('chi_tao_ra_soat_vua_chay'):
                st.markdown('Tiếp theo: **[Rà soát OCR](ra_soat_ocr)** đối chiếu từng dòng với ảnh, rồi quay lại chạy Bước 5.')
            elif sc in (0, 1, 2, 3) and sc + 1 in commands.STAGES:
                st.caption(f'Tiếp theo: chọn **{commands.STAGES[sc + 1][1]}** trên thanh bước.')
    else:
        with st.container(border=True):
            st.error(f'{status["label"]} — dừng vì lỗi sau {status["elapsed"]} (mã thoát {status["returncode"]}).')
            for ln in tt['loi']:
                st.markdown(f'`{ln}`')
elif status['label'] and not la_buoc:
    st.caption(f'Việc {"đang chạy" if status["running"] else "gần nhất"} là "{status["label"]}" — log ở trang Bản đồ.')

# ======================================================================================================================
# 5. Log + lịch sử
# ======================================================================================================================
with st.expander('Log', expanded=bool(status['label']) and la_buoc):
    l1, l2, l3 = st.columns([2, 2, 1], vertical_alignment='center')
    loc = l1.segmented_control('Hiện', ['Tất cả', 'Chỉ cảnh báo & lỗi'], default='Tất cả', key='loc_log', label_visibility='collapsed')
    gom_ho_so = l2.checkbox('Gom theo hồ sơ', value=True, key='gom_ho_so', help='Bước 4: dòng từng trang gom vào một khối, bấm ▸ để xem')
    if status['log_file']:
        try:
            l3.download_button('⬇ Tải .log', open(status['log_file'], 'rb').read(), file_name=os.path.basename(status['log_file']),
                               mime='text/plain', width='stretch', key='tai_log')
        except OSError:
            pass

    @st.fragment(run_every=1.0 if runner.is_running() else None)
    def _log():
        text = runner.tail(3000)
        if st.session_state.get('loc_log') == 'Chỉ cảnh báo & lỗi':
            text = '\n'.join(ln for ln in text.split('\n') if logview.classify(ln) in ('err', 'warn', 'step', 'ok', 'done'))
        components.html(logview.render(text, True, st.session_state.get('gom_ho_so', True)), height=520, scrolling=False)
        if not runner.is_running() and st.session_state.get('was_running'):
            st.session_state['was_running'] = False
            st.rerun()
        if runner.is_running():
            st.session_state['was_running'] = True

    _log()

with st.expander('Lịch sử chạy', expanded=False):
    ls = tien_trinh.lich_su_log(cfg.HE_THONG_LOG_UI)
    if not ls:
        st.caption('Chưa có lần chạy nào từ giao diện.')
    for x in ls:
        buoc = commands.STAGES[x['buoc']][1] if x['buoc'] in commands.STAGES else x['script']
        dau = '✅' if x['ma_thoat'] == 0 else ('❌' if x['ma_thoat'] is not None else '⏳')
        c1, c2 = st.columns([6, 1], vertical_alignment='center')
        c1.markdown(f'{dau} {x["luc"]:%d/%m %H:%M} · **{buoc}** — `{x["dong_cuoi"][:90]}`')
        c2.download_button('Tải', x['file'].read_bytes(), file_name=x['file'].name, mime='text/plain', key=f'ls_{x["file"].name}', width='stretch')
