//! `banin doi-ten-gcn doc|doi --thu-muc <thư mục> --ra <file JSON> […]`: bộ chạy con của máy thợ cho Đổi tên theo mã GCN
//! (`trung_tam/tho_doi_ten.py`, lõi `scripts/doi_ten_gcn.py`) — cùng tham số, cùng dòng in, cùng file JSON kết quả, cùng bộ nhớ đọc mã
//! (`data/_he_thong/doi_ten/`) và file nhật ký Excel trong thư mục. `tho_doi_ten.main` gọi lệnh này khi `BANIN_LENH_RUST` có
//! `doi-ten-gcn` (scripts/lenh_rust.py), mã [`MA_NHUONG`](crate::nhuong::MA_NHUONG) thì chạy tiếp bản Python cả lượt.
//!
//! Bản Rust làm: `doc` không `--llm` (RapidOCR Rust, `doc.rs`), kể cả `--song-song`, `--doc-lai`, `--gcn`; `doi` (đổi tên, tách GCN,
//! `_trung`, `_goc` — `doi.rs`). Nhường (trước khi ghi gì): `--llm` (đối chiếu model OCR), máy không phải Windows, tham số lạ, đường dẫn
//! thư mục chưa `resolve()` như bản Python, bộ nhớ / số đo tốc độ / file nhật ký / file sửa dạng lạ, tên file có chữ số ngoài ASCII hay
//! không phải UTF-8, và các chỗ của `doc.rs` / `doi.rs`.

#[cfg(windows)]
mod doc;
#[cfg(windows)]
mod doi;
#[cfg(windows)]
pub(crate) mod doi_file;
#[cfg(windows)]
mod ke_hoach;
#[cfg(windows)]
mod kho;
#[cfg(windows)]
mod may;
#[cfg(windows)]
mod nhat_ky;

use crate::nhuong::{MA_NHUONG, MA_NHUONG_TIEP, ghi_ly_do};

const TEN: &str = "doi-ten-gcn";

/// `banin doi-ten-gcn <tham số>` → mã thoát.
pub fn main(argv: &[String]) -> u8 {
    #[cfg(windows)]
    {
        chay::main(argv)
    }
    #[cfg(not(windows))]
    {
        let _ = argv;
        ghi_ly_do(TEN, "máy không phải Windows");
        MA_NHUONG
    }
}

#[cfg(windows)]
mod chay {
    use std::collections::HashMap;
    use std::path::{Path, PathBuf};

    use cau_hinh::json::{self, J, Tu};
    use cau_hinh::{CauHinh, Loi, tep};

    use super::ke_hoach::{self, Sua};
    use super::{MA_NHUONG, MA_NHUONG_TIEP, TEN, doc, doi, ghi_ly_do, kho, may, nhat_ky};
    use crate::nhuong::{Kq, Ngung, nhuong};
    use crate::tham_so::{GiaTri, Kieu, Lenh, mot};

    /// `NHAT_KY_TOI_DA`
    const NHAT_KY_TOI_DA: usize = 500;

    fn lenh() -> Lenh {
        Lenh {
            ten: TEN,
            mo_ta: "Đổi tên PDF theo mã GCN ở máy thợ (trung_tam/tho_doi_ten.py)",
            tham_so: vec![
                crate::tham_so::ThamSo {
                    bat_buoc: true,
                    ..mot(&["--thu-muc"], Kieu::Mot, "THU_MUC", "")
                },
                crate::tham_so::ThamSo {
                    bat_buoc: true,
                    ..mot(&["--ra"], Kieu::Mot, "RA", "")
                },
                mot(&["--sua"], Kieu::Mot, "SUA", ""),
                mot(&["--llm"], Kieu::Co, "", ""),
                mot(&["--gcn"], Kieu::Co, "", ""),
                mot(&["--song-song"], Kieu::SoNguyen, "SONG_SONG", ""),
                mot(&["--doc-lai"], Kieu::Co, "", ""),
            ],
        }
    }

