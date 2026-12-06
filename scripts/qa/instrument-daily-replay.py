#!/usr/bin/env python3
"""Add phase clocks to an unpacked benchmark source tree before compiling it."""
import argparse
from pathlib import Path


CLOCKS = r"""
use std::io::Read;
use std::sync::{Mutex, atomic::{AtomicUsize, Ordering}};

struct Point {
    cpu: u64,
    wall: u64,
}
impl Point {
    fn read() -> Self {
        fn ns(clock: libc::clockid_t) -> u64 {
            let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
            // SAFETY: the OS writes one timespec through a valid mutable pointer.
            assert_eq!(unsafe { libc::clock_gettime(clock, &mut ts) }, 0);
            ts.tv_sec as u64 * 1_000_000_000 + ts.tv_nsec as u64
        }
        Self {
            cpu: ns(libc::CLOCK_PROCESS_CPUTIME_ID),
            wall: ns(libc::CLOCK_MONOTONIC),
        }
    }
}
struct Trace {
    start_cpu: u64,
    start_wall: u64,
    previous: Point,
    stage: &'static str,
    phases: Vec<(&'static str, u64, u64)>,
}
impl Trace {
    fn advance(&mut self, next: &'static str) {
        let point = Point::read();
        self.phases.push((self.stage, point.cpu - self.previous.cpu, point.wall - self.previous.wall));
        self.previous = point;
        self.stage = next;
    }
}
static TRACE: Mutex<Option<Trace>> = Mutex::new(None);
pub fn begin() {
    let point = Point::read();
    let mut trace = TRACE.lock().unwrap();
    assert!(trace.is_none());
    *trace = Some(Trace {
        start_cpu: point.cpu, start_wall: point.wall, previous: point,
        stage: "state_context", phases: Vec::with_capacity(12),
    });
}
static RECEIPT_COUNT: AtomicUsize = AtomicUsize::new(0);
pub fn stage(name: &'static str) {
    TRACE.lock().unwrap().as_mut().expect("active cycle").advance(name);
    if name == "receipt_sql" && RECEIPT_COUNT.fetch_add(1, Ordering::Relaxed) == 1
        && std::env::var("DAILY_REPLAY_BENCHMARK_PAUSE_RECEIPT").as_deref() == Ok("2")
    {
        eprintln!("{}", serde_json::json!({"event":"daily_replay_benchmark_pause","stage":name}));
        std::io::stdin().read_exact(&mut [0]).expect("fixture resumes receipt");
    }
}
pub fn finish() {
    let mut trace = TRACE.lock().unwrap().take().expect("active cycle");
    trace.advance("done");
    let phases: Vec<_> = trace.phases.iter().map(|(stage, cpu, wall)|
        serde_json::json!({"stage":stage, "cpu_ns":cpu, "wall_ns":wall})
    ).collect();
    eprintln!("{}", serde_json::json!({
        "event": "daily_replay_benchmark_cycle",
        "cpu_ns": trace.previous.cpu - trace.start_cpu,
        "wall_ns": trace.previous.wall - trace.start_wall,
        "completed_ns": trace.previous.wall,
        "phases": phases
    }));
}
"""


def insert_before(source, anchor, statement, count):
    lines = source.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.lstrip().startswith(anchor)]
    if len(matches) != count:
        raise ValueError(f"expected {count} instances of {anchor!r}, found {len(matches)}")
    for i in reversed(matches):
        indentation = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        lines.insert(i, f"{indentation}{statement}\n")
    return "".join(lines)


def instrument(root):
    library = root / "crates/job-queue/src"
    if root == Path(__file__).resolve().parents[2] or (root / ".git").exists():
        raise ValueError("use a disposable source archive")
    module = library / "daily_benchmark_clocks.rs"
    if module.exists():
        raise ValueError("source tree already instrumented")
    ingest = library / "owner_beta/runner/daily_ingest.rs"
    daemon = library / "bin/owner-beta-runner/daily.rs"
    cli = insert_before(daemon.read_text(), "let now = chrono::Utc::now();",
                        "job_queue::daily_benchmark_clocks::begin();", 1)
    cli = insert_before(cli, "match result {", "job_queue::daily_benchmark_clocks::finish();", 1)
    source = ingest.read_text()
    start = source.index("pub fn produce_daily_once(")
    end = source.index("fn check_orphan(", start)
    cycles = source[start:end]
    for anchor, stage, count in [
        ("let roots = Roots::open(config)?;", "historical_base", 2),
        ("let catalog = Catalog::read(", "catalog", 2),
        ("if catalog.incomplete().is_some()", "sealed_chain", 1),
        ("let current = match &committed {", "sealed_chain", 1),
        ("let captured = capture_raw(config,", "raw_capture", 2),
        ("let _refreshed = match", "source_refresh", 1),
        ("let refreshed = match", "source_refresh", 1),
        ("let projections = calendars(", "calendar", 2),
        ("let references: Vec<_>", "next_session", 1),
        ("let Some(next) = next", "decision", 1),
        ("for projection in &projections {", "calendar_sql", 1),
        ("let (content, verifier, expected_orphan)", "decision", 1),
        ("let outcome = cycle", "receipt_sql", 1),
        ("match result {", "finish", 1),
    ]:
        cycles = insert_before(cycles, anchor, f'crate::daily_benchmark_clocks::stage("{stage}");', count)
    sql_path = library / "owner_beta/runner/daily_admission.rs"
    sql_source = sql_path.read_text()
    begin_admit = sql_source.index("    pub async fn admit(")
    end_admit = sql_source.index("    pub async fn finish_failure(", begin_admit)
    admission = sql_source[begin_admit:end_admit]
    for anchor, stage in [
        ("let result: SqlOutcome = sqlx::query_as(", "receipt_query"),
        ("let outcome = match result.disposition", "receipt_guard"),
        ("transaction\n", "receipt_commit"),
        ("self.session.release().await?;", "receipt_release"),
    ]:
        admission = insert_before(admission, anchor, f'crate::daily_benchmark_clocks::stage("{stage}");', 1)
    if any(line.strip() == "revalidate()?;" for line in admission.splitlines()):
        admission = insert_before(admission, "revalidate()?;", 'crate::daily_benchmark_clocks::stage("receipt_custody");', 1)
    sql_path.write_text(sql_source[:begin_admit] + admission + sql_source[end_admit:])
    module.write_text(CLOCKS)
    with (library / "lib.rs").open("a") as stream:
        stream.write("\npub mod daily_benchmark_clocks;\n")
    daemon.write_text(cli)
    ingest.write_text(source[:start] + cycles + source[end:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    instrument(parser.parse_args().source.resolve())
