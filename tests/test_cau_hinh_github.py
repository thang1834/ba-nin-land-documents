"""Cấu hình .github (workflow phụ, Dependabot, labeler) phải hợp lệ.

Kiểm tổng không kiểm được YAML của các file này, nên Kiểm nhanh ánh xạ
chúng tới test này (scripts/ci/chon_test_nhanh.py: CAU_HINH_GITHUB) thay vì
chặn CẦN KIỂM TỔNG như workflow cổng/dựng (kiem.yml, rust.yml...).
"""
import pathlib, re

import yaml

ROOT = pathlib.Path(__file__).parents[1]


def _doc(rel):
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def _kich_hoat(cfg):
    # YAML 1.1 đọc khóa `on:` thành True
    return cfg.get(True) or cfg.get("on") or {}


def test_moi_workflow_yaml_hop_le():
    files = sorted((ROOT / ".github/workflows").glob("*.yml"))
    assert files
    for f in files:
        cfg = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert isinstance(cfg, dict) and cfg.get("name"), f.name
        assert _kich_hoat(cfg), f.name
        jobs = cfg.get("jobs") or {}
        assert jobs, f.name
        for ten, job in jobs.items():
            assert job.get("runs-on"), f"{f.name}:{ten}"
            assert job.get("steps"), f"{f.name}:{ten}"


def test_dependabot_du_he_va_cho_ban_du_7_ngay():
    cfg = _doc(".github/dependabot.yml")
    assert cfg["version"] == 2
    updates = cfg["updates"]
    assert {u["package-ecosystem"] for u in updates} == {
        "github-actions", "cargo", "pip", "npm"}
    for u in updates:
        assert u["schedule"]["interval"] == "monthly", u
        # quy ước tuổi tối thiểu 7 ngày (docs/bao-tri.md mục 3c)
        assert u["cooldown"]["default-days"] >= 7, u
        assert u["open-pull-requests-limit"] > 0, u
        thu_muc = ROOT / u["directory"].lstrip("/")
        assert thu_muc.is_dir(), u


def test_labeler_khop_nhan_workflow_gan_nhan_tao():
    labeler = _doc(".github/labeler.yml")
    assert labeler
    for nhan, quy_tac in labeler.items():
        globs = [g for muc in quy_tac for g in
                 muc.get("changed-files", [{}])[0].get("any-glob-to-any-file", [])]
        assert globs, nhan
    wf = (ROOT / ".github/workflows/gan-nhan-pr.yml").read_text(encoding="utf-8")
    nhan_tao = set(re.findall(r'"([a-z-]+):[0-9A-F]{6}"', wf))
    assert nhan_tao == set(labeler), (nhan_tao, set(labeler))
    # nhãn toàn bộ tiếng Anh (21/12/2026): không tạo lại nhãn tiếng Việt cũ
    assert set(labeler) == {"rust", "python", "ui", "documentation", "ci", "map", "vbdlis"}
    # repo public: pull_request_target bị GitHub chặn mặc định (startup_failure)
    # nên gán nhãn chạy pull_request, chỉ PR cùng repo (fork token chỉ đọc)
    cfg = _doc(".github/workflows/gan-nhan-pr.yml")
    assert set(_kich_hoat(cfg)) == {"pull_request"}
    assert "head.repo.full_name == github.repository" in cfg["jobs"]["gan-nhan"]["if"]


def test_quet_bao_mat_chi_lich_tuan_va_chay_tay():
    cfg = _doc(".github/workflows/quet-bao-mat.yml")
    # không chặn PR: cổng gộp vẫn là Kiểm nhanh, Kiểm tổng chạy tay
    assert set(_kich_hoat(cfg)) == {"schedule", "workflow_dispatch"}
    assert cfg["permissions"]["contents"] == "read"


def test_moi_action_ghim_sha_day_du_kem_chu_thich_phien_ban():
    # BM-3 (b): thẻ (v7, v2...) trỏ lại được sang commit khác; SHA đầy đủ thì không.
    # Chú thích phiên bản để Dependabot (github-actions) nâng cả SHA lẫn chú thích.
    for f in sorted((ROOT / ".github/workflows").glob("*.yml")):
        for dong in f.read_text(encoding="utf-8").splitlines():
            m = re.search(r"uses:\s*(\S+)", dong)
            if not m or m.group(1).startswith("./"):
                continue
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", m.group(1)), f"{f.name}: {dong.strip()}"
            assert re.search(r"#\s*v\d+\.\d+\.\d+\s*$", dong), f"{f.name}: {dong.strip()}"


