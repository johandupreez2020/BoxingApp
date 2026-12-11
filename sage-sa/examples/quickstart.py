"""Small example of using the client from Python.

Run with credentials in the environment (or a .env you load yourself):
    python examples/quickstart.py
"""

from sage_sa import SageClient

client = SageClient.from_env()

print("Companies:")
for company in client.companies.list():
    print(f"  {company['ID']}: {company['Name']}")

if client.config.company_id:
    print("\nFirst 10 customers by name:")
    for customer in client.customers.list(orderby="Name", max_results=10):
        print(f"  {customer['ID']}: {customer['Name']}  balance {customer.get('Balance')}")

    print("\nUnpaid invoices:")
    for inv in client.tax_invoices.list(filter="AmountDue gt 0", max_results=20):
        print(f"  {inv.get('DocumentNumber')}  {inv.get('CustomerName')}  due {inv.get('AmountDue')}")
