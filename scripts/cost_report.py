"""What the Genie questions cost, per day and per answer, at Databricks list prices (D-038).

Free Edition charges nothing, so these are what the same usage would cost on a paid Premium workspace.
Sources:
    system.billing.usage + system.billing.list_prices   usage by product and SKU, priced at the list price in
                                                         effect on the day
    system.query.history                                 the warehouse's statements; Genie's carry
                                                         query_source.genie_space_id

Per answer = (Genie's model inference + Genie's share of SQL warehouse cost) / Genie SELECT statements. The
warehouse share is split by statement time, which is approximate: a warehouse bills while it is up, idle time
included, and the pipeline and evaluation runs share it. Genie's free allowance (GENIE_FREE_USAGE) has no
list price and is shown as usage only.

Usage:
    python scripts/cost_report.py --days 7
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

import run_sql

GENIE_INFERENCE = "REAL_TIME_INFERENCE"  # the SKU family Genie's model calls are billed under


def daily_cost(usage: list[list], statements: list[list]) -> list[dict]:
    """One summary per day. Pure: unit-tested.

    usage rows: (day, product, sku, quantity, list price or None)
    statement rows: (day, all warehouse ms, Genie ms, Genie SELECT statements)
    """
    by_day: dict[str, dict] = defaultdict(
        lambda: {"products": defaultdict(float), "dollars": defaultdict(float)}
    )
    for day, product, sku, quantity, price in usage:
        entry = by_day[str(day)]
        entry["products"][product] += float(quantity or 0)
        if price is not None:
            entry["dollars"][product] += float(quantity or 0) * float(price)
        if product == "GENIE" and GENIE_INFERENCE in sku and price is not None:
            entry["genie_inference"] = entry.get("genie_inference", 0.0) + float(quantity) * float(price)
    for day, all_ms, genie_ms, answers in statements:
        entry = by_day[str(day)]
        entry["warehouse_share"] = float(genie_ms or 0) / float(all_ms) if all_ms else 0.0
        entry["genie_answers"] = int(answers or 0)
    out = []
    for day in sorted(by_day, reverse=True):
        entry = by_day[day]
        genie_sql = entry["dollars"].get("SQL", 0.0) * entry.get("warehouse_share", 0.0)
        genie_total = genie_sql + entry.get("genie_inference", 0.0)
        answers = entry.get("genie_answers", 0)
        out.append(
            {
                "day": day,
                "list_dollars": round(sum(entry["dollars"].values()), 2),
                "by_product": {k: round(v, 3) for k, v in sorted(entry["products"].items())},
                "genie_answers": answers,
                "genie_dollars": round(genie_total, 3),
                "per_answer": round(genie_total / answers, 4) if answers else None,
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import genie_space

    parser = argparse.ArgumentParser(description="Genie cost per day and per answer, at list prices.")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    days = max(1, min(args.days, 90))
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse = run_sql.find_warehouse(client)
    space = genie_space.find_space(client, "DMV School Explorer")  # the live space (v1 archived, D-049)

    def q(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse, args.catalog, sql)

    usage = q(
        "SELECT u.usage_date, u.billing_origin_product, u.sku_name, SUM(u.usage_quantity), "
        "MAX(p.pricing.default) "
        "FROM system.billing.usage AS u LEFT JOIN system.billing.list_prices AS p ON p.sku_name = u.sku_name "
        "AND u.usage_start_time >= p.price_start_time "
        "AND (p.price_end_time IS NULL OR u.usage_start_time < p.price_end_time) "
        f"WHERE u.usage_date >= current_date() - {days} GROUP BY 1, 2, 3"
    )
    statements = q(
        "SELECT date(start_time), SUM(total_duration_ms), "
        f"SUM(CASE WHEN query_source.genie_space_id = '{space.space_id}' THEN total_duration_ms END), "
        f"COUNT_IF(query_source.genie_space_id = '{space.space_id}' AND statement_type = 'SELECT') "
        f"FROM system.query.history WHERE compute.warehouse_id = '{warehouse}' "
        f"AND start_time >= current_date() - {days} GROUP BY 1"
    )
    print(
        "List-price estimate (Free Edition charges nothing). "
        "Genie per answer = inference + share of warehouse."
    )
    print(f"{'day':12}{'all usage $':>12}{'Genie answers':>15}{'Genie $':>10}{'$ per answer':>14}")
    for d in daily_cost(usage, statements):
        per = f"{d['per_answer']:.4f}" if d["per_answer"] is not None else "-"
        print(
            f"{d['day']:12}{d['list_dollars']:>12.2f}{d['genie_answers']:>15}{d['genie_dollars']:>10.3f}{per:>14}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
