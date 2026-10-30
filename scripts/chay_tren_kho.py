"""
Bộ chạy bước trên kho Drive (giai đoạn 2): giành khóa → kéo đầu vào về vùng tạm → chạy script bước KHÔNG ĐỔI với GTDD_DATA_ROOT
trỏ vào vùng tạm → đẩy kết quả lên → kiểm sha256 trên kho → đề nghị chuyển sở hữu → xóa vùng tạm → trả khóa.

  python -X utf8 scripts/chay_tren_kho.py --buoc 1 --dot phien01 -- 1_process_land_data.py ^
      --moi "kho:dau_vao/excel/TDP Cẩm Lý.xlsx" --dot phien01 --tdp "Cẩm Lý"
  python -X utf8 scripts/chay_tren_kho.py --danh-sach            # vùng tạm dở dang của máy này (máy treo, mất mạng, mất khóa)
  python -X utf8 scripts/chay_tren_kho.py --tiep-tuc             # đẩy tiếp mọi vùng tạm dở dang (hoặc --tiep-tuc <job>); lần chạy
                                                                 # còn sống ở tiến trình khác trên máy (dòng lệnh) thì bỏ qua

Đối số dạng kho:<đường dẫn trong địa bàn> (ví dụ kho:dau_vao/excel/x.xlsx, kho:dau_vao/ho_so_quet/<bộ>) được kéo về và thay bằng
đường dẫn trong vùng tạm; Google Sheet kéo về thành .xlsx. Kéo/đẩy/khóa của từng bước: kho/ke_hoach.py (Bước 0–5, đọc bản đồ,
chấm điểm OCR). Nhiều máy cùng một phiên OCR: Bước 4 --che-do tiep-nhan (một máy) → --tham-gia (mọi máy, script tự kéo / đẩy từng
hồ sơ — kho/dieu_phoi) → --che-do tong-hop (hoặc máy --tham-gia xong cuối tự làm).

  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot phien01 -- 4_ocr_processor.py --dot phien01 --tham-gia --engine llm

OCR theo đơn vị (giao diện luôn chạy kiểu này): không có --dot thì mã phiên suy từ --don-vi của script (config.phien_ocr_cua,
"Bích Động" → ocr_bich_dong); có --dot mà khác phiên script ghi (--dot của script hoặc phiên suy) thì từ chối (mã thoát 2) — bộ chạy
giữ khóa / đẩy một phiên còn script ghi phiên khác thì kết quả OCR không được đẩy lên; script sắp nguồn dau_vao/ho_so_quet/<đơn vị>/ ngay trên Drive, chỉ kéo PDF của hồ sơ chưa OCR.

  python -X utf8 scripts/chay_tren_kho.py --buoc 4 -- 4_ocr_processor.py --don-vi "Bích Động" --engine llm --workers 4

Đọc bản đồ (--buoc ban_do, cần MicroStation trên máy): kéo .dgn của bộ về vùng tạm, xuat_ban_do.py đọc, đẩy tờ lên ban_do/<bộ>/.

  python -X utf8 scripts/chay_tren_kho.py --buoc ban_do -- xuat_ban_do.py --bo sau_quy_hoach --dgn "kho:dau_vao/ban_do/sau_quy_hoach/DC81.dgn"

Chấm điểm một phiên OCR theo bộ chuẩn (--buoc danh_gia): kéo bộ chuẩn chuan/bo_chuan.json (dùng chung cả kho) và JSON hồ sơ của phiên
(không kéo ảnh trang), danh_gia_ocr.py chấm, đẩy dot/<mã phiên>/danh_gia/ lên. --chuan kho:<file trong địa bàn> chấm theo bộ chuẩn
riêng (thử nghiệm), không kéo bộ chuẩn chung. Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy trên kho.

  python -X utf8 scripts/chay_tren_kho.py --buoc danh_gia --dot phien01 -- danh_gia_ocr.py --dot phien01
  python -X utf8 scripts/chay_tren_kho.py --buoc danh_gia --dot phien01 -- danh_gia_ocr.py --dot phien01 --chuan kho:dot/phien01/bo_chuan_thu.json

  --dia-ban TINH/PHUONG   mặc định biến GTDD_DIA_BAN (giao diện đặt) rồi data/cau_hinh.json
  --vai kho               chạy bằng token tài khoản kho (máy quản trị) thay cho Gmail người làm
  --giu-vung-tam          không xóa vùng tạm sau khi xong (xem lại kết quả trên máy)

Sau mỗi bước có mã phiên (Bước 1–5), lúc còn giữ khóa, bộ chạy ghi dòng của phiên vào bảng TRANG_THAI của địa bàn (kho/trang_thai.py).
Script lỗi giữa chừng thì phần đã ghi vẫn được đẩy (phiên "dở dang" như khi chạy trên máy) và mã thoát là mã của script. Đẩy hoặc
kiểm lỗi (mất mạng, mất khóa, lệch sha256) hoặc kho đã dùng ≥ 95 % (bản ghi dung lượng của máy quản trị: không đẩy) thì vùng tạm
được giữ lại, in đường dẫn — chạy --tiep-tuc sau, không mất kết quả. Script bước nhận KHO_BACKEND = chế độ kho của máy (kể cả khi đặt
bằng data/cau_hinh.json — cau_hinh.json của vùng tạm không có).
Đầu ra cũ thuộc người khác mà lần chạy mới không sinh lại thì gửi yêu cầu cho máy quản trị bỏ vào thùng rác (kho/yeu_cau.py).
"""

