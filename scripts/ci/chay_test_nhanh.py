"""VH-6: chạy phần test chon_test_nhanh.py đã chọn. can_kiem_tong -> đỏ kèm lý do."""
import glob, json, os, shutil, subprocess, sys

def _npm():
    # Windows: subprocess không tự thêm .cmd (WinError 2 với "npm"), phải đưa đường dẫn thật
    return shutil.which("npm.cmd") or shutil.which("npm") or "npm.cmd"

def _node():
    return shutil.which("node") or "node"

def chay(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, **kw).returncode

def main(path):
    r = json.load(open(path, encoding="utf-8"))
    if r["can_kiem_tong"]:
        print("CẦN KIỂM TỔNG:", "; ".join(r["ly_do"])); return 1
    rc = 0
    # Test so hai bản (test_van_hanh_rust.py) phải dùng nhị phân vừa dựng từ cây này, kể cả khi chỉ bản
    # Python van_hanh.py đổi (PR #1220: sửa comment cũng chọn test_*van_hanh* mà cargo rỗng):
    # Kiểm nhanh không có bước dựng như Kiểm tổng, biến BANIN_VAN_HANH_RUST trên máy chạy trỏ bản dựng cũ nên
    # mọi ca khôi phục lệch dãy lệnh (PR #1206 đỏ 23 ca). Dựng bins+examples trước pytest rồi trỏ biến vào đó.
    if "van_hanh" in r["cargo"] or any("van_hanh" in x for x in r["pytest"]):
        rc_dung = chay(["cargo", "+stable", "build", "--release", "--locked", "-p", "van_hanh",
                        "--bins", "--examples"], cwd="rust")
        rc |= rc_dung
        if rc_dung == 0:
            exe = ".exe" if os.name == "nt" else ""
            os.environ["BANIN_VAN_HANH_RUST"] = os.path.join(
                os.getcwd(), "rust", "target", "release", f"banin-van-hanh{exe}")
    # Cùng lý do với van_hanh: crate may_chu đổi (lệnh con / tuyến mới) mà pytest chạy trước cargo test thì
    # test so hai bản dùng banin-may-chu cũ trên máy chạy, chưa có lệnh mới (PR han-luu đỏ Kiểm nhanh đầu).
    # Dựng bins trước pytest rồi trỏ BANIN_MAY_CHU_RUST vào bản vừa dựng từ cây này.
    if "may_chu" in r["cargo"]:
        rc_dung = chay(["cargo", "+stable", "build", "--release", "--locked", "-p", "may_chu",
                        "--bins"], cwd="rust")
        rc |= rc_dung
        if rc_dung == 0:
            exe = ".exe" if os.name == "nt" else ""
            os.environ["BANIN_MAY_CHU_RUST"] = os.path.join(
                os.getcwd(), "rust", "target", "release", f"banin-may-chu{exe}")
    files = sorted({f for p in r["pytest"] for f in glob.glob(p, recursive=True)})
    if files:
        rc |= chay([sys.executable, "-X", "utf8", "-m", "pytest", *files,
                    # -n 2 (20/12/2026 #1185): windows-latest kho public 4 vCPU, mỗi tiến trình bật tới
                    # 4 máy chủ thử + cửa Rust — -n 4 quá tải CPU, đỏ lẻ WinError 10054 (Kiểm tổng #737/#738)
                    "-q", "-p", "no:cacheprovider", "-n", "2", "--dist", "loadgroup"])
    elif r["pytest"]:
        print("Không khớp file test nào cho:", r["pytest"])
    if r["vitest"]:
        rc |= chay([_npm(), "ci"], cwd="ui/web")
        rc |= chay([_npm(), "run", "check"], cwd="ui/web")
    if r.get("vitest_vo"):
        # vỏ desktop: build + Vitest; chưa chạy type-check vì vue-tsc
        # 3.4.3 đỏ sẵn với TypeScript 7 trên main sạch (#1047)
        rc |= chay([_npm(), "ci"], cwd="vo_app")
        rc |= chay([_npm(), "run", "build"], cwd="vo_app")
        rc |= chay([_npm(), "run", "test"], cwd="vo_app")
    for crate in r["cargo"]:
        rc |= chay(["cargo", "+stable", "test", "--release", "--locked", "-p", crate],
                   cwd="rust")
    if r.get("node_test"):
        # extension VBDLIS: node --test các file tests/*.test.js của extension
        node_files = sorted(glob.glob("tools/vbdlis-dien-nhanh/tests/*.test.js"))
        if node_files:
            rc |= chay([_node(), "--test", *node_files])
        else:
            # selector đã chọn node_test mà không thấy file test: ánh xạ/đường dẫn
            # sai thì phải đỏ, không im lặng xanh (kiểu "không đoán thiếu" của selector)
            print("ĐỎ: selector chọn node_test nhưng không có file test node nào "
                  "ở tools/vbdlis-dien-nhanh/tests/")
            rc |= 1
    if not (files or r["vitest"] or r.get("vitest_vo") or r["cargo"]
            or r.get("node_test") or r["phu_thuoc"]):
        print("Không có test nào cần chạy cho phần thay đổi này.")
    return rc

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
