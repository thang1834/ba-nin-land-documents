import importlib.util, pathlib
_p = pathlib.Path(__file__).parents[1] / "scripts/ci/chon_test_nhanh.py"
_s = importlib.util.spec_from_file_location("chon", _p)
chon = importlib.util.module_from_spec(_s); _s.loader.exec_module(chon)
_q = pathlib.Path(__file__).parents[1] / "scripts/ci/chay_test_nhanh.py"
_t = importlib.util.spec_from_file_location("chay", _q)
chay = importlib.util.module_from_spec(_t); _t.loader.exec_module(chay)

def test_docs_khong_chay_test():
    # #1671: khoá docs rời Kiểm tổng nên docs/*.md chạy test khớp mã ở Kiểm nhanh
    r = chon.choose(["docs/bao-tri.md"])
    assert r["pytest"] == ["tests/test_tai_lieu_khop_ma.py"] and not r["vitest"] and not r["can_kiem_tong"]
    r = chon.choose(["docs/changelog/2026.md", "docs/ci/tu-dong-hoa.md"])
    assert not r["pytest"] and not r["can_kiem_tong"]
    # #1674: issue template ánh xạ test cấu hình .github, không bắt Kiểm tổng
    r = chon.choose([".github/ISSUE_TEMPLATE/config.yml", ".github/ISSUE_TEMPLATE/tinh-nang.yml"])
    assert r["pytest"] == ["tests/test_cau_hinh_github.py"] and not r["can_kiem_tong"]
    # app Quét riêng bị paths-ignore ở workflow: trộn vào PR khác không tự chặn
    r = chon.choose(["ba-nin-quet/App/Windows/SmartDoc.Core/ImportLibrary.cs"])
    assert not r["pytest"] and not r["can_kiem_tong"]

def test_ui_chay_vitest():
    r = chon.choose(["ui/web/src/pages/ban_do.vue"])
    assert r["vitest"] and r["pytest"] == ["tests/test_tai_lieu_khop_ma.py"]

def test_router_chon_test_may_chu():
    r = chon.choose(["trung_tam/routers/ban_do.py"])
    assert any("ban_do" in p for p in r["pytest"])

