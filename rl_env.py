#!/usr/bin/env python3
# scripts/rl_env.py
import os, json, time, numpy as np, gym
from gym import spaces
from run_one import run_candidate

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(PROJECT_DIR, "..", "design_info.json")) as f:
    DESIGN_INFO = json.load(f).get("design_info", {})
with open(os.path.join(PROJECT_DIR, "..", "constraints.json")) as f:
    CONSTRAINTS = json.load(f).get("constraint", {})

class TessentEnv(gym.Env):
    def __init__(self, base_cfg, scan_max=10, tp_options=None):
        super().__init__()
        self.base_cfg = base_cfg
        self.scan_max = scan_max
        self.tp_options = tp_options or [0,50,100,200,500,1000]
        self.action_space = spaces.MultiDiscrete([self.scan_max, len(self.tp_options)])
        self.observation_space = spaces.Box(low=-np.inf, high=np.inf, shape=(6,), dtype=np.float32)
        self._reset_stats()

    def _reset_stats(self):
        self.last_stats = {"stuck": 0.0, "trans": 0.0, "patterns": 0, "cpu_time": 0.0}

    def reset(self):
        self._reset_stats()
        return self._get_obs()

    def step(self, action):
        scan_chains = int(action[0]) + 1
        tp_idx = int(action[1])
        test_points = int(self.tp_options[tp_idx])

        knobs = {
            "scan_chains": scan_chains,
            "test_points": test_points,
            "coverage_effort": "high",
            "compaction_effort": "high",
            "redundancy_analysis": True,
            "max_patterns_limit": None
        }

        run_tag = f"rl_{int(time.time())}_{np.random.randint(1_000_000)}"
        result = run_candidate(knobs, run_tag, self.base_cfg)
        stats = result["stats"]
        stuck_cov = stats.get("stuck", {}).get("stuck_coverage", 0.0)
        trans_cov = stats.get("trans", {}).get("transition_coverage", 0.0)
        patterns = stats.get("total_patterns", 0)
        cpu = stats.get("total_cpu", 0.0)

        seq = float(DESIGN_INFO.get("sequential_cells", 1))
        area_design = float(DESIGN_INFO.get("area_design", 1.0))
        power_design = float(DESIGN_INFO.get("power_design", 1.0))
        area_scan = float(DESIGN_INFO.get("area_of_scan_cell", 0.0))
        power_scan = float(DESIGN_INFO.get("power_of_scan_cell", 0.0))
        delta_area = float(DESIGN_INFO.get("area_overhead_per_scan_cell", 0.0))
        delta_power = float(DESIGN_INFO.get("power_overhead_per_scan_cell", 0.0))

        added_area = seq*delta_area + scan_chains * 2 * 5 * area_scan + test_points * area_scan
        added_power = seq*delta_power + scan_chains * 2 * 5 * power_scan + test_points * power_scan
        area_pct = (added_area / area_design) * 100.0 if area_design else 0.0
        power_pct = (added_power / power_design) * 100.0 if power_design else 0.0

        longest_chain = max(1, int(seq / max(1, scan_chains)))
        test_clock = float(DESIGN_INFO.get("test_clock", 1.0))
        test_time_ms = (patterns * longest_chain * test_clock) / 1e6

        combined_cov = 0.6*stuck_cov + 0.4*trans_cov
        reward = 100.0 * combined_cov
        reward -= 0.01 * patterns

        if "area_overhead_constraint" in CONSTRAINTS and area_pct > CONSTRAINTS["area_overhead_constraint"]:
            reward -= 1000.0 * (area_pct - CONSTRAINTS["area_overhead_constraint"])
        if "power_overhead_constraint" in CONSTRAINTS and power_pct > CONSTRAINTS["power_overhead_constraint"]:
            reward -= 1000.0 * (power_pct - CONSTRAINTS["power_overhead_constraint"])
        if "test_time" in CONSTRAINTS and test_time_ms > CONSTRAINTS["test_time"]:
            reward -= 1000.0 * (test_time_ms - CONSTRAINTS["test_time"])

        self.last_stats = {"stuck": stuck_cov, "trans": trans_cov, "patterns": patterns, "cpu_time": cpu}
        obs = self._get_obs()
        done = True
        info = {"dofile": result["dofile"], "tessent_log": result["tessent_log"],
                "area_pct": area_pct, "power_pct": power_pct, "test_time_ms": test_time_ms}
        return obs, reward, done, info

    def _get_obs(self):
        seq = float(DESIGN_INFO.get("sequential_cells", 1))
        area = float(DESIGN_INFO.get("area_design", 1))
        power = float(DESIGN_INFO.get("power_design", 1))
        return np.array([
            seq/1e4,
            area/1e5,
            power/100.0,
            self.last_stats.get("stuck", 0.0)/100.0,
            self.last_stats.get("trans", 0.0)/100.0,
            self.last_stats.get("patterns", 0)/1000.0
        ], dtype=np.float32)

    def render(self, mode="human"):
        print("Last stats:", self.last_stats)