import argparse
import dataclasses
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import (VAI_ENV, VIEC_ENV, che_do, chuyen_doi, dinh_danh as dd, dong_bo, dung_luong, ke_hoach, khoa, mo_kho,  # noqa: E402
                 so_huu, vung_tam, yeu_cau)
from kho.loi import KhoLoi  # noqa: E402
from kho.su_kien import NhatKySuKien  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
SCRIPT_BUOC = {'0_kiem_tra.py': 0, '1_process_land_data.py': 1, '2_gcn_tracker.py': 2, '3_generate_forms.py': 3,
               '4_ocr_processor.py': 4, '5_export_ocr_report.py': 5, 'xuat_ban_do.py': ke_hoach.BAN_DO,
               'danh_gia_ocr.py': ke_hoach.DANH_GIA}
OK, WARN, ERR = '✓', '⚠', '✗'
TIEN_TO = 'kho:'
TEN_HANH_DONG = {'tao': 'tạo', 'tao_lai': 'tạo lại', 'cap_nhat': 'cập nhật', 'trung_noi_dung': 'trùng nội dung, giữ bản trên kho',
                 'xung_dot': 'XUNG ĐỘT (kho đã đổi, đẩy bản riêng)', 'thung_rac': 'bỏ vào thùng rác',
                 'can_kho_bo': 'gửi máy quản trị bỏ', 'giu_vi_kho_da_doi': 'giữ (kho đã đổi)', 'da_mat': 'đã không còn trên kho'}


def doi_duong_dan_kho(tham_so, dia_ban, vt):
    """Thay đối số kho:<đường dẫn trong địa bàn> (hoặc --x=kho:…) bằng đường dẫn trong vùng tạm → (tham số mới, [đường dẫn logic cần kéo])."""
    moi, keo = [], []

    def doi(gia_tri):
        p = dd.chuan_duong_dan(f'{dia_ban}/{gia_tri[len(TIEN_TO):]}')
        keo.append(p)
        return str(vt.cuc_bo(p))
    for a in tham_so:
        if a.startswith(TIEN_TO):
            moi.append(doi(a))
        elif a.startswith('--') and f'={TIEN_TO}' in a:
            ten, gia_tri = a.split('=', 1)
            moi.append(f'{ten}={doi(gia_tri)}')
        else:
            moi.append(a)
    return moi, keo


def chay_script(script, tham_so, vt, dia_ban):
    """Chạy script bước như trên máy, nhưng gốc data/ là vùng tạm. Đầu ra in thẳng ra màn hình (log giao diện bắt được).
    PID của script ghi vào trạng thái vùng tạm (pid_script): trang Bản đồ bấm Hủy tắt riêng script, bộ chạy vẫn đẩy phần đã đọc."""
    env = {**os.environ, config.DATA_ROOT_ENV: str(vt.goc), 'GTDD_DIA_BAN': dia_ban, 'PYTHONIOENCODING': 'utf-8',
           VIEC_ENV: vt.job, VAI_ENV: vt.trang_thai().get('vai') or 'nguoi',     # script ghi bảng Sheets thẳng trên kho (kho.tren_kho)
           config.KHO_BACKEND_ENV: che_do()}      # chế độ đặt bằng data/cau_hinh.json của máy: cau_hinh.json của vùng tạm không có
    p = subprocess.Popen([sys.executable, '-X', 'utf8', str(SCRIPTS / script), *tham_so], env=env, cwd=str(config.PROJECT_ROOT))
    vt.ghi_trang_thai(pid_script=p.pid)
    return p.wait()


