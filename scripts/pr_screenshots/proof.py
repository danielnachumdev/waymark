#!/usr/bin/env python3
"""Capture before/after Proof screenshots with isolated demo stacks.

From the feature worktree:

  scripts/pr_screenshots/proof.sh /tmp/waymark-pr-proof --shots tasks
  scripts/pr_screenshots/proof.sh /tmp/waymark-pr-proof --shots task-detail \\
    --click "Edit"
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from demo_stack import DemoStack


class ProofRun:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.repo = self._repo_root(Path(args.root))
        self.out = Path(args.out).resolve()
        self.before_dir = Path("/tmp/waymark-proof-before") / self.repo.name
        self.stacks: list[DemoStack] = []

    def run(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        before = DemoStack(self._before_root(), f"{self.repo.name}-proof-before")
        after = DemoStack(self.repo, f"{self.repo.name}-proof-after")
        self.stacks = [before, after]
        try:
            self._capture_pair(before, after)
            self._write_manifest()
            if self.args.attach:
                self._attach(self.args.attach)
        finally:
            if not self.args.keep:
                self._teardown()

    def _capture_pair(self, before: DemoStack, after: DemoStack) -> None:
        before_meta = before.up(None, None)
        after_meta = after.up(None, None)
        self._capture(
            "before",
            before_meta,
            self.args.before_shots or self.args.shots,
            steps=self.args.before_steps,
        )
        self._capture("after", after_meta, self.args.shots, steps=self.args.steps)

    def _teardown(self) -> None:
        for stack in self.stacks:
            stack.down()
        self._remove_before_worktree()

    def _capture(
        self,
        label: str,
        meta: dict,
        shots: str,
        steps: list[tuple[str, str]],
    ) -> None:
        env = os.environ.copy()
        env["WAYMARK_WEB_URL"] = meta["web_url"]
        env["WAYMARK_API_URL"] = meta["api_url"]
        env["WAYMARK_DEMO_STATE"] = meta["state"]
        env["WAYMARK_DEMO_DB"] = meta["db"]
        env["AGENT_BROWSER_SESSION"] = f"waymark-proof-{label}-{os.getpid()}"
        cmd = self._shot_cmd(label, shots, steps)
        print(" ".join(cmd))
        subprocess.check_call(cmd, cwd=self.repo, env=env)

    def _shot_cmd(
        self,
        label: str,
        shots: str,
        steps: list[tuple[str, str]],
    ) -> list[str]:
        cmd = [
            str(SCRIPT_DIR / "screenshots.sh"),
            str(self.out),
            "--shots",
            shots,
            "--themes",
            self.args.themes,
            "--label",
            label,
            "--locale",
            self.args.locale,
        ]
        for extra in self.args.extra:
            cmd.extend(["--extra", extra])
        for kind, value in steps:
            cmd.extend([f"--{kind}", value])
        return cmd

    def _write_manifest(self) -> None:
        lines = []
        for path in sorted(self.out.glob("*.png")):
            caption = self._caption(path.name)
            lines.append(f"{path}#{caption}")
        manifest = self.out / "manifest.txt"
        manifest.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        print(f"wrote {manifest}")

    def _caption(self, name: str) -> str:
        stem = name[:-4] if name.endswith(".png") else name
        parts = stem.split("-")
        label = parts[0] if parts and parts[0] in {"before", "after"} else ""
        rest = "-".join(parts[1:]) if label else stem
        pretty = rest.replace("-", " ")
        if label:
            return f"{label.capitalize()} — {pretty}"
        return pretty

    def _attach(self, pr: str) -> None:
        manifest = self.out / "manifest.txt"
        specs = [
            line.strip()
            for line in manifest.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not specs:
            raise SystemExit("no screenshots to attach")
        subprocess.check_call(
            [str(SCRIPT_DIR / "attach_to_pr.sh"), pr, "--manifest", str(manifest)],
            cwd=self.repo,
        )

    def _before_root(self) -> Path:
        sha = self._before_sha()
        head = self._git(["rev-parse", "HEAD"])
        if sha == head:
            return self.repo
        self._ensure_before_worktree(sha)
        return self.before_dir

    def _before_sha(self) -> str:
        ref = self.args.before
        if ref:
            return self._git(["rev-parse", ref])
        try:
            return self._git(["merge-base", "HEAD", "origin/main"])
        except subprocess.CalledProcessError:
            return self._git(["rev-parse", "origin/main"])

    def _ensure_before_worktree(self, sha: str) -> None:
        if self.before_dir.exists():
            current = subprocess.check_output(
                ["git", "-C", str(self.before_dir), "rev-parse", "HEAD"],
                text=True,
            ).strip()
            if current == sha:
                return
            self._remove_before_worktree()
        self.before_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.check_call(
            [
                "git",
                "-C",
                str(self.repo),
                "worktree",
                "add",
                "--detach",
                str(self.before_dir),
                sha,
            ]
        )

    def _remove_before_worktree(self) -> None:
        if not self.before_dir.exists():
            return
        subprocess.call(
            [
                "git",
                "-C",
                str(self.repo),
                "worktree",
                "remove",
                "--force",
                str(self.before_dir),
            ]
        )

    def _repo_root(self, start: Path) -> Path:
        out = subprocess.check_output(
            ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
            text=True,
        ).strip()
        return Path(out)

    def _git(self, args: list[str]) -> str:
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *args],
            text=True,
        ).strip()


def _ordered_steps(argv: list[str], flags: dict[str, str]) -> list[tuple[str, str]]:
    steps: list[tuple[str, str]] = []
    i = 0
    while i < len(argv):
        kind = flags.get(argv[i])
        if kind and i + 1 < len(argv):
            steps.append((kind, argv[i + 1]))
            i += 2
            continue
        i += 1
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out")
    parser.add_argument("--shots", required=True)
    parser.add_argument("--before-shots", default="")
    parser.add_argument("--before", default="")
    parser.add_argument("--root", default=".")
    parser.add_argument("--themes", default="light,dark")
    parser.add_argument("--locale", default="en", choices=("en", "he"))
    parser.add_argument("--extra", action="append", default=[])
    parser.add_argument("--click", action="append", default=[], help="after capture: click this button")
    parser.add_argument("--fill", action="append", default=[], help="after capture: fill the open dialog")
    parser.add_argument("--before-click", action="append", default=[])
    parser.add_argument("--before-fill", action="append", default=[])
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--attach", default="")
    args = parser.parse_args()
    args.steps = _ordered_steps(sys.argv[1:], {"--click": "click", "--fill": "fill"})
    args.before_steps = _ordered_steps(
        sys.argv[1:],
        {"--before-click": "click", "--before-fill": "fill"},
    )
    ProofRun(args).run()


if __name__ == "__main__":
    main()
