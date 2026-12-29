"""Vendor API client for this app (layout and rules: api_client/client_abc.py docstring)."""

from .client import Client
from .client_abc import (
    ApiError,
    AuthError,
    EntitlementError,
    NotFoundError,
    RateLimitError,
    RequestError,
    ResponseError,
    ServerError,
    TransportError,
)

__all__ = [
    'ApiError',
    'AuthError',
    'Client',
    'EntitlementError',
    'NotFoundError',
    'RateLimitError',
    'RequestError',
    'ResponseError',
    'ServerError',
    'TransportError',
]
