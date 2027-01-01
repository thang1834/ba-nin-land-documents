//! Sheet "Sổ theo dõi theo thôn — <xã>" (`trung_tam/so_theo_doi_sheet.py` + `theo_doi_thon.PhanThon`): tab Tổng hợp + mỗi thôn một tab
//! thửa còn thiếu. Dấu (`dau`) và nội dung xlsx (`dung_xlsx`) như bản Python — cùng ô, kiểu chữ đậm / nền / dạng số, khóa khung, lọc,
//! độ rộng cột.

use std::collections::HashMap;

use cau_hinh::json::{J, Tu, ghi};
use google::NguonToken;
use google::drive::Drive;
use loi::thon::{Nhom, ThonCu, thon_cu_theo_thon_moi, thon_cua_thua, thon_theo_to};
use loi::to::chuan_to;
use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};
use xlsx::{Doi, GiaTri, Phong, So, chu_cot};

use super::{Ban, LoiSheet, dong_bo_chung, loi_csdl};

pub const KHOA_DIA_BAN: &str = "banin_so_theo_doi";
/// 2: cột thôn của tab Tổng hợp theo cấp xã (28/11/2026)
const PHIEN_BAN: i64 = 2;
const TAB: &str = "THEO DÕI";
const TAB_TONG: &str = "Tổng hợp";
const COT_TONG: [&str; 5] = ["Số thửa", "Đã thu hồ sơ GCN/GT", "Đã nộp đơn ĐKĐĐ", "Còn thiếu", "Tỷ lệ xong"];
const COT_THUA: [&str; 14] = [
    "Mã tờ-thửa",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Xã 3 cấp",
    "Thôn cũ",
    "Tờ chung với",
    "Loại đất",
    "Diện tích",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Lý do chưa thu",
    "Ghi chú",
];
const COT_SO: [&str; 5] = [
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Diện tích",
];
const COT_TO: &str = "Số tờ bản đồ";
const COT_TO3: &str = "Số tờ bản đồ (3 cấp)";

fn rong(c: &str) -> f64 {
    match c {
        "Mã tờ-thửa" => 12.0,
        "Xã 3 cấp" => 16.0,
        "Thôn cũ" | "Tờ chung với" => 18.0,
        "Loại đất" => 16.0,
        "Thông tin chủ" | "Địa chỉ thửa đất chi tiết" => 40.0,
        "Lý do chưa thu" => 24.0,
        "Ghi chú" => 30.0,
        _ => 11.0,
    }
}

/// `so_theo_doi_sheet.ten_sheet`: tên Sheet lúc tạo mới theo cấp (#1677) — phường "Sổ theo dõi theo TDP — …",
/// đặc khu "… theo thôn / TDP — …", xã / chưa biết cấp "… theo thôn — …". Sheet đã có giữ tên.
pub fn ten(ten_xa: &str, cap_xa: &str) -> String {
    format!("Sổ theo dõi theo {} — {ten_xa}", loi::thon::chu_thon(cap_xa))
}

/// Nhãn của Sheet theo cấp (#1677): (tiêu đề tab Tổng hợp, dòng ghi chú, dòng cả xã / cả phường / cả đặc khu,
/// nhóm chưa gán) — như `so_theo_doi_sheet.dung_xlsx` + `theo_doi_thon.chua_gan` của bản Python.
fn nhan(cap_xa: &str, ten_xa: &str, bay_gio: &str) -> (String, String, String, String) {
    let t = loi::thon::chu_thon(cap_xa);
    let ca = loi::thon::chu_ca_xa(cap_xa);
    let ca_dau = format!(
        "{}{}",
        ca.chars().next().unwrap().to_uppercase(),
        &ca[ca.chars().next().unwrap().len_utf8()..]
    );
    (
        format!("SỔ THEO DÕI THEO {} — {}", t.to_uppercase(), ten_xa.to_uppercase()),
        format!(
            "Cập nhật lúc {bay_gio}. Còn thiếu = chưa thu hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ. Thửa ở tờ chung của nhiều {t} được tính cho mọi {t} có tờ đó."
        ),
        format!("{ca_dau} (mỗi thửa một lần)"),
        format!("Chưa gán {t}"),
    )
}

fn nhuong(ly_do: &str) -> LoiSheet {
    LoiSheet::Nhuong(ly_do.into())
}

fn xl<T>(k: xlsx::Kq<T>) -> Result<T, LoiSheet> {
    k.map_err(|_| nhuong("dựng xlsx hỏng"))
}

// ------------------------------------------------------------------------------------------------------------ thôn
/// Một dòng bảng thon: (tên, thứ tự, to_ban_do JSON, thon_cu {thôn cũ: [tờ]} giữ thứ tự).
struct DongThon {
    ten: String,
    thu_tu: i64,
    to_ban_do: J,
    thon_cu: Vec<(String, J)>,
}

