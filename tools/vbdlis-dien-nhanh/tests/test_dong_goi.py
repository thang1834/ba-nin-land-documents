# Test đóng gói VBDLIS Điền Nhanh (Giai đoạn 5, issue #1080) — dữ liệu giả.
# Chạy: python3 -m unittest discover -s tools/vbdlis-dien-nhanh/tests -p 'test_*.py'
import hashlib
import importlib.util
import json
import pathlib
import tempfile
import unittest
import zipfile

_DUONG_DAN = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "dong_goi.py"
_spec = importlib.util.spec_from_file_location("dong_goi", _DUONG_DAN)
dong_goi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dong_goi)

GOC_THAT = pathlib.Path(__file__).resolve().parents[1]


def _cay_gia(goc, version="1.2.0", host=None, panel_version=None):
    ext = goc / "extension"
    (ext / "data").mkdir(parents=True)
    (ext / "data" / ".gitkeep").write_text("", encoding="utf-8")
    (ext / "manifest.json").write_text(json.dumps({
        "manifest_version": 3,
        "name": "VBDLIS Điền Nhanh",
        "version": version,
        "permissions": ["activeTab", "scripting", "storage"],
        "host_permissions": host or ["https://bgi.mplis.gov.vn/*"],
    }), encoding="utf-8")
    (ext / "panel.js").write_text(
        f"const PANEL_VERSION = 'CL-{panel_version or version}';\n"
        "// mẫu số biên nhận KH2959.{ma_dvhc}.{to}.{thua}, CCCD mẫu 012345678901\n",
        encoding="utf-8",
    )
    skill = goc / "skill" / "du-lieu-tool-cam-ly"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# skill giả\n", encoding="utf-8")
    return goc


class TestDongGoi(unittest.TestCase):
    def test_cay_that_kiem_tra_dat(self):
        version, loi = dong_goi.kiem_tra(GOC_THAT)
        self.assertEqual(loi, [])
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_dong_goi_tat_dinh_ten_kem_version_sha_khop(self):
        with tempfile.TemporaryDirectory() as td:
            goc = _cay_gia(pathlib.Path(td) / "tool")
            ra1, ra2 = pathlib.Path(td) / "ra1", pathlib.Path(td) / "ra2"
            tao1 = dong_goi.dong_goi(goc, ra1, tag="vbdlis-v1.2.0")
            tao2 = dong_goi.dong_goi(goc, ra2)
            ten = [p.name for p in tao1]
            self.assertEqual(ten, [
                "vbdlis-dien-nhanh-1.2.0.zip", "vbdlis-dien-nhanh-1.2.0.zip.sha256",
                "du-lieu-tool-cam-ly-1.2.0.zip", "du-lieu-tool-cam-ly-1.2.0.zip.sha256",
            ])
            for a, b in zip(tao1, tao2):
                self.assertEqual(a.read_bytes(), b.read_bytes(), a.name)
            with zipfile.ZipFile(ra1 / "vbdlis-dien-nhanh-1.2.0.zip") as z:
                self.assertEqual(sorted(z.namelist()), ["manifest.json", "panel.js"])
            sha = (ra1 / "vbdlis-dien-nhanh-1.2.0.zip.sha256").read_text(encoding="utf-8")
            bam = hashlib.sha256((ra1 / "vbdlis-dien-nhanh-1.2.0.zip").read_bytes()).hexdigest()
            self.assertEqual(sha, f"{bam}  vbdlis-dien-nhanh-1.2.0.zip\n")

    def test_tag_khong_khop_version_bi_chan(self):
        with tempfile.TemporaryDirectory() as td:
            goc = _cay_gia(pathlib.Path(td) / "tool")
            with self.assertRaises(ValueError):
                dong_goi.dong_goi(goc, pathlib.Path(td) / "ra", tag="vbdlis-v9.9.9")

    def test_file_du_lieu_that_va_cau_hinh_may_bi_chan(self):
        with tempfile.TemporaryDirectory() as td:
            goc = _cay_gia(pathlib.Path(td) / "tool")
            (goc / "extension" / "cau-hinh.local.json").write_text("{}", encoding="utf-8")
            (goc / "du-lieu-dot-1.csv").write_text("gia\n", encoding="utf-8")
            (goc / "extension" / "data" / "dot.json").write_text("{}", encoding="utf-8")
            (goc / "TB 123").mkdir()
            _, loi = dong_goi.kiem_tra(goc)
            self.assertEqual(len(loi), 4, loi)

    def test_cccd_va_bien_nhan_cu_the_bi_chan_mau_thi_qua(self):
        with tempfile.TemporaryDirectory() as td:
            goc = _cay_gia(pathlib.Path(td) / "tool")
            _, loi = dong_goi.kiem_tra(goc)
            self.assertEqual(loi, [])
            (goc / "ghi-chu.md").write_text(
                "CCCD " + "079" + "123456789" + ", biên nhận KH2959" + ".07519.99.88\n", encoding="utf-8")
            _, loi = dong_goi.kiem_tra(goc)
            self.assertEqual(len(loi), 2, loi)
            # không in nguyên số CCCD vào log lỗi
            self.assertNotIn("079" + "123456789", "\n".join(loi))

    def test_host_may_chu_va_panel_lech_version_bi_chan(self):
        with tempfile.TemporaryDirectory() as td:
            goc = _cay_gia(pathlib.Path(td) / "tool",
                           host=["https://bgi.mplis.gov.vn/*", "https://banin.id.vn/*"],
                           panel_version="1.1.0")
            _, loi = dong_goi.kiem_tra(goc)
            self.assertEqual(len(loi), 2, loi)


if __name__ == "__main__":
    unittest.main()
