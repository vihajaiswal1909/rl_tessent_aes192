#!/usr/bin/env python3
# scripts/hybrid_cli_runner.py
"""
Standalone hybrid runner:
- fill_and_run(run_dir, run_cfg, base_cfg, run_tag) -> (dofile_path, log_path)
- parse_run_stats(run_dir) -> stats dict
Designed to be independent of package imports.
"""
import os
import re
import subprocess
import json
import time
from typing import Tuple, Dict, Any

# Configure these defaults or override via environment
TESSENT_BIN = os.environ.get("TESSENT_BIN", "/usr/local/tools/tessent_2023.4/bin/tessent")
MGLS_LICENSE = os.environ.get("MGLS_LICENSE", "1717@enlicense4.eas.asu.edu")
MENTOR_LD_LIB = os.environ.get("MENTOR_LD_LIB", os.path.expanduser("~/anaconda3/lib"))

# Minimal DOFILE template. Use placeholders for Python .format()
DOFILE_TEMPLATE = """// Hybrid CLI generated DOFILE
set_context dft -scan -no_rtl -design_id {design_id}_scan_insert_{run_tag}
set_tsdb_output_directory {output_dir}/tsdb_{run_tag}

// Setup and read
set_system_mode setup
catch {{ delete_design {design_name} }}
catch {{ delete_design -force {design_name} }}
catch {{ read_verilog -force {verilog_file} }}
catch {{ read_verilog {verilog_file} }}
read_cell_library {cell_library}
set_current_design {design_name}
set_design_level physical_block

{test_points_section}

// Prepare for scan insertion
set_system_mode setup
set_context dft -scan -no_rtl -design_id {design_id}_scan_insert_{run_tag}
set_tsdb_output_directory {output_dir}/tsdb_{run_tag}

// Ensure any previous design with the same name is removed first
catch {{ delete_design {design_name} }}
catch {{ delete_design -force {design_name} }}

// Read the netlist, force to overwrite if necessary
read_verilog -force {verilog_file}
read_cell_library {cell_library}
set_current_design {design_name}


add_clocks 0 clk
add_input_constraints rst -C0
set_test_logic -reset on
set_scan_signals -tclk clk
set_system_mode analysis

add_scan_mode unwrapped_mode -chain_count {scan_chain_count}
analyze_scan_chains
insert_test_logic
report_scan_chains

write_design -output_file {output_dir}/dft_inserted/{design_name}_scan.v -modules {design_name} -hierarchical -replace
write_core_description {output_dir}/{design_name}.tcd -replace

// ATPG: stuck pass
set_context patterns -scan
import_scan_mode unwrapped_mode
set_system_mode setup
catch {{ delete_input_constraints rst }}
add_input_constraints rst -C0

set_pattern_type -sequential 10
set_system_mode analysis
set_fault_type stuck
add_faults -all
{max_patterns_command}
{redundancy_flag}
create_patterns -coverage_effort {coverage_effort} -compaction_effort {compaction_effort}
write_patterns {output_dir}/{design_name}_stuck.wgl -replace
report_statistics -detail > {output_dir}/stats_stuck.rpt

// ATPG: transition pass
set_system_mode analysis
delete_faults -all
set_fault_type transition
set_pattern_type -sequential 5
set_system_mode analysis
add_faults -all
create_patterns -coverage_effort {coverage_effort} -compaction_effort {compaction_effort}
write_patterns {output_dir}/{design_name}_trans.wgl -replace
report_statistics -detail > {output_dir}/stats_trans.rpt

exit
"""

def _build_test_points_section(test_points: int, design_name: str) -> str:
    if not test_points or int(test_points) <= 0:
        return "// No Test Points"
    return (
        "set_context dft -test_points -no_rtl\n"
        f"set_current_design {design_name}\n"
        "add_clocks 0 clk\n"
        "add_input_constraints rst -C0\n"
        "set_test_logic -reset on\n"
        f"set_test_point_analysis_options -total_number {int(test_points)}\n"
        "set_system_mode analysis\n"
        "analyze_test_points\n"
        "insert_test_logic\n"
    )

