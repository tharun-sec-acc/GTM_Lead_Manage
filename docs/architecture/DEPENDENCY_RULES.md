# Dependency review

From the root run `python scripts/architecture_inventory.py` after changing module imports. Review the resulting DEPENDENCY_MAP diff. Investigate new two-way imports and service calls that commit within a caller-owned transaction. Function-local imports count toward cycles.

Keep HTTP parsing in routes and queue primitives in task adapters. In particular, workflow delivery may invoke enroll_customer_event, which must leave the transaction open. A consumer calling start_execution directly would commit too early. Enforcing a project-wide import allowlist in CI remains open.
