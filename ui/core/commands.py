"""
Dựng tham số dòng lệnh cho từng bước từ lựa chọn trên giao diện — đúng tham số của script (docs/cac-buoc.md).

build_argv(stage, params) -> (script, args, warnings). Không chạy gì; không chứa khóa API.
Địa bàn không đi qua tham số: runner truyền biến môi trường GTDD_DIA_BAN (xem runner.start / JobService của ui/api).
Hai luồng (LUONG): 'excel' = Bước 0 → 1 (trang Chạy bước Excel; Bước 1 phân loại xong tự chạy Bước 2 — sổ theo dõi — qua
--roi-buoc-2, Bước 3 đơn Word hàng loạt gỡ hẳn 16/11/2026), 'ocr' = Bước 4 → 5 (trang Chạy bước OCR — từ 02/11/2026
không còn Bước 0: Bước 4 tự kiểm hồ sơ, model OCR; dòng lệnh 0_kiem_tra.py --luong ocr vẫn dùng tay được).
Số bước giữ theo tên script; Bước 0 tách theo p['luong'] → tham số --luong của 0_kiem_tra.py.
Mã phiên (--dot) dùng chung các bước của một luồng; giao diện vẫn giữ khóa p['run_id'] cho luồng Excel và p['batch_id']
cho luồng OCR để chọn phiên đã có. Luồng OCR theo ĐƠN VỊ (người dùng chốt 29/10/2026, theo thôn 02/11/2026): p['don_vi'] (thôn / TDP ở
ô "Thôn / TDP" của thanh bên) → --don-vi của Bước 4; phiên là ocr_<đơn vị> (config.phien_ocr_cua), người dùng không gõ mã phiên hay
tên bộ. Bước 5 nhận nhiều phiên (p['batch_ids'] — báo cáo gom cả xã) → nhiều --dot.
"""

from pathlib import Path

from core import paths, tien_trinh

STAGES = {
    0: ('0_kiem_tra.py', 'Bước 0 — Kiểm tra trước khi chạy'),
    1: ('1_process_land_data.py', 'Bước 1 — Gộp, lọc, phân loại'),
    2: ('2_gcn_tracker.py', 'Bước 2 — Sổ theo dõi'),
    4: ('4_ocr_processor.py', 'Bước 4 — OCR hồ sơ quét'),
    5: ('5_export_ocr_report.py', 'Bước 5 — Báo cáo Excel'),
}

# Hai luồng công việc: mỗi luồng một trang Chạy bước với thanh bước riêng (luồng Excel mở đầu bằng Bước 0 kiểm tra).
LUONG = {
    'excel': {'ten': 'Luồng Excel đất đai', 'trang': 'Chạy bước Excel', 'url': 'luong_excel', 'buoc': (0, 1)},
    'ocr': {'ten': 'Luồng hồ sơ quét (OCR)', 'trang': 'Chạy bước OCR', 'url': 'luong_ocr', 'buoc': (4, 5)},
}
LUONG_CUA_BUOC = {1: 'excel', 2: 'excel', 4: 'ocr', 5: 'ocr'}      # Bước 0: theo --luong (dòng lệnh kiểm được cả hai)


def nhan_buoc(stage, luong=None):
    """Nhãn một bước để đưa vào runner / lịch sử: Bước 0 ghi kèm luồng (mỗi luồng kiểm khác nhau), bước khác lấy STAGES."""
    if stage == 0 and luong in LUONG:
        return f'Bước 0 — Kiểm tra · {LUONG[luong]["ten"]}'
    return STAGES[stage][1]


def buoc_cua(luong):
    """Các bước trên thanh bước của luồng trong bản đang chạy: bản không chạy OCR (config.KHONG_OCR) không có Bước 4."""
    return tuple(b for b in LUONG[luong]['buoc'] if not (b == 4 and paths.config.KHONG_OCR))


def buoc_ke(stage, luong):
    """Bước kế tiếp trong thanh bước của luồng; None khi là bước cuối hoặc bước không thuộc luồng."""
    buoc = buoc_cua(luong)
    if stage not in buoc:
        return None
    i = buoc.index(stage)
    return buoc[i + 1] if i + 1 < len(buoc) else None