def ten_viec(buoc):
    """'Bước 1' … 'Bước 5', 'Đọc bản đồ' hoặc 'Chấm điểm OCR' — cho dòng in ra."""
    return {ke_hoach.BAN_DO: 'Đọc bản đồ', ke_hoach.DANH_GIA: 'Chấm điểm OCR'}.get(buoc, f'Bước {buoc}')


def _dem(da_day):
    dem = {}
    for kq in da_day.values():
        dem[kq.get('hanh_dong')] = dem.get(kq.get('hanh_dong'), 0) + 1
    return dem


def _kiem_dung_luong(kho, vt, kh):
    """Chặn đẩy khi kho (bản ghi _he_thong/dung_luong.json của máy quản trị, còn mới) cộng phần sắp đẩy ≥ 95 % (dung_luong.NGUONG_CHAN).
    Chưa có bản ghi, bản ghi cũ (việc nền dừng — Bước 0 / thanh bên đã báo) hay không có gì để đẩy thì không chặn."""
    doi = dong_bo.thay_doi(vt, list(kh.day))
    if not doi:
        return
    them = sum(vt.cuc_bo(p).stat().st_size for p, loai in doi if loai != 'mat')
    try:
        dl = dung_luong.doc_ban_ghi_kho(kho)
    except KhoLoi:
        return
    if dl is None or dung_luong.ban_ghi_cu(dl):
        return
    muc, cau = dung_luong.danh_gia_kho(dl, them)
    if muc == dung_luong.ERR:
        raise KhoLoi(f'{cau} — KHÔNG đẩy (kho từ {dung_luong.NGUONG_CHAN:.0%}); vùng tạm giữ lại: quản trị dọn xong thì bấm '
                     '⬆ Đẩy tiếp lên kho')


def _day_va_kiem(kho, vt, kh, giu, nk, sr=None):
    """Đẩy kết quả (đang giữ khóa), gửi yêu cầu bỏ đầu ra cũ của người khác, kiểm trên kho. sr: kết nối Sheets để chuẩn hóa bảng
    loại B vừa đẩy thành Google Sheet (None: không chuẩn hóa). Kho đã dùng ≥ 95 % (bản ghi dung lượng của máy quản trị còn mới) →
    KhoLoi, không đẩy: vùng tạm giữ lại để Đẩy tiếp sau khi quản trị dọn / nâng gói."""
    mat = [g for g in giu if g.mat or not khoa.con_giu(kho, g.khoa)]
    if mat:
        ly_do = '; '.join(f'gia hạn {g.ten} lỗi: {g.loi}' for g in mat if g.loi)
        raise KhoLoi(f'Mất khóa {", ".join(g.ten for g in mat)} trong lúc chạy ('
                     + (ly_do or f'máy ngủ / mất mạng quá {khoa.TTL // 60} phút') + ') — KHÔNG đẩy để khỏi đè việc của máy khác')
    _kiem_dung_luong(kho, vt, kh)
    da_day = dong_bo.day(kho, vt, list(kh.day), sheet=kh.day_sheet, xem=kh.day_xem,
                         chuan_hoa=(lambda fid: chuyen_doi.chuan_hoa(sr, fid)) if sr is not None else None,
                         thuoc_tinh=kh.day_thuoc_tinh,
                         tao_thang=kh.doc_quyen if giu else ())     # đang giữ khóa của bước (vừa kiểm còn giữ ở trên)
    dem = _dem(da_day)
    print(f'[kho] {OK if "xung_dot" not in dem else WARN} Đẩy lên: '
          + (', '.join(f'{n} {TEN_HANH_DONG.get(k, k)}' for k, n in dem.items()) or 'không có thay đổi'), flush=True)
    for p, kq in da_day.items():
        if kq.get('hanh_dong') == 'xung_dot':
            print(f'[kho]    {WARN} {p}: {TEN_HANH_DONG["xung_dot"]} → {kq["dich"]}')
        if kq.get('kieu') == dd.SHEET and kq.get('dich') == p:
            print(f'[kho]    {OK} {dd.ten(p)} → Google Sheet' + (' (đã chuẩn hóa)' if kq.get('chuan_hoa') else ''))
        if kq.get('xlsx_cu'):
            print(f'[kho]    {WARN} {p}: bản xlsx đẩy trước đây dời vào {kq["xlsx_cu"]}')
        if kq.get('xem'):
            print(f'[kho]    {OK} Bản xem Google Sheet: {kq["xem"]["dich"]}')
        if kq.get('canh_bao'):
            print(f'[kho]    {WARN} {p}: {kq["canh_bao"]}')
    can_bo = [{'id': vt.trang_thai()['goc'][p]['id'], 'duong_dan': p} for p, kq in da_day.items()
              if kq.get('hanh_dong') == 'can_kho_bo' and not kq.get('da_gui_yeu_cau')]
    if can_bo:
        t = yeu_cau.gui(kho, 'thung_rac', can_bo, f'{ten_viec(vt.trang_thai().get("buoc"))} phiên {vt.trang_thai().get("ma_phien")}: '
                                                   'đầu ra cũ thuộc người khác, lần chạy mới không sinh lại')
        for m in can_bo:
            da_day[m['duong_dan']]['da_gui_yeu_cau'] = True
        vt.ghi_trang_thai(da_day=da_day)
        print(f'[kho]    {WARN} {len(can_bo)} file đầu ra cũ của người khác: đã gửi máy quản trị bỏ ({t.duong_dan})', flush=True)
    dong_bo.kiem(kho, vt)
    print(f'[kho] {OK} Kiểm trên kho: khớp', flush=True)
    nk.ghi('day_xong', **dem)


