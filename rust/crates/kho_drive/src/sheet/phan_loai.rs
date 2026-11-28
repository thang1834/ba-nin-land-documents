//! Sheet "Danh sách phân loại — <xã>[ — <TDP | phiên>]" (`trung_tam/phan_loai_sheet.py`): file Bước 1 của phiên phủ quy chủ đang áp +
//! hồ sơ của sổ theo dõi. Phủ bằng chính crate `phu_phan_loai` (bản Python mặc định cũng gọi nhị phân của nó trên máy chủ).

use cau_hinh::json::{J, Tu, ghi};
use google::NguonToken;
use google::drive::Drive;
use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};

use super::{Ban, LoiSheet, dong_bo_chung, loi_csdl};
use crate::kho::{Kho, la_sha};
use crate::muc_luc::{khoa_pl, ten_pl_pub};

const PHIEN_BAN: i64 = 2;
const DA_MO_NGAY: i64 = 7;
const TAB: &str = "THEO DÕI";
const HO_SO_GCN: &str = "Hồ sơ GCN/GT";
const DON_DKDD: &str = "Đơn ĐKĐĐ";
/// `ban_do.COT_QUY_CHU`
const COT_QUY_CHU: [&str; 3] = ["Tên chủ", "Ghi chú", "Thông tin chủ"];
const NGOAI_DS: &str = "Ngoài danh sách phân loại";

fn nhuong(ly_do: &str) -> LoiSheet {
    LoiSheet::Nhuong(ly_do.into())
}

/// dict giữ thứ tự chèn.
type Bang = Vec<(String, J)>;

fn lay<'a>(b: &'a Bang, k: &str) -> Option<&'a J> {
    b.iter().find(|(x, _)| x == k).map(|(_, v)| v)
}

fn dat(b: &mut Bang, k: &str, v: J) {
    match b.iter_mut().find(|(x, _)| x == k) {
        Some(x) => x.1 = v,
        None => b.push((k.to_string(), v)),
    }
}

/// `str(x or '')`
fn chu_hoac(v: Option<&J>) -> String {
    match v {
        Some(x) if x.co() => x.str(),
        _ => String::new(),
    }
}

fn tu(v: &J) -> Result<Bang, LoiSheet> {
    match v {
        J::Tu(t) => Ok(t.0.clone()),
        _ => Err(nhuong("quy chủ không phải dict")),
    }
}

/// `ban_do._luc_cot`
fn luc_cot(d: &Bang, cot: &str) -> Result<String, LoiSheet> {
    let luc = match lay(d, "luc") {
        Some(J::Tu(t)) => t.0.iter().find(|(k, _)| k == cot).map(|(_, v)| v.clone()),
        Some(x) if x.co() => return Err(nhuong("luc dạng lạ")),
        _ => None,
    };
    Ok(match luc.filter(J::co) {
        Some(v) => v.str(),
        None => chu_hoac(lay(d, "Thời điểm")),
    })
}

