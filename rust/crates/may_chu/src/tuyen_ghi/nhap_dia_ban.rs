//! PUT /api/v1/nhap/dia-ban (routers/nhap.dia_ban): địa bàn + thôn theo file dia_ban.json / thon.json của máy quản trị (`day_len`) — như
//! `quan_tri.ap_dia_ban(…, ai=None, xoa_thua=ghi_de_khai_bao)` (dòng nhật ký them / sua / xoa không người làm) rồi dòng nhật ký `day_len`.
//! Khai báo vừa được MỘT NGƯỜI sửa trên máy chủ (`quan_tri.nguoi_sua_khai_bao`) mà bản gửi lên khác chỗ đó (`quan_tri.khac_khai_bao`) →
//! không ghi, trả `giu_may_chu` {khac, nguoi, luc} — trừ khi `ghi_de_khai_bao`.
//!
//! So sánh như bản Python: `cau_hinh` bằng `==` của Python trên dict đọc từ thân (1 == 1.0 == True — không phải phép so JSONB), thôn cũ kể
//! cả thứ tự khai (`giong_ca_thu_tu`). Nhường Python: lỗi lồng trong thôn (pydantic báo ở loc lồng), số pydantic tự đổi kiểu, thu_tu ngoài
//! cột int, ma_xa có chữ số ngoài ASCII (`\d` của pydantic), hai thôn cùng tên (bản Python thêm thôn thứ hai — lỗi CSDL), cau_hinh có chữ /
//! số bản Rust không ghi trùng Python, cột thôn cũ / cau_hinh trong CSDL dạng lạ.

use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{bang, chu, day_len, ghi_day_len};
use super::quan_tri_dia_ban::{GiaTriDiaBan, ThonMoi, ap_dia_ban};
use super::than::{Chu, Than, mau};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(MAU_MA, r"^[a-z0-9_]+/[a-z0-9_]+$");
mau!(MAU_MA_XA, r"^\d{5}$");

/// quan_tri.KHOA_KHAI_BAO: khóa của cau_hinh sửa được trên máy chủ → nhãn.
const KHOA_KHAI_BAO: [(&str, &str); 2] = [("dia_chi_2_cap", "Địa chỉ 2 cấp"), ("quy_doi_to", "quy đổi tờ")];

/// Một thôn gửi lên (ThonVao).
struct ThonVao {
    ten: String,
    thu_tu: i64,
    to: Vec<String>,
    cu: Vec<(String, Vec<String>)>,
}

fn doc_thon(t: &mut Than, con: Vec<Than>) -> Vec<ThonVao> {
    let mut ra = Vec::with_capacity(con.len());
    for mut c in con {
        let co = c.chu(
            "ten",
            &Chu {
                it: 1,
                nhieu: 200,
                mau: None,
            },
        );
        let ten = c.bat_buoc("ten", co);
        let co = c.so("thu_tu", i64::from(i32::MIN), i64::from(i32::MAX));
        let thu_tu = c.mac_dinh("thu_tu", co, 0);
        let co = c.ds_chu("to_ban_do");
        let to = c.mac_dinh("to_ban_do", co, Vec::new());
        let co = c.tu_dien("thon_cu");
        let cu = c.mac_dinh("thon_cu", co, Vec::new());
        t.nhan_con(c);
        ra.push(ThonVao { ten, thu_tu, to, cu });
    }
    ra
}

/// J của danh sách chữ.
fn ds_j(ds: &[String]) -> J {
    J::Ds(ds.iter().map(|s| J::Chu(s.as_str().into())).collect())
}

/// Cột thôn cũ (JSONB danh sách [{ten, to}]) → dict của ORM (ThonCuGiuThuTu): khóa lặp thì giá trị sau, chỗ của lần đầu.
fn thon_cu_cot(chu: &str) -> Kq<Vec<(String, J)>> {
    let J::Ds(ds) = bj::doc(chu.as_bytes())? else {
        return Err(Loi::Nhuong("thôn cũ trong CSDL không phải danh sách"));
    };
    let mut ra: Vec<(String, J)> = Vec::new();
    for x in ds {
        let (Some(ten), Some(to)) = (x.lay("ten").and_then(J::chu), x.lay("to")) else {
            return Err(Loi::Nhuong("thôn cũ trong CSDL dạng lạ"));
        };
        let to = match to {
            J::Rong => J::Ds(Vec::new()),
            J::Ds(_) => to.clone(),
            _ => return Err(Loi::Nhuong("tờ của thôn cũ trong CSDL dạng lạ")),
        };
        match ra.iter_mut().find(|(k, _)| k == ten) {
            Some(c) => c.1 = to,
            None => ra.push((ten.to_string(), to)),
        }
    }
    Ok(ra)
}

