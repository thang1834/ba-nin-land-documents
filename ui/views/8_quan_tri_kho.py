"""Trang Quản trị kho (chế độ kho Drive; chỉ máy quản trị — kho_ui.la_quan_tri: Gmail đang đăng nhập là tài khoản kho hoặc máy có token kho,
máy khác chỉ thấy lời nhắc): những việc trước đây chỉ làm bằng dòng lệnh với token kho. Năm tab — Địa bàn & thành viên (yêu cầu địa bàn
mới của thành viên: Tạo và chia sẻ / Từ chối; ai có quyền gì, thêm người trọn gói như kho_chia_se.py --them-nguoi, bỏ quyền), Việc nền
(kho_nhan_so_huu.py: lần chạy theo lịch gần nhất từ log, Chạy
ngay, cài / gỡ lịch, file của mọi người chờ về kho, dung lượng kho), Khóa (khóa trên toàn kho, dọn khóa hết hạn), Lịch báo cáo ngày
(bao_cao_ngay.py --cai-lich --vai kho), Chế độ kho của máy này. Mọi thao tác ghi có bước xác nhận (popover); lệnh chạy qua JobRunner nên
log hiện ngay trên trang. Số liệu từ kho nhớ 30 s (kho_ui.quan_tri_tom_tat) — nút ↻ đọc lại. Tạo địa bàn mới: hộp Thêm địa bàn
(nút ＋ cạnh ô Địa bàn ở thanh bên) hoặc từ yêu cầu của thành viên. Phần thuần Python: core/quan_tri_kho.py."""

import streamlit as st

import kho
import kho_nhan_so_huu as VN
from core import kho_ui, paths, quan_tri_kho as QT, tien_trinh
from core.runner import get_runner
from kho import chia_se, dung_luong
from kho.loi import KhoLoi

cfg = paths.config
runner = get_runner()
status = runner.status()
NGUON_CHE_DO = {'bien': 'biến môi trường `KHO_BACKEND`', 'cau_hinh': '`data/cau_hinh.json` (khóa `"kho"`)',
                'mac_dinh': 'mặc định (không đặt gì → `local`)'}

if not kho_ui.tren_kho():
    st.info('Trang này chỉ dùng ở chế độ kho Drive (`KHO_BACKEND=drive`).')
    st.stop()
try:
    if not kho_ui.la_quan_tri():
        st.info('Trang **Quản trị kho** chỉ dùng được ở **máy quản trị**: máy đã đăng nhập tài khoản kho bằng '
                '`python -X utf8 scripts/kho_dang_nhap.py --kho`, hoặc Gmail đang đăng nhập chính là tài khoản kho. Máy này là máy '
                'thành viên — cần thêm người, địa bàn hay dọn kho thì báo quản trị.')
        st.stop()
    kq_email = kho_ui.ket_noi_quan_tri().ai.email                 # tài khoản kho
    nguoi_email = kho_ui.ket_noi()[0].ai.email                    # Gmail đang đăng nhập máy này (có thể chính là tài khoản kho)
except KhoLoi as e:
    st.error(f'Không mở được kho bằng tài khoản kho: {e}')
    st.stop()

for loai, cau in st.session_state.pop('qt_thong_bao', []):           # kết quả thao tác lượt trước (sau st.rerun)
    getattr(st, loai)(cau)


def _bao(loai, cau):
    st.session_state.setdefault('qt_thong_bao', []).append((loai, cau))


def _chay(khoa, script, args):
    """Chạy một lệnh quản trị qua JobRunner (log hiện ở khối đầu trang) rồi vẽ lại."""
    try:
        runner.start(QT.NHAN[khoa], script, args)
    except RuntimeError as e:
        _bao('error', str(e))
    st.rerun()


def _xac_nhan(nhan, key, cau, ham, disabled=False, canh_bao=''):
    """Nút mở hộp xác nhận: `cau` nói rõ sắp làm gì (`canh_bao` nếu có, màu vàng); bấm **Xác nhận** mới gọi ham()."""
    with st.popover(nhan, disabled=disabled):
        if canh_bao:
            st.warning(canh_bao)
        st.caption(cau)
        if st.button('Xác nhận', key=key, type='primary'):
            ham()


