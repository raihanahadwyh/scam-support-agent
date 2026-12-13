"""Archives the audit log, its ledger, stage state, hold ledger and metrics, and starts fresh (e.g. before the test run).
The archive keeps the old chain verifiable. Keys in SECURE_DIR are kept (tokens stay stable).

    python scripts/reset_state.py --yes
"""
import argparse
import pathlib
import shutil
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.config import load_settings  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="really archive and reset")
    args = ap.parse_args()
    s = load_settings()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    archive = s.audit_path.parent / "archive" / stamp
    targets = [s.audit_path, s.secure_dir / "audit_ledger.log", s.state_dir / "stages.json", s.state_dir / "holds.json", s.state_dir / "metrics.json"]
    print("Will archive to", archive)
    for t in targets:
        print("  ", t, "(exists)" if t.exists() else "(missing)")
    if not args.yes:
        print("Dry run. Add --yes to do it. Stop the agent first.")
        return
    archive.mkdir(parents=True, exist_ok=True)
    for t in targets:
        if t.exists():
            shutil.move(str(t), archive / t.name)
    print("Done. Every action type starts in shadow again; the archived chain can be checked with verify_chain.py.")


if __name__ == "__main__":
    main()
