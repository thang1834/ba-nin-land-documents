//! Số đo theo tuyến trong `kiem-tra` (PC-1) = `so_do_kiem` của bản Python: ảnh mới nhất đọc từ PostgreSQL (`so_do_meta` +
//! `so_do_tuyen`, cửa ghi mỗi 60 giây), chưa có / không đọc được thì về tệp cũ `/var/lib/banin/so_do.json`
//! (`TRUNG_TAM_SO_DO_TEP` — `trung_tam/quan_sat.SoDo._write_snapshot`), so với ảnh lần trước giữ ở `<THU_MUC_TT>/so_do.json` → lỗi 5xx / 503 của
//! cổng phiên CSDL từ lần kiểm trước vượt ngưỡng thì báo; cộng phần mới vào số của tuần (thứ Hai giờ Việt Nam); sang tuần mới thì gửi
//! ntfy bảng 10 tuyến chậm nhất tuần trước. Cùng kiểm dạng, cùng câu, cùng byte tệp trạng thái với bản Python. Lệnh `tuyen-cham` (in
//! bảng) chỉ có ở bản Python — bản Rust nhường.

use crate::bao;
use crate::gio::{self, Luc};
use crate::json::Gt;
use crate::loi::Kq;
use crate::moi::{self, Moi};
use crate::py;
use crate::sao_luu;

/// = van_hanh.TEP_SO_DO
const TEP_SO_DO: &str = "/var/lib/banin/so_do.json";
/// = van_hanh.SO_DO_NGUONG
const NGUONG: [(&str, u64); 2] = [("SO_DO_5XX", 5), ("SO_DO_TU_CHOI", 1)];
/// = van_hanh.SO_TUYEN_TUAN
const SO_TUYEN_TUAN: usize = 10;
/// = van_hanh.CAU_TRUY_VAN_CHAM
const CAU_TRUY_VAN_CHAM: &str =
    "Truy vấn SQL chậm nhất: GET /api/v1/quan-tri/truy-van-cham (cần pg_stat_statements — docs/quan-tri-may-chu.md mục 4).";

/// [số, 5xx, chậm, tổng ms, lớn nhất ms]
#[derive(Clone, Copy, Default, PartialEq, Debug)]
struct Dong {
    so: i64,
    loi: i64,
    cham: i64,
    tong: f64,
    lon: f64,
}

type Bang = Vec<(String, Dong)>;

/// Ảnh / trạng thái: phần nhận ra tiến trình.
struct Dau {
    pid: i64,
    tu_luc: f64,
    tu_choi: i64,
    tuyen: Bang,
}

struct TrangThai {
    dau: Dau,
    tuan: String,
    cong: Bang,
    tuan_truoc: Option<(String, Bang)>,
}

/// `_la_nguyen`: số nguyên JSON (không phải bool, không phải số thực), ≥ 0.
fn nguyen(g: Option<&Gt>) -> Option<i64> {
    match g? {
        Gt::So(s) if !s.contains(['.', 'e', 'E']) => s.parse::<i64>().ok().filter(|n| *n >= 0),
        _ => None,
    }
}

/// `_la_so` + `float(x)`: số hữu hạn ≥ 0.
fn so(g: Option<&Gt>) -> Option<f64> {
    match g? {
        Gt::So(s) => s.parse::<f64>().ok().filter(|x| x.is_finite() && *x >= 0.0),
        _ => None,
    }
}

/// `_dong_so_do`
fn dong(g: &Gt) -> Option<Dong> {
    let Gt::Mang(v) = g else { return None };
    if v.len() != 5 {
        return None;
    }
    Some(Dong {
        so: nguyen(v.first())?,
        loi: nguyen(v.get(1))?,
        cham: nguyen(v.get(2))?,
        tong: so(v.get(3))?,
        lon: so(v.get(4))?,
    })
}

/// `_bang_so_do`
fn bang(g: Option<&Gt>) -> Option<Bang> {
    let Gt::Doi(ds) = g? else { return None };
    ds.iter().map(|(k, v)| Some((k.clone(), dong(v)?))).collect()
}

