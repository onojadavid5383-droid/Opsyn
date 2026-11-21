# Publication validator resource contract

`PublicationRuntime` owns one `ValidatorRunner`. Managed startup closes it before
closing the inbox pool. Active and queued validations are cancelled on close;
closing the runner is final. Reconfiguration requires a fresh runtime. No Java
process is started by construction or startup readiness.

Each runtime defaults to one running validator and four waiting validations.
Admission has a five-second queue deadline; excess admission is refused rather
than retaining an unbounded wait queue. XML plus manifest is capped at 2 MiB,
and combined stdout/stderr at 64 KiB. The Java command sets a 128 MiB maximum
heap and one active processor hint. Execution uses `ValidatorConfig`'s existing
60-second default timeout, at most 300 seconds. Limits are trusted operator
configuration, never request fields. Defined ceilings: four running, sixteen
queued, fifteen-second queue wait, 8 MiB artifact, 1 MiB diagnostics, 512 MiB heap.

Exact generated-artifact verification and the explicit JAR SHA-256 pin precede
launch. A private temporary directory contains only the artifact and validator
temporary files; stdin is closed. Arguments use direct execution with no shell.
The child receives a small constructed environment, excluding application secrets,
`JAVA_TOOL_OPTIONS`, `JDK_JAVA_OPTIONS` and `CLASSPATH`.

Cancellation, timeout, excessive output and shutdown kill and reap the owned
Java child. Pipe readers are cancelled, remaining output is discarded in bounded
chunks, and child exit/drain has a five-second cleanup deadline before private
files are removed. Normal diagnostic output is bounded too. An invalid form
returns a validator rejection; process/admission/resource failures do not authorize
publication. The existing API sanitizes these failures and retains its explicit
prepare/publish/recovery transaction boundaries.

These are per-process/runtime controls: worker count multiplies total budget.
Java heap is not a resident-memory limit and the processor hint is not an OS CPU
quota. The host must provide OS/container memory/CPU/network/filesystem/process
isolation and request draining, and validate these settings at projected load.
The runner owns its direct child; it is not a general descendant-process sandbox.
No source-provider call or database migration is performed by the runner.

The synchronous `artifact.validate_with_odk()` remains available for explicit
isolated CLI/compiler verification. It is not the publication HTTP execution
path and does not provide the managed runner's admission/cancellation controls.

Implementation/results: [IF-4B.12 note](../../../../docs/reports/infrastructure-implementation/IF-4B.12-implementation-note.md).
Reference: [Python subprocess API and pipe/deadlock guidance](https://docs.python.org/3.12/library/asyncio-subprocess.html).
