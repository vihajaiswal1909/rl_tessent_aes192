#!/usr/bin/env python3
# scripts/run_one.py
import os, sys, json, time
from dataclasses import dataclass

# make scripts/ available for import
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

try:
    from hybrid_cli_runner import fill_and_run, parse_run_stats
except Exception as e:
    raise ImportError("hybrid_cli_runner not available. Ensure scripts/hybrid_cli_runner.py exists.") from e

# Use DatasetWriter if available
try:
    from dataset_writer import DatasetWriter, make_run_record_from_parts
except Exception:
    # fallback simple functions
    def make_run_record_from_parts(run_dir, dofile_path, log_path, cfg, stats):
        return {
            "timestamp": int(time.time()),
            "dofile_path": dofile_path,
            "tessent_log": log_path,
            "scan_chains": cfg.get("scan_chains", ""),
            "test_points": cfg.get("test_points", ""),
            "coverage_effort": cfg.get("coverage_effort", ""),
            "compaction_effort": cfg.get("compaction_effort", ""),
            "redundancy_analysis": str(cfg.get("redundancy_analysis", "")),
            "max_patterns_limit": cfg.get("max_patterns_limit", ""),
            "stuck_coverage": stats.get("stuck", {}).get("stuck_coverage", 0.0),
            "trans_coverage": stats.get("trans", {}).get("transition_coverage", 0.0),
            "total_patterns": stats.get("total_patterns", 0),
            "cpu_time_s": stats.get("total_cpu", 0.0),
        }
    class DatasetWriter:
        def __init__(self, path="runs_dataset/runs.csv"):
            self.path = path
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        def append(self, rec):
            import csv
            header = list(rec.keys())
            exists = os.path.exists(self.path)
            with open(self.path, "a", newline='') as f:
                w = csv.DictWriter(f, fieldnames=header)
                if not exists:
                    w.writeheader()
                w.writerow(rec)

@dataclass
class SimpleCfg:
    scan_chains: int
    test_points: int
    coverage_effort: str = "high"
    compaction_effort: str = "high"
    redundancy_analysis: bool = True
    max_patterns_limit: int | None = None

def run_candidate(cfg: dict, run_tag: str, base_cfg: dict):
    run_cfg = SimpleCfg(
        scan_chains=int(cfg.get("scan_chains", 4)),
        test_points=int(cfg.get("test_points", 0)),
        coverage_effort=cfg.get("coverage_effort", "high"),
        compaction_effort=cfg.get("compaction_effort", "high"),
        redundancy_analysis=bool(cfg.get("redundancy_analysis", True)),
        max_patterns_limit=cfg.get("max_patterns_limit", None)
    )

    project_root = os.getcwd()
    out_root = base_cfg.get("output_dir", "output_hybrid")
    run_dir = os.path.join(project_root, out_root, f"run_{run_tag}")
    os.makedirs(run_dir, exist_ok=True)

    dofile_path, log_path = fill_and_run(run_dir, run_cfg, base_cfg, run_tag)
    stats = parse_run_stats(run_dir)

    # write dataset record
    record = make_run_record_from_parts(run_dir, dofile_path, log_path, cfg, stats)
    writer = DatasetWriter(path=os.path.join(project_root, "runs_dataset", "runs.csv"))
    writer.append(record)

    return {"run_dir": run_dir, "dofile": dofile_path, "tessent_log": log_path, "stats": stats}

if __name__ == "__main__":
    # simple CLI test (manual)
    with open(os.path.join(os.getcwd(), "config.json")) as f:
        base_cfg = json.load(f)
    cfg = {"scan_chains":4, "test_points":0}
    tag = f"manual_{int(time.time())}"
    res = run_candidate(cfg, tag, base_cfg)
    print("Run result:", res["stats"])
