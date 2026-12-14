"""Build the extended guide from public documents in this checkout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def main() -> None:
    guide = (SITE / "llms.txt").read_text(encoding="utf-8").rstrip()
    examples = (ROOT / "guides/workflows.md").read_text(encoding="utf-8")
    (SITE / "llms-full.txt").write_text(f"{guide}\n\n---\n\n{examples}", encoding="utf-8")


if __name__ == "__main__":
    main()
