"""Low-level HTTP client for the Sage Business Cloud Accounting (South Africa) API.

API shape (v2.0.0):
    {base_url}/{Entity}/{Action}[/{id}]?apikey=...&companyid=...
Authentication is HTTP Basic with the Sage login (email + password) plus an
API key issued by Sage. Collection endpoints accept OData-style query options
($top, $skip, $filter, $orderby) and answer with:
    {"TotalResults": n, "ReturnedResults": m, "Results": [...]}
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, Optional

import requests

from .errors import SageAPIError, SageAuthError, SageConfigError

DEFAULT_BASE_URL = "https://accounting.sageone.co.za/api/2.0.0"
MAX_PAGE_SIZE = 100  # the API returns at most 100 records per request
RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass
class SageConfig:
    username: str
    password: str = field(repr=False)
    api_key: str = field(repr=False)
    company_id: Optional[int] = None
    base_url: str = DEFAULT_BASE_URL
    timeout: float = 30.0

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "SageConfig":
        """Build a config from SAGE_USERNAME, SAGE_PASSWORD, SAGE_API_KEY,
        SAGE_COMPANY_ID (optional) and SAGE_BASE_URL (optional)."""
        env = os.environ if env is None else env
        missing = [k for k in ("SAGE_USERNAME", "SAGE_PASSWORD", "SAGE_API_KEY") if not env.get(k)]
        if missing:
            raise SageConfigError("Missing environment variable(s): " + ", ".join(missing))
        company = env.get("SAGE_COMPANY_ID")
        try:
            company_id = int(company) if company else None
        except ValueError as exc:
            raise SageConfigError(f"SAGE_COMPANY_ID must be a number, got {company!r}") from exc
        return cls(
            username=env["SAGE_USERNAME"],
            password=env["SAGE_PASSWORD"],
            api_key=env["SAGE_API_KEY"],
            company_id=company_id,
            base_url=env.get("SAGE_BASE_URL") or DEFAULT_BASE_URL,
        )


class Resource:
    """CRUD helpers for one API entity, e.g. ``Customer`` or ``TaxInvoice``."""

    def __init__(self, client: "SageClient", entity: str, company_scoped: bool = True):
        self.client = client
        self.entity = entity
        self.company_scoped = company_scoped

    def list(self, **query: Any) -> Iterator[Dict[str, Any]]:
        """Iterate every record, following pages. Accepts filter, orderby,
        max_results and page_size keyword arguments."""
        return self.client.paginate(f"{self.entity}/Get", company_scoped=self.company_scoped, **query)

    def get(self, record_id: int) -> Dict[str, Any]:
        return self.client.request("GET", f"{self.entity}/Get/{record_id}", company_scoped=self.company_scoped)

    def save(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Create (no ``ID``) or update (with ``ID``) a record."""
        return self.client.request("POST", f"{self.entity}/Save", json=data, company_scoped=self.company_scoped)

    def delete(self, record_id: int) -> Any:
        return self.client.request("DELETE", f"{self.entity}/Delete/{record_id}", company_scoped=self.company_scoped)


class SageClient:
    def __init__(self, config: SageConfig, session: Optional[requests.Session] = None,
                 max_retries: int = 3, backoff: float = 1.0):
        self.config = config
        self.session = session or requests.Session()
        self.session.auth = (config.username, config.password)
        self.session.headers.update({"Accept": "application/json"})
        self.max_retries = max_retries
        self.backoff = backoff

        self.companies = Resource(self, "Company", company_scoped=False)
        self.customers = Resource(self, "Customer")
        self.suppliers = Resource(self, "Supplier")
        self.items = Resource(self, "Item")
        self.accounts = Resource(self, "Account")
        self.bank_accounts = Resource(self, "BankAccount")
        self.tax_types = Resource(self, "TaxType")
        self.tax_invoices = Resource(self, "TaxInvoice")
        self.quotes = Resource(self, "Quote")
        self.customer_receipts = Resource(self, "CustomerReceipt")
        self.supplier_invoices = Resource(self, "SupplierInvoice")
        self.supplier_payments = Resource(self, "SupplierPayment")

    @classmethod
    def from_env(cls) -> "SageClient":
        return cls(SageConfig.from_env())

    # ------------------------------------------------------------------ HTTP
    def _params(self, company_scoped: bool, extra: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        params: Dict[str, Any] = {"apikey": self.config.api_key}
        if company_scoped:
            if self.config.company_id is None:
                raise SageConfigError(
                    "A company id is required for this call. Set SAGE_COMPANY_ID "
                    "(run `sage-sa companies` to find it)."
                )
            params["companyid"] = self.config.company_id
        if extra:
            params.update({k: v for k, v in extra.items() if v is not None})
        return params

    def request(self, method: str, path: str, *, params: Optional[Dict[str, Any]] = None,
                json: Any = None, company_scoped: bool = True) -> Any:
        url = f"{self.config.base_url.rstrip('/')}/{path.lstrip('/')}"
        query = self._params(company_scoped, params)
        for attempt in range(self.max_retries + 1):
            resp = self.session.request(method, url, params=query, json=json, timeout=self.config.timeout)
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else self.backoff * 2 ** attempt
                time.sleep(delay)
                continue
            return self._handle(resp)
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def _handle(resp: requests.Response) -> Any:
        if resp.ok:
            if not resp.content:
                return None
            try:
                return resp.json()
            except ValueError:
                return resp.text
        message = resp.text.strip() or resp.reason
        try:
            body = resp.json()
            if isinstance(body, dict):
                message = body.get("Message") or body.get("message") or message
        except ValueError:
            pass
        # Never echo the API key back in error messages.
        url = resp.url.split("?", 1)[0]
        cls = SageAuthError if resp.status_code in (401, 403) else SageAPIError
        raise cls(resp.status_code, message, url)

    def paginate(self, path: str, *, filter: Optional[str] = None, orderby: Optional[str] = None,
                 max_results: Optional[int] = None, page_size: int = MAX_PAGE_SIZE,
                 company_scoped: bool = True) -> Iterator[Dict[str, Any]]:
        page_size = max(1, min(page_size, MAX_PAGE_SIZE))
        skip = 0
        yielded = 0
        while True:
            top = page_size if max_results is None else min(page_size, max_results - yielded)
            if top <= 0:
                return
            data = self.request("GET", path, company_scoped=company_scoped, params={
                "$top": top, "$skip": skip, "$filter": filter, "$orderby": orderby,
            })
            results = (data or {}).get("Results") or []
            for record in results:
                yield record
                yielded += 1
            skip += len(results)
            total = (data or {}).get("TotalResults")
            if not results or len(results) < top or (total is not None and skip >= total):
                return