# ---- việc của trang đang chạy / vừa xong (JobRunner dùng chung cả app)
cua_trang = status['label'] in QT.NHAN.values()
if cua_trang and not status['running'] and st.session_state.get('qt_da_lam_moi') != runner.finished_count():
    kho_ui.lam_moi()                                        # lệnh vừa xong: đọc lại số liệu kho và lịch
    st.session_state['qt_da_lam_moi'] = runner.finished_count()
c_tieu_de, c_lam_moi = st.columns([6, 1], vertical_alignment='center')
c_tieu_de.caption(f'Máy quản trị — tài khoản kho **{kq_email}**. Tạo địa bàn mới: nút **＋** cạnh ô Địa bàn ở thanh bên, hoặc từ yêu cầu '
                  'của thành viên ở tab Địa bàn & thành viên.')
if c_lam_moi.button('↻ Đọc lại', key='qt_lam_moi', help='Đọc lại số liệu từ kho (bình thường nhớ 30 giây)'):
    kho_ui.lam_moi()
    st.rerun()
if status['running'] and cua_trang:
    @st.fragment(run_every='2s')
    def _theo_doi():
        s = runner.status()
        if not s['running']:
            st.rerun()
        st.warning(f'Đang chạy: {s["label"]} ({s["elapsed"]})')          # cùng kiểu hộp với khối Đang chạy ở thanh bên
        st.code(runner.tail(40) or '(chưa có log)')
        with st.popover('⏹ Dừng'):                  # nhãn và hộp xác nhận chung với trang Chạy bước (T6-102)
            st.warning('Dừng giữa chừng: lệnh có thể mới làm được một phần — xem log rồi chạy lại.')
            if st.button('Xác nhận dừng', type='primary', key='qt_dung'):
                runner.stop()
                st.rerun()
    _theo_doi()
elif cua_trang:
    (st.success if status['returncode'] == 0 else st.warning)(
        f'{status["label"]}: {"xong" if status["returncode"] == 0 else "dừng / có lỗi"} sau {status["elapsed"]} (mã thoát {status["returncode"]}).')
    with st.expander('Log lệnh vừa chạy', expanded=status['returncode'] != 0):
        st.code(runner.tail(80) or '(không có log)')
elif status['running']:
    st.caption(f'Đang có việc khác chạy ({status["label"]}) — các lệnh ở trang này chờ xong mới bấm được.')

try:
    tt = kho_ui.quan_tri_tom_tat()
except KhoLoi as e:
    st.error(f'Không đọc được kho bằng tài khoản kho: {e}')
    st.stop()
BC = paths.load_script('bao_cao_ngay.py')
khoa_lenh = status['running']

tab_tv, tab_vn, tab_khoa, tab_bc, tab_cd = st.tabs(['👥 Địa bàn & thành viên', '⚙️ Việc nền', '🔒 Khóa', '📈 Lịch báo cáo ngày', '💽 Chế độ kho'])

