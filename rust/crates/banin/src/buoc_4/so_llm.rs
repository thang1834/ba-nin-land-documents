//! Số đếm lời gọi model OCR của Bước 4 (kế hoạch cải thiện PC-8 bước một, 28/11/2026 — chỉ đo): khóa `llm` ở JSON hồ sơ, `tong_ket.json`
//! (cộng dồn cả phiên), từng mục `lan_chay`, và dòng `· Model OCR: …` cuối lượt — trùng bản Python (`llm_ocr.ghi_goi` / `cong_dem`,
//! `4_ocr_processor.dong_tong_llm`). Sổ là dict JSON giữ thứ tự khóa như dict của bản Python: `goi`, `loi`, `khong_ro`, `anh`,
//! `token_vao`, `token_ra`, `token_tong`, `token_nho_dem`, `giay`, `theo_model` {mô hình: cùng các khóa}. Không ghi câu lệnh, ảnh hay
//! chữ trả lời; không quy ra tiền.

use cau_hinh::json::{J, Tu as JTu};
use llm_ocr::LoiGoi;
use loi::py::lam_tron;

/// `cong_dem(a, b)`: a += b — số cộng số (float làm tròn 1 chữ số như `round(x, 1)`), dict cộng đệ quy (`theo_model`); b không phải
/// dict, giá trị không phải số / dict thì bỏ qua.
pub fn cong_dem(a: &mut JTu, b: Option<&J>) {
    let Some(J::Tu(b)) = b else { return };
    for (k, v) in &b.0 {
        match v {
            J::Tu(_) => {
                if a.lay(k).is_none() {
                    a.dat(k, J::Tu(JTu::default()));
                }
                if let Some((_, J::Tu(con))) = a.0.iter_mut().find(|(x, _)| x == k) {
                    cong_dem(con, Some(v));
                }
            }
            J::Nguyen(n) => match a.lay(k) {
                None => a.dat(k, J::Nguyen(*n)),
                Some(J::Nguyen(c)) => {
                    let t = c.saturating_add(*n);
                    a.dat(k, J::Nguyen(t));
                }
                Some(J::Thuc(c)) => {
                    let t = lam_tron(c + *n as f64, 1);
                    a.dat(k, J::Thuc(t));
                }
                Some(_) => {}
            },
            J::Thuc(x) => {
                let c = match a.lay(k) {
                    None => 0.0,
                    Some(J::Nguyen(c)) => *c as f64,
                    Some(J::Thuc(c)) => *c,
                    Some(_) => continue,
                };
                a.dat(k, J::Thuc(lam_tron(c + x, 1)));
            }
            _ => {}
        }
    }
}

/// `ghi_goi`: cộng MỘT lời gọi vào sổ — `cong_dem(so, {**dong, 'theo_model': {model: dong}})`.
pub fn ghi_goi(so: &mut JTu, g: &LoiGoi) {
    let t = g.token.unwrap_or([0; 4]);
    let mut dong = JTu::default();
    dong.dat("goi", J::Nguyen(1));
    dong.dat("loi", J::Nguyen(i64::from(g.loi)));
    dong.dat("khong_ro", J::Nguyen(i64::from(g.khong_ro)));
    dong.dat("anh", J::Nguyen(g.anh));
    for (k, v) in ["token_vao", "token_ra", "token_tong", "token_nho_dem"].iter().zip(t) {
        dong.dat(k, J::Nguyen(v));
    }
    dong.dat("giay", J::Thuc(lam_tron(g.giay, 1)));
    let mut theo = JTu::default();
    theo.dat(&g.model, J::Tu(dong.clone()));
    dong.dat("theo_model", J::Tu(theo));
    cong_dem(so, Some(&J::Tu(dong)));
}

/// `f'{x:,}'.replace(',', '.')`
fn nghin(x: i64) -> String {
    let s = x.unsigned_abs().to_string();
    let mut ra = String::new();
    for (i, c) in s.chars().enumerate() {
        if i != 0 && (s.len() - i).is_multiple_of(3) {
            ra.push('.');
        }
        ra.push(c);
    }
    if x < 0 { format!("-{ra}") } else { ra }
}

/// `dong_tong_llm(llm, so_ho_so, trang_llm)`: dòng tổng số đếm lời gọi model của một lượt cho log.
pub fn dong_tong(llm: &JTu, so_ho_so: usize, trang_llm: i64) -> String {
    let so = |k: &str| match llm.lay(k) {
        Some(J::Nguyen(n)) => *n,
        _ => 0,
    };
    let mut token = "không có số token".to_string();
    if so("token_tong") != 0 {
        token = format!("token vào {}", nghin(so("token_vao")));
        if so("token_nho_dem") != 0 {
            token += &format!(" (nhớ đệm {})", nghin(so("token_nho_dem")));
        }
        token += &format!(", ra {}, tổng {}", nghin(so("token_ra")), nghin(so("token_tong")));
        if so_ho_so != 0 {
            // round(tổng / số hồ sơ): làm tròn nửa chẵn
            let tb = lam_tron(so("token_tong") as f64 / so_ho_so as f64, 0);
            token += &format!(" — trung bình {} token/hồ sơ", nghin(tb as i64));
        }
    }
    let mut ra = format!("   · Model OCR: {} lời gọi", nghin(so("goi")));
    if so("loi") != 0 {
        ra += &format!(" ({} lỗi)", nghin(so("loi")));
    }
    ra += &format!(" cho {} trang LLM đọc được; {token}", nghin(trang_llm));
    if so("khong_ro") != 0 {
        ra += &format!(
            "; {} câu trả lời không kèm số token (usage) — tổng trên là mức tối thiểu",
            nghin(so("khong_ro"))
        );
    }
    ra
}