/// `{x['ten']: x['to'] for x in value}` (dạng danh sách), hay object cũ.
fn doc_thon_cu(s: &str) -> Result<Vec<(String, J)>, LoiSheet> {
    let j = cau_hinh::json::doc(s).map_err(|_| nhuong("thon_cu dạng lạ"))?;
    let mut out: Vec<(String, J)> = Vec::new();
    let mut dat = |k: String, v: J| match out.iter_mut().find(|(x, _)| *x == k) {
        Some(x) => x.1 = v,
        None => out.push((k, v)),
    };
    match &j {
        J::Ds(ds) => {
            for x in ds {
                let (Some(t), Some(to)) = (x.lay("ten").and_then(J::chu), x.lay("to")) else {
                    return Err(nhuong("thon_cu dạng lạ"));
                };
                dat(t.to_string(), to.clone());
            }
        }
        J::Tu(t) => {
            for (k, v) in &t.0 {
                dat(k.clone(), v.clone());
            }
        }
        J::Rong => {}
        _ => return Err(nhuong("thon_cu dạng lạ")),
    }
    Ok(out)
}

async fn doc_thon(kn: &mut PgConnection, db: i64) -> Result<Vec<DongThon>, LoiSheet> {
    let mut out = Vec::new();
    for r in sqlx::query("SELECT ten, thu_tu::bigint, to_ban_do::text, thon_cu::text FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db)
        .fetch_all(&mut *kn)
        .await
        .map_err(loi_csdl)?
    {
        out.push(DongThon {
            ten: r.try_get(0).map_err(loi_csdl)?,
            thu_tu: r.try_get(1).map_err(loi_csdl)?,
            to_ban_do: cau_hinh::json::doc(&r.try_get::<String, _>(2).map_err(loi_csdl)?).map_err(|_| nhuong("to_ban_do dạng lạ"))?,
            thon_cu: doc_thon_cu(&r.try_get::<String, _>(3).map_err(loi_csdl)?)?,
        });
    }
    Ok(out)
}

/// Danh sách tờ đã chuẩn (`[x for x in map(chuan_to, v or []) if x]`).
fn cac_to(v: &J) -> Result<Vec<String>, LoiSheet> {
    match v {
        J::Rong => Ok(Vec::new()),
        J::Ds(ds) => Ok(ds.iter().map(|x| chuan_to(&x.str())).filter(|x| !x.is_empty()).collect()),
        _ if !v.co() => Ok(Vec::new()),
        _ => Err(nhuong("danh sách tờ dạng lạ")),
    }
}

/// dict[str, V] giữ thứ tự chèn: gán lại khóa cũ giữ chỗ cũ.
fn dat<V>(ds: &mut Vec<(String, V)>, k: String, v: V) {
    match ds.iter_mut().find(|(x, _)| *x == k) {
        Some(x) => x.1 = v,
        None => ds.push((k, v)),
    }
}

/// `theo_doi_thon.PhanThon`
struct PhanThon {
    chua_gan: String,
    to_thon: Nhom,
    thon_cu: ThonCu,
    cua: Nhom,
    noi: Nhom,
    nho: HashMap<(String, String, bool), Nhom>,
}

impl PhanThon {
    fn moi(ds: &[DongThon], cap_xa: &str) -> Result<Self, LoiSheet> {
        let mut to: Nhom = Vec::new();
        for t in ds {
            let mut v: Vec<String> = Vec::new();
            for x in cac_to(&t.to_ban_do)? {
                if !v.contains(&x) {
                    v.push(x);
                }
            }
            dat(&mut to, t.ten.clone(), v);
        }
        let to_thon: Nhom = to.into_iter().filter(|(_, v)| !v.is_empty()).collect();
        let mut thon_cu: ThonCu = Vec::new();
        for t in ds.iter().filter(|t| !t.thon_cu.is_empty()) {
            let mut cu: Nhom = Vec::new();
            for (c, v) in &t.thon_cu {
                dat(&mut cu, c.clone(), cac_to(v)?);
            }
            dat(&mut thon_cu, t.ten.clone(), cu);
        }
        let cua = thon_theo_to(&to_thon);
        let ten_thon: Vec<String> = to_thon.iter().map(|(t, _)| t.clone()).collect();
        let noi = thon_cu_theo_thon_moi(&ten_thon, &thon_cu);
        Ok(PhanThon {
            chua_gan: format!("Chưa gán {}", loi::thon::chu_thon(cap_xa)),
            to_thon,
            thon_cu,
            cua,
            noi,
            nho: HashMap::new(),
        })
    }

    fn co(&self, theo_cu: bool) -> bool {
        if theo_cu { !self.noi.is_empty() } else { !self.to_thon.is_empty() }
    }

    fn ten_nhom(&self, theo_cu: bool) -> Vec<String> {
        if !theo_cu {
            return self.to_thon.iter().map(|(t, _)| t.clone()).collect();
        }
        let mut out: Vec<String> = Vec::new();
        for (th, _) in &self.to_thon {
            if let Some((_, cu)) = self.thon_cu.iter().find(|(t, _)| t == th) {
                for (c, _) in cu {
                    if !out.contains(c) {
                        out.push(c.clone());
                    }
                }
            }
        }
        out
    }

    fn nhom(&mut self, to: &str, to3: &str, theo_cu: bool) -> Result<Nhom, LoiSheet> {
        let k = (to.to_string(), to3.to_string(), theo_cu);
        if let Some(n) = self.nho.get(&k) {
            return Ok(n.clone());
        }
        let cac = self
            .cua
            .iter()
            .find(|(t, _)| *t == chuan_to(to))
            .map(|(_, v)| v.clone())
            .unwrap_or_default();
        let mut n = thon_cua_thua(&cac, &chuan_to(to3), &self.thon_cu, &self.noi, theo_cu).map_err(|_| nhuong("chia thôn dạng lạ"))?;
        if n.is_empty() {
            n = vec![(self.chua_gan_cua(theo_cu).to_string(), cac)];
        }
        self.nho.insert(k, n.clone());
        Ok(n)
    }

    /// [(tên, tổng, gcn, đơn, thiếu)]
    fn dem(&mut self, hang: &[(String, String, bool, bool)], theo_cu: bool) -> Result<Vec<(String, [i64; 4])>, LoiSheet> {
        let mut dem: Vec<(String, [i64; 4])> = self.ten_nhom(theo_cu).into_iter().map(|t| (t, [0; 4])).collect();
        for (to, to3, gcn, don) in hang {
            for (t, _) in self.nhom(to, to3, theo_cu)? {
                let i = match dem.iter().position(|(x, _)| *x == t) {
                    Some(i) => i,
                    None => {
                        dem.push((t, [0; 4]));
                        dem.len() - 1
                    }
                };
                let x = &mut dem[i].1;
                x[0] += 1;
                x[1] += i64::from(*gcn);
                x[2] += i64::from(*don);
                x[3] += i64::from(!gcn && !don);
            }
        }
        let cg = self.chua_gan_cua(theo_cu);
        let (mut thuong, cuoi): (Vec<_>, Vec<_>) = dem.into_iter().partition(|(t, _)| t != cg);
        thuong.extend(cuoi);
        Ok(thuong)
    }
}

impl PhanThon {
    /// `theo_doi_thon.chua_gan`: thôn cũ giữ "Chưa gán thôn cũ"; còn lại theo cấp — "Chưa gán thôn" / "Chưa gán TDP" /
    /// "Chưa gán thôn / TDP" (#1677).
    fn chua_gan_cua(&self, theo_cu: bool) -> &str {
        if theo_cu { buoc_1::tach::CHUA_GAN_THON_CU } else { &self.chua_gan }
    }
}

// ------------------------------------------------------------------------------------------------------------ dấu
/// `str(datetime)` của psycopg (giờ theo múi phiên — csdl::ket_noi đặt): to_char rồi bỏ phần giây lẻ khi bằng 0.
/// `dau`; `cap_xa`: cấp xã của địa bàn (`cap_dia_ban.cap_xa`) — luôn vào dấu: chữ của Sheet theo cấp, khai / đổi cấp thì dựng lại.
async fn dau(kn: &mut PgConnection, db: i64, ten_xa: &str, cap_xa: &str) -> Result<String, LoiSheet> {
    let r = sqlx::query(
        "SELECT count(*)::bigint, max(id)::bigint, to_char(max(sua_luc), 'YYYY-MM-DD HH24:MI:SS.USTZH:TZM'),
                coalesce(sum(phien_ban), 0)::bigint FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2",
    )
    .bind(db)
    .bind(TAB)
    .fetch_one(&mut *kn)
    .await
    .map_err(loi_csdl)?;
    let so = |i: usize| -> Result<String, LoiSheet> {
        Ok(r.try_get::<Option<i64>, _>(i)
            .map_err(loi_csdl)?
            .map_or_else(|| "None".to_string(), |x| x.to_string()))
    };
    let gio = r
        .try_get::<Option<String>, _>(2)
        .map_err(loi_csdl)?
        .map_or_else(|| "None".to_string(), |g| g.replacen(".000000", "", 1));
    let thon = doc_thon(kn, db).await?;
    let thon_j: Vec<J> = thon
        .into_iter()
        .map(|t| J::Ds(vec![J::Chu(t.ten), J::Nguyen(t.thu_tu), t.to_ban_do, J::Tu(Tu(t.thon_cu))]))
        .collect();
    let goc = J::Ds(vec![
        J::Nguyen(PHIEN_BAN),
        J::Chu(ten_xa.to_string()),
        J::Ds(vec![J::Chu(so(0)?), J::Chu(so(1)?), J::Chu(gio), J::Chu(so(3)?)]),
        J::Ds(thon_j),
        J::Chu(cap_xa.to_string()),
    ]);
    Ok(Sha256::digest(ghi(&goc, None, false).as_bytes())
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect())
}

// ------------------------------------------------------------------------------------------------------------ xlsx
/// `_so`: ô tờ / thửa / diện tích ghi thành số; '047', chữ → giữ chữ.
fn o_so(v: Option<&str>) -> Result<Option<GiaTri>, LoiSheet> {
    let s = loi::py::cat(v.unwrap_or_default());
    let ascii = {
        let b = s.strip_prefix('-').unwrap_or(s);
        let (n, le) = b.split_once('.').map_or((b, None), |(n, l)| (n, Some(l)));
        !n.is_empty()
            && n.bytes().all(|c| c.is_ascii_digit())
            && (n == "0" || !n.starts_with('0'))
            && le.is_none_or(|l| !l.is_empty() && l.bytes().all(|c| c.is_ascii_digit()))
    };
    if !ascii {
        if s.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
            return Err(nhuong("số dạng lạ"));
        }
        return o_chu(Some(s));
    }
    if s.contains('.') {
        s.parse::<f64>().map(|x| Some(GiaTri::Thuc(x))).map_err(|_| nhuong("số lạ"))
    } else {
        s.parse::<i128>()
            .ok()
            .filter(|x| i64::try_from(*x).is_ok())
            .map(|x| Some(GiaTri::Nguyen(x)))
            .ok_or_else(|| nhuong("số quá lớn"))
    }
}