def _ghi_trang_thai(kho, sr, dia_ban, buoc, ma_phien, ma, tham_so):
    """Cập nhật bảng TRANG_THAI của địa bàn (kho/trang_thai.py) sau bước có mã phiên, lúc còn giữ khóa của bước. Không có kết nối
    Sheets (sr) thì bỏ qua; lỗi chỉ cảnh báo — không làm hỏng bước đã đẩy và kiểm xong."""
    if sr is None or buoc not in (1, 2, 3, 4, 5):
        return
    from kho import trang_thai
    from kho.bang import Bang
    ma_phien = ma_phien or trang_thai.phien_tu_tham_so(tham_so)
    if not ma_phien:
        return
    try:
        kq = trang_thai.sau_buoc(kho, Bang(sr, kho.ai, kho.kho_email), dia_ban, ma_phien, buoc, ma, tham_so)
        van_de = [f'{x["khoa"]} — {x["ly_do"]}' for x in kq.xung_dot] + list(kq.canh_bao)
        print(f'[kho] {WARN if van_de else OK} Bảng TRANG_THAI: phiên {ma_phien}, Bước {buoc}'
              + (': ' + '; '.join(van_de[:3]) if van_de else ''), flush=True)
    except KhoLoi as e:
        print(f'[kho] {WARN} Chưa cập nhật được bảng TRANG_THAI: {e}', flush=True)


def _ket_thuc(kho, vt, nk, ma, giu_vung_tam):
    """Ghi nhật ký sự kiện, đề nghị chuyển sở hữu, xóa (hoặc giữ) vùng tạm."""
    nk.ghi('xong', ma_thoat=ma)
    try:
        nk.day()                                      # trước khi đề nghị chuyển sở hữu: file nhật ký cũng là file job tạo
    except KhoLoi as e:
        print(f'[kho] {WARN} Không ghi được nhật ký sự kiện chung: {e}')
    print('[kho] Đang đề nghị chuyển sở hữu file mới về tài khoản kho (vừa đọc nhiều tờ thì mất vài phút)…', flush=True)
    kq = dong_bo.de_nghi_so_huu(kho, vt)
    kq_cu = so_huu.de_nghi_cua_toi(kho)              # gom cả phần lần chạy trước bị ngắt trước khi kịp đề nghị
    so = len(set(kq.xong) | set(kq_cu.xong))
    if so:
        print(f'[kho] {OK} Đề nghị chuyển {so} file/thư mục mới về tài khoản kho', flush=True)
    for fid, ly_do in kq.loi + kq_cu.loi:
        print(f'[kho] {WARN} Chưa đề nghị chuyển được {fid}: {ly_do}')
    if giu_vung_tam:
        print(f'[kho] Giữ vùng tạm: {vt.goc}')
    else:
        vt.xoa()
        print(f'[kho] {OK} Đã xóa vùng tạm trên máy', flush=True)
    return ma


