"""CI library cache stamp (scripts/ci/dau_cache.py): a match skips reinstalling,
a mismatch falls back to the full path. Fake data in tmp_path, fake npm command."""
import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "cache_stamp", REPO_ROOT / "scripts" / "ci" / "dau_cache.py")
cache_stamp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cache_stamp)

# Fake CI command: creates node_modules/fake.txt the way npm ci creates the
# real node_modules.
FAKE_COMMAND = (
    f'"{sys.executable}" -c "import pathlib; '
    "p = pathlib.Path('node_modules'); p.mkdir(exist_ok=True); "
    "(p / 'fake.txt').write_text('x')\""
)


def test_hash_changes_with_contents(tmp_path):
    sample = tmp_path / "a.txt"
    sample.write_text("one")
    first_hash = cache_stamp.hash_files([str(sample)])
    sample.write_text("two")
    assert cache_stamp.hash_files([str(sample)]) != first_hash


def test_pip_check_and_write(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("pytest\n")
    stamp = tmp_path / "dau.txt"
    assert cache_stamp.main(["pip-kiem", "--dau", str(stamp), str(requirements)]) == 1
    assert cache_stamp.main(["pip-ghi", "--dau", str(stamp), str(requirements)]) == 0
    assert cache_stamp.main(["pip-kiem", "--dau", str(stamp), str(requirements)]) == 0
    requirements.write_text("pytest\nruff\n")
    assert cache_stamp.main(["pip-kiem", "--dau", str(stamp), str(requirements)]) == 1


def test_npm_mismatch_runs_ci_and_fills_cache(tmp_path):
    lock_file = tmp_path / "package-lock.json"
    lock_file.write_text("{}")
    cache_dir = tmp_path / "cache"
    target_dir = tmp_path / "web" / "node_modules"
    target_dir.parent.mkdir()
    assert cache_stamp.run_npm(str(lock_file), cache_dir, target_dir, FAKE_COMMAND) == 0
    assert (target_dir / "fake.txt").read_text() == "x"
    assert (cache_dir / "node_modules" / "fake.txt").exists()
    assert (cache_dir / "dau.txt").exists()


def test_npm_match_reuses_cache_without_ci(tmp_path):
    lock_file = tmp_path / "package-lock.json"
    lock_file.write_text("{}")
    cache_dir = tmp_path / "cache"
    target_dir = tmp_path / "web" / "node_modules"
    target_dir.parent.mkdir()
    assert cache_stamp.run_npm(str(lock_file), cache_dir, target_dir, FAKE_COMMAND) == 0
    # A broken CI command still passing proves the second run reuses the cache
    # instead of running CI.
    broken = f'"{sys.executable}" -c "raise SystemExit(9)"'
    assert cache_stamp.run_npm(str(lock_file), cache_dir, target_dir, broken) == 0
    assert (target_dir / "fake.txt").read_text() == "x"
    # A changed lock file must run CI again: the broken command's exit code
    # has to surface.
    lock_file.write_text('{"other": 1}')
    assert cache_stamp.run_npm(str(lock_file), cache_dir, target_dir, broken) == 9