    pub fn main(argv: &[String]) -> u8 {
        let kq = (|| -> Kq<u8> {
            let (Some(viec), Some(con)) = (argv.first(), argv.get(1..)) else {
                return nhuong("tham số lạ");
            };
            if viec != "doc" && viec != "doi" {
                return nhuong("tham số lạ");
            }
            // tham số sai / -h: bản Python báo bằng argparse
            let Ok(ts) = lenh().doc(con) else {
                return nhuong("tham số lạ");
            };
            let Ok(c) = CauHinh::nap() else {
                return nhuong("không nạp được cấu hình");
            };
            if viec == "doc" { lam_doc(&c, &ts) } else { lam_doi(&c, &ts) }
        })();
        match kq {
            Ok(m) => m,
            Err(Ngung::Nhuong(l)) => {
                ghi_ly_do(TEN, &l);
                MA_NHUONG
            }
            Err(Ngung::Loi(e)) => {
                eprintln!("{}: {e}", e.ten());
                1
            }
        }
    }

    /// Thư mục việc: phải là đường dẫn `resolve()` sẵn (máy thợ truyền vậy) để khóa bộ nhớ đọc mã trùng bản Python.
    fn thu_muc_cua(ts: &GiaTri) -> Kq<(String, PathBuf)> {
        let s = ts.lay("--thu-muc").unwrap_or_default().to_string();
        let p = PathBuf::from(&s);
        if !p.is_dir() || tep::chu(&tep::that(&p)) != s {
            return nhuong("thư mục chưa resolve() như bản Python");
        }
        Ok((s, p))
    }

    /// `trang_thai(dt, thu_muc, gcn)`; `nk`: nhật ký đổi tên đã đọc.
    fn trang_thai(thu_muc: &Path, f_kho: &Path, gcn: bool, nk: Vec<J>) -> Kq<Vec<(String, J)>> {
        let kho_moi = kho::doc_kho_nho(f_kho)?;
        let cac_pdf = kho::ds_pdf(thu_muc)?;
        let kh = ke_hoach::ke_hoach(thu_muc, &cac_pdf, &kho_moi, &HashMap::<String, Sua>::new(), gcn)?;
        let (tt, dong) = ke_hoach::nhat_ky_doc(&cac_pdf, &kho_moi)?;
        let mut cac_lan: Vec<&str> = nk.iter().filter_map(|d| d.lay("File nhật ký").and_then(J::chu)).collect();
        cac_lan.sort_unstable();
        cac_lan.dedup();
        let mut dnk = Tu::default();
        dnk.dat("dong", J::Ds(nk.iter().take(NHAT_KY_TOI_DA).cloned().collect()));
        dnk.dat("so_dong", nk.len());
        dnk.dat("so_lan", cac_lan.len());
        Ok(vec![
            ("ke_hoach".into(), J::Ds(kh.iter().map(ke_hoach::Dong::json).collect())),
            ("thu_tu".into(), ke_hoach::thu_tu_bang(&kh)),
            ("trung_da_co".into(), J::from(ke_hoach::ten_trong_trung(thu_muc)?)),
            ("nhat_ky_doc".into(), J::Ds(dong)),
            ("tom_tat_doc".into(), J::from(ke_hoach::tom_tat_nhat_ky_doc(&tt))),
            ("nhat_ky_doi_ten".into(), J::Tu(dnk)),
        ])
    }

    fn ghi_ra(ts: &GiaTri, ra: Tu) -> Kq<()> {
        let f = PathBuf::from(ts.lay("--ra").unwrap_or_default());
        std::fs::write(&f, json::ghi(&J::Tu(ra), None, false)).map_err(|e| Ngung::Loi(Loi::Tep(f, e)))
    }

