"""Create the MLflow experiment for the app's traces and give both service principals access (D-038).

    app service principal       CAN_EDIT    writes one trace per question (app/tracing.py)
    education-pipeline          CAN_MANAGE  the daily retention task deletes traces older than 90 days

Safe to run again: an existing experiment is reused, and the permissions are set, not added twice.
The experiment's name is in app/app.yaml (TRACE_EXPERIMENT) and scripts/ops_maintenance.py.

Usage:
    python scripts/setup_tracing.py
"""

from __future__ import annotations

import argparse
import os
import sys

import ops_maintenance

PIPELINE_SP = "education-pipeline"  # display name, as in databricks.yml


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.errors import NotFound
    from databricks.sdk.service.ml import ExperimentAccessControlRequest, ExperimentPermissionLevel

    parser = argparse.ArgumentParser(description="Create the trace experiment and grant access.")
    parser.add_argument("--app", default="enrollment-explorer")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    name = ops_maintenance.TRACE_EXPERIMENT

    try:
        experiment_id = client.experiments.get_by_name(name).experiment.experiment_id
        print(f"experiment exists: {name}")
    except NotFound:
        experiment_id = client.experiments.create_experiment(name).experiment_id
        print(f"experiment created: {name}")

    app_sp = client.apps.get(args.app).service_principal_client_id
    pipeline = [sp for sp in client.service_principals.list(filter=f'displayName eq "{PIPELINE_SP}"')]
    if len(pipeline) != 1:
        print(f"expected one service principal named {PIPELINE_SP}, found {len(pipeline)}", file=sys.stderr)
        return 1
    client.experiments.update_permissions(
        experiment_id,
        access_control_list=[
            ExperimentAccessControlRequest(
                service_principal_name=app_sp, permission_level=ExperimentPermissionLevel.CAN_EDIT
            ),
            ExperimentAccessControlRequest(
                service_principal_name=pipeline[0].application_id,
                permission_level=ExperimentPermissionLevel.CAN_MANAGE,
            ),
        ],
    )
    print(f"granted: app CAN_EDIT, {PIPELINE_SP} CAN_MANAGE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