/// `_dau_so_do`
fn dau(d: &Gt) -> Option<Dau> {
    if !d.la_doi() {
        return None;
    }
    let pid = nguyen(d.lay("pid"))?;
    let tu_luc = so(d.lay("tu_luc"))?;
    let tu_choi = nguyen(d.lay("tu_choi"))?;
    Some(Dau {
        pid,
        tu_luc,
        tu_choi,
        tuyen: bang(d.lay("tuyen"))?,
    })
}

/// `doc_tt_so_do`
fn doc_tt(moi: &Moi) -> Option<TrangThai> {
    let d = moi::doc_json(&moi.p(moi::THU_MUC_TT).join("so_do.json"))?;
    let dau = dau(&d)?;
    let tuan = d.lay("tuan")?.chu()?.to_string();
    let cong = bang(d.lay("cong"))?;
    let tuan_truoc = d.lay("tuan_truoc").filter(|t| t.la_doi()).and_then(|t| {
        let tuan = t.lay("tuan")?.chu()?.to_string();
        let Gt::Mang(ds) = t.lay("bang")? else { return None };
        let b: Option<Bang> = ds
            .iter()
            .map(|r| {
                let Gt::Mang(r) = r else { return None };
                if r.len() != 6 {
                    return None;
                }
                Some((r[0].chu()?.to_string(), dong(&Gt::Mang(r[1..].to_vec()))?))
            })
            .collect();
        Some((tuan, b?))
    });
    Some(TrangThai {
        dau,
        tuan,
        cong,
        tuan_truoc,
    })
}

/// `doc_so_do` (bản Python): ảnh số đo mới nhất — PostgreSQL trước, tệp cũ (`TEP_SO_DO`) sau khi CSDL chưa có /
/// không đọc được / hàng sai dạng.
fn doc_so_do(moi: &Moi) -> Option<Dau> {
    doc_so_do_psql().or_else(|| moi::doc_json(&moi.p(TEP_SO_DO)).as_ref().and_then(dau))
}

/// `doc_so_do` qua PostgreSQL (`so_do_meta` rồi `so_do_tuyen`, như `_psql` + `_dau_so_do` của bản Python);
/// None khi không đọc được / sai dạng (về tệp cũ).
fn doc_so_do_psql() -> Option<Dau> {
    let meta = sao_luu::psql("SELECT pid, tu_luc, tu_choi FROM so_do_meta WHERE khoa = 'chinh'", sao_luu::CSDL).ok()?;
    let dong = meta.first()?;
    let [pid, tu_luc, tu_choi] = dong.as_slice() else {
        return None;
    };
    let tu_luc: f64 = tu_luc.trim().parse().ok()?;
    let hang = sao_luu::psql(
        &format!(
            "SELECT tuyen, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms FROM so_do_tuyen \
             WHERE tu_luc = {} ORDER BY tong_ms DESC, tuyen ASC",
            py::repr_f64(tu_luc)
        ),
        sao_luu::CSDL,
    )
    .ok()?;
    let mut tuyen = Vec::new();
    for d in &hang {
        let [ten, so, loi, cham, tong, lon] = d.as_slice() else {
            return None;
        };
        tuyen.push((
            ten.clone(),
            Dong {
                so: so.trim().parse().ok()?,
                loi: loi.trim().parse().ok()?,
                cham: cham.trim().parse().ok()?,
                tong: tong.trim().parse().ok()?,
                lon: lon.trim().parse().ok()?,
            },
        ));
    }
    dau(&Gt::Doi(vec![
        ("pid".to_string(), Gt::nguyen(pid.trim().parse().ok()?)),
        ("tu_luc".to_string(), Gt::thuc(tu_luc)),
        ("tu_choi".to_string(), Gt::nguyen(tu_choi.trim().parse().ok()?)),
        (
            "tuyen".to_string(),
            Gt::Doi(tuyen.into_iter().map(|(t, d)| (t, gt_dong(&d))).collect()),
        ),
    ]))
}

fn gt_dong(d: &Dong) -> Gt {
    Gt::Mang(vec![
        Gt::nguyen(d.so),
        Gt::nguyen(d.loi),
        Gt::nguyen(d.cham),
        Gt::thuc(d.tong),
        Gt::thuc(d.lon),
    ])
}

