mod land;
mod route;
use land::*;
use route::*;
use std::{env, fs, thread, time::Instant};
fn rd<T: Copy>(p: &str) -> Vec<T> { let b = fs::read(p).unwrap(); let n = b.len() / std::mem::size_of::<T>(); let mut v: Vec<T> = Vec::with_capacity(n); unsafe { std::ptr::copy_nonoverlapping(b.as_ptr(), v.as_mut_ptr() as *mut u8, n * std::mem::size_of::<T>()); v.set_len(n); } v }
pub fn wr<T>(p: &str, v: &[T]) { fs::write(p, unsafe { std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) }).unwrap(); }
pub struct Data { pub t: Vec<u32>, pub p: Vec<P>, pub start: Vec<u32>, pub seg: Vec<u32>, pub off: Vec<u32>, pub way: Vec<P>, pub gap: Vec<u32> }
impl Data {
    fn load(d: &str, routes: &str) -> Data {
        let (la, lo): (Vec<i32>, Vec<i32>) = (rd(&format!("{d}/lat.bin")), rd(&format!("{d}/lon.bin"))); let r: Vec<u32> = rd(routes);
        let (n, m, g) = (r[0] as usize, r[1] as usize, r[2] as usize); let mut o = 3; let mut take = |k: usize| { let v = r[o..o + k].to_vec(); o += k; v };
        let (seg, off, a, b, gap) = (take(n), take(n + 1), take(m), take(m), take(g)); let q = |v: u32| v as i32 as f64 * 1e-5;
        Data { t: rd(&format!("{d}/t.bin")), p: la.iter().zip(&lo).map(|(a, b)| [*b as f64 * 1e-5, *a as f64 * 1e-5]).collect(), start: rd(&format!("{d}/start.bin")), seg, off, way: a.iter().zip(&b).map(|(a, b)| [q(*b), q(*a)]).collect(), gap }
    }
    fn pts(&self, r: usize) -> Vec<P> { let j = self.seg[r] as usize; let mut v = vec![self.p[j]]; v.extend_from_slice(&self.way[self.off[r] as usize..self.off[r + 1] as usize]); v.push(self.p[j + 1]); v }
}
// check <work> <routes.bin> <out>: for every hop: kind (0 none: last fix of a track, 1 straight, 2 routed, 3 gap) and its land runs
fn check(d: &str, routes: &str, out: &str) {
    let t0 = Instant::now(); let l = Land::load(d); let x = Data::load(d, routes); eprintln!("loaded {:.1?}", t0.elapsed()); let n = x.p.len();
    let mut kind = vec![1u8; n]; for &s in &x.start[1..] { kind[s as usize - 1] = 0; } let mut ri = vec![u32::MAX; n]; for (r, &j) in x.seg.iter().enumerate() { kind[j as usize] = 2; ri[j as usize] = r as u32; } for &j in &x.gap { kind[j as usize] = 3; }
    let mut res = vec![[0f32; 6]; n]; let ch = 4096;
    let it = std::sync::Mutex::new(res.chunks_mut(ch).enumerate());
    thread::scope(|s| { for _ in 0..16 { s.spawn(|| loop { let Some((c, v)) = it.lock().unwrap().next() else { break }; for (k, o) in v.iter_mut().enumerate() { let j = c * ch + k; if kind[j] == 0 { *o = [if l.at(x.p[j]) { 1.0 } else { 0.0 }, 0., 0., 0., 0., 0.]; continue; }
        let r = if kind[j] == 2 { l.runs(&x.pts(ri[j] as usize)) } else { l.runs(&[x.p[j], x.p[j + 1]]) }; *o = [r.max as f32, r.total as f32, r.first as f32, r.last as f32, r.len as f32, r.inner as f32]; } }); } });
    wr(&format!("{out}_kind.bin"), &kind); wr(&format!("{out}_runs.bin"), &res); eprintln!("checked {:.1?}", t0.elapsed());
}
// a route kept from before, with only its bad legs replaced; None if that does not work out
fn mend(nav: &Nav, v: &[P], lim: f64) -> Option<Vec<P>> {
    let n = v.len(); let mut keep: Vec<usize> = (0..n).filter(|&i| i == 0 || i == n - 1 || !nav.land.at(v[i])).collect(); keep.dedup(); let mut o = vec![v[0]];
    for w in keep.windows(2) { let (a, b) = (v[w[0]], v[w[1]]); if !nav.ok(&[a, b]) { let d = dist(a, b); o.extend(nav.path(a, b, (d * 6.0).max(d + 60_000.0).min(lim))?); } o.push(b); }
    Some(o) }
fn trim(nav: &Nav, v: &mut Vec<P>) -> bool {   // the hairpin rule: a first or last leg that doubles back (> 150 degrees) goes if the shortcut is on water
    let mut any = false;
    loop { let n = v.len(); let mut hit = false; if n > 2 && turn(v[0], v[1], v[2]) > 150.0 && nav.ok(&[v[0], v[2]]) { v.remove(1); hit = true; }
        let n = v.len(); if n > 2 && turn(v[n - 3], v[n - 2], v[n - 1]) > 150.0 && nav.ok(&[v[n - 3], v[n - 1]]) { v.remove(n - 2); hit = true; } if !hit { return any; } any = true; let _ = n; } }