def _xu_ly_loi(vt, e):
    print(f'[kho] {ERR} {e}', flush=True)
    if vt is None or not vt.goc.exists():
        return 1
    if vt.trang_thai().get('pha') in ('moi', 'keo', 'keo_xong'):      # chưa chạy gì: không có kết quả để giữ, bỏ đầu vào đã kéo
        vt.ghi_trang_thai(pha='xong', loi=str(e))
        vt.xoa()
        return 1
    if vt.trang_thai().get('pha') != 'loi':
        vt.ghi_trang_thai(pha='loi', loi=str(e))
    print(f'[kho] Vùng tạm giữ lại (chưa xóa): {vt.goc} — chạy lại: python -X utf8 scripts/chay_tren_kho.py --tiep-tuc {vt.job}',
          flush=True)
    return 1


def _mo(kho, vai, sr=None):
    """→ (kho, sr). Bộ chạy tự mở kho (không ai đưa vào) thì mở luôn kết nối Sheets cùng phiên để chuẩn hóa bảng loại B."""
    if kho is None:
        kho = mo_kho(vai)
        if sr is None:
            from kho.sheets_rest import SheetsRest
            sr = SheetsRest(kho.dr.phien)
    try:
        khoa.don_khoa_cua_minh(kho)                   # khóa hết hạn của chính máy này (lần trước bị Dừng / máy treo)
    except KhoLoi:
        pass
    return kho, sr


def chay_buoc(a, script, tham_so, kho=None, chay=chay_script, sr=None):
    dia_ban = a.dia_ban or os.environ.get('GTDD_DIA_BAN') or config.chon_dia_ban()
    if not dia_ban:
        print(f'{ERR} Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong>')
        return 2
    print(f'[kho] Chạy {script} trên kho Drive — địa bàn {dia_ban}, phiên {a.dot or "-"}', flush=True)
    vt = None
    try:
        kho, sr = _mo(kho, a.vai, sr)
        kh = ke_hoach.lap(a.buoc, dia_ban, a.dot, tham_so)
        vt = vung_tam.tao(a.buoc, a.dot)
        vt.ghi_trang_thai(dia_ban=dia_ban, vai=a.vai, script=script, tham_so=list(tham_so),
                          pid_bo_chay=os.getpid())           # xuat_ban_do_ngam.py --dung tìm vùng tạm của lần chạy ngầm theo PID này
        tham_so_goc = list(tham_so)
        kho.ai = dataclasses.replace(kho.ai, viec=vt.job)
        nk = NhatKySuKien(kho, vt.job)
        nk.ghi('bat_dau', buoc=a.buoc, dia_ban=dia_ban, ma_phien=a.dot, script=script)
        tham_so, keo_them = doi_duong_dan_kho(tham_so, dia_ban, vt)
        print(f'[kho] Người làm: {kho.ai.email} trên máy {kho.ai.may}; vùng tạm {vt.goc}', flush=True)
        with ExitStack() as st:
            giu = [st.enter_context(khoa.GiuKhoa(kho, ten)) for ten in kh.khoa]
            if giu:
                print(f'[kho] {OK} Giữ khóa: {", ".join(kh.khoa)}', flush=True)
            dong_bo.keo(kho, vt, list(kh.keo) + keo_them)
            dong_bo.keo(kho, vt, list(kh.keo_neu_co), bat_buoc=False)
            for p, mau, *de_quy in kh.keo_mau:
                dong_bo.keo(kho, vt, [p], bat_buoc=False, mau=mau, de_quy=de_quy[0] if de_quy else True)
            dong_bo.ghi_goc(kho, vt, list(kh.goc_day))
            so_keo = len([d for d in vt.doc_nhat_ky() if d['hanh_dong'] == 'keo'])
            print(f'[kho] {OK} Kéo về {so_keo} file', flush=True)
            nk.ghi('keo_xong', so_file=so_keo)
            vt.ghi_trang_thai(pha='chay')
            ma = chay(script, tham_so, vt, dia_ban)
            vt.ghi_trang_thai(pha='chay_xong', ma_thoat=ma)
            print(f'[kho] Script xong, mã thoát {ma}{"" if ma == 0 else " — vẫn đẩy phần đã ghi"}', flush=True)
            _day_va_kiem(kho, vt, kh, giu, nk, sr)
            _ghi_trang_thai(kho, sr, dia_ban, a.buoc, a.dot, ma, tham_so_goc)
        return _ket_thuc(kho, vt, nk, ma, a.giu_vung_tam)
    except KhoLoi as e:
        return _xu_ly_loi(vt, e)


