"""Bàn giao hồ sơ ở vùng chờ (cho_chuyen) vào dau_vao/ho_so_quet/<thôn>/<Mã>/ để Bước 4 OCR như hồ sơ quét thường.

Cách làm để Bước 4 đang chạy không bao giờ thấy hồ sơ dở: dựng trọn gói trong tiep_nhan/_chuyen/<id>/<Mã>/ (PDF "<Mã> - GCN.pdf",
"<Mã> - GT.pdf" bằng ingest.ghep_pdf; ảnh gốc ở lại vùng chờ, không chép _anh_da_ghep/ — người dùng 09/11/2026) rồi MỘT lệnh
rename sang thư mục thôn (cùng ổ). Không dùng ingest.luu_tai_len vì nó ghi từng ảnh vào cây thôn rồi ghép cả thôn. Trang người dùng
đã xoay trên trang Tiếp nhận (trang['xoay'], 13/11/2026) được xoay vào bản tạm trong _chuyen/<id>/ trước khi ghép — ảnh gốc không đổi.
PDF không ghi ngày / /ID nên cùng ảnh, cùng tên ra cùng byte (test giữ điều này).

Trùng (từ chối, không tự thêm " (2)" vì Bước 4 coi đó là hồ sơ khác): đã có thư mục cùng mã trong thôn, mã đã OCR ở phiên nào của địa
bàn (config.ho_so_da_ocr), hoặc hồ sơ khác trong vùng chờ cùng mã đang chờ / đã chuyển. Người quản trị sửa mã rồi chuyển lại."""

import shutil

import config
from may_chu import kho_tam as KT
from ocr import ingest


def kiem_trung(ma, thon, dd, kho=None, bo_qua_id=None, ddk=False):
    """'' khi mã dùng được trong thôn này; ngược lại câu lý do tiếng Việt. ddk=True (trang Nhập đơn, Lưu vào hồ sơ): hồ sơ đơn ĐKĐĐ
    chưa có GCN — thư mục đích là dau_vao/bieu_mau_da_ky/<thôn>/ (Bước 4 --loai ddk đọc), không phải ho_so_quet/."""
    ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
    khoa = config.khoa_ma_ho_so(ma)
    try:
        goc = (config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) if ddk
               else config.thu_muc_nguon_ocr(thon, dd['INPUT_HO_SO']))
    except ValueError as e:
        return str(e)
    if goc.is_dir():
        for p in goc.iterdir():
            if p.is_dir() and config.khoa_ma_ho_so(p.name) == khoa:
                cho = 'thư mục đơn đã ký (bieu_mau_da_ky)' if ddk else 'thư mục quét'
                return f'Đã có thư mục "{p.name}" trong {cho} của thôn {thon} — kiểm lại mã hoặc hồ sơ chụp trùng'
    da = config.ho_so_da_ocr(chi_ma=[ma], dot_dir=dd['DOT_DIR']) if dd.get('DOT_DIR') else {}
    if khoa in da:
        return f'Mã {ten} đã OCR ở phiên {", ".join(sorted({x["phien"] for x in da[khoa]}))} — hồ sơ chụp trùng hoặc đọc sai mã'
    if kho is not None:
        for ngay in kho.cac_ngay():
            for h in kho.liet_ke_ngay(ngay):
                if h['id'] != bo_qua_id and h.get('ma') and config.khoa_ma_ho_so(h['ma']) == khoa \
                        and h.get('trang_thai') in (KT.CHO_CHUYEN, KT.DA_CHUYEN):
                    luc = str(h.get('tao_luc', ''))[:16].replace('T', ' ')
                    return (f'Trùng mã với hồ sơ chụp lúc {luc} ({(h.get("thiet_bi") or {}).get("ten", "")}, '
                            f'{KT.TEN_TRANG_THAI.get(h.get("trang_thai"), "")})')
    return ''


def xoay_anh(du_lieu, xoay):
    """JPEG đã chuẩn hóa → JPEG xoay `xoay` độ theo chiều kim đồng hồ (0 → trả nguyên byte). Dùng lúc ghép PDF và lúc trang Tiếp nhận
    xem ảnh của trang người dùng đã xoay (kho_tam.sua_trang chỉ ghi số độ, không ghi lại ảnh)."""
    xoay = int(xoay or 0) % 360
    if not xoay:
        return du_lieu
    import io

    from PIL import Image
    with Image.open(io.BytesIO(du_lieu)) as im:
        ra = io.BytesIO()
        im.rotate(-xoay, expand=True).save(ra, 'JPEG', quality=92)
    return ra.getvalue()


