"""Check passwords hashed by the Rails app (Authlogic 4.5 with its scrypt provider).

A stored hash is `N$r$p$salt$digest`, all hex, and the hashed text is the password
followed by the separate password_salt column.
"""

import hashlib
import hmac
import re

HASH = re.compile(r"^([0-9a-f]+)\$([0-9a-f]+)\$([0-9a-f]+)\$([0-9a-f]{16,64})\$([0-9a-f]+)$")


def is_authlogic_hash(encoded):
    return bool(HASH.match(encoded or ""))


def verify(password, encoded, password_salt):
    n, r, p, salt, digest = HASH.match(encoded).groups()
    n, r, p = int(n, 16), int(r, 16), int(p, 16)
    key_length = len(digest) // 2
    computed = hashlib.scrypt(
        (password + password_salt).encode(),
        # The scrypt gem drops leading zero bytes from the salt before hashing.
        salt=bytes.fromhex(re.sub(r"^(00)+", "", salt)),
        n=n,
        r=r,
        p=p,
        maxmem=128 * r * (n + p + 2) * 2,
        dklen=key_length,
    )
    return hmac.compare_digest(computed.hex(), digest)