def test_rust_crate_va_file_la():
    r = chon.choose(["rust/crates/may_chu/src/lib.rs", "file-la.xyz"])
    assert r["cargo"] == ["may_chu"] and r["can_kiem_tong"]
    # crate cau_hinh (PR #1116): không kéo test máy chủ thường trùng tên crate
    # (test_vbdlis_cau_hinh.py lỗi fixture may_khach), chỉ test gốc + parity *_rust + cửa
    r = chon.choose(["rust/crates/cau_hinh/src/cau_hinh.rs", "rust/crates/loi/src/dong.rs"])
    assert r["cargo"] == ["cau_hinh", "loi"] and not r["can_kiem_tong"]
    assert "tests/test_*cau_hinh*.py" in r["pytest"]
    assert "tests/may_chu_trung_tam/test_*cau_hinh_rust*.py" in r["pytest"]
    assert "tests/may_chu_trung_tam/test_cua_rust*.py" in r["pytest"]
    assert not any(p.startswith("tests/**/") for p in r["pytest"]), r["pytest"]
    # crate py (Kiểm nhanh #212, PR #1128): thư mục py là package banin_loi_py,
    # đưa "py" vào cargo -p đỏ "did not match any packages"; cầu PyO3 kiểm
    # bằng tests/test_loi_rust.py chứ không phải glob test_*py* (không khớp file nào)
    r = chon.choose(["rust/crates/py/src/lib.rs"])
    assert r["cargo"] == ["banin_loi_py"] and not r["can_kiem_tong"]
    assert "tests/test_loi_rust.py" in r["pytest"]
    assert not any("*py*" in p for p in r["pytest"]), r["pytest"]
    # rust/so_buoc4.py là script đo tay ngoài workspace/bản dựng: ánh xạ test
    # OCR (chấm bộ chuẩn) thay vì tự chặn Kiểm tổng (đợt 17 #1045)
    r = chon.choose(["rust/so_buoc4.py"])
    assert r["pytest"] == ["tests/test_ocr_modules.py"] and not r["can_kiem_tong"], r
    # rust/so_gd5.py cũng là script đo tay ngoài workspace/bản dựng: ánh xạ
    # test phần ảnh thay vì tự chặn Kiểm tổng (đợt 20 #1045)
    r = chon.choose(["rust/so_gd5.py"])
    assert r["pytest"] == ["tests/test_anh_rust.py"] and not r["can_kiem_tong"], r
    # rust/so_ban_do.py cũng là script đo tay ngoài workspace/bản dựng: ánh xạ
    # test bản đồ thay vì tự chặn Kiểm tổng (PR2 #1045)
    r = chon.choose(["rust/so_ban_do.py"])
    assert r["pytest"] == ["tests/test_ban_do.py", "tests/test_ban_do_rust.py"] and not r["can_kiem_tong"], r
    # kiểm khô/đối chiếu sheet TDP: test gốc tests/, không phải may_chu_trung_tam
    r = chon.choose(["trung_tam/kiem_tra_sheet_tdp.py", "trung_tam/doi_chieu_lech_tdp.py"])
    assert r["pytest"] == ["tests/test_doi_chieu_lech_tdp.py",
                           "tests/test_kiem_tra_sheet_tdp.py"] and not r["can_kiem_tong"], r
    r = chon.choose(["trung_tam/dong_bo_tdp.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*dong_bo*.py",
                           "tests/may_chu_trung_tam/test_*trang_thai_don*.py"] and not r["can_kiem_tong"], r
    # viec_tam không có test riêng: ánh xạ test doc_phieu + lam_viec_rust
    # thay vì glob test_*viec_tam* không khớp file nào (đợt 35 #1045)
    r = chon.choose(["trung_tam/viec_tam.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*doc_phieu*.py",
                           "tests/may_chu_trung_tam/test_*lam_viec_rust*.py"] and not r["can_kiem_tong"], r
    # ve_tai: glob test_*ve_tai*.py không khớp file nào (đợt 39 #1045)
    r = chon.choose(["trung_tam/ve_tai.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*bao_cao*.py",
                           "tests/may_chu_trung_tam/test_*goi_zip*.py",
                           "tests/may_chu_trung_tam/test_*hai_tien_trinh*.py"] and not r["can_kiem_tong"], r
    # khoa_chung: glob test_*khoa_chung*.py không khớp file nào (đợt 41 #1045)
    r = chon.choose(["trung_tam/khoa_chung.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*bao_cao_drive*.py",
                           "tests/may_chu_trung_tam/test_*hai_tien_trinh*.py"] and not r["can_kiem_tong"], r
    # dang_lam: glob test_*dang_lam*.py không khớp file nào (đợt 42 #1045)
    r = chon.choose(["trung_tam/dang_lam.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*ra_soat*.py"] and not r["can_kiem_tong"], r
    # tep_dia_ban: glob test_*tep_dia_ban*.py không khớp file nào (đợt 43 #1045)
    r = chon.choose(["trung_tam/tep_dia_ban.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*buoc_1*.py",
                           "tests/may_chu_trung_tam/test_*chia_gop*.py"] and not r["can_kiem_tong"], r
    # cap_dia_ban: glob test_*cap_dia_ban*.py không khớp file nào (đợt 45 #1045)
    r = chon.choose(["trung_tam/cap_dia_ban.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*bao_cao*.py",
                           "tests/may_chu_trung_tam/test_*quan_tri_dia_ban*.py",
                           "tests/may_chu_trung_tam/test_*so_theo_doi_thon*.py"] and not r["can_kiem_tong"], r
    # ho_so_quet: test trần ZIP ở gốc tests/ + test cửa Rust ZIP hồ sơ quét (#1029)
    r = chon.choose(["trung_tam/ho_so_quet.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_cua_rust_zip_ho_so_quet.py",
                           "tests/test_bao_mat_1029_1033_1034.py"] and not r["can_kiem_tong"], r
    # kiem_office: test ở gốc tests/, glob may_chu_trung_tam không khớp (đợt 46 #1045)
    r = chon.choose(["trung_tam/kiem_office.py"])
    assert r["pytest"] == ["tests/test_kiem_office.py"] and not r["can_kiem_tong"], r
    # sheet_tdp: test ở gốc tests/, glob may_chu_trung_tam không khớp (đợt 52 #1045)
    r = chon.choose(["trung_tam/sheet_tdp.py"])
    assert r["pytest"] == ["tests/test_dong_bo_trang_thai_don.py",
                           "tests/test_kiem_tra_sheet_tdp.py"] and not r["can_kiem_tong"], r
    # loi: glob test_*loi*.py chỉ khớp test tripod, không chạm handler lỗi (đợt 48 #1045)
    r = chon.choose(["trung_tam/loi.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*ban_sao_may_quan_tri*.py",
                           "tests/may_chu_trung_tam/test_*bao_mat*.py"] and not r["can_kiem_tong"], r
    # so_xlsx: glob test_*so_xlsx*.py không khớp file nào (đợt 51 #1045)
    r = chon.choose(["trung_tam/so_xlsx.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*phu_rust*.py"] and not r["can_kiem_tong"], r
    # dau_tep: glob test_*dau_tep*.py không khớp file nào (đợt 49 #1045)
    r = chon.choose(["trung_tam/dau_tep.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*dau_tai_ve*.py"] and not r["can_kiem_tong"], r
    # phan_loai_phu: glob test_*phan_loai_phu*.py không khớp file nào (đợt 54 #1045)
    r = chon.choose(["trung_tam/phan_loai_phu.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*phan_loai_sheet*.py",
                           "tests/may_chu_trung_tam/test_*phu_rust*.py"] and not r["can_kiem_tong"], r
    # ung_dung: glob test_*ung_dung*.py không khớp file nào (đợt 58 #1045)
    r = chon.choose(["trung_tam/ung_dung.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*bao_mat*.py",
                           "tests/may_chu_trung_tam/test_*cau_hinh*.py"] and not r["can_kiem_tong"], r
    # ra_soat_anh: glob chỉ khớp test cửa Rust, thêm test hồ sơ bản Python (đợt 91 #1045)
    r = chon.choose(["trung_tam/routers/ra_soat_anh.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*ho_so*.py",
                           "tests/may_chu_trung_tam/test_*ra_soat_anh*.py"] and not r["can_kiem_tong"], r
    # suc_khoe: test _is_internal ở gốc tests/, glob generic chỉ tìm
    # may_chu_trung_tam nên thiếu test bảo mật (đợt 80 #1045)
    r = chon.choose(["trung_tam/routers/suc_khoe.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*suc_khoe*.py",
                           "tests/test_bao_mat_1029_1033_1034.py"] and not r["can_kiem_tong"], r
    # lich_bao_cao_ngay: glob chỉ khớp parity Rust, thêm tiến độ/lịch nền (đợt 75 #1045)
    r = chon.choose(["trung_tam/lich_bao_cao_ngay.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*hai_tien_trinh*.py",
                           "tests/may_chu_trung_tam/test_*lich_bao_cao_ngay*.py",
                           "tests/may_chu_trung_tam/test_*lich_nen*.py",
                           "tests/may_chu_trung_tam/test_*tien_do_bao_cao_ngay*.py"] and not r["can_kiem_tong"], r
    # quan_tri_xoa: glob chỉ khớp test cửa Rust, thêm test xoa_ho_so (đợt 88 #1045)
    r = chon.choose(["trung_tam/routers/quan_tri_xoa.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*quan_tri_xoa*.py",
                           "tests/may_chu_trung_tam/test_*xoa_ho_so*.py"] and not r["can_kiem_tong"], r
    # quan_tri_nguoi: glob test_*quan_tri_nguoi*.py không khớp file nào (đợt 100 #1045)
    r = chon.choose(["trung_tam/routers/quan_tri_nguoi.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*danh_tinh*.py",
                           "tests/may_chu_trung_tam/test_*ma_tran_phan_quyen*.py",
                           "tests/may_chu_trung_tam/test_*phien_dien_thoai*.py"] and not r["can_kiem_tong"], r
    # lich_su_doc: glob test_*lich_su_doc*.py không khớp file nào (đợt 107 #1045)
    r = chon.choose(["trung_tam/lich_su_doc.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*lich_su_api*.py"] and not r["can_kiem_tong"], r
    # kho_tep: glob test_*kho_tep*.py không khớp file nào (đợt 108 #1045)
    r = chon.choose(["trung_tam/kho_tep.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*goi_zip*.py",
                           "tests/may_chu_trung_tam/test_*kho_drive*.py"] and not r["can_kiem_tong"], r
    # __main__: glob test_*__main__*.py không khớp file nào (đợt 113 #1045)
    r = chon.choose(["trung_tam/__main__.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*nen*.py",
                           "tests/may_chu_trung_tam/test_*quan_sat*.py"] and not r["can_kiem_tong"], r
    # thu_rust: glob test_*thu_rust*.py không khớp file nào (đợt 114 #1045)
    r = chon.choose(["trung_tam/trien_khai/thu_rust.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*phu_rust*.py"] and not r["can_kiem_tong"], r
    # dang_nhap_drive: parity Rust + so Gmail kho ở gốc tests/, lệnh ghi
    # token ở test_van_hanh — glob generic may_chu_trung_tam sót cả ba
    # (đợt 115 #1045)
    r = chon.choose(["trung_tam/trien_khai/dang_nhap_drive.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_van_hanh.py",
                           "tests/test_dang_nhap_drive_rust.py",
                           "tests/test_kho_drive_rest.py"] and not r["can_kiem_tong"], r
    # phat_hanh_android: glob test_*phat_hanh_android*.py không khớp file
    # nào — test ở test_ban_app + parity test_trien_khai_lenh_rust
    # (đợt 116 #1045)
    r = chon.choose(["trung_tam/trien_khai/phat_hanh_android.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_ban_app.py",
                           "tests/may_chu_trung_tam/test_trien_khai_lenh_rust.py"] and not r["can_kiem_tong"], r
    # phat_hanh_goi: glob generic chỉ khớp parity Rust, sót
    # test_goi_ma (tao_goi_json/phan_cua) (đợt 117 #1045)
    r = chon.choose(["trung_tam/trien_khai/phat_hanh_goi.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_goi_ma.py",
                           "tests/may_chu_trung_tam/test_phat_hanh_goi_rust.py"] and not r["can_kiem_tong"], r
    # ky_bu: glob test_*ky_bu*.py không khớp file nào (đợt 198 #1045)
    r = chon.choose(["ui/core/ky_bu.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_day_len_so_don.py"] and not r["can_kiem_tong"], r
    # tien_do_hien: glob test_*tien_do_hien*.py không khớp file nào (đợt 177 #1045)
    r = chon.choose(["ui/core/tien_do_hien.py"])
    assert r["pytest"] == ["tests/test_bao_cao_ngay.py",
                           "tests/test_tien_do.py"] and not r["can_kiem_tong"], r
    # logview: glob test_*logview*.py không khớp file nào (đợt 199 #1045)
    r = chon.choose(["ui/core/logview.py"])
    assert r["pytest"] == ["tests/test_log_buoc4_gon.py",
                           "tests/test_ui_core.py"] and not r["can_kiem_tong"], r
    # tien_trinh: glob chỉ khớp test riêng, sót caller OCR/giờ máy (đợt 200 #1045)
    r = chon.choose(["ui/core/tien_trinh.py"])
    assert r["pytest"] == ["tests/test_ocr_lai_chua_xong.py",
                           "tests/test_ocr_theo_don_vi.py",
                           "tests/test_rs_cac_buoc.py",
                           "tests/test_tien_trinh.py"] and not r["can_kiem_tong"], r
    # so_nen lõi: glob gốc tests/ sót test máy chủ dùng status_message
    # của lõi qua trung_tam/so_nen.cau (đợt 201 #1045)
    r = chon.choose(["ui/core/so_nen.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_so_nen.py",
                           "tests/test_so_nen.py"] and not r["can_kiem_tong"], r
    # don_phien: glob test_*don_phien*.py không khớp file nào (đợt 119 #1045)
    r = chon.choose(["trung_tam/don_phien.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*nhap_don*.py"] and not r["can_kiem_tong"], r
    # giai_ma: glob test_*giai_ma*.py ở may_chu_trung_tam không khớp file nào —
    # test riêng ở gốc tests/ + tải lên trước quyền (đợt 101 #1045)
    r = chon.choose(["trung_tam/giai_ma.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_tai_len_truoc_quyen.py",
                           "tests/test_giai_ma.py"] and not r["can_kiem_tong"], r
    # doi_chieu_chu: glob test_*doi_chieu_chu*.py không khớp file nào (đợt 76 #1045)
    r = chon.choose(["trung_tam/routers/doi_chieu_chu.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*chu_don*.py"] and not r["can_kiem_tong"], r
    # su_kien: glob test_*su_kien*.py chỉ khớp test cửa Rust (đợt 72 #1045)
    r = chon.choose(["trung_tam/routers/su_kien.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*cua_rust_su_kien*.py",
                           "tests/may_chu_trung_tam/test_*dong_bo*.py"] and not r["can_kiem_tong"], r
    # trang_dau: glob test_*trang_dau*.py không khớp file nào (đợt 70 #1045)
    r = chon.choose(["trung_tam/routers/trang_dau.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*ban_app*.py"] and not r["can_kiem_tong"], r
    # csdl: glob test_*csdl*.py không khớp file nào (đợt 69 #1045)
    r = chon.choose(["trung_tam/csdl.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*chan_can_be*.py",
                           "tests/may_chu_trung_tam/test_*thoat_like*.py"] and not r["can_kiem_tong"], r
    # tai_len: glob test_*tai_len*.py không khớp file nào (đợt 53 #1045)
    r = chon.choose(["trung_tam/tai_len.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*bao_mat*.py",
                           "tests/test_bao_mat_1029_1033_1034.py"] and not r["can_kiem_tong"], r
    # tho/day_len: trần thân trả lời JSON (#1029) kiểm ở gốc tests/, glob generic sót
    r = chon.choose(["trung_tam/tho.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*cua_rust*.py",
                           "tests/may_chu_trung_tam/test_*tho*.py",
                           "tests/test_bao_mat_1029_1033_1034.py"] and not r["can_kiem_tong"], r
    r = chon.choose(["trung_tam/day_len.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*day_len*.py",
                           "tests/test_bao_mat_1029_1033_1034.py"] and not r["can_kiem_tong"], r
    # goi_ma router: tuyến bộ Rust máy thợ kiểm ở test ban_tho (đợt 95 #1045)
    r = chon.choose(["trung_tam/routers/goi_ma.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*ban_tho*.py",
                           "tests/may_chu_trung_tam/test_*goi_ma*.py"] and not r["can_kiem_tong"], r

    # tripod: glob chỉ khớp test cửa Rust, thiếu hai tiến trình (đợt 61 #1045)
    r = chon.choose(["trung_tam/tripod.py"])
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_*hai_tien_trinh*.py",
                           "tests/may_chu_trung_tam/test_*tripod*.py"] and not r["can_kiem_tong"], r

def test_workflow_kiem_nhanh_khong_tu_chan():
    r = chon.choose([".github/workflows/kiem-nhanh.yml", "docs/ci/kiem-nhanh.yml"])
    assert r["pytest"] == ["tests/test_cau_hinh_github.py", "tests/test_chay_subset_ci.py",
                           "tests/test_chon_test_nhanh.py", "tests/test_luot_nhanh.py"] \
        and not r["can_kiem_tong"]
    r = chon.choose([".github/workflows/kiem.yml"])
    assert r["can_kiem_tong"]

def test_workflow_phu_va_cau_hinh_github_khong_tu_chan():
    # PR #1099: quét bảo mật/nhãn/Dependabot bị chặn CẦN KIỂM TỔNG dù Kiểm tổng
    # không kiểm được YAML của chúng -> ánh xạ tới test cấu hình .github.
    r = chon.choose([".github/dependabot.yml", ".github/labeler.yml",
                   ".gitleaksignore",
                   ".github/workflows/gan-nhan-pr.yml",
                   ".github/workflows/quet-bao-mat.yml",
                   ".github/workflows/dung-dist.yml",
                   # CodeQL tuần + config paths-ignore (#1347, PR #1708)
                   ".github/workflows/codeql.yml",
                   ".github/codeql/codeql-config.yml",
                   "docs/ci/github-flow.md"])
    assert r["pytest"] == ["tests/test_cau_hinh_github.py"], r
    assert not r["can_kiem_tong"], r["ly_do"]
    # workflow cổng/dựng và workflow lạ vẫn tự chặn như cũ
    for f in (".github/workflows/rust.yml",
              ".github/workflows/la-chua-khai.yml"):
        assert chon.choose([f])["can_kiem_tong"], f

def test_chay_nhanh_dung_npm_cmd_tren_windows(monkeypatch):
    # 14/12/2026: ["npm","ci"] trên Windows runner -> FileNotFoundError WinError 2
    thay = {"npm.cmd": r"C:\nodejs\npm.cmd", "npm": "/usr/bin/npm"}
    monkeypatch.setattr(chay.shutil, "which", thay.get)
    assert chay._npm() == r"C:\nodejs\npm.cmd"
    r = chon.choose(["scripts/ci/chay_test_nhanh.py"])
    assert "tests/test_chon_test_nhanh.py" in r["pytest"] and not r["can_kiem_tong"]

def test_helper_test_va_readme_khong_tu_chan():
    # so_cua/ca_kiem_cheo_b5 là helper dùng chung (PR #1016): ánh xạ tới nhóm test dùng
    # chúng, không can_kiem_tong; README -> test đếm số test thật.
    r = chon.choose(["tests/may_chu_trung_tam/so_cua.py",
                   "tests/so_buoc/ca_kiem_cheo_b5.py", "README.md"])
    assert not r["can_kiem_tong"], r["ly_do"]
    assert "tests/may_chu_trung_tam/test_cua_rust*.py" in r["pytest"]
    assert "tests/so_buoc/test_so_buoc.py" in r["pytest"]
    assert "tests/test_tai_lieu_khop_ma.py" in r["pytest"]
    # http_that/do_* (sửa keep-alive Kiểm #723): http_that -> nhóm parity cửa,
    # do_* là script đo tay không test nào import nên không ánh xạ
    r = chon.choose(["tests/may_chu_trung_tam/http_that.py",
                   "tests/may_chu_trung_tam/do_ban_do.py"])
    assert not r["can_kiem_tong"], r["ly_do"]
    assert r["pytest"] == ["tests/may_chu_trung_tam/test_cua_rust*.py", "tests/test_gioi_han_keepalive.py"]
    # conftest.py -> test chó canh treo (#1155), không tự chặn; helper lạ vẫn tự chặn
    r = chon.choose(["tests/conftest.py"])
    assert not r["can_kiem_tong"] and r["pytest"] == ["tests/test_cho_canh_treo.py"]
    assert chon.choose(["tests/helper_la.py"])["can_kiem_tong"]
    # .gitignore (PR #1062) / .editorconfig (PR #1126) không tự chặn: không mã chạy, không cần Kiểm tổng
    r = chon.choose([".gitignore", "ui/web/.gitignore", ".editorconfig"])
    assert not r["can_kiem_tong"] and not r["pytest"] and not r["vitest"]
    # ui/core/ban_do.py chỉ kéo test gốc, không kéo test máy chủ trùng tên (Kiểm nhanh #55)
    r = chon.choose(["ui/core/ban_do.py"])
    assert r["pytest"] == ["tests/test_*ban_do*.py"] and not r["can_kiem_tong"]
    # extension VBDLIS (tools/vbdlis-dien-nhanh/): chạy node --test của extension,
    # không can_kiem_tong (PR #1087 bị chặn vì chưa ánh xạ); .md của extension không chạy test
    r = chon.choose(["tools/vbdlis-dien-nhanh/extension/panel.js",
                   "tools/vbdlis-dien-nhanh/extension/manifest.json",
                   "tools/vbdlis-dien-nhanh/tests/cau-hinh-dia-ban.test.js"])
    assert r["node_test"] and not r["can_kiem_tong"] and not r["pytest"]
    r = chon.choose(["tools/vbdlis-dien-nhanh/README.md"])
    assert not r["node_test"] and not r["can_kiem_tong"]

def test_chay_nhanh_node_test_extension(monkeypatch, tmp_path):
    # Nhánh node_test của chay_test_nhanh (PR #1100): phải gọi đúng
    # node --test <file đã sắp xếp>; chọn node_test mà không có file test thì đỏ
    import json
    goi = []
    monkeypatch.setattr(chay, "run", lambda cmd, **kw: goi.append(cmd) or 0)
    monkeypatch.setattr(chay.shutil, "which", lambda ten: "/usr/bin/node")
    chon_json = tmp_path / "chon.json"
    chon_json.write_text(json.dumps(
        {"pytest": [], "vitest": False, "cargo": [], "node_test": True,
         "phu_thuoc": False, "can_kiem_tong": False, "ly_do": []}),
        encoding="utf-8")
    monkeypatch.setattr(chay.glob, "glob", lambda p, **kw: [
        "tools/vbdlis-dien-nhanh/tests/b.test.js",
        "tools/vbdlis-dien-nhanh/tests/a.test.js"])
    assert chay.main(str(chon_json)) == 0
    assert goi == [["/usr/bin/node", "--test",
                    "tools/vbdlis-dien-nhanh/tests/a.test.js",
                    "tools/vbdlis-dien-nhanh/tests/b.test.js"]]
    monkeypatch.setattr(chay.glob, "glob", lambda p, **kw: [])
    assert chay.main(str(chon_json)) == 1


def test_chay_nhanh_dung_van_hanh_truoc_pytest(monkeypatch, tmp_path):
    # PR #1206: Kiểm nhanh không dựng lại banin-van-hanh nên test so hai bản dùng nhị phân cũ trên máy chạy,
    # lệch dãy lệnh khôi phục. Crate van_hanh được chọn → dựng bins+examples trước pytest, trỏ biến vào bản mới.
    import json, os
    goi = []
    monkeypatch.setattr(chay, "run", lambda cmd, **kw: goi.append(cmd) or 0)
    monkeypatch.delenv("BANIN_VAN_HANH_RUST", raising=False)
    chon_json = tmp_path / "chon.json"
    chon_json.write_text(json.dumps(
        {"pytest": ["tests/may_chu_trung_tam/test_van_hanh_rust.py"], "vitest": False,
         "cargo": ["van_hanh"], "node_test": False, "phu_thuoc": False,
         "can_kiem_tong": False, "ly_do": []}), encoding="utf-8")
    assert chay.main(str(chon_json)) == 0
    assert goi[0][:6] == ["cargo", "+stable", "build", "--release", "--locked", "-p"]
    assert "van_hanh" in goi[0] and "--bins" in goi[0] and "--examples" in goi[0]
    assert any("pytest" in " ".join(c) for c in goi[1:])
    assert os.environ["BANIN_VAN_HANH_RUST"].endswith(
        os.path.join("rust", "target", "release",
                     "banin-van-hanh.exe" if os.name == "nt" else "banin-van-hanh"))
    # Chỉ bản Python van_hanh.py đổi (cargo rỗng, selector chọn test_*van_hanh*): vẫn phải dựng lại,
    # không thì nhị phân cũ trên máy chạy lệch bản Python mới (PR #1220 đỏ ca khôi phục).
    goi.clear()
    chon_json.write_text(json.dumps(
        {"pytest": ["tests/may_chu_trung_tam/test_*van_hanh*.py"], "vitest": False,
         "cargo": [], "node_test": False, "phu_thuoc": False,
         "can_kiem_tong": False, "ly_do": []}), encoding="utf-8")
    assert chay.main(str(chon_json)) == 0
    assert goi[0][:6] == ["cargo", "+stable", "build", "--release", "--locked", "-p"]
    assert "van_hanh" in goi[0]


def test_chay_nhanh_dung_may_chu_truoc_pytest(monkeypatch, tmp_path):
    # Lệnh con mới của banin-may-chu (han-luu): pytest chạy trước cargo test nên test so hai bản dùng
    # nhị phân cũ trên máy chạy, chưa có lệnh mới. Crate may_chu được chọn → dựng bins trước pytest,
    # trỏ BANIN_MAY_CHU_RUST vào bản mới (như van_hanh ở trên).
    import json, os
    goi = []
    monkeypatch.setattr(chay, "run", lambda cmd, **kw: goi.append(cmd) or 0)
    monkeypatch.delenv("BANIN_MAY_CHU_RUST", raising=False)
    chon_json = tmp_path / "chon.json"
    chon_json.write_text(json.dumps(
        {"pytest": ["tests/may_chu_trung_tam/test_han_luu_rust.py"], "vitest": False,
         "cargo": ["may_chu"], "node_test": False, "phu_thuoc": False,
         "can_kiem_tong": False, "ly_do": []}), encoding="utf-8")
    assert chay.main(str(chon_json)) == 0
    assert goi[0][:6] == ["cargo", "+stable", "build", "--release", "--locked", "-p"]
    assert "may_chu" in goi[0] and "--bins" in goi[0]
    assert any("pytest" in " ".join(c) for c in goi[1:])
    assert os.environ["BANIN_MAY_CHU_RUST"].endswith(
        os.path.join("rust", "target", "release",
                     "banin-may-chu.exe" if os.name == "nt" else "banin-may-chu"))


def test_dependabot_khong_tu_chan():
    # 16/12/2026: 4 PR Dependabot đỏ nhanh do selector can_kiem_tong
    # (vbdlis.yml, Cargo.*, requirements-e2e) — ánh xạ tới kiểm phụ thuộc thật
    r = chon.choose([".github/workflows/vbdlis.yml", ".github/workflows/tu-gop-pr.yml"])
    assert r["pytest"] == ["tests/test_cau_hinh_github.py"] and not r["can_kiem_tong"]
    # 25/12/2026 #1454: Dependabot nâng actions/cache trong arm64.yml đỏ Kiểm
    # nhanh chỉ vì can_kiem_tong; Kiểm tổng không chạy arm64.yml nên ánh xạ
    # test cấu hình .github như vbdlis.yml ở trên
    r = chon.choose([".github/workflows/arm64.yml"])
    assert r["pytest"] == ["tests/test_cau_hinh_github.py"] and not r["can_kiem_tong"]
    r = chon.choose(["rust/Cargo.toml", "rust/Cargo.lock"])
    assert r["cargo"] == ["may_chu"] and r["phu_thuoc"] and not r["can_kiem_tong"]
    r = chon.choose(["requirements.txt", "requirements-e2e.txt", "constraints.txt"])
    assert r["phu_thuoc"] and not r["can_kiem_tong"]
    # 02/01/2027 #1934/#1935/#1936: Dependabot nâng action trong kiem.yml/
    # rust.yml đỏ chỉ vì can_kiem_tong. Diff chỉ đổi dòng ghim uses: của cùng
    # action thì qua test cấu hình .github, không bắt Kiểm tổng cho chính
    # workflow Kiểm tổng; không có diff (danh sách file trần) vẫn chặn như cũ
    sha_a, sha_b = "a" * 40, "b" * 40
    diff = (
        "diff --git a/.github/workflows/kiem.yml b/.github/workflows/kiem.yml\n"
        "--- a/.github/workflows/kiem.yml\n+++ b/.github/workflows/kiem.yml\n"
        f"-      - uses: actions/setup-node@{sha_a} # v6.5.0\n"
        f"+      - uses: actions/setup-node@{sha_b} # v7.2.0\n")
    pin = chon.action_pin_only_files(diff)
    assert pin == {".github/workflows/kiem.yml"}, pin
    r = chon.choose([".github/workflows/kiem.yml"], pin)
    assert not r["can_kiem_tong"] and "tests/test_cau_hinh_github.py" in r["pytest"], r
    assert chon.choose([".github/workflows/kiem.yml"])["can_kiem_tong"]
    # đổi dòng khác ngoài ghim, hoặc đổi sang action khác: vẫn bắt Kiểm tổng
    assert not chon.action_pin_only_files(diff + "+        run: echo hi\n")
    assert not chon.action_pin_only_files(
        diff.replace("actions/setup-node@" + sha_b, "actions/checkout@" + sha_b))


def test_thu_nghiem_rust_khong_tu_chan():
    r = chon.choose(["rust/thu-nghiem/mau-word/Cargo.toml",
                   "rust/thu-nghiem/mau-excel/Cargo.lock"])
    assert not r["can_kiem_tong"] and r["phu_thuoc"], r


def test_lockfile_vo_app_khong_tu_chan():
    r = chon.choose(["vo_app/package-lock.json", "vo_app/src-tauri/Cargo.lock"])
    assert not r["can_kiem_tong"] and r["phu_thuoc"] and r["vitest_vo"], r


def test_vo_app_frontend_chay_vitest_vo_khong_tu_chan():
    # #1710: vo_app/src chưa ánh xạ làm Kiểm nhanh đỏ CẦN KIỂM TỔNG dù
    # Kiểm tổng không dựng vo_app; trang vỏ phải chạy build + Vitest vỏ
    r = chon.choose(["vo_app/index.html", "vo_app/src/main.ts",
                   "vo_app/src/main.css", "vo_app/tests/sang-toi.test.ts"])
    assert not r["can_kiem_tong"] and r["vitest_vo"] and not r["vitest"], r
    # Rust Tauri chưa CI nào dựng: vẫn chặn Kiểm tổng, không đoán thiếu
    r = chon.choose(["vo_app/src-tauri/src/vao.rs"])
    assert r["can_kiem_tong"], r

    
def test_mau_vbdlis_khong_tu_chan():
    r = chon.choose(["data/templates/vbdlis/du-lieu-mau.json", "mau/du-lieu-mau.json"])
    assert not r["can_kiem_tong"], r["ly_do"]
    assert "tests/may_chu_trung_tam/test_vbdlis_xuat_du_lieu.py" in r["pytest"]

def test_selector_bat_so_theo_doi_va_lich_nen_sau_kiem_tong_745():
    # Kiểm tổng #745: đổi tên theo_doi_thon._ma->_modules và
    # cap_dia_ban._cfg->_config sót chỗ gọi ở router/sheet mà Kiểm nhanh
    # không bắt vì glob không khớp test sổ theo thôn.
    r = chon.choose(["trung_tam/theo_doi_thon.py"])
    assert "tests/may_chu_trung_tam/test_*so_theo_doi_thon*.py" in r["pytest"]
    assert "tests/may_chu_trung_tam/test_*theo_doi*.py" in r["pytest"]
    r = chon.choose(["trung_tam/so_theo_doi_sheet.py"])
    assert "tests/may_chu_trung_tam/test_*so_theo_doi_thon*.py" in r["pytest"]
    assert not any("so_theo_doi_sheet" in p for p in r["pytest"])
    r = chon.choose(["trung_tam/cap_dia_ban.py"])
    assert "tests/may_chu_trung_tam/test_*so_theo_doi_thon*.py" in r["pytest"]
    r = chon.choose(["trung_tam/lich_bao_cao_ngay.py"])
    assert "tests/may_chu_trung_tam/test_*hai_tien_trinh*.py" in r["pytest"]

def test_kiem_nhanh_docs_khong_cho_may_chinh():
    # #1347 lát 3: PR docs con/changelog selector rỗng -> cổng xanh hosted,
    # không xếp hàng chờ may-chinh; mọi phần còn lại vẫn qua máy chính.
    for files in (["docs/changelog/2026.md"], ["docs/ci/tu-dong-hoa.md"],
                  [".gitignore"], ["ba-nin-quet/App/Windows/X.cs"]):
        r = chon.choose(files)
        assert not r["can_chay_may_chinh"], (files, r)
    for files in (["README.md"], ["trung_tam/routers/ban_do.py"],
                  [".github/workflows/kiem.yml"], ["requirements.txt"],
                  ["ui/web/src/pages/ban_do.vue"], ["file-la.xyz"]):
        r = chon.choose(files)
        assert r["can_chay_may_chinh"], (files, r)
    # cấu trúc workflow: chon hosted xuất can_chay, nhanh hosted (#1185) chỉ
    # chạy khi cần, cong giữ nguyên tên check bắt buộc và xanh cả khi
    # nhanh bị bỏ qua vì selector rỗng; không paths-ignore docs.
    import yaml
    root = pathlib.Path(__file__).parents[1]
    cfg = yaml.safe_load((root / ".github/workflows/kiem-nhanh.yml")
                         .read_text(encoding="utf-8"))
    kich = cfg.get(True) or cfg.get("on")
    assert kich["pull_request"]["paths-ignore"] == ["ba-nin-quet/**"]
    assert cfg["permissions"] == {"contents": "read"}
    jobs = cfg["jobs"]
    assert jobs["chon"]["runs-on"] == "ubuntu-latest"
    assert jobs["chon"]["outputs"]["can_chay"] == \
        "${{ steps.chon.outputs.can_chay }}"
    assert jobs["nhanh"]["runs-on"] == "windows-latest"  # #1185: hosted
    assert jobs["nhanh"]["needs"] == "chon"
    assert "needs.chon.outputs.can_chay == 'true'" in jobs["nhanh"]["if"]
    assert jobs["cong"]["name"] == "Kiểm nhanh phần thay đổi"
    assert jobs["cong"]["runs-on"] == "ubuntu-latest"
    assert jobs["cong"]["needs"] == ["chon", "nhanh"]
    assert "needs.chon.result == 'success'" in jobs["cong"]["if"]
    assert "needs.nhanh.result == 'skipped'" in jobs["cong"]["if"]
    for job in jobs.values():
        assert "head.repo.full_name == github.repository" in job["if"]


def test_kiem_nhanh_setup_theo_khu_vuc():
    # #1347 (27/12/2026): job chon xuất nhu cầu setup + JSON selector;
    # job nhanh không chạy lại selector/fetch toàn bộ lịch sử và chỉ
    # cài pip/Node/Rust khi khu vực thay đổi cần.
    import yaml
    root = pathlib.Path(__file__).parents[1]
    cfg = yaml.safe_load((root / ".github/workflows/kiem-nhanh.yml")
                         .read_text(encoding="utf-8"))
    jobs = cfg["jobs"]
    for out in ("can_pip", "can_node", "can_rust", "chon_json_b64"):
        assert jobs["chon"]["outputs"][out] == \
            "${{ steps.chon.outputs." + out + " }}", out
    steps = jobs["nhanh"]["steps"]
    theo_ten = {s.get("name"): s for s in steps}
    assert theo_ten["Thư viện Python theo constraints.txt"]["if"] == \
        "needs.chon.outputs.can_pip == 'true'"
    assert theo_ten["Rust stable (cho phần cargo nếu được chọn)"]["if"] == \
        "needs.chon.outputs.can_rust == 'true'"
    node = [s for s in steps if "setup-node" in str(s.get("uses", ""))][0]
    assert node["if"] == "needs.chon.outputs.can_node == 'true'"
    checkout = [s for s in steps if "checkout" in str(s.get("uses", ""))][0]
    assert (checkout.get("with") or {}).get("fetch-depth") != 0
    wf = (root / ".github/workflows/kiem-nhanh.yml").read_text(
        encoding="utf-8")
    assert wf.count("chon_test_nhanh.py") == 1  # chỉ job chon chạy selector
