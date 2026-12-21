"""Đối chiếu khô (dry-run) lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN của file TDP Việt Yên (#1079, 20/12/2026).

Chỉ ĐỌC file .xlsx tại máy: không ghi DB, không ghi sheet, không gọi Drive, không tự sửa ô nào —
báo cáo để người quản trị tự quyết sửa bên nào. Sinh ra sau khi Mỏ Thổ đổi Chi tiết cột Trạng thái /
Ghi chú / In lại từ lookup sang giá trị cố định đồng bộ từ sheet phụ (20/12/2026, giảm lag cuộn):
sửa một bên không còn tự sang bên kia, báo cáo ngày 20/12/2026 thấy 60 ô lệch (Trạng thái 26,
In lại 11, Ghi chú 5, Thông tin chủ tĩnh 18). Lệnh này bắt đúng dạng lệch đó theo khóa tờ_thửa,
phân loại theo cột và sheet nguồn (loại đất), trước khi in đơn / làm báo cáo.

Khuôn như các TDP đã import: tiêu đề dòng 2, dữ liệu từ dòng 3, cột dò theo tiêu đề chứ không ghim
chữ cái (Mỏ Thổ Trạng thái/Ghi chú/In lại là C/O/P, TDP khác In lại là Q). Bốn cột đối chiếu:
Trạng thái, Ghi chú, In lại, Thông tin chủ. Ô công thức (kể cả ArrayFormula tra sheet Quy chủ ở
cột chủ Mỏ Thổ) so bằng giá trị đã lưu trong file; công thức chưa có giá trị lưu (file chưa từng
được Excel/Google Sheets tính) thì liệt vào cảnh báo "chưa đối chiếu được", không đoán là lệch
hay khớp. So sánh sau chuẩn hoá NFC + cắt khoảng trắng đầu/cuối, phân biệt hoa/thường ('Đã in'
≠ 'đã in' — danh mục viết thường). Dòng ngăn mục / dòng trống (không tờ, không thửa) bỏ qua;
dòng hỏng khóa (thiếu một nửa khóa, tờ/thửa không phải số nguyên), mã trùng trong một sheet hay
giữa các sheet nguồn, thửa thiếu/thừa giữa Chi tiết và sheet nguồn đều báo thành lỗi cấu trúc và
loại khỏi phần so giá trị, không crash, không sửa. Chủ ở Chi tiết là giá trị tĩnh trong khi các
dòng khác dùng công thức (dạng 18 ô J tĩnh ở Mỏ Thổ) mà hiện khớp giá trị thì cảnh báo riêng:
khớp hôm nay nhưng quy chủ sau sẽ không tự cập nhật.
"""

import hashlib
from collections import Counter
from pathlib import Path

import openpyxl
from openpyxl.worksheet.formula import ArrayFormula

from trung_tam.dong_bo_tdp import chuan
from trung_tam.kiem_tra_sheet_tdp import _column_index, _parcel_code   # dò cột theo tiêu đề dòng 2 + mã tờ_thửa, chung khuôn TDP

SHEET_CHI_TIET = 'Chi tiết'
SHEET_NGUON = ('Đất ở', 'Đất NN', 'Đất khác')          # Đất khác tùy chọn như kiem_tra_sheet_tdp
SHEET_NGUON_BAT_BUOC = ('Đất ở', 'Đất NN')
COT_DOI_CHIEU = (('trang_thai', 'Trạng thái'), ('ghi_chu', 'Ghi chú'),
                 ('in_lai', 'In lại'), ('chu', 'Thông tin chủ'))
TEN_COT_BAT_BUOC = {'to_2': 'Số tờ bản đồ (2 cấp)', 'thua_2': 'Số thứ tự thửa đất (2 cấp)',
                    **dict(COT_DOI_CHIEU)}
GIOI_HAN_LIET_KE = 100          # mã liệt kê tối đa mỗi mục lỗi/cảnh báo; phần còn chỉ đếm (như kiem_tra_sheet_tdp)


def _o(ws_cong_thuc, ws_gia_tri, dong, cot):
    """Một ô → (giá trị thô, 'cong_thuc'|'tinh', có giá trị để so không).

    Ô công thức lấy giá trị đã lưu ở bản data_only; chưa có giá trị lưu → (None, 'cong_thuc', False).
    """
    o = ws_cong_thuc.cell(row=dong, column=cot + 1)
    if o.data_type == 'f' or isinstance(o.value, ArrayFormula) \
            or (isinstance(o.value, str) and o.value.startswith('=')):
        v = ws_gia_tri.cell(row=dong, column=cot + 1).value
        return v, 'cong_thuc', v is not None
    return o.value, 'tinh', True


