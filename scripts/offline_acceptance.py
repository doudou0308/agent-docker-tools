"""Run the packaged Windows offline examples and save acceptance results."""

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

if __package__:
    from .analyze_offline import MODEL_ID, model_base_url, collect_evidence, lookup_model, save_analysis
    from .sample_info import write_report
    from .verify_windows_bundle import verify
else:
    from analyze_offline import MODEL_ID, model_base_url, collect_evidence, lookup_model, save_analysis
    from sample_info import write_report
    from verify_windows_bundle import verify


CASES = (
    ("topic", "topic.txt", None),
    ("text", "problem.txt", "transfer.log"),
    ("binary", "binary.txt", "header.elf"),
    ("missing", "binary.txt", "missing.elf"),
)


def verify_example(name, records, report):
    if "P1" not in records or "P1" not in report:
        return False
    if name == "topic":
        return records.keys() == {"P1"}
    attachment = records.get("A1", {})
    if name == "missing":
        return "error" in attachment and "A1 missing.elf 未能读取" in report
    if not attachment.get("sha256") or attachment["sha256"] not in report:
        return False
    if name == "text":
        return all(value in attachment.get("text_preview", "") and value in report for value in ("71ab", "29ff"))
    fields = ("elf_class", "byte_order", "elf_type", "architecture")
    values = ("ELF64", "little endian", "REL", "x86_64")
    return (tuple(attachment.get(field) for field in fields) == values
            and all(value in report for value in values))


def run_acceptance(bundle, output):
    files = verify(bundle)
    print(f"便携包校验通过（{files} 个文件）。", flush=True)
    model = lookup_model()
    output.mkdir()
    examples = bundle / "examples"
    results = []
    for name, problem, sample in CASES:
        print(f"正在检查 {name} 样例…", flush=True)
        started = monotonic()
        records = collect_evidence(examples / problem, [examples / sample] if sample else [], None)
        report, error = save_analysis(records, output / f"{name}.md")
        result = {
            "case": name, "verified": error is None and verify_example(name, records, report),
            "elapsed_seconds": round(monotonic() - started, 3),
        }
        if error is not None:
            result["model_error"] = error
        results.append(result)
        if error is not None:
            break
    status = len(results) == len(CASES) and all(item["verified"] for item in results)
    summary = {
        "bundle_files_verified": files,
        "model_id": MODEL_ID,
        "api_base_url": model_base_url(),
        "initial_model_status": model.get("status"),
        "network_state": "not_measured",
        "verified": status,
        "cases": results,
    }
    write_report(output / "acceptance.json", (json.dumps(summary, ensure_ascii=False, indent=2),), overwrite=False)
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description="校验便携包并执行四类本地复测样例。")
    parser.add_argument("--output-dir", type=Path, required=True, help="新的验收输出目录")
    args = parser.parse_args(argv)
    try:
        if args.output_dir.exists() or args.output_dir.is_symlink():
            raise FileExistsError(f"验收输出目录已存在：{args.output_dir}")
        if not args.output_dir.parent.is_dir():
            raise FileNotFoundError(f"验收输出目录的上级路径不存在：{args.output_dir.parent}")
        passed = run_acceptance(Path(__file__).resolve().parents[1], args.output_dir)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"验收失败：{error}\n")
    print(f"验收记录已保存到 {args.output_dir.resolve() / 'acceptance.json'}")
    return 0 if passed else 3


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
