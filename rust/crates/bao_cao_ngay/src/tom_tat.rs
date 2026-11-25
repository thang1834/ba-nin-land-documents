//! `bao_cao_ngay.json` (tóm tắt lần cập nhật gần nhất) đọc / ghi bằng JSON của `cau_hinh` (giữ thứ tự khóa, `json.dumps(indent=1)`):
//! đổi qua lại với dạng mã hóa của [`crate::cua`] (`{"$d": [[khóa, giá trị]…]}`, `{"$t": […]}`) để dùng bộ đọc / viết kết quả ở đó.
//! Dùng chung cho lệnh `banin bao-cao-ngay` (file trên máy) và cửa máy chủ (file trong cây tệp của địa bàn).

use cau_hinh::json::{J, Tu as JTu};
use loi::{Kq, Loi};
use serde_json::Value;

fn kc<T>(s: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(s))
}

/// Giá trị mã hóa của ca (cua.rs: {"$d": [[k, v]…]}, {"$t": […]}) → JSON thường (giữ thứ tự khóa)
pub fn j_tu_ca(v: &Value) -> Kq<J> {
    Ok(match v {
        Value::Null => J::Rong,
        Value::Bool(b) => J::Dung(*b),
        Value::Number(n) => match n.as_i64() {
            Some(i) => J::Nguyen(i),
            None => J::Thuc(n.as_f64().map_or_else(|| kc("số lạ"), Ok)?),
        },
        Value::String(s) => J::Chu(s.clone()),
        Value::Array(d) => J::Ds(d.iter().map(j_tu_ca).collect::<Kq<_>>()?),
        Value::Object(o) => {
            let (k, x) = o.iter().next().map_or_else(|| kc("đối tượng rỗng"), Ok)?;
            match (o.len(), k.as_str()) {
                (1, "$d") => {
                    let mut t = JTu::default();
                    for c in x.as_array().map_or_else(|| kc("$d sai"), Ok)? {
                        let (Some(Value::String(a)), Some(b)) = (c.get(0), c.get(1)) else {
                            return kc("khóa không phải chuỗi");
                        };
                        t.0.push((a.clone(), j_tu_ca(b)?));
                    }
                    J::Tu(t)
                }
                (1, "$t") => J::Ds(
                    x.as_array()
                        .map_or_else(|| kc("$t sai"), Ok)?
                        .iter()
                        .map(j_tu_ca)
                        .collect::<Kq<_>>()?,
                ),
                _ => return kc("giá trị không ghi được JSON"),
            }
        }
    })
}

/// JSON thường → dạng mã hóa của ca (để dùng bộ đọc của cua.rs)
pub fn ca_tu_j(j: &J) -> Kq<Value> {
    Ok(match j {
        J::Rong => Value::Null,
        J::Dung(b) => Value::Bool(*b),
        J::Nguyen(n) => Value::from(*n),
        J::Lon(_) => return kc("số quá 64 bit"),
        J::Thuc(x) => serde_json::Number::from_f64(*x).map_or_else(|| kc("số không hữu hạn"), |n| Ok(Value::Number(n)))?,
        J::Chu(s) => Value::String(s.clone()),
        J::Ds(d) => Value::Array(d.iter().map(ca_tu_j).collect::<Kq<_>>()?),
        J::Tu(t) => {
            let cap =
                t.0.iter()
                    .map(|(k, v)| Ok(Value::Array(vec![Value::String(k.clone()), ca_tu_j(v)?])))
                    .collect::<Kq<_>>()?;
            serde_json::json!({ "$d": Value::Array(cap) })
        }
    })
}