/// `ban_do.ghep_quy_chu`
fn ghep(tu_may: &[(String, J)], tren_may_chu: &[(String, J)], ngoai: bool) -> Result<Vec<(String, Bang)>, LoiSheet> {
    let la = |d: &Bang| (lay(d, "Sheet").and_then(J::chu) == Some(NGOAI_DS)) == ngoai;
    let mut out: Vec<(String, Bang)> = Vec::new();
    for (ma, d) in tu_may {
        let d = tu(d)?;
        if la(&d) {
            match out.iter_mut().find(|(x, _)| x == ma) {
                Some(x) => x.1 = d,
                None => out.push((ma.clone(), d)),
            }
        }
    }
    for (ma, g) in tren_may_chu {
        let g = tu(g)?;
        if !la(&g) {
            continue;
        }
        let i = out.iter().position(|(x, _)| x == ma);
        let r = i.map(|i| out[i].1.clone());
        let mut cac_lay = Vec::new();
        for c in COT_QUY_CHU {
            if lay(&g, c).is_none() {
                continue;
            }
            let lay_c = match &r {
                None => true,
                Some(r) => lay(r, c).is_none() || luc_cot(&g, c)? >= luc_cot(r, c)?,
            };
            if lay_c {
                cac_lay.push(c);
            }
        }
        if cac_lay.is_empty() {
            continue;
        }
        let mut r = match r.filter(|r| !r.is_empty()) {
            Some(r) => r,
            None => vec![
                ("TDP".to_string(), lay(&g, "TDP").cloned().unwrap_or(J::Chu(String::new()))),
                ("Phiên".to_string(), lay(&g, "Phiên").cloned().unwrap_or(J::Chu(String::new()))),
            ],
        };
        let mut luc: Bang = match lay(&r, "luc") {
            Some(J::Tu(t)) => t.0.clone(),
            Some(x) if x.co() => return Err(nhuong("luc dạng lạ")),
            _ => Vec::new(),
        };
        let mut lon = chu_hoac(lay(&r, "Thời điểm"));
        for c in &cac_lay {
            let l = luc_cot(&g, c)?;
            if let Some(v) = lay(&g, c).cloned() {
                dat(&mut r, c, v);
            }
            if l > lon {
                lon = l.clone();
            }
            dat(&mut luc, c, J::Chu(l));
        }
        dat(&mut r, "luc", J::Tu(Tu(luc)));
        dat(&mut r, "Thời điểm", J::Chu(lon));
        match i {
            Some(i) => out[i].1 = r,
            None => out.push((ma.clone(), r)),
        }
    }
    Ok(out)
}

/// `gon`: {cột quy chủ: str, 'Thời điểm': str}
fn gon(d: &Bang) -> Bang {
    let mut out: Bang = COT_QUY_CHU
        .iter()
        .filter(|c| lay(d, c).is_some())
        .map(|c| (c.to_string(), J::Chu(chu_hoac(lay(d, c)))))
        .collect();
    out.push(("Thời điểm".into(), J::Chu(chu_hoac(lay(d, "Thời điểm")))));
    out
}

async fn bang_jsonb(kn: &mut PgConnection, sql: &'static str, db: i64) -> Result<Vec<(String, J)>, LoiSheet> {
    let mut out: Vec<(String, J)> = Vec::new();
    for r in sqlx::query(sql).bind(db).fetch_all(&mut *kn).await.map_err(loi_csdl)? {
        let ma: String = r.try_get(0).map_err(loi_csdl)?;
        let v = cau_hinh::json::doc(&r.try_get::<String, _>(1).map_err(loi_csdl)?).map_err(|_| nhuong("JSON quy chủ lạ"))?;
        match out.iter_mut().find(|(x, _)| *x == ma) {
            Some(x) => x.1 = v,
            None => out.push((ma, v)),
        }
    }
    Ok(out)
}

/// `quy_chu(phien, db_id, tdp)` → (can, ngoai)
async fn quy_chu(kn: &mut PgConnection, db: i64, tdp: &str) -> Result<(Bang, Bang), LoiSheet> {
    let qt = bang_jsonb(kn, "SELECT ma_to_thua, gia_tri::text FROM quy_chu_thua WHERE dia_ban_id = $1", db).await?;
    let qs = bang_jsonb(kn, "SELECT ma_to_thua, gia_tri::text FROM quy_chu_sua WHERE dia_ban_id = $1", db).await?;
    let k = if tdp.is_empty() { String::new() } else { loi::chu::chuan_tdp(tdp) };
    let mut can: Bang = Vec::new();
    for (ma, d) in ghep(&qt, &qs, false)? {
        let t = lay(&d, "TDP");
        let khop = k.is_empty()
            || !t.is_some_and(J::co)
            || match t.and_then(J::chu) {
                Some(t) => loi::chu::chuan_tdp(t) == k,
                None => return Err(nhuong("TDP không phải chữ")),
            };
        if khop {
            can.push((ma, J::Tu(Tu(gon(&d)))));
        }
    }
    let ngoai = ghep(&qt, &qs, true)?.into_iter().map(|(ma, d)| (ma, J::Tu(Tu(gon(&d))))).collect();
    Ok((can, ngoai))
}

