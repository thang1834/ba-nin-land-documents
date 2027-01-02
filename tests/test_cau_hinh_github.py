"""Cấu hình .github (workflow phụ, Dependabot, labeler) phải hợp lệ.

Kiểm tổng không kiểm được YAML của các file này, nên Kiểm nhanh ánh xạ
chúng tới test này (scripts/ci/chon_test_nhanh.py: CONFIG_GITHUB) thay vì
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


def test_quet_va_dependabot_phu_vo_app():
    # #1347 (25/12/2026): vỏ desktop vo_app có gói npm + crate Tauri riêng,
    # trước đây sót khỏi Dependabot lẫn quét bảo mật tuần. Thêm thư mục gói
    # mới thì phủ cả hai cổng như dưới đây, đừng để sót lần nữa.
    updates = _doc(".github/dependabot.yml")["updates"]
    cap = {(u["package-ecosystem"], u["directory"]) for u in updates}
    assert {("npm", "/ui/web"), ("npm", "/vo_app"),
            ("cargo", "/rust"), ("cargo", "/vo_app/src-tauri")} <= cap
    quet = (ROOT / ".github/workflows/quet-bao-mat.yml").read_text(encoding="utf-8")
    assert "working-directory: vo_app/src-tauri" in quet  # cargo audit
    assert "working-directory: vo_app\n" in quet  # npm audit
    assert "vo_app/src" in quet  # Semgrep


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
    wf = (ROOT / ".github/workflows/gan-nhan-pr.yml").read_text(
        encoding="utf-8")
    assert "'Waiting CI'" in wf and "'Done'" in wf
    assert "'Chờ CI'" not in wf and "'Xong'" not in wf


def test_dong_bo_project_pat_thieu_quyen_projects_canh_bao_khong_do():
    # 23/12/2026: secret TU_DONG_HOA_PAT có tồn tại nhưng PAT thiếu quyền
    # Account Projects read/write, nên nhánh "chưa có secret thì dừng êm"
    # không kích và GraphQL ném lỗi quyền -> run đỏ giả ở mọi PR mở/gộp.
    # Cả 3 lệnh GraphQL phải nằm trong try/catch: lỗi quyền (403 /
    # "Resource not accessible" / FORBIDDEN) thì warning rõ + dừng êm,
    # lỗi khác (kể cả rate limit dạng 403) vẫn ném ra để run đỏ thật.
    wf = (ROOT / ".github/workflows/gan-nhan-pr.yml").read_text(
        encoding="utf-8")
    vi_tri_try = wf.index("try {")
    vi_tri_catch = wf.index("} catch (error) {")
    vi_tri_graphql = [m.start() for m in re.finditer(r"github\.graphql\(", wf)]
    assert len(vi_tri_graphql) == 3
    assert all(vi_tri_try < v < vi_tri_catch for v in vi_tri_graphql)
    nhanh_catch = wf[vi_tri_catch:]
    # nhận diện lỗi quyền đủ ba dấu hiệu, loại trừ rate limit trước
    assert "status === 403" in nhanh_catch
    assert "resource not accessible|forbidden|permission" in nhanh_catch
    assert "e?.type === 'FORBIDDEN'" in nhanh_catch
    assert "!/rate limit/i.test(detail)" in nhanh_catch
    # lỗi không phải quyền: ném lại nguyên vẹn, không nuốt thành xanh
    assert "if (!isPermissionError) throw error;" in nhanh_catch
    # lỗi quyền: warning nói rõ thiếu quyền + bookkeeping tay, rồi dừng êm
    assert "core.warning(" in nhanh_catch
    assert "thiếu quyền Projects" in nhanh_catch
    assert "bookkeeping tay" in nhanh_catch
    assert "core.setFailed" not in wf


def test_dung_dist_artifact_khong_commit_vao_kho():
    # #1676 (28/12/2026): ui/web/dist không còn trong kho. dung-dist dựng từ
    # main rồi giữ artifact banin-dist-<mã cây ui/web/> 90 ngày cho dua_len.py
    # tải khi đưa lên — không commit/PR dist, không PAT, quyền chỉ đọc.
    wf = (ROOT / ".github/workflows/dung-dist.yml").read_text(encoding="utf-8")
    assert "git push" not in wf and "git commit" not in wf
    assert "secrets.TU_DONG_HOA_PAT" not in wf
    assert "banin-dist-${CAY:0:12}" in wf
    assert "cay_web=" in wf and "SHA256SUMS" in wf
    assert "git rev-parse HEAD:ui/web" in wf
    cfg = _doc(".github/workflows/dung-dist.yml")
    assert cfg["permissions"] == {"contents": "read"}
    buoc = cfg["jobs"]["dist"]["steps"]
    tai = next(b for b in buoc if "upload-artifact" in str(b.get("uses", "")))
    assert tai["with"]["retention-days"] == 90
    assert tai["with"]["if-no-files-found"] == "error"
    # dist không được theo dõi trong kho nữa (bản dựng chỉ ở artifact/máy dựng)
    import subprocess
    theo_doi = subprocess.run(["git", "ls-files", "ui/web/dist"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
    assert theo_doi == ""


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
    # CVE-2026-150312 (23/12/2026, Kiểm tổng #748): pypdf 6.21.4 có bản vá
    # 7.2.0 nên nâng thật, không ignore; sàn + ghim phải khớp nhau và không
    # dưới bản vá. Không ghim cứng số patch ở đây: Dependabot nâng patch
    # (7.4.1 -> 7.4.2 ở #1944, 02/01/2027) không chạy test này trong Kiểm
    # nhanh của PR pip nên số cứng làm main đỏ ở PR sau (#1934).
    import re
    ghim = re.search(r"^pypdf==([\d.]+)$", (ROOT / "constraints.txt").read_text(encoding="utf-8"), re.M)
    san = re.search(r"^pypdf>=([\d.]+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)
    assert ghim and san and ghim.group(1) == san.group(1), (ghim, san)
    assert tuple(map(int, ghim.group(1).split("."))) >= (7, 2, 0), ghim.group(1)


def test_dong_bo_project_khoa_trigger_permissions_va_status_cu():
    # #1238: khoá toàn bộ hợp đồng của workflow đồng bộ Project #8 để
    # sửa sau này không lặng lẽ quay về pull_request_target (repo public
    # chặn, startup_failure), thừa quyền, checkout mã PR hay Status
    # tiếng Việt cũ (không tìm thấy option, PR không được đặt trạng thái).
    cfg = _doc(".github/workflows/gan-nhan-pr.yml")
    # #1347 lát 2: ba workflow pull_request gộp một file, trigger là hợp
    # của ba trigger gốc; job dong-bo tự lọc bỏ synchronize (trigger gốc
    # opened/reopened/closed) và giữ quyền tối thiểu riêng của nó.
    assert _kich_hoat(cfg) == {
        "pull_request": {"types": ["opened", "synchronize",
                                   "reopened", "closed"]}}
    job = cfg["jobs"]["dong-bo"]
    assert job["if"] == "github.event.action != 'synchronize'"
    assert job["permissions"] == {"contents": "read"}
    wf = (ROOT / ".github/workflows/gan-nhan-pr.yml").read_text(
        encoding="utf-8")
    assert "actions/checkout" not in wf
    docs = (ROOT / "docs/ci/tu-dong-hoa.md").read_text(encoding="utf-8")
    for ten_cu in ("Chờ CI", "Xong", "Đang làm", "Sẵn sàng",
                   "Cần quyết định", "Chờ deploy", "Tồn đọng"):
        assert ten_cu not in wf, ten_cu
        assert ten_cu not in docs, ten_cu


def test_gan_nhan_pr_khoa_trigger_permissions_khong_checkout():
    # #1236: gán nhãn PR trên repo public phải ở pull_request cùng repo
    # (pull_request_target bị chặn startup_failure), quyền tối thiểu,
    # không checkout mã PR, và sync-labels: false để chỉ thêm nhãn khớp
    # chứ không gỡ nhãn gắn tay (tiêu chí đã chốt trong issue).
    cfg = _doc(".github/workflows/gan-nhan-pr.yml")
    assert _kich_hoat(cfg) == {
        "pull_request": {"types": ["opened", "synchronize",
                                   "reopened", "closed"]}}
    # quyền cấp workflow là hợp của ba job gộp; từng job thu hẹp riêng
    assert cfg["permissions"] == {
        "contents": "read", "pull-requests": "write", "issues": "write"}
    job = cfg["jobs"]["gan-nhan"]
    assert job["permissions"] == {
        "contents": "read", "pull-requests": "write"}
    assert "github.event.action != 'closed'" in job["if"]
    assert "head.repo.full_name == github.repository" in job["if"]
    wf = (ROOT / ".github/workflows/gan-nhan-pr.yml").read_text(
        encoding="utf-8")
    assert "actions/checkout" not in wf
    buoc_labeler = [b for b in job["steps"]
                    if str(b.get("uses", "")).startswith("actions/labeler@")]
    assert len(buoc_labeler) == 1
    assert buoc_labeler[0]["with"]["sync-labels"] is False


def test_gop_workflow_pull_request_khong_con_file_cu():
    # #1347 lát 2: gan-nhan/dong-bo/xac-nhan chung một run theo sự kiện PR
    # thay vì 2 run riêng; file cũ phải biến mất hẳn (còn file là còn run
    # trùng), job xac-nhan chỉ chạy khi PR đóng đã gộp (trigger gốc closed)
    # với quyền riêng.
    for cu in ("dong-bo-project.yml", "dong-issue.yml"):
        assert not (ROOT / ".github/workflows" / cu).exists(), cu
    cfg = _doc(".github/workflows/gan-nhan-pr.yml")
    assert set(cfg["jobs"]) == {"gan-nhan", "dong-bo", "xac-nhan"}
    job = cfg["jobs"]["xac-nhan"]
    assert job["if"] == ("github.event.action == 'closed' && "
                         "github.event.pull_request.merged == true")
    assert job["permissions"] == {
        "issues": "write", "pull-requests": "read"}
    # selector vẫn giữ ánh xạ hai file đã xoá: bỏ ánh xạ thì chính diff
    # xoá file bị bắt Kiểm tổng oan (nhánh "đổi workflow khác")
    selector = (ROOT / "scripts/ci/chon_test_nhanh.py").read_text(
        encoding="utf-8")
    assert "dong-bo-project.yml" in selector
    assert "dong-issue.yml" in selector


def test_gop_workflow_sau_ci_khong_con_file_cu_va_giu_chot_tu_gop():
    # #1347 lát sau CI: bao-ci-pr/tu-gop-pr/tao-issue-flake chung một
    # run workflow_run thay vì 3 run mỗi lượt Kiểm nhanh xong. Ba job
    # phải SONG SONG (needs lẫn nhau thì job báo/flake đỏ chặn tự gộp),
    # tự lọc đúng trigger gốc, giữ concurrency + quyền tối thiểu riêng
    # như ba workflow cũ, và KHÔNG concurrency cấp workflow (hàng chờ
    # chung để run báo/flake đẩy mất run tự gộp đang chờ).
    for cu in ("bao-ci-pr.yml", "tao-issue-flake.yml"):
        assert not (ROOT / ".github/workflows" / cu).exists(), cu
    cfg = _doc(".github/workflows/tu-gop-pr.yml")
    assert cfg["name"] == "Tự động hoá sau CI"
    assert _kich_hoat(cfg) == {"workflow_run": {
        "workflows": ["Kiểm nhanh", "Kiểm"], "types": ["completed"]}}
    assert cfg["permissions"] == {
        "actions": "read", "contents": "write",
        "pull-requests": "write", "issues": "write"}
    assert "concurrency" not in cfg
    assert set(cfg["jobs"]) == {"bao", "gop", "flake"}
    bao, gop, flake = (cfg["jobs"][k] for k in ("bao", "gop", "flake"))
    for job in (bao, gop, flake):
        assert "needs" not in job
    # bao: chỉ Kiểm nhanh trên PR (Kiểm tổng trên main không báo ở đây),
    # mọi kết luận; concurrency theo branch như cũ
    assert bao["if"] == ("github.event.workflow_run.name == 'Kiểm nhanh' && "
                         "github.event.workflow_run.event == 'pull_request'")
    assert bao["permissions"] == {
        "actions": "read", "pull-requests": "write", "issues": "write"}
    assert bao["concurrency"] == {
        "group": "bao-ci-pr-${{ github.event.workflow_run.head_branch }}",
        "cancel-in-progress": False}
    # gop: chỉ Kiểm nhanh xanh trên PR; concurrency toàn cục như cũ
    assert gop["if"] == ("github.event.workflow_run.name == 'Kiểm nhanh' && "
                         "github.event.workflow_run.conclusion == 'success' && "
                         "github.event.workflow_run.event == 'pull_request'")
    assert gop["permissions"] == {
        "contents": "write", "pull-requests": "write", "issues": "write"}
    assert gop["concurrency"] == {
        "group": "tu-gop-pr", "cancel-in-progress": False}
    # flake: CI đỏ (Kiểm nhanh lẫn Kiểm), không lọc sự kiện như cũ
    assert flake["if"] == "github.event.workflow_run.conclusion == 'failure'"
    assert flake["permissions"] == {"actions": "read", "issues": "write"}
    assert flake["concurrency"] == {
        "group": "tao-issue-flake", "cancel-in-progress": False}
    # chốt an toàn tự gộp + marker chống trùng giữ nguyên văn sau khi gộp
    wf = (ROOT / ".github/workflows/tu-gop-pr.yml").read_text(
        encoding="utf-8")
    assert "actions/checkout" not in wf
    for chot in ("headBranch.startsWith('claude/')",
                 "pr.user.login !== 'thang1834'", "pr.draft",
                 "cmp.behind_by > 0", "merge_method: 'merge', sha: headSha",
                 "<!-- bao-ci:${RUN_ID} -->", "<!-- tu-gop-pr:${headSha} -->",
                 "<!-- flake-tu-dong:${mau.ma} -->"):
        assert chot in wf, chot
    # selector vẫn giữ ánh xạ hai file đã xoá: bỏ ánh xạ thì chính diff
    # xoá file bị bắt Kiểm tổng oan (nhánh "đổi workflow khác")
    selector = (ROOT / "scripts/ci/chon_test_nhanh.py").read_text(
        encoding="utf-8")
    assert "bao-ci-pr.yml" in selector
    assert "tao-issue-flake.yml" in selector


def test_giay_phep_apachenc_khoa_metadata():
    import json
    lic = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "ApacheNC License" in lic and "Version 1.0" in lic
    assert "10. Exclusion of Anthropic." in lic
    assert "Copyright (c) 2026 thang1834" in lic
    for rel in ("ui/web/package.json", "vo_app/package.json"):
        assert json.loads((ROOT / rel).read_text(encoding="utf-8"))["license"] == "SEE LICENSE IN LICENSE"
    assert "ApacheNC-1.0" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_codeql_chi_chay_tuan_va_tay():
    # #1347 (Walter 25/12/2026): CodeQL không chạy mỗi PR/merge.
    cfg = _doc(".github/workflows/codeql.yml")
    assert set(_kich_hoat(cfg)) == {"schedule", "workflow_dispatch"}
    job = cfg["jobs"]["phan-tich"]
    assert job["permissions"]["security-events"] == "write"
    assert job["strategy"]["matrix"]["language"] == [
        "actions", "csharp", "javascript-typescript", "python", "rust"]
    wf = (ROOT / ".github/workflows/codeql.yml").read_text(encoding="utf-8")
    assert "config-file: ./.github/codeql/codeql-config.yml" in wf
    cfg_ql = _doc(".github/codeql/codeql-config.yml")
    bo_qua = cfg_ql["paths-ignore"]
    # chỉ loại test/fixture, không loại mã production
    assert "tests" in bo_qua and "**/tests/**" in bo_qua
    # đường test/fixture viết hoa/khác tên cũng phải bị loại (#1347)
    for mau in ("**/*.Tests/**", "**/Fixtures/**",
                "ba-nin-quet/review-tests/**", "rust/crates/*/ca/**",
                # examples: code ví dụ/đo đạc, không lên production
                # (Walter chốt 01/01/2027, #1347)
                "rust/crates/*/examples/**"):
        assert mau in bo_qua, mau
    assert not any(x in bo_qua for x in
                   ("trung_tam", "ui", "rust", "scripts", ".github"))


def test_cap_nhat_branch_chi_pr_da_xanh():
    # #1347 (27/12/2026): chỉ cập nhật PR đã xanh Kiểm nhanh (sắp gộp);
    # PR parked/đỏ/đang chạy không bị cập nhật mỗi lần main tiến gây cascade.
    cfg = _doc(".github/workflows/cap-nhat-branch.yml")
    assert cfg["permissions"]["checks"] == "read"
    wf = (ROOT / ".github/workflows/cap-nhat-branch.yml").read_text(
        encoding="utf-8")
    for chot in ("NHAN_PARKED", "'parked'", "checks.listForRef",
                 "Kiểm nhanh phần thay đổi", "cong.conclusion !== 'success'"):
        assert chot in wf, chot


def test_deslop_chi_chay_tuan_va_tay_khong_chan_pr():
    # #1672 (Walter 28/12/2026): deslop-please weekly không chặn PR,
    # ghim version + sha256, ignore 2 rule false positive đã đo,
    # baseline 3 gốc, SARIF artifact.
    cfg = _doc(".github/workflows/deslop.yml")
    assert set(_kich_hoat(cfg)) == {"schedule", "workflow_dispatch"}
    assert cfg["permissions"]["contents"] == "read"
    assert cfg["env"]["DESLOP_VERSION"] == "0.3.0"
    assert re.fullmatch(r"[0-9a-f]{64}", cfg["env"]["DESLOP_SHA256"])
    job = cfg["jobs"]["quet"]
    goc = {(m["ten"], m["goc"], m["ngon_ngu"], m["baseline"])
           for m in job["strategy"]["matrix"]["include"]}
    assert goc == {
        ("rust", "rust", "rust", "ci/deslop/rust.allow"),
        ("python", ".", "python", "ci/deslop/python.allow"),
        ("ui-web", "ui/web", "typescript", "ci/deslop/ui-web.allow"),
    }
    for *_, baseline in goc:
        assert (ROOT / baseline).is_file(), baseline
    wf = (ROOT / ".github/workflows/deslop.yml").read_text(encoding="utf-8")
    for chot in ("--ignore wide-directory,time-in-test", "--allow",
                 "--sarif", "sha256sum -c", "upload-artifact"):
        assert chot in wf, chot
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "deslop-please" in agents and "ci/deslop/" in agents



def test_deslop_ui_web_khong_tai_vong_module_nhan():
    # #1672 lượt tuần 1 (run 52513442141, 29/12/2026) đỏ ở ui-web: 2 vòng
    # module do module nhãn thuần nằm sai lớp. Nhãn trạng thái/tên cột là
    # module lá ở chung/ (chỉ phụ thuộc ngon-ngu); đưa lại vào ban-do/ hay
    # ra_soat_ocr/ là tái vòng ban-do<->nhan-the-thua, lich_su<->ra_soat_ocr.
    chung = ROOT / "ui/web/src/components/chung"
    for ten in ("nhan-trang-thai.ts", "nhan-ten-cot-rs.ts"):
        src = (chung / ten).read_text(encoding="utf-8")
        imports = re.findall(r"^import .*? from '([^']+)'", src, re.M)
        assert imports == ["../../ngon-ngu"], (ten, imports)
    assert not (chung / "ban-do/nhan-trang-thai.ts").exists()
    lich_su = (ROOT / "ui/web/src/components/lich_su/lich-su.ts").read_text(encoding="utf-8")
    assert "ra_soat_ocr" not in lich_su
    the_thua = (chung / "nhan-the-thua.ts").read_text(encoding="utf-8")
    assert "./ban-do/" not in the_thua
    baseline = (ROOT / "ci/deslop/ui-web.allow").read_text(encoding="utf-8")
    assert "LoiApi::" not in baseline  # 2 field-leak đã hết, không giữ mục stale
    # Vòng ban-do-leaflet <-> in-to (#1672, 31/12/2026): kiểu DuLieuIn khai ở
    # ban-do-leaflet (nơi sinh dữ liệu), in-to/HopInTo import một chiều từ đó.
    leaflet = (chung / "ban-do/ban-do-leaflet.ts").read_text(encoding="utf-8")
    assert "from './in-to'" not in leaflet
    assert "export interface DuLieuIn" in leaflet
    assert "ban-do-leaflet,gtdd-giao-dien/src/components/chung/ban-do/in-to" not in baseline

def test_bang_workflow_bao_tri_khop_file_that():
    # #1674 (29/12/2026): bảng workflow ở docs/bao-tri.md mục 3b từng ghi
    # 12 workflow và thiếu deslop.yml sau khi #1672 gộp. Mọi file workflow
    # thật phải có đúng một dòng trong bảng, số ghi ở đầu mục phải khớp.
    files = sorted(p.name for p in (ROOT / ".github/workflows").glob("*.yml"))
    bao_tri = (ROOT / "docs/bao-tri.md").read_text(encoding="utf-8")
    muc_3b = bao_tri.split("### 3b.", 1)[1].split("**Kiểm nhanh mỗi PR.**", 1)[0]
    so_ghi = re.search(r"(\d+) workflow trong", muc_3b)
    assert so_ghi and int(so_ghi.group(1)) == len(files), files
    trong_bang = re.findall(r"^\| `([a-z0-9-]+\.yml)`", muc_3b, re.M)
    assert sorted(trong_bang) == files, (trong_bang, files)
