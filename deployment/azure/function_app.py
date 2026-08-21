"""Entry point Azure Functions looks for at the deployment package root.

Re-exports the real `FunctionApp` object so the actual code stays under
`src/crd/runtime_hosts/azure_functions/`, consistent with the rest of the
project's package layout - this file only exists because the Azure
Functions Python runtime expects `function_app.py` at the package root.
"""

from crd.runtime_hosts.azure_functions.function_app import app  # noqa: F401
