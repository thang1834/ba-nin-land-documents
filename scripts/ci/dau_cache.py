# Dấu cache thư viện cho CI máy chạy riêng (19/12/2026): npm ci xoá node_modules
# cài lại từ đầu mỗi lượt và pip install chạy mỗi lượt dù venv giữ nguyên trong
# %RUNNER_TOOL_CACHE%. Script này băm file khóa (package-lock.json / requirements
# + constraints) thành dấu lưu cạnh kho cache: dấu khớp thì dùng lại thư viện đã
# có, lệch bất kỳ thì rơi về đường đầy đủ cũ (npm ci / pip install) rồi ghi dấu
# mới. Cache trống/hỏng hành vi như trước khi có cache.
#
# Cách dùng trong workflow (cmd):
#   python -X utf8 scripts\ci\dau_cache.py npm --khoa ui\web\package-lock.json ^
#       --kho "%RUNNER_TOOL_CACHE%\banin-node-modules" --dich ui\web\node_modules
#   python -X utf8 scripts\ci\dau_cache.py pip-kiem --dau "<kho>\dau-pip.txt" ^
#       requirements.txt requirements-cpu.txt trung_tam\requirements.txt constraints.txt
#   (mã thoát 0 = dấu khớp, bỏ qua pip install; 1 = lệch, cài rồi pip-ghi)
import argparse
import hashlib
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


def bam_file(cac_file):
    """SHA-256 của tên + nội dung từng file khóa, theo thứ tự cho trước."""
    h = hashlib.sha256()
    for ten in cac_file:
        h.update(ten.replace("\\", "/").encode("utf-8"))
        h.update(b"\0")
        h.update(Path(ten).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def dau_khop(tep_dau, gia_tri):
    try:
        return Path(tep_dau).read_text(encoding="utf-8").strip() == gia_tri
    except OSError:
        return False


def ghi_dau(tep_dau, gia_tri):
    Path(tep_dau).parent.mkdir(parents=True, exist_ok=True)
    Path(tep_dau).write_text(gia_tri + "\n", encoding="utf-8")


def _la_lien_ket(p):
    # Junction Windows không phải symlink theo os.path.islink ở mọi bản Python;
    # isjunction có từ 3.12. Thư mục thật thì không phải liên kết.
    return p.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(p))


def _go_lien_ket(p):
    """Gỡ junction/symlink mà không xoá nội dung đích; thư mục thật thì xoá hẳn
    (node_modules trong workspace do checkout dọn, không chứa dữ liệu người dùng)."""
    if _la_lien_ket(p):
        os.rmdir(p) if os.name == "nt" else p.unlink()
    elif p.exists():
        shutil.rmtree(p)


def _noi_lien_ket(dich, nguon):
    dich.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        # Junction không cần quyền admin, npm/vite đọc ghi qua như thư mục thật.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(dich), str(nguon)],
                       check=True, capture_output=True, text=True)
    else:
        dich.symlink_to(nguon, target_is_directory=True)


def _chay_lenh_ci(lenh_ci, cwd):
    """Chạy lệnh CI dạng chuỗi cấu hình workflow bằng danh sách tham số (không shell):
    tách theo shlex, chương trình đầu tra qua PATH (Windows: npm là npm.cmd)."""
    argv = shlex.split(lenh_ci, posix=os.name != "nt")
    if os.name == "nt":
        argv = [a.strip('"') for a in argv]
    argv[0] = shutil.which(argv[0]) or argv[0]
    return subprocess.run(argv, cwd=cwd)


def chay_npm(khoa, kho, dich, lenh_ci):
    """Trả mã thoát. Khớp dấu: nối dich -> kho/node_modules, không chạy npm ci.
    Lệch: npm ci ở thư mục chứa dich, chuyển node_modules vào kho, ghi dấu, nối lại.
    Mọi lỗi ở đường cache đều rơi về npm ci đầy đủ trong workspace."""
    kho, dich = Path(kho), Path(dich)
    giu = kho / "node_modules"
    tep_dau = kho / "dau.txt"
    # Bản Node đổi thì thư viện dựng sẵn (native) có thể không hợp: đưa vào dấu.
    gia_tri = bam_file([khoa]) + ":" + os.environ.get("NODEV", "")
    if dau_khop(tep_dau, gia_tri) and giu.is_dir():
        try:
            _go_lien_ket(dich)
            _noi_lien_ket(dich, giu)
            print(f"cache npm: dấu khớp {khoa}, dùng lại {giu}")
            return 0
        except OSError as e:
            print(f"cache npm: nối liên kết hỏng ({e}), npm ci đầy đủ")
    # Đường đầy đủ: gỡ liên kết cũ trước để npm ci không ghi vào kho cache.
    _go_lien_ket(dich)
    r = _chay_lenh_ci(lenh_ci, dich.parent)
    if r.returncode != 0:
        return r.returncode
    try:
        kho.mkdir(parents=True, exist_ok=True)
        if giu.exists():
            shutil.rmtree(giu)
        shutil.move(str(dich), str(giu))
        ghi_dau(tep_dau, gia_tri)
        _noi_lien_ket(dich, giu)
        print(f"cache npm: đã ghi dấu mới, node_modules giữ ở {giu}")
    except OSError as e:
        # Ghi cache hỏng không làm đỏ CI: node_modules thật phải còn trong workspace.
        print(f"cache npm: ghi kho hỏng ({e}), giữ node_modules trong workspace")
        if not dich.exists():
            if giu.is_dir():
                shutil.move(str(giu), str(dich))
            else:
                return _chay_lenh_ci(lenh_ci, dich.parent).returncode
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    con = ap.add_subparsers(dest="lenh", required=True)
    p = con.add_parser("npm", help="dùng lại node_modules khi package-lock không đổi")
    p.add_argument("--khoa", required=True, help="file package-lock.json")
    p.add_argument("--kho", required=True, help="thư mục kho cache (ngoài workspace)")
    p.add_argument("--dich", required=True, help="đường node_modules trong workspace")
    p.add_argument("--lenh-ci", default="npm ci --ignore-scripts --no-audit --no-fund")
    for ten in ("pip-kiem", "pip-ghi"):
        p = con.add_parser(ten, help="kiểm/ghi dấu hash file requirements")
        p.add_argument("--dau", required=True, help="file dấu cạnh venv")
        p.add_argument("file", nargs="+", help="các file requirements/constraints")
    a = ap.parse_args(argv)
    if a.lenh == "npm":
        return chay_npm(a.khoa, a.kho, a.dich, a.lenh_ci)
    gia_tri = bam_file(a.file)
    if a.lenh == "pip-kiem":
        if dau_khop(a.dau, gia_tri):
            print("cache pip: dấu khớp, bỏ qua pip install")
            return 0
        print("cache pip: dấu lệch, pip install đầy đủ")
        return 1
    ghi_dau(a.dau, gia_tri)
    print("cache pip: đã ghi dấu mới")
    return 0


if __name__ == "__main__":
    sys.exit(main())