/// `ho_so(phien, db_id)`
async fn ho_so(kn: &mut PgConnection, db: i64) -> Result<Bang, LoiSheet> {
    let mut out: Bang = Vec::new();
    for r in sqlx::query(
        "SELECT ma_to_thua, gia_tri ->> $3, gia_tri ->> $4, jsonb_typeof(gia_tri -> $3), jsonb_typeof(gia_tri -> $4) FROM theo_doi_thua
          WHERE dia_ban_id = $1 AND tab = $2 AND (da_nop_gcn OR da_nop_don)",
    )
    .bind(db)
    .bind(TAB)
    .bind(HO_SO_GCN)
    .bind(DON_DKDD)
    .fetch_all(&mut *kn)
    .await
    .map_err(loi_csdl)?
    {
        let ma: String = r.try_get(0).map_err(loi_csdl)?;
        let mut cac: Vec<String> = Vec::new();
        for i in [1, 2] {
            let kieu: Option<String> = r.try_get(i + 2).map_err(loi_csdl)?;
            if !matches!(kieu.as_deref(), None | Some("string" | "null")) {
                return Err(nhuong("mã hồ sơ không phải chữ"));
            }
            let v: Option<String> = r.try_get(i).map_err(loi_csdl)?;
            let v = loi::py::cat(v.as_deref().unwrap_or_default()).to_string();
            if !v.is_empty() && !cac.contains(&v) {
                cac.push(v);
            }
        }
        dat(&mut out, &ma, J::Chu(cac.join("; ")));
    }
    Ok(out)
}

/// dict lồng nhau với khóa xếp (`sort_keys=True`).
fn xep(v: &J) -> J {
    match v {
        J::Tu(t) => {
            let mut ds: Vec<(String, J)> = t.0.iter().map(|(k, v)| (k.clone(), xep(v))).collect();
            ds.sort_by(|a, b| a.0.cmp(&b.0));
            ds.dedup_by(|a, b| a.0 == b.0);
            J::Tu(Tu(ds))
        }
        J::Ds(d) => J::Ds(d.iter().map(xep).collect()),
        x => x.clone(),
    }
}

fn dau(sha256: &str, can: &Bang, ngoai: &Bang, hs: &Bang) -> String {
    let goc = J::Ds(vec![
        J::Nguyen(PHIEN_BAN),
        J::Chu(sha256.to_string()),
        xep(&J::Tu(Tu(can.clone()))),
        xep(&J::Tu(Tu(ngoai.clone()))),
        xep(&J::Tu(Tu(hs.clone()))),
    ]);
    Sha256::digest(ghi(&goc, None, false).as_bytes())
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

struct BanPl<'a> {
    kn: &'a mut PgConnection,
    kho: &'a Kho,
    db: i64,
    dot: String,
    sha256: String,
    du_lieu: Option<(Bang, Bang, Bang)>,
}

