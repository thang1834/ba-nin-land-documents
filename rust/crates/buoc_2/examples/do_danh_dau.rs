//! Đo `danh_dau` trên sổ dòng (SoDong) — đầu vào JSON do `ca/do.py` dựng: `{"so": theo_tab, "ts": tham số}` (dạng của `cua.rs`).
//!
//! `do_danh_dau <file.json> [số lượt]`: in thời gian nhỏ nhất / giữa của (1) cả lời gọi qua JSON (`cua::goi_ca`: đổi JSON ↔ cấu trúc,
//! như khi gọi từ Python qua chuỗi JSON) và (2) phần tính: dựng SoDong (nhận dữ liệu, không chép) + danh_dau + danh sách ô đổi + bỏ SoDong.

#![allow(clippy::indexing_slicing)]

use std::time::Instant;

fn giua(mut tg: Vec<f64>) -> (f64, f64) {
    tg.sort_by(f64::total_cmp);
    (tg.first().copied().unwrap_or(0.0), tg.get(tg.len() / 2).copied().unwrap_or(0.0))
}

fn main() {
    let tep = std::env::args().nth(1).unwrap_or_else(|| "do.json".to_string());
    let lan: usize = std::env::args().nth(2).and_then(|x| x.parse().ok()).unwrap_or(5).max(1);
    let Ok(chu) = std::fs::read_to_string(&tep) else {
        eprintln!("không đọc được {tep}");
        std::process::exit(2);
    };
    let Ok(v) = serde_json::from_str::<serde_json::Value>(&chu) else {
        eprintln!("JSON hỏng");
        std::process::exit(2);
    };
    let ca = serde_json::json!(["danh_dau_dong", [v["so"], v["ts"]]]);
    let mut tg = Vec::new();
    let mut tom = String::new();
    for _ in 0..lan {
        let t = Instant::now();
        let kq = buoc_2::cua::goi_ca(&ca);
        tg.push(t.elapsed().as_secs_f64());
        let n = |k: &str| kq["kq"][k].as_array().map_or(0, Vec::len);
        tom = format!(
            "danh_dau {} them {} ghi_chu {} da_co {} khong_co {}",
            n("danh_dau"),
            n("them"),
            n("ghi_chu"),
            n("da_co"),
            n("khong_co")
        );
    }
    println!("{tom}");
    let (a, b) = giua(tg);
    println!("Rust qua JSON: nhỏ nhất {a:.4} giây, giữa {b:.4} giây");
    let (Ok(goc), Ok(ts)) = (buoc_2::cua::theo_tab_tu(&v["so"]), buoc_2::cua::tham_so_tu(&v["ts"])) else {
        eprintln!("đầu vào sai dạng");
        std::process::exit(2);
    };
    let (mut tong, mut dung, mut tinh, mut doi, mut bo) = (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for _ in 0..lan {
        let vao = goc.clone();
        let t = Instant::now();
        let mut so = buoc_2::danh_dau::SoDong::tu(vao);
        let t1 = t.elapsed().as_secs_f64();
        let _ = buoc_2::danh_dau::danh_dau(&mut so, &ts);
        let t2 = t.elapsed().as_secs_f64();
        let o = so.o_doi().0.len();
        let t3 = t.elapsed().as_secs_f64();
        drop(so);
        let t4 = t.elapsed().as_secs_f64();
        std::hint::black_box(o);
        tong.push(t4);
        dung.push(t1);
        tinh.push(t2 - t1);
        doi.push(t3 - t2);
        bo.push(t4 - t3);
    }
    let (a, b) = giua(tong);
    println!("Rust phần tính: nhỏ nhất {a:.4} giây, giữa {b:.4} giây");
    println!(
        "  (giữa: dựng SoDong {:.4}, danh_dau {:.4}, ô đổi {:.4}, bỏ SoDong {:.4})",
        giua(dung).1,
        giua(tinh).1,
        giua(doi).1,
        giua(bo).1
    );
}