/// `str(v or '') or None` gán vào ô qua `excel_io.dong_chu`: chữ "=…" của sổ là ô chữ, không thành công thức trên Sheet.
fn o_chu(v: Option<&str>) -> Result<Option<GiaTri>, LoiSheet> {
    match v.filter(|s| !s.is_empty()) {
        None => Ok(None),
        Some(s) => xl(GiaTri::chu_thuan(s)).map(Some),
    }
}

/// `_khoa_xep`
type KhoaSo = (u8, i128, String);

fn khoa_so(v: Option<&str>) -> Result<KhoaSo, LoiSheet> {
    let s = loi::py::cat(v.unwrap_or_default());
    if loi::py::isdigit(s) {
        return match s.parse::<i128>() {
            Ok(n) if s.is_ascii() => Ok((0, n, String::new())),
            _ => Err(nhuong("số dạng lạ")),
        };
    }
    Ok((1, 0, s.to_string()))
}

/// `_ten_tab`
fn ten_tab(t: &str, da_dung: &mut Vec<String>) -> String {
    let thay: String = t.chars().map(|c| if "[]:*?/\\".contains(c) { '_' } else { c }).collect();
    let mut goc: String = loi::py::cat(&thay).chars().take(31).collect();
    if goc.is_empty() {
        goc = "Thôn".into();
    }
    let (mut ten_t, mut i) = (goc.clone(), 2);
    while da_dung.contains(&loi::py::casefold(&ten_t)) {
        let hau = format!(" ({i})");
        ten_t = format!("{}{hau}", goc.chars().take(31 - hau.chars().count()).collect::<String>());
        i += 1;
    }
    da_dung.push(loi::py::casefold(&ten_t));
    ten_t
}