def viec_thuoc(status):
    """(luồng, bước) của việc trong runner.status() (đang chạy hoặc gần nhất), đọc từ argv nên đúng cả khi việc được bấm ở tab khác.
    Bước 0: luồng = giá trị sau --luong (None nếu kiểm cả hai). Không phải một bước (ví dụ Bản đồ) hoặc chưa có việc → None."""
    argv = tien_trinh.mo_goi_kho([str(a) for a in ((status or {}).get('argv') or [])])
    if not argv:
        return None
    stage = tien_trinh.SCRIPT_BUOC.get(Path(argv[0]).stem)
    if stage is None:
        return None
    if stage == 0:
        luong = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--luong'), None)
        return (luong if luong in LUONG else None, 0)
    return (LUONG_CUA_BUOC[stage], stage)


def don_vi_cua_viec(status):
    """Đơn vị OCR (--don-vi) của việc Bước 0 / Bước 4 ĐANG CHẠY trong runner.status() (cả khi chạy qua bộ chạy kho); việc khác, không
    chạy hay không có --don-vi → None. Trang Chạy bước khóa khung tải hồ sơ của đơn vị đó: script đã liệt kê nguồn, file tải vào giữa
    chừng không được tính (và có thể đụng bước sắp xếp)."""
    if not (status or {}).get('running') or (viec_thuoc(status) or (None, None))[1] not in (0, 4):
        return None
    argv = tien_trinh.mo_goi_kho([str(a) for a in status.get('argv') or []])
    return next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--don-vi'), None)


def viec_tren_phien(status, phien):
    """True khi runner.status() đang chạy một việc ghi vào phiên `phien`: mã phiên có trong argv (--dot của Bước 4/5, cả khi bọc qua bộ
    chạy kho), hoặc Bước 4 OCR theo đơn vị (--don-vi <thôn>, không có --dot) mà phiên suy ra (ocr_<thôn>, ddk_<thôn> khi --loai ddk)
    đúng là `phien`. Trang Rà soát dùng để chặn Lưu / Xóa dòng và hoãn ghi sổ nền trong lúc việc đó chạy."""
    if not (status or {}).get('running') or not phien:
        return False
    cfg = paths.config
    phien = cfg.nfc(phien)
    goc = [str(a) for a in status.get('argv') or []]
    if phien in (cfg.nfc(a) for a in goc):
        return True
    argv = tien_trinh.mo_goi_kho(goc)
    if not argv or tien_trinh.SCRIPT_BUOC.get(Path(argv[0]).stem) != 4:
        return False
    don_vi = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--don-vi'), None)
    if not don_vi:
        return False
    ddk = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--loai'), None) == 'ddk'
    try:
        return phien == cfg.nfc(cfg.phien_ddk_cua(don_vi) if ddk else cfg.phien_ocr_cua(don_vi))
    except ValueError:
        return False


# 22/11/2026 (người dùng: "trên giao diện có cái phiên này với tạo phiên chắc không cần"): trang Chạy bước Excel không còn ô phiên / ô Tổ
# dân phố của phiên — máy tự chọn phiên Bước 1 của địa bàn. Phía sau vẫn là dot/<phiên>/phan_loai/, script vẫn nhận --dot / --tdp.
MA_BUOC_1 = 'buoc_1'                        # mã phiên của lần Bước 1 đầu tiên ở một địa bàn
CAU_GHI_DE_B1 = 'Danh sách phân loại đã có kết quả Bước 1'


def danh_sach_buoc_1(cac_phien, ten_xa):
    """Phiên Bước 1 mà trang Chạy bước Excel làm việc — chung cho máy cục bộ (routers/luong_excel) và máy chủ trung tâm (may_tho).
    cac_phien: [(mã phiên, TDP)] đã có kết quả Bước 1, mới nhất trước → [{'phien', 'tdp', 'co'}], mỗi tổ dân phố một mục với phiên mới
    nhất của tổ và TDP đã gắn (phiên chưa gắn TDP: tên xã / phường); chưa có kết quả nào → một mục phiên mới MA_BUOC_1 (co False), TDP =
    tên xã / phường. Từ hai mục trở lên (phường nhập theo từng tổ): trang hỏi ô Tổ dân phố, không tự chọn."""
    out, da = {}, set()
    for ma, tdp in cac_phien:
        if ma not in da:                                  # một phiên một mục, theo TDP gặp trước
            out.setdefault(paths.config.chuan_tdp(tdp or ten_xa), {'phien': ma, 'tdp': tdp or ten_xa, 'co': True})
        da.add(ma)
    return list(out.values()) or [{'phien': MA_BUOC_1, 'tdp': ten_xa, 'co': False}]


