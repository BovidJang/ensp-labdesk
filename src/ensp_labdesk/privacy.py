"""One redaction boundary for plans, journals, exported documents and MCP responses."""
import re

_PRIVATE = re.compile(r"-----BEGIN [^-\r\n]*PRIVATE KEY-----.*?(?:-----END [^-\r\n]*PRIVATE KEY-----|\Z)", re.S | re.I)
_FIELD = re.compile(r"(?i)(?:\b(?:pass(?:word|phrase|wd)|secret|token|community|authentication-key|key-string|keychain|pre-shared-key|psk|api[-_ ]?key|authorization|cipher|private[-_ ]?key|shared-key|access[-_ ]?key|auth(?:entication)?-password|radius-server shared-key)\b|密码|密钥|口令|令牌)")
_MARK = "[已脱敏]"


def redact(value):
    if isinstance(value, str):
        value = _PRIVATE.sub(_MARK, value)
        return "\n".join(_MARK if _FIELD.search(line) else line for line in value.split("\n"))
    if isinstance(value, dict):
        return {key: _MARK if _FIELD.search(str(key)) else redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value