fn dam() -> Phong {
    Phong {
        dam: true,
        ..Phong::default()
    }
}

struct Ghi<'a> {
    so: So<'a>,
}

impl Ghi<'_> {
    fn dat(&mut self, tab: usize, h: u32, c: u32, v: Option<GiaTri>) -> Result<(), LoiSheet> {
        if let Some(v) = v {
            let (sh, k) = xl(self.so.sua(tab))?;
            xl(sh.dat(k, h, c, v))?;
        }
        Ok(())
    }

    fn kieu(&mut self, tab: usize, h: u32, c: u32, d: &Doi) -> Result<(), LoiSheet> {
        let (sh, k) = xl(self.so.sua(tab))?;
        xl(sh.doi_kieu(k, h, c, d))
    }
}

/// `dung_xlsx`; `bay_gio` = "HH:MM dd/mm/YYYY" giờ Việt Nam.
async fn dung_xlsx(kn: &mut PgConnection, db: i64, ten_xa: &str, cap_xa: &str, bay_gio: &str) -> Result<Vec<u8>, LoiSheet> {
    let thon = doc_thon(kn, db).await?;
    let mut pt = PhanThon::moi(&thon, cap_xa)?;
    let mut hang: Vec<(String, String, bool, bool)> = Vec::new();
    for r in
        sqlx::query("SELECT gia_tri ->> $3, gia_tri ->> $4, da_nop_gcn, da_nop_don FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2")
            .bind(db)
            .bind(TAB)
            .bind(COT_TO)
            .bind(COT_TO3)
            .fetch_all(&mut *kn)
            .await
            .map_err(loi_csdl)?
    {
        hang.push((
            r.try_get::<Option<String>, _>(0).map_err(loi_csdl)?.unwrap_or_default(),
            r.try_get::<Option<String>, _>(1).map_err(loi_csdl)?.unwrap_or_default(),
            r.try_get(2).map_err(loi_csdl)?,
            r.try_get(3).map_err(loi_csdl)?,
        ));
    }
    let chon: Vec<String> = (0..COT_THUA.len()).map(|i| format!("gia_tri ->> ${}", i + 3)).collect();
    let sql = format!(
        "SELECT {} FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2 AND da_nop_gcn IS false AND da_nop_don IS false
          ORDER BY thu_tu, id",
        chon.join(", ")
    );
    // câu ghép từ hằng (chỉ số tham số), giá trị đi qua bind
    let mut q = sqlx::query(sqlx::AssertSqlSafe(sql)).bind(db).bind(TAB);
    for c in COT_THUA {
        q = q.bind(c);
    }
    let mut ds: Vec<Vec<Option<String>>> = Vec::new();
    for r in q.fetch_all(&mut *kn).await.map_err(loi_csdl)? {
        ds.push(
            (0..COT_THUA.len())
                .map(|i| r.try_get::<Option<String>, _>(i))
                .collect::<Result<_, _>>()
                .map_err(loi_csdl)?,
        );
    }

    let mut g = Ghi {
        so: xl(So::moi(TAB_TONG))?,
    };
    let mut h: u32 = 1;
    let (tieu_de, ghi_chu, ca_xa_ten, chua_gan_ten) = nhan(cap_xa, ten_xa, bay_gio);
    g.dat(0, 1, 1, Some(xl(GiaTri::tu_chu(&tieu_de))?))?;
    g.kieu(
        0,
        1,
        1,
        &Doi::default().phong(Phong {
            co: Some("13"),
            dam: true,
            ..Phong::default()
        }),
    )?;
    h += 1;
    g.dat(0, h, 1, Some(xl(GiaTri::tu_chu(&ghi_chu))?))?;
    let bang =
        |g: &mut Ghi, h: &mut u32, tieu_de: &str, nhom: &[(String, [i64; 4])], ca_xa: Option<(String, [i64; 4])>| -> Result<(), LoiSheet> {
            *h += 2; // dòng trống, rồi dòng tiêu đề
            g.dat(0, *h, 1, Some(xl(GiaTri::tu_chu(tieu_de))?))?;
            for (i, c) in COT_TONG.iter().enumerate() {
                g.dat(0, *h, i as u32 + 2, Some(xl(GiaTri::tu_chu(c))?))?;
            }
            for c in 1..=6 {
                g.kieu(0, *h, c, &Doi::default().phong(dam()).nen("EEEEEE"))?;
            }
            let co_ca_xa = ca_xa.is_some();
            for (t, x) in nhom.iter().cloned().chain(ca_xa) {
                *h += 1;
                g.dat(0, *h, 1, Some(xl(GiaTri::chu_thuan(&t))?))?; // tên thôn do quản trị viên đặt: `dong_chu`
                for (i, v) in [x[0], x[1], x[2], x[3]].into_iter().enumerate() {
                    g.dat(0, *h, i as u32 + 2, Some(GiaTri::Nguyen(i128::from(v))))?;
                }
                let ty_le = (x[0] != 0).then(|| (x[0] - x[3]) as f64 / x[0] as f64);
                g.dat(0, *h, 6, ty_le.map(GiaTri::Thuc))?;
                g.kieu(0, *h, 6, &Doi::default().dang_so("0.0%"))?;
            }
            if co_ca_xa {
                for c in 1..=6 {
                    g.kieu(0, *h, c, &Doi::default().phong(dam()))?;
                }
            }
            Ok(())
        };
    let tong = hang.len() as i64;
    let gcn = hang.iter().filter(|x| x.2).count() as i64;
    let don = hang.iter().filter(|x| x.3).count() as i64;
    let thieu = hang.iter().filter(|x| !x.2 && !x.3).count() as i64;
    let ca_xa = (ca_xa_ten, [tong, gcn, don, thieu]);
    let theo_thon = if pt.co(false) { pt.dem(&hang, false)? } else { Vec::new() };
    let cot_thon = match cap_xa {
        "Xã" => "Thôn",
        "Phường" => "TDP",
        _ => "Thôn / TDP",
    };
    bang(&mut g, &mut h, cot_thon, &theo_thon, Some(ca_xa))?;
    if pt.co(true) {
        let cu = pt.dem(&hang, true)?;
        bang(&mut g, &mut h, "Thôn cũ", &cu, None)?;
    }
    {
        let (sh, _) = xl(g.so.sua(0))?;
        sh.rong_cot(1, 30.0);
        for i in 2..2 + COT_TONG.len() as u32 {
            sh.rong_cot(i, 18.0);
        }
    }

    // mỗi thôn một tab: thửa còn thiếu của thôn đó
    let mut phan: Vec<(String, Vec<Vec<Option<String>>>)> = theo_thon.iter().map(|(t, _)| (t.clone(), Vec::new())).collect();
    let i_to = 1; // COT_THUA[1] = COT_TO
    let i_to3 = 3;
    for d in &ds {
        let nhom = if pt.co(false) {
            pt.nhom(
                d[i_to].as_deref().unwrap_or_default(),
                d[i_to3].as_deref().unwrap_or_default(),
                false,
            )?
        } else {
            vec![(chua_gan_ten.clone(), Vec::new())]
        };
        for (t, kem) in &nhom {
            let mut dong = d.clone();
            dong[6] = Some(kem.join(", "));
            dong[7] = Some(
                nhom.iter()
                    .map(|(x, _)| x.as_str())
                    .filter(|x| x != t)
                    .collect::<Vec<_>>()
                    .join(", "),
            );
            match phan.iter_mut().find(|(x, _)| x == t) {
                Some(p) => p.1.push(dong),
                None => phan.push((t.clone(), vec![dong])),
            }
        }
    }
    let mut da_dung = vec![loi::py::casefold(TAB_TONG)];
    let cuoi_cot = chu_cot(1 + COT_THUA.len() as u32);
    for (t, dong) in phan {
        if dong.is_empty() && t == chua_gan_ten {
            continue;
        }
        let tab = xl(g.so.them_sheet(&ten_tab(&t, &mut da_dung), None))?;
        g.dat(tab, 1, 1, Some(xl(GiaTri::tu_chu("STT"))?))?;
        for (i, c) in COT_THUA.iter().enumerate() {
            g.dat(tab, 1, i as u32 + 2, Some(xl(GiaTri::tu_chu(c))?))?;
        }
        for c in 1..=(1 + COT_THUA.len() as u32) {
            g.kieu(
                tab,
                1,
                c,
                &Doi::default().phong(dam()).nen("EEEEEE").canh(None, Some("center"), true),
            )?;
        }
        let mut xep: Vec<(KhoaSo, KhoaSo, String, Vec<Option<String>>)> = Vec::new();
        for d in dong {
            xep.push((
                khoa_so(d[1].as_deref())?,
                khoa_so(d[2].as_deref())?,
                d[0].clone().filter(|s| !s.is_empty()).unwrap_or_default(),
                d,
            ));
        }
        xep.sort_by(|a, b| (&a.0, &a.1, &a.2).cmp(&(&b.0, &b.1, &b.2)));
        let mut h = 1u32;
        for (i, (_, _, _, d)) in xep.into_iter().enumerate() {
            h += 1;
            g.dat(tab, h, 1, Some(GiaTri::Nguyen(i as i128 + 1)))?;
            for (j, c) in COT_THUA.iter().enumerate() {
                let v = if COT_SO.contains(c) {
                    o_so(d[j].as_deref())?
                } else {
                    o_chu(d[j].as_deref())?
                };
                g.dat(tab, h, j as u32 + 2, v)?;
            }
        }
        let (sh, _) = xl(g.so.sua(tab))?;
        xl(sh.khoa_khung("C2"))?;
        sh.loc(&format!("A1:{cuoi_cot}{}", h.max(1)));
        sh.rong_cot(1, 6.0);
        for (i, c) in COT_THUA.iter().enumerate() {
            sh.rong_cot(i as u32 + 2, rong(c));
        }
    }
    g.so.tinh_lai_mac_dinh();
    xl(g.so.xong())
}