def tdp_theo_file(ds, tep):
    """TDP của mục trong danh_sach_buoc_1 trùng tên suy từ tên File TDP mới ("TDP Bích Động_1.xlsx" → Bích Động); không có → ''."""
    cfg = paths.config
    goi_y = cfg.chuan_tdp(cfg.tdp_tu_ten_file(tep)) if tep else ''
    return next((d['tdp'] for d in ds if goi_y and cfg.chuan_tdp(d['tdp']) == goi_y), '')


def canh_bao_lech_tdp(tep, tdp, ten_xa):
    """Câu cảnh báo khi sắp ghi đè danh sách của một tổ dân phố (không phải danh sách cả xã) bằng file mang tên khác; không lệch → ''."""
    chuan, goi_y = paths.config.chuan_tdp, paths.config.tdp_tu_ten_file(tep)
    if not goi_y or not tdp or chuan(tdp) in (chuan(ten_xa), chuan(goi_y)):
        return ''
    return f'Tên File TDP mới ("{goi_y}") khác tổ dân phố của danh sách phân loại đang có ("{tdp}") — kiểm lại đúng file trước khi chạy'


KET_NOI_OCR_GIAY = 30                       # kết quả kiểm model OCR nhớ ngần này giây: vẽ trang không gọi mạng mỗi lượt
_ket_noi_ocr = {}


def ket_noi_ocr():
    """(máy này gọi được model OCR?, lý do) — ocr.llm_ocr.kiem_ket_noi, nhớ KET_NOI_OCR_GIAY giây. OCR chỉ chạy ở máy có 9router
    (28/10/2026): máy khác khóa nút Chạy của chế độ OCR mới thay vì để Bước 4 dừng giữa chừng."""
    import time
    from ocr import llm_ocr
    khoa = tuple((p.get('base_url'), llm_ocr.api_key(p)) for p in llm_ocr.available_providers())   # đổi khóa / địa chỉ → kiểm lại
    v = _ket_noi_ocr.get(khoa)
    if v is None or time.monotonic() - v[0] >= KET_NOI_OCR_GIAY:
        v = _ket_noi_ocr[khoa] = (time.monotonic(), llm_ocr.kiem_ket_noi())
    return v[1]


def cau_don_vi(tt, ep=False, da_lam=(), ocr_lai=()):
    """Câu về hồ sơ của đơn vị OCR từ tinh_trang_don_vi (chú thích dưới các ô Bước 4): "Đơn vị có N hồ sơ, M đã OCR —
    lần này OCR K hồ sơ chưa OCR"; có hồ sơ chưa OCR xong (tt['chua_xong'], còn trang lỗi — RV-4) thì "M đã OCR (C chưa OCR xong) — lần
    này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại"; ep (Ép chạy lại) → OCR lại tất cả N, kết quả cũ của phiên vào _cu_<giờ>/.
    da_lam: mã hồ sơ lần này bỏ vì đã có trong danh sách đã làm (Biểu 1) — trừ khỏi K / C / N và nói số bỏ (14/11/2026: trước câu vẫn
    "lần này OCR 44 hồ sơ" khi cả 44 đều đã làm, ô Chờ OCR = 0). Không còn hồ sơ nào cần OCR → nói rõ ▶ Chạy chỉ bù phần còn thiếu.
    ocr_lai: mã hồ sơ chọn OCR lại (Tùy chọn → OCR lại hồ sơ chọn, 14/11/2026) → thêm "+ L hồ sơ chọn OCR lại" (bỏ qua khi ep)."""
    bo = set(da_lam)
    n, m, lai = len(tt['ho_so']), len(tt['da_ocr']), len(ocr_lai)
    k = len([ma for ma in tt['chua_ocr'] if ma not in bo])
    c = len([ma for ma in tt.get('chua_xong') or {} if ma not in bo])
    duoi = f' (bỏ {len(bo)} hồ sơ đã làm — Biểu 1)' if bo else ''
    chon = f' + {lai} hồ sơ chọn OCR lại' if lai else ''
    if ep:
        return (f'Đơn vị có {n} hồ sơ — Ép chạy lại: OCR lại {"tất cả " if not bo else ""}{n - len(bo)} hồ sơ (cả {m} đã OCR){duoi}; kết '
                f'quả cũ của phiên {tt["phien"]} dời vào dot/{tt["phien"]}/_cu_<giờ>/ (không xóa)')
    if not k and not c and not lai:
        return (f'Đơn vị có {n} hồ sơ, {m} đã OCR — không có hồ sơ nào cần OCR{duoi}; ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, '
                'không OCR, không tốn hạn mức')
    if c:
        return f'Đơn vị có {n} hồ sơ, {m} đã OCR ({c} chưa OCR xong) — lần này OCR {k} hồ sơ chưa OCR + {c} hồ sơ OCR lại{chon}{duoi}'
    return f'Đơn vị có {n} hồ sơ, {m} đã OCR — lần này OCR {k} hồ sơ chưa OCR{chon}{duoi}'