def _doc_sheet(ws_cong_thuc, ws_gia_tri, ten, loi):
    """Đọc một sheet → ({mã: {'dong', 'o': {khóa cột: (giá trị, dạng, có giá trị)}}}, {mã loại vì trùng},
    số dòng bỏ qua). Lỗi thiếu cột / trùng mã / dòng hỏng khóa ghi vào `loi`, dòng đó không vào kết quả.
    """
    cot = _column_index(ws_cong_thuc)
    thieu_cot = [TEN_COT_BAT_BUOC[k] for k in TEN_COT_BAT_BUOC if k not in cot]
    if thieu_cot:
        loi.append({'loai': 'thieu_cot', 'sheet': ten, 'cot': thieu_cot})
        return {}, set(), 0
    dong, dong_theo_ma, bo_qua = {}, {}, 0
    for r in range(3, ws_cong_thuc.max_row + 1):
        to, _, _ = _o(ws_cong_thuc, ws_gia_tri, r, cot['to_2'])
        thua, _, _ = _o(ws_cong_thuc, ws_gia_tri, r, cot['thua_2'])
        if not chuan(to) and not chuan(thua):
            bo_qua += 1                       # dòng ngăn mục "TDP CŨ: …" / dòng trống
            continue
        ma = _parcel_code(to, thua)
        if not ma:
            loi.append({'loai': 'dong_hong', 'sheet': ten, 'dong': r,
                        'to': chuan(to), 'thua': chuan(thua)})
            continue
        dong_theo_ma.setdefault(ma, []).append(r)
        if ma in dong:
            continue
        o = {k: _o(ws_cong_thuc, ws_gia_tri, r, cot[k]) for k, _ in COT_DOI_CHIEU}
        if 'ma_loai_dat' in cot:
            o['ma_loai_dat'] = _o(ws_cong_thuc, ws_gia_tri, r, cot['ma_loai_dat'])
        dong[ma] = {'dong': r, 'o': o}
    trung = {ma for ma, ds in dong_theo_ma.items() if len(ds) > 1}
    for ma in sorted(trung, key=_khoa_ma):
        loi.append({'loai': 'ma_trung', 'sheet': ten, 'ma': ma, 'dong': dong_theo_ma[ma]})
        del dong[ma]
    return dong, trung, bo_qua


def _khoa_ma(ma):
    to, _, thua = ma.partition('_')
    return int(to), int(thua)


def _liet_ke(ds):
    return sorted(ds, key=_khoa_ma)[:GIOI_HAN_LIET_KE]