# ---------------------------------------------------------------- địa bàn & thành viên
with tab_tv:
    yc = tt['yeu_cau_dia_ban']
    if yc:
        st.markdown(f'**{len(yc)} yêu cầu địa bàn mới** của thành viên (hộp Thêm địa bàn → *Gửi yêu cầu cho quản trị*; file trong '
                    '`_he_thong/yeu_cau/`). *Tạo và chia sẻ* = tạo thư mục trên kho bằng tài khoản kho rồi cấp trọn gói cho người gửi.')
        for t_yc, d_yc, nguoi_gui in yc:
            ma_yc, ten_yc = d_yc.get('ma') or '?', d_yc.get('dia_ban') or '?'
            c_mo_ta, c_tao, c_tu_choi = st.columns([4, 1.4, 1.1], vertical_alignment='center')
            c_mo_ta.markdown(f'`{ma_yc}` — "{ten_yc}" cho **{nguoi_gui or d_yc.get("tu") or "?"}** (máy {d_yc.get("may") or "?"}, lúc '
                             f'{tien_trinh.gio_may(d_yc.get("luc"))})'
                             + ('' if nguoi_gui else ' — ⚠ không xác thực được người gửi: chủ file yêu cầu trên Drive khác tên khai, '
                                                     'chỉ từ chối được'))

            def _lam(t=t_yc, d=d_yc, ng=nguoi_gui):
                try:
                    ma_moi, da_co = kho_ui.lam_yeu_cau_dia_ban(t, d, ng)
                except (KhoLoi, ValueError) as e:
                    _bao('error', f'Không làm được yêu cầu `{d.get("ma")}`: {e}')
                else:
                    _bao('success', ('Địa bàn đã có từ trước' if da_co else 'Đã tạo') + f' `{ma_moi}`'
                         + ('' if da_co else f' (tên trên Drive "{d.get("dia_ban")}")')
                         + f' và cấp cho **{ng}** quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`; yêu cầu chuyển sang `da_xu_ly/`.')
                st.rerun()

            def _tu_choi(t=t_yc, d=d_yc):
                try:
                    kho_ui.tu_choi_yeu_cau_dia_ban(t, d)
                except KhoLoi as e:
                    _bao('error', f'Không từ chối được yêu cầu `{d.get("ma")}`: {e}')
                else:
                    _bao('success', f'Đã từ chối yêu cầu `{d.get("ma")}` của {d.get("tu")}; yêu cầu chuyển sang `da_xu_ly/`.')
                st.rerun()
            with c_tao:
                if nguoi_gui:
                    _xac_nhan('Tạo và chia sẻ', f'qt_yc_tao_{t_yc.id}', f'Tạo `{ma_yc}` (tên trên Drive "{ten_yc}"; đã có thì chỉ chia sẻ) '
                              f'bằng tài khoản kho và cấp cho **{nguoi_gui}** quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`.',
                              _lam, disabled=khoa_lenh)
            with c_tu_choi:
                _xac_nhan('Từ chối', f'qt_yc_tu_choi_{t_yc.id}', f'Không tạo `{ma_yc}`; yêu cầu chuyển sang `da_xu_ly/` với kết quả "tu_choi".',
                          _tu_choi, disabled=khoa_lenh)
        st.divider()
    ds = tt['dia_ban']
    if not ds:
        st.warning('Kho chưa có địa bàn nào — tạo bằng nút **＋** cạnh ô Địa bàn ở thanh bên.')
    else:
        st.dataframe([{'Địa bàn': t.duong_dan, 'Tên trên Drive': t.ten_drive, 'Drive': f'https://drive.google.com/drive/folders/{t.id}'}
                      for t in ds], hide_index=True, width='stretch',
                     column_config={'Drive': st.column_config.LinkColumn('Drive', display_text='Mở')})
        ten_db = [t.duong_dan for t in ds]
        if st.session_state.get('qt_dia_ban') not in ten_db:
            st.session_state['qt_dia_ban'] = cfg.DIA_BAN if cfg.DIA_BAN in ten_db else ten_db[0]
        db = st.selectbox('Địa bàn', ten_db, key='qt_dia_ban', help='Xem ai có quyền với thư mục địa bàn này trên kho; thêm / bỏ người ở dưới.')
        try:
            quyen = kho_ui.quan_tri_quyen(db)
        except KhoLoi as e:
            st.error(f'Không đọc được quyền của {db}: {e}')
            quyen = []
        st.markdown(f'**Ai có quyền với `{db}`**')
        st.dataframe([{'Gmail': q['email'] or q['loai'], 'Quyền': chia_se.TEN_VAI.get(q['vai'], q['vai']),
                       'Chờ nhận sở hữu': '✓' if q['cho_nhan'] else ''} for q in quyen], hide_index=True, width='stretch')
        c_them, c_bo = st.columns(2)
        with c_them:
            email = st.text_input('Gmail người làm mới', key='qt_email', placeholder='ten@gmail.com',
                                  help='Cấp trọn gói như kho_chia_se.py --them-nguoi: sửa địa bàn này và _he_thong, xem templates và chuan.').strip()

            def _them():
                try:
                    goi = kho_ui.them_nguoi(db, email)
                except (KhoLoi, ValueError) as e:
                    _bao('error', f'Không thêm được {email}: {e}')
                else:
                    _bao('success', f'Đã cấp cho **{email}**: ' + ', '.join(f'{chia_se.TEN_VAI[v]} `{p}`' for p, v in goi) + '.')
                    _bao('warning', f'App Google đang ở chế độ Testing: thêm {email} vào **Test users** (Google Auth Platform → Audience) '
                                    'trước khi người đó đăng nhập; token hết hạn sau 7 ngày thì đăng nhập lại.')
                st.rerun()
            _xac_nhan('Thêm người', 'qt_them_xac_nhan', f'Sẽ cấp cho **{email or "…"}**: quyền sửa `{db}` và `_he_thong`, quyền xem '
                      '`templates` và `chuan`. Nhớ thêm Gmail này vào Test users của app Google.', _them, disabled=not email or khoa_lenh)
        with c_bo:
            nguoi = [q['email'] for q in quyen if q['loai'] == 'user' and q['vai'] != 'owner' and q['email']]
            bo = st.selectbox('Người cần bỏ quyền', nguoi, key='qt_bo_email', disabled=not nguoi,
                              help='Chỉ bỏ quyền trên địa bàn đang chọn; tích ô trong hộp xác nhận để bỏ cả ở thư mục chung.') if nguoi else None

            def _bo(ca_chung):
                try:
                    kq = kho_ui.thu_quyen(db, bo, ca_chung)
                except KhoLoi as e:
                    _bao('error', f'Không bỏ được quyền của {bo}: {e}')
                else:
                    da = [p for p, co in kq if co]
                    khong = [p for p, co in kq if not co]
                    _bao('success', f'Đã bỏ quyền của **{bo}** với ' + ', '.join(f'`{p}`' for p in da) + '.' if da else
                         f'{bo} vốn không có quyền riêng với `{db}`.')
                    if da and khong:
                        st.session_state['qt_thong_bao'].append(('caption', f'Vốn không có quyền riêng: {", ".join(khong)}.'))
                st.rerun()
            with st.popover('Bỏ quyền', disabled=bo is None or khoa_lenh):
                st.warning('Trước khi bỏ quyền người nghỉ: bấm **Chạy ngay** ở tab Việc nền để file người đó tạo đã về kho — file họ '
                           'chưa đề nghị chuyển vẫn thuộc Gmail của họ sau khi bỏ quyền.')
                ca_chung = st.checkbox('Bỏ cả quyền ở thư mục chung `_he_thong`, `templates`, `chuan` (người này không còn địa bàn nào)',
                                       key='qt_bo_chung')
                st.caption(f'Sẽ bỏ quyền của **{bo or "…"}** với `{db}`' + (' và các thư mục chung.' if ca_chung else '.'))
                if st.button('Xác nhận', key='qt_bo_xac_nhan', type='primary'):
                    _bo(ca_chung)

