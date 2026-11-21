"""Synthetic owned subprocess for resource tests; never used as an ODK validator."""
import json
import os
import sys
import time

mode = sys.argv[1]
if mode == 'wait':
    print('ready', flush=True)
    time.sleep(30)
elif mode == 'flood':
    for _ in range(128):
        os.write(1, b'x' * 4096)
        os.write(2, b'y' * 4096)
elif mode == 'environment':
    print(json.dumps(dict(os.environ), sort_keys=True))
elif mode == 'reject':
    print('synthetic invalid form', file=sys.stderr)
    sys.exit(1)
elif mode == 'crash':
    sys.exit(7)
else:
    print('synthetic process complete')
