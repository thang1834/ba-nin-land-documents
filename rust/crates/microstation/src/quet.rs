//! Quét từng phần tử (`doc_dgn.read_com`, `--cach com`): duyệt cây phần tử như bản Python — cell trải tới 3 lớp, chữ, text node, đường,
//! hình, hình / đường phức (cung tròn chỉ lấy hai đầu) — trên một mô hình phần tử trừu tượng ([`PhanTu`]), để thử được không cần
//! MicroStation (test: cây phần tử giả cùng bộ với `tests/test_ban_do_com.py`). Phần gọi COM thật ở `phien.rs`.
//!
//! Như bản Python: thứ tự hỏi `IsXxxElement` (cell trước, lớp ≥ 3 thì bỏ), `AsXxxElement()` lỗi thì dùng chính phần tử (`_cast`), level
//! không đọc được thì `''`, phần tử lỗi (trong `_xet`) đếm và báo 5 cái đầu rồi đọc tiếp, mỗi 2.000 phần tử một dòng tiến độ; lỗi ở
//! vòng ngoài (`MoveNext` / `Current` của lượt quét) thì dừng cả file.

/// Lỗi khi hỏi một phần tử. `chet`: MicroStation đã chết (mất kết nối) — câu báo như mọi lỗi phần tử, nhưng phiên hỏng.
#[derive(Debug, Clone, PartialEq)]
pub struct LoiPhanTu {
    pub chu: String,
    pub chet: bool,
}

impl std::fmt::Display for LoiPhanTu {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.chu)
    }
}

pub type KqPt<T> = Result<T, LoiPhanTu>;

pub type Diem = [f64; 2];

/// Một phần tử MicroStation (`_Element` và các kiểu `AsXxxElement`), chỉ phần `doc_com` hỏi.
pub trait PhanTu: Sized {
    type Ds: DanhSach<Self>;
    /// `el.IsXxxElement` (`ten` = "IsCellElement"…)
    fn la(&self, ten: &'static str) -> KqPt<bool>;
    /// `_cast(el, ten)`: `el.AsXxxElement()`, lỗi thì chính `el`
    fn ep(&self, ten: &'static str) -> Self;
    /// `el.Level.Name`
    fn level(&self) -> KqPt<String>;
    /// `GetSubElements()`
    fn cac_con(&self) -> KqPt<Self::Ds>;
    /// `[(p.X, p.Y) for p in GetVertices()]`
    fn dinh(&self) -> KqPt<Vec<Diem>>;
    /// `Text`
    fn chu(&self) -> KqPt<String>;
    /// `(Origin.X, Origin.Y)`
    fn goc(&self) -> KqPt<Diem>;
    /// `TextLinesCount`
    fn so_dong(&self) -> KqPt<i64>;
    /// `TextLine(i)` (đếm từ 1)
    fn dong(&self, i: i64) -> KqPt<String>;
    /// `(StartPoint.X, StartPoint.Y)`, `(EndPoint.X, EndPoint.Y)` của cung tròn
    fn hai_dau(&self) -> KqPt<(Diem, Diem)>;
}

/// `ElementEnumerator`: `MoveNext()` rồi `Current`.
pub trait DanhSach<P> {
    fn tiep(&mut self) -> KqPt<Option<P>>;
}

/// Một đoạn / hình: `{'level', 'kind', 'pts'}`
#[derive(Debug, Clone, PartialEq)]
pub struct DoanCom {
    pub level: String,
    pub kind: &'static str,
    pub pts: Vec<Diem>,
}

/// Một chữ / text node: `{'level', 'lines', 'x', 'y'}`
#[derive(Debug, Clone, PartialEq)]
pub struct ChuCom {
    pub level: String,
    pub lines: Vec<String>,
    pub x: f64,
    pub y: f64,
}

/// Dữ liệu thô quét được (`{'doan', 'texts'}`).
#[derive(Debug, Clone, PartialEq, Default)]
pub struct ThoCom {
    pub doan: Vec<DoanCom>,
    pub texts: Vec<ChuCom>,
}

struct Quet<'a> {
    tho: ThoCom,
    dem: u64,
    loi: u64,
    chet: bool,
    log: &'a mut dyn FnMut(&str),
}

/// `while ee.MoveNext(): xet(ee.Current)` rồi dòng "đọc … đoạn/đa giác, … nhãn". Lỗi ở vòng ngoài → Err (bản Python: ngoại lệ). Ok kèm
/// `true` khi có phần tử báo MicroStation đã chết (phiên hỏng).
pub fn quet<P: PhanTu>(ds: &mut P::Ds, log: &mut dyn FnMut(&str)) -> KqPt<(ThoCom, bool)> {
    let mut q = Quet {
        tho: ThoCom::default(),
        dem: 0,
        loi: 0,
        chet: false,
        log,
    };
    while let Some(el) = ds.tiep()? {
        q.xet(&el, 0);
    }
    let mut d = format!("  đọc {} đoạn/đa giác, {} nhãn", q.tho.doan.len(), q.tho.texts.len());
    if q.loi > 0 {
        d += &format!(", bỏ qua {} phần tử lỗi", q.loi);
    }
    (q.log)(&d);
    Ok((q.tho, q.chet))
}

impl Quet<'_> {
    /// `xet`: đếm, dòng tiến độ mỗi 2.000 phần tử, phần tử lỗi thì đếm / báo 5 cái đầu.
    fn xet<P: PhanTu>(&mut self, el: &P, sau: u32) {
        self.dem += 1;
        if self.dem.is_multiple_of(2000) {
            let d = format!(
                "  …đã quét {} phần tử ({} đoạn, {} nhãn)",
                self.dem,
                self.tho.doan.len(),
                self.tho.texts.len()
            );
            (self.log)(&d);
        }
        if let Err(e) = self.mot(el, sau) {
            self.chet |= e.chet;
            self.loi += 1;
            if self.loi <= 5 {
                (self.log)(&format!("  ! bỏ qua phần tử lỗi: {e}"));
            }
        }
    }

