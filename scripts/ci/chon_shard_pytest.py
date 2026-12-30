"""Chia bộ pytest Kiểm tổng thành 3 shard cân bằng (#1671, Walter chốt 28/12/2026).

Mỗi shard một job windows-latest riêng, vẫn -n 2 --dist loadgroup trong job.
Chia theo file test, trọng số = số hàm test_* + hệ số parametrize ước lượng
(đếm tĩnh decorator), gán tham lam file nặng nhất vào shard nhẹ nhất — xác định,
không phụ thuộc thứ tự hệ điều hành.

Cân lại theo durations đo thật (#1671): cân bằng số ca thuần cho shard 1
nặng gấp đôi ở Kiểm #791/#794 nên hệ số đầu tiên dồn nặng vào
test_van_hanh_rust. Hai lượt Kiểm đầy đủ #807/#808 (30/12/2026) cho thấy
hiệu chuẩn đó quá tay: trọng số danh nghĩa cân 1762/1762/1761 nhưng bước
pytest chạy 13m08s/21m52s/14m01s và 14m29s/24m00s/14m03s — shard 2 là đường
găng gấp 1,66–1,71 lần shard nhẹ nhất, đủ 2 lượt không flake. Nguyên nhân:
các file triển khai/cửa Rust của shard 2 cũ (trien_khai, chia_gop,
day_len_kiem_cheo, cua_rust, trien_khai_lenh) bật tiến trình con/dựng gói
từng ca, chậm hơn hẳn ca thường, mà --dist loadgroup gán cả file cho một
tiến trình nên file nặng không chia nhỏ được; ngược lại hệ số 6 của
test_van_hanh_rust cao hơn thời gian thật. HEAVY_WEIGHTS dưới đây hạ
van_hanh 6→3, tăng gấp đôi nhóm file nặng shard 2 cũ để chúng tản đều
3 shard; trọng số danh nghĩa mới cân 1884/1884/1884, số ca thường
1347/1297/1257. Bước pytest in --durations=0 + artifact log; lượt Kiểm
đầy đủ đo lại sau thay đổi này là bằng chứng đóng #1671.

107 hàm khoá docs/workflow (9 file dưới) KHÔNG chạy ở Kiểm tổng nữa: chúng đã
chạy ở Kiểm nhanh khi file liên quan đổi (scripts/ci/chon_test_nhanh.py ánh xạ
docs/workflow/CI/Vue sang các file này). Giữ nguyên ở Kiểm nhanh, không xoá test.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARD_COUNT = 3

# Khoá docs/workflow/CI — Kiểm nhanh lo, Kiểm tổng bỏ qua (#1671)
# Hệ số nặng hiệu chuẩn từ durations Kiểm #791/#794 (#1671): file bật tiến
# trình con/dựng gói từng ca — xem docstring đầu file. Thay bằng thời gian
# file thật khi có log --durations=0 của một lượt Kiểm tổng đầy đủ.
HEAVY_WEIGHTS = {
    "tests/may_chu_trung_tam/test_van_hanh_rust.py": 3,
    "tests/may_chu_trung_tam/test_trien_khai_rust.py": 8,
    "tests/test_ban_do.py": 3,
    "tests/test_nhap_don.py": 3,
    "tests/may_chu_trung_tam/test_cua_rust_chia_gop_a5a6a7.py": 6,
    "tests/test_kho_drive_rest.py": 3,
    "tests/may_chu_trung_tam/test_day_len_rust_kiem_cheo.py": 6,
    "tests/may_chu_trung_tam/test_day_len_rust.py": 3,
    "tests/may_chu_trung_tam/test_cua_rust.py": 3,
    "tests/may_chu_trung_tam/test_trien_khai_lenh_rust.py": 3,
    "tests/test_ocr_modules.py": 2,
    "tests/may_chu_trung_tam/test_nhap_don_web.py": 2,
}

DOCS_WORKFLOW_LOCK = {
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


def _weight(path, rel=None):
    """Trọng số shard của một file: số ca collect ước lượng × hệ số nặng.

    Số ca = hàm test_* + phần tử parametrize tĩnh; hệ số nặng HEAVY_WEIGHTS
    hiệu chuẩn theo durations đo thật (#1671) cho file chậm hơn ca thường.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return 1
    total = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            total += 1
            for dec in node.decorator_list:
                # parametrize với list/tuple literal: cộng thêm (số phần tử - 1) ca
                if isinstance(dec, ast.Call) and len(dec.args) >= 2:
                    vals = dec.args[1]
                    if isinstance(vals, (ast.List, ast.Tuple)) and vals.elts:
                        total += len(vals.elts) - 1
    return max(total, 1) * HEAVY_WEIGHTS.get(rel, 1)


def test_files(root=ROOT):
    files = []
    for p in sorted((root / "tests").rglob("test_*.py")):
        rel = p.relative_to(root).as_posix()
        if rel not in DOCS_WORKFLOW_LOCK:
            files.append(rel)
    return files


def split_shard(root=ROOT, shard_count=SHARD_COUNT):
    """Trả list[so_shard] danh sách file; mọi file test (trừ khoá docs) đúng một shard."""
    weighted = sorted(
        ((_weight(root / rel, rel), rel) for rel in test_files(root)),
        key=lambda x: (-x[0], x[1]),
    )
    shards = [[] for _ in range(shard_count)]
    loads = [0] * shard_count
    for w, rel in weighted:
        i = min(range(shard_count), key=lambda j: (loads[j], j))
        shards[i].append(rel)
        loads[i] += w
    return [sorted(s) for s in shards]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or argv[0] not in ("1", "2", "3"):
        print("dùng: chon_shard_pytest.py <1|2|3>", file=sys.stderr)
        return 2
    print("\n".join(split_shard()[int(argv[0]) - 1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