/// quan_tri.khac_khai_bao: bản gửi lên khác khai báo đang có ở đâu → [nhãn].
async fn khac_khai_bao(g: &mut Ghi<'_>, db_id: i64, gt: &GiaTriDiaBan<'_>, cau_hinh: &J, ds: &[ThonVao]) -> Kq<Vec<&'static str>> {
    let r = sqlx::query("SELECT ten_tinh, ten_xa, ma_xa, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(db_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let mut khac = Vec::new();
    if (
        r.try_get::<String, _>("ten_tinh")?.as_str(),
        r.try_get::<String, _>("ten_xa")?.as_str(),
    ) != (gt.ten_tinh, gt.ten_xa)
    {
        khac.push("tên");
    }
    let ma_xa: Option<String> = r.try_get("ma_xa")?;
    if ma_xa.as_deref().filter(|m| !m.is_empty()) != gt.ma_xa.filter(|m| !m.is_empty()) {
        khac.push("mã xã");
    }
    let cu = match r.try_get::<Option<String>, _>("ch")? {
        None => J::Tu(Vec::new()),
        Some(s) => match bj::doc(s.as_bytes())? {
            J::Rong => J::Tu(Vec::new()),
            j @ J::Tu(_) => j,
            _ => return Err(Loi::Nhuong("cau_hinh trong CSDL không phải dict")),
        },
    };
    for (k, nhan) in KHOA_KHAI_BAO {
        let giong = match (cu.lay(k), cau_hinh.lay(k)) {
            (None, None) => true,
            (Some(a), Some(b)) => bang(a, b)?,
            (Some(J::Rong), None) | (None, Some(J::Rong)) => true,
            _ => false,
        };
        if !giong {
            khac.push(nhan);
        }
    }
    let co = sqlx::query("SELECT ten, to_ban_do::text AS to_, thon_cu::text AS cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db_id)
        .fetch_all(&mut *g.kn)
        .await?;
    let mut gui: Vec<&ThonVao> = ds.iter().collect();
    gui.sort_by_key(|t| t.thu_tu); // sorted(…, key=thu_tu): ổn định như Python
    let ten_co: Vec<String> = co.iter().map(|r| r.try_get::<String, _>("ten")).collect::<Result<_, _>>()?;
    if ten_co.iter().map(String::as_str).ne(gui.iter().map(|t| t.ten.as_str())) {
        khac.push("danh sách thôn");
    }
    // theo_ten: tên → thôn gửi (trùng tên: thôn sau thắng — đã nhường trước đó)
    let (mut to_khac, mut cu_khac) = (false, false);
    for (r, ten) in co.iter().zip(&ten_co) {
        let Some(gv) = gui.iter().rev().find(|t| &t.ten == ten) else {
            continue;
        };
        let to = match r.try_get::<Option<String>, _>("to_")? {
            None => J::Ds(Vec::new()),
            Some(s) => match bj::doc(s.as_bytes())? {
                J::Rong => J::Ds(Vec::new()),
                j @ J::Ds(_) => j,
                _ => return Err(Loi::Nhuong("tờ của thôn trong CSDL không phải danh sách")),
            },
        };
        if !bang(&to, &ds_j(&gv.to))? {
            to_khac = true;
        }
        let cot = match r.try_get::<Option<String>, _>("cu")? {
            None => Vec::new(),
            Some(s) => thon_cu_cot(&s)?,
        };
        let giong = cot.len() == gv.cu.len() && {
            let mut g = true;
            for ((ka, va), (kb, vb)) in cot.iter().zip(&gv.cu) {
                if ka != kb || !bang(va, &ds_j(vb))? {
                    g = false;
                    break;
                }
            }
            g
        };
        if !giong {
            cu_khac = true;
        }
    }
    if to_khac {
        khac.push("tờ của thôn");
    }
    if cu_khac {
        khac.push("thôn cũ");
    }
    Ok(khac)
}

pub async fn dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Giu {
        khac: Vec<&'static str>,
        nguoi: String,
        luc: String,
    }
    #[derive(Serialize)]
    struct RaGiu {
        id: i64,
        dia_ban: Option<()>,
        them: [(); 0],
        sua: [(); 0],
        chi_trong_csdl: [(); 0],
        giu_may_chu: Giu,
    }
    #[derive(Serialize)]
    struct Ra {
        id: i64,
        dia_ban: Option<&'static str>,
        them: Vec<String>,
        sua: Vec<String>,
        chi_trong_csdl: Vec<String>,
        #[serde(skip_serializing_if = "Option::is_none")]
        xoa: Option<Vec<String>>,
    }
    #[derive(Serialize)]
    struct TomTat<'a> {
        dia_ban: Option<&'static str>,
        them: &'a [String],
        sua: &'a [String],
        #[serde(skip_serializing_if = "Option::is_none")]
        xoa: Option<&'a [String]>,
    }
    day_len(g).await?;
    let mut t = g.than()?;
    let co = t.chu(
        "ma",
        &Chu {
            it: 0,
            nhieu: 120,
            mau: Some(&MAU_MA),
        },
    );
    let ma = t.bat_buoc("ma", co);
    let co = t.chu("ten_tinh", &chu(1, 200));
    let ten_tinh = t.bat_buoc("ten_tinh", co);
    let co = t.chu("ten_xa", &chu(1, 200));
    let ten_xa = t.bat_buoc("ten_xa", co);
    let co = t.chu(
        "ma_xa",
        &Chu {
            it: 0,
            nhieu: usize::MAX,
            mau: Some(&MAU_MA_XA),
        },
    );
    let ma_xa = Than::hay_rong(co).flatten();
    if ma_xa.as_deref().is_some_and(|m| !m.is_ascii()) {
        t.nhuong_vi("ma_xa có chữ số ngoài ASCII");
    }
    let co = t.dict_py("cau_hinh");
    let cau_hinh = t.mac_dinh("cau_hinh", co, "{}".to_string());
    let co = t.ds_con("thon");
    let con = t.mac_dinh("thon", co, Vec::new());
    let ds = doc_thon(&mut t, con);
    let co = t.co_khong("ghi_de_khai_bao");
    let ghi_de = t.mac_dinh("ghi_de_khai_bao", co, false);
    t.xong()?;
    if ds.iter().enumerate().any(|(i, x)| ds[..i].iter().any(|y| y.ten == x.ten)) {
        return Err(Loi::Nhuong("hai thôn cùng tên (bản Python lỗi CSDL)"));
    }
    let cau_hinh_j = bj::doc(cau_hinh.as_bytes())?;
    let gt = GiaTriDiaBan {
        ma: &ma,
        ten_tinh: &ten_tinh,
        ten_xa: &ten_xa,
        ma_xa: ma_xa.as_deref(),
        cau_hinh: cau_hinh.clone(),
        cau_hinh_py: Some(&cau_hinh_j),
    };
    let cu: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE ma = $1 FOR UPDATE")
        .bind(&ma)
        .fetch_optional(&mut *g.kn)
        .await?;
    if let (Some(id), false) = (cu, ghi_de) {
        // nguoi_sua_khai_bao: lần đổi khai báo gần nhất do một người làm trên máy chủ
        let nk = sqlx::query(concat!(
            "SELECT n.nguoi_dung_id, coalesce(u.email, '') AS email, ",
            sql_gio!("n.luc"),
            " AS luc FROM nhat_ky n LEFT JOIN nguoi_dung u ON u.id = n.nguoi_dung_id
              WHERE n.dia_ban_id = $1 AND n.doi_tuong IN ('dia_ban', 'thon') AND n.hanh_dong IN ('them', 'sua', 'xoa')
              ORDER BY n.id DESC LIMIT 1"
        ))
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
        if let Some(nk) = nk.filter(|r| r.try_get::<Option<i64>, _>("nguoi_dung_id").ok().flatten().is_some()) {
            let khac = khac_khai_bao(g, id, &gt, &cau_hinh_j, &ds).await?;
            if !khac.is_empty() {
                return tra(
                    StatusCode::OK,
                    &RaGiu {
                        id,
                        dia_ban: None,
                        them: [],
                        sua: [],
                        chi_trong_csdl: [],
                        giu_may_chu: Giu {
                            khac,
                            nguoi: nk.try_get("email")?,
                            luc: nk.try_get("luc")?,
                        },
                    },
                );
            }
        }
    }
    let thon: Vec<ThonMoi> = ds
        .into_iter()
        .map(|x| ThonMoi {
            ten: x.ten,
            thu_tu: x.thu_tu,
            to: x.to,
            cu: x.cu,
        })
        .collect();
    let kq = ap_dia_ban(g, &gt, &thon, ghi_de, false).await?;
    let mut con = kq.con;
    con.sort_unstable();
    let (chi_trong_csdl, xoa) = if ghi_de { (Vec::new(), Some(con)) } else { (con, None) };
    ghi_day_len(
        g,
        "dia_ban",
        kq.id,
        &TomTat {
            dia_ban: kq.viec,
            them: &kq.them,
            sua: &kq.sua,
            xoa: xoa.as_deref(),
        },
    )
    .await?;
    tra(
        StatusCode::OK,
        &Ra {
            id: kq.id,
            dia_ban: kq.viec,
            them: kq.them,
            sua: kq.sua,
            chi_trong_csdl,
            xoa,
        },
    )
}
