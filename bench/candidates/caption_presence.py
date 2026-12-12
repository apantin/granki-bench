"""Присутствие нативной подписи с прежним отделением служебного фотокредита."""
from . import separate_native_captions as previous
from .caption_credits import separate

VERSION = 'clean-v66-caption-presence-candidate'
RECOVERY_FLAGS = previous.RECOVERY_FLAGS
COUNTERS = previous.COUNTERS
parent = previous.parent


def retained_description(value):
    """Только уже действующее правило; пустые форматные поля не содержательны."""
    value = ' '.join(value.split())
    parts = separate(value)
    return parts[0] if parts is not None else value


def recover(content, url, before, metadata):
    clean, fresh = previous.recover(content, url, before, metadata,
                                    normalize_label=retained_description)
    return clean, fresh | dict(clean_version=VERSION)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
