"""Bộ nhị phân Rust Windows mà máy thợ `banin-tho` tự tải để cập nhật (28/11/2026 — rust/crates/tho `cap_nhat`, docs/may-chu-trung-tam.md
mục 5n). Máy chủ chỉ phát nguyên văn; máy thợ kiểm sha256 từng tệp.

Thư mục trên máy chủ: <TRUNG_TAM_GOI_MA>/ban_tho/ (trung_tam/trien_khai/phat_hanh_tho.py ghi):
  HIEN_TAI          tên thư mục của bộ đang phát = 12 ký tự đầu của `dau`
  <bản>/SHA256SUMS  dòng `<sha256>  <tên>` (dạng sha256sum, ASCII, xuống dòng LF) của mọi tệp trong bộ trừ chính nó
  <bản>/NGUON       commit=…, cay_rust=…, chay=… (.github/workflows/rust.yml ghi)
  <bản>/<tên>       banin.exe, banin-tho.exe, banin-tho-nen.exe, …
`dau` = sha256 của byte SHA256SUMS: máy thợ so với SHA256SUMS trong thư mục cài của nó — khác là có bản mới. Thư mục của bộ cũ còn thì vẫn
tải được (máy thợ đang tải dở lúc phát bản mới không bị trộn hai bản). Tên ghi trong SHA256SUMS phải là tệp thường nằm ngay trong thư mục
bộ (không thư mục, không liên kết tượng trưng) — không thì cả bộ coi như hỏng."""

import hashlib
import re
from pathlib import Path

THU_MUC = 'ban_tho'
TEN_HIEN_TAI = 'HIEN_TAI'
TEN_KE = 'SHA256SUMS'
TEN_NGUON = 'NGUON'
CAN = ('banin-tho.exe', 'banin-tho-nen.exe')       # bộ thiếu hai tệp này thì máy thợ không tự chạy lại được: không phát
BAN = re.compile(r'[0-9a-f]{12}')
TEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
DONG = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)')


def doc_ke(b):
    """Byte SHA256SUMS → {tên: sha256} theo thứ tự dòng; không phải ASCII, dòng lạ (kể cả CR), tên lặp / là SHA256SUMS, trống → None."""
    try:
        chu = b.decode('ascii')
    except UnicodeDecodeError:
        return None
    dong = chu.split('\n')
    if dong[-1] == '':
        dong.pop()
    ke = {}
    for d in dong:
        m = DONG.fullmatch(d)
        if not m or m[2] in ke or m[2] == TEN_KE:
            return None
        ke[m[2]] = m[1]
    return ke or None


def doc_nguon(b):
    """Byte NGUON → {khóa: giá trị} (dòng `khóa=giá trị`); không phải UTF-8 → {}."""
    try:
        chu = b.decode('utf-8')
    except UnicodeDecodeError:
        return {}
    out = {}
    for d in chu.split('\n'):
        k, co, v = d.partition('=')
        if co:
            out[k.strip()] = v.strip()
    return out


def doc_bo(goc, ban=None):
    """Bộ đang phát (ban=None — theo HIEN_TAI) hay bộ `ban` trong <goc>/ban_tho → (mô tả, {tên tệp: đường dẫn} kể cả SHA256SUMS);
    chưa cấu hình / chưa phát / hỏng / thiếu tệp → None. Mô tả: {ban, dau, commit, cay_rust, tep: [{ten, sha256, co}]}."""
    if not goc:
        return None
    thu_muc = Path(goc) / THU_MUC
    try:
        if ban is None:
            ban = (thu_muc / TEN_HIEN_TAI).read_bytes().decode('ascii').strip()
        if not BAN.fullmatch(ban):
            return None
        bo = thu_muc / ban
        ke_byte = (bo / TEN_KE).read_bytes()
        dau = hashlib.sha256(ke_byte).hexdigest()
        ke = doc_ke(ke_byte)
        if dau[:12] != ban or not ke or any(t not in ke for t in CAN):
            return None
        tep, ds = {TEN_KE: bo / TEN_KE}, []
        for ten, sha in ke.items():
            p = bo / ten
            if p.parent != bo or p.is_symlink() or not p.is_file():        # tên trong bản kê có '/'/'..' hay symlink: không phát tệp nằm ngoài thư mục bộ
                return None
            tep[ten] = p
            ds.append({'ten': ten, 'sha256': sha, 'co': p.stat().st_size})
        nguon = doc_nguon((bo / TEN_NGUON).read_bytes()) if (bo / TEN_NGUON).is_file() else {}
    except (OSError, UnicodeDecodeError):
        return None
    return {'ban': ban, 'dau': dau, 'commit': nguon.get('commit', ''), 'cay_rust': nguon.get('cay_rust', ''), 'tep': ds}, tep