# ---------------------------------------------------------------- việc nền máy quản trị
with tab_vn:
    st.markdown('**Việc nền máy quản trị** — `scripts/kho_nhan_so_huu.py`, Task Scheduler gọi 10 phút/lần: nhận sở hữu file mọi người đã '
                'đề nghị, làm yêu cầu bỏ đầu ra cũ, siết khóa dòng tiêu đề Google Sheet về tài khoản kho, dọn khóa hết hạn của kho, ghi dung '
                'lượng kho cho mọi máy đọc. Chỉ chạy khi tài khoản Windows này đang đăng nhập máy.')
    lich_vn = QT.doc_lich(VN.TEN_LICH)
    st.markdown(QT.mo_ta_lich(VN.TEN_LICH, lich_vn, 'mỗi 10 phút'))
    lc = QT.lan_chay_cuoi(cfg.HE_THONG_DIR / 'kho_nhan_so_huu')
    if lc:
        (st.error if lc['loi'] else st.success)(f'Lần chạy theo lịch gần nhất trên máy này: **{lc["luc"] or "?"}** — '
                                                 f'{"có lỗi" if lc["loi"] else "không lỗi"} (`{paths.rel(lc["tep"])}`).')
        with st.expander('Log lượt đó', expanded=lc['loi']):
            st.code('\n'.join(lc['dong']) or '(trống)')
    else:
        st.info('Chưa có log lịch trên máy này (`data/_he_thong/kho_nhan_so_huu/`) — lịch chưa chạy lần nào, hoặc chưa cài.')
    bg = tt['ban_ghi']
    st.caption(('Dung lượng kho ghi lần cuối ' + (tien_trinh.gio_may(bg.luc) or '?') if bg else 'Việc nền chưa ghi dung lượng kho lần nào')
               + (f'; siết khóa tiêu đề Sheet tới {tt["siet_khoa_den"]}.' if tt['siet_khoa_den'] else '.'))
    c1, c2, c3 = st.columns(3)
    with c1:
        _xac_nhan('▶ Chạy ngay', 'qt_chay_xac_nhan', 'Chạy một lượt việc nền ngay bây giờ bằng tài khoản kho (vài chục giây tới vài phút); '
                  'log hiện ở đầu trang.', lambda: _chay('chay', 'kho_nhan_so_huu.py', []), disabled=khoa_lenh)
    with c2:
        _xac_nhan('Cài lịch', 'qt_cai_lich_vn_xac_nhan', f'Đăng ký Task Scheduler "{VN.TEN_LICH}" chạy 10 phút/lần dưới tài khoản Windows '
                  'đang đăng nhập (`--cai-lich`); đã có thì ghi đè.', lambda: _chay('cai_lich_vn', 'kho_nhan_so_huu.py', ['--cai-lich']),
                  disabled=khoa_lenh)
    with c3:
        _xac_nhan('Gỡ lịch', 'qt_go_lich_vn_xac_nhan', f'Gỡ lịch "{VN.TEN_LICH}" (`--go-lich`): file mới của mọi người sẽ không về kho '
                  'cho tới khi cài lại.', lambda: _chay('go_lich_vn', 'kho_nhan_so_huu.py', ['--go-lich']), disabled=khoa_lenh or lich_vn is None)
    st.divider()
    dl = tt['dung_luong']
    st.markdown('**Dung lượng tài khoản kho** (đo trực tiếp)')
    kho_ui.thanh_dung_luong(st, 'Kho', dl)
    muc, cau = dung_luong.danh_gia_kho(dl)
    (st.success if muc == dung_luong.OK else st.warning if muc == dung_luong.WARN else st.error)(cau)
    cc = tt['cho_chuyen']
    st.markdown(f'**{len(cc)} file app tạo chưa thuộc kho** (của mọi người)')
    if cc:
        st.dataframe([{'Gmail': g['chu'], 'Số file': g['so'], 'Đã đề nghị chuyển': g['da_de_nghi'], 'Chưa đề nghị': g['chua_de_nghi']}
                      for g in QT.gom_cho_chuyen(cc)], hide_index=True, width='stretch')
        st.caption('Đã đề nghị → lượt việc nền tới nhận về kho. Chưa đề nghị (lần chạy bị ngắt): app của người đó tự đề nghị ở lần chạy '
                   'bước sau; file tải thẳng trên web Drive thì người tạo phải chuyển sở hữu tay.')
        with st.expander('Từng file'):
            st.dataframe([{'Tên': f['name'], 'Chủ': f['chu'], 'Tạo lúc': tien_trinh.gio_may(f['tao_luc']),
                           'Đã đề nghị': '✓' if f['quyen_id'] else ''} for f in cc], hide_index=True, width='stretch')
    else:
        st.caption('Mọi file app tạo đã thuộc tài khoản kho.')

