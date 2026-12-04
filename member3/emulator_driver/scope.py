"""Target-scope whitelist filter.

Drops traffic / packages that are out of scope (Firebase, Stripe, Google
Analytics, ...). Works on plain hostnames and package names, so it can be
unit tested and reused by Member 2's mitmproxy work without any dependency on
mitmproxy itself.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from typing import Iterable, Optional
from urllib.parse import urlparse

DEFAULT_THIRD_PARTY = [
    "*.firebaseio.com", "*.firebase.com", "*.firebaseapp.com",
    "firebaseinstallations.googleapis.com", "firebase-settings.crashlytics.com",
    "*.crashlytics.com",
    "*.stripe.com", "*.stripe.network",
    "*.google-analytics.com", "google-analytics.com", "www.googletagmanager.com",
    "*.doubleclick.net", "*.googlesyndication.com", "*.googleadservices.com",
    "*.app-measurement.com", "*.facebook.com", "*.fbcdn.net",
    "*.gstatic.com", "play.googleapis.com", "android.clients.google.com",
    "connectivitycheck.gstatic.com", "*.sentry.io", "*.appsflyer.com",
    "*.adjust.com", "*.branch.io",
]

DEFAULT_PACKAGE_DENY = [
    "com.android.*", "com.google.android.*", "android", "com.google.*",
]


def _norm_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if host.startswith("[") and "]" in host:      # ipv6 literal
        return host[1:host.index("]")]
    if host.count(":") == 1:                       # host:port
        host = host.split(":")[0]
    return host


def _match(host: str, patterns: Iterable[str]) -> bool:
    for p in patterns:
        p = p.lower()
        if fnmatch.fnmatchcase(host, p):
            return True
        # "*.example.com" should also cover the bare "example.com"
        if p.startswith("*.") and host == p[2:]:
            return True
    return False


@dataclass
class ScopeFilter:
    """allow = hosts that ARE in scope (the target app's own backends).
    deny  = known third parties that are always dropped, even if they match allow.

    If `allow` is empty the filter runs in 'deny-list only' mode: everything
    not on the deny list is considered in scope.
    """
    allow: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=lambda: list(DEFAULT_THIRD_PARTY))
    app_package: Optional[str] = None
    package_deny: list[str] = field(default_factory=lambda: list(DEFAULT_PACKAGE_DENY))

    # ---- network ----
    def host_in_scope(self, host: str) -> bool:
        h = _norm_host(host)
        if not h:
            return False
        if _match(h, self.deny):
            return False
        if self.allow:
            return _match(h, self.allow)
        return True

    def url_in_scope(self, url: str) -> bool:
        parsed = urlparse(url if "://" in url else "//" + url)
        return self.host_in_scope(parsed.hostname or "")

    def filter_hosts(self, hosts: Iterable[str]) -> tuple[list[str], list[str]]:
        keep, drop = [], []
        for h in hosts:
            (keep if self.host_in_scope(h) else drop).append(h)
        return keep, drop

    # ---- packages (used by the UI driver to avoid wandering into other apps) ----
    def package_in_scope(self, package: str) -> bool:
        if not package:
            return False
        if self.app_package:
            return package == self.app_package
        return not _match(package, self.package_deny)

    # ---- config ----
    @classmethod
    def from_dict(cls, cfg: dict) -> "ScopeFilter":
        kwargs = {}
        if "allow" in cfg:
            kwargs["allow"] = list(cfg["allow"])
        deny = list(DEFAULT_THIRD_PARTY) if cfg.get("use_default_deny", True) else []
        deny += list(cfg.get("deny", []))
        kwargs["deny"] = deny
        if cfg.get("app_package"):
            kwargs["app_package"] = cfg["app_package"]
        return cls(**kwargs)

    @classmethod
    def from_yaml(cls, path: str) -> "ScopeFilter":
        import yaml
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(yaml.safe_load(f) or {})


def mitmproxy_addon(scope: ScopeFilter):
    """Return a mitmproxy addon object that kills out-of-scope flows.

    Usage (later, Member 2):  mitmdump -s my_addon.py   where my_addon.py has
        addons = [mitmproxy_addon(ScopeFilter.from_yaml('config/scope.yaml'))]
    """
    class _ScopeAddon:
        def __init__(self):
            self.dropped = 0

        def request(self, flow):                      # mitmproxy hook
            if not scope.host_in_scope(flow.request.pretty_host):
                self.dropped += 1
                flow.kill()

    return _ScopeAddon()
