"""One MLflow trace per question (D-038): what happened, step by step, and how long each step took.

    answer_question   the whole question: redacted text in, outcome out (cached, blocked, answered, withheld)
      genie           the Genie call: the SQL it wrote, how many rows, how long, any error

Traces go to the MLflow experiment named by TRACE_EXPERIMENT (app.yaml). It is empty on Free Edition, so
tracing is off there: the app cannot reach the cloud storage MLflow uploads trace contents to (D-038).
Traces hold the redacted question, Genie's SQL and counts, never result rows, and the daily ops-maintenance
job deletes traces older than 90 days, like the event log. Tracing must never break the app: when it is off
(demo mode, tests, no experiment) or MLflow fails, every call here quietly does nothing.
"""

from __future__ import annotations

import contextlib

import config

MAX_TEXT = 4000
_state: dict = {}


class _Span:
    """Wraps an MLflow span; every method swallows errors, so tracing cannot break an answer."""

    def __init__(self, span=None):
        self.span = span

    def set_outputs(self, outputs: dict) -> None:
        if self.span is not None:
            with contextlib.suppress(Exception):
                self.span.set_outputs(outputs)

    def set_attribute(self, key: str, value) -> None:
        if self.span is not None:
            with contextlib.suppress(Exception):
                self.span.set_attribute(key, value)


def enabled() -> bool:
    return bool(config.TRACE_EXPERIMENT) and not config.DEMO_MODE


def _mlflow():
    """The configured mlflow module, or None. Set up once per process."""
    if not enabled():
        return None
    if "mlflow" not in _state:
        try:
            import mlflow

            mlflow.set_tracking_uri("databricks")
            mlflow.set_experiment(config.TRACE_EXPERIMENT)
            _state["mlflow"] = mlflow
        except Exception as exc:  # noqa: BLE001 - no tracing is better than no answer
            print(f"tracing off: {type(exc).__name__}: {exc} (installed: {_mlflow_packages()})")
            _state["mlflow"] = None
    return _state["mlflow"]


def _mlflow_packages() -> str:
    """Which MLflow distributions are installed: two of them sharing the mlflow folder break the import."""
    from importlib import metadata

    found = []
    for name in ("mlflow", "mlflow-skinny", "mlflow-tracing"):
        with contextlib.suppress(metadata.PackageNotFoundError):
            found.append(f"{name}=={metadata.version(name)}")
    return ", ".join(found) or "none"


@contextlib.contextmanager
def span(name: str, span_type: str = "CHAIN", inputs: dict | None = None):
    """A traced step, or a do-nothing stand-in when tracing is off."""
    mlflow = _mlflow()
    if mlflow is None:
        yield _Span()
        return
    try:
        manager = mlflow.start_span(name=name, span_type=span_type)
        real = manager.__enter__()
    except Exception:  # noqa: BLE001
        yield _Span()
        return
    wrapped = _Span(real)
    if inputs:
        with contextlib.suppress(Exception):
            real.set_inputs(inputs)
    try:
        yield wrapped
    except BaseException as exc:  # the trace shows the step failed; the error still reaches the caller
        with contextlib.suppress(Exception):
            manager.__exit__(type(exc), exc, exc.__traceback__)
        raise
    with contextlib.suppress(Exception):
        manager.__exit__(None, None, None)


def genie_outputs(result) -> dict:
    """What a trace keeps from a Genie result: the SQL and counts, never the rows. Pure: unit-tested."""
    return {
        "kind": result.kind,
        "sql": (result.sql or "")[:MAX_TEXT],
        "row_count": len(result.rows),
        "latency_seconds": result.latency_seconds,
        "truncated": result.truncated,
        "error": (result.error or "")[:MAX_TEXT],
    }
