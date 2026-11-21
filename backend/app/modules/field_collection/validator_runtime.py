"""Bounded, cancellable local Java validation owned by one application runtime."""
import asyncio
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import tempfile

from .artifact import OdkValidation, ValidatorError, verify_artifact


@dataclass(frozen=True)
class ValidatorLimits:
    parallel: int = 1
    queued: int = 4
    queue_seconds: float = 5
    output_bytes: int = 65536
    artifact_bytes: int = 2097152
    heap_mb: int = 128

    def __post_init__(self):
        for value, minimum, maximum in ((self.parallel, 1, 4), (self.queued, 0, 16),
                (self.output_bytes, 1024, 1048576), (self.artifact_bytes, 1024, 8388608),
                (self.heap_mb, 64, 512)):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError('Validator resource limits must be bounded integers.')
        if type(self.queue_seconds) not in (int, float) or not 0 < self.queue_seconds <= 15:
            raise ValueError('Validator admission timeout must be finite and bounded.')


class ValidatorRunner:
    def __init__(self, limits=ValidatorLimits(), *, process_factory=asyncio.create_subprocess_exec):
        self.limits = limits
        self._factory = process_factory
        self._permits = asyncio.Semaphore(limits.parallel)
        self._admitted = 0
        self._tasks = set()
        self._closed = False

    async def close(self):
        self._closed = True
        tasks = tuple(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def validate(self, artifact, config):
        if self._closed or config.limits != self.limits:
            raise ValidatorError('Validator runtime is closed or resource configuration changed.')
        if len(artifact.xml) + len(artifact.manifest) > self.limits.artifact_bytes:
            raise ValidatorError('Validator artifact resource limit exceeded.')
        if self._admitted >= self.limits.parallel + self.limits.queued:
            raise ValidatorError('Validator admission capacity exceeded.')
        self._admitted += 1
        task = asyncio.current_task()
        self._tasks.add(task)
        acquired = False
        try:
            try:
                await asyncio.wait_for(self._permits.acquire(), self.limits.queue_seconds)
            except TimeoutError:
                raise ValidatorError('Validator admission timed out.') from None
            acquired = True
            return await self._run(artifact, config)
        finally:
            if acquired:
                self._permits.release()
            self._admitted -= 1
            self._tasks.discard(task)

    async def _stop(self, process):
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        async def discard(stream):
            while await stream.read(4096):
                pass
        # Drain without retaining bytes: wait() alone may block on full pipes.
        await asyncio.wait_for(asyncio.gather(discard(process.stdout), discard(process.stderr), process.wait()), 5)

    async def _finish(self, process, readers):
        for reader in readers:
            reader.cancel()
        if readers:
            await asyncio.gather(*readers, return_exceptions=True)
        if process is not None:
            await self._stop(process)

    async def _run(self, artifact, config):
        verify_artifact(artifact)
        java, jar = config.java_path.resolve(), config.jar_path.resolve()
        try:
            if not java.is_file() or not jar.is_file() or jar.stat().st_size > 33554432:
                raise ValidatorError('Pinned local validator is unavailable.')
            digest = hashlib.sha256(jar.read_bytes()).hexdigest()
            if digest != config.jar_sha256:
                raise ValidatorError('Pinned local validator is unavailable.')
            with tempfile.TemporaryDirectory(prefix='opsyn-validator-') as directory:
                source = Path(directory) / 'form.xml'
                source.write_bytes(artifact.xml)
                # Exclude credentials and Java option injection from the host environment.
                env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
                env.update(PATH=os.defpath, LANG='C.UTF-8', TMPDIR=directory, TMP=directory, TEMP=directory)
                process = None
                readers = []
                output = [bytearray(), bytearray()]
                total = 0
                async def read(stream, index):
                    nonlocal total
                    while chunk := await stream.read(4096):
                        total += len(chunk)
                        if total > self.limits.output_bytes:
                            raise ValidatorError('Validator diagnostic resource limit exceeded.')
                        output[index].extend(chunk)
                try:
                    spawning = asyncio.create_task(self._factory(str(java), '-Djava.awt.headless=true',
                        '-XX:ActiveProcessorCount=1', f'-Xmx{self.limits.heap_mb}m',
                        '-Djava.io.tmpdir=' + directory, '-jar', str(jar), str(source),
                        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE, cwd=directory, env=env, limit=8192))
                    try:
                        process = await asyncio.shield(spawning)
                    except asyncio.CancelledError:
                        process = await spawning
                        raise
                    readers = [asyncio.create_task(read(process.stdout, 0)),
                               asyncio.create_task(read(process.stderr, 1)), asyncio.create_task(process.wait())]
                    try:
                        async with asyncio.timeout(config.timeout_seconds):
                            await asyncio.gather(*readers)
                    except TimeoutError:
                        raise ValidatorError('Validator execution timed out.') from None
                    if process.returncode not in (0, 1):
                        raise ValidatorError('Validator execution failed.')
                    return OdkValidation(process.returncode == 0, process.returncode,
                        output[0].decode('utf-8', errors='replace'), output[1].decode('utf-8', errors='replace'),
                        digest, hashlib.sha256(artifact.xml).hexdigest())
                finally:
                    stopping = asyncio.create_task(self._finish(process, readers))
                    try:
                        await asyncio.shield(stopping)
                    except asyncio.CancelledError:
                        await stopping
                        raise
        except (OSError, TimeoutError):
            raise ValidatorError('Local validator process is unavailable.') from None
