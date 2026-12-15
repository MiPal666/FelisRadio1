#!/usr/bin/env python3
"""Query OSV for the exact Python versions in a prepared FelisRadio1 payload.

No dependency installation or code execution from the payload is needed.
Exit 0: no matches; 1: findings; 2: incomplete audit/error.
OS-provided libraries and the hosted receiver require separate upstream review.
"""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile, BadZipFile

from prepare_vendor import MANIFEST

URL = "https://api.osv.dev/v1/querybatch"
MAX_RESPONSE = 4 * 1024 * 1024
MAX_MANIFEST = 256 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected OSV redirect")


def inventory(path):
    with ZipFile(path) as archive:
        members = [entry for entry in archive.infolist() if entry.filename == "runtime-info.json"]
        if len(members) != 1 or members[0].file_size > MAX_MANIFEST:
            raise ValueError("Invalid payload inventory")
        with archive.open(members[0]) as source:
            data = source.read(MAX_MANIFEST + 1)
    if len(data) > MAX_MANIFEST:
        raise ValueError("Payload inventory too large")
    manifest = json.loads(data)
    expected = json.loads(MANIFEST.read_text())
    if manifest != expected:
        raise ValueError("Payload inventory does not match the source pins")
    return sorted((name, info['version']) for name, info in manifest['packages'].items())


def query_osv(packages):
    payload = {"queries": [{"package": {"name": name, "ecosystem": "PyPI"},
                            "version": version} for name, version in packages]}
    request = Request(URL, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        if response.geturl() != URL:
            raise ValueError("Unexpected OSV response URL")
        data = response.read(MAX_RESPONSE + 1)
    if len(data) > MAX_RESPONSE:
        raise ValueError("OSV response too large")
    results = json.loads(data)["results"]
    if not isinstance(results, list) or len(results) != len(packages):
        raise ValueError("Incomplete OSV response")
    report = []
    for (name, version), result in zip(packages, results):
        if not isinstance(result, dict) or result.get("next_page_token") or result.get("error"):
            raise ValueError("Incomplete OSV result")
        vulnerabilities = result.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            raise ValueError("Invalid OSV vulnerability list")
        ids = []
        for item in vulnerabilities:
            identifier = item["id"]
            if not isinstance(identifier, str) or not identifier:
                raise ValueError("Invalid OSV identifier")
            ids.append(identifier)
        report.append({"package": name, "version": version, "advisories": sorted(set(ids))})
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path, nargs="?", default=Path(__file__).resolve().parents[1] / "vendor/runtime.zip")
    args = parser.parse_args(argv)
    try:
        report = query_osv(inventory(args.payload))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, BadZipFile) as error:
        print("Dependency audit incomplete: " + type(error).__name__, file=sys.stderr)
        return 2
    print(json.dumps({"source": URL, "ecosystem": "PyPI", "packages": report}, indent=2))
    return 1 if any(item["advisories"] for item in report) else 0


if __name__ == "__main__":
    sys.exit(main())