#[cfg(test)]
mod test {
    use super::*;

    fn goi(model: &str, loi: bool, token: Option<[i64; 4]>, giay: f64) -> LoiGoi {
        LoiGoi {
            model: model.into(),
            loi,
            khong_ro: !loi && token.is_none(),
            anh: 1,
            token,
            giay,
        }
    }

    /// Chuỗi JSON như bản Python ghi (`json.dumps(…, ensure_ascii=False)`)
    fn chu(t: &JTu) -> String {
        cau_hinh::json::ghi(&J::Tu(t.clone()), None, false)
    }

    #[test]
    fn so_nhu_ban_python() {
        // như tests/test_llm_so_token.py: hai lời gọi có usage, một thiếu usage, một lỗi
        let mut so = JTu::default();
        ghi_goi(&mut so, &goi("gia", false, Some([1000, 200, 1200, 300]), 0.26));
        ghi_goi(&mut so, &goi("gia", false, Some([1000, 200, 1200, 300]), 0.26));
        ghi_goi(&mut so, &goi("khac", false, None, 0.04));
        ghi_goi(&mut so, &goi("gia", true, None, 1.0));
        assert_eq!(
            chu(&so),
            concat!(
                r#"{"goi": 4, "loi": 1, "khong_ro": 1, "anh": 4, "token_vao": 2000, "token_ra": 400, "token_tong": 2400, "#,
                r#""token_nho_dem": 600, "giay": 1.6, "theo_model": {"gia": {"goi": 3, "loi": 1, "khong_ro": 0, "anh": 3, "#,
                r#""token_vao": 2000, "token_ra": 400, "token_tong": 2400, "token_nho_dem": 600, "giay": 1.6}, "#,
                r#""khac": {"goi": 1, "loi": 0, "khong_ro": 1, "anh": 1, "token_vao": 0, "token_ra": 0, "token_tong": 0, "#,
                r#""token_nho_dem": 0, "giay": 0.0}}}"#
            )
        );
        assert_eq!(
            dong_tong(&so, 3, 4),
            "   · Model OCR: 4 lời gọi (1 lỗi) cho 4 trang LLM đọc được; token vào 2.000 (nhớ đệm 600), ra 400, tổng 2.400 — trung bình 800 \
             token/hồ sơ; 1 câu trả lời không kèm số token (usage) — tổng trên là mức tối thiểu"
        );
        // cộng dồn với khối đọc từ tong_ket.json cũ: khóa cũ trước, số nguyên + số thực, bỏ giá trị không phải số
        let cu = cau_hinh::json::doc(r#"{"llm": {"goi": 1, "giay": 2, "la": "x", "dung": true, "theo_model": {"cu": {"goi": 1}}}}"#);
        let mut gop = JTu::default();
        cong_dem(&mut gop, cu.as_ref().ok().and_then(|j| j.lay("llm")));
        cong_dem(&mut gop, Some(&J::Tu(so.clone())));
        assert!(chu(&gop).starts_with(r#"{"goi": 5, "giay": 3.6, "theo_model": {"cu": {"goi": 1}, "gia": {"goi": 3, "#));
        cong_dem(&mut gop, Some(&J::Chu("x".into())));
        cong_dem(&mut gop, None);
        assert_eq!(gop.lay("goi"), Some(&J::Nguyen(5)));
        // tong_ket.json cũ hỏng kiểu ('theo_model' là số, 'goi' là chữ): bỏ qua đúng phần đó như bản Python (test_cong_dem_bo_qua_phan_hong_kieu)
        let hong = cau_hinh::json::doc(r#"{"goi": 4, "theo_model": 3, "giay": "lâu"}"#);
        let mut gop = JTu::default();
        cong_dem(&mut gop, hong.as_ref().ok());
        cong_dem(&mut gop, Some(&J::Tu(so)));
        assert!(chu(&gop).starts_with(r#"{"goi": 8, "theo_model": 3, "loi": 1, "#), "{}", chu(&gop));
        assert_eq!(gop.lay("giay"), Some(&J::Thuc(1.6)));
    }

    #[test]
    fn dong_tong_cac_dang() {
        let mut so = JTu::default();
        ghi_goi(&mut so, &goi("m", true, None, 0.1));
        ghi_goi(&mut so, &goi("m", true, None, 0.1));
        assert_eq!(
            dong_tong(&so, 1, 0),
            "   · Model OCR: 2 lời gọi (2 lỗi) cho 0 trang LLM đọc được; không có số token"
        );
        let mut so = JTu::default();
        ghi_goi(&mut so, &goi("m", false, Some([1_234_567, 5, 1_234_572, 0]), 0.0));
        // round() của Python: nửa chẵn — 1.234.572 / 8 = 154.321,5 → 154.322; / 16 = 77.160,75 → 77.161
        assert_eq!(
            dong_tong(&so, 8, 1),
            "   · Model OCR: 1 lời gọi cho 1 trang LLM đọc được; token vào 1.234.567, ra 5, tổng 1.234.572 — trung bình 154.322 token/hồ sơ"
        );
        let mut so = JTu::default();
        ghi_goi(&mut so, &goi("m", false, Some([5, 0, 5, 0]), 0.0));
        assert!(dong_tong(&so, 2, 1).ends_with("tổng 5 — trung bình 2 token/hồ sơ")); // 2,5 → 2 (nửa chẵn)
        assert!(dong_tong(&so, 0, 1).ends_with("ra 0, tổng 5"));
        assert_eq!(nghin(0), "0");
        assert_eq!(nghin(999), "999");
        assert_eq!(nghin(1000), "1.000");
    }
}