def fill_and_run(run_dir: str, run_cfg: Any, base_cfg: Dict[str, Any], run_tag: str) -> Tuple[str, str]:
    """
    Create DOFILE and run Tessent. Returns (dofile_path, tessent_log_path).
    run_cfg: object with attributes scan_chains, test_points, coverage_effort, compaction_effort, redundancy_analysis, max_patterns_limit
    base_cfg: dict loaded from config.json (must contain design_name, verilog_file, cell_library, output_dir)
    """
    os.makedirs(run_dir, exist_ok=True)
    output_dir = run_dir
    design_name = base_cfg["design_name"]
    design_id = base_cfg.get("design_id", design_name)
    verilog_file = base_cfg["verilog_file"]
    cell_library = base_cfg["cell_library"]

    test_points_section = _build_test_points_section(getattr(run_cfg, "test_points", 0), design_name)
    max_patterns_command = ""
    if getattr(run_cfg, "max_patterns_limit", None):
        max_patterns_command = f"set_atpg_limits -pattern_count {run_cfg.max_patterns_limit}"
    redundancy_flag = "identify_redundant_faults" if getattr(run_cfg, "redundancy_analysis", False) else ""

    dofile_content = DOFILE_TEMPLATE.format(
        design_id=design_id,
        run_tag=run_tag,
        output_dir=output_dir,
        design_name=design_name,
        verilog_file=verilog_file,
        cell_library=cell_library,
        test_points_section=test_points_section,
        scan_chain_count=int(getattr(run_cfg, "scan_chains", 1)),
        max_patterns_command=max_patterns_command,
        redundancy_flag=redundancy_flag,
        coverage_effort=getattr(run_cfg, "coverage_effort", "high"),
        compaction_effort=getattr(run_cfg, "compaction_effort", "high"),
    )

    dofile_path = os.path.join(run_dir, "run.dofile")
    with open(dofile_path, "w") as f:
        f.write(dofile_content)

    # Run Tessent
    log_path = os.path.join(run_dir, "tessent.log")
    env = os.environ.copy()
    env["MGLS_LICENSE_FILE"] = os.environ.get("MGLS_LICENSE", MGLS_LICENSE)
    env["LD_LIBRARY_PATH"] = f"{MENTOR_LD_LIB}:{env.get('LD_LIBRARY_PATH', '')}"

    cmd = f"{TESSENT_BIN} -shell -dofile {dofile_path}"
    with open(log_path, "w") as logf:
        # run synchronously; Tessent writes reports in output_dir
        subprocess.run(cmd, shell=True, stdout=logf, stderr=subprocess.STDOUT, check=False, env=env)
    return dofile_path, log_path

def _parse_report(path: str) -> Dict[str, Any]:
    stats = {}
    if not os.path.exists(path):
        return stats
    text = open(path, "r", errors="ignore").read()
    if m := re.search(r"test_coverage\s+([0-9.]+)", text):
        stats["coverage"] = float(m.group(1))
    if m := re.search(r"Test patterns\s*:\s*([0-9]+)", text):
        stats["patterns"] = int(m.group(1))
    if m := re.search(r"CPU time\s*=\s*([0-9.]+)", text):
        stats["cpu_time"] = float(m.group(1))
    # fallback alternative labels
    if "coverage" not in stats:
        if m := re.search(r"Total fault coverage\s*:\s*([0-9.]+)", text):
            stats["coverage"] = float(m.group(1))
    return stats

def parse_run_stats(run_dir: str) -> Dict[str, Any]:
    stuck_path = os.path.join(run_dir, "stats_stuck.rpt")
    trans_path = os.path.join(run_dir, "stats_trans.rpt")

    stuck = _parse_report(stuck_path)
    trans = _parse_report(trans_path)

    total_patterns = (stuck.get("patterns", 0) + trans.get("patterns", 0))
    total_cpu = (stuck.get("cpu_time", 0.0) + trans.get("cpu_time", 0.0))

    stats = {
        "stuck": {"stuck_coverage": stuck.get("coverage", 0.0), "patterns": stuck.get("patterns", 0), "cpu_time": stuck.get("cpu_time", 0.0)},
        "trans": {"transition_coverage": trans.get("coverage", 0.0), "patterns": trans.get("patterns", 0), "cpu_time": trans.get("cpu_time", 0.0)},
        "total_patterns": total_patterns,
        "total_cpu": total_cpu
    }
    return stats

# Expose same API names expected by run_one / adapter
if __name__ == "__main__":
    print("hybrid_cli_runner module. Call fill_and_run() from Python code.")