def ho_so_ocr_lai_duoc(tt, ma_dot):
    """Hồ sơ của nguồn chọn OCR lại được (Bước 4 --ocr-lai, 14/11/2026): đã có kết quả ở CHÍNH phiên ma_dot, không thuộc "chưa OCR xong"
    (những hồ sơ đó OCR mới đã tự OCR lại)."""
    cx = tt.get('chua_xong') or {}
    return [m for m, ps in (tt.get('da_ocr') or {}).items() if ma_dot in ps and m not in cx]


def tom_tat_don_vi(tt, ma_dot, ep=False, dl=None, ocr_lai=()):
    """Ô số + câu của Bước 4 OCR mới một đơn vị (tt = config.tinh_trang_don_vi có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/ho-so-don-vi) và máy chủ trung tâm (trung_tam/may_tho.tinh_trang_ocr): ô Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm
    (Biểu 1) / Có PDF mới / Chờ OCR. dl: danh sách đã làm (da_lam.DaLam) khi không tích Kể cả hồ sơ đã làm, None = không lọc; ocr_lai:
    mã hồ sơ đang chọn OCR lại (khớp theo config.khoa_ma_ho_so, chỉ hồ sơ OCR lại được; bỏ qua khi ep). → {'ma_ocr_lai', 'ma_pdf_moi',
    'o_so', 'cau' (chưa có phần ước thời gian, không chấm cuối), 'lam' [mã hồ sơ lần này OCR]}."""
    import config
    import da_lam
    lai_duoc = ho_so_ocr_lai_duoc(tt, ma_dot)
    out = {'ma_ocr_lai': sorted(lai_duoc, key=str.casefold), 'ma_pdf_moi': sorted(tt.get('thay') or {}, key=str.casefold)}
    chua_xong = len(tt.get('chua_xong') or {})
    lam = list(tt['ho_so']) if ep else tt['chua_ocr'] + list(tt.get('chua_xong') or {})
    da_lam4 = da_lam.chia_theo_ma(dl, lam) if dl is not None else {}
    lam = [ma for ma in lam if ma not in da_lam4]
    muon = {config.khoa_ma_ho_so(s.strip()) for s in ocr_lai if s.strip()}
    chon = [] if ep else [m for m in lai_duoc if config.khoa_ma_ho_so(m) in muon]
    lam += chon
    o_so = [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])}]
    if chua_xong:
        o_so.append({'nhan': 'Chưa OCR xong', 'gia_tri': chua_xong, 'goi_y': 'Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ'})
    if da_lam4:
        o_so.append({'nhan': 'Đã làm (Biểu 1)', 'gia_tri': len(da_lam4),
                     'goi_y': f'Hồ sơ có mã trong {dl.ten} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)'})
    if tt.get('thay'):
        o_so.append({'nhan': 'Có PDF mới', 'gia_tri': len(tt['thay']),
                     'goi_y': 'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; '
                              'muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn'})
    o_so.append({'nhan': 'Chờ OCR', 'gia_tri': len(lam)})
    return {**out, 'o_so': o_so, 'cau': cau_don_vi(tt, ep, da_lam4, chon), 'lam': lam}


def tom_tat_ddk(tt, ep=False):
    """Ô số + câu của Bước 4 OCR đơn ĐKĐĐ một thôn (tt = config.tinh_trang_ddk có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/don-dkdd) và máy chủ trung tâm. → {'o_so', 'cau'}."""
    n_lam = len(tt['ho_so']) if ep else len(tt['chua_ocr'])
    return {'o_so': [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])},
                     {'nhan': 'Chờ OCR', 'gia_tri': n_lam}],
            'cau': (f'Thôn có {len(tt["ho_so"])} hồ sơ đơn, {len(tt["da_ocr"])} đã OCR — lần này OCR {n_lam} hồ sơ'
                    + (' (ép chạy lại)' if ep else '') + '.')}


def _opt(args, flag, value):
    if value not in (None, ''):
        args += [flag, str(value)]


def _che_do_kho():
    import kho
    return kho.che_do()