impl Ban for BanPl<'_> {
    async fn dau(&mut self) -> Result<String, LoiSheet> {
        let tdp: Option<String> = sqlx::query_scalar("SELECT tdp FROM phan_loai_thua WHERE dia_ban_id = $1 AND phien = $2 LIMIT 1")
            .bind(self.db)
            .bind(&self.dot)
            .fetch_optional(&mut *self.kn)
            .await
            .map_err(loi_csdl)?
            .flatten();
        let (can, ngoai) = quy_chu(self.kn, self.db, tdp.as_deref().unwrap_or_default()).await?;
        let hs = ho_so(self.kn, self.db).await?;
        let d = dau(&self.sha256, &can, &ngoai, &hs);
        self.du_lieu = Some((can, ngoai, hs));
        Ok(d)
    }

    async fn dung(&mut self) -> Result<Vec<u8>, LoiSheet> {
        let Some((can, ngoai, hs)) = &self.du_lieu else {
            return Err(nhuong("chưa tính dấu"));
        };
        if !la_sha(&self.sha256) {
            return Err(nhuong("sha256 lạ"));
        }
        let b = std::fs::read(self.kho.duong(&self.sha256)).map_err(|_| nhuong("file Bước 1 không có trên đĩa (đã rời bộ đệm)"))?;
        let qc = J::Tu(Tu(vec![
            ("can".into(), J::Tu(Tu(can.clone()))),
            ("ngoai".into(), J::Tu(Tu(ngoai.clone()))),
            ("ho_so".into(), J::Tu(Tu(hs.clone()))),
        ]));
        let qc = phu_phan_loai::QuyChu::doc(ghi(&qc, None, false).as_bytes()).map_err(|_| nhuong("quy chủ phủ không đọc được"))?;
        phu_phan_loai::phu(&b, &qc)
            .map(|(x, _)| x)
            .map_err(|_| nhuong("phủ danh sách phân loại bằng Rust hỏng — bản Python lùi về phan_loai_phu"))
    }
}

/// `phan_loai_sheet.chay_mot_luot` → [((id địa bàn, phiên), id Sheet | None)].
pub async fn chay<T: NguonToken>(db_url: &str, dr: &Drive<T>, kho: &Kho) -> Result<Vec<((i64, String), Option<String>)>, String> {
    let mut kn = crate::csdl::ket_noi(db_url).await?;
    let mut ds: Vec<(i64, String)> = Vec::new();
    for r in sqlx::query(
        "SELECT DISTINCT dia_ban_id::bigint, phien FROM phan_loai_thua
          UNION SELECT dia_ban_id::bigint, phien FROM phan_loai_da_mo WHERE luc > clock_timestamp() - make_interval(days => $1)",
    )
    .bind(DA_MO_NGAY as i32)
    .fetch_all(&mut kn)
    .await
    .map_err(|_| "đọc danh sách phiên hỏng".to_string())?
    {
        let db: i64 = r.try_get(0).map_err(|_| "dạng lạ".to_string())?;
        let p: Option<String> = r.try_get(1).map_err(|_| "dạng lạ".to_string())?;
        if let Some(p) = p.filter(|p| !p.is_empty())
            && !ds.contains(&(db, p.clone()))
        {
            ds.push((db, p));
        }
    }
    ds.sort();
    let mut out = Vec::new();
    for (db, dot) in ds {
        match mot(db_url, &mut kn, dr, kho, db, &dot).await {
            Ok(id) => out.push(((db, dot), id)),
            Err(LoiSheet::Nhuong(l)) => return Err(l),
            Err(LoiSheet::Loi(e)) => {
                eprintln!("Không đưa được danh sách phân loại {dot} của địa bàn {db} lên Google Sheet: {e}");
                out.push(((db, dot), None));
            }
        }
    }
    Ok(out)
}