    /// Lệnh `doc` (xem đầu file `tho_doi_ten.py`).
    fn lam_doc(c: &CauHinh, ts: &GiaTri) -> Kq<u8> {
        if ts.co("--llm") {
            return nhuong("đối chiếu model OCR (--llm)");
        }
        let (thu_muc_s, thu_muc) = thu_muc_cua(ts)?;
        let he_thong = c.duong_chung().he_thong;
        let f_kho = kho::tep_kho_nho(&he_thong, &thu_muc_s);
        let kho_dau = kho::doc_kho_nho(&f_kho)?;
        let doc_lai = ts.co("--doc-lai");
        // doc_lai_tu_dau: bỏ dấu (cỡ, mtime) mọi mục → đọc lại cả thư mục, giữ mã đã duyệt
        let mut kho_sau = kho_dau.clone();
        if doc_lai {
            for (_, m) in &mut kho_sau.0 {
                if let J::Tu(t) = m {
                    t.bo("dau");
                }
            }
        }
        let cac_pdf = kho::ds_pdf(&thu_muc)?;
        let mut kho_loc = Tu(kho_sau.0.iter().filter(|(t, _)| thu_muc.join(t).is_file()).cloned().collect());
        let mut phai_doc = Vec::new();
        for p in &cac_pdf {
            if !kho::con_dung(p, kho_loc.lay(&kho::ten_cua(p)?)) {
                phai_doc.push(p.clone());
            }
        }
        let (gpu, nguon) = doc::loai_gpu(&c.goc_du_an)?;
        let song_song = ts
            .lay("--song-song")
            .and_then(|s| s.parse::<i64>().ok())
            .filter(|n| *n != 0)
            .unwrap_or(1);
        // bat_dau của doc_thu_muc: tính cả lúc nạp máy đọc (bản Python nạp RapidOCR trong lượt đọc)
        let bat_dau = std::time::Instant::now();
        let cb = doc::chuan_bi(&c.goc_du_an, nguon.as_ref(), gpu, &phai_doc, song_song, may::so_luong_cpu())?;
        // phần trạng thái / số đo đọc trước khi ghi gì (dạng lạ → nhường được)
        let nk = nhat_ky::doc_nhat_ky(&thu_muc)?;
        ke_hoach::ten_trong_trung(&thu_muc)?;
        may::doc_toc_do(&he_thong, gpu)?;
        // ---- từ đây ghi thật: không nhường (75) nữa — dạng lạ gặp giữa lượt → nhường tiếp (76), bản Python đọc nốt phần còn lại
        let sau = (|| -> Kq<u8> {
            if doc_lai && !kho_dau.0.is_empty() {
                kho::luu_kho_nho(&f_kho, &kho_sau).map_err(|e| Ngung::Loi(Loi::Tep(f_kho.clone(), e)))?;
            }
            let tk = doc::doc_thu_muc(&thu_muc, &f_kho, &mut kho_loc, cb, &he_thong, gpu, bat_dau)?;
            ket_qua_doc(ts, &thu_muc, &f_kho, &he_thong, gpu, &tk, nk)
        })();
        match sau {
            Err(Ngung::Nhuong(l)) => {
                ghi_ly_do(TEN, &format!("(giữa lượt) {l}"));
                Ok(MA_NHUONG_TIEP)
            }
            r => r,
        }
    }

    /// Phần cuối của `doc`: cấu hình máy, trạng thái, JSON kết quả.
    fn ket_qua_doc(ts: &GiaTri, thu_muc: &Path, f_kho: &Path, he_thong: &Path, gpu: &str, tk: &doc::ThongKe, nk: Vec<J>) -> Kq<u8> {
        let m = may::cau_hinh_may();
        let toc_do = may::doc_toc_do(he_thong, gpu)?;
        let (goi_y, toi_da) = may::goi_y_song_song(&m, gpu, &toc_do);
        let mut ra = Tu::default();
        ra.dat("nhat_ky", J::from(tk.nhat_ky.clone()));
        ra.dat("llm_hong", 0i64);
        let mut sl = Tu::default();
        sl.dat("goi_y", goi_y);
        sl.dat("toi_da", toi_da);
        ra.dat("so_luong", J::Tu(sl));
        ra.dat("cau_may", may::cau_may(&m, gpu, &toc_do, goi_y, toi_da, "Máy thợ"));
        ra.dat("canh_bao_doc", J::from(may::canh_bao_doc(tk.nhat_ky.as_deref(), tk.so_file)));
        for (k, v) in trang_thai(thu_muc, f_kho, ts.co("--gcn"), nk)? {
            ra.dat(&k, v);
        }
        let n = ra.lay("ke_hoach").and_then(J::ds).map_or(0, <[J]>::len);
        println!("✅ Đọc xong {n} dòng kế hoạch");
        ghi_ra(ts, ra)?;
        Ok(0)
    }

