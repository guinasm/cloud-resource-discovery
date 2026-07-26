"""Cloud-agnostic core: contracts, domain models, registry, and pipeline.

This package must never import a cloud SDK (boto3, azure-sdk, google-cloud-*)
or a runtime-host SDK. See docs/ARCHITECTURE.md.
"""
