"""Official Codex CLI status probe and manual handoff, not an agent runner."""
import os,shutil,subprocess
from pathlib import Path

def discover():
    # Windows npm .cmd wrappers require a user-run terminal; do not invoke a shell.
    path=shutil.which("codex.exe" if os.name=="nt" else "codex")
    if not path:return None
    p=Path(path).resolve()
    if not p.is_file() or (os.name=="nt" and p.suffix.lower()!=".exe"):return None
    return p

def login_status(executable,run=subprocess.run):
    p=Path(executable)
    if not p.is_absolute() or not p.is_file() or (os.name=="nt" and p.suffix.lower()!=".exe"):raise ValueError("请选择可信的本地官方Codex可执行文件")
    # CLI handles authentication. Never inspect auth.json, keyring or browser tokens.
    try:
        result=run([str(p),"login","status"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,timeout=15,check=False,shell=False)
    except (OSError,subprocess.TimeoutExpired):
        return "unavailable"
    return "authenticated" if result.returncode==0 else "not_confirmed"

COMMANDS="codex login\ncodex login status"