// ------------------------------------------------------------------------------------------------------------ lượt
struct BanSo<'a> {
    kn: &'a mut PgConnection,
    db: i64,
    ten_xa: String,
    cap_xa: &'static str,
    bay_gio: String,
}

impl Ban for BanSo<'_> {
    async fn dau(&mut self) -> Result<String, LoiSheet> {
        dau(self.kn, self.db, &self.ten_xa, self.cap_xa).await
    }

    async fn dung(&mut self) -> Result<Vec<u8>, LoiSheet> {
        dung_xlsx(self.kn, self.db, &self.ten_xa, self.cap_xa, &self.bay_gio).await
    }
}

/// `so_theo_doi_sheet.chay_mot_luot`: mọi địa bàn có sổ và ĐÃ có Sheet. Lỗi của một địa bàn ghi nhật ký, địa bàn sau vẫn làm; nhường thì
/// dừng cả lượt.
pub async fn chay<T: NguonToken>(db_url: &str, dr: &Drive<T>, bay_gio: &str) -> Result<Vec<(i64, Option<String>)>, String> {
    let mut kn = crate::csdl::ket_noi(db_url).await?;
    let ds: Vec<i64> = sqlx::query_scalar("SELECT DISTINCT dia_ban_id::bigint FROM theo_doi_thua ORDER BY 1")
        .fetch_all(&mut kn)
        .await
        .map_err(|_| "đọc danh sách địa bàn hỏng".to_string())?;
    let mut out = Vec::new();
    for db in ds {
        match mot(db_url, &mut kn, dr, db, bay_gio).await {
            Ok(id) => out.push((db, id)),
            Err(LoiSheet::Nhuong(l)) => return Err(l),
            Err(LoiSheet::Loi(e)) => {
                eprintln!("Không đưa được Sổ theo dõi theo thôn của địa bàn {db} lên Google Sheet: {e}");
                out.push((db, None));
            }
        }
    }
    Ok(out)
}

