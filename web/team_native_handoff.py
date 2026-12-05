"""Conservative Windows handle-relative handoff into fresh worktrees.

This does not isolate an agent or account for effects outside the worktree.
Tracked edits and deletions require a freshly provisioned target. Ignored files,
links, mode changes and missing target directories are refused. A failed target
must be retained and never launched. External side effects are not transferred.
"""
import ctypes
from contextlib import contextmanager, ExitStack
from ctypes import wintypes
from pathlib import Path
import os
import re
import subprocess
import struct

from coordination_runtime.state_controller import StateError
from coordination_runtime.workspace import git
from .team_workspace import changes, provision, run_id

MAX_BYTES = 16 * 1024 * 1024
MAX_FILES = 2048
_REPARSE = 0x400
_DIRECTORY = 0x10
_READ_ATTR = 0x80
_SYNCHRONIZE = 0x100000
_OPEN_REPARSE = 0x00200000
_SYNC_NONALERT = 0x20
_DIRECTORY_FILE = 0x1
_NON_DIRECTORY = 0x40
_FILE_OPEN = 1
_FILE_CREATE = 2


class HandoffIncomplete(StateError):
    """The fresh target is retained for inspection after an incomplete transfer."""
    def __init__(self, target):
        super().__init__('Handoff incomplete; fresh target retained for inspection.')
        self.target = target


class _Unicode(ctypes.Structure):
    _fields_ = [('Length', wintypes.USHORT), ('MaximumLength', wintypes.USHORT), ('Buffer', wintypes.LPWSTR)]


class _ObjectAttributes(ctypes.Structure):
    _fields_ = [('Length', wintypes.ULONG), ('RootDirectory', wintypes.HANDLE), ('ObjectName', ctypes.POINTER(_Unicode)),
                ('Attributes', wintypes.ULONG), ('SecurityDescriptor', ctypes.c_void_p), ('SecurityQualityOfService', ctypes.c_void_p)]


class _IoStatus(ctypes.Structure):
    _fields_ = [('Status', ctypes.c_void_p), ('Information', ctypes.c_size_t)]


class _FileInformation(ctypes.Structure):
    _fields_ = [('attributes', wintypes.DWORD), ('created', wintypes.FILETIME), ('accessed', wintypes.FILETIME),
                ('written', wintypes.FILETIME), ('volume', wintypes.DWORD), ('size_high', wintypes.DWORD),
                ('size_low', wintypes.DWORD), ('links', wintypes.DWORD), ('index_high', wintypes.DWORD), ('index_low', wintypes.DWORD)]


def _apis():
    if os.name != 'nt': raise StateError('Native handoff unavailable on this platform.')
    try:
        k = ctypes.WinDLL('kernel32', use_last_error=True); n = ctypes.WinDLL('ntdll', use_last_error=True)
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = wintypes.HANDLE
        k.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FileInformation)]
        k.GetFileInformationByHandle.restype = wintypes.BOOL
        k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.GetFileInformationByHandleEx.restype = wintypes.BOOL
        k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.ReadFile.restype = wintypes.BOOL
        k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.WriteFile.restype = wintypes.BOOL
        k.FlushFileBuffers.argtypes = [wintypes.HANDLE]; k.FlushFileBuffers.restype = wintypes.BOOL
        k.SetEndOfFile.argtypes = [wintypes.HANDLE]; k.SetEndOfFile.restype = wintypes.BOOL
        k.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong, ctypes.c_void_p, wintypes.DWORD]; k.SetFilePointerEx.restype = wintypes.BOOL
        k.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]; k.SetFileInformationByHandle.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]; k.CloseHandle.restype = wintypes.BOOL
        n.NtCreateFile.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.ULONG, ctypes.POINTER(_ObjectAttributes), ctypes.POINTER(_IoStatus),
                                   ctypes.c_void_p, wintypes.ULONG, wintypes.ULONG, wintypes.ULONG, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG]
        n.NtCreateFile.restype = ctypes.c_long
        return k, n
    except (OSError, AttributeError): raise StateError('Native handoff unavailable.') from None


