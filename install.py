"""Install one portable skill without overwriting an existing installation."""
import argparse
from pathlib import Path
import shutil

NAME = "algorithm-research-lifecycle"


def install(project, host):
    folder = {"kimi": ".agents", "antigravity": ".agents",
              "codex": ".agents", "claude": ".claude", "gemini": ".gemini", "opencode": ".opencode"}[host]
    dest = project.resolve(strict=True) / folder / "skills" / NAME
    source = Path(__file__).resolve().parent / "skills" / NAME
    if not dest.resolve().is_relative_to(project.resolve()):
        raise ValueError("Skill destination escapes the project.")
    if source in dest.resolve().parents:
        raise ValueError("Choose a project outside the skill source.")
    return shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--host", choices=["kimi", "antigravity", "codex", "claude", "gemini", "opencode"], default="kimi")
    args = parser.parse_args()
    try:
        print(install(args.project, args.host))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