async fn mot<T: NguonToken>(
    db_url: &str,
    kn: &mut PgConnection,
    dr: &Drive<T>,
    kho: &Kho,
    db: i64,
    dot: &str,
) -> Result<Option<String>, LoiSheet> {
    let ten_xa: Option<String> = sqlx::query_scalar("SELECT ten_xa FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *kn)
        .await
        .map_err(loi_csdl)?;
    let duong = format!("dot/{dot}/phan_loai/{}", cau_hinh::duong_dan::PHAN_LOAI_FILE);
    let sha: Option<String> = sqlx::query_scalar(
        "SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2 LIMIT 1",
    )
    .bind(db)
    .bind(&duong)
    .fetch_optional(&mut *kn)
    .await
    .map_err(loi_csdl)?;
    let (Some(ten_xa), Some(sha)) = (ten_xa, sha) else {
        return Ok(None);
    };
    dong_bo(db_url, kn, dr, kho, db, &ten_xa, dot, sha).await.map(Some)
}

/// `phan_loai_sheet.dong_bo` (cũng là nút Mở danh sách phân loại): Sheet của phiên `dot` mang đúng file `sha256` (tệp trong kho tệp) phủ
/// quy chủ hiện có → id Sheet. Đã đúng thì không dựng, không tải lại. File không còn trên đĩa / phủ hỏng / dữ liệu dạng lạ: nhường.
#[allow(clippy::too_many_arguments)]
pub async fn dong_bo<T: NguonToken>(
    db_url: &str,
    kn: &mut PgConnection,
    dr: &Drive<T>,
    kho: &Kho,
    db: i64,
    ten_xa: &str,
    dot: &str,
    sha: String,
) -> Result<String, LoiSheet> {
    // cac_tdp: {phiên: TDP} (dict từ câu SQL không xếp — trùng phiên thì dòng sau thắng như bản Python)
    let mut tdp: Vec<(String, Option<String>)> = Vec::new();
    for r in sqlx::query("SELECT DISTINCT phien, tdp FROM phan_loai_thua WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *kn)
        .await
        .map_err(loi_csdl)?
    {
        let p: Option<String> = r.try_get(0).map_err(loi_csdl)?;
        let t: Option<String> = r.try_get(1).map_err(loi_csdl)?;
        if let Some(p) = p.filter(|p| !p.is_empty()) {
            match tdp.iter_mut().find(|(x, _)| *x == p) {
                Some(x) => x.1 = t,
                None => tdp.push((p, t)),
            }
        }
    }
    let ten_sheet = ten_pl_pub(ten_xa, dot, &tdp);
    let khoa = khoa_pl(dot);
    let mut ban = BanPl {
        kn,
        kho,
        db,
        dot: dot.to_string(),
        sha256: sha,
        du_lieu: None,
    };
    dong_bo_chung(db_url, dr, &khoa, db, ten_xa, &ten_sheet, &mut ban).await
}

#[cfg(test)]
mod tests {
    use super::*;

    fn j(s: &str) -> J {
        cau_hinh::json::doc(s).unwrap_or_default()
    }

    #[test]
    fn ghep_quy_chu_theo_cot_va_luc() {
        let tu_may = vec![
            (
                "1_1".to_string(),
                j(r#"{"TDP": "A", "Tên chủ": "An", "Thời điểm": "2026-11-01 10:00"}"#),
            ),
            (
                "1_2".to_string(),
                j(r#"{"Sheet": "Ngoài danh sách phân loại", "Tên chủ": "Ngoài"}"#),
            ),
        ];
        let sua = vec![
            (
                "1_1".to_string(),
                j(r#"{"Tên chủ": "Bình", "luc": {"Tên chủ": "2026-11-02 09:00"}}"#),
            ),
            (
                "1_3".to_string(),
                j(r#"{"TDP": "B", "Ghi chú": "x", "luc": {"Ghi chú": "2026-11-03 09:00"}}"#),
            ),
        ];
        let can = ghep(&tu_may, &sua, false).unwrap_or_default();
        assert_eq!(can.len(), 2);
        assert_eq!(lay(&can[0].1, "Tên chủ"), Some(&J::Chu("Bình".into())));
        assert_eq!(lay(&can[0].1, "Thời điểm"), Some(&J::Chu("2026-11-02 09:00".into())));
        assert_eq!(
            gon(&can[1].1),
            vec![
                ("Ghi chú".to_string(), J::Chu("x".into())),
                ("Thời điểm".to_string(), J::Chu("2026-11-03 09:00".into()))
            ]
        );
        assert_eq!(ghep(&tu_may, &sua, true).unwrap_or_default().len(), 1);
    }
}
