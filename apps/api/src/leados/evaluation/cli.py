"""CLI entry point: python -m leados.evaluation.cli compare ..."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from leados.config import get_settings
from leados.evaluation.runner import (
    compute_dataset_sha256,
    load_dataset,
    load_variant_config,
    render_markdown_report,
    run_variant_eval,
)


async def _cmd_compare(args: argparse.Namespace) -> None:
    settings = get_settings()
    dataset = load_dataset(args.dataset)
    ds_sha = compute_dataset_sha256(args.dataset)
    base_cfg = load_variant_config(args.baseline)
    cand_cfg = load_variant_config(args.candidate)

    b_run, b_cases = await run_variant_eval(
        dataset=dataset,
        variant_cfg=base_cfg,
        settings=settings,
        dataset_sha256=ds_sha,
        require_live=bool(args.require_live),
    )
    c_run, c_cases = await run_variant_eval(
        dataset=dataset,
        variant_cfg=cand_cfg,
        settings=settings,
        dataset_sha256=ds_sha,
        require_live=bool(args.require_live),
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = {
        "baseline": {**b_run, "case_results": b_cases},
        "candidate": {**c_run, "case_results": c_cases},
    }
    json_path = out_dir / "latest_comparison.json"
    md_path = out_dir / "latest_comparison.md"
    json_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    md_text = render_markdown_report(b_run, c_run)
    md_path.write_text(md_text, encoding="utf-8")

    print(md_text)
    print(f"Saved JSON report to {json_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prewise LeadOS Evaluation Harness")
    sub = parser.add_subparsers(dest="command", required=True)
    cmp_p = sub.add_parser("compare", help="Compare two evaluation variant configs")
    cmp_p.add_argument("--dataset", required=True)
    cmp_p.add_argument("--baseline", required=True)
    cmp_p.add_argument("--candidate", required=True)
    cmp_p.add_argument("--out-dir", default="eval/reports")
    cmp_p.add_argument(
        "--require-live",
        action="store_true",
        help="Abort with an error instead of falling back to the offline fake adapter if API keys are missing.",
    )
    args = parser.parse_args()

    if args.command == "compare":
        asyncio.run(_cmd_compare(args))


if __name__ == "__main__":
    main()