def _info(k, handle, directory):
    info = _FileInformation()
    if not k.GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise StateError('Handoff file identity unavailable.')
    if bool(info.attributes & _DIRECTORY) != directory or info.attributes & _REPARSE or (not directory and info.links != 1):
        raise StateError('Handoff links or special paths are not supported.')
    return info


def _child(k, n, parent, component, directory, create=False, edit=False):
    if (not component or component in ('.', '..') or component[-1] in (' ', '.')
            or len(component.encode('utf-16-le')) > 510 or any(c in component for c in ('/', '\\', ':', '\x00')) or any(ord(c) < 32 for c in component)):
        raise StateError('Invalid handoff path.')
    buf = ctypes.create_unicode_buffer(component)
    name = _Unicode(len(component.encode('utf-16-le')), len(component.encode('utf-16-le')) + 2, ctypes.cast(buf, wintypes.LPWSTR))
    attrs = _ObjectAttributes(ctypes.sizeof(_ObjectAttributes), parent, ctypes.pointer(name), 0x40, None, None)
    handle = wintypes.HANDLE(); status = _IoStatus()
    access = _READ_ATTR | _SYNCHRONIZE | 1 | (2 if create or edit else 0) | (0x10000 if edit else 0)
    # Hold each directory without FILE_SHARE_DELETE; file reads additionally
    # disallow write sharing, and target creation is exclusive.
    share = 3 if directory else 1
    options = _OPEN_REPARSE | _SYNC_NONALERT | (_DIRECTORY_FILE if directory else _NON_DIRECTORY)
    result = n.NtCreateFile(ctypes.byref(handle), access, ctypes.byref(attrs), ctypes.byref(status), None, 0, share,
                            _FILE_CREATE if create else _FILE_OPEN, options, None, 0)
    if result < 0: raise StateError('Handoff handle access refused.')
    try: _info(k, handle, directory)
    except Exception:
        k.CloseHandle(handle); raise
    return handle


def _no_extra_streams(k, handle):
    buf = ctypes.create_string_buffer(65536)
    if not k.GetFileInformationByHandleEx(handle, 7, buf, len(buf)):
        if ctypes.get_last_error() == 38: return
        raise StateError('Cannot verify handoff streams.')
    raw = buf.raw; offset = 0; names = []
    while True:
        if offset + 24 > len(raw): raise StateError('Invalid stream information.')
        next_offset, size = struct.unpack_from('<II', raw, offset)
        if size % 2 or size > len(raw) - offset - 24: raise StateError('Invalid stream information.')
        try: names.append(raw[offset+24:offset+24+size].decode('utf-16-le'))
        except UnicodeError: raise StateError('Invalid stream information.') from None
        if not next_offset: break
        if next_offset < 24 or next_offset % 8 or offset + next_offset >= len(raw): raise StateError('Invalid stream information.')
        offset += next_offset
    if any(name != '::$DATA' for name in names): raise StateError('Handoff named streams are not supported.')


def _entries(k, handle):
    result = []; restart = True
    while True:
        buf = ctypes.create_string_buffer(65536)
        if not k.GetFileInformationByHandleEx(handle, 15 if restart else 14, buf, len(buf)):
            if ctypes.get_last_error() == 18: return result
            raise StateError('Cannot enumerate handoff directory.')
        restart = False; raw = buf.raw; offset = 0
        while True:
            if offset + 68 > len(raw): raise StateError('Invalid directory information.')
            next_offset = struct.unpack_from('<I', raw, offset)[0]
            attributes, size = struct.unpack_from('<II', raw, offset+56)
            if size % 2 or size > len(raw)-offset-68: raise StateError('Invalid directory information.')
            try: name = raw[offset+68:offset+68+size].decode('utf-16-le')
            except UnicodeError: raise StateError('Invalid directory information.') from None
            if name not in ('.', '..'): result.append((name, attributes))
            if len(result) > 100000: raise StateError('Handoff tree exceeds limit.')
            if not next_offset: break
            if next_offset < 68 or next_offset % 8 or offset + next_offset >= len(raw): raise StateError('Invalid directory information.')
            offset += next_offset


