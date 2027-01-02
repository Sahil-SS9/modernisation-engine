"""Public validator regression; run in native sandbox, not the live host."""
import json
import subprocess


def test_public_validator_accepts_real_registration_handles():
    result = subprocess.run(['hermes', 'plugins', 'validate', '/source', '--json'], capture_output=True, text=True, timeout=30)
    report = json.loads(result.stdout)
    assert result.returncode == 0, result.stdout+result.stderr
    assert report['ok'] is True
    assert any(check['name']=='capability probe' and check['ok'] for check in report['checks'])

