use serde::{Deserialize, Serialize};
use std::io::{self, Read};
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, ToSocketAddrs};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use url::Url;

const DEFAULT_TIMEOUT_MS: u64 = 8_000;
const DEFAULT_MAX_BYTES: usize = 2_000_000;
const DEFAULT_CONCURRENCY: usize = 8;
const MAX_REDIRECTS: usize = 3;
const USER_AGENT: &str = "EliLain-Intel-Fetch/0.1 (+https://github.com/Eli-Mira/EliLain-Intel-Public)";

#[derive(Debug, Deserialize)]
struct BatchRequest {
    urls: Vec<String>,
    #[serde(default = "default_timeout_ms")]
    timeout_ms: u64,
    #[serde(default = "default_max_bytes")]
    max_bytes: usize,
    #[serde(default = "default_concurrency")]
    max_concurrency: usize,
    #[serde(default)]
    allow_loopback_for_tests: bool,
}

fn default_timeout_ms() -> u64 {
    DEFAULT_TIMEOUT_MS
}
fn default_max_bytes() -> usize {
    DEFAULT_MAX_BYTES
}
fn default_concurrency() -> usize {
    DEFAULT_CONCURRENCY
}

#[derive(Debug, Serialize, Clone)]
struct FetchOutcome {
    url: String,
    final_url: String,
    ok: bool,
    status: u16,
    body: String,
    bytes: usize,
    elapsed_ms: u64,
    error: Option<String>,
    engine: &'static str,
}

fn is_global_ipv4(ip: Ipv4Addr) -> bool {
    let oct = ip.octets();
    let is_cgnat = oct[0] == 100 && (oct[1] & 0b1100_0000) == 64; // 100.64.0.0/10
    let is_benchmark = oct[0] == 198 && (oct[1] == 18 || oct[1] == 19);
    let is_doc = (oct[0] == 192 && oct[1] == 0 && oct[2] == 2)
        || (oct[0] == 198 && oct[1] == 51 && oct[2] == 100)
        || (oct[0] == 203 && oct[1] == 0 && oct[2] == 113);
    !(ip.is_private()
        || ip.is_loopback()
        || ip.is_link_local()
        || ip.is_broadcast()
        || ip.is_multicast()
        || ip.is_unspecified()
        || oct[0] == 0
        || oct[0] >= 240
        || is_cgnat
        || is_benchmark
        || is_doc)
}

fn is_global_ipv6(ip: Ipv6Addr) -> bool {
    if let Some(v4) = ip.to_ipv4_mapped() {
        return is_global_ipv4(v4);
    }
    let segs = ip.segments();
    let is_unique_local = (segs[0] & 0xfe00) == 0xfc00; // fc00::/7
    let is_link_local = (segs[0] & 0xffc0) == 0xfe80; // fe80::/10
    let is_doc = segs[0] == 0x2001 && segs[1] == 0x0db8;
    !(ip.is_loopback()
        || ip.is_multicast()
        || ip.is_unspecified()
        || is_unique_local
        || is_link_local
        || is_doc)
}

pub fn is_global_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => is_global_ipv4(v4),
        IpAddr::V6(v6) => is_global_ipv6(v6),
    }
}

fn validate_url(raw: &str, allow_loopback: bool) -> Result<Url, String> {
    let parsed = Url::parse(raw.trim()).map_err(|e| format!("SECURITY-BLOCK invalid_url: {e}"))?;
    match parsed.scheme() {
        "http" | "https" => {}
        s => return Err(format!("SECURITY-BLOCK disallowed_scheme: {s}")),
    }
    if !parsed.username().is_empty() || parsed.password().is_some() {
        return Err("SECURITY-BLOCK embedded_credentials".to_string());
    }
    let host = parsed
        .host_str()
        .ok_or_else(|| "SECURITY-BLOCK missing_host".to_string())?;
    let port = parsed.port_or_known_default().unwrap_or(443);

    let addrs: Vec<IpAddr> = (host, port)
        .to_socket_addrs()
        .map_err(|e| format!("dns_error: {e}"))?
        .map(|sa| sa.ip())
        .collect();

    if addrs.is_empty() {
        return Err("dns_error: no_addresses".to_string());
    }
    for ip in &addrs {
        if allow_loopback && ip.is_loopback() {
            continue;
        }
        if !is_global_ip(*ip) {
            return Err(format!("SECURITY-BLOCK non_global_ip: {ip}"));
        }
    }
    Ok(parsed)
}

