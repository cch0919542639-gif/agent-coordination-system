"""Synthetic POSIX lease only for tests; not production Windows behavior."""
import os
import fcntl
import hashlib
import pytest

@pytest.fixture(autouse=True)
def synthetic_posix_recovery_lease(monkeypatch):
    from web.team_recovery_store import TeamRecoveryStore, RecoveryError
    class Lease:
        def __init__(self, fd): self.fd = fd
        def close(self):
            if self.fd is not None:
                fd, self.fd = self.fd, None
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
    def acquire(self, user, project, team):
        name = hashlib.sha256((user + '\0' + project + '\0' + team).encode()).hexdigest()
        fd = os.open(self.root / ('synthetic-' + name + '.lock'), os.O_CREAT | os.O_RDWR, 0o600)
        os.set_inheritable(fd, False)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise RecoveryError('lease unavailable') from None
        return Lease(fd)
    monkeypatch.setattr(TeamRecoveryStore, 'acquire_lease', acquire)

@pytest.fixture(autouse=True)
def synthetic_recovery_encryption(monkeypatch):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from web import team_recovery_store
    key = AESGCM.generate_key(bit_length=256)
    def crypt(data, entropy, decrypt=False):
        cipher = AESGCM(key)
        if decrypt: return cipher.decrypt(data[:12], data[12:], entropy)
        nonce = os.urandom(12)
        return nonce + cipher.encrypt(nonce, data, entropy)
    monkeypatch.setattr(team_recovery_store, '_crypt', crypt)
