"""
Phần thuần Python của trang Quản trị kho (ui/views/8_quan_tri_kho.py — chế độ kho, chỉ máy quản trị): nhãn các việc trang chạy qua
JobRunner, lượt cuối trong log lịch của việc nền, trạng thái một lịch Task Scheduler, gom file chờ chuyển sở hữu theo người. Phần cần
kho Drive (địa bàn, quyền, khóa, dung lượng, thêm / bỏ người) nằm ở core/kho_ui.py (quan_tri_tom_tat, them_nguoi…).
"""

import subprocess
from pathlib import Path

ERR = '✗'
# nhãn việc trong JobRunner (status()['label']) — trang chỉ theo dõi việc của chính nó
NHAN = {'chay': 'Việc nền kho — chạy ngay', 'cai_lich_vn': 'Việc nền kho — cài lịch', 'go_lich_vn': 'Việc nền kho — gỡ lịch',
        'cai_lich_bc': 'Báo cáo ngày — cài lịch', 'go_lich_bc': 'Báo cáo ngày — gỡ lịch'}
# cột của `schtasks /Query /FO CSV /V` (28 cột, thứ tự cố định; tên cột theo ngôn ngữ Windows nên không dựa vào tên)
COT_LICH = {'tiep': 2, 'trang_thai': 3, 'lan_cuoi': 5, 'ket_qua': 6, 'lenh': 8, 'bat': 11, 'kieu': 18, 'moi': 24}
KET_QUA_LICH = {'0': 'thành công', '1': 'script báo lỗi (mã 1)', '267009': 'đang chạy', '267011': 'chưa chạy lần nào'}


def lan_chay_cuoi(thu_muc):
    """Lượt cuối trong log lịch của việc nền (data/_he_thong/kho_nhan_so_huu/<ngày>.log, mỗi lượt mở đầu bằng dòng '--- <giờ>'):
    {'luc', 'dong' (các dòng của lượt), 'loi' (có dòng ✗ hay Traceback), 'tep'} — lấy file mới nhất theo tên (YYYY-MM-DD.log); chưa
    có log → None."""
    thu_muc = Path(thu_muc)
    tep = sorted(thu_muc.glob('*.log')) if thu_muc.is_dir() else []
    if not tep:
        return None
    dong = tep[-1].read_text(encoding='utf-8', errors='replace').splitlines()
    dau = [i for i, d in enumerate(dong) if d.startswith('--- ')]
    luot = dong[dau[-1]:] if dau else dong
    luc = luot[0][4:].strip() if dau else ''
    than = luot[1:] if dau else luot
    return {'luc': luc, 'dong': than, 'loi': any(d.startswith(ERR) or d.startswith('Traceback') for d in than), 'tep': tep[-1]}


def doc_lich(ten, chay=subprocess.run):
    """Trạng thái lịch Task Scheduler tên `ten`: None nếu chưa cài (schtasks báo không có) hay không hỏi được; có thì dict các cột chính
    của `schtasks /Query /TN <tên> /FO CSV /V /NH` (một dòng cho một lịch): 'tiep' giờ chạy tiếp, 'trang_thai', 'lan_cuoi', 'ket_qua' (mã)
    + 'ket_qua_nghia', 'lenh', 'bat' (Enabled/Disabled), 'kieu' lịch, 'moi' chu kỳ. Cột lệnh chứa nháy kép lồng không thoát nên tách
    bằng '","' thay cho module csv; dòng không đủ cột → {'ten', 'tho': dòng gốc}."""
    try:
        r = chay(['schtasks', '/Query', '/TN', ten, '/FO', 'CSV', '/V', '/NH'], capture_output=True, text=True, errors='replace')
    except OSError:
        return None
    if r.returncode:
        return None
    dong = next((d.strip() for d in (r.stdout or '').splitlines() if d.strip().startswith('"')), None)
    if not dong:
        return None
    cot = dong[1:-1].split('","')
    if len(cot) <= max(COT_LICH.values()):
        return {'ten': ten, 'tho': dong}
    out = {k: cot[i].strip() for k, i in COT_LICH.items()}
    out['ten'] = ten
    out['ket_qua_nghia'] = KET_QUA_LICH.get(out['ket_qua'], f'mã {out["ket_qua"]}')
    return out


def mo_ta_lich(ten, lich, chu_ky):
    """Một dòng Markdown về lịch `ten` từ doc_lich: chưa cài (kèm chu_ky sẽ đặt), hay đã cài — chu kỳ Task Scheduler ghi, bật / tắt,
    chạy tiếp lúc, lần cuối và kết quả."""
    if lich is None:
        return f'○ **Chưa cài lịch** "{ten}" trên máy này (cài thì chạy {chu_ky}).'
    if 'tho' in lich:
        return f'● Có lịch "{ten}" nhưng không đọc được chi tiết: `{lich["tho"]}`'
    return (f'● **Đã cài lịch** "{ten}" — {lich["moi"] or chu_ky} ({lich["bat"]}, {lich["trang_thai"]}); chạy tiếp {lich["tiep"]}; '
            f'lần cuối {lich["lan_cuoi"]} → {lich["ket_qua_nghia"]}.')


def gom_cho_chuyen(ds):
    """File chờ chuyển sở hữu (so_huu.cho_chuyen) gom theo Gmail chủ file → [{'chu', 'so', 'da_de_nghi', 'chua_de_nghi'}], nhiều file
    trước. 'chua_de_nghi' = chủ chưa đề nghị chuyển (lần chạy bị ngắt, hoặc tải thẳng trên web) — app của người đó phải đề nghị."""
    nhom = {}
    for f in ds:
        g = nhom.setdefault(f.get('chu') or '?', {'chu': f.get('chu') or '?', 'so': 0, 'da_de_nghi': 0, 'chua_de_nghi': 0})
        g['so'] += 1
        g['da_de_nghi' if f.get('quyen_id') else 'chua_de_nghi'] += 1
    return sorted(nhom.values(), key=lambda g: (-g['so'], g['chu']))