const MAXH: f64 = 72.0;
// solve <work> <routes.bin> <new routes.bin> <log>: a water-only path for every hop that crosses land and is at most 3 days long; the others become gaps
fn solve(d: &str, routes: &str, out: &str, log: &str) {
    let t0 = Instant::now(); let x = Data::load(d, routes); let nav = Nav::new(Land::load(d)); let n = x.p.len(); eprintln!("loaded {:.1?}", t0.elapsed());
    let mut last = vec![false; n]; for &s in &x.start[1..] { last[s as usize - 1] = true; } let mut ri = vec![u32::MAX; n]; for (r, &j) in x.seg.iter().enumerate() { ri[j as usize] = r as u32; } let mut wasgap = vec![false; n]; for &j in &x.gap { wasgap[j as usize] = true; }
    // result per hop: 0 straight, 1 route kept, 2 mended, 3 new route, 4 gap: too long in time, 5 gap: no water path, 6 gap: too fast or too roundabout, 9 none
    let at = std::sync::atomic::AtomicUsize::new(0); let ch = 512; let all: std::sync::Mutex<Vec<(u32, u8, Vec<P>)>> = Default::default();
    thread::scope(|s| { for _ in 0..16 { s.spawn(|| { let mut o: Vec<(u32, u8, Vec<P>)> = vec![]; loop { let c = at.fetch_add(ch, std::sync::atomic::Ordering::Relaxed); if c >= n { break; }
        for j in c..(c + ch).min(n) { if last[j] { continue; } let (a, b) = (x.p[j], x.p[j + 1]); let h = (x.t[j + 1] - x.t[j]) as f64 / 3600.0; let d = dist(a, b);
            if d > 60.0 * 1852.0 * h + 2000.0 { continue; }   // conflicting fixes: the viewer draws no line
            let had = ri[j] != u32::MAX; if !had && nav.ok(&[a, b]) { continue; }
            if h > MAXH { o.push((j as u32, 4, vec![])); continue; }
            let lim = (30.0 * 1852.0 * h).min((8.0 * d).max(d + 300_000.0)); let mut got = None;
            if had { let v = x.pts(ri[j] as usize); if nav.ok(&v) { got = Some((1, v)); } else if let Some(v) = mend(&nav, &v, lim) { if length(&v) <= lim && nav.ok(&v) { got = Some((2, v)); } } }
            if got.is_none() { if let Some(m) = nav.path(a, b, lim) { let mut v = vec![a]; v.extend(m); v.push(b); got = Some((3, v)); } }
            match got { None => o.push((j as u32, 5, vec![])), Some((k, mut v)) => { trim(&nav, &mut v); for p in v.iter_mut() { p[0] = (wrap(p[0]) * 1e5).round() / 1e5; p[1] = (p[1] * 1e5).round() / 1e5; }
                if length(&v) > lim { o.push((j as u32, 6, vec![])) } else if v.len() == 2 && nav.ok(&v) { o.push((j as u32, 0, vec![])) } else if !nav.ok(&v) { o.push((j as u32, 5, vec![])) } else { v.pop(); v.remove(0); o.push((j as u32, k, v)) } } } }
        if c % (1 << 18) == 0 { eprintln!("{c} {:.0?}", t0.elapsed()); } } all.lock().unwrap().append(&mut o); }); } });
    let mut r = all.into_inner().unwrap(); r.sort_by_key(|q| q.0); let (mut seg, mut off, mut la, mut lo, mut gap, mut lg) = (vec![], vec![0u32], vec![], vec![], vec![], vec![]); let mut cnt = [0; 10];
    for (j, k, v) in &r { cnt[*k as usize] += 1; lg.push(*j); lg.push(*k as u32 | (wasgap[*j as usize] as u32) << 8 | ((ri[*j as usize] != u32::MAX) as u32) << 9); if (1..=3).contains(k) { seg.push(*j); for p in v { la.push((p[1] * 1e5).round() as i32 as u32); lo.push((p[0] * 1e5).round() as i32 as u32); } off.push(la.len() as u32); } else if *k >= 4 { gap.push(*j); } }
    eprintln!("straight after all {}, kept {}, mended {}, new {}, gap >3 days {}, gap no path {}, gap too fast/roundabout {}, {:.1?}", cnt[0], cnt[1], cnt[2], cnt[3], cnt[4], cnt[5], cnt[6], t0.elapsed());
    let mut f = vec![seg.len() as u32, la.len() as u32, gap.len() as u32]; for v in [&seg, &off, &la, &lo, &gap] { f.extend_from_slice(v); } wr(out, &f); wr(log, &lg);
}
fn main() { let a: Vec<String> = env::args().collect(); match a[1].as_str() { "check" => check(&a[2], &a[3], &a[4]), "solve" => solve(&a[2], &a[3], &a[4], &a[5]), _ => panic!("check <work> <routes> <out>") } }