def _scan(tree):
    found = {}; count = [0]
    def walk(handle, prefix):
        _no_extra_streams(tree.k, handle)
        entries = _entries(tree.k, handle)
        if not entries and prefix: raise StateError('Empty directories require manual handoff.')
        for name, attrs in entries:
            if not prefix and name == '.git': continue
            if name.lower() == '.git' or attrs & _REPARSE: raise StateError('Unsafe handoff tree.')
            count[0] += 1
            if count[0] > 100000: raise StateError('Handoff tree exceeds limit.')
            directory = bool(attrs & _DIRECTORY); child = _child(tree.k, tree.n, handle, name, directory)
            try:
                path = prefix + name
                if directory: walk(child, path + '/')
                else:
                    _no_extra_streams(tree.k, child)
                    info = _info(tree.k, child, False)
                    found[path] = (info.volume, info.index_high, info.index_low)
            finally: tree.k.CloseHandle(child)
    walk(tree.handles[-1], '')
    return found


def _check_index(root):
    flags = git(root, 'ls-files', '-v', '-z').split(b'\0')
    if any(item and not item.startswith(b'H ') for item in flags):
        raise StateError('Special index entries require manual handoff.')


class _Tree:
    def __init__(self, path):
        self.k, self.n = _apis(); self.handles = []
        path = Path(path)
        if not path.is_absolute() or not re.fullmatch(r'[A-Za-z]:', path.drive): raise StateError('Unsupported handoff root.')
        h = self.k.CreateFileW(path.drive + '\\', _READ_ATTR | _SYNCHRONIZE, 3, None, 3, 0x02000000 | _OPEN_REPARSE, None)
        if h == wintypes.HANDLE(-1).value: raise StateError('Handoff root unavailable.')
        self.handles.append(h)
        try:
            _info(self.k, h, True)
            for part in path.parts[1:]:
                h = _child(self.k, self.n, h, part, True)
                self.handles.append(h)
        except Exception:
            self.close(); raise

    @contextmanager
    def open(self, name, create=False, edit=False):
        parts = name.split('/')
        if not parts or any(part.lower() == '.git' for part in parts): raise StateError('Invalid handoff path.')
        current = self.handles[-1]; temporary = []
        try:
            for part in parts[:-1]:
                try:
                    child = _child(self.k, self.n, current, part, True)
                except StateError:
                    if not create: raise
                    child = _child(self.k, self.n, current, part, True, create=True)
                current = child; temporary.append(current)
            handle = _child(self.k, self.n, current, parts[-1], False, create=create, edit=edit)
            try: yield handle
            finally: self.k.CloseHandle(handle)
        finally:
            for h in reversed(temporary): self.k.CloseHandle(h)

    def close(self):
        for h in reversed(self.handles): self.k.CloseHandle(h)
        self.handles = []


def _names(raw):
    return [os.fsdecode(x) for x in raw.split(b'\0') if x]


class DurableStoppedReceipt:
    """Recheck narrow, source-bound stop evidence after a console restart."""
    def __init__(self, resume, manager, index, global_store, owned):
        self.resume = resume; self.manager = manager; self.index = index
        self.global_store = global_store; self.owned = owned

    def verify(self, source):
        resume = self.resume
        with resume.lock:
            if resume.closed or resume.lease is None or not self.owned():
                raise StateError('Prior agent stop is unconfirmed.')
            record = resume.store.load(resume.user, resume.project, resume.team)
            if not record or record['revision'] != resume.source_revision or record.get('lease_version') != 1:
                raise StateError('Prior agent stop is unconfirmed.')
            fence = record.get('native_fence')
            if not fence or fence.get('version') != 1:
                raise StateError('Prior agent stop is unconfirmed.')
            resume.store.require_native_fence_receipt(fence['marker'])
            self.global_store.require_native_fence_receipt(fence['marker'])
            self.global_store.assert_no_uncertain_native()
            resume.store.assert_no_uncertain_native()
            if not 0 <= self.index < len(record['workers']): raise StateError('Prior agent stop is unconfirmed.')
            worker = record['workers'][self.index]
            operations = [op for op in record.get('operations', []) if op['worker'] == self.index]
            kinds = [op['kind'] for op in operations]
            if (worker['kind'] not in ('opencode', 'hermes') or worker['attempt'] != 0
                    or worker.get('workspace_scope') == 'deviation_detected' or not worker['workspace_id']
                    or self.manager.path(worker['workspace_id']) != source or not record['base_sha']
                    or any(op['status'] != 'receipt' for op in operations)
                    or any(kind in kinds for kind in ('prompt', 'cancel', 'permission'))
                    or kinds.count('provision') != 1 or kinds.count('spawn') != 1 or kinds.count('cleanup') != 1
                    or kinds.index('provision') >= kinds.index('spawn') or kinds[-1] != 'cleanup'):
                raise StateError('Prior agent stop is unconfirmed.')
            _identity(self.manager, source, record['base_sha'])


