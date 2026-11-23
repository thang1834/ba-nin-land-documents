//! JSON giữ thứ tự khóa như dict của Python (phan_loai.json, file ca). serde_json mặc định xếp khóa theo chữ cái, còn bật
//! `preserve_order` thì đổi cả workspace — nên có kiểu riêng.

use std::fmt;

use serde::de::{self, Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use serde::ser::{Serialize, SerializeMap, SerializeSeq, Serializer};

#[derive(Debug, Clone, PartialEq, Default)]
pub enum J {
    #[default]
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(String),
    List(Vec<J>),
    Dict(Vec<(String, J)>),
}

impl J {
    pub fn dict() -> J {
        J::Dict(Vec::new())
    }

    /// `d[k]` (khóa không có → None)
    pub fn lay(&self, k: &str) -> Option<&J> {
        match self {
            J::Dict(d) => d.iter().find(|(x, _)| x == k).map(|(_, v)| v),
            _ => None,
        }
    }

    /// `d[k] = v`: khóa đã có thì thay tại chỗ, chưa có thì thêm cuối (như dict của Python).
    pub fn dat(&mut self, k: &str, v: impl Into<J>) {
        if let J::Dict(d) = self {
            let v = v.into();
            match d.iter_mut().find(|(x, _)| x == k) {
                Some(o) => o.1 = v,
                None => d.push((k.to_string(), v)),
            }
        }
    }

    pub fn lay_mut(&mut self, k: &str) -> Option<&mut J> {
        match self {
            J::Dict(d) => d.iter_mut().find(|(x, _)| x == k).map(|(_, v)| v),
            _ => None,
        }
    }

    pub fn chu(&self) -> Option<&str> {
        match self {
            J::Str(s) => Some(s),
            _ => None,
        }
    }

    pub fn so(&self) -> Option<i64> {
        match self {
            J::Int(n) => Some(*n),
            _ => None,
        }
    }

    pub fn ds(&self) -> &[J] {
        match self {
            J::List(v) => v,
            _ => &[],
        }
    }

    pub fn cap(&self) -> &[(String, J)] {
        match self {
            J::Dict(d) => d,
            _ => &[],
        }
    }

    pub fn la_null(&self) -> bool {
        matches!(self, J::Null)
    }
}

impl From<&str> for J {
    fn from(s: &str) -> J {
        J::Str(s.to_string())
    }
}
impl From<String> for J {
    fn from(s: String) -> J {
        J::Str(s)
    }
}
impl From<i64> for J {
    fn from(n: i64) -> J {
        J::Int(n)
    }
}
impl From<usize> for J {
    fn from(n: usize) -> J {
        J::Int(i64::try_from(n).unwrap_or(i64::MAX))
    }
}
impl From<bool> for J {
    fn from(b: bool) -> J {
        J::Bool(b)
    }
}
impl From<Vec<J>> for J {
    fn from(v: Vec<J>) -> J {
        J::List(v)
    }
}
impl From<Vec<String>> for J {
    fn from(v: Vec<String>) -> J {
        J::List(v.into_iter().map(J::Str).collect())
    }
}
impl<T: Into<J>> From<Option<T>> for J {
    fn from(v: Option<T>) -> J {
        v.map_or(J::Null, Into::into)
    }
}

impl Serialize for J {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            J::Null => s.serialize_unit(),
            J::Bool(b) => s.serialize_bool(*b),
            J::Int(n) => s.serialize_i64(*n),
            J::Float(x) => s.serialize_f64(*x),
            J::Str(t) => s.serialize_str(t),
            J::List(v) => {
                let mut q = s.serialize_seq(Some(v.len()))?;
                for x in v {
                    q.serialize_element(x)?;
                }
                q.end()
            }
            J::Dict(d) => {
                let mut m = s.serialize_map(Some(d.len()))?;
                for (k, v) in d {
                    m.serialize_entry(k, v)?;
                }
                m.end()
            }
        }
    }
}

struct Tham;

impl<'de> Visitor<'de> for Tham {
    type Value = J;

    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("JSON")
    }
    fn visit_unit<E>(self) -> Result<J, E> {
        Ok(J::Null)
    }
    fn visit_none<E>(self) -> Result<J, E> {
        Ok(J::Null)
    }
    fn visit_some<D: Deserializer<'de>>(self, d: D) -> Result<J, D::Error> {
        J::deserialize(d)
    }
    fn visit_bool<E>(self, b: bool) -> Result<J, E> {
        Ok(J::Bool(b))
    }
    fn visit_i64<E>(self, n: i64) -> Result<J, E> {
        Ok(J::Int(n))
    }
    fn visit_u64<E: de::Error>(self, n: u64) -> Result<J, E> {
        i64::try_from(n).map(J::Int).map_err(|_| E::custom("số nguyên quá 64 bit"))
    }
    fn visit_f64<E>(self, x: f64) -> Result<J, E> {
        Ok(J::Float(x))
    }
    fn visit_str<E>(self, s: &str) -> Result<J, E> {
        Ok(J::Str(s.to_string()))
    }
    fn visit_string<E>(self, s: String) -> Result<J, E> {
        Ok(J::Str(s))
    }
    fn visit_seq<A: SeqAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
        let mut v = Vec::new();
        while let Some(x) = a.next_element()? {
            v.push(x);
        }
        Ok(J::List(v))
    }
    fn visit_map<A: MapAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
        let mut d: Vec<(String, J)> = Vec::new();
        while let Some((k, v)) = a.next_entry::<String, J>()? {
            // khóa lặp: giá trị sau thắng, vị trí của lần đầu (json.loads)
            match d.iter_mut().find(|(x, _)| *x == k) {
                Some(o) => o.1 = v,
                None => d.push((k, v)),
            }
        }
        Ok(J::Dict(d))
    }
}

impl<'de> Deserialize<'de> for J {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<J, D::Error> {
        d.deserialize_any(Tham)
    }
}
