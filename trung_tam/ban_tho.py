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

BUNDLE_DIR = 'ban_tho'
CURRENT_NAME = 'HIEN_TAI'
SUMS_NAME = 'SHA256SUMS'
SOURCE_NAME = 'NGUON'
REQUIRED = ('banin-tho.exe', 'banin-tho-nen.exe')       # bộ thiếu hai tệp này thì máy thợ không tự chạy lại được: không phát
VERSION_RE = re.compile(r'[0-9a-f]{12}')
NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
LINE_RE = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)')


def read_plan(data):
    """Byte SHA256SUMS → {tên: sha256} theo thứ tự dòng; không phải ASCII, dòng lạ (kể cả CR), tên lặp / là SHA256SUMS, trống → None."""
    try:
        text = data.decode('ascii')
    except UnicodeDecodeError:
        return None
    lines = text.split('\n')
    if lines[-1] == '':
        lines.pop()
    entries = {}
    for line in lines:
        match = LINE_RE.fullmatch(line)
        if not match or match[2] in entries or match[2] == SUMS_NAME:
            return None
        entries[match[2]] = match[1]
    return entries or None


def read_source(data):
    """Byte NGUON → {khóa: giá trị} (dòng `khóa=giá trị`); không phải UTF-8 → {}."""
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return {}
    values = {}
    for line in text.split('\n'):
        key, sep, value = line.partition('=')
        if sep:
            values[key.strip()] = value.strip()
    return values


def read_bundle(root, version=None):
    """Bộ đang phát (version=None — theo HIEN_TAI) hay bộ `version` trong <root>/ban_tho → (mô tả, {tên tệp: đường dẫn} kể cả SHA256SUMS);
    chưa cấu hình / chưa phát / hỏng / thiếu tệp → None. Mô tả: {ban, dau, commit, cay_rust, tep: [{ten, sha256, co}]}."""
    if not root:
        return None
    directory = Path(root) / BUNDLE_DIR
    try:
        if version is None:
            version = (directory / CURRENT_NAME).read_bytes().decode('ascii').strip()
        if not VERSION_RE.fullmatch(version):
            return None
        bundle = directory / version
        sums_bytes = (bundle / SUMS_NAME).read_bytes()
        digest = hashlib.sha256(sums_bytes).hexdigest()
        entries = read_plan(sums_bytes)
        if digest[:12] != version or not entries or any(required not in entries for required in REQUIRED):
            return None
        files, listing = {SUMS_NAME: bundle / SUMS_NAME}, []
        for name, sha in entries.items():
            path = bundle / name
            if path.parent != bundle or path.is_symlink() or not path.is_file():        # tên trong bản kê có '/'/'..' hay symlink: không phát tệp nằm ngoài thư mục bộ
                return None
            files[name] = path
            listing.append({'ten': name, 'sha256': sha, 'co': path.stat().st_size})
        source = read_source((bundle / SOURCE_NAME).read_bytes()) if (bundle / SOURCE_NAME).is_file() else {}
    except (OSError, UnicodeDecodeError):
        return None
    return {'ban': version, 'dau': digest, 'commit': source.get('commit', ''), 'cay_rust': source.get('cay_rust', ''), 'tep': listing}, files