def test_npm_ci_trong_workflow_khong_chay_script_cai_dat():
    # BM-3 (c): script cài đặt của gói không chạy trên máy chạy riêng;
    # allowScripts (esbuild, vue-demi) chỉ là danh sách đã duyệt cho máy người.
    for f in sorted((ROOT / ".github/workflows").glob("*.yml")):
        for dong in f.read_text(encoding="utf-8").splitlines():
            if "npm ci" in dong and not dong.strip().startswith("#"):
                assert "--ignore-scripts" in dong, f"{f.name}: {dong.strip()}"


def test_may_chay_rieng_khong_nhan_pr_fork_va_target_khong_checkout():
    # BM-3 (e): workflow trên máy chạy riêng có trigger pull_request phải chặn
    # PR từ fork; pull_request_target không được checkout mã của PR.
    for f in sorted((ROOT / ".github/workflows").glob("*.yml")):
        noi = f.read_text(encoding="utf-8")
        kich = _kich_hoat(yaml.safe_load(noi))
        if "pull_request_target" in kich:
            assert "actions/checkout" not in noi, f.name
        if "pull_request" in kich and "self-hosted" in noi:
            assert "github.event.pull_request.head.repo.full_name == github.repository" in noi, f.name


def test_moi_workflow_co_permissions_va_cong_cu_quet_ghim_ban():
    # BM-3 (#1076): không workflow nào chạy với quyền mặc định của kho;
    # công cụ quét tải về phải ghim bản + kiểm sha256 trước khi chạy.
    for f in sorted((ROOT / ".github/workflows").glob("*.yml")):
        cfg = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert cfg.get("permissions"), f.name
    assert _doc(".github/workflows/vbdlis.yml")["permissions"] == {"contents": "read"}
    quet = (ROOT / ".github/workflows/quet-bao-mat.yml").read_text(encoding="utf-8")
    assert "sha256sum -c -" in quet and "gitleaks_8.28.0_linux_x64.tar.gz" in quet
    assert "curl -fsSL -o gitleaks.tar.gz" in quet and "| tar" not in quet
    assert re.search(r"pipx install semgrep==\d+\.\d+\.\d+", quet)
    assert re.search(r"pipx install pip-audit==\d+\.\d+\.\d+", quet)


def test_dong_bo_project_dung_status_tieng_anh():
    # Walter 21/12/2026: Status Project #8 đổi sang tiếng Anh
    # (Waiting CI/Done...); workflow còn tên cũ thì không tìm thấy
    # option, PR không được đặt trạng thái.
    wf = (ROOT / ".github/workflows/dong-bo-project.yml").read_text(
        encoding="utf-8")
    assert "'Waiting CI'" in wf and "'Done'" in wf
    assert "'Chờ CI'" not in wf and "'Xong'" not in wf


def test_dung_dist_mo_pr_khong_day_thang_main():
    # Walter 21/12/2026: Protect main bắt PR + Kiểm nhanh; dung-dist đẩy
    # thẳng main bằng GITHUB_TOKEN sẽ bị ruleset chặn. Workflow phải đẩy
    # branch claude/dung-dist-<sha> bằng PAT để Tự mở PR/Kiểm nhanh/Tự gộp.
    wf = (ROOT / ".github/workflows/dung-dist.yml").read_text(encoding="utf-8")
    assert "HEAD:main" not in wf
    assert "claude/dung-dist-" in wf
    assert "secrets.TU_DONG_HOA_PAT" in wf
    cfg = _doc(".github/workflows/dung-dist.yml")
    assert cfg["permissions"]["pull-requests"] == "write"


def test_pip_audit_bo_qua_pillow_cve_chua_co_ban_va_khop_hai_workflow():
    # CVE-2026-137940 (22/12/2026): Pillow 13.0.0, bản vá 13.1.0 chưa phát hành;
    # repo không dùng ImageMath. Ignore phải khớp Kiểm tổng + Quét bảo mật,
    # kèm điều kiện gỡ khi nâng Pillow (docs/bao-tri.md mục 3c). Phần kiem.yml
    # tách khỏi #1336 vì Kiểm nhanh #630 đỏ CẦN KIỂM TỔNG theo thiết kế;
    # PR này chỉ gộp sau Kiểm tổng xanh trên exact head.
    for rel in (".github/workflows/kiem.yml", ".github/workflows/quet-bao-mat.yml"):
        noi = (ROOT / rel).read_text(encoding="utf-8")
        assert noi.count("--ignore-vuln CVE-2026-137940") == 1, rel
        assert "13.1.0 chưa phát hành" in noi and "không dùng ImageMath" in noi, rel
        assert "gỡ ignore" in noi, rel
    assert "pillow==13.0.0" in (ROOT / "constraints.txt").read_text(encoding="utf-8")