def tiep_tuc(vt, kho=None, giu_vung_tam=False, sr=None):
    """Đẩy tiếp một vùng tạm dở dang theo trạng thái đã ghi: chưa chạy gì → xóa; đã chạy (kể cả bị ngắt giữa chừng) → giữ lại
    khóa, đẩy, kiểm, đề nghị chuyển sở hữu, xóa. Lần chạy đã chết (bên gọi kiểm vt.dang_song()) nên khóa còn hạn mang job này (bấm
    Dừng: khóa không kịp trả) là khóa của chính mình — bỏ trước khi giữ lại."""
    st = vt.trang_thai()
    pha = st.get('pha')
    print(f'[kho] Tiếp tục vùng tạm {vt.job} — {ten_viec(st.get("buoc"))}, địa bàn {st.get("dia_ban") or "-"}, '
          f'phiên {st.get("ma_phien") or "-"}, đang ở pha {pha}', flush=True)
    try:
        if pha in ('moi', 'keo', 'keo_xong') or not st.get('dia_ban'):
            vt.ghi_trang_thai(pha='xong')
            vt.xoa()
            print(f'[kho] {OK} Chưa chạy gì — đã xóa vùng tạm', flush=True)
            return 0
        kho, sr = _mo(kho, st.get('vai') or 'nguoi', sr)
        kho.ai = dataclasses.replace(kho.ai, viec=vt.job)
        nk = NhatKySuKien(kho, vt.job)
        nk.ghi('tiep_tuc', pha=pha)
        ma = st.get('ma_thoat', 1)                    # bị ngắt khi script đang chạy: coi là lỗi, vẫn đẩy phần đã ghi
        if pha != 'kiem_xong':
            kh = ke_hoach.lap(st['buoc'], st['dia_ban'], st.get('ma_phien'), st.get('tham_so') or ())
            for ten in kh.khoa:
                khoa.giai_phong_cua_may(kho, ten, cua_viec=vt.job)
            with ExitStack() as s:
                giu = [s.enter_context(khoa.GiuKhoa(kho, ten)) for ten in kh.khoa]
                _day_va_kiem(kho, vt, kh, giu, nk, sr)
                _ghi_trang_thai(kho, sr, st['dia_ban'], st['buoc'], st.get('ma_phien'), ma, st.get('tham_so') or ())
        return _ket_thuc(kho, vt, nk, ma, giu_vung_tam)
    except KhoLoi as e:
        return _xu_ly_loi(vt, e)