def doi_chieu(duong_dan):
    """Đối chiếu khô một file sheet TDP → báo cáo dict (JSON được) {ok, lech, loi_cau_truc, canh_bao, thong_ke}.

    `ok` = không ô lệch và không lỗi cấu trúc. Mỗi mục `lech`: {ma, cot, sheet_nguon, ma_loai_dat,
    gia_tri_chi_tiet, gia_tri_nguon, dang_chi_tiet, dang_nguon ('tinh'|'cong_thuc'), dong_chi_tiet,
    dong_nguon}. Báo cáo chứa giá trị thật của ô (tên chủ, ghi chú) để sửa tay — file tại máy,
    không dán công khai; CLI có cờ che giá trị khi cần chia sẻ.
    """
    p = Path(duong_dan)
    loi, canh_bao, lech = [], [], []
    wb_ct = openpyxl.load_workbook(p, data_only=False)
    wb_gt = openpyxl.load_workbook(p, data_only=True)
    try:
        thong_ke = {'tep': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                    'sheet': list(wb_ct.sheetnames)}
        thieu_sheet = [s for s in (SHEET_CHI_TIET, *SHEET_NGUON_BAT_BUOC) if s not in wb_ct.sheetnames]
        if thieu_sheet:
            loi.append({'loai': 'thieu_sheet', 'sheet': thieu_sheet})

        chi_tiet, loai_chi_tiet, bo_qua = {}, set(), {}
        if SHEET_CHI_TIET in wb_ct.sheetnames:
            chi_tiet, loai_chi_tiet, bo_qua[SHEET_CHI_TIET] = _doc_sheet(
                wb_ct[SHEET_CHI_TIET], wb_gt[SHEET_CHI_TIET], SHEET_CHI_TIET, loi)
        nguon, loai_nguon = {}, set()
        for ten in SHEET_NGUON:
            if ten not in wb_ct.sheetnames:
                continue
            dong, trung, bo_qua[ten] = _doc_sheet(wb_ct[ten], wb_gt[ten], ten, loi)
            loai_nguon |= trung
            for ma, d in dong.items():
                if ma in nguon:
                    loi.append({'loai': 'ma_trung_giua_sheet_nguon', 'ma': ma,
                                'sheet': [nguon[ma][0], ten]})
                    loai_nguon.add(ma)
                    del nguon[ma]
                elif ma not in loai_nguon:
                    nguon[ma] = (ten, d)

        # Thiếu/thừa chỉ tính thửa đọc được sạch; mã đã loại vì trùng đã có lỗi riêng, không báo chồng.
        thieu = set(nguon) - set(chi_tiet) - loai_chi_tiet
        thua = set(chi_tiet) - set(nguon) - loai_nguon
        if thieu:
            loi.append({'loai': 'thieu_o_chi_tiet', 'so': len(thieu), 'ma': _liet_ke(thieu)})
        if thua:
            loi.append({'loai': 'thua_o_chi_tiet', 'so': len(thua), 'ma': _liet_ke(thua)})

        chung = sorted(set(chi_tiet) & set(nguon), key=_khoa_ma)
        khong_doc_duoc, chu_tinh = [], []
        co_chu_cong_thuc = any(chi_tiet[ma]['o']['chu'][1] == 'cong_thuc' for ma in chung)
        for ma in chung:
            ten_nguon, goc = nguon[ma]
            for k, ten_cot in COT_DOI_CHIEU:
                gt_ct, dang_ct, co_ct = chi_tiet[ma]['o'][k]
                gt_ng, dang_ng, co_ng = goc['o'][k]
                if not co_ct or not co_ng:
                    khong_doc_duoc.append({'ma': ma, 'cot': ten_cot, 'sheet_nguon': ten_nguon,
                                           'phia': 'chi_tiet' if not co_ct else 'nguon'})
                    continue
                if chuan(gt_ct) != chuan(gt_ng):
                    lech.append({'ma': ma, 'cot': ten_cot, 'sheet_nguon': ten_nguon,
                                 'ma_loai_dat': chuan(goc['o']['ma_loai_dat'][0])
                                 if 'ma_loai_dat' in goc['o'] else '',
                                 'gia_tri_chi_tiet': chuan(gt_ct), 'gia_tri_nguon': chuan(gt_ng),
                                 'dang_chi_tiet': dang_ct, 'dang_nguon': dang_ng,
                                 'dong_chi_tiet': chi_tiet[ma]['dong'], 'dong_nguon': goc['dong']})
                elif k == 'chu' and dang_ct == 'tinh' and co_chu_cong_thuc:
                    chu_tinh.append(ma)
        if khong_doc_duoc:
            canh_bao.append({'loai': 'khong_doc_duoc_gia_tri', 'so': len(khong_doc_duoc),
                             'muc': khong_doc_duoc[:GIOI_HAN_LIET_KE],
                             'ghi_chu': 'ô công thức chưa có giá trị lưu trong file — mở bằng '
                                        'Excel/Google Sheets cho tính lại rồi tải bản tươi, chưa kết luận lệch/khớp'})
        if chu_tinh:
            canh_bao.append({'loai': 'chu_tinh', 'so': len(chu_tinh), 'ma': _liet_ke(chu_tinh),
                             'ghi_chu': 'Thông tin chủ ở Chi tiết là giá trị tĩnh trong khi dòng khác dùng '
                                        'công thức (tra Quy chủ): hiện khớp sheet nguồn nhưng quy chủ sau '
                                        'sẽ không tự cập nhật'})

        theo_cot = Counter(x['cot'] for x in lech)
        theo_sheet = Counter(x['sheet_nguon'] for x in lech)
        thong_ke.update({
            'thua_chi_tiet': len(chi_tiet), 'thua_nguon': len(nguon), 'thua_doi_chieu': len(chung),
            'o_lech': len(lech), 'thua_lech': len({x['ma'] for x in lech}),
            'lech_theo_cot': {ten: theo_cot.get(ten, 0) for _, ten in COT_DOI_CHIEU},
            'lech_theo_sheet_nguon': {ten: theo_sheet.get(ten, 0) for ten in SHEET_NGUON
                                      if ten in wb_ct.sheetnames},
            'lech_theo_cot_va_sheet': {ten_cot: {ten: sum(1 for x in lech
                                                          if x['cot'] == ten_cot and x['sheet_nguon'] == ten)
                                                 for ten in SHEET_NGUON if ten in wb_ct.sheetnames}
                                       for _, ten_cot in COT_DOI_CHIEU},
            'dong_hong': sum(1 for x in loi if x['loai'] == 'dong_hong'),
            'dong_bo_qua': bo_qua,
        })
        return {'ok': not lech and not loi, 'lech': lech, 'loi_cau_truc': loi,
                'canh_bao': canh_bao, 'thong_ke': thong_ke}
    finally:
        wb_ct.close()
        wb_gt.close()
