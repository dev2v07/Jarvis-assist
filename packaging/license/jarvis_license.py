"""Tandem Marketing license tool for Jarvis Lite / PRO keys.

Run with the project interpreter:

    backend\\jarvis_env\\Scripts\\python.exe packaging\\license\\jarvis_license.py init
    backend\\jarvis_env\\Scripts\\python.exe packaging\\license\\jarvis_license.py issue --edition lite --to "Иван И." --id TM-0001

``init`` creates the publisher key pair once.  The PRIVATE key is written
outside the project (default: %USERPROFILE%\\JarvisLicensing) and must never
be committed, bundled or sent to anyone; whoever holds it can issue keys.
The PUBLIC key is written to backend/services/license_public_key.txt and is
what the application ships with.

``issue`` prints a key for one customer.  Lite keys carry 1 seat, PRO keys
2 seats (as promised on jarvis-assist.pro); the seat count is informational
until an activation server exists.  Every issued key is appended to
issued_keys.csv next to the private key so you can find it again.
"""

from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from services.edition_service import EDITIONS, ISSUER, PUBLIC_KEY_FILE, sign_payload, verify_key  # noqa: E402

DEFAULT_HOME = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "JarvisLicensing"
SEATS = {"lite": 1, "pro": 2}


def _private_path(home: Path) -> Path:
    return home / "publisher_private.key"


def cmd_init(args: argparse.Namespace) -> int:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    home = Path(args.home)
    private_path = _private_path(home)
    if private_path.exists() and not args.force:
        print(f"Ключ издателя уже существует: {private_path}. Новый не создан (иначе старые ключи клиентов перестанут работать).")
        return 1
    try:
        private_path.resolve().relative_to(PROJECT_ROOT.resolve())
        print("Закрытый ключ нельзя хранить внутри проекта Jarvis. Укажите --home вне C:\\projects\\Jarvis.")
        return 2
    except ValueError:
        pass
    key = Ed25519PrivateKey.generate()
    raw_private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                    serialization.NoEncryption())
    raw_public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    home.mkdir(parents=True, exist_ok=True)
    private_path.write_text(base64.b64encode(raw_private).decode("ascii") + "\n", encoding="ascii")
    PUBLIC_KEY_FILE.write_text(
        "# Tandem Marketing publisher public key (Ed25519, base64).\n"
        "# Filled by: python packaging/license/jarvis_license.py init\n"
        + base64.b64encode(raw_public).decode("ascii") + "\n",
        encoding="ascii",
    )
    print(f"Закрытый ключ (храните в секрете, сделайте копию): {private_path}")
    print(f"Открытый ключ записан в: {PUBLIC_KEY_FILE}")
    return 0


def cmd_issue(args: argparse.Namespace) -> int:
    home = Path(args.home)
    private_path = _private_path(home)
    if not private_path.exists():
        print(f"Нет закрытого ключа {private_path}. Сначала выполните init.")
        return 1
    raw_private = base64.b64decode(private_path.read_text(encoding="ascii").strip())
    payload = {
        "p": "jarvis",
        "ed": args.edition,
        "id": args.id,
        "to": args.to,
        "seats": args.seats or SEATS[args.edition],
        "iat": dt.date.today().isoformat(),
        "iss": ISSUER,
    }
    key = sign_payload(payload, raw_private)
    public_raw = base64.b64decode([line for line in PUBLIC_KEY_FILE.read_text(encoding="ascii").splitlines()
                                   if line.strip() and not line.startswith("#")][-1])
    verify_key(key, public_raw)  # refuse to print a key the app would reject
    log = home / "issued_keys.csv"
    new_log = not log.exists()
    with log.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new_log:
            writer.writerow(["date", "id", "edition", "seats", "to", "key"])
        writer.writerow([payload["iat"], args.id, args.edition, payload["seats"], args.to, key])
    print(key)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Jarvis license keys (Tandem Marketing)")
    parser.add_argument("--home", default=str(DEFAULT_HOME), help="папка с закрытым ключом издателя")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="создать пару ключей издателя (один раз)")
    init.add_argument("--force", action="store_true", help="перезаписать существующий ключ (старые ключи клиентов перестанут работать)")
    issue = sub.add_parser("issue", help="выпустить ключ клиенту")
    issue.add_argument("--edition", choices=EDITIONS, required=True)
    issue.add_argument("--id", required=True, help="номер заказа/лицензии, например TM-0001")
    issue.add_argument("--to", default="", help="имя клиента (видно в настройках Jarvis)")
    issue.add_argument("--seats", type=int, default=0)
    args = parser.parse_args(argv)
    return cmd_init(args) if args.command == "init" else cmd_issue(args)


if __name__ == "__main__":
    raise SystemExit(main())