async fn mot<T: NguonToken>(
    db_url: &str,
    kn: &mut PgConnection,
    dr: &Drive<T>,
    db: i64,
    bay_gio: &str,
) -> Result<Option<String>, LoiSheet> {
    if !super::co_sheet(db_url, dr, KHOA_DIA_BAN, db).await? {
        return Ok(None);
    }
    let (ten_xa, cap_xa) = match xa_cua(kn, db).await? {
        Some((t, c)) => (Some(t), c),
        None => (None, cau_hinh::khai_bao::cap_dau("", &cau_hinh::khai_bao::CAP_XA)),
    };
    let co_so = co_so(kn, db).await?;
    let Some(ten_xa) = ten_xa.filter(|_| co_so) else {
        return Ok(None);
    };
    dong_bo(db_url, kn, dr, db, &ten_xa, cap_xa, bay_gio).await.map(Some)
}

/// (tên xã, cấp xã) của địa bàn — cấp như `cap_dia_ban.cap_xa`: Địa chỉ 2 cấp của địa bàn → bảng có sẵn (config.ADDRESS_2_LEVEL: chỉ Xã Cẩm
/// Lý) → ''. Không có địa bàn → None.
pub async fn xa_cua(kn: &mut PgConnection, db: i64) -> Result<Option<(String, &'static str)>, LoiSheet> {
    let r = sqlx::query(
        "SELECT ten_xa, ma, coalesce(jsonb_typeof(cau_hinh -> 'dia_chi_2_cap') = 'object', false),
                cau_hinh -> 'dia_chi_2_cap' ->> 'xa_moi' FROM dia_ban WHERE id = $1",
    )
    .bind(db)
    .fetch_optional(&mut *kn)
    .await
    .map_err(loi_csdl)?;
    let Some(r) = r else { return Ok(None) };
    let (ma, co_dc): (String, bool) = (r.try_get(1).map_err(loi_csdl)?, r.try_get(2).map_err(loi_csdl)?);
    let xa: Option<String> = r.try_get(3).map_err(loi_csdl)?;
    let xa_moi = match (co_dc, xa) {
        (true, x) => x.unwrap_or_default(),
        (false, _) if ma == "bac_ninh/cam_ly" => "Xã Cẩm Lý".to_string(),
        _ => String::new(),
    };
    let ten_xa: String = r.try_get(0).map_err(loi_csdl)?;
    Ok(Some((ten_xa, cau_hinh::khai_bao::cap_dau(&xa_moi, &cau_hinh::khai_bao::CAP_XA))))
}

