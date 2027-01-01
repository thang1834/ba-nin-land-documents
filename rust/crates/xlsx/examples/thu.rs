//! Lái thư viện xlsx bằng JSON, để tests/test_xlsx_rust.py làm cùng việc bằng openpyxl rồi so.
//!
//!   thu doc <xlsx>                          in JSON mọi ô như thư viện đọc
//!   thu nap <tệp> <soffice> <thư mục hồ sơ>   excel_io::load_values: in JSON {doc_bang, ly_do, log, o của sheet đầu}
//!   thu lam <vào.xlsx | -> <việc.json> <ra> làm lần lượt các việc ("-": sổ mới)

use std::error::Error;
use std::path::Path;

use serde_json::{Value, json};
use xlsx::ngay::{NgayGio, tu_iso};
use xlsx::{CacVung, Canh, Cua, Doi, GiaTri, Luc, Nen, Phong, Sheet, So, Vung, doc_nhanh, excel_io};

type Kq<T> = Result<T, Box<dyn Error>>;

fn o_json(v: &GiaTri) -> Value {
    let kieu = match v {
        GiaTri::Rong => return Value::Null,
        GiaTri::Chu(_) => "s",
        GiaTri::Nguyen(_) => "i",
        GiaTri::Thuc(_) => "f",
        GiaTri::Dung(_) => "b",
        GiaTri::Luc(Luc::Ngay(_)) => "ngay",
        GiaTri::Luc(Luc::NgayGio(_)) => "luc",
        GiaTri::Luc(Luc::Gio(_)) => "gio",
        GiaTri::Luc(Luc::Khoang(_)) => "khoang",
        GiaTri::Loi(_) => "e",
        GiaTri::CongThuc(_) => "ct",
        GiaTri::DoiTuong => "dt",
    };
    json!([kieu, v.str()])
}

fn dong_json(ds: &[Vec<GiaTri>]) -> Value {
    ds.iter().map(|d| d.iter().map(o_json).collect::<Value>()).collect()
}

fn doc(tep: &str) -> Kq<Value> {
    let b = std::fs::read(tep)?;
    let mut so = So::mo(&b)?;
    let mt = so.moi_truong();
    let mut ra = Vec::new();
    let cac: Vec<(String, String, String)> = so
        .cac_sheet()
        .map(|m| (m.ten().to_string(), m.trang_thai().to_string(), m.phan().to_string()))
        .collect();
    for (i, (ten, trang_thai, phan)) in cac.into_iter().enumerate() {
        let x = so.goi.doc(&phan)?;
        let nhanh = so.dong_nhanh(i)?.map(|d| dong_json(&d));
        let (ro, ro3) = (dong_json(&so.dong_ro(i, 1, true)?), dong_json(&so.dong_ro(i, 3, true)?));
        let s: &Sheet = so.sheet(i)?;
        let mut o = Vec::new();
        for h in s.cac_dong() {
            for ((c, v), (_, n)) in s.o_cua_dong(h, false)?.iter().zip(s.o_cua_dong(h, true)?) {
                o.push(json!([h, c, o_json(v), o_json(&n)]));
            }
        }
        ra.push(json!({
            "ten": ten, "trang_thai": trang_thai, "dong": s.dong_cuoi(), "cot": s.cot_cuoi(), "o": o,
            "pham_vi": s.pham_vi_du_lieu(true)?, "nhanh": nhanh,
            "ro": ro, "ro3": ro3, "chua_tinh": doc_nhanh::cong_thuc_chua_tinh(&x, &mt)?,
        }));
    }
    Ok(Value::Array(ra))
}

fn tinh(v: &Value) -> Option<&'static str> {
    v.as_str().map(|s| -> &'static str { Box::leak(s.to_string().into_boxed_str()) })
}

fn gia_tri(v: &Value) -> Kq<GiaTri> {
    Ok(match v {
        Value::Null => GiaTri::Rong,
        Value::Bool(b) => GiaTri::Dung(*b),
        Value::String(s) => GiaTri::tu_chu(s)?,
        Value::Number(n) => match n.as_i64() {
            Some(n) => GiaTri::Nguyen(n.into()),
            None => GiaTri::Thuc(n.as_f64().ok_or("số lạ")?),
        },
        _ => match (tu_iso(v["iso"].as_str().unwrap_or("")), v["luc"].as_bool()) {
            (Some(Luc::Ngay(ngay)), Some(true)) => GiaTri::Luc(Luc::NgayGio(NgayGio {
                ngay,
                gio: xlsx::ngay::Gio {
                    gio: 0,
                    phut: 0,
                    giay: 0,
                    micro: 0,
                },
            })),
            (Some(l), _) => GiaTri::Luc(l),
            _ => return Err("ngày lạ".into()),
        },
    })
}

fn phong(v: &Value) -> Option<Phong> {
    v.is_object().then(|| Phong {
        ten: tinh(&v["ten"]),
        co: tinh(&v["co"]),
        dam: v["dam"] == true,
        mau: tinh(&v["mau"]),
    })
}

fn nen(v: &Value) -> Option<Nen> {
    tinh(v).map(|mau| Nen { mau, mau_sau: None })
}

