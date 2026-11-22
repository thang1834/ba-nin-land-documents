//! Thử nghiệm (a) kế hoạch Rust: điền mẫu báo cáo Bước 5 (BIEU 01).
//!
//!   mau-excel xml   <mẫu.xlsx> <ca.json> <ra.xlsx>    sửa thẳng XML
//!   mau-excel umya  <mẫu.xlsx> <ca.json> <ra.xlsx>    umya-spreadsheet
//!   mau-excel umya-nguyen <mẫu.xlsx> <ra.xlsx>        umya mở rồi lưu, không sửa gì
//!   mau-excel dich  <công thức.json> <lệch>           dời công thức (so openpyxl Translator)

mod cong_thuc;
mod du_lieu;
#[allow(dead_code)] // mã chung hai thử nghiệm
#[path = "../../chung/goi.rs"]
mod goi;
mod qua_umya;
mod sua_xml;
#[allow(dead_code)] // mã chung hai thử nghiệm
#[path = "../../chung/xml.rs"]
mod xml;

use std::time::Instant;

fn chay(ts: &[String]) -> xml::Kq<()> {
    let ts: Vec<&str> = ts.iter().map(String::as_str).collect();
    match ts[..] {
        [cach @ ("xml" | "umya"), mau, ca, ra] => {
            let ca = du_lieu::Ca::doc(&std::fs::read_to_string(ca)?)?;
            let t = Instant::now();
            let b = std::fs::read(mau)?;
            let kq = if cach == "xml" {
                sua_xml::dien(&b, &ca)?
            } else {
                qua_umya::dien(&b, &ca)?
            };
            std::fs::write(ra, kq)?;
            println!("{:.3}", t.elapsed().as_secs_f64());
        }
        ["umya-nguyen", mau, ra] => {
            let t = Instant::now();
            std::fs::write(ra, qua_umya::nguyen(&std::fs::read(mau)?)?)?;
            println!("{:.3}", t.elapsed().as_secs_f64());
        }
        ["dich", tep, lech] => {
            let ds: Vec<String> = serde_json::from_str(&std::fs::read_to_string(tep)?)?;
            let lech: i64 = lech.parse()?;
            let ra: Vec<String> = ds.iter().map(|f| cong_thuc::dich(f, lech)).collect();
            println!("{}", serde_json::to_string(&ra)?);
        }
        _ => return Err("xem cách chạy ở đầu src/main.rs".into()),
    }
    Ok(())
}

fn main() {
    let ts: Vec<String> = std::env::args().skip(1).collect();
    if let Err(e) = chay(&ts) {
        eprintln!("✗ {e}");
        std::process::exit(1);
    }
}
