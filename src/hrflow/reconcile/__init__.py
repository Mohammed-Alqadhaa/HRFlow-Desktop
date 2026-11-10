"""HRFlow Reconcile: compare several employee datasets and turn the differences into reviewable work.

The package is offline and deterministic:

* :mod:`hrflow.reconcile.schema` - what a source is (generic templates, never a claim that a file is an
  official export), the comparable fields, pay definitions and value normalisation;
* :mod:`hrflow.reconcile.mapping` - column suggestions and the mapping check a person confirms;
* :mod:`hrflow.reconcile.engine` - identity matching (identifiers only, never names) and field-level
  comparison with source provenance;
* :mod:`hrflow.reconcile.service` - the reconciliation operation on top of the shared operation store
  and case engine (:mod:`hrflow.operations`);
* :mod:`hrflow.reconcile.package` - the deliverables: findings, proposals, per-source action lists,
  unresolved exceptions, decision history, summary and a verified manifest.
"""
