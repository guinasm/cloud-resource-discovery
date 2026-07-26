"""Provider packages. Each cloud provider (aws, azure, gcp, oci) is a
self-contained package implementing the core contracts. Only this layer
may import a cloud SDK.
"""