    /// Lệnh `doi` (xem đầu file `tho_doi_ten.py`).
    fn lam_doi(c: &CauHinh, ts: &GiaTri) -> Kq<u8> {
        let (thu_muc_s, thu_muc) = thu_muc_cua(ts)?;
        let gcn = ts.co("--gcn");
        let f_kho = kho::tep_kho_nho(&c.duong_chung().he_thong, &thu_muc_s);
        let sua = match ts.lay("--sua").filter(|f| !f.is_empty()) {
            Some(f) => match std::fs::read_to_string(f).ok().and_then(|s| json::doc(&s).ok()) {
                Some(j) => j,
                None => return nhuong("file sửa không đọc được"),
            },
            None => J::Tu(Tu::default()),
        };
        let cac_pdf = kho::ds_pdf(&thu_muc)?;
        let ten_co = cac_pdf.iter().map(|p| kho::ten_cua(p)).collect::<Kq<Vec<_>>>()?;
        let kho_hien = kho::doc_kho_nho(&f_kho)?;
        let sua = doi::sua_sach(&sua, &ten_co)?;
        let kh = ke_hoach::ke_hoach(&thu_muc, &cac_pdf, &kho_hien, &sua, gcn)?;
        if !kh.iter().any(|d| d.doi) {
            println!("✗ Chưa có file nào để đổi tên — tick dòng cần đổi hoặc sửa mã.");
            return Ok(2);
        }
        let viec = doi::viec_cua(&kh);
        doi::kiem_truoc(&c.goc_du_an, &thu_muc, &viec)?;
        // phần trạng thái sau khi đổi: đọc thử trước (dạng lạ → nhường lúc chưa đổi gì)
        nhat_ky::doc_nhat_ky(&thu_muc)?;
        ke_hoach::ten_trong_trung(&thu_muc)?;
        // ---- từ đây đổi thật
        let k = match doi::doi_ten(&thu_muc, &f_kho, kho_hien.clone(), &viec) {
            Ok(k) => k,
            Err(e) => {
                println!("✗ Chưa đổi tên file nào — không ghi được vào thư mục này ({}).", doi::ten_loi(&e));
                return Ok(1);
            }
        };
        let (thanh_cong, loi) = doi::cau_ket_qua_doi(&kh, &k);
        // file ĐÃ đổi: không đọc lại được thư mục thì vẫn báo kết quả đổi
        let sau = nhat_ky::doc_nhat_ky(&thu_muc)
            .and_then(|nk| trang_thai(&thu_muc, &f_kho, gcn, nk))
            .unwrap_or_default();
        let mut ra = Tu::default();
        ra.dat(
            "ket_qua",
            J::Ds(
                k.kq.iter()
                    .map(|(a, b, l)| J::from(vec![a.as_str(), b.as_str(), l.as_str()]))
                    .collect(),
            ),
        );
        ra.dat("nhat_ky", J::from(k.ten_nk.clone()));
        ra.dat("canh_bao", k.canh_bao.as_str());
        ra.dat("thanh_cong", thanh_cong);
        ra.dat("loi", J::from(loi));
        for (khoa, v) in sau {
            ra.dat(&khoa, v);
        }
        let xong = k.kq.iter().filter(|x| x.2.is_empty()).count();
        println!("✅ Đã xử lý {xong} / {} file", k.kq.len());
        ghi_ra(ts, ra)?;
        Ok(0)
    }
}
