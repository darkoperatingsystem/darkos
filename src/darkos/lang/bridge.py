"""Bridge interfacing Python DarkOS control layer with the native Rust DarkLang compiler."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union


MISSING_BINARY_HINT = (
    "DarkLang verifier not found: build it with `cargo build --release` in src/darklang, "
    "or set DARKLANG_BIN to the darklang binary."
)


class RustDarkLangBridge:
    """Interfaces with the high-performance native darklang Rust compiler binary."""

    def __init__(self, binary_path: Optional[Union[str, Path]] = None) -> None:
        self._custom_bin = Path(binary_path) if binary_path else None

    @classmethod
    def find_binary(cls) -> Optional[Path]:
        """Locates the native darklang binary across canonical search paths."""
        # 1. Explicit environment variable
        env_bin = os.environ.get("DARKLANG_BIN")
        if env_bin and Path(env_bin).is_file() and os.access(env_bin, os.X_OK):
            return Path(env_bin)

        # 2. Workspace repository target release & debug builds (pick newest)
        repo_root = Path(__file__).resolve().parents[3]
        release_bin = repo_root / "src" / "darklang" / "target" / "release" / "darklang"
        debug_bin = repo_root / "src" / "darklang" / "target" / "debug" / "darklang"
        if release_bin.is_file() and debug_bin.is_file():
            if release_bin.stat().st_mtime >= debug_bin.stat().st_mtime and os.access(release_bin, os.X_OK):
                return release_bin
            elif os.access(debug_bin, os.X_OK):
                return debug_bin
        if release_bin.is_file() and os.access(release_bin, os.X_OK):
            return release_bin
        if debug_bin.is_file() and os.access(debug_bin, os.X_OK):
            return debug_bin

        # 3. System PATH lookup
        path_bin = shutil.which("darklang")
        if path_bin:
            return Path(path_bin)

        return None

    def get_binary(self) -> Optional[Path]:
        """Returns the configured or discovered binary path."""
        if self._custom_bin is not None:
            if self._custom_bin.is_file() and os.access(self._custom_bin, os.X_OK):
                return self._custom_bin
            return None
        return self.find_binary()

    def is_available(self) -> bool:
        """Returns True if the native darklang compiler binary is present and executable."""
        return self.get_binary() is not None

    def version(self) -> Optional[str]:
        """Retrieves the compiler version string from the native binary."""
        binary = self.get_binary()
        if not binary:
            return None
        try:
            res = subprocess.run(
                [str(binary), "version"],
                capture_output=True,
                text=True,
                check=True,
                timeout=5.0,
            )
            return res.stdout.strip()
        except (subprocess.SubprocessError, OSError):
            return None

    def check(
        self, file_path: Union[str, Path], json_mode: bool = True
    ) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """Statically verifies invariants and termination proofs using darklang check.

        Returns (is_valid, report_or_output).
        """
        binary = self.get_binary()
        if not binary:
            raise FileNotFoundError(MISSING_BINARY_HINT)

        target = Path(file_path).resolve()
        cmd = [str(binary), "check", str(target)]
        if json_mode:
            cmd.append("--json")

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10.0)
        is_valid = res.returncode == 0

        if json_mode:
            try:
                report = json.loads(res.stdout) if res.stdout else {}
                return is_valid, report
            except json.JSONDecodeError:
                return is_valid, {"raw_output": res.stdout, "raw_error": res.stderr}

        return is_valid, res.stdout or res.stderr

    def inspect(
        self, file_path: Union[str, Path], json_mode: bool = True
    ) -> Union[Dict[str, Any], str]:
        """Inspects structural AST strata using darklang inspect."""
        binary = self.get_binary()
        if not binary:
            raise FileNotFoundError(MISSING_BINARY_HINT)

        target = Path(file_path).resolve()
        cmd = [str(binary), "inspect", str(target)]
        if json_mode:
            cmd.append("--json")

        res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=10.0)
        if json_mode:
            return json.loads(res.stdout)
        return res.stdout

    def compile(
        self, file_path: Union[str, Path], out_path: Optional[Union[str, Path]] = None
    ) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """Compiles DarkLang manifest into machine-readable DarkIR AST JSON."""
        binary = self.get_binary()
        if not binary:
            raise FileNotFoundError(MISSING_BINARY_HINT)

        target = Path(file_path).resolve()
        cmd = [str(binary), "compile", str(target)]
        if out_path:
            cmd.extend(["-o", str(Path(out_path).resolve())])

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10.0)
        if res.returncode != 0:
            return False, res.stderr or res.stdout

        if out_path:
            return True, res.stdout.strip()

        try:
            return True, json.loads(res.stdout)
        except json.JSONDecodeError:
            return True, res.stdout
