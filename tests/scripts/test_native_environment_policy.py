"""Native launches use synthetic environment data in this policy check."""
from pathlib import Path
import json
import socket
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web.agent_bridge import native_environment


def test_filters_sensitive_names_but_preserves_runtime_settings():
    source = {
        'PATH': 'synthetic-path',
        'SystemRoot': 'synthetic-root',
        'USERPROFILE': 'synthetic-profile',
        'OPENCODE_CONFIG_CONTENT': 'synthetic-config',
        'HERMES_HOME': 'synthetic-home',
        'COORDINATION_OPENROUTER_API_KEY': 'synthetic',
        'COORDINATION_API_KEYS': 'synthetic',
        'openai_api_key': 'synthetic',
        'AWS_ACCESS_KEY_ID': 'synthetic',
        'AWS_SECRET_ACCESS_KEY': 'synthetic',
        'GITHUB_TOKEN': 'synthetic',
        'CLIENT_SECRET': 'synthetic',
        'DATABASE_PASSWORD': 'synthetic',
        'APP_CREDENTIALS': 'synthetic',
        'AUTHORIZATION': 'synthetic',
    }
    result = native_environment(source)
    assert result == {name: source[name] for name in (
        'PATH', 'SystemRoot', 'USERPROFILE', 'OPENCODE_CONFIG_CONTENT', 'HERMES_HOME')}
    assert len(source) == 15


def test_bridge_passes_filtered_environment_to_native_process(tmp_path, monkeypatch):
    from web import agent_bridge

    script = tmp_path / 'synthetic_agent.py'
    script.write_text('''import json, os
print(json.dumps({'key_removed': 'SYNTHETIC_API_KEY' not in os.environ,
                  'path_preserved': os.environ.get('PATH') == 'synthetic-path'}), flush=True)
''', encoding='utf-8')
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    listener.settimeout(8)
    received, errors = [], []

    def receive():
        try:
            connection, _ = listener.accept()
            with connection, connection.makefile('rb') as stream:
                assert stream.readline() == b'synthetic-token\n'
                received.append(json.loads(stream.readline()))
        except Exception as exc:
            errors.append(type(exc).__name__)

    real_popen = subprocess.Popen
    monkeypatch.setattr(agent_bridge.subprocess, 'Popen',
                        lambda command, **kwargs: real_popen([sys.executable, '-u', str(script)], **kwargs))
    monkeypatch.setattr(agent_bridge.sys, 'argv',
                        ['bridge', str(listener.getsockname()[1]), 'synthetic-token', 'opencode-cli.exe'])
    monkeypatch.setenv('SYNTHETIC_API_KEY', 'synthetic-key')
    monkeypatch.setenv('PATH', 'synthetic-path')
    thread = threading.Thread(target=receive)
    thread.start()
    try:
        assert agent_bridge.main() == 0
    finally:
        listener.close()
        thread.join(timeout=10)
    assert not thread.is_alive() and not errors
    assert received == [{'key_removed': True, 'path_preserved': True}]
