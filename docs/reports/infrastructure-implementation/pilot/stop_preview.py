"""Stop the vite preview a launcher started (Windows).

with_server.py starts the preview with shell=True and stops it with terminate(), which ends only the
cmd.exe wrapper; the node child kept listening (5179, 5180 after IF-4B.25B/26B). `owned_port` refuses
to start when the port is already taken, so whatever listens there afterwards was started by this run;
`stop` still checks the command line is a vite preview on that port before ending its process tree.
"""
import json
import subprocess
from contextlib import contextmanager


def _listeners(port):
    # No listener is a non-terminating error that still sets exit 1, so collect first and exit 0 explicitly.
    script = (f'$c = @(Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction SilentlyContinue); $c | '
              'ForEach-Object { $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)"; '
              '[pscustomobject]@{pid=$_.OwningProcess; cmd=$p.CommandLine} } | ConvertTo-Json -Compress; exit 0')
    out = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, text=True,
                         check=True).stdout.strip()
    rows = json.loads(out) if out else []
    return [rows] if isinstance(rows, dict) else rows


def stop(port):
    stopped = []
    for row in _listeners(port):
        cmd = row.get('cmd') or ''
        if 'vite' not in cmd or 'preview' not in cmd or f'--port {port}' not in cmd:
            raise RuntimeError(f'Port {port} is held by something other than our preview: {row}')
        subprocess.run(['taskkill', '/PID', str(row['pid']), '/T', '/F'], capture_output=True, check=False)
        stopped.append(row['pid'])
    assert not _listeners(port), f'Port {port} still listening after stop.'
    return stopped


@contextmanager
def owned_port(port):
    if _listeners(port):
        raise RuntimeError(f'Port {port} is already in use; refusing to start a preview there.')
    try:
        yield
    finally:
        stopped = stop(port)
        print(f'preview on {port}: stopped {stopped or "nothing (already gone)"}', flush=True)
