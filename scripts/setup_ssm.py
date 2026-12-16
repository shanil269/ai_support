"""Create the runtime secrets and the live flag in SSM Parameter Store, if missing.

Secrets are random SecureStrings generated here and never printed. The live flag is a
plain String that starts as "off". CloudFormation cannot create SecureStrings, so this
script does it. Existing values are kept unless --rotate is given.

  cd apps/api
  AWS_PROFILE=... AWS_REGION=... uv run python ../../scripts/setup_ssm.py
  uv run python ../../scripts/setup_ssm.py --live on|off
"""

import argparse
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.params import ParameterStore  # noqa: E402
from app.settings import SECRET_NAMES  # noqa: E402

DEFAULT_PREFIX = "/support-desk"


def run(argv: list[str], store: ParameterStore) -> int:
    parser = argparse.ArgumentParser(prog="setup_ssm.py")
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--rotate", action="store_true", help="replace existing secrets")
    parser.add_argument("--live", choices=("on", "off"), help="set the live flag")
    args = parser.parse_args(argv)
    prefix = args.prefix.rstrip("/")

    if args.live:
        store.put(f"{prefix}/live-flag", args.live, secure=False, overwrite=True)
        print(f"Live flag is {args.live}. Running functions see it within 60 seconds.")
        return 0
    for name in SECRET_NAMES:
        path = f"{prefix}/secrets/{name}"
        if store.get(path) and not args.rotate:
            print(f"{path}: kept")
            continue
        store.put(path, secrets.token_hex(32), secure=True, overwrite=True)
        print(f"{path}: {'rotated' if args.rotate else 'created'}")
    if store.get(f"{prefix}/live-flag") is None:
        store.put(f"{prefix}/live-flag", "off", secure=False, overwrite=False)
        print(f"{prefix}/live-flag: created (off)")
    return 0


def main() -> int:
    import boto3  # noqa: PLC0415

    from app.params import SsmParameterStore  # noqa: PLC0415

    return run(sys.argv[1:], SsmParameterStore(boto3.client("ssm")))


if __name__ == "__main__":
    raise SystemExit(main())
