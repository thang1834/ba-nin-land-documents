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
    assert set(_kich_hoat(_doc(".github/workflows/gan-nhan-pr.yml"))) == {
        "pull_request_target"}


def test_quet_bao_mat_chi_lich_tuan_va_chay_tay():
    cfg = _doc(".github/workflows/quet-bao-mat.yml")
    # không chặn PR: cổng gộp vẫn là Kiểm nhanh, Kiểm tổng chạy tay
    assert set(_kich_hoat(cfg)) == {"schedule", "workflow_dispatch"}
    assert cfg["permissions"]["contents"] == "read"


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