/// `so_theo_doi_sheet.co_so`: địa bàn có dòng nào ở sheet THEO DÕI của sổ không.
pub async fn co_so(kn: &mut PgConnection, db: i64) -> Result<bool, LoiSheet> {
    Ok(
        sqlx::query("SELECT id FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2 LIMIT 1")
            .bind(db)
            .bind(TAB)
            .fetch_optional(&mut *kn)
            .await
            .map_err(loi_csdl)?
            .is_some(),
    )
}

/// `so_theo_doi_sheet.dong_bo` (cũng là nút Mở trên Google Sheets): Sheet của địa bàn mang đúng sổ hiện có — dựng + tải lên khi dấu đổi,
/// chưa có thì tạo → id Sheet. Nhãn theo cấp như bản Python (#1677): phường TDP / Cả phường, đặc khu thôn / TDP / Cả đặc khu.
pub async fn dong_bo<T: NguonToken>(
    db_url: &str,
    kn: &mut PgConnection,
    dr: &Drive<T>,
    db: i64,
    ten_xa: &str,
    cap_xa: &'static str,
    bay_gio: &str,
) -> Result<String, LoiSheet> {
    let ten_sheet = ten(ten_xa, cap_xa);
    let mut ban = BanSo {
        kn,
        db,
        ten_xa: ten_xa.to_string(),
        cap_xa,
        bay_gio: bay_gio.to_string(),
    };
    dong_bo_chung(db_url, dr, KHOA_DIA_BAN, db, ten_xa, &ten_sheet, &mut ban).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ten_tab_nhu_python() {
        let mut d = vec![loi::py::casefold(TAB_TONG)];
        assert_eq!(ten_tab("Thôn [A]/B", &mut d), "Thôn _A__B");
        assert_eq!(ten_tab("tổng hợp", &mut d), "tổng hợp (2)");
        assert_eq!(ten_tab("  ", &mut d), "Thôn");
        assert_eq!(ten_tab(&"x".repeat(40), &mut d).chars().count(), 31);
        assert_eq!(ten_tab(&"x".repeat(40), &mut d), format!("{} (2)", "x".repeat(27)));
    }

    /// #1677: nhãn Sheet theo cấp như bản Python — xã / chưa biết giữ chữ cũ, phường TDP / Cả phường,
    /// đặc khu thôn / TDP / Cả đặc khu (không còn nhường Python).
    #[test]
    fn nhan_theo_cap_nhu_python() {
        for (cap, ten_sheet, tieu_de, ca, chua_gan) in [
            (
                "Xã",
                "Sổ theo dõi theo thôn — Q",
                "SỔ THEO DÕI THEO THÔN — Q",
                "Cả xã (mỗi thửa một lần)",
                "Chưa gán thôn",
            ),
            (
                "",
                "Sổ theo dõi theo thôn — Q",
                "SỔ THEO DÕI THEO THÔN — Q",
                "Cả xã (mỗi thửa một lần)",
                "Chưa gán thôn",
            ),
            (
                "Phường",
                "Sổ theo dõi theo TDP — Q",
                "SỔ THEO DÕI THEO TDP — Q",
                "Cả phường (mỗi thửa một lần)",
                "Chưa gán TDP",
            ),
            (
                "Đặc khu",
                "Sổ theo dõi theo thôn / TDP — Q",
                "SỔ THEO DÕI THEO THÔN / TDP — Q",
                "Cả đặc khu (mỗi thửa một lần)",
                "Chưa gán thôn / TDP",
            ),
        ] {
            assert_eq!(ten("Q", cap), ten_sheet, "{cap}");
            let (td, ghi_chu, ca_xa, cg) = nhan(cap, "Q", "09:00 01/01/2027");
            assert_eq!((td.as_str(), ca_xa.as_str(), cg.as_str()), (tieu_de, ca, chua_gan), "{cap}");
            assert!(
                ghi_chu.contains(&format!(
                    "nhiều {} được tính cho mọi {}",
                    loi::thon::chu_thon(cap),
                    loi::thon::chu_thon(cap)
                )),
                "{ghi_chu}"
            );
        }
    }

    #[test]
    fn o_so_nhu_python() {
        assert_eq!(o_so(Some("047")).ok().flatten(), Some(GiaTri::Chu("047".into())));
        assert_eq!(o_so(Some(" 12 ")).ok().flatten(), Some(GiaTri::Nguyen(12)));
        assert_eq!(o_so(Some("-1.50")).ok().flatten(), Some(GiaTri::Thuc(-1.5)));
        assert_eq!(o_so(Some("")).ok().flatten(), None);
        assert_eq!(o_so(None).ok().flatten(), None);
        assert!(o_so(Some("٣")).is_err());
    }

    /// Chữ "=…" của sổ (chủ, địa chỉ, ghi chú…) là ô chữ nguyên văn như `excel_io.dong_chu`, không thành công thức trên Sheet.
    #[test]
    fn o_chu_bang_dau_bang_la_chu() {
        for s in ["=IMPORTXML(\"http://x\",\"//a\")", "=1+1", "="] {
            assert_eq!(o_chu(Some(s)).ok().flatten(), Some(GiaTri::Chu(s.into())), "{s}");
            assert_eq!(o_so(Some(s)).ok().flatten(), Some(GiaTri::Chu(s.into())), "{s}");
        }
        assert_eq!(o_chu(Some("Nguyễn Văn Á")).ok().flatten(), Some(GiaTri::Chu("Nguyễn Văn Á".into())));
        assert_eq!(o_chu(Some("")).ok().flatten(), None);
    }
}