fn fetch_single(
    raw_url: &str,
    timeout: Duration,
    max_bytes: usize,
    allow_loopback: bool,
) -> FetchOutcome {
    let started = Instant::now();
    let agent = ureq::AgentBuilder::new()
        .timeout_connect(timeout)
        .timeout_read(timeout)
        .timeout(timeout)
        .redirects(0)
        .user_agent(USER_AGENT)
        .build();

    let mut current = raw_url.to_string();
    for hop in 0..=MAX_REDIRECTS {
        let parsed = match validate_url(&current, allow_loopback) {
            Ok(u) => u,
            Err(err) => {
                return FetchOutcome {
                    url: raw_url.to_string(),
                    final_url: current,
                    ok: false,
                    status: 0,
                    body: String::new(),
                    bytes: 0,
                    elapsed_ms: started.elapsed().as_millis() as u64,
                    error: Some(err),
                    engine: "rust",
                };
            }
        };

        let resp = match agent.get(parsed.as_str()).call() {
            Ok(r) => r,
            Err(ureq::Error::Status(code, r)) => {
                return FetchOutcome {
                    url: raw_url.to_string(),
                    final_url: r.get_url().to_string(),
                    ok: false,
                    status: code,
                    body: String::new(),
                    bytes: 0,
                    elapsed_ms: started.elapsed().as_millis() as u64,
                    error: Some(format!("http_status_{code}")),
                    engine: "rust",
                };
            }
            Err(ureq::Error::Transport(t)) => {
                return FetchOutcome {
                    url: raw_url.to_string(),
                    final_url: current,
                    ok: false,
                    status: 0,
                    body: String::new(),
                    bytes: 0,
                    elapsed_ms: started.elapsed().as_millis() as u64,
                    error: Some(format!("transport_error: {t}")),
                    engine: "rust",
                };
            }
        };

        let status = resp.status();
        if (300..400).contains(&status) {
            if hop == MAX_REDIRECTS {
                return FetchOutcome {
                    url: raw_url.to_string(),
                    final_url: current,
                    ok: false,
                    status,
                    body: String::new(),
                    bytes: 0,
                    elapsed_ms: started.elapsed().as_millis() as u64,
                    error: Some("too_many_redirects".to_string()),
                    engine: "rust",
                };
            }
            if let Some(loc) = resp.header("location") {
                match parsed.join(loc) {
                    Ok(next) => {
                        current = next.to_string();
                        continue;
                    }
                    Err(e) => {
                        return FetchOutcome {
                            url: raw_url.to_string(),
                            final_url: current,
                            ok: false,
                            status,
                            body: String::new(),
                            bytes: 0,
                            elapsed_ms: started.elapsed().as_millis() as u64,
                            error: Some(format!("invalid_redirect: {e}")),
                            engine: "rust",
                        };
                    }
                }
            }
        }

        let mut buf = Vec::new();
        let limit = (max_bytes as u64).saturating_add(1);
        if let Err(e) = resp.into_reader().take(limit).read_to_end(&mut buf) {
            return FetchOutcome {
                url: raw_url.to_string(),
                final_url: current,
                ok: false,
                status,
                body: String::new(),
                bytes: 0,
                elapsed_ms: started.elapsed().as_millis() as u64,
                error: Some(format!("read_error: {e}")),
                engine: "rust",
            };
        }
        if buf.len() > max_bytes {
            return FetchOutcome {
                url: raw_url.to_string(),
                final_url: current,
                ok: false,
                status,
                body: String::new(),
                bytes: buf.len(),
                elapsed_ms: started.elapsed().as_millis() as u64,
                error: Some("response_too_large".to_string()),
                engine: "rust",
            };
        }

        let bytes = buf.len();
        let body = String::from_utf8_lossy(&buf).into_owned();
        return FetchOutcome {
            url: raw_url.to_string(),
            final_url: current,
            ok: (200..300).contains(&status),
            status,
            body,
            bytes,
            elapsed_ms: started.elapsed().as_millis() as u64,
            error: None,
            engine: "rust",
        };
    }

    FetchOutcome {
        url: raw_url.to_string(),
        final_url: current,
        ok: false,
        status: 0,
        body: String::new(),
        bytes: 0,
        elapsed_ms: started.elapsed().as_millis() as u64,
        error: Some("redirect_loop".to_string()),
        engine: "rust",
    }
}

