#!/usr/bin/env python3
# scripts/train_rl_real.py
import os, json, argparse
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_env import TessentEnv

parser = argparse.ArgumentParser()
parser.add_argument("--timesteps", type=int, default=20, help="Total env steps (episodes)")
parser.add_argument("--model_out", type=str, default="models/ppo_real", help="Model output path prefix")
parser.add_argument("--scan_max", type=int, default=8, help="Max scan chains")
parser.add_argument("--batch_size", type=int, default=4, help="Batch size for PPO")
args = parser.parse_args()

with open("config.json") as f:
    base_cfg = json.load(f)

os.makedirs(os.path.dirname(args.model_out) or ".", exist_ok=True)
env = TessentEnv(base_cfg, scan_max=args.scan_max)
venv = DummyVecEnv([lambda: env])

policy_kwargs = dict(net_arch=[dict(pi=[64,64], vf=[64,64])])
model = PPO("MlpPolicy", venv, verbose=1, policy_kwargs=policy_kwargs,
            batch_size=args.batch_size, n_steps=args.batch_size, ent_coef=0.01)

print("Starting PPO training — each step executes Tessent. Start small (timesteps=10).")
model.learn(total_timesteps=args.timesteps)
model.save(args.model_out)
print("Saved model to", args.model_out)
