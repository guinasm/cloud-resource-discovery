"""AWS enrichers.

`cost.CostEnricher` is implemented: it populates `Resource.cost` for EC2
instances using AWS Cost Explorer (actual spend) with AWS Price List /
EC2 spot price history as a fallback estimate when actual data is
unavailable. See docs/CODING-STANDARDS.md "Represent money only with
currency and period" and TODO.md for known limitations.
"""
