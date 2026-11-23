//! JSON đã lưu (sổ đơn, sổ số) → [`V`], dict giữ thứ tự khóa như `json.loads` của Python.

use std::borrow::Cow;
use std::fmt;

use docx::khong_chac;
use loi::Kq;
use loi::gia::{Tu, V};
use serde_json::Deserializer;

struct DocV;

impl<'de> serde::de::DeserializeSeed<'de> for DocV {
    type Value = V;

    fn deserialize<D: serde::Deserializer<'de>>(self, d: D) -> Result<V, D::Error> {
        d.deserialize_any(self)
    }
}

impl<'de> serde::de::Visitor<'de> for DocV {
    type Value = V;

    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("JSON")
    }

    fn visit_unit<E>(self) -> Result<V, E> {
        Ok(V::Rong)
    }

    fn visit_bool<E>(self, x: bool) -> Result<V, E> {
        Ok(V::Dung(x))
    }

    fn visit_i64<E>(self, x: i64) -> Result<V, E> {
        Ok(V::So(x))
    }

    fn visit_u64<E: serde::de::Error>(self, x: u64) -> Result<V, E> {
        i64::try_from(x).map(V::So).map_err(E::custom)
    }

    fn visit_f64<E>(self, x: f64) -> Result<V, E> {
        Ok(V::Thuc(x))
    }

    fn visit_str<E>(self, x: &str) -> Result<V, E> {
        Ok(V::from(x))
    }

    fn visit_seq<A: serde::de::SeqAccess<'de>>(self, mut a: A) -> Result<V, A::Error> {
        let mut ds = Vec::new();
        while let Some(x) = a.next_element_seed(DocV)? {
            ds.push(x);
        }
        Ok(V::Ds(ds))
    }

    fn visit_map<A: serde::de::MapAccess<'de>>(self, mut a: A) -> Result<V, A::Error> {
        let mut t = Tu::default();
        while let Some(k) = a.next_key::<String>()? {
            let v = a.next_value_seed(DocV)?;
            match t.0.iter_mut().find(|(x, _)| *x == k) {
                Some((_, cu)) => *cu = v,
                None => t.0.push((Cow::Owned(k), v)),
            }
        }
        Ok(V::Tu(t))
    }
}

/// `json.loads(s)`; None = ValueError. Chữ mà Python đọc được còn serde_json thì không (NaN, số quá lớn, surrogate lẻ…) → KhongChac.
pub fn doc(s: &str) -> Kq<Option<V>> {
    let mut d = Deserializer::from_str(s);
    let kq = serde::de::DeserializeSeed::deserialize(DocV, &mut d).and_then(|v| d.end().map(|()| v));
    match kq {
        // số nguyên quá dài bị serde_json đọc thành số thực
        Ok(_) if so_dai(s) => khong_chac("JSON có số quá dài"),
        Ok(v) => Ok(Some(v)),
        Err(_) if la_json_rong(s) => khong_chac("JSON dạng lạ"),
        Err(_) => Ok(None),
    }
}

fn so_dai(s: &str) -> bool {
    s.split(|c: char| !c.is_ascii_digit()).any(|x| x.len() > 17)
}

/// Có thể là thứ chỉ Python đọc được.
fn la_json_rong(s: &str) -> bool {
    ["NaN", "Infinity", "\\u"].iter().any(|x| s.contains(x)) || s.matches(['[', '{']).count() > 100 || so_dai(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doc_giu_thu_tu() {
        let Some(V::Tu(t)) = doc(r#"{"b": 1, "a": [null, true, 1.5, "x"], "b": 2}"#).unwrap() else {
            panic!("không đọc được")
        };
        assert_eq!(t.0.iter().map(|x| x.0.as_ref()).collect::<Vec<_>>(), ["b", "a"]);
        assert!(matches!(t.lay("b"), Some(V::So(2))));
        assert!(doc("{").unwrap().is_none());
        assert!(doc("[] x").unwrap().is_none());
        assert!(doc("[NaN]").is_err());
        assert!(doc("99999999999999999999").is_err());
    }
}
