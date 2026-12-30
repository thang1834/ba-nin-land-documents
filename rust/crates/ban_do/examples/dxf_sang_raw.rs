//! Đọc DXF do MicroStation xuất → dữ liệu thô JSON (như `doc_dgn.read_dxf` + `json.dumps`), cho bộ so rust/so_ban_do.py:
//! `dxf_sang_raw <a.dxf> <a.raw.json> [<b.dxf> <b.raw.json> …]`. In ra mỗi file một dòng "<giây đọc>"; DXF hỏng thì dòng "loi".

use std::io::Write;
use std::time::Instant;

fn main() {
    let ds: Vec<String> = std::env::args().skip(1).collect();
    let mut o = std::io::stdout().lock();
    for cap in ds.chunks(2) {
        let [vao, ra] = cap else { break };
        let t0 = Instant::now();
        let kq = std::fs::read(vao).ok().and_then(|b| ban_do::dxf::doc(&b).ok());
        let giay = t0.elapsed().as_secs_f64();
        let dong = match kq {
            Some(tho) => {
                let chu = cau_hinh::json::ghi(&tho.json(), None, false);
                if std::fs::write(ra, chu).is_ok() {
                    format!("{giay}")
                } else {
                    "loi".to_string()
                }
            }
            None => "loi".to_string(),
        };
        let _ = writeln!(o, "{dong}");
    }
}
