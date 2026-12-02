"""Read selected Fontsource faces from a verified, version-pinned npm tarball."""
from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import io
import re
import tarfile
import time
import zlib
from contextlib import contextmanager

MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_TAR_BYTES = 32 * 1024 * 1024
MAX_MEMBER_BYTES = 4 * 1024 * 1024


class FontIntegrityError(ValueError):
    """A locked resource failed verification; never downgrade to fallback fonts."""


def validate_archive_pin(entry):
    try:
        package = entry['package']
        if package not in ('@fontsource-variable/noto-sans-sc', '@fontsource-variable/noto-serif-sc'):
            raise ValueError('Unexpected font package')
        slug = package.split('/')[1]
        version = entry['version']
        if not re.fullmatch(r'\d+\.\d+\.\d+', version):
            raise ValueError('Expected an exact font package version')
        if entry['archive'] != f'https://registry.npmjs.org/{package}/-/{slug}-{version}.tgz':
            raise ValueError('Unexpected font archive URL')
        if entry['url'] != f'https://cdn.jsdelivr.net/npm/{package}@{version}/index.css':
            raise ValueError('Font archive and stylesheet are for different packages')
        integrity = entry['archiveIntegrity']
        if not isinstance(integrity, str) or not integrity.startswith('sha512-'):
            raise ValueError('Expected SHA-512 archive integrity')
        digest = base64.b64decode(integrity[7:], validate=True)
        if len(digest) != hashlib.sha512().digest_size:
            raise ValueError('Invalid archive SHA-512')
        return digest
    except (KeyError, TypeError, ValueError) as exc:
        raise FontIntegrityError(f'Invalid font archive pin: {exc}') from exc


def _remaining_ms(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError('Font package deadline exceeded')
    return max(1, int(remaining * 1000))


class _PinnedMembers:
    def __init__(self, bundle, entry, deadline):
        self.bundle = bundle
        self.deadline = deadline
        css_url = entry['url']
        self.locked = {css_url: ('package/index.css', entry['sha256'])}
        prefix = css_url.removesuffix('index.css')
        for url, digest in entry['resources'].items():
            relative = url.removeprefix(prefix)
            if relative == url or not re.fullmatch(r'files/[a-z0-9-]+\.woff2', relative):
                raise FontIntegrityError('Unregistered path in font package lock')
            self.locked[url] = ('package/' + relative, digest)
        names = {name for name, _ in self.locked.values()}
        self.members = {}
        for member in bundle:
            if member.name in names:
                if not member.isfile() or member.name in self.members:
                    raise FontIntegrityError('Invalid or duplicate font package member')
                if not 0 < member.size <= MAX_MEMBER_BYTES:
                    raise FontIntegrityError('Invalid font package member size')
                self.members[member.name] = member

    def __getitem__(self, url):
        _remaining_ms(self.deadline)
        if url not in self.locked:
            raise FontIntegrityError(f'Unregistered font resource: {url}')
        name, digest = self.locked[url]
        if name not in self.members:
            raise FontIntegrityError(f'Font package member missing: {name}')
        with self.bundle.extractfile(self.members[name]) as stream:
            data = stream.read()
        if not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise FontIntegrityError(f'Invalid font SHA-256: {name}')
        if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
            raise FontIntegrityError(f'Font SHA-256 mismatch: {name}')
        return data


@contextmanager
def open_pinned_archive(data, entry, deadline):
    """Validate the archive before decoding it; return only named, verified members."""
    expected = validate_archive_pin(entry)
    _remaining_ms(deadline)
    if len(data) > MAX_ARCHIVE_BYTES or not hmac.compare_digest(hashlib.sha512(data).digest(), expected):
        raise FontIntegrityError('Font archive exceeds size limit or SHA-512 mismatch')
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as zipped:
            raw = zipped.read(MAX_TAR_BYTES + 1)
        if len(raw) > MAX_TAR_BYTES:
            raise FontIntegrityError('Expanded font archive exceeds size limit')
        _remaining_ms(deadline)
        bundle = tarfile.open(fileobj=io.BytesIO(raw), mode='r:')
    except (gzip.BadGzipFile, EOFError, tarfile.TarError, zlib.error) as exc:
        raise FontIntegrityError('Invalid font package format') from exc
    with bundle:
        try:
            members = _PinnedMembers(bundle, entry, deadline)
        except tarfile.TarError as exc:
            raise FontIntegrityError('Invalid font package member table') from exc
        _remaining_ms(deadline)
        yield members


def fetch_pinned_package(request, entry, deadline):
    """One bounded HTTPS request per family. The caller uses the result with 'with'."""
    validate_archive_pin(entry)
    url = entry['archive']
    response = request.get(url, timeout=_remaining_ms(deadline), max_redirects=0,
                           headers={'Range': f'bytes=0-{MAX_ARCHIVE_BYTES}'})
    try:
        if 300 <= response.status < 400 or response.url != url:
            raise FontIntegrityError('Font archive redirect rejected')
        if not response.ok:
            raise OSError(f'Font archive HTTP {response.status}')
        # Range caps the transfer on registries that support it; always bound the
        # actual bytes as well, including for a server that returns 200 instead.
        size = response.headers.get('content-length')
        if size and (not size.isdecimal() or int(size) > MAX_ARCHIVE_BYTES):
            raise FontIntegrityError('Font archive exceeds size limit')
        data = response.body()
        if len(data) > MAX_ARCHIVE_BYTES:
            raise FontIntegrityError('Font archive exceeds size limit')
    finally:
        response.dispose()
    return open_pinned_archive(data, entry, deadline)
