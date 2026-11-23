//! Bộ so ngẫu nhiên: mỗi dòng stdin là một ca JSON `[tên, [tham số…]]`, in một dòng kết quả JSON (`cua::goi_ca`).
//! `python -X utf8 rust/crates/buoc_2/ca/so_ngau_nhien.py` dựng và gọi ví dụ này.

use std::io::{BufRead, Write};

fn main() -> std::io::Result<()> {
    let vao = std::io::stdin().lock();
    let mut ra = std::io::BufWriter::new(std::io::stdout().lock());
    for dong in vao.lines() {
        let dong = dong?;
        if dong.trim().is_empty() {
            continue;
        }
        let kq = match serde_json::from_str::<serde_json::Value>(&dong) {
            Ok(ca) => buoc_2::cua::goi_ca(&ca),
            Err(e) => serde_json::json!({"khong_chac": format!("JSON hỏng: {e}")}),
        };
        writeln!(ra, "{kq}")?;
    }
    ra.flush()
}
