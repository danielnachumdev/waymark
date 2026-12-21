"""Reuse an existing web node_modules tree when the lockfile matches."""

import filecmp
import os
import shutil
import subprocess
from pathlib import Path


class NodeModules:
    def ensure(self, web: Path) -> None:
        vite = web / "node_modules" / ".bin" / "vite"
        if vite.exists():
            return
        donor = self._donor(web)
        if donor is not None:
            target = web / "node_modules"
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.exists():
                shutil.rmtree(target)
            target.symlink_to(donor, target_is_directory=True)
            print(f"reused node_modules from {donor}")
            return
        self._npm_ci(web)

    def _donor(self, web: Path) -> Path | None:
        lock = web / "package-lock.json"
        for candidate in self._candidates(web):
            donor_lock = candidate.parent / "package-lock.json"
            vite = candidate / ".bin" / "vite"
            if vite.exists() and lock.exists() and donor_lock.exists():
                if filecmp.cmp(lock, donor_lock, shallow=False):
                    return candidate.resolve()
        return None

    def _candidates(self, web: Path) -> list[Path]:
        found: list[Path] = []
        override = os.environ.get("WAYMARK_NODE_MODULES")
        if override:
            found.append(Path(override))
        main_modules = self._main_checkout_modules(web)
        if main_modules is not None:
            found.append(main_modules)
        worktrees = Path("/home/danielnachumdev/dev/projects/.worktrees")
        if worktrees.is_dir():
            found.extend(sorted(worktrees.glob("waymark-*/services/web/node_modules")))
        return found

    def _main_checkout_modules(self, web: Path) -> Path | None:
        try:
            common = subprocess.check_output(
                ["git", "-C", str(web), "rev-parse", "--git-common-dir"],
                text=True,
            ).strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            return None
        common_path = Path(common)
        if not common_path.is_absolute():
            common_path = (web / common_path).resolve()
        return common_path.parent / "services" / "web" / "node_modules"

    def _npm_ci(self, web: Path) -> None:
        npm = shutil.which("npm")
        if npm is None:
            raise SystemExit("npm not found; install Node or set WAYMARK_NODE_MODULES")
        print(f"npm ci in {web}")
        subprocess.check_call([npm, "ci"], cwd=web)
