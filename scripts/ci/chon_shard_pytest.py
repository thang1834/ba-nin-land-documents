"""Chia bộ pytest Kiểm tổng thành 3 shard cân bằng (#1671, Walter chốt 28/12/2026).

Mỗi shard một job windows-latest riêng, vẫn -n 2 --dist loadgroup trong job.
Chia theo file test, trọng số = số hàm test_* + hệ số parametrize ước lượng
(đếm tĩnh decorator), gán tham lam file nặng nhất vào shard nhẹ nhất — xác định,
không phụ thuộc thứ tự hệ điều hành.

Cân lại theo durations đo thật (#1671, 28/12/2026): cân bằng số ca thuần cho
shard 1 nặng gấp đôi — bước pytest Kiểm #791 shard 1 chạy 22m46s so với
12m37s/11m48s của shard 2/3 (job 37m58s/27m22s/28m55s), Kiểm #794 job shard 1
37m59s so với 28m53s/23m39s. Nguyên nhân: file vận hành/triển khai Rust bật tiến
trình con + dựng gói từng ca, chậm hơn hẳn ca thường, mà --dist loadgroup gán
cả file cho một tiến trình nên file nặng không chia nhỏ được. HE_SO_NANG dưới
đây hiệu chuẩn các file nặng nhất của shard 1 cũ để chúng tản sang shard khác
và shard chứa file nặng nhất nhận ít ca thường hơn. Bước pytest in
--durations=0 (mọi ca) + artifact log để lượt sau thay hệ số hiệu chuẩn bằng
thời gian file thật cộng từ log.

107 hàm khoá docs/workflow (9 file dưới) KHÔNG chạy ở Kiểm tổng nữa: chúng đã
chạy ở Kiểm nhanh khi file liên quan đổi (scripts/ci/chon_test_nhanh.py ánh xạ
docs/workflow/CI/Vue sang các file này). Giữ nguyên ở Kiểm nhanh, không xoá test.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SO_SHARD = 3

# Khoá docs/workflow/CI — Kiểm nhanh lo, Kiểm tổng bỏ qua (#1671)
# Hệ số nặng hiệu chuẩn từ durations Kiểm #791/#794 (#1671): file bật tiến
# trình con/dựng gói từng ca — xem docstring đầu file. Thay bằng thời gian
# file thật khi có log --durations=0 của một lượt Kiểm tổng đầy đủ.
HE_SO_NANG = {
    "tests/may_chu_trung_tam/test_van_hanh_rust.py": 6,
    "tests/may_chu_trung_tam/test_trien_khai_rust.py": 4,
    "tests/test_ban_do.py": 3,
    "tests/test_nhap_don.py": 3,
    "tests/may_chu_trung_tam/test_cua_rust_chia_gop_a5a6a7.py": 3,
    "tests/test_kho_drive_rest.py": 3,
    "tests/may_chu_trung_tam/test_day_len_rust_kiem_cheo.py": 3,
    "tests/may_chu_trung_tam/test_day_len_rust.py": 3,
}

KHOA_DOCS_WORKFLOW = {
    "tests/test_tai_lieu_khop_ma.py",
    "tests/test_kiem_cong_van_hanh.py",
    "tests/test_cau_hinh_github.py",
    "tests/test_chon_test_nhanh.py",
    "tests/test_check_new_identifiers.py",
    "tests/test_dem_tuyen.py",
    "tests/test_dau_cache_ci.py",
    "tests/test_luot_nhanh.py",
    "tests/test_chay_subset_ci.py",
}


def _trong_so(path, rel=None):
    """Trọng số shard của một file: số ca collect ước lượng × hệ số nặng.

    Số ca = hàm test_* + phần tử parametrize tĩnh; hệ số nặng HE_SO_NANG
    hiệu chuẩn theo durations đo thật (#1671) cho file chậm hơn ca thường.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return 1
    tong = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            tong += 1
            for dec in node.decorator_list:
                # parametrize với list/tuple literal: cộng thêm (số phần tử - 1) ca
                if isinstance(dec, ast.Call) and len(dec.args) >= 2:
                    vals = dec.args[1]
                    if isinstance(vals, (ast.List, ast.Tuple)) and vals.elts:
                        tong += len(vals.elts) - 1
    return max(tong, 1) * HE_SO_NANG.get(rel, 1)


def cac_file_test(root=ROOT):
    files = []
    for p in sorted((root / "tests").rglob("test_*.py")):
        rel = p.relative_to(root).as_posix()
        if rel not in KHOA_DOCS_WORKFLOW:
            files.append(rel)
    return files


def chia_shard(root=ROOT, so_shard=SO_SHARD):
    """Trả list[so_shard] danh sách file; mọi file test (trừ khoá docs) đúng một shard."""
    weighted = sorted(
        ((_trong_so(root / rel, rel), rel) for rel in cac_file_test(root)),
        key=lambda x: (-x[0], x[1]),
    )
    shards = [[] for _ in range(so_shard)]
    loads = [0] * so_shard
    for w, rel in weighted:
        i = min(range(so_shard), key=lambda j: (loads[j], j))
        shards[i].append(rel)
        loads[i] += w
    return [sorted(s) for s in shards]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or argv[0] not in ("1", "2", "3"):
        print("dùng: chon_shard_pytest.py <1|2|3>", file=sys.stderr)
        return 2
    print("\n".join(chia_shard()[int(argv[0]) - 1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