def _stopped(agent, source):
    if type(agent) is DurableStoppedReceipt:
        agent.verify(source)
        return
    with agent.lock:
        if (not agent.closed or agent.job is not None or not agent.cleanup_done.is_set() or agent.cleanup_failed
                or agent.workspace_deviation or Path(agent.cwd) != source):
            raise StateError('Prior agent stop or workspace is unconfirmed.')


def _identity(manager, path, base):
    if not re.fullmatch(r'team-[0-9a-f]{24}-[0-5]', path.name) or path != manager.path(path.name):
        raise StateError('Handoff worktree outside project.')
    return changes(manager, path, base)


def _reject_external_filters(root, base):
    """Refuse active filter attributes before Git checks or provisions files."""
    names = git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z')
    if not names: return
    for source in ([], ['--cached'], ['--source=' + base]):
        try:
            result = subprocess.run(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false',
                                     'check-attr', '-z', '--stdin', *source, 'filter'],
                                    cwd=root, input=names, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.SubprocessError):
            raise StateError('Cannot verify Git filter configuration.') from None
        if result.returncode or len(result.stdout) > 4 * 1024 * 1024:
            raise StateError('Cannot verify Git filter configuration.')
        fields = result.stdout.split(b'\0')
        if fields[-1:] == [b'']: fields.pop()
        if len(fields) % 3 or len(fields) // 3 != len(_names(names)):
            raise StateError('Cannot verify Git filter configuration.')
        if any(fields[i + 1] != b'filter' or fields[i + 2] not in (b'unspecified', b'unset')
               for i in range(0, len(fields), 3)):
            raise StateError('External Git filters require manual handoff.')


def _checkout_matches(root, name, baseline, actual):
    """Accept exact bytes, or an explicitly specified, deterministic CRLF checkout."""
    raw = git(root, 'check-attr', '-z', 'text', 'eol', 'filter', 'working-tree-encoding', 'ident', '--', name)
    fields = raw.split(b'\0')
    if fields[-1:] == [b'']: fields.pop()
    if len(fields) != 15: raise StateError('Cannot verify Git attributes.')
    attributes = {}
    for i in range(0, len(fields), 3):
        if os.fsdecode(fields[i]) != name or fields[i + 1] in attributes:
            raise StateError('Cannot verify Git attributes.')
        attributes[fields[i + 1]] = fields[i + 2]
    if set(attributes) != {b'text', b'eol', b'filter', b'working-tree-encoding', b'ident'}:
        raise StateError('Cannot verify Git attributes.')
    for attr in (b'filter', b'working-tree-encoding', b'ident'):
        if attributes[attr] not in (b'unspecified', b'unset'):
            raise StateError('Special Git attributes require manual handoff.')
    if actual == baseline: return True
    if b'\r' in baseline or b'\0' in baseline: return False
    explicit_crlf = attributes[b'text'] == b'set' and attributes[b'eol'] == b'crlf'
    auto_crlf = (attributes[b'text'] in (b'unspecified', b'auto', b'set')
                 and attributes[b'eol'] == b'unspecified' and _autocrlf_enabled(root))
    if auto_crlf:
        try: decoded = baseline.decode('utf-8')
        except UnicodeDecodeError: return False
        if any((ord(char) < 32 and char not in '\n\t') or 127 <= ord(char) <= 159 for char in decoded):
            return False
    if explicit_crlf or auto_crlf:
        return actual == baseline.replace(b'\n', b'\r\n')
    return False


