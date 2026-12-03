"""Create (or replace) the key pair that seals app events (D-035).

    private key  -> Databricks secret <scope>/<key>, readable by the pipeline service principal only (and the
                    workspace admins who manage the scope). Never written to disk, never printed.
    public key   -> app/event_public_key.pem, committed with the app.

Rotating: run ops-maintenance first, so no files sealed with the old key are waiting, then run this script,
commit the new public key and run `databricks bundle run explorer`. Files sealed with an old key afterwards
cannot be opened and fail the events task after 2 days.

Usage (as a workspace admin):
    python scripts/rotate_event_key.py --reader <application id of the pipeline service principal>
"""

from __future__ import annotations

import argparse
import base64
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "app"))

import sealed  # noqa: E402
from ops_maintenance import SECRET_KEY, SECRET_SCOPE  # noqa: E402

PUBLIC_KEY_FILE = REPO / "app" / "event_public_key.pem"


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.workspace import AclPermission

    import transfer_ownership

    parser = argparse.ArgumentParser(description="Create or replace the event sealing key pair.")
    parser.add_argument(
        "--reader", required=True, type=transfer_ownership.principal, help="pipeline SP app ID"
    )
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()

    if SECRET_SCOPE not in {s.name for s in client.secrets.list_scopes()}:
        client.secrets.create_scope(SECRET_SCOPE)
        print(f"created secret scope {SECRET_SCOPE}")
    private_pem, public_pem = sealed.new_key_pair()
    client.secrets.put_secret(
        SECRET_SCOPE, SECRET_KEY, bytes_value=base64.b64encode(private_pem).decode("ascii")
    )
    client.secrets.put_acl(SECRET_SCOPE, args.reader, AclPermission.READ)
    PUBLIC_KEY_FILE.write_bytes(public_pem)
    print(f"private key stored in secret {SECRET_SCOPE}/{SECRET_KEY}; READ granted to the pipeline principal")
    print(f"public key written to {PUBLIC_KEY_FILE.relative_to(REPO)}: commit it and redeploy the app")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
