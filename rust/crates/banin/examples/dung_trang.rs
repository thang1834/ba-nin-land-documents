//! Đo: dựng mọi trang của các PDF bằng pdfium (bản Rust của `extract.render_pdf`), in mỗi trang một dòng "tệp\ttrang\trộng\tcao\tsha256 RGB".
//! `cargo run --release -p banin --example dung_trang -- <gốc dự án> <pdf…>`

#[cfg(windows)]
fn main() {
    use sha2::{Digest, Sha256};
    let mut a = std::env::args().skip(1);
    let goc = std::path::PathBuf::from(a.next().unwrap_or_default());
    let Some(tep) = banin::buoc_4::pdf::tim(&goc) else {
        eprintln!("không thấy pdfium");
        std::process::exit(2);
    };
    if let Err(e) = banin::buoc_4::pdf::nap(&tep) {
        eprintln!("{e}");
        std::process::exit(2);
    }
    for f in a {
        let t = std::time::Instant::now();
        match banin::buoc_4::pdf::dung_trang(std::path::Path::new(&f)) {
            Ok(ds) => {
                for (i, x) in ds.iter().enumerate() {
                    let b: String = Sha256::digest(&x.rgb).iter().map(|c| format!("{c:02x}")).collect();
                    println!("{f}	{}	{}	{}	{b}", i + 1, x.w, x.h);
                }
                eprintln!("{f}: {} ms", t.elapsed().as_millis());
            }
            Err(e) => println!("{f}\tloi\t{e:?}"),
        }
    }
}

#[cfg(not(windows))]
fn main() {}