fn gt_bang(b: &Bang) -> Gt {
    Gt::Doi(b.iter().map(|(t, d)| (t.clone(), gt_dong(d))).collect())
}

fn gt_bang_tuan(b: &Bang) -> Gt {
    Gt::Mang(
        b.iter()
            .map(|(t, d)| {
                let Gt::Mang(mut v) = gt_dong(d) else { unreachable!() };
                v.insert(0, Gt::chuoi(t.clone()));
                Gt::Mang(v)
            })
            .collect(),
    )
}

/// `bang_tuan`: tổng ms lớn trước, cùng thì theo tên; tối đa SO_TUYEN_TUAN.
fn bang_tuan(cong: &Bang) -> Bang {
    let mut b = cong.clone();
    b.sort_by(|x, y| {
        y.1.tong
            .partial_cmp(&x.1.tong)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| x.0.cmp(&y.0))
    });
    b.truncate(SO_TUYEN_TUAN);
    b
}

/// `_ms`: int(x + 0.5)
fn ms(x: f64) -> i64 {
    (x + 0.5).floor() as i64
}

/// `cau_bang`
fn cau_bang(b: &Bang) -> Vec<String> {
    b.iter()
        .enumerate()
        .map(|(i, (t, d))| {
            let tb = if d.so != 0 { ms(d.tong / d.so as f64) } else { 0 };
            format!(
                "{}. {t} — {} lần, tb {tb} ms, lớn nhất {} ms, chậm {}, 5xx {}",
                i + 1,
                d.so,
                ms(d.lon),
                d.cham,
                d.loi
            )
        })
        .collect()
}

/// `_ngay_vn`: 'yyyy-mm-dd' → 'dd/mm/yyyy'
fn ngay_vn(iso: &str) -> String {
    let p: Vec<&str> = iso.split('-').collect();
    if p.len() == 3 && !p[0].is_empty() {
        format!("{}/{}/{}", p[2], p[1], p[0])
    } else {
        iso.to_string()
    }
}

/// `_nguong`
fn nguong(env: &[(String, String)], k: &str) -> u64 {
    match moi::lay(env, k) {
        Some(v) if !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()) => v.parse().unwrap_or(u64::MAX),
        _ => NGUONG.iter().find(|(t, _)| *t == k).map_or(0, |(_, n)| *n),
    }
}