def main(argv=None, kho=None, chay=chay_script, sr=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if '--' not in argv:
        p = argparse.ArgumentParser(description='Vùng tạm dở dang của bộ chạy kho')
        g = p.add_mutually_exclusive_group(required=True)
        g.add_argument('--danh-sach', action='store_true', help='liệt kê vùng tạm dở dang của máy này')
        g.add_argument('--tiep-tuc', nargs='?', const='*', metavar='JOB', help='đẩy tiếp vùng tạm dở dang (mặc định: tất cả)')
        p.add_argument('--giu-vung-tam', action='store_true')
        try:
            a = p.parse_args(argv)
        except SystemExit:
            print(f'{ERR} Chạy một bước: chay_tren_kho.py --buoc N [--dot MÃ] -- <script bước> <tham số>; '
                  'hoặc --danh-sach / --tiep-tuc [JOB]')
            return 2
        ds = vung_tam.con_sot()
        if a.danh_sach:
            print(f'{OK} {len(ds)} vùng tạm dở dang trên máy này')
            for v in ds:
                s = v.trang_thai()
                print(f'   {v.job}: {ten_viec(s.get("buoc"))}, {s.get("dia_ban") or "-"}, phiên {s.get("ma_phien") or "-"}, pha {s.get("pha")}'
                      + (f' — {s["loi"]}' if s.get('loi') else ''))
            return 0
        chon = ds if a.tiep_tuc == '*' else [v for v in ds if v.job == a.tiep_tuc]
        song = [v for v in chon if v.dang_song()]
        for v in song:                                # chạy ở dòng lệnh / tiến trình khác trên máy này: không đụng vùng tạm, khóa
            s = v.trang_thai()
            print(f'{WARN} {v.job} đang chạy ở tiến trình khác trên máy này (PID {s.get("pid_script") or s.get("pid_bo_chay")}, '
                  f'pha {s.get("pha")}) — không đẩy tiếp; chờ nó xong')
        chon = [v for v in chon if v not in song]
        if not chon:
            if song:
                return 0 if a.tiep_tuc == '*' else 1
            print(f'{OK} Không có vùng tạm dở dang' + ('' if a.tiep_tuc == '*' else f' tên {a.tiep_tuc}'))
            return 0 if a.tiep_tuc == '*' else 1
        return max(tiep_tuc(v, kho, a.giu_vung_tam, sr) for v in chon)
    i = argv.index('--')
    p = argparse.ArgumentParser(description='Chạy một bước trên kho Drive (kéo → chạy → đẩy → kiểm → dọn)')
    p.add_argument('--buoc', type=lambda s: int(s) if s.isdigit() else s, required=True, choices=ke_hoach.HO_TRO,
                   help=f'số bước (0–5), {ke_hoach.BAN_DO} (Đọc bản đồ: xuat_ban_do.py) hoặc {ke_hoach.DANH_GIA} '
                        '(chấm điểm OCR: danh_gia_ocr.py)')
    p.add_argument('--dot', '--phien', dest='dot', default=None, help='mã phiên (Bước 1, 3, 4, 5 và chấm điểm bắt buộc)')
    p.add_argument('--dia-ban', default=None, metavar='TINH/PHUONG')
    p.add_argument('--vai', choices=('nguoi', 'kho'), default='nguoi', help='token dùng: Gmail người làm (mặc định) hoặc tài khoản kho')
    p.add_argument('--giu-vung-tam', action='store_true', help='không xóa vùng tạm sau khi xong')
    a = p.parse_args(argv[:i])
    lenh = argv[i + 1:]
    if not lenh or lenh[0] not in SCRIPT_BUOC or SCRIPT_BUOC[lenh[0]] != a.buoc:
        print(f'{ERR} Sau "--" phải là script của {ten_viec(a.buoc)}: '
              f'{next((s for s, b in SCRIPT_BUOC.items() if b == a.buoc), "?")}, nhận {lenh[:1]}')
        return 2
    don_vi = ke_hoach.gia_tri(lenh[1:], '--don-vi') if a.buoc == 4 else None
    if don_vi is not None:                            # OCR theo đơn vị: mã phiên suy từ tên đơn vị như script (config.phien_ocr_cua)
        try:
            suy = config.phien_ocr_cua(don_vi)
        except ValueError as e:
            print(f'{ERR} --don-vi: {e}')
            return 2
        dat = next((v for t in ('--dot', '--phien', '--batch-id', '--run-id') if (v := ke_hoach.gia_tri(lenh[1:], t))), None)
        dot_script = config.nfc(dat) if dat else suy
        if a.dot and config.nfc(a.dot) != dot_script:   # bộ chạy giữ khóa / kéo / đẩy phiên này, script ghi phiên kia → kết quả OCR mất
            print(f'{ERR} --dot {a.dot} của bộ chạy khác phiên script ghi ({dot_script} — '
                  + ('--dot của script' if dat else f'suy từ --don-vi "{don_vi}"')
                  + '): bỏ --dot ở bộ chạy (tự suy) hoặc truyền cùng mã cho cả hai (rà soát RV-10)')
            return 2
        a.dot = dot_script
    return chay_buoc(a, lenh[0], lenh[1:], kho, chay, sr)


if __name__ == '__main__':
    sys.exit(main())
