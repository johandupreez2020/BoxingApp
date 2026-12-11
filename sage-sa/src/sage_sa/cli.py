"""Command-line interface: ``sage-sa <command> ...``.

Credentials come from environment variables, or from a ``.env`` file in the
current directory (see ``.env.example``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Optional

from .client import SageClient, SageConfig
from .errors import SageAPIError, SageConfigError

# CLI name -> SageClient attribute
ENTITIES = {
    "customers": "customers",
    "suppliers": "suppliers",
    "items": "items",
    "accounts": "accounts",
    "bank-accounts": "bank_accounts",
    "tax-types": "tax_types",
    "invoices": "tax_invoices",
    "quotes": "quotes",
    "receipts": "customer_receipts",
    "supplier-invoices": "supplier_invoices",
    "supplier-payments": "supplier_payments",
}

# Columns shown in table output, first ones found win.
COLUMNS = ["ID", "Code", "DocumentNumber", "Name", "Description", "CustomerName",
           "SupplierName", "Date", "Total", "AmountDue", "Balance", "Active"]


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader: KEY=VALUE lines, existing variables win."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key.strip(), value)


def print_table(rows: List[Dict[str, Any]], out=None) -> None:
    out = out or sys.stdout
    if not rows:
        print("(no results)", file=out)
        return
    cols = [c for c in COLUMNS if any(c in r for r in rows)][:6] or list(rows[0].keys())[:6]
    cells = [[str(r.get(c, "") if r.get(c) is not None else "") for c in cols] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)), file=out)
    print("  ".join("-" * w for w in widths), file=out)
    for row in cells:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)), file=out)


def emit(data: Any, as_json: bool) -> None:
    if as_json:
        json.dump(data, sys.stdout, indent=2, default=str)
        print()
    elif isinstance(data, list):
        print_table(data)
    else:
        json.dump(data, sys.stdout, indent=2, default=str)
        print()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sage-sa", description="Work with Sage Accounting (South Africa) from the command line.")
    p.add_argument("--company", type=int, help="Company id (overrides SAGE_COMPANY_ID)")
    p.add_argument("--json", action="store_true", help="Print raw JSON instead of a table")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("companies", help="List the companies your login can access")

    ls = sub.add_parser("list", help="List records of an entity")
    ls.add_argument("entity", choices=sorted(ENTITIES))
    ls.add_argument("--filter", help="OData filter, e.g. \"Name eq 'Acme'\"")
    ls.add_argument("--orderby", help="OData order, e.g. \"Name desc\"")
    ls.add_argument("--limit", type=int, default=50, help="Maximum records (0 = all, default 50)")

    get = sub.add_parser("get", help="Show one record")
    get.add_argument("entity", choices=sorted(ENTITIES))
    get.add_argument("id", type=int)

    save = sub.add_parser("save", help="Create or update a record from a JSON file ('-' for stdin)")
    save.add_argument("entity", choices=sorted(ENTITIES))
    save.add_argument("file")

    rm = sub.add_parser("delete", help="Delete a record")
    rm.add_argument("entity", choices=sorted(ENTITIES))
    rm.add_argument("id", type=int)
    rm.add_argument("--yes", action="store_true", help="Confirm the delete")
    return p


def run(args: argparse.Namespace, client: SageClient) -> int:
    if args.command == "companies":
        emit(list(client.companies.list()), args.json)
        return 0

    resource = getattr(client, ENTITIES[args.entity])
    if args.command == "list":
        rows = list(resource.list(filter=args.filter, orderby=args.orderby,
                                  max_results=args.limit or None))
        emit(rows, args.json)
    elif args.command == "get":
        emit(resource.get(args.id), True)
    elif args.command == "save":
        fh = sys.stdin if args.file == "-" else open(args.file, encoding="utf-8")
        with fh:
            payload = json.load(fh)
        emit(resource.save(payload), True)
    elif args.command == "delete":
        if not args.yes:
            print(f"Refusing to delete {args.entity} {args.id} without --yes", file=sys.stderr)
            return 2
        resource.delete(args.id)
        print(f"Deleted {args.entity} {args.id}")
    return 0


def main(argv: Optional[Iterable[str]] = None, client: Optional[SageClient] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        if client is None:
            load_dotenv()
            config = SageConfig.from_env()
            if args.company is not None:
                config.company_id = args.company
            client = SageClient(config)
        elif args.company is not None:
            client.config.company_id = args.company
        return run(args, client)
    except SageConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except SageAPIError as exc:
        print(f"Sage API error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
