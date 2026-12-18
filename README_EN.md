# Inpatient Charge–Order Reconciliation

A resident desktop tool for hospital inpatient billing offices. One click before daily settlement produces a discrepancy list that reconciles inpatient charge details, physician orders, and nursing execution records. Every discrepancy carries a four-part evidence anchor: charge number, order number, execution number, and the exact policy clause it rests on. Only after a billing clerk confirms each item line by line is a single idempotent write-back sent to the HIS, returning a receipt number. Items that cannot be resolved are explicitly parked as pending, and no source byte is ever modified.

> This tool works at the level of accounts and paperwork. It gives no diagnosis or treatment advice, never signs on anyone's behalf, and all proposed actions are drafts that require human confirmation before submission.

## Who uses it

| Role | When | What they get |
|------|------|---------------|
| Inpatient billing clerk | 16:30–17:30 before daily settlement | A discrepancy list grouped by category and responsible role, each line anchored to source rows and policy clauses |
| Ward nurse | When execution-record checks are routed to the ward | A view of missing executions and inverted order/execution timestamps |
| Attending physician | When order clarifications are routed over | Pending orders with start/stop times and their matched charge lines |
| Billing supervisor | Batch review before submission | ERROR/WARNING counts, confirmation progress, and a separate pending list |
| IT staff | Interface changes and credential setup | Configuration checklist, connectivity self-check, batch ledger, and step-level trace |

## What it does

- **Three sources, one list.** Charges, orders, and execution records align on encounter number plus item code plus time window. A one-to-many match is rejected as ambiguous — no "first row", no "latest row".
- **Every claim cites its clause.** Not "something differs", but "charge ZD2026110003 falls outside the admission window plus the grace period, per Negative List §4, rule 6".
- **Routed by role.** A configurable category-to-role map changes assignment without touching the engine.
- **No input, no verdict.** Without a guide-price table, catalog dictionary, or admission dates, the affected rule produces nothing and records a pending input — no guessing, no heuristic fallback.
- **Confirmation gates submission.** Unconfirmed ERROR items disable the submit button (a button state, not a dialog). Model output never writes back and never advances item state.
- **Idempotent write-back.** Resubmitting the same key yields one adjustment order and reuses the first receipt. Failed writes land in `pending_writeback` without changing business state.
- **Failures speak plainly.** Bad encoding, missing columns, stale tokens, and empty batches each report what went wrong and how to fix it. An empty batch is never reported as "no discrepancies".

## Quick start

Install with Python 3.10+, copy `.env.example` to `.env`, fill in the HIS and model endpoints, then launch the desktop window:

```bash
pip install -e .
python -m icc.ui.app
python -m icc.cli doctor
python -m icc.cli run-batch --source file --dir tests/samples/ --settlement-period 2026-11 --out out/findings.csv
```

Four CLI subcommands are available for operations: `run-batch`, `export`, `replay`, and `doctor`. The desktop window remains the primary path.

## Quality evidence

Gold standard: 52 manually labeled cases (28 negatives). Hard-check layer: precision 1.0, recall 0.9167, reject rate 1.0, false-positive rate 0.0. Full matrix in `reports/gold-matrix.json`; model layer is scored separately in `reports/gold-model-matrix.json`.

## License

MIT

---

## Follow Us

Scan the QR code to follow our official account for updates and community access:

![Follow Us](qrcode.jpg)