def _autocrlf_enabled(root):
    try:
        result = subprocess.run(['git', 'config', '--includes', '--get', 'core.autocrlf'],
                                cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        raise StateError('Cannot verify Git autocrlf configuration.') from None
    if result.returncode == 1 and not result.stdout: return False
    if result.returncode or len(result.stdout) > 100:
        raise StateError('Cannot verify Git autocrlf configuration.')
    value = result.stdout.strip().lower()
    if value in (b'true', b'yes', b'on', b'1'): return True
    if value in (b'false', b'no', b'off', b'0', b'input'): return False
    raise StateError('Cannot verify Git autocrlf configuration.')


def _tracked_changes(root, base):
    if _names(git(root, 'diff', '--cached', '--no-renames', '--name-only', '-z', base, '--')):
        raise StateError('Staged changes require manual handoff.')
    raw = [part for part in git(root, 'diff', '--no-ext-diff', '--raw', '--no-renames', '-z', base, '--').split(b'\0') if part]
    if len(raw) % 2: raise StateError('Unsupported Git change.')
    result = {}
    for index in range(0, len(raw), 2):
        fields = raw[index].split()
        if len(fields) != 5 or fields[4] not in (b'M', b'D'):
            raise StateError('Unsupported Git change.')
        if fields[0][1:] not in (b'100644', b'100755') or (fields[4] == b'M' and fields[0][1:] != fields[1]):
            raise StateError('File mode changes require manual handoff.')
        result[os.fsdecode(raw[index + 1])] = fields[4] == b'D'
    return result


def _read_handle(k, handle, limit):
    info = _info(k, handle, False)
    size = info.size_high * (1 << 32) + info.size_low
    if size > limit: raise StateError('Handoff content exceeds limit.')
    buf = ctypes.create_string_buffer(max(size, 1)); got = wintypes.DWORD()
    if size and (not k.ReadFile(handle, buf, size, ctypes.byref(got), None) or got.value != size):
        raise StateError('Handoff file read failed.')
    return buf.raw[:size]


def capture(manager, source, base, agent):
    source = Path(source); _stopped(agent, source)
    _reject_external_filters(source, base)
    tree = _Tree(source)
    try:
        _check_index(source)
        names = _identity(manager, source, base)
        edits = _tracked_changes(source, base)
        untracked = _names(git(source, 'ls-files', '--others', '--exclude-standard', '-z'))
        ignored = _names(git(source, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z'))
        tracked = _names(git(source, 'ls-files', '-z'))
        if ignored or sorted(names) != sorted(set(untracked) | set(edits)) or len(names) > MAX_FILES:
            raise StateError('Native handoff unavailable: tracked edits or safe path confinement unverified.')
        scanned = _scan(tree)
        if sorted(scanned) != sorted((set(tracked) - {name for name, deleted in edits.items() if deleted}) | set(untracked)):
            raise StateError('Handoff tree contains unsupported entries.')
        files = {}; total = 0
        for name in names:
            if edits.get(name) is True:
                files[name] = None
                continue
            with tree.open(name) as h:
                _no_extra_streams(tree.k, h)
                info = _info(tree.k, h, False)
                if (info.volume, info.index_high, info.index_low) != scanned[name]: raise StateError('Handoff file identity changed.')
                if info.attributes & ~(0x20 | 0x80): raise StateError('Handoff file attributes require manual transfer.')
                files[name] = _read_handle(tree.k, h, MAX_BYTES - total); total += len(files[name])
        _stopped(agent, source)
        _check_index(source)
        if _identity(manager, source, base) != names or _tracked_changes(source, base) != edits or _scan(tree) != scanned: raise StateError('Handoff source changed.')
        return {'source': str(source), 'base': base, 'files': files}
    finally: tree.close()


def apply(manager, destination, handoff, agent):
    """Apply new untracked files only; never modify an existing target."""
    return _apply(manager, destination, handoff, agent, fresh=False)


def _apply(manager, destination, handoff, agent, fresh):
    if not isinstance(handoff, dict) or set(handoff) != {'source', 'base', 'files'} or not isinstance(handoff['files'], dict):
        raise StateError('Native handoff unavailable: safe path confinement unverified.')
    destination = Path(destination); source = Path(handoff['source']); base = handoff['base']
    if source == destination or capture(manager, source, base, agent) != handoff:
        raise StateError('Handoff source changed or target is not distinct.')
    tree = _Tree(destination)
    try:
        _reject_external_filters(destination, base)
        _check_index(destination)
        if _identity(manager, destination, base) or _names(git(destination, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z')):
            raise StateError('Handoff target is not pristine.')
        tracked = _names(git(destination, 'ls-files', '-z'))
        if sorted(_scan(tree)) != sorted(tracked): raise StateError('Handoff target contains unsupported entries.')
        if not fresh and any(name in tracked or content is None for name, content in handoff['files'].items()):
            raise StateError('Native handoff unavailable: tracked changes require a fresh target.')
        with ExitStack() as held:
            targets = {}
            written = {}
            for name, content in handoff['files'].items():
                if name not in tracked: continue
                handle = held.enter_context(tree.open(name, edit=True))
                _no_extra_streams(tree.k, handle)
                baseline = git(destination, 'cat-file', 'blob', base + ':' + name)
                if not _checkout_matches(destination, name, baseline, _read_handle(tree.k, handle, MAX_BYTES)):
                    raise StateError('Handoff target differs from its exact base bytes.')
                if not tree.k.SetFilePointerEx(handle, 0, None, 0): raise StateError('Handoff target seek failed.')
                targets[name] = handle
            for name, content in handoff['files'].items():
                if content is None:
                    h = targets.get(name)
                    if h is None: raise StateError('Handoff deletion does not match tracked base.')
                    delete = wintypes.BOOL(True)
                    if not tree.k.SetFileInformationByHandle(h, 4, ctypes.byref(delete), ctypes.sizeof(delete)):
                        raise StateError('Handoff deletion failed.')
                    continue
                h = targets[name] if name in targets else held.enter_context(tree.open(name, create=True))
                written[name] = h
                buf = ctypes.create_string_buffer(content); count = wintypes.DWORD()
                if content and (not tree.k.WriteFile(h, buf, len(content), ctypes.byref(count), None) or count.value != len(content)):
                    raise StateError('Handoff write failed.')
                if name in targets and not tree.k.SetEndOfFile(h): raise StateError('Handoff truncation failed.')
                if not tree.k.FlushFileBuffers(h): raise StateError('Handoff flush failed.')
            for name, h in written.items():
                if not tree.k.SetFilePointerEx(h, 0, None, 0) or _read_handle(tree.k, h, MAX_BYTES) != handoff['files'][name]:
                    raise StateError('Handoff content verification failed; retain target.')
            _check_index(destination)
            if capture(manager, source, base, agent) != handoff: raise StateError('Handoff source changed; retain target.')
        if _identity(manager, destination, base) != sorted(handoff['files']):
            raise StateError('Handoff verification failed; retain target.')
        return sorted(handoff['files'])
    finally: tree.close()


def provision_and_apply(manager, source, base, agent, index, ref='HEAD'):
    """Preserve the source; provision a fresh target before tracked changes."""
    if type(index) is not int or not 0 <= index <= 5: raise StateError('Invalid worker index.')
    handoff = capture(manager, source, base, agent)
    identifier = run_id(index)
    target = manager.path(identifier)
    try:
        _reject_external_filters(source, base)
        provision(manager, base, identifier, ref)
        names = _apply(manager, target, handoff, agent, fresh=True)
        return target, names
    except Exception as exc:
        if target.exists(): raise HandoffIncomplete(target) from None
        raise StateError('Fresh handoff target could not be created.') from None
