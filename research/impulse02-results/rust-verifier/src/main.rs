use serde::Deserialize;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::Read,
    path::{Component, Path},
};
type R<T> = Result<T, String>;
const CATS: [&str; 4] = ["copy", "edit", "json", "explain"];
const MODES: [&str; 4] = ["plain", "simple", "mod-default", "mod-dense"];
const TRANSFER: [usize; 4] = [1, 1, 3, 2];
const EXPECTED_MANIFEST: &str = "b8a94c1dce0003af194aca05de8aba1b4ceb3097bbe4e00f3d5e359a12fd624e";
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Timings {
    cache_n: u64,
    draft_n: Option<u64>,
    draft_n_accepted: Option<u64>,
    prompt_n: u64,
    prompt_ms: f64,
    prompt_per_token_ms: f64,
    prompt_per_second: f64,
    predicted_n: u64,
    predicted_ms: f64,
    predicted_per_token_ms: f64,
    predicted_per_second: f64,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Row {
    wall_s: f64,
    ttft_s: f64,
    tokens: Vec<u32>,
    timings: Timings,
    stop_type: String,
    split: String,
    category: String,
    mode: String,
    rep: usize,
    id: String,
    position: usize,
    model_ready_s: Option<f64>,
    rss_peak_kib: Option<u64>,
    loadavg: Option<[f64; 3]>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Freeze {
    mode: String,
    dev: BTreeMap<String, DevStat>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DevStat {
    parity: bool,
    median_block_wall_s: f64,
}
fn ensure(ok: bool, msg: &str) -> R<()> {
    if ok {
        Ok(())
    } else {
        Err(msg.to_string())
    }
}
fn read(path: &Path, cap: u64) -> R<Vec<u8>> {
    let md = fs::symlink_metadata(path).map_err(|e| format!("{}: {e}", path.display()))?;
    ensure(
        md.is_file() && md.len() <= cap,
        "not a regular file or data exceeds limit",
    )?;
    let mut b = Vec::new();
    fs::File::open(path)
        .map_err(|e| e.to_string())?
        .take(cap + 1)
        .read_to_end(&mut b)
        .map_err(|e| e.to_string())?;
    ensure(b.len() as u64 <= cap, "data exceeds limit")?;
    Ok(b)
}
fn median(mut a: Vec<f64>) -> f64 {
    a.sort_by(f64::total_cmp);
    let n = a.len();
    if n % 2 == 1 {
        a[n / 2]
    } else {
        (a[n / 2 - 1] + a[n / 2]) / 2.0
    }
}
fn p95(mut a: Vec<f64>) -> f64 {
    a.sort_by(f64::total_cmp);
    a[(95 * a.len()).div_ceil(100) - 1]
}
fn costs(a: &[&Row]) -> [f64; 3] {
    let mut d = [0.; 3];
    for r in a {
        d[r.rep] += r.wall_s;
    }
    d
}
fn block(a: &[&Row]) -> f64 {
    median(costs(a).to_vec())
}
fn sig<'a>(a: &[&'a Row]) -> BTreeMap<usize, BTreeSet<(&'a [u32], &'a str)>> {
    let mut o: BTreeMap<_, BTreeSet<_>> = BTreeMap::new();
    for r in a {
        o.entry(r.position)
            .or_default()
            .insert((r.tokens.as_slice(), r.stop_type.as_str()));
    }
    o
}
fn parity(a: &[&Row], b: &[&Row]) -> usize {
    let x = sig(a);
    let y = sig(b);
    x.iter()
        .filter(|(k, v)| v.len() == 1 && y.get(k) == Some(v))
        .count()
}
type Groups<'a> = BTreeMap<(usize, usize, usize), Vec<&'a Row>>;
fn g<'a>(groups: &'a Groups<'a>, s: usize, c: usize, m: usize) -> &'a [&'a Row] {
    &groups[&(s, c, m)]
}
fn same_num(a: f64, b: f64) -> bool {
    (a - b).abs() <= 1e-8 * b.abs().max(1.0)
}
fn metrics(gr: &Groups, map: [usize; 4]) -> Value {
    let mut cold = Vec::new();
    let mut warm = Vec::new();
    let mut ready = Vec::new();
    let mut ttft = Vec::new();
    let mut rss = None;
    let mut total = 0.;
    let mut par = 0;
    let mut stop: BTreeMap<String, usize> = BTreeMap::new();
    for (c, mode) in map.iter().enumerate() {
        let rs = g(gr, 1, c, *mode);
        total += block(rs);
        par += parity(g(gr, 1, c, 0), rs);
        for v in sig(rs).values() {
            let k = if v.len() == 1 {
                format!("stable_{}", v.first().unwrap().1)
            } else {
                "unstable".into()
            };
            *stop.entry(k).or_default() += 1;
        }
        for r in rs {
            ttft.push(r.ttft_s);
            rss = rss.max(r.rss_peak_kib);
            if r.position == 0 {
                cold.push(r.wall_s);
                ready.push(r.wall_s + r.model_ready_s.unwrap());
            } else {
                warm.push(r.wall_s);
            }
        }
    }
    let mapping: BTreeMap<_, _> = CATS
        .iter()
        .enumerate()
        .map(|(i, c)| (*c, MODES[map[i]]))
        .collect();
    json!({"policy":mapping,"parity":par,"distinct_stop_counts":stop,"sum_median_block_s":total,"first_median_s":median(cold),"cold_ready_plus_first_median_s":median(ready),"warm_median_s":median(warm.clone()),"warm_p95_s":p95(warm),"ttft_median_s":median(ttft),"peak_working_set_kib":rss})
}
fn empirical(gr: &Groups, a: [usize; 4], b: [usize; 4]) -> Value {
    let mut combos: Vec<Vec<(f64, f64)>> = Vec::new();
    let mut counts = [0usize; 3];
    for c in 0..4 {
        let x = costs(g(gr, 1, c, a[c]));
        let y = costs(g(gr, 1, c, b[c]));
        for i in 0..3 {
            counts[if x[i] < y[i] {
                0
            } else if x[i] == y[i] {
                1
            } else {
                2
            }] += 1;
        }
        let mut pairs = Vec::new();
        for i in 0..3 {
            for j in 0..3 {
                for k in 0..3 {
                    pairs.push((
                        median(vec![x[i], x[j], x[k]]),
                        median(vec![y[i], y[j], y[k]]),
                    ));
                }
            }
        }
        combos.push(pairs);
    }
    let mut v = Vec::with_capacity(531441);
    for x in &combos[0] {
        for y in &combos[1] {
            for z in &combos[2] {
                for w in &combos[3] {
                    v.push(100. * (1. - (x.0 + y.0 + z.0 + w.0) / (x.1 + y.1 + z.1 + w.1)));
                }
            }
        }
    }
    v.sort_by(f64::total_cmp);
    let n = v.len();
    json!({"paired_blocks":counts,"empirical_2p5":v[(0.025*(n-1) as f64).floor() as usize],"empirical_97p5":v[(0.975*(n-1) as f64).floor() as usize],"nonpositive_fraction":v.iter().filter(|x|**x<=0.).count() as f64/n as f64,"weighted_combinations":n,"not_population_ci":true})
}
fn replay(dir: &Path) -> R<Value> {
    let bytes = read(&dir.join("trials.jsonl"), 2 * 1024 * 1024)?;
    let content = std::str::from_utf8(&bytes).map_err(|e| e.to_string())?;
    let rows: Vec<Row> = content
        .lines()
        .map(|line| serde_json::from_str(line).map_err(|e| e.to_string()))
        .collect::<R<_>>()?;
    ensure(rows.len() == 288, "expected exactly 288 records")?;
    let mut gr: Groups = BTreeMap::new();
    for (r, expected) in rows.iter().zip(include_str!("order.tsv").lines()) {
        let key = format!(
            "{}\t{}\t{}\t{}\t{}\t{}",
            r.split, r.category, r.rep, r.mode, r.position, r.id
        );
        ensure(key == expected, "wrong seeded trial order or duplicate")?;
        ensure(
            r.wall_s.is_finite()
                && r.wall_s > 0.
                && r.wall_s <= 3600.
                && r.ttft_s > 0.
                && r.ttft_s <= r.wall_s
                && !r.tokens.is_empty()
                && r.tokens.len() <= 64
                && r.tokens.iter().all(|n| *n <= 151645)
                && r.timings.predicted_n == r.tokens.len() as u64
                && r.rss_peak_kib.is_some_and(|x| x > 0)
                && (r.stop_type != "limit" || r.tokens.len() == 64)
                && (r.stop_type != "eos" || r.tokens.last() == Some(&151645))
                && matches!(r.stop_type.as_str(), "eos" | "limit" | "word")
                && r.timings.cache_n == 0,
            "invalid time/token/stop/cache",
        )?;
        ensure(
            if r.position == 0 {
                r.model_ready_s
                    .is_some_and(|x| x.is_finite() && x > 0. && x <= 3600.)
            } else {
                r.model_ready_s.is_none()
            },
            "invalid model-ready time",
        )?;
        let t = &r.timings;
        ensure(
            match (t.draft_n, t.draft_n_accepted) {
                (Some(n), Some(a)) => a <= n,
                (None, None) => true,
                _ => false,
            },
            "invalid draft counts",
        )?;
        ensure(
            t.predicted_n <= 64
                && t.prompt_n > 0
                && [
                    t.prompt_ms,
                    t.prompt_per_token_ms,
                    t.prompt_per_second,
                    t.predicted_ms,
                    t.predicted_per_token_ms,
                    t.predicted_per_second,
                ]
                .iter()
                .all(|v| v.is_finite() && *v >= 0.),
            "invalid timing counters",
        )?;
        if let Some(load) = r.loadavg {
            ensure(
                load.iter().all(|x| x.is_finite() && *x >= 0.),
                "invalid loadavg",
            )?;
        }
        let s = usize::from(r.split == "holdout");
        let c = CATS.iter().position(|v| *v == r.category).unwrap();
        let m = MODES.iter().position(|v| *v == r.mode).unwrap();
        gr.entry((s, c, m)).or_default().push(r);
    }
    let freeze_bytes = read(&dir.join("frozen_policy.json"), 65536)?;
    let saved: BTreeMap<String, Freeze> =
        serde_json::from_slice(&freeze_bytes).map_err(|e| e.to_string())?;
    ensure(saved.len() == 4, "wrong freeze categories")?;
    let mut dev = [0; 4];
    for c in 0..4 {
        let baseline = g(&gr, 0, c, 0);
        let f = saved.get(CATS[c]).ok_or("missing freeze category")?;
        ensure(f.dev.len() == 4, "wrong freeze modes")?;
        let mut best = f64::INFINITY;
        for (m, mode) in MODES.iter().enumerate() {
            let rs = g(&gr, 0, c, m);
            let b = block(rs);
            let p = parity(baseline, rs) == 3;
            let saved = f.dev.get(*mode).ok_or("missing mode")?;
            ensure(
                p == saved.parity && same_num(b, saved.median_block_wall_s),
                "forged freeze metrics",
            )?;
            if p && b <= 0.97 * block(baseline) && b < best {
                dev[c] = m;
                best = b;
            }
        }
        ensure(f.mode == MODES[dev[c]], "wrong frozen policy")?;
    }
    let actual = [
        sha(&bytes),
        sha(&freeze_bytes),
        sha(&read(&dir.join("meta.json"), 65536)?),
        sha(&read(&dir.join("summary.json"), 65536)?),
    ];
    const WINDOWS: [&str; 4] = [
        "36cbf373bde7e3c33385980971f2b57ca356ed255d0e71fc7a8c15f7c5e2400c",
        "7f2368c6c532cd5a2fa2a7325ff093763ffcfb491af3dbac5fdae27c6f778f7a",
        "903e3006d6184bdca5bb3c388c257498ef64eb7472ebbd2d329b5a5080c80e03",
        "6ac5a6ed967a59e248a65c4ff3220cc694a1f0c790b71750cffa23fb03d1d76d",
    ];
    const LINUX: [&str; 4] = [
        "41a4756424f23cc5798761256dae9156ce24bc7a50e3830d5f641f8e624a5289",
        "7e8150a47b5b0ac03210984ae951a891c65f5072ae7f97efa7e45e28e91ffb4f",
        "38889d3a955e43d84cc504a57f1a6925bf34ef8d0a5fd2dd8588a3f4ee6508e3",
        "46ac71c815dc926b5edbfc7e7adb87c1ecb1ab67d5bd16c023028ced6f072279",
    ];
    ensure(
        actual.iter().map(String::as_str).eq(WINDOWS)
            || actual.iter().map(String::as_str).eq(LINUX),
        "raw data, freeze, metadata or summary does not match the pinned 0.2 snapshot",
    )?;
    let mut policies: BTreeMap<&str, [usize; 4]> = MODES
        .iter()
        .enumerate()
        .map(|(i, m)| (*m, [i; 4]))
        .collect();
    policies.insert("transfer-linux", TRANSFER);
    policies.insert("selected-dev", dev);
    let mut out: BTreeMap<&str, Value> = policies
        .iter()
        .map(|(k, p)| (*k, metrics(&gr, *p)))
        .collect();
    let best = MODES
        .iter()
        .filter(|m| out[**m]["parity"] == 12)
        .min_by(|a, b| {
            out[**a]["sum_median_block_s"]
                .as_f64()
                .unwrap()
                .total_cmp(&out[**b]["sum_median_block_s"].as_f64().unwrap())
        })
        .ok_or("no parity baseline")?;
    for k in policies.keys() {
        for base in ["plain", *best] {
            if *k == base {
                continue;
            }
            let a = &out[k];
            let b = &out[base];
            let x = if a["parity"] == 12 && b["parity"] == 12 {
                json!(
                    100. * (1.
                        - a["sum_median_block_s"].as_f64().unwrap()
                            / b["sum_median_block_s"].as_f64().unwrap())
                )
            } else {
                Value::Null
            };
            out.get_mut(k).unwrap()[format!("reduction_vs_{base}_percent")] = x;
        }
    }
    for k in ["transfer-linux", "selected-dev"] {
        let a = policies[k];
        let v = out.get_mut(k).unwrap();
        v["empirical_vs_plain"] = empirical(&gr, a, [0; 4]);
        v["empirical_vs_best_fixed"] = empirical(&gr, a, policies[*best]);
    }
    Ok(json!({"best_parity_fixed":best,"policies":out}))
}
fn sha(b: &[u8]) -> String {
    format!("{:x}", Sha256::digest(b))
}
fn check(dir: &Path) -> R<Value> {
    let manifest = read(&dir.join("SHA256SUMS-combined"), 16384)?;
    ensure(
        sha(&manifest) == EXPECTED_MANIFEST,
        "manifest does not match pinned research snapshot",
    )?;
    let content = std::str::from_utf8(&manifest).map_err(|e| e.to_string())?;
    let mut count = 0;
    for entry in content.lines() {
        let (digest, name) = entry.split_once("  ").ok_or("malformed manifest")?;
        let rel = Path::new(name);
        ensure(
            rel.components().all(|x| matches!(x, Component::Normal(_))),
            "unsafe relative path",
        )?;
        let mut path = dir.to_path_buf();
        for piece in rel.components() {
            path.push(piece);
            ensure(
                !fs::symlink_metadata(&path)
                    .map_err(|e| e.to_string())?
                    .file_type()
                    .is_symlink(),
                "symlink forbidden",
            )?;
        }
        ensure(
            sha(&read(&path, 5 * 1024 * 1024)?) == digest,
            &format!("SHA mismatch: {name}"),
        )?;
        count += 1;
    }
    let linux = replay(&dir.join("linux-source/linux-results"))?;
    let windows = replay(&dir.join("windows"))?;
    Ok(
        json!({"manifest_entries":count,"linux":linux,"windows":windows,"scope":"stored numeric replay; no inference"}),
    )
}
fn main() {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if args.is_empty() || args[0] == "--help" || args[0] == "-h" {
        println!("IMPULSE Verify — проверка сохранённых измерений / offline replay\n  impulse-verify check <results-directory>  # SHA + обе ОС\n  impulse-verify replay <linux-results|windows-directory>  # JSON, 288 строк\nНе запускает модель / no inference. Только данные IMPULSE 0.2.");
        return;
    }
    let answer = if args.len() == 2 && args[0] == "check" {
        check(Path::new(&args[1]))
    } else if args.len() == 2 && args[0] == "replay" {
        replay(Path::new(&args[1]))
    } else {
        Err("Используйте --help / Use --help".into())
    };
    match answer {
        Ok(value) => println!("{}", serde_json::to_string_pretty(&value).unwrap()),
        Err(e) => {
            eprintln!("Проверка не пройдена / Verification failed: {e}");
            std::process::exit(1);
        }
    }
}
