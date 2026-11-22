//! Thử nghiệm (b) kế hoạch Rust: điền mẫu đơn ĐKĐĐ và dựng Thông báo kết quả.
//!
//!   mau-word don <mẫu.docx> <ca.json> <ra.docx>        sửa thẳng XML (ca: mau, d, chu_ky, anh_cccd = đường dẫn ảnh)
//!   mau-word thong-bao <ca.json> <ra.docx>             một thông báo (ca: mau, d, tb)
//!   mau-word gop <ca_ds.json> <ra.docx>                nhiều thông báo, mỗi thông báo một section trang lẻ
//!   mau-word docxrs-nguyen <vào.docx> <ra.docx>        docx-rs mở rồi lưu, không sửa gì
//!   mau-word docxrs-don <mẫu.docx> <ca.json> <ra.docx> docx-rs: thay ô {{…}} từng run
//!   mau-word vong <mẫu.docx> <ra.docx>                 cây XML: đọc rồi ghi lại document.xml, không sửa gì

mod anh;
mod chu;
mod don;
#[allow(dead_code)] // mã chung hai thử nghiệm
#[path = "../../chung/goi.rs"]
mod goi;
mod qua_docx_rs;
mod tai_lieu;
mod thong_bao;
#[allow(dead_code)] // mã chung hai thử nghiệm
#[path = "../../chung/xml.rs"]
mod xml;

use chu::Don;
use serde_json::Value;
use std::time::Instant;
use xml::Kq;

fn ca(tep: &str) -> Kq<Value> {
    Ok(serde_json::from_str(&std::fs::read_to_string(tep)?)?)
}

fn muc(v: &Value) -> Kq<(String, Don, Don)> {
    let o = |k: &str| v.get(k).and_then(Value::as_object).cloned();
    Ok((
        v.get("mau")
            .and_then(Value::as_str)
            .ok_or("ca thiếu mau")?
            .to_string(),
        o("d").ok_or("ca thiếu d")?,
        o("tb").unwrap_or_default(),
    ))
}

fn anh_cua(v: &Value, k: &str) -> Kq<Vec<Vec<u8>>> {
    let mut ra = vec![];
    match v.get(k) {
        Some(Value::String(p)) => ra.push(std::fs::read(p)?),
        Some(Value::Array(a)) => {
            for p in a.iter().filter_map(Value::as_str) {
                ra.push(std::fs::read(p)?);
            }
        }
        _ => {}
    }
    Ok(ra)
}

fn chay(ts: &[String]) -> Kq<()> {
    let ts: Vec<&str> = ts.iter().map(String::as_str).collect();
    let t = Instant::now();
    match ts[..] {
        ["don", mau, tep, ra] => {
            let v = ca(tep)?;
            let (m, d, _) = muc(&v)?;
            let ky = anh_cua(&v, "chu_ky")?;
            let kq = don::tao_don(
                &std::fs::read(mau)?,
                &m,
                &d,
                ky.first().map(Vec::as_slice),
                &anh_cua(&v, "anh_cccd")?,
            )?;
            std::fs::write(ra, kq)?;
        }
        ["thong-bao", tep, ra] => {
            let (m, d, tb) = muc(&ca(tep)?)?;
            std::fs::write(ra, thong_bao::tao(&m, &d, &tb)?)?;
        }
        ["gop", tep, ra] => {
            let v = ca(tep)?;
            let ds = v
                .as_array()
                .ok_or("cần danh sách ca")?
                .iter()
                .map(muc)
                .collect::<Kq<Vec<_>>>()?;
            std::fs::write(ra, thong_bao::gop(&ds)?)?;
        }
        ["docxrs-nguyen", vao, ra] => {
            std::fs::write(ra, qua_docx_rs::nguyen(&std::fs::read(vao)?)?)?;
        }
        ["docxrs-don", mau, tep, ra] => {
            let (_, d, _) = muc(&ca(tep)?)?;
            std::fs::write(ra, qua_docx_rs::don(&std::fs::read(mau)?, &d)?)?;
        }
        ["vong", vao, ra] => {
            std::fs::write(ra, tai_lieu::TaiLieu::doc(&std::fs::read(vao)?)?.ghi()?)?;
        }
        _ => return Err("xem cách chạy ở đầu src/main.rs".into()),
    }
    println!("{:.4}", t.elapsed().as_secs_f64());
    Ok(())
}

fn main() {
    let ts: Vec<String> = std::env::args().skip(1).collect();
    if let Err(e) = chay(&ts) {
        eprintln!("✗ {e}");
        std::process::exit(1);
    }
}
