"""
Minimal dataset writer used by hybrid_driver / adapters.
Provides:
- DatasetWriter(path="runs_dataset/runs.csv")
- make_run_record_from_parts(run_dir, dofile_path, log_path, cfg, stats)
This is intentionally small and robust: if extra fields exist they are preserved.
"""
import csv, os, time
from typing import Dict, Any

DEFAULT_CSV = "runs_dataset/runs.csv"
DEFAULT_HEADER = [
    "timestamp",
    "dofile_path",
    "tessent_log",
    "scan_chains",
    "test_points",
    "coverage_effort",
    "compaction_effort",
    "redundancy_analysis",
    "max_patterns_limit",
    "stuck_coverage",
    "trans_coverage",
    "total_patterns",
    "cpu_time_s"
]

class DatasetWriter:
    def __init__(self, path: str = DEFAULT_CSV, header: list = None):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.header = header or DEFAULT_HEADER
        # ensure file exists with header
        if not os.path.exists(self.path):
            with open(self.path, "w", newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.header)
                writer.writeheader()

    def append(self, record: Dict[str, Any]):
        # add missing keys with empty string
        row = {k: record.get(k, "") for k in self.header}
        # append row
        with open(self.path, "a", newline='') as f:
            writer = csv.DictWriter(f, fieldnames=self.header)
            writer.writerow(row)

def make_run_record_from_parts(run_dir: str, dofile_path: str, log_path: str,
                               cfg: Dict[str,Any], stats: Dict[str,Any]) -> Dict[str,Any]:
    """
    Build a canonical run-record dict from the parts.
    Expected stats structure (flexible):
      stats = {
        "stuck": {"stuck_coverage": float, "patterns": int, "cpu_time": float},
        "trans": {"transition_coverage": float, "patterns": int, "cpu_time": float},
        "total_patterns": int,
        "total_cpu": float
      }
    If fields are missing we default to 0 or empty.
    """
    ts = int(time.time())
    stuck_cov = 0.0
    trans_cov = 0.0
    total_patterns = 0
    total_cpu = 0.0

    # try multiple field locations for robustness
    try:
        if isinstance(stats.get("stuck"), dict):
            stuck_cov = stats["stuck"].get("stuck_coverage", stats["stuck"].get("coverage", 0.0))
        else:
            stuck_cov = float(stats.get("stuck", 0.0))
    except Exception:
        stuck_cov = 0.0

    try:
        if isinstance(stats.get("trans"), dict):
            trans_cov = stats["trans"].get("transition_coverage", stats["trans"].get("coverage", 0.0))
        else:
            trans_cov = float(stats.get("trans", 0.0))
    except Exception:
        trans_cov = 0.0

    # total patterns and cpu
    if "total_patterns" in stats:
        total_patterns = int(stats.get("total_patterns", 0))
    else:
        # try sum of both
        p = 0
        if isinstance(stats.get("stuck"), dict):
            p += int(stats["stuck"].get("patterns", 0))
        if isinstance(stats.get("trans"), dict):
            p += int(stats["trans"].get("patterns", 0))
        total_patterns = p

    if "total_cpu" in stats:
        total_cpu = float(stats.get("total_cpu", 0.0))
    else:
        cpu = 0.0
        if isinstance(stats.get("stuck"), dict):
            cpu += float(stats["stuck"].get("cpu_time", 0.0))
        if isinstance(stats.get("trans"), dict):
            cpu += float(stats["trans"].get("cpu_time", 0.0))
        total_cpu = cpu

    rec = {
        "timestamp": ts,
        "dofile_path": dofile_path or "",
        "tessent_log": log_path or "",
        "scan_chains": cfg.get("scan_chains", ""),
        "test_points": cfg.get("test_points", ""),
        "coverage_effort": cfg.get("coverage_effort", ""),
        "compaction_effort": cfg.get("compaction_effort", ""),
        "redundancy_analysis": str(cfg.get("redundancy_analysis", "")),
        "max_patterns_limit": cfg.get("max_patterns_limit", ""),
        "stuck_coverage": round(float(stuck_cov), 4),
        "trans_coverage": round(float(trans_cov), 4),
        "total_patterns": int(total_patterns),
        "cpu_time_s": float(total_cpu)
    }
    return rec