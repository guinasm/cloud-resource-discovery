"""Azure enrichers.

`cost.AzureCostEnricher` is implemented: it populates `Resource.cost` for
Virtual Machines and Azure SQL databases using Azure Cost Management
(actual spend) with the Azure Retail Prices API as a fallback estimate,
mirroring `providers/aws/enrichers/cost.py`. See TODO.md for known
limitations.
"""
