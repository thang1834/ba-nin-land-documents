#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Đóng gói + kiểm tra an toàn bộ VBDLIS Điền Nhanh (Giai đoạn 5, issue #1080).

Một nguồn sự thật cho CI (.github/workflows/vbdlis.yml) và đóng gói tay:

    python3 tools/vbdlis-dien-nhanh/scripts/dong_goi.py --kiem-tra
    python3 tools/vbdlis-dien-nhanh/scripts/dong_goi.py --ra <thư-mục-ra>
    python3 tools/vbdlis-dien-nhanh/scripts/dong_goi.py --ra <thư-mục-ra> --tag vbdlis-v1.2.0

Kiểm tra trước khi đóng gói (hỏng một mục là dừng, không ra zip):
- manifest.json là Manifest V3, version dạng x.y.z, khớp PANEL_VERSION;
- host_permissions chỉ đúng trang VBDLIS (bgi.mplis.gov.vn) — thêm host máy
  chủ (đồng bộ tiến độ Giai đoạn 4) phải là quyết định riêng, không lén vào
  bản đóng gói; không quyền cookies/webRequest/<all_urls>;
- không file dữ liệu đợt làm việc / cấu hình máy (cau-hinh.local.json,
  du-lieu*, TB */, tien-do-vbdlis-*, tb-loi-vbdlis-*, extension/data/*);
- không chuỗi giống CCCD 12 số hay số biên nhận cụ thể KH2959.<mã>.<tờ>.<thửa>
  trong file text (trừ số mẫu đã khai trong danh sách cho phép dưới đây).

Zip ra tất định (thứ tự file + mốc thời gian cố định): cùng mã nguồn cho cùng
sha256, máy thợ đối chiếu được với file .sha256 đi kèm. Tên file kèm version:
vbdlis-dien-nhanh-<version>.zip (manifest.json ở gốc zip, giải nén là Load
unpacked được) và du-lieu-tool-cam-ly-<version>.zip (skill).
"""
import argparse
import fnmatch
import hashlib
import json
import pathlib
import re
import sys
import zipfile

GOC_MAC_DINH = pathlib.Path(__file__).resolve().parents[1]

HOST_DUOC_PHEP = ["https://bgi.mplis.gov.vn/*"]
QUYEN_CAM = {"cookies", "webRequest", "webRequestBlocking", "<all_urls>"}

# Số mẫu trong tài liệu/test — không phải dữ liệu người dân.
CCCD_MAU = {"012345678901", "024090001234"}
BIEN_NHAN_MAU = {"KH2959.07519.12.34"}

MAU_TEN_CAM = [
    "cau-hinh.local.json",
    "du-lieu*.json",
    "du-lieu*.csv",
    "du-lieu*.xlsx",
    "tien-do-vbdlis-*",
    "tb-loi-vbdlis-*",
    "vbdlis-ghi-thao-tac-*",
    "cau-hinh-truong-vbdlis-*.json",
]
DUOI_NHI_PHAN = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".xlsx", ".zip", ".sha256"}
THU_MUC_BO_QUA = {"__pycache__", "dist", ".git"}

RE_CCCD = re.compile(r"(?<!\d)\d{12}(?!\d)")
RE_BIEN_NHAN = re.compile(r"KH2959\.\d{5}\.\d+\.\d+")
RE_PANEL_VERSION = re.compile(r"PANEL_VERSION\s*=\s*'CL-([^']+)'")


def _cac_file(goc):
    for p in sorted(goc.rglob("*")):
        if any(phan in THU_MUC_BO_QUA for phan in p.relative_to(goc).parts):
            continue
        if p.is_dir():
            yield p
        elif p.is_file():
            yield p


def kiem_tra(goc):
    """Trả (version, danh_sach_loi). version None khi manifest hỏng."""
    goc = pathlib.Path(goc)
    loi = []

    manifest_path = goc / "extension" / "manifest.json"
    version = None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, [f"không đọc được extension/manifest.json: {e}"]
    if manifest.get("manifest_version") != 3:
        loi.append("manifest_version phải là 3 (MV3)")
    version = manifest.get("version")
    if not (isinstance(version, str) and re.fullmatch(r"\d+\.\d+\.\d+", version)):
        loi.append(f"version phải dạng x.y.z, nhận được: {version!r}")
        version = None
    if manifest.get("host_permissions") != HOST_DUOC_PHEP:
        loi.append(
            "host_permissions phải chỉ gồm "
            f"{HOST_DUOC_PHEP} (thêm host máy chủ là Giai đoạn 4, cần chốt riêng), "
            f"nhận được: {manifest.get('host_permissions')!r}"
        )
    quyen = set(manifest.get("permissions") or []) | set(manifest.get("host_permissions") or [])
    cam = sorted(quyen & QUYEN_CAM)
    if cam:
        loi.append(f"quyền cấm trong manifest: {cam}")

    panel_path = goc / "extension" / "panel.js"
    try:
        m = RE_PANEL_VERSION.search(panel_path.read_text(encoding="utf-8"))
    except OSError as e:
        m = None
        loi.append(f"không đọc được extension/panel.js: {e}")
    if m and version and m.group(1) != version:
        loi.append(f"PANEL_VERSION CL-{m.group(1)} khác manifest version {version}")
    elif not m:
        loi.append("không tìm thấy PANEL_VERSION trong extension/panel.js")

    for p in _cac_file(goc):
        tuong_doi = p.relative_to(goc).as_posix()
        if p.is_dir():
            if fnmatch.fnmatch(p.name, "TB *"):
                loi.append(f"thư mục dữ liệu đợt làm việc không được đóng gói: {tuong_doi}/")
            continue
        if any(fnmatch.fnmatch(p.name, mau) for mau in MAU_TEN_CAM):
            loi.append(f"file dữ liệu/cấu hình máy không được đóng gói: {tuong_doi}")
            continue
        if tuong_doi.startswith("extension/data/") and p.name != ".gitkeep":
            loi.append(f"extension/data/ chỉ được chứa .gitkeep: {tuong_doi}")
            continue
        if p.suffix.lower() in DUOI_NHI_PHAN:
            continue
        try:
            noi_dung = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for so in RE_CCCD.findall(noi_dung):
            if so not in CCCD_MAU:
                loi.append(f"chuỗi giống CCCD 12 số trong {tuong_doi}: {so[:3]}…{so[-2:]}")
        for so in RE_BIEN_NHAN.findall(noi_dung):
            if so not in BIEN_NHAN_MAU:
                loi.append(f"số biên nhận cụ thể trong {tuong_doi}: {so}")
    return version, loi


def _zip_tat_dinh(duong_dan_zip, cac_muc):
    """cac_muc: [(file_nguon, ten_trong_zip)] — zip tất định, không mốc giờ máy."""
    with zipfile.ZipFile(duong_dan_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for nguon, ten in sorted(cac_muc, key=lambda x: x[1]):
            thong_tin = zipfile.ZipInfo(ten, date_time=(1980, 1, 1, 0, 0, 0))
            thong_tin.compress_type = zipfile.ZIP_DEFLATED
            thong_tin.external_attr = 0o644 << 16
            z.writestr(thong_tin, pathlib.Path(nguon).read_bytes())


def _sha256(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def dong_goi(goc, thu_muc_ra, tag=None):
    """Kiểm tra rồi đóng gói; trả danh sách file đã tạo. Ném ValueError khi hỏng."""
    goc = pathlib.Path(goc)
    version, loi = kiem_tra(goc)
    if tag is not None and version and tag != f"vbdlis-v{version}":
        loi.append(f"tag {tag} không khớp version {version} (phải là vbdlis-v{version})")
    if loi:
        raise ValueError("\n".join(loi))

    ra = pathlib.Path(thu_muc_ra)
    ra.mkdir(parents=True, exist_ok=True)
    ext = goc / "extension"
    muc_ext = [
        (p, p.relative_to(ext).as_posix())
        for p in _cac_file(ext)
        if p.is_file()
        and not p.relative_to(ext).as_posix().startswith("data/")
        and p.name != "cau-hinh.local.json"
    ]
    skill = goc / "skill" / "du-lieu-tool-cam-ly"
    muc_skill = [
        (p, f"du-lieu-tool-cam-ly/{p.relative_to(skill).as_posix()}")
        for p in _cac_file(skill)
        if p.is_file()
    ]
    da_tao = []
    for ten_zip, cac_muc in [
        (f"vbdlis-dien-nhanh-{version}.zip", muc_ext),
        (f"du-lieu-tool-cam-ly-{version}.zip", muc_skill),
    ]:
        duong_dan = ra / ten_zip
        _zip_tat_dinh(duong_dan, cac_muc)
        tep_sha = ra / f"{ten_zip}.sha256"
        tep_sha.write_text(f"{_sha256(duong_dan)}  {ten_zip}\n", encoding="utf-8")
        da_tao += [duong_dan, tep_sha]
    return da_tao


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--goc", default=str(GOC_MAC_DINH), help="thư mục tools/vbdlis-dien-nhanh")
    ap.add_argument("--ra", help="thư mục xuất zip + sha256 (bỏ qua = chỉ kiểm tra)")
    ap.add_argument("--tag", help="tag phát hành, phải là vbdlis-v<version>")
    ap.add_argument("--kiem-tra", action="store_true", help="chỉ kiểm tra, không đóng gói")
    args = ap.parse_args(argv)

    if args.kiem_tra or not args.ra:
        version, loi = kiem_tra(args.goc)
        if args.tag is not None and version and args.tag != f"vbdlis-v{version}":
            loi.append(f"tag {args.tag} không khớp version {version}")
        if loi:
            print("KIỂM TRA HỎNG:", *loi, sep="\n- ", file=sys.stderr)
            return 1
        print(f"VBDLIS Điền Nhanh {version}: kiểm tra đạt (manifest/PANEL_VERSION/host/dữ liệu thật)")
        return 0
    try:
        da_tao = dong_goi(args.goc, args.ra, tag=args.tag)
    except ValueError as e:
        print("ĐÓNG GÓI HỎNG:", e, sep="\n", file=sys.stderr)
        return 1
    for p in da_tao:
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