def _chuan_p(p):
    """Tham số gõ tay trên trang về NFC (mã phiên, tên sheet; TDP gộp cả khoảng trắng) trước khi dựng lệnh — script nhận cùng dạng
    với tên đã có trên đĩa / trên kho. Đường dẫn file giữ nguyên (tên trên đĩa không được đổi dạng)."""
    cfg = paths.config
    p = {**p, **{k: cfg.nfc(p[k]) for k in ('run_id', 'dot', 'batch_id', 'da_xu_ly_sheet') if isinstance(p.get(k), str)}}
    for k in ('tdp', 'don_vi'):
        if isinstance(p.get(k), str):
            p[k] = ' '.join(cfg.nfc(p[k]).split())
    return p


def build_argv(stage, p):
    """Lệnh chạy một bước: như _build_argv; ở chế độ kho Drive (KHO_BACKEND=drive) bọc qua scripts/chay_tren_kho.py — đường dẫn
    trong thư mục địa bàn thành đối số kho:<đường dẫn trong địa bàn> (bộ chạy kéo về vùng tạm, chạy, đẩy kết quả lên rồi xóa).
    p['lenh_vua_xong'] (trang Chạy bước): argv của Bước 1 vừa xong trong runner — lệnh dựng ra trùng hẳn thì bỏ cảnh báo 'sẽ bị ghi
    đè' (chạy lại y hệt lệnh vừa tạo kết quả đó, rà soát T6-202); khác bất kỳ tham số nào thì vẫn cảnh báo (RV-1 của C4)."""
    p = _chuan_p(p)
    script, args, warn = _build_argv(stage, p)
    if _che_do_kho() == 'drive':
        goc = Path(paths.config.DIA_BAN_DIR).resolve()

        def doi(a):
            if not Path(str(a)).is_absolute():
                return str(a)
            try:
                return 'kho:' + Path(a).resolve().relative_to(goc).as_posix()
            except ValueError:
                raise ValueError(f'{a} nằm ngoài thư mục địa bàn — trên kho Drive chỉ dùng được file trong địa bàn') from None
        cac = list(dict.fromkeys([paths.config.nfc(b) for b in p.get('batch_ids') or []]))   # Bước 5 chọn thôn ("(cả xã)"): một phiên
        dot = p.get('run_id') or p.get('dot') or p.get('batch_id') or (cac[0] if len(cac) == 1 else None)
        boc =['--buoc', str(stage)] + (['--dot', str(dot)] if dot else []) + ['--', script, *[doi(a) for a in args]]
        script, args = 'chay_tren_kho.py', boc
        warn = warn + ['Chế độ kho Drive: kéo đầu vào về vùng tạm, chạy, đẩy kết quả lên kho rồi xóa bản trên máy']
    if stage == 1 and p.get('lenh_vua_xong') == [script, *args]:
        warn = [w for w in warn if not w.startswith(CAU_GHI_DE_B1)]
    return script, args, warn


LOC_CHU = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}   # Bước 1, hai chế độ tách: --loc-chu → nhãn (như script Bước 1)


