"""Turn a failure message into a one-line reason a person can act on."""

from __future__ import annotations

import re

NETWORK_PATTERNS = [
    r"getaddrinfo",
    r"Name or service not known",
    r"Temporary failure in name resolution",
    r"nodename nor servname",
    r"Network is unreachable",
    r"No route to host",
    r"ENOTFOUND",
    r"ENETUNREACH",
    r"EAI_AGAIN",
    r"ECONNREFUSED",
    r"Failed to resolve",
    r"ConnectionError",
    r"ConnectError",
    r"NewConnectionError",
    r"MaxRetryError",
    r"URLError",
    r"fetch failed",
    r"dial tcp",
    r"no such host",
    r"Could not resolve host",
    r"Operation not permitted.*connect",
]

HOST_PATTERNS = [
    r"host='([^']+)'",
    r"ENOTFOUND ([A-Za-z0-9.-]+)",
    r"EAI_AGAIN ([A-Za-z0-9.-]+)",
    r"Failed to resolve '([^']+)'",
    r"lookup ([A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    r"dial tcp: lookup ([A-Za-z0-9.-]+)",
    r"Could not resolve host: ([A-Za-z0-9.-]+)",
    r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})",
]

ENV_PATTERNS = [
    r"KeyError: '([A-Z][A-Z0-9_]{2,})'",
    r"KeyError: \"([A-Z][A-Z0-9_]{2,})\"",
    r"environment variable[ \"'`]+([A-Z][A-Z0-9_]{2,})",
    r"\b([A-Z][A-Z0-9_]{2,}) (?:is not set|is required|must be set|not set)",
    r"process\.env\.([A-Z][A-Z0-9_]{2,})",
    r"os\.environ\[['\"]([A-Z][A-Z0-9_]{2,})",
]

HOME_PATTERNS = [
    (
        r"Please tell me who you are|unable to auto-detect email address|Author identity unknown",
        "git has no user.name/user.email",
    ),
    (r"\.gitconfig", "reads ~/.gitconfig"),
    (r"\.npmrc", "reads ~/.npmrc"),
    (
        r"\.aws/|AWS credentials|NoCredentialsError|Unable to locate credentials",
        "needs credentials from HOME",
    ),
    (
        r"\.ssh/|Host key verification failed|Permission denied \(publickey",
        "needs SSH keys from HOME",
    ),
    (r"\.netrc", "reads ~/.netrc"),
    (r"\.config/", "reads a config file from HOME"),
    (r"\.cache/", "expects a cache in HOME"),
]


def first_line(message: str, width: int = 110) -> str:
    for line in message.splitlines():
        line = line.strip()
        if line and not line.startswith(("Traceback", 'File "', "at ", "^")):
            return line if len(line) <= width else line[: width - 1] + "…"
    return ""


def hosts(message: str) -> list[str]:
    found: list[str] = []
    for pattern in HOST_PATTERNS:
        for match in re.findall(pattern, message):
            host = match.strip(".").lower()
            if host in ("localhost", "127.0.0.1", "0.0.0.0") or host in found:
                continue
            found.append(host)
    return found


def reason(condition: str, message: str) -> str:
    """Best guess at why a test failed under one condition."""
    if condition == "network":
        names = hosts(message)
        if names:
            return "reaches " + ", ".join(names[:3])
        if any(re.search(p, message) for p in NETWORK_PATTERNS):
            return "needs the network"
    if condition == "env":
        for pattern in ENV_PATTERNS:
            match = re.search(pattern, message)
            if match:
                return f"needs ${match.group(1)}"
    if condition == "home":
        for pattern, text in HOME_PATTERNS:
            if re.search(pattern, message):
                return text
    return first_line(message)
