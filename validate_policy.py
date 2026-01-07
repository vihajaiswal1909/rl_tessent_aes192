#!/usr/bin/env python3
# scripts/validate_policy.py
import os, json, argparse
from stable_baselines3 import PPO
from rl_env import TessentEnv

parser = argparse.ArgumentParser()
parser.add_argument("--model", type=str, required=True)
parser.add_argument("--episodes", type=int, default=3)
parser.add_argument("--scan_max", type=int, default=8)
args = parser.parse_args()

with open("config.json") as f:
    base_cfg = json.load(f)

env = TessentEnv(base_cfg, scan_max=args.scan_max)
model = PPO.load(args.model)

for i in range(args.episodes):
    obs = env.reset()
    action, _ = model.predict(obs, deterministic=True)
    obs, reward, done, info = env.step(action)
    print(f"[VALID] Episode {i}: reward={reward:.2f}, info={info}")
