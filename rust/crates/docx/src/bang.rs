//! Bảng: ô của từng hàng như python-docx thấy (gộp ngang / dọc), dựng bảng mới.

use loi::{Kq, Loi};

use crate::khong_chac;
use crate::xml::{Nut, The};

/// Số cột gộp nhiều nhất (Word: 63 cột): `row.cells` lặp ô theo số này, số bậy trong file là hết bộ nhớ.
const GOP_TOI_DA: usize = 1000;

/// Số nguyên ở w:val của thẻ con (`int()` của python-docx); không có → `md`.
fn so_o(cha: Option<&The>, ten: &str, md: usize) -> Kq<usize> {
    match cha.and_then(|t| t.con_dau(ten)) {
        None => Ok(md),
        Some(t) => t
            .lay("w:val")
            .and_then(|v| v.parse().ok())
            .filter(|n| *n <= GOP_TOI_DA)
            .ok_or(Loi::KhongChac("số ô gộp lạ")),
    }
}

fn gop_ngang(tc: &The) -> Kq<usize> {
    so_o(tc.con_dau("w:tcPr"), "w:gridSpan", 1)
}

/// Vị trí (hàng, ô) — chỉ số trong `con` của bảng và của hàng.
pub type O = (usize, usize);

/// Các ô của mọi hàng theo `row.cells`: ô gộp ngang lặp lại theo số cột, ô gộp dọc tiếp theo là ô gốc ở trên.
pub fn cac_o(tbl: &The) -> Kq<Vec<Vec<O>>> {
    // (cột đầu, số cột, ô gốc) của từng ô hàng trước
    let mut tren: Vec<(usize, usize, O)> = Vec::new();
    let mut ra = Vec::new();
    for (i, n) in tbl.con.iter().enumerate() {
        let Nut::The(tr) = n else { continue };
        if tr.ten != "w:tr" {
            continue;
        }
        let mut cot = so_o(tr.con_dau("w:trPr"), "w:gridBefore", 0)?;
        let (mut hang, mut day) = (Vec::new(), Vec::new());
        for (j, n) in tr.con.iter().enumerate() {
            let Nut::The(tc) = n else { continue };
            if tc.ten != "w:tc" {
                continue;
            }
            let rong = gop_ngang(tc)?;
            let doc = tc.con_dau("w:tcPr").and_then(|p| p.con_dau("w:vMerge"));
            let tiep = doc.is_some_and(|v| matches!(v.lay("w:val"), None | Some("continue")));
            let goc = if tiep {
                // ô gộp dọc: số lần lặp theo ô gốc như python-docx
                match tren.iter().find(|x| x.0 == cot) {
                    Some(x) => (x.1, x.2),
                    None => return khong_chac("ô gộp dọc không có ô ở trên"),
                }
            } else {
                (rong, (i, j))
            };
            hang.extend(std::iter::repeat_n(goc.1, goc.0));
            day.push((cot, goc.0, goc.1));
            cot += rong;
        }
        ra.push(hang);
        tren = day;
    }
    Ok(ra)
}

/// Ô ở vị trí `o`.
pub fn o_tai(tbl: &The, o: O) -> Option<&The> {
    let Some(Nut::The(tr)) = tbl.con.get(o.0) else { return None };
    match tr.con.get(o.1) {
        Some(Nut::The(tc)) => Some(tc),
        _ => None,
    }
}

pub fn o_tai_mut(tbl: &mut The, o: O) -> Option<&mut The> {
    tbl.o(o.0)?.o(o.1)
}

/// Khung bảng: tblPr + lưới cột (twip).
pub fn bang(kieu: Option<&str>, co_dinh: bool, cot: &[i64]) -> The {
    let mut pr = The::moi("w:tblPr");
    if let Some(k) = kieu {
        pr.them(The::voi("w:tblStyle", &[("w:val", k)]));
    }
    pr.them(The::voi("w:tblW", &[("w:type", "auto"), ("w:w", "0")]));
    if co_dinh {
        pr.them(The::voi("w:tblLayout", &[("w:type", "fixed")]));
    }
    pr.them(The::voi(
        "w:tblLook",
        &[
            ("w:firstColumn", "1"),
            ("w:firstRow", "1"),
            ("w:lastColumn", "0"),
            ("w:lastRow", "0"),
            ("w:noHBand", "0"),
            ("w:noVBand", "1"),
            ("w:val", "04A0"),
        ],
    ));
    let luoi = cot.iter().map(|c| The::voi("w:gridCol", &[("w:w", &c.to_string())])).collect();
    The::gom("w:tbl", vec![pr, The::gom("w:tblGrid", luoi)])
}

pub fn o(rong: i64, them_pr: Vec<The>, doan: Vec<The>) -> The {
    let mut pr = vec![The::voi("w:tcW", &[("w:type", "dxa"), ("w:w", &rong.to_string())])];
    pr.extend(them_pr);
    let mut con = vec![The::gom("w:tcPr", pr)];
    con.extend(doan);
    The::gom("w:tc", con)
}

pub fn hang(tr_pr: Option<&str>, o: Vec<The>) -> The {
    let mut con: Vec<The> = tr_pr.map(|t| The::gom("w:trPr", vec![The::moi(t)])).into_iter().collect();
    con.extend(o);
    The::gom("w:tr", con)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::xml;

    #[test]
    fn o_gop_ngang_gop_doc() {
        let t = xml::doc(
            "<w:tbl><w:tblPr/><w:tr><w:tc/><w:tc><w:tcPr><w:gridSpan w:val=\"2\"/><w:vMerge w:val=\"restart\"/></w:tcPr></w:tc></w:tr>\
             <w:tr><w:trPr/><w:tc/><w:tc><w:tcPr><w:gridSpan w:val=\"2\"/><w:vMerge/></w:tcPr></w:tc></w:tr>\
             <w:tr><w:tc/><w:tc><w:tcPr><w:gridSpan w:val=\"2\"/><w:vMerge w:val=\"continue\"/></w:tcPr></w:tc></w:tr></w:tbl>"
                .as_bytes(),
        )
        .unwrap();
        assert_eq!(
            cac_o(&t).unwrap(),
            vec![
                vec![(1, 0), (1, 1), (1, 1)],
                vec![(2, 1), (1, 1), (1, 1)],
                vec![(3, 0), (1, 1), (1, 1)]
            ]
        );
        let la = xml::doc(b"<w:tbl><w:tr><w:tc><w:tcPr><w:vMerge/></w:tcPr></w:tc></w:tr></w:tbl>").unwrap();
        assert!(cac_o(&la).is_err());
        for n in ["1001", "4000000000", "18446744073709551615"] {
            let la = format!("<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val=\"{n}\"/></w:tcPr></w:tc></w:tr></w:tbl>");
            assert!(cac_o(&xml::doc(la.as_bytes()).unwrap()).is_err());
        }
    }
}
