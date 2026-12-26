"""
Outbound requests to customer-supplied CMMS addresses.

The address comes from a user, so it must not be able to reach this server's
own network. Redirects are refused for the same reason.
"""
import ipaddress
import os
import socket
import urllib.request
from urllib.parse import urlparse


class CredentialError(RuntimeError):
    """The CMMS rejected the API key."""


def check_url(url: str) -> None:
    """Raise ValueError unless url is HTTPS and resolves only to public addresses."""
    if os.environ.get("ALLOW_PRIVATE_CMMS_URLS") == "1":  # local development
        return
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("The CMMS address must start with https://")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parsed.hostname, parsed.port or 443)}
    except socket.gaierror:
        raise ValueError("The CMMS address could not be found")
    if not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError("The CMMS address must be a public server")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_url(request: urllib.request.Request, trusted: bool = False):
    """urlopen with the checks above. trusted is only for our own mock server."""
    if not trusted:
        check_url(request.full_url)
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=30)
