"""Shared zeep client for the local development ILIAS. Nothing is printed.

Settings, all from environment variables (nothing is read from a file):
  ILIAS_SOAP_URL   for example http://localhost:8080/soap/server.php
  ILIAS_CLIENT     the ILIAS client id
  ILIAS_USERNAME   an ILIAS administrator (the scripts import users and make courses)
  ILIAS_PASSWORD
  ILIAS_CONNECT_PORT  optional: ILIAS builds URLs from the Host header, so a stack whose published port differs
                   from its base URL port needs the client to connect to one and claim the other.
  ENR_ILIAS_CONTAINER, ENR_DB_CONTAINER  optional: the containers of the stack under test. The defaults are the
                   development stack (ilias-dev-ilias-1, ilias-dev-db-1).
A missing variable stops the script with its name. The script refuses every host except localhost and 127.0.0.1,
and every docker CLI that does not talk to a local socket, before any client or session exists.
"""
import os
import subprocess
import sys
from urllib.parse import urlsplit

import requests
from zeep import Client
from zeep.transports import Transport

LOCAL_HOSTS = ("localhost", "127.0.0.1")


def setting(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Environment variable {name} is not set. See the docstring of scripts/soap.py.")
    return value


def require_local(url: str) -> None:
    if urlsplit(url).hostname not in LOCAL_HOSTS:
        sys.exit("ILIAS_SOAP_URL is not localhost or 127.0.0.1. This script only runs against a local development ILIAS. Stop.")


def require_local_docker() -> None:
    check = subprocess.run(["bash", os.path.join(os.path.dirname(os.path.abspath(__file__)), "require_local_docker.sh")],
                           capture_output=True, text=True)
    if check.returncode != 0:
        sys.exit(check.stderr.strip() or "the docker CLI is not local. Stop.")


URL = setting("ILIAS_SOAP_URL")
require_local(URL)
require_local_docker()
ILIAS_CONTAINER = os.environ.get("ENR_ILIAS_CONTAINER", "ilias-dev-ilias-1")
DB_CONTAINER = os.environ.get("ENR_DB_CONTAINER", "ilias-dev-db-1")
CLIENT_ID = setting("ILIAS_CLIENT")
HOST = urlsplit(URL).netloc
CONNECT_PORT = os.environ.get("ILIAS_CONNECT_PORT")


class _Rewrite(requests.adapters.HTTPAdapter):
    def send(self, request, **kw):
        if CONNECT_PORT and HOST in request.url:
            name = HOST.split(":")[0]
            request.url = request.url.replace(HOST, f"{name}:{CONNECT_PORT}")
            request.headers["Host"] = HOST
        return super().send(request, **kw)


def http_session() -> requests.Session:
    """A requests session that applies ILIAS_CONNECT_PORT. Use it for every plain HTTP request to ILIAS."""
    s = requests.Session()
    s.mount("http://", _Rewrite())
    return s


def client() -> Client:
    return Client(f"{URL}?client_id={CLIENT_ID}&wsdl", transport=Transport(session=http_session(), timeout=300, operation_timeout=300))


def login(c: Client, user: str | None = None, password: str | None = None) -> str:
    return c.service.login(
        client=CLIENT_ID,
        username=user or setting("ILIAS_USERNAME"),
        password=password or setting("ILIAS_PASSWORD"),
    )