fn run_batch(req: BatchRequest) -> Vec<FetchOutcome> {
    let total = req.urls.len();
    if total == 0 {
        return Vec::new();
    }
    let workers = req.max_concurrency.clamp(1, 24).min(total);
    let timeout = Duration::from_millis(req.timeout_ms.clamp(500, 30_000));
    let max_bytes = req.max_bytes.clamp(1_024, 10_000_000);
    let allow_loopback = req.allow_loopback_for_tests;

    let queue: Arc<Mutex<Vec<(usize, String)>>> = Arc::new(Mutex::new(
        req.urls.into_iter().enumerate().rev().collect(),
    ));
    let results: Arc<Mutex<Vec<Option<FetchOutcome>>>> =
        Arc::new(Mutex::new(vec![None; total]));

    std::thread::scope(|scope| {
        for _ in 0..workers {
            let q = Arc::clone(&queue);
            let out = Arc::clone(&results);
            scope.spawn(move || loop {
                let next = { q.lock().unwrap().pop() };
                let Some((idx, url)) = next else { break };
                let outcome = fetch_single(&url, timeout, max_bytes, allow_loopback);
                out.lock().unwrap()[idx] = Some(outcome);
            });
        }
    });

    let out = results
        .lock()
        .unwrap()
        .iter_mut()
        .map(|slot| slot.take().expect("every slot populated"))
        .collect();
    out
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--help" || a == "-h") {
        println!("intel-fetch 0.1.0 — concurrent SSRF-guarded JSON batch fetcher (stdin -> stdout)");
        return;
    }
    let mut input = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut input) {
        eprintln!("stdin read error: {e}");
        std::process::exit(2);
    }
    let req: BatchRequest = match serde_json::from_str(&input) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("invalid JSON request: {e}");
            std::process::exit(2);
        }
    };
    let outcomes = run_batch(req);
    match serde_json::to_string(&outcomes) {
        Ok(json) => println!("{json}"),
        Err(e) => {
            eprintln!("serialization error: {e}");
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use std::net::TcpListener;

    #[test]
    fn blocks_non_global_ips() {
        let blocked = [
            "127.0.0.1",
            "10.0.0.1",
            "172.16.0.5",
            "192.168.1.1",
            "169.254.169.254",
            "100.64.0.1",
            "0.0.0.0",
            "224.0.0.1",
            "::1",
            "fe80::1",
            "fc00::1",
        ];
        for s in blocked {
            let ip: IpAddr = s.parse().unwrap();
            assert!(!is_global_ip(ip), "expected blocked: {s}");
        }
        let allowed = ["1.1.1.1", "8.8.8.8", "140.82.112.4", "2606:4700:4700::1111"];
        for s in allowed {
            let ip: IpAddr = s.parse().unwrap();
            assert!(is_global_ip(ip), "expected allowed: {s}");
        }
    }

    #[test]
    fn rejects_ssrf_and_bad_schemes() {
        for bad in [
            "file:///etc/passwd",
            "ftp://example.com/a",
            "http://user:pass@1.1.1.1/",
            "http://127.0.0.1:8080/secret",
            "http://169.254.169.254/latest/meta-data/",
        ] {
            let res = validate_url(bad, false);
            assert!(res.is_err(), "expected error for {bad}");
            assert!(res.unwrap_err().starts_with("SECURITY-BLOCK"));
        }
    }

    #[test]
    fn concurrent_batch_preserves_order_and_respects_size_cap() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let handle = std::thread::spawn(move || {
            for _ in 0..2 {
                if let Ok((mut stream, _)) = listener.accept() {
                    let mut req_buf = [0u8; 512];
                    let _ = stream.read(&mut req_buf);
                    let req_str = String::from_utf8_lossy(&req_buf);
                    let body = if req_str.contains("/big") {
                        "X".repeat(4096)
                    } else {
                        "{\"ok\":true}".to_string()
                    };
                    let resp = format!(
                        "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    );
                    let _ = stream.write_all(resp.as_bytes());
                }
            }
        });

        let req = BatchRequest {
            urls: vec![
                format!("http://{addr}/ok"),
                format!("http://{addr}/big"),
            ],
            timeout_ms: 3000,
            max_bytes: 2048,
            max_concurrency: 2,
            allow_loopback_for_tests: true,
        };
        let out = run_batch(req);
        handle.join().unwrap();

        assert_eq!(out.len(), 2);
        assert!(out[0].ok);
        assert_eq!(out[0].status, 200);
        assert_eq!(out[0].body, "{\"ok\":true}");
        assert_eq!(out[0].engine, "rust");
        assert!(!out[1].ok);
        assert_eq!(out[1].error.as_deref(), Some("response_too_large"));
    }
}