# ---------------------------------------------------------------- khóa trên toàn kho
with tab_khoa:
    ks = tt['khoa']
    con, het = [k for k, c in ks if c], [k for k, c in ks if not c]
    st.markdown(f'**{len(con)} khóa đang giữ, {len(het)} khóa hết hạn chưa dọn** (`_he_thong/khoa/`). Khóa hết hạn chỉ chủ khóa bỏ được: '
                'máy của người đó tự dọn ở lần chạy bước sau, việc nền dọn khóa của kho; muốn người khác làm ngay thì chủ khóa bấm '
                '**Giải phóng khóa của máy này** ở thanh bên.')
    if ks:
        st.dataframe([{'Khóa': k.ten, 'Máy': k.may, 'Gmail': k.email, 'Hết hạn': tien_trinh.gio_may(k.het_han),
                       'Trạng thái': 'còn hạn' if c else 'hết hạn'} for k, c in ks], hide_index=True, width='stretch')
    else:
        st.caption('Không có file khóa nào trên kho.')

    def _don():
        try:
            so = kho_ui.don_khoa_het_han()
        except KhoLoi as e:
            _bao('error', f'Không dọn được: {e}')
        else:
            _bao('success', f'Đã bỏ {so} khóa hết hạn của tài khoản kho{"" if kq_email == nguoi_email else " và của Gmail đang đăng nhập"} vào thùng rác.')
        st.rerun()
    _xac_nhan('Dọn khóa hết hạn', 'qt_don_khoa_xac_nhan', 'Bỏ vào thùng rác các file khóa đã hết hạn mà tài khoản kho (và Gmail đang đăng '
              'nhập máy này) sở hữu — như bước dọn của việc nền nhưng không chờ 1 ngày. Khóa hết hạn của người khác giữ nguyên.',
              _don, disabled=not het)

