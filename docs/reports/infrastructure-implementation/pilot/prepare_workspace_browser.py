#!/usr/bin/env python3
"""Reserve fixed free loopback ports and private mounts for the isolated browser pilot."""
import json
import socket
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def prepare():
    info = json.loads((ROOT / '.if-tools/workspace-backend/current.json').read_text())
    for port in (18091, 5178):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', port))
    label = info['database'].removeprefix('if_workspace_')
    private = ROOT / '.if-tools/workspace-backend' / label / 'browser'
    private.mkdir(parents=True, exist_ok=True)
    original = (ROOT / '.if-tools/workspace-backend.env').read_text()
    (ROOT / '.if-tools/workspace-browser.env').write_text(original + 'IF_WORKSPACE_BROWSER_PRIVATE=' + private.as_posix() + '\n')
    print(json.dumps({'private_fixture_directory_created':True, 'loopback_ports_free':[18091,5178],
        'development_services_changed':False}))


if __name__ == '__main__':
    prepare()