def _build_argv(stage, p):
    """p: dict tham số từ trang. Trả (script, args, warnings).
    Bước 0: p['luong'] ('excel' | 'ocr') → --luong và chỉ các đầu vào của luồng đó (luồng OCR: p['don_vi'] → --don-vi, script tự
    suy phiên ocr_<…> và thư mục nguồn); thiếu đầu vào chính thì vẫn dựng lệnh (nút Chạy luôn bấm được, script tự báo ✗), chỉ kèm
    cảnh báo. Không có p['luong'] → kiểm cả hai như dòng lệnh cũ.
    Bước 1: p['tach_theo_thon'] → --tach-theo-thon --dot <phiên> (tách PHAN_LOAI_DAT đã có thành mỗi thôn một file; chỉ chế độ máy);
    p['tach_theo_thon_cu'] → --tach-theo-thon-cu --dot <phiên> (mỗi thôn cũ một file); hai chế độ tách nhận p['loc_chu'] ('co_chu' |
    'can_quy_chu', khác thì mọi thửa) → --loc-chu <giá trị>.
    Bước 4: p['chi_tao_ra_soat'] / p['phan_tich_lai'] → --dot <phiên> + cờ đó (từ JSON đã có, không OCR); còn lại OCR mới theo đơn vị
    → --don-vi <tên> (script chỉ OCR hồ sơ chưa OCR), p['ghi_de'] (Ép chạy lại) → --ghi-de."""
    cfg = paths.config
    p = _chuan_p(p)
    args, warn = [], []
    script = STAGES[stage][0]
    if stage == 0:
        luong = p.get('luong')
        if luong:
            if luong not in LUONG:
                raise ValueError(f'Luồng không hợp lệ: {luong}')
            args += ['--luong', luong]
        if luong != 'ocr':
            for k in ('moi', 'cu', 'da_xu_ly'):
                _opt(args, '--' + k.replace('_', '-'), p.get(k))
        if luong != 'excel':
            _opt(args, '--don-vi', p.get('don_vi'))
            _opt(args, '--incoming', p.get('incoming'))
        _opt(args, '--dot', p.get('dot') or p.get('run_id') or p.get('batch_id'))
        if luong != 'excel' and p.get('sap_xep') and (p.get('incoming') or p.get('don_vi')):
            args.append('--sap-xep')
        if luong != 'ocr' and p.get('da_xu_ly') and p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        if luong == 'excel' and not p.get('moi'):
            warn.append('Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)')
        if luong == 'ocr' and not p.get('incoming') and not p.get('don_vi'):
            warn.append('Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang; Bước 0 sẽ báo ✗ (luồng hồ sơ quét cần '
                        'hồ sơ để kiểm)')
    elif stage == 1:
        theo_cu = bool(p.get('tach_theo_thon_cu'))
        if theo_cu or p.get('tach_theo_thon'):    # chế độ Tách theo thôn (12/11/2026) / thôn cũ (13/11/2026): chỉ đọc kết quả Bước 1 đã có
            ten = 'thôn cũ' if theo_cu else 'thôn'
            if not p.get('run_id'):
                raise ValueError(f'Tách theo {ten} cần mã phiên đã có kết quả Bước 1')
            if _che_do_kho() == 'drive':
                raise ValueError(f'Tách theo {ten} chưa chạy được trên kho Drive — chạy trên máy')
            pl = cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI']
            if not (pl / cfg.PHAN_LOAI_FILE).exists():
                raise ValueError('Địa bàn chưa có kết quả Bước 1 — chạy chế độ Phân loại trước')
            to_thon = cfg.doc_to_thon()
            if not to_thon:
                raise ValueError(f'Chưa thôn nào khai tờ bản đồ — {cfg.cau_khai_dia_ban("to")}')
            if theo_cu and not cfg.doc_thon_cu():
                raise ValueError(f'Chưa thôn nào khai thôn cũ — {cfg.cau_khai_dia_ban("thon_cu")}')
            args += ['--tach-theo-thon-cu' if theo_cu else '--tach-theo-thon', '--dot', p['run_id']]
            loc = LOC_CHU.get(p.get('loc_chu'))                # nhãn = hậu tố tên file của script (1_process_land_data.LOC_CHU)
            if loc:
                args += ['--loc-chu', p['loc_chu']]
            thieu = [t for t in cfg.doc_thon() if t not in to_thon]
            if thieu:
                warn.append(f'Thôn chưa khai tờ bản đồ (không có file): {", ".join(thieu)}')
            mau = f'* phân loại đất - {loc}.xlsx' if loc else '* phân loại đất.xlsx'
            if any((pl / (cfg.PHAN_LOAI_THEO_THON_CU if theo_cu else cfg.PHAN_LOAI_THEO_THON)).glob(mau)):
                warn.append(f'Đã có file tách theo {ten}' + (f' (chỉ thửa {loc})' if loc else '')
                            + f' — chạy lại ghi đè file của từng {ten}')
            return script, args, warn
        if not p.get('moi'):
            raise ValueError('Bước 1 cần file TDP mới')
        if not p.get('run_id'):
            raise ValueError('Bước 1 cần mã phiên')
        _opt(args, '--moi', p['moi'])
        _opt(args, '--cu', p.get('cu'))
        _opt(args, '--da-xu-ly', p.get('da_xu_ly'))
        if p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        _opt(args, '--dot', p['run_id'])
        if not p.get('tdp'):
            raise ValueError('Bước 1 cần tên tổ dân phố')
        _opt(args, '--tdp', p['tdp'])
        # 16/11/2026 (người dùng: "bước 1 có kết quả thì cứ chạy luôn bước 2"): phân loại xong tự thêm thửa mới vào sổ theo dõi
        args.append('--roi-buoc-2')
        warn.append('Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên, bản cũ tự sao lưu')
        if _che_do_kho() == 'drive':                      # kết quả Bước 1 nằm trên kho (data/ trên máy trống): hỏi thẳng kho
            from core import kho_ui
            da_co, noi = kho_ui.co_ket_qua_buoc1(p['run_id']), ' trên kho'
        else:
            da_co, noi = (cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).exists(), ''
        if da_co:
            warn.append(f'{CAU_GHI_DE_B1}{noi} — sẽ bị ghi đè')
            if lech := canh_bao_lech_tdp(p['moi'], p['tdp'], cfg.ten_co_dau(cfg.DIA_BAN)[1]):
                warn.append(lech)
        if not p.get('cu'):                          # câu cho trang: tên ô trên trang, không phải tham số dòng lệnh (T6-107)
            warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
        if not p.get('da_xu_ly'):
            warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    elif stage == 2:
        if not p.get('run_id'):
            raise ValueError('Bước 2 cần chọn phiên Bước 1')
        _opt(args, '--input', cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE)
        if paths.tracker_path().exists():
            warn.append('Sổ theo dõi đã có: dữ liệu nhập tay được giữ, chỉ thêm thửa mới; bản cũ tự sao lưu')
    elif stage == 4:
        if p.get('phan_tich_lai') or p.get('chi_tao_ra_soat'):     # từ JSON đã có của một phiên, không OCR
            if not p.get('batch_id'):
                raise ValueError('Bước 4 cần chọn phiên đã OCR')
            _opt(args, '--dot', p['batch_id'])
            args.append('--phan-tich-lai' if p.get('phan_tich_lai') else '--chi-tao-ra-soat')
            return script, args, warn
        don_vi = p.get('don_vi')                  # OCR mới theo đơn vị: phiên ocr_<đơn vị> và nguồn dau_vao/ho_so_quet/<đơn vị>/ do script suy
        if not don_vi:
            raise ValueError('Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô Địa bàn làm việc đầu trang')
        if cfg.loi_don_vi(don_vi):
            raise ValueError(cfg.loi_don_vi(don_vi))
        _opt(args, '--don-vi', don_vi)
        ddk = p.get('loai') == 'ddk'              # đơn ĐKĐĐ chưa có GCN (05/11/2026): phiên ddk_<đơn vị>, nguồn bieu_mau_da_ky/<đơn vị>/
        if ddk:
            if _che_do_kho() == 'drive':
                raise ValueError('OCR đơn đăng ký chưa chạy được trên kho Drive — chạy trên máy (KHO_BACKEND=local)')
            if not cfg.doc_ma_xa():
                raise ValueError(f'OCR đơn đăng ký cần mã xã của địa bàn — {cfg.cau_khai_dia_ban("ma_xa")}')
            args += ['--loai', 'ddk']
        engine = p.get('engine') or 'llm'
        if engine == 'tesseract' and not getattr(cfg, 'TESSERACT_ENABLED', False):
            raise ValueError('Tesseract đang tắt (config.TESSERACT_ENABLED = False): chỉ dùng engine llm')
        _opt(args, '--engine', engine)
        _opt(args, '--workers', p.get('workers'))
        if p.get('sap_xep') is False:
            args.append('--khong-sap-xep')
        if p.get('ke_ca_da_lam'):                 # ô "Kể cả hồ sơ đã làm (Biểu 1)" trong Tùy chọn (07/11/2026)
            args.append('--ke-ca-da-lam')
        if p.get('ghi_de'):
            phien = cfg.phien_ddk_cua(don_vi) if ddk else cfg.phien_ocr_cua(don_vi)
            args.append('--ghi-de')
            warn.append(f'Ép chạy lại: kết quả OCR cũ của phiên "{phien}" (nếu có) được dời vào dot/{phien}/_cu_<thời gian>/ (không xóa)'
                        + (' ngay trên Drive' if _che_do_kho() == 'drive' else '') + f' rồi OCR lại tất cả hồ sơ của đơn vị {don_vi} '
                        '(tốn hạn mức); phiên cũ theo ngày để nguyên')
        elif p.get('ocr_lai') and not ddk:         # OCR lại hồ sơ chọn (14/11/2026) — Ép chạy lại đã OCR lại tất cả
            args += ['--ocr-lai', *p['ocr_lai']]
            warn.append(f'OCR lại {len(p["ocr_lai"])} hồ sơ chọn (tốn hạn mức): kết quả cũ của chúng dời vào _cu_<thời gian>/, dòng cũ chưa rà '
                        'soát đặt Loại bỏ, dòng đã rà soát giữ nguyên — xem lại cả dòng cũ lẫn dòng mới ở trang Rà soát OCR')
    elif stage == 5:
        cac = list(dict.fromkeys(p.get('batch_ids') or ([p['batch_id']] if p.get('batch_id') else [])))
        if not cac:
            raise ValueError('Bước 5 cần chọn phiên Bước 4' + (' — chọn ít nhất một thôn' if 'batch_ids' in p else ''))
        if len(cac) > 1:                          # báo cáo gom nhiều thôn: một --dot nhiều mã, bảng rà soát mới nhất của từng phiên
            if _che_do_kho() == 'drive':
                raise ValueError('Báo cáo gom nhiều thôn chưa chạy được trên kho Drive — chọn một thôn, hoặc chạy trên máy')
            args += ['--dot', *cac]
        else:
            _opt(args, '--dot', cac[0])
        if p.get('ra_soat') and len(cac) == 1:
            rs = Path(p['ra_soat'])
            if not paths.config.la_bang_chinh(rs.name):
                _opt(args, '--ra-soat', rs)
        if p.get('tach_chua_dat'):
            args.append('--tach-chua-dat')
            warn.append('Dòng chưa đạt chuẩn (chưa kiểm hoặc thiếu C/D/I/J) sẽ nằm ở sheet "Chưa đạt chuẩn", không có trong BIEU 01')
        if p.get('xuat_ho_so'):                   # 'theo-ho-so' | 'chung' (05/11/2026): chép file GCN/GT cạnh báo cáo
            if _che_do_kho() == 'drive':
                raise ValueError('Xuất kèm thư mục hồ sơ chưa chạy được trên kho Drive — chọn "Không xuất", hoặc chạy trên máy')
            _opt(args, '--xuat-ho-so', p['xuat_ho_so'])
        if p.get('thong_bao'):                    # Thông báo kết quả đăng ký đất đai của hồ sơ đơn ĐKĐĐ (16/11/2026)
            if _che_do_kho() == 'drive':
                raise ValueError('Thông báo kết quả đăng ký chưa chạy được trên kho Drive — bỏ chọn ô Thông báo kết quả, hoặc chạy trên máy')
            args.append('--thong-bao')
            if p.get('tb_so_dau'):
                _opt(args, '--tb-so-dau', p['tb_so_dau'])
            if p.get('tb_ngay'):
                _opt(args, '--tb-ngay', p['tb_ngay'])
        if p.get('pham_vi') == 'tat-ca':          # sổ bàn giao (14/11/2026): mặc định không xuất lại hồ sơ đã bàn giao
            args.append('--ke-ca-da-ban-giao')
            warn.append('Xuất cả hồ sơ đã bàn giao — báo cáo này có lại các hồ sơ đã mang đi bàn giao trước đây')
        elif p.get('pham_vi') == 'sua-sau-ban-giao':      # kho Drive: bộ chạy kéo sổ về vùng tạm (14/11/2026)
            args.append('--chi-sua-sau-ban-giao')
    else:
        raise ValueError(f'Bước không hợp lệ: {stage}')
    return script, args, warn


