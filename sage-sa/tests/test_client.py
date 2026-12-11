import json

import pytest
import responses

from sage_sa import SageAPIError, SageAuthError, SageClient, SageConfig, SageConfigError
from sage_sa.cli import main

BASE = "https://accounting.sageone.co.za/api/2.0.0"


@pytest.fixture
def client():
    cfg = SageConfig(username="u@example.com", password="pw", api_key="{KEY}", company_id=42)
    return SageClient(cfg, backoff=0)


def test_config_from_env_requires_credentials():
    with pytest.raises(SageConfigError):
        SageConfig.from_env({"SAGE_USERNAME": "u"})
    cfg = SageConfig.from_env({"SAGE_USERNAME": "u", "SAGE_PASSWORD": "p",
                               "SAGE_API_KEY": "k", "SAGE_COMPANY_ID": "7"})
    assert cfg.company_id == 7
    assert "password=" not in repr(cfg) and "api_key=" not in repr(cfg)


@responses.activate
def test_auth_and_query_params(client):
    responses.get(f"{BASE}/Customer/Get/5", json={"ID": 5, "Name": "Acme"})
    assert client.customers.get(5)["Name"] == "Acme"
    req = responses.calls[0].request
    assert "apikey=%7BKEY%7D" in req.url and "companyid=42" in req.url
    assert req.headers["Authorization"].startswith("Basic ")


@responses.activate
def test_pagination_follows_skip(client):
    page1 = {"TotalResults": 150, "ReturnedResults": 100, "Results": [{"ID": i} for i in range(100)]}
    page2 = {"TotalResults": 150, "ReturnedResults": 50, "Results": [{"ID": i} for i in range(100, 150)]}
    responses.get(f"{BASE}/Customer/Get", json=page1)
    responses.get(f"{BASE}/Customer/Get", json=page2)
    ids = [r["ID"] for r in client.customers.list()]
    assert ids == list(range(150))
    assert "%24skip=100" in responses.calls[1].request.url


@responses.activate
def test_max_results_limits_top(client):
    responses.get(f"{BASE}/Item/Get", json={"TotalResults": 500, "Results": [{"ID": i} for i in range(10)]})
    assert len(list(client.items.list(max_results=10))) == 10
    assert "%24top=10" in responses.calls[0].request.url
    assert len(responses.calls) == 1


@responses.activate
def test_errors_hide_api_key(client):
    responses.get(f"{BASE}/Customer/Get/1", status=401, json={"Message": "Invalid credentials"})
    with pytest.raises(SageAuthError) as exc:
        client.customers.get(1)
    assert "Invalid credentials" in str(exc.value)
    assert "KEY" not in exc.value.url


@responses.activate
def test_retries_on_429(client):
    responses.get(f"{BASE}/Customer/Get/1", status=429)
    responses.get(f"{BASE}/Customer/Get/1", json={"ID": 1})
    assert client.customers.get(1) == {"ID": 1}


@responses.activate
def test_server_error_raises_after_retries(client):
    responses.get(f"{BASE}/Customer/Get/1", status=500, body="boom")
    with pytest.raises(SageAPIError):
        client.customers.get(1)
    assert len(responses.calls) == client.max_retries + 1


def test_company_id_required():
    c = SageClient(SageConfig(username="u", password="p", api_key="k"))
    with pytest.raises(SageConfigError):
        c.customers.get(1)


@responses.activate
def test_companies_do_not_need_company_id():
    c = SageClient(SageConfig(username="u", password="p", api_key="k"))
    responses.get(f"{BASE}/Company/Get", json={"TotalResults": 1, "Results": [{"ID": 1, "Name": "Co"}]})
    assert list(c.companies.list()) == [{"ID": 1, "Name": "Co"}]
    assert "companyid" not in responses.calls[0].request.url


@responses.activate
def test_save_posts_json(client):
    responses.post(f"{BASE}/Customer/Save", json={"ID": 9, "Name": "New"})
    assert client.customers.save({"Name": "New"})["ID"] == 9
    assert json.loads(responses.calls[0].request.body) == {"Name": "New"}


@responses.activate
def test_cli_list_table(client, capsys):
    responses.get(f"{BASE}/Customer/Get", json={"TotalResults": 1, "Results": [{"ID": 1, "Name": "Acme", "Balance": 10.5}]})
    assert main(["list", "customers"], client=client) == 0
    out = capsys.readouterr().out
    assert "Acme" in out and "Balance" in out


def test_cli_delete_needs_yes(client, capsys):
    assert main(["delete", "customers", "3"], client=client) == 2