# ---------------------------------------------------------------- lịch báo cáo ngày
with tab_bc:
    st.markdown('**Lịch cập nhật Báo cáo ngày** — `scripts/bao_cao_ngay.py --lich --vai kho`: 2 giờ/lần, mọi địa bàn đã có file báo cáo '
                'trên kho, chạy bằng tài khoản kho ở máy này (file thuộc kho ngay); log `data/_he_thong/bao_cao_ngay/<ngày>.log`. Cập nhật '
                'tay một địa bàn: trang Báo cáo ngày.')
    lich_bc = QT.doc_lich(BC.TEN_LICH)
    st.markdown(QT.mo_ta_lich(BC.TEN_LICH, lich_bc, 'mỗi 2 giờ'))
    c1, c2 = st.columns(2)
    with c1:
        _xac_nhan('Cài lịch', 'qt_cai_lich_bc_xac_nhan', f'Đăng ký Task Scheduler "{BC.TEN_LICH}" chạy 2 giờ/lần (`--cai-lich --vai kho`); '
                  'đã có thì ghi đè.', lambda: _chay('cai_lich_bc', 'bao_cao_ngay.py', ['--cai-lich', '--vai', 'kho']), disabled=khoa_lenh)
    with c2:
        _xac_nhan('Gỡ lịch', 'qt_go_lich_bc_xac_nhan', f'Gỡ lịch "{BC.TEN_LICH}" (`--go-lich`) — báo cáo ngày chỉ còn cập nhật tay.',
                  lambda: _chay('go_lich_bc', 'bao_cao_ngay.py', ['--go-lich']), disabled=khoa_lenh or lich_bc is None)

# ---------------------------------------------------------------- chế độ kho của máy này
with tab_cd:
    st.markdown(f'Máy này đang ở chế độ **{kho.che_do()}** — đặt bằng {NGUON_CHE_DO[kho.nguon_che_do()]}. App không tự đổi biến môi trường.')
    st.caption('Bật / tắt chế độ kho cho tài khoản Windows này (cửa sổ lệnh mới mới thấy; mở lại `chay_giao_dien.bat`):')
    st.code('setx KHO_BACKEND drive   # chế độ kho: dữ liệu trên Google Drive chung\nsetx KHO_BACKEND local   # về chế độ máy: data/ trên máy này',
            language='bash')
    st.caption('Hoặc ghi `"kho": "drive"` vào `data/cau_hinh.json` của máy — biến môi trường, nếu có, được ưu tiên. Máy quản trị còn cần '
               'token kho: `python -X utf8 scripts/kho_dang_nhap.py --kho`.')
