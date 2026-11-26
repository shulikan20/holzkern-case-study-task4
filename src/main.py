"""Entry point: python -m src.main --week 2026-W47 [--no-llm] [--data-dir data/broken]"""
import argparse
import logging
import sys
from pathlib import Path

import yaml

from src.load import load_all
from src.pipeline import ROOT, analyse, check, load_env
from src.render import write_reports


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build the weekly performance report draft.")
    parser.add_argument("--week", help="ISO week, e.g. 2026-W47 (default: config.yaml)")
    parser.add_argument("--no-llm", action="store_true", help="rule-based insights for this run")
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    parser.add_argument("--config", default=str(ROOT / "config.yaml"))
    parser.add_argument("--out-dir", default=str(ROOT / "out"))
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    load_env()
    cfg = yaml.safe_load(Path(args.config).read_text())
    week = args.week or cfg["week"]
    if args.no_llm:
        cfg["llm"]["enabled"] = False

    frames = load_all(Path(args.data_dir))
    issues, blocking = check(frames, week, cfg)
    print(f"Data quality ({len(issues)} issue(s)):")
    for i in issues:
        print(f"  [{i['level'].upper()}] {i['message']}")
    if blocking:
        print("Stopped: fix the blocking issue(s) above and run again. No report was written.")
        return 2

    ctx = analyse(frames, week, cfg, issues)
    paths = write_reports(ctx, Path(args.out_dir))
    insights = ctx["insights"]
    mode = f"AI insights ({insights['model']})" if insights["mode"] == "ai" else "Rule-based insights"
    print(f"{len(ctx['kpis']['alerts'])} alert(s); {mode}. Draft for CMO review written:")
    for p in paths:
        print(f"  {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
