"""Ask a real VLM about rendered images of every scene; cache to ../results/vlm_claims.json.

    ~/.venvs/pgvlr/bin/python run_vlm.py render --episodes 100 --dev 25   # MuJoCo environment
    ~/.venvs/vlm/bin/python   run_vlm.py ask                              # MLX environment (Apple silicon)
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
RES = os.path.join(HERE, "..", "results")
IMG = os.path.join(RES, "vlm_images")
MODEL = "mlx-community/Qwen3-VL-8B-Instruct-4bit"


def render(args):
    import mujoco
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    from pgvlr.env import GloveboxEnv
    from pgvlr.scene import CATEGORIES, sample_scene
    from pgvlr.vlm import make_instruction
    from run_experiments import DEV_SEED, TEST_SEED, seeds
    os.makedirs(IMG, exist_ok=True)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 26)
    meta = {}
    for split, base, n in (("dev", DEV_SEED, args.dev), ("test", TEST_SEED, args.episodes)):
        for cat, seed in seeds(base, n):
            scene = sample_scene(np.random.default_rng(seed), cat)
            env = GloveboxEnv(scene, np.random.default_rng(seed + 1))
            env.data.qpos[env._qadr["hy"]] = 0.45        # park the arm out of view
            mujoco.mj_forward(env.model, env.data)
            r = mujoco.Renderer(env.model, 720, 960)
            r.update_scene(env.data, camera="front")
            im = Image.fromarray(r.render())
            r.enable_segmentation_rendering()
            r.update_scene(env.data, camera="front")
            seg = r.render()
            ids = np.where(seg[..., 1] == mujoco.mjtObj.mjOBJ_GEOM, seg[..., 0], -1)
            pos = []
            for o in scene.objects:
                ys, xs = np.nonzero(ids == env.model.geom(f"{o.name}_vis").id)
                pos.append((o.name, xs.mean(), ys.min()))
            pos.sort(key=lambda p: p[1])                  # tags run left to right
            d = ImageDraw.Draw(im)
            for i, (_, x, y) in enumerate(pos):
                d.ellipse([x - 18, y - 46, x + 18, y - 10], fill=(255, 255, 255), outline=(0, 0, 0), width=2)
                d.text((x, y - 28), str(i + 1), fill=(0, 0, 0), font=font, anchor="mm")
            im.save(os.path.join(IMG, f"{split}_{seed}.jpg"), quality=90)
            t = scene.objects[0]
            meta[f"{split}_{seed}"] = dict(tags=[p[0] for p in pos], instruction=make_instruction(t), truth=t.category,
                                           liquid=t.has_liquid)
            r.close()
            env.close()
    with open(os.path.join(RES, "vlm_meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print(len(meta), "images")


def ask(args):
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from pgvlr.vlm import build_prompt, parse_reply
    meta = json.load(open(os.path.join(RES, "vlm_meta.json")))
    out_path = os.path.join(RES, "vlm_claims.json")
    out = json.load(open(out_path)) if os.path.exists(out_path) else {}
    model, proc = load(args.model)
    t0, done = time.time(), 0
    for k, m in meta.items():
        if k in out:
            continue
        msg = apply_chat_template(proc, model.config, build_prompt(m["instruction"], len(m["tags"])), num_images=1)
        r = generate(model, proc, msg, image=[os.path.join(IMG, k + ".jpg")], max_tokens=120, temperature=0.0, verbose=False)
        text = getattr(r, "text", r)
        out[k] = dict(parse_reply(text, len(m["tags"])), tags=m["tags"], truth=m["truth"], liquid=m["liquid"], raw=text)
        done += 1
        if done % 25 == 0:
            json.dump(out, open(out_path, "w"), indent=1)
            print(f"{done} in {time.time() - t0:.0f}s", flush=True)
        if args.limit and done >= args.limit:
            break
    json.dump(out, open(out_path, "w"), indent=1)
    print("asked", done)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["render", "ask"])
    ap.add_argument("--episodes", type=int, default=100)
    ap.add_argument("--dev", type=int, default=25)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    (render if a.step == "render" else ask)(a)
