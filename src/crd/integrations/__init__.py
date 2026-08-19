"""Outbound integration plugins - talk to external systems, not clouds.

Not a `providers/` package (no cloud SDK, no `DiscoveryProvider`) and not part
of `core/` (core must not know any specific integration exists). See
docs/ADR-004-transformiq-http-exporter.md.
"""

from __future__ import annotations