def ket_qua_duong_dan(stage, p):
    """Nơi kết quả của một lần chạy sẽ nằm — ĐƯỜNG DẪN THẬT trên máy (máy chủ giữ để mở thư mục / đổi sang đường dẫn kho; ra giao diện thì
    qua paths.rel — gốc dữ liệu ngoài thư mục dự án không dựng lại được từ đường dẫn hiển thị, 12/11/2026); '' nếu bước không tạo file."""
    cfg = paths.config
    if stage == 1 and p.get('run_id'):
        return str(cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / (cfg.PHAN_LOAI_THEO_THON_CU if p.get('tach_theo_thon_cu') else
                                                                cfg.PHAN_LOAI_THEO_THON if p.get('tach_theo_thon') else cfg.PHAN_LOAI_FILE))
    if stage == 2:
        return str(paths.tracker_path())
    if stage == 4 and p.get('batch_id'):
        return str(cfg.thu_muc_dot(p['batch_id'])['RA_SOAT'])
    if stage == 5 and len(p.get('batch_ids') or []) > 1:
        return str(cfg.BAO_CAO_OCR_DIR)
    if stage == 5 and (p.get('batch_id') or p.get('batch_ids')):
        return str(cfg.thu_muc_dot(p.get('batch_id') or p['batch_ids'][0])['BAO_CAO'])
    return ''
