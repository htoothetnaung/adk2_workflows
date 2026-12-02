"""Independent deterministic checks; expected facts stay outside agent inputs."""
import json

KEYS = {'id', 'severity', 'affected_users', 'mitigation', 'root_cause', 'next_step'}


def grade(answer, expected):
    try:
        value = json.loads(answer)
    except (ValueError, TypeError):
        return {'status': 'fail', 'reason': 'Response is not valid JSON.'}
    if not isinstance(value, dict) or set(value) != KEYS:
        return {'status': 'fail', 'reason': 'Expected exactly the six specified keys.'}
    errors = [key for key in KEYS if value[key] != expected[key]]
    return {'status': 'pass' if not errors else 'fail', 'reason': 'All expected values match.' if not errors else 'Incorrect or unsupported: ' + ', '.join(sorted(errors))}
