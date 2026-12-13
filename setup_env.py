"""Create api_app/.env and client_app/.env with fresh random secrets.

    python setup_env.py            # creates missing files only
    python setup_env.py --force    # regenerate (this invalidates existing sessions/tokens)

The generated files are git-ignored. No credentials are written for user accounts.
"""
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORCE = "--force" in sys.argv


def build(example: Path, replacements: dict) -> str:
    lines = []
    for line in example.read_text(encoding="utf-8").splitlines():
        key = line.split("=", 1)[0].strip()
        lines.append(f"{key}={replacements[key]}" if key in replacements else line)
    return "\n".join(lines) + "\n"


def write(app_dir: str, replacements: dict) -> None:
    target = ROOT / app_dir / ".env"
    if target.exists() and not FORCE:
        print(f"skip   {target.relative_to(ROOT)} (exists; use --force to regenerate)")
        return
    target.write_text(build(ROOT / app_dir / ".env.example", replacements), encoding="utf-8")
    print(f"wrote  {target.relative_to(ROOT)}")


write("api_app", {"JWT_SECRET_KEY": secrets.token_urlsafe(48)})
write("client_app", {"SECRET_KEY": secrets.token_urlsafe(48)})
print("Done. Next: flask --app run db upgrade   (inside api_app)")
