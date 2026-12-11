# sage-sa

A Python client and command-line tool for the **Sage Business Cloud Accounting (South Africa)** API
(`https://accounting.sageone.co.za/api/2.0.0`).

## What you need from Sage

1. A Sage Accounting login (email and password) with access to the company.
2. An **API key**. Request it from Sage (developer / integrations support). Keys usually look like
   `{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}`.
3. The **company id**. Run `sage-sa companies` once your login and key are set.

## Setup

```bash
cd sage-sa
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env   # then edit .env
```

## CLI

```bash
sage-sa companies                                  # find your company id
sage-sa list customers --limit 20
sage-sa list invoices --filter "AmountDue gt 0" --orderby "Date desc"
sage-sa get customers 12345
sage-sa save invoices examples/invoice.json        # create (no ID) or update (with ID)
sage-sa delete quotes 678 --yes
sage-sa --json list items                          # raw JSON output
sage-sa --company 999 list suppliers               # override the company id
```

Entities: `customers`, `suppliers`, `items`, `accounts`, `bank-accounts`, `tax-types`, `invoices`,
`quotes`, `receipts`, `supplier-invoices`, `supplier-payments`.

## Python

```python
from sage_sa import SageClient

client = SageClient.from_env()
for c in client.customers.list(filter="Active eq true", orderby="Name", max_results=50):
    print(c["ID"], c["Name"])

new = client.customers.save({"Name": "Acme (Pty) Ltd", "Email": "accounts@acme.co.za"})
```

Every entity exposes `list(filter=, orderby=, max_results=)`, `get(id)`, `save(dict)` and `delete(id)`.
For an endpoint without a helper, call `client.request("GET", "Entity/Action", params={...})` or
`client.paginate("Entity/Get")`. You can add helpers with `Resource(client, "EntityName")`.

## How it works

- HTTP Basic auth with your Sage login, plus `apikey` and `companyid` query parameters.
- Collection calls are paged with `$top`/`$skip` (at most 100 per request) and accept OData
  `$filter` and `$orderby`.
- 429 and 5xx responses are retried with exponential backoff (honouring `Retry-After`).
- Error messages never include the API key.
- Sage limits each API key to a daily request quota, so keep `--limit` sensible on large lists.

## Tests

```bash
pytest
```

Tests mock the HTTP calls and need no credentials.

## Notes

- Field names on save (for example `CustomerId`, `Lines`, `TaxTypeId` on invoices) follow Sage's API
  documentation. Check them against the docs for your account before posting real documents.
  `examples/invoice.json` is a template with placeholder ids.
- Keep `.env` out of git. It is already in `.gitignore`.
