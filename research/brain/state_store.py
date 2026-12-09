"""Atomic, bounded observation checkpoints. Action state is never persisted."""
import json
import os
from pathlib import Path
import tempfile

FIELDS = frozenset(('history', 'spans', 'edges', 'counts', 'episode', 'saved_at'))


def load(path):
    try:
        state = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(state, dict) or state.get('version') != 1:
        raise ValueError('unsupported observation checkpoint')
    return {key: value for key, value in state.items() if key in FIELDS}


def save(path, observations):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    state = {key: value for key, value in observations.items() if key in FIELDS}
    state['version'] = 1
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(state, stream, allow_nan=False, separators=(',', ':'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        fd = os.open(destination.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
