"""Minimal writer for the sing-box binary rule-set (``.srs``) format.

Implements the subset needed by this repository: one default headless rule
that matches an exact list of domains.  The encoding mirrors

  * ``common/srs/binary.go`` of SagerNet/sing-box, and
  * ``common/domain/{matcher,set}.go`` of SagerNet/sing

for the ``domain`` rule item, so the produced files can be loaded by
``sing-box`` without the CLI (and without downloading a 30 MB binary).
"""

import zlib

MAGIC = b"SRS"

# Binary version emitted by ``sing-box rule-set compile`` for a source file
# that only uses exact ``domain`` items (version 5 downgrades to 2 because no
# v3/v4/v5-only rule item is present).
VERSION = 2

_RULE_TYPE_DEFAULT = 0
_RULE_ITEM_DOMAIN = 2
_RULE_ITEM_FINAL = 0xFF


def _ensure_bit(words: list[int], index: int) -> None:
    while index >> 6 >= len(words):
        words.append(0)


def _set_bit(words: list[int], index: int) -> None:
    _ensure_bit(words, index)
    words[index >> 6] |= 1 << (index & 63)


def _reverse_domain(domain: str) -> str:
    """Reverse a domain by Unicode code points (mirrors ``reverseDomain``)."""
    return "".join(reversed(domain))


def _build_succinct_set(keys: list[bytes]) -> tuple[list[int], list[int], bytes]:
    """Port of ``newSuccinctSet`` (SagerNet/sing common/domain/set.go).

    ``keys`` is a sorted list of unique ``bytes`` (already reversed domains).
    Returns ``(leaves, label_bitmap, labels)`` in the reader's exact layout.
    """
    leaves: list[int] = []
    label_bitmap: list[int] = []
    labels = bytearray()
    l_idx = 0
    # BFS over the trie: each element is a (start, end, column) key range.
    queue = [(0, len(keys), 0)]
    i = 0
    while i < len(queue):
        start, end, col = queue[i]
        if col == len(keys[start]):
            # The first key in the range is exhausted: this node is a leaf.
            start += 1
            _set_bit(leaves, i)
        j = start
        while j < end:
            first = j
            while j < end and keys[j][col] == keys[first][col]:
                j += 1
            queue.append((first, j, col + 1))
            labels.append(keys[first][col])
            # A 0 bit marks a child label.
            _ensure_bit(label_bitmap, l_idx)
            l_idx += 1
        # A 1 bit terminates this node's list of child labels.
        _set_bit(label_bitmap, l_idx)
        l_idx += 1
        i += 1
    return leaves, label_bitmap, bytes(labels)


def _uvarint(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _write_uint64_slice(words: list[int]) -> bytes:
    out = bytearray(_uvarint(len(words)))
    for word in words:
        out += word.to_bytes(8, "big")
    return bytes(out)


def _write_byte_slice(data: bytes) -> bytes:
    return _uvarint(len(data)) + bytes(data)


def _matcher_bytes(keys: list[bytes]) -> bytes:
    leaves, label_bitmap, labels = _build_succinct_set(keys)
    out = bytearray(b"\x00")  # format marker consumed by readSuccinctSet
    out += _write_uint64_slice(leaves)
    out += _write_uint64_slice(label_bitmap)
    out += _write_byte_slice(labels)
    return bytes(out)


def build_srs(domains: list[str], version: int = VERSION) -> bytes:
    """Return a binary sing-box rule-set that matches exactly ``domains``."""
    if not domains:
        raise ValueError("cannot build a rule-set with no domains")
    keys = sorted({_reverse_domain(domain).encode("utf-8") for domain in domains})
    matcher = _matcher_bytes(keys)
    body = bytearray()
    body += _uvarint(1)  # rule count
    body += bytes([_RULE_TYPE_DEFAULT])
    body += bytes([_RULE_ITEM_DOMAIN])
    body += matcher
    body += bytes([_RULE_ITEM_FINAL])
    body += b"\x00"  # invert = false
    return MAGIC + bytes([version]) + zlib.compress(bytes(body), 9)