fn doi(v: &Value) -> Doi {
    Doi {
        nen: nen(&v["nen"]).map(|mut n| {
            n.mau_sau = tinh(&v["nen_sau"]);
            Cua::Moi(n)
        }),
        phong: phong(&v["phong"]).map(Cua::Moi),
        vien: tinh(&v["vien"]).map(|net| Cua::Moi(xlsx::Vien { net, mau: None })),
        canh: v["canh"].is_array().then(|| Canh {
            ngang: tinh(&v["canh"][0]),
            doc: tinh(&v["canh"][1]),
            xuong_dong: v["canh"][2] == true,
        }),
        dang_so: v["dang_so"].as_str().map(str::to_string),
    }
}

fn tt(v: &Value) -> Vec<(&str, &str)> {
    let m = v.as_object().into_iter().flatten();
    m.filter_map(|(k, v)| Some((k.as_str(), v.as_str()?))).collect()
}

fn lam(so: &mut So<'_>, v: &Value) -> Kq<()> {
    let n = |i: usize| v[i].as_u64().and_then(|n| u32::try_from(n).ok()).ok_or("thiếu số");
    let s = |i: usize| v[i].as_str().ok_or("thiếu chữ");
    let i = v[1].as_u64().unwrap_or(0) as usize;
    match s(0)? {
        "them_sheet" => {
            so.them_sheet(s(1)?, v[2].as_u64().map(|n| n as usize))?;
        }
        "xoa_sheet" => so.xoa_sheet(i)?,
        "doi_ten" => so.doi_ten(i, s(2)?)?,
        "trang_thai" => so.dat_trang_thai(i, s(2)?)?,
        "sao" => {
            so.sao_sheet(i, s(2)?)?;
        }
        "dang_mo" => so.dat_dang_mo(i),
        viec => {
            let (ws, k) = so.sua(i)?;
            match viec {
                "dat" => ws.dat(k, n(2)?, n(3)?, gia_tri(&v[4])?)?,
                "kieu" => ws.doi_kieu(k, n(2)?, n(3)?, &doi(&v[4]))?,
                "append" => {
                    let ds = v[2].as_array().ok_or("thiếu dòng")?;
                    ws.them_dong(k, ds.iter().map(gia_tri).collect::<Kq<Vec<_>>>()?)?;
                }
                "xoa_dong" => ws.xoa_dong(n(2)?, n(3)?)?,
                "chen_dong" => ws.chen_dong(n(2)?, n(3)?)?,
                "gop" => ws.gop(k, Vung::doc(s(2)?)?)?,
                "cao" => ws.cao_dong(n(2)?, v[3].as_f64().ok_or("thiếu số")?),
                "rong" => ws.rong_cot(n(2)?, v[3].as_f64().ok_or("thiếu số")?),
                "an_cot" => ws.an_cot(n(2)?),
                "khoa" => ws.khoa_khung(s(2)?)?,
                "loc" => ws.loc(s(2)?),
                "kiem" => ws.them_kiem(&CacVung::doc(s(2)?)?, s(3)?, s(4)?, &tt(&v[5])),
                "dk" => ws.them_dieu_kien(k, s(2)?, s(3)?, s(4)?, (phong(&v[5]["phong"]).as_ref(), nen(&v[5]["nen"]).as_ref()))?,
                "ghi_chu" => ws.them_ghi_chu(n(2)?, n(3)?, s(4)?, s(5)?)?,
                "in" => ws.trang_in(&tt(&v[2])),
                "vua" => ws.vua_trang(),
                x => return Err(format!("việc lạ: {x}").into()),
            }
        }
    }
    Ok(())
}

fn chay() -> Kq<()> {
    let ts: Vec<String> = std::env::args().skip(1).collect();
    let ts: Vec<&str> = ts.iter().map(String::as_str).collect();
    match ts[..] {
        ["doc", tep] => println!("{}", doc(tep)?),
        ["nap", tep, soffice, ho_so] => {
            let mut log = Vec::new();
            let office = || {
                let co = !soffice.is_empty();
                co.then(|| excel_io::Soffice::moi(Path::new(soffice), Path::new(ho_so))).transpose()
            };
            let t = excel_io::load_values(Path::new(tep), &office, &mut |s| log.push(s.to_string()))?;
            let mut so = So::mo(&t.du_lieu)?;
            let ws = so.sheet(0)?;
            let o: Vec<Value> = ws.cac_dong().map(|h| Ok(dong_json(&[ws.dong(h, 3, true)?]))).collect::<Kq<_>>()?;
            println!("{}", json!({"doc_bang": t.doc_bang, "ly_do": t.ly_do, "log": log, "o": o}));
        }
        ["lam", vao, viec, ra] => {
            let b = if vao == "-" { Vec::new() } else { std::fs::read(vao)? };
            let mut so = if vao == "-" { So::moi("Sheet")? } else { So::mo(&b)? };
            let viec: Value = serde_json::from_str(&std::fs::read_to_string(viec)?)?;
            for v in viec.as_array().ok_or("việc không phải danh sách")? {
                lam(&mut so, v)?;
            }
            so.tinh_lai_mac_dinh();
            std::fs::write(ra, so.xong()?)?;
        }
        _ => return Err("xem cách chạy ở đầu file".into()),
    }
    Ok(())
}

fn main() {
    if let Err(e) = chay() {
        eprintln!("{e}");
        std::process::exit(1);
    }
}