    /// `_xet`
    fn mot<P: PhanTu>(&mut self, el: &P, sau: u32) -> KqPt<()> {
        let level = match el.level() {
            Ok(l) => l,
            Err(e) => {
                self.chet |= e.chet;
                String::new()
            }
        };
        if el.la("IsCellElement")? && sau < 3 {
            let mut con = el.ep("AsCellElement").cac_con()?;
            while let Some(s) = con.tiep()? {
                self.xet(&s, sau + 1);
            }
        } else if el.la("IsTextElement")? {
            let t = el.ep("AsTextElement");
            let lines = vec![t.chu()?];
            let [x, y] = t.goc()?;
            self.tho.texts.push(ChuCom { level, lines, x, y });
        } else if el.la("IsTextNodeElement")? {
            let t = el.ep("AsTextNodeElement");
            let lines = (1..=t.so_dong()?).map(|i| t.dong(i)).collect::<KqPt<Vec<_>>>()?;
            let [x, y] = t.goc()?;
            self.tho.texts.push(ChuCom { level, lines, x, y });
        } else if el.la("IsLineElement")? {
            let pts = el.ep("AsLineElement").dinh()?;
            self.tho.doan.push(DoanCom { level, kind: "line", pts });
        } else if el.la("IsShapeElement")? {
            let pts = el.ep("AsShapeElement").dinh()?;
            self.tho.doan.push(DoanCom { level, kind: "shape", pts });
        } else if el.la("IsComplexShapeElement")? {
            let pts = phuc_hop(&el.ep("AsComplexShapeElement"))?;
            self.tho.doan.push(DoanCom { level, kind: "shape", pts });
        } else if el.la("IsComplexStringElement")? {
            let pts = phuc_hop(&el.ep("AsComplexStringElement"))?;
            self.tho.doan.push(DoanCom { level, kind: "line", pts });
        }
        Ok(())
    }
}