/// `so_do_kiem(env, luc)` → [(khóa, câu)] vấn đề.
pub fn kiem(moi: &Moi, env: &[(String, String)], luc: Luc) -> Kq<Vec<(String, String)>> {
    let Some(cur) = doc_so_do(moi) else {
        return Ok(Vec::new());
    };
    let tt = doc_tt(moi);
    let tuan = gio::thu_hai(luc);
    let mut vd = Vec::new();
    let mut cong: Bang = Vec::new();
    let mut tuan_truoc: Option<(String, Bang)> = None;
    if let Some(tt) = tt {
        tuan_truoc = tt.tuan_truoc;
        cong = tt.cong;
        if tt.tuan != tuan {
            if !cong.is_empty() {
                let b = bang_tuan(&cong);
                let td = format!("Bá Nin: {} tuyến chậm nhất tuần từ {}", b.len(), ngay_vn(&tt.tuan));
                let than = format!("{}\n{CAU_TRUY_VAN_CHAM}", cau_bang(&b).join("\n"));
                bao::gui_ntfy(env, &td, &than, 2, &["bar_chart"]);
                tuan_truoc = Some((tt.tuan.clone(), b));
            }
            cong = Vec::new();
        }
        let cung = tt.dau.pid == cur.pid && tt.dau.tu_luc == cur.tu_luc;
        let mut loi = 0i64;
        let mut nhieu: Option<(String, i64)> = None;
        for (t, c) in &cur.tuyen {
            let p = if cung {
                tt.dau.tuyen.iter().find(|(x, _)| x == t).map(|(_, d)| *d).unwrap_or_default()
            } else {
                Dong::default()
            };
            let d = [(c.so - p.so).max(0), (c.loi - p.loi).max(0), (c.cham - p.cham).max(0)];
            if d[0] == 0 {
                continue;
            }
            // cong.setdefault(t, …): tuyến mới thêm vào cuối, như dict
            let i = match cong.iter().position(|(x, _)| x == t) {
                Some(i) => i,
                None => {
                    cong.push((t.clone(), Dong::default()));
                    cong.len() - 1
                }
            };
            let w = &mut cong[i].1;
            w.so += d[0];
            w.loi += d[1];
            w.cham += d[2];
            w.tong += (c.tong - p.tong).max(0.0);
            w.lon = w.lon.max(c.lon);
            loi += d[1];
            if d[1] > 0 && nhieu.as_ref().is_none_or(|(_, n)| d[1] > *n) {
                nhieu = Some((t.clone(), d[1]));
            }
        }
        let tu_choi = (cur.tu_choi - if cung { tt.dau.tu_choi } else { 0 }).max(0);
        let (n5, ntc) = (nguong(env, "SO_DO_5XX"), nguong(env, "SO_DO_TU_CHOI"));
        if n5 > 0
            && loi as u64 >= n5
            && let Some((t, n)) = &nhieu
        {
            vd.push((
                "so_do_5xx".into(),
                format!("{loi} yêu cầu lỗi 5xx từ lần kiểm trước, nhiều nhất {t} ({n}) — journalctl -u banin-api, tìm theo mã yêu cầu"),
            ));
        }
        if ntc > 0 && tu_choi as u64 >= ntc {
            vd.push((
                "so_do_tu_choi".into(),
                format!(
                    "{tu_choi} yêu cầu bị trả 503 vì hết chỗ phiên CSDL từ lần kiểm trước — máy chủ quá tải \
                     (TRUNG_TAM_YEU_CAU_CUNG_LUC, sudo banin-van-hanh dang-chay)"
                ),
            ));
        }
    }
    // thứ tự khóa như dict của bản Python: {**cur, 'tuan', 'cong'} rồi 'tuan_truoc'
    let mut ra = Gt::doi();
    ra.dat("pid", Gt::nguyen(cur.pid));
    ra.dat("tu_luc", Gt::thuc(cur.tu_luc));
    ra.dat("tu_choi", Gt::nguyen(cur.tu_choi));
    ra.dat("tuyen", gt_bang(&cur.tuyen));
    ra.dat("tuan", Gt::chuoi(tuan));
    ra.dat("cong", gt_bang(&cong));
    if let Some((t, b)) = &tuan_truoc {
        let mut x = Gt::doi();
        x.dat("tuan", Gt::chuoi(t.clone()));
        x.dat("bang", gt_bang_tuan(b));
        ra.dat("tuan_truoc", x);
    }
    moi::ghi_json(&moi.p(moi::THU_MUC_TT).join("so_do.json"), &ra)?;
    Ok(vd)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(so: i64, tong: f64) -> Dong {
        Dong {
            so,
            loi: 0,
            cham: 0,
            tong,
            lon: tong,
        }
    }

    #[test]
    fn bang_tuan_tong_lon_truoc_cung_thi_theo_ten() {
        let cong: Bang = vec![("b".into(), d(1, 5.0)), ("a".into(), d(2, 5.0)), ("c".into(), d(1, 9.0))];
        let b = bang_tuan(&cong);
        assert_eq!(b.iter().map(|(t, _)| t.as_str()).collect::<Vec<_>>(), ["c", "a", "b"]);
        assert_eq!(cau_bang(&b)[1], "2. a — 2 lần, tb 3 ms, lớn nhất 5 ms, chậm 0, 5xx 0");
    }

    #[test]
    fn doc_dang() {
        assert_eq!(nguyen(Some(&Gt::So("3".into()))), Some(3));
        assert_eq!(nguyen(Some(&Gt::So("3.0".into()))), None);
        assert_eq!(nguyen(Some(&Gt::Bool(true))), None);
        assert_eq!(nguyen(Some(&Gt::So("-1".into()))), None);
        assert_eq!(so(Some(&Gt::So("1E400".into()))), None);
        assert_eq!(so(Some(&Gt::So("2".into()))), Some(2.0));
        assert_eq!(ngay_vn("2026-11-23"), "23/11/2026");
        assert_eq!(ms(2.5), 3);
    }
}
