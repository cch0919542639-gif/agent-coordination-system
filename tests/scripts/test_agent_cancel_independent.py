"""Independent cancellation bridge regression using a synthetic ACP child."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web import agent_bridge


def test_cancel_suppresses_permission_from_unexpected_session(tmp_path, monkeypatch):
    child = tmp_path / 'agent.py'
    child.write_text('''import json,sys
assert json.loads(sys.stdin.readline())['method']=='session/cancel'
print(json.dumps({'jsonrpc':'2.0','id':7,'method':'session/request_permission','params':{'sessionId':'unexpected','options':[{'optionId':'yes','kind':'allow_once'}]}}),flush=True)
reply=json.loads(sys.stdin.readline())
print(json.dumps({'jsonrpc':'2.0','method':'fixture/result','params':reply['result']}),flush=True)
''', encoding='utf-8')
    listener = socket.socket(); listener.bind(('127.0.0.1',0)); listener.listen(); listener.settimeout(8)
    result = []; errors = []
    def client():
        try:
            conn,_ = listener.accept()
            with conn:
                conn.settimeout(8)
                with conn.makefile('rb') as stream:
                    assert stream.readline() == b'token\n'
                    conn.sendall((json.dumps({'jsonrpc':'2.0','method':'session/cancel','params':{'sessionId':'owned'}})+'\n').encode())
                    result.append(json.loads(stream.readline()))
        except Exception as exc: errors.append(type(exc).__name__)
    real = subprocess.Popen
    monkeypatch.setattr(agent_bridge.subprocess, 'Popen', lambda command, **kwargs: real([sys.executable,'-u',str(child)], **kwargs))
    monkeypatch.setattr(agent_bridge.sys, 'argv', ['bridge',str(listener.getsockname()[1]),'token','opencode-cli.exe'])
    thread = threading.Thread(target=client); thread.start()
    try: assert agent_bridge.main() == 0
    finally: listener.close(); thread.join(timeout=10)
    assert not thread.is_alive() and not errors
    assert result[0]['params']['outcome'] == {'outcome':'cancelled'}
