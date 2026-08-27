"""IBM Cloud enrichers.

`cost.IbmCostEnricher` is implemented: it populates `Resource.cost` using
IBM Cloud Usage Reports (actual month-to-date spend only - there is no
rate-estimate fallback tier for v1), mirroring the actual-cost half of
`providers/aws/enrichers/cost.py` / `providers/azure/enrichers/cost.py`. See
TODO.md for known limitations.
"""
