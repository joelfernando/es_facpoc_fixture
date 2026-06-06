"""
PoC seed orchestrator.

Entry point:
    bench --site facpoc.localhost execute es_facpoc_fixture.tools.seed.run \
        --kwargs '{"dry_run": false}'

Phases:
    1. accounting  — Company + Fiscal Year + CoA via setup_complete()
    2. masters     — Item groups, items, customers
    3. transactions — Quotation chains (SO/SI/Payment deferred to Phase 2+)
    4. verify      — Read-only sanity counts

Guards run first. Any phase failure aborts the run (unless dry_run=True,
in which case errors are collected and reported).
"""

from . import guards, accounting, masters, transactions, verify

DEFAULT_OPTS = {"dry_run": False}


def run(**kwargs):
    """Orchestrate all seed phases.

    Keyword args:
        dry_run (bool): When True, log actions without writing. Default False.

    Returns:
        dict with 'phases' list, each entry having phase/status/result or error.

    Raises:
        PermissionError: if site is not a recognised PoC site.
        RuntimeError: if non-synthetic data exists, or if a phase fails (non-dry).
    """
    opts = {**DEFAULT_OPTS, **kwargs}

    # Guards run unconditionally, even in dry_run mode.
    guards.ensure_poc_site()
    guards.refuse_if_non_synthetic_data()

    results = {"dry_run": opts["dry_run"], "phases": []}

    phase_fns = [
        ("accounting",    accounting.run),
        ("masters",       masters.run),
        ("transactions",  transactions.run),
        ("verify",        verify.run),
    ]

    for phase_name, phase_fn in phase_fns:
        try:
            result = phase_fn(dry_run=opts["dry_run"])
            results["phases"].append({
                "phase": phase_name,
                "status": "ok",
                "result": result,
            })
        except Exception as exc:
            results["phases"].append({
                "phase": phase_name,
                "status": "fail",
                "error": str(exc),
            })
            if not opts["dry_run"]:
                raise

    return results