def anh_ghep(nguon, trang, tam):
    """Đường dẫn ảnh đưa vào PDF cho một trang: ảnh gốc, hoặc bản xoay ghi vào thư mục tạm của lần chuyển khi trang có 'xoay'."""
    p = nguon / trang['tep']
    if not int(trang.get('xoay') or 0) % 360:
        return p
    q = tam / f'.xoay_{trang["id"]}.jpg'
    q.write_bytes(xoay_anh(p.read_bytes(), trang['xoay']))
    return q


def chuyen_vao_ho_so_quet(kho, ho_so_id, dd):
    """→ ho_so sau khi chuyển (trang_thai da_chuyen | trung | loi_chuyen; ho_so['chuyen'] = {'luc', 'dich', 'pdf', 'ly_do'})."""
    ho_so = kho.doc(ho_so_id)
    if ho_so['trang_thai'] != KT.CHO_CHUYEN:
        raise KT.SaiTrangThai(f'Hồ sơ đang ở trạng thái "{KT.TEN_TRANG_THAI[ho_so["trang_thai"]]}", chỉ chuyển hồ sơ Chờ chuyển')
    ma = ingest.ma_tu_thu_muc(ho_so.get('ma') or '')
    if not ma:
        return kho.dat_trang_thai(ho_so_id, KT.LOI_CHUYEN, 'loi', {'ly_do': 'chưa có mã hợp lệ'},
                                  chuyen={'ly_do': 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại'})
    ly_do = kiem_trung(ma, ho_so['thon'], dd, kho, bo_qua_id=ho_so_id)
    if ly_do:
        return kho.dat_trang_thai(ho_so_id, KT.TRUNG, 'trung', {'ly_do': ly_do}, chuyen={'ly_do': ly_do})
    nguon = kho.thu_muc(ho_so_id)
    ten = ingest.ten_thu_muc_ho_so(ma)
    tam_goc = kho.goc / KT.THU_MUC_CHUYEN / ho_so_id
    tam = tam_goc / ten
    shutil.rmtree(tam_goc, ignore_errors=True)
    tam.mkdir(parents=True)
    pdf = []
    try:
        for loai in KT.LOAI:
            anh = [anh_ghep(nguon, t, tam_goc) for t in sorted((t for t in ho_so['trang'] if t['loai'] == loai), key=lambda t: t['stt'])]
            if not anh:
                continue
            if config.MAY_CHU_LAM_RO_PDF:                  # làm rõ màu (lam_ro.py): bản tạm trong _chuyen/<id>/, ảnh vùng chờ không đổi
                from may_chu import lam_ro
                anh = lam_ro.lam_ro_vao(anh, tam_goc / f'_lam_ro_{loai}')
            ingest.ghep_pdf(anh, tam / f'{ma} - {loai}.pdf')
            pdf.append(f'{ma} - {loai}.pdf')
        dich = config.thu_muc_nguon_ocr(ho_so['thon'], dd['INPUT_HO_SO']) / ten
        dich.parent.mkdir(parents=True, exist_ok=True)
        if dich.exists():
            shutil.rmtree(tam_goc, ignore_errors=True)
            ly_do = f'Thư mục "{ten}" vừa xuất hiện trong thôn {ho_so["thon"]} — kiểm lại'
            return kho.dat_trang_thai(ho_so_id, KT.TRUNG, 'trung', {'ly_do': ly_do}, chuyen={'ly_do': ly_do})
        tam.rename(dich)                                   # cùng ổ: nguyên tử — Bước 4 chỉ thấy thư mục đã đủ file
    except (OSError, ValueError) as e:
        shutil.rmtree(tam_goc, ignore_errors=True)
        ly_do = getattr(e, 'strerror', None) or str(e)       # OSError: chỉ câu lỗi, không đường dẫn tuyệt đối ra giao diện / điện thoại (11/11/2026)
        return kho.dat_trang_thai(ho_so_id, KT.LOI_CHUYEN, 'loi', {'ly_do': ly_do}, chuyen={'ly_do': f'Không dựng được hồ sơ: {ly_do}'})
    shutil.rmtree(tam_goc, ignore_errors=True)
    rel = str(dich.relative_to(dd['DIA_BAN_DIR'])).replace('\\', '/') if dd.get('DIA_BAN_DIR') else str(dich)
    return kho.dat_trang_thai(ho_so_id, KT.DA_CHUYEN, 'chuyen', {'dich': rel, 'pdf': pdf},
                              chuyen={'luc': KT._gio(), 'dich': rel, 'pdf': pdf, 'ly_do': ''})
