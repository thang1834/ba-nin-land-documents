# Library cache stamp for the self-hosted CI runner (19/12/2026): npm ci
# deletes node_modules and reinstalls from scratch on every run, and pip
# install runs every time even though the venv persists in
# %RUNNER_TOOL_CACHE%. This script hashes the lock files (package-lock.json /
# requirements + constraints) into a stamp stored beside the cache: a matching
# stamp reuses the libraries already present, any mismatch falls back to the
# old full path (npm ci / pip install) and then writes a new stamp. An empty
# or broken cache behaves exactly as it did before caching existed.
#
# Workflow usage (cmd):
#   python -X utf8 scripts\ci\dau_cache.py npm --khoa ui\web\package-lock.json ^
#       --kho "%RUNNER_TOOL_CACHE%\banin-node-modules" --dich ui\web\node_modules
#   python -X utf8 scripts\ci\dau_cache.py pip-kiem --dau "<kho>\dau-pip.txt" ^
#       requirements.txt requirements-cpu.txt trung_tam\requirements.txt constraints.txt
#   (exit code 0 = stamp matches, skip pip install; 1 = mismatch, install then pip-ghi)
import argparse
import hashlib
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


def hash_files(file_names):
    """SHA-256 of each lock file's name + contents, in the given order."""
    hasher = hashlib.sha256()
    for name in file_names:
        hasher.update(name.replace("\\", "/").encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(Path(name).read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def stamp_matches(stamp_file, value):
    try:
        return Path(stamp_file).read_text(encoding="utf-8").strip() == value
    except OSError:
        return False


def write_stamp(stamp_file, value):
    Path(stamp_file).parent.mkdir(parents=True, exist_ok=True)
    Path(stamp_file).write_text(value + "\n", encoding="utf-8")


def _is_link(path):
    # A Windows junction is not a symlink under os.path.islink on every Python
    # version; isjunction exists from 3.12. A real directory is not a link.
    return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def _remove_link(path):
    """Remove a junction/symlink without deleting the target's contents; a real
    directory is deleted outright (node_modules in the workspace is cleaned by
    checkout and holds no user data)."""
    if _is_link(path):
        os.rmdir(path) if os.name == "nt" else path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _create_link(target, source):
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        # A junction needs no admin rights; npm/vite read and write through it
        # as if it were a real directory.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(target), str(source)],
                       check=True, capture_output=True, text=True)
    else:
        target.symlink_to(source, target_is_directory=True)


def _run_ci_command(ci_command, cwd):
    """Run a workflow-configured CI command string as an argument list (no
    shell): split with shlex, resolve the first program via PATH (on Windows,
    npm is npm.cmd)."""
    argv = shlex.split(ci_command, posix=os.name != "nt")
    if os.name == "nt":
        argv = [arg.strip('"') for arg in argv]
    argv[0] = shutil.which(argv[0]) or argv[0]
    return subprocess.run(argv, cwd=cwd)


def run_npm(lock_file, cache_dir, target_dir, ci_command):
    """Return an exit code. Stamp match: link target_dir -> cache_dir/node_modules
    without running npm ci. Mismatch: run npm ci in target_dir's parent, move
    node_modules into the cache, write the stamp, link back. Every cache-path
    error falls back to a full npm ci in the workspace."""
    cache_dir, target_dir = Path(cache_dir), Path(target_dir)
    cached_modules = cache_dir / "node_modules"
    stamp_file = cache_dir / "dau.txt"
    # A Node version change can make prebuilt (native) libraries incompatible:
    # include it in the stamp.
    stamp_value = hash_files([lock_file]) + ":" + os.environ.get("NODEV", "")
    if stamp_matches(stamp_file, stamp_value) and cached_modules.is_dir():
        try:
            _remove_link(target_dir)
            _create_link(target_dir, cached_modules)
            print(f"cache npm: dấu khớp {lock_file}, dùng lại {cached_modules}")
            return 0
        except OSError as error:
            print(f"cache npm: nối liên kết hỏng ({error}), npm ci đầy đủ")
    # Full path: remove the old link first so npm ci does not write into the cache.
    _remove_link(target_dir)
    result = _run_ci_command(ci_command, target_dir.parent)
    if result.returncode != 0:
        return result.returncode
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        if cached_modules.exists():
            shutil.rmtree(cached_modules)
        shutil.move(str(target_dir), str(cached_modules))
        write_stamp(stamp_file, stamp_value)
        _create_link(target_dir, cached_modules)
        print(f"cache npm: đã ghi dấu mới, node_modules giữ ở {cached_modules}")
    except OSError as error:
        # A broken cache write must not turn CI red: the real node_modules has
        # to remain in the workspace.
        print(f"cache npm: ghi kho hỏng ({error}), giữ node_modules trong workspace")
        if not target_dir.exists():
            if cached_modules.is_dir():
                shutil.move(str(cached_modules), str(target_dir))
            else:
                return _run_ci_command(ci_command, target_dir.parent).returncode
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparser = subparsers.add_parser("npm", help="dùng lại node_modules khi package-lock không đổi")
    subparser.add_argument("--khoa", dest="lock_file", metavar="KHOA", required=True,
                           help="file package-lock.json")
    subparser.add_argument("--kho", dest="cache_dir", metavar="KHO", required=True,
                           help="thư mục kho cache (ngoài workspace)")
    subparser.add_argument("--dich", dest="target_dir", metavar="DICH", required=True,
                           help="đường node_modules trong workspace")
    subparser.add_argument("--lenh-ci", dest="ci_command", metavar="LENH_CI",
                           default="npm ci --ignore-scripts --no-audit --no-fund")
    for name in ("pip-kiem", "pip-ghi"):
        subparser = subparsers.add_parser(name, help="kiểm/ghi dấu hash file requirements")
        subparser.add_argument("--dau", dest="stamp_file", metavar="DAU", required=True,
                               help="file dấu cạnh venv")
        subparser.add_argument("file", nargs="+", help="các file requirements/constraints")
    args = parser.parse_args(argv)
    if args.command == "npm":
        return run_npm(args.lock_file, args.cache_dir, args.target_dir, args.ci_command)
    stamp_value = hash_files(args.file)
    if args.command == "pip-kiem":
        if stamp_matches(args.stamp_file, stamp_value):
            print("cache pip: dấu khớp, bỏ qua pip install")
            return 0
        print("cache pip: dấu lệch, pip install đầy đủ")
        return 1
    write_stamp(args.stamp_file, stamp_value)
    print("cache pip: đã ghi dấu mới")
    return 0


if __name__ == "__main__":
    sys.exit(main())