/// `_phuc_hop`: nối đỉnh các đường con, cung tròn chỉ lấy hai đầu; phần tử con khác bỏ.
fn phuc_hop<P: PhanTu>(el: &P) -> KqPt<Vec<Diem>> {
    let mut pts = Vec::new();
    let mut con = el.cac_con()?;
    while let Some(s) = con.tiep()? {
        if s.la("IsLineElement")? {
            pts.extend(s.ep("AsLineElement").dinh()?);
        } else if s.la("IsArcElement")? {
            let (dau, cuoi) = s.ep("AsArcElement").hai_dau()?;
            pts.push(dau);
            pts.push(cuoi);
        }
    }
    Ok(pts)
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::*;

    fn loi(chu: &str) -> LoiPhanTu {
        LoiPhanTu {
            chu: chu.to_string(),
            chet: false,
        }
    }

    /// Phần tử giả như `tests/test_ban_do_com.py` (`PhanTuGia`): `la`, `loi` = {thành viên: câu lỗi}, `con` / `con_loi`, `lap`.
    #[derive(Clone)]
    struct Gia(Value);

    struct DsGia {
        ds: Vec<Value>,
        i: u64,
        loi: Option<(u64, String)>,
    }

    fn mo_rong(ds: &Value) -> Vec<Value> {
        let mut ra = Vec::new();
        for d in ds.as_array().into_iter().flatten() {
            for _ in 0..d.get("lap").and_then(Value::as_u64).unwrap_or(1) {
                ra.push(d.clone());
            }
        }
        ra
    }

    fn ds_gia(d: &Value) -> DsGia {
        let loi = d
            .get("con_loi")
            .map(|l| (l["tai"].as_u64().unwrap_or(0), l["chu"].as_str().unwrap_or_default().to_string()));
        DsGia {
            ds: mo_rong(&d["con"]),
            i: 0,
            loi,
        }
    }

    impl DanhSach<Gia> for DsGia {
        fn tiep(&mut self) -> KqPt<Option<Gia>> {
            if let Some((tai, chu)) = &self.loi
                && *tai == self.i
            {
                return Err(loi(chu));
            }
            let d = usize::try_from(self.i).ok().and_then(|i| self.ds.get(i)).cloned();
            self.i += 1;
            Ok(d.map(Gia))
        }
    }

    fn diem(v: &Value) -> Diem {
        [v[0].as_f64().unwrap_or(f64::NAN), v[1].as_f64().unwrap_or(f64::NAN)]
    }

    impl Gia {
        fn hong(&self, ten: &str) -> KqPt<()> {
            match self.0.get("loi").and_then(|l| l.get(ten)) {
                None => Ok(()),
                Some(Value::String(c)) => Err(loi(c)),
                Some(v) => Err(LoiPhanTu {
                    chu: v["chu"].as_str().unwrap_or_default().to_string(),
                    chet: v["chet"].as_bool().unwrap_or(false),
                }),
            }
        }

        fn chuoi(&self, ten: &str) -> String {
            self.0[ten].as_str().unwrap_or_default().to_string()
        }
    }

    impl PhanTu for Gia {
        type Ds = DsGia;

        fn la(&self, ten: &'static str) -> KqPt<bool> {
            self.hong(ten)?;
            let loai = ten.strip_prefix("Is").and_then(|t| t.strip_suffix("Element")).unwrap_or_default();
            Ok(self.0.get("la").and_then(Value::as_str) == Some(loai))
        }

        fn ep(&self, _ten: &'static str) -> Gia {
            self.clone()
        }

        fn level(&self) -> KqPt<String> {
            self.hong("Level")?;
            Ok(self.chuoi("level"))
        }

        fn cac_con(&self) -> KqPt<DsGia> {
            self.hong("GetSubElements")?;
            Ok(ds_gia(&self.0))
        }

        fn dinh(&self) -> KqPt<Vec<Diem>> {
            self.hong("GetVertices")?;
            Ok(self.0["dinh"].as_array().into_iter().flatten().map(diem).collect())
        }

        fn chu(&self) -> KqPt<String> {
            self.hong("Text")?;
            Ok(self.chuoi("chu"))
        }

        fn goc(&self) -> KqPt<Diem> {
            self.hong("Origin")?;
            Ok(diem(&self.0["goc"]))
        }

        fn so_dong(&self) -> KqPt<i64> {
            self.hong("TextLinesCount")?;
            Ok(self.0["dong"].as_array().map_or(0, |d| i64::try_from(d.len()).unwrap_or(0)))
        }

        fn dong(&self, i: i64) -> KqPt<String> {
            self.hong("TextLine")?;
            let i = usize::try_from(i - 1).unwrap_or(usize::MAX);
            Ok(self.0["dong"][i].as_str().unwrap_or_default().to_string())
        }

        fn hai_dau(&self) -> KqPt<(Diem, Diem)> {
            self.hong("StartPoint")?;
            let dau = diem(&self.0["dau"]);
            self.hong("EndPoint")?;
            Ok((dau, diem(&self.0["cuoi"])))
        }
    }

    /// `[[số lần, mục]]` như `gon` của test Python
    fn gon(ds: Vec<Value>) -> Value {
        let mut ra: Vec<(u64, Value)> = Vec::new();
        for d in ds {
            match ra.last_mut() {
                Some((n, cu)) if *cu == d => *n += 1,
                _ => ra.push((1, d)),
            }
        }
        Value::Array(ra.into_iter().map(|(n, d)| json!([n, d])).collect())
    }

    fn chay(cay: &Value) -> (KqPt<(ThoCom, bool)>, Vec<String>) {
        let mut log = Vec::new();
        let kq = quet::<Gia>(&mut ds_gia(cay), &mut |s| log.push(s.to_string()));
        (kq, log)
    }

    const CAY: &str = include_str!("../tests/quet_gia.json");

    fn doc_cay() -> Result<Value, LoiPhanTu> {
        serde_json::from_str(CAY).map_err(|e| loi(&e.to_string()))
    }

    /// Cây giả chung với `tests/test_ban_do_com.py`: dữ liệu thô và nhật ký trùng kết quả bản Python đã ghi (`ra`; dòng đầu
    /// "đã mở file…" do `Phien::quet` in).
    #[test]
    fn cay_gia_trung_ban_python() -> Result<(), LoiPhanTu> {
        let j = doc_cay()?;
        let (kq, log) = chay(&json!({ "con": j["cay"] }));
        let (tho, chet) = kq?;
        assert!(!chet);
        let doan = tho
            .doan
            .into_iter()
            .map(|d| json!({"level": d.level, "kind": d.kind, "pts": d.pts}))
            .collect();
        let texts = tho
            .texts
            .into_iter()
            .map(|c| json!({"level": c.level, "lines": c.lines, "x": c.x, "y": c.y}))
            .collect();
        assert_eq!(gon(doan), j["ra"]["raw"]["doan"]);
        assert_eq!(gon(texts), j["ra"]["raw"]["texts"]);
        let mong: Vec<&str> = j["ra"]["log"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
        assert_eq!(mong.first().copied(), Some("  MicroStation đã mở file, đang quét phần tử…"));
        assert_eq!(log, mong[1..]);
        Ok(())
    }

    #[test]
    fn loi_vong_ngoai_dung_ca_file() -> Result<(), LoiPhanTu> {
        let j = doc_cay()?;
        let (kq, log) = chay(&j["cay_loi_ngoai"]);
        assert_eq!(kq.err().map(|e| e.chu), j["loi_ngoai"].as_str().map(str::to_string));
        assert!(log.is_empty());
        Ok(())
    }

    /// Phần tử báo MicroStation chết (lỗi `{"chu", "chet": true}` của cây giả): đếm như lỗi phần tử, cờ `chet` lên (phiên hỏng).
    #[test]
    fn phan_tu_chet_bat_co() {
        let cay = json!({"con": [{"la": "Line", "level": "x", "loi": {"IsCellElement": {"chu": "mất kết nối", "chet": true}}}]});
        let (kq, log) = chay(&cay);
        assert!(matches!(kq, Ok((ref t, true)) if t.doan.is_empty()));
        assert_eq!(
            log,
            [
                "  ! bỏ qua phần tử lỗi: mất kết nối",
                "  đọc 0 đoạn/đa giác, 0 nhãn, bỏ qua 1 phần tử lỗi"
            ]
        );
    }
}
