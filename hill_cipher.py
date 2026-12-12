"""Hill cipher + password (Vigenere) cipher for files.

The encrypted file looks like the original: same file type, same layout,
same fonts, tables, pictures, spaces, punctuation and numbers. Only the
*letters* of the text are scrambled, so a Word document stays a Word document
that opens normally - it just reads like gibberish until it is decrypted.

Supported "look-alike" formats
  * Word, PowerPoint, Excel (.docx, .pptx, .xlsx and their macro/template
    variants): the text inside the document is encrypted, nothing else.
  * Plain text (.txt, .md, .csv, .tsv, .log).

Any other file (PDF, images, old .doc/.ppt, ...) cannot be scrambled safely
in place, so it falls back to whole-file encryption: the result is a text file
"<name.ext> - encrypted.txt" that decrypts back to the exact original bytes.

Algorithm (letters, modulo 26 - the original app's algorithm, made reversible)
  1. Hill cipher: the letters of a text are taken in pairs (x, y) and replaced
     by K . (x, y) mod 26, with K = [[5, 3], [3, 2]]. If a text has an odd
     number of letters, the last one is left for stage 2 only, so the length
     never changes.
  2. Password: every letter is shifted by the matching password character.
  Upper/lower case is kept per position. Decryption subtracts the shift and
  multiplies by K^-1 mod 26 = [[2, 23], [23, 5]].

The whole-file fallback uses the same two stages on bytes (modulo 256).

Note: this is a classical cipher, good for learning and casual privacy. It is
not a substitute for modern encryption such as AES for truly sensitive data.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import io
import json
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Same key matrix as the original app. det = 5*2 - 3*3 = 1, so the matrix is
# invertible both modulo 26 (letters) and modulo 256 (bytes).
KEY_MATRIX = np.array([[5, 3], [3, 2]], dtype=np.int64)

OFFICE_EXTS = {".docx", ".docm", ".dotx", ".dotm",
               ".pptx", ".pptm", ".potx", ".potm", ".ppsx", ".ppsm",
               ".xlsx", ".xlsm", ".xltx", ".xltm"}
TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".log"}

OFFICE_MARK = b"HILL-CIPHER-OFFICE v2"
BYTES_MAGIC = "HILL-CIPHER-FILE v1"

_ENCRYPTED_SUFFIX = re.compile(r" - encrypted(?: \(\d+\))?$")


class CipherError(Exception):
    """Raised for a wrong password, a damaged file or a non-encrypted input."""


def _inverse_matrix_mod(matrix: np.ndarray, modulus: int) -> np.ndarray:
    a, b = int(matrix[0, 0]), int(matrix[0, 1])
    c, d = int(matrix[1, 0]), int(matrix[1, 1])
    det_inv = pow((a * d - b * c) % modulus, -1, modulus)
    return (det_inv * np.array([[d, -b], [-c, a]], dtype=np.int64)) % modulus


INVERSE_KEY_26 = _inverse_matrix_mod(KEY_MATRIX, 26)
INVERSE_KEY_256 = _inverse_matrix_mod(KEY_MATRIX, 256)
INVERSE_KEY_MATRIX = INVERSE_KEY_256  # kept for backwards compatibility


def _hill(values: np.ndarray, matrix: np.ndarray, modulus: int) -> np.ndarray:
    return ((values.reshape(-1, 2) @ matrix.T) % modulus).reshape(-1)


def _check_password(password: str) -> None:
    if not password:
        raise CipherError("Password must not be empty.")


# =================================================================== letters

class LetterCipher:
    """Length-preserving cipher for the ASCII letters of a text.

    `offset` carries the password position across the many small text pieces
    of one document, so the same word is encrypted differently each time.
    """

    def __init__(self, password: str, decrypt: bool = False):
        _check_password(password)
        # Like the original app: letter a..z shifts by 1..26 (+1). Other
        # password characters (digits, symbols, ...) are mapped into 1..26 too.
        self.shifts = np.array([(ord(ch.lower()) - ord("a")) % 26 + 1 for ch in password],
                               dtype=np.int64)
        self.decrypt = decrypt
        self.offset = 0

    def __call__(self, text: str) -> str:
        if not text:
            return text
        codes = np.frombuffer(text.encode("utf-32-le", "surrogatepass"),
                              dtype=np.uint32).astype(np.int64)
        upper = (codes >= 65) & (codes <= 90)
        lower = (codes >= 97) & (codes <= 122)
        idx = np.nonzero(upper | lower)[0]
        n = idx.size
        if n == 0:
            return text
        base = np.where(upper[idx], 65, 97)
        vals = codes[idx] - base
        shift = self.shifts[(self.offset + np.arange(n)) % self.shifts.size]
        self.offset += n
        paired = n - n % 2

        if not self.decrypt:
            vals[:paired] = _hill(vals[:paired], KEY_MATRIX, 26)
            vals = (vals + shift) % 26
        else:
            vals = (vals - shift) % 26
            vals[:paired] = _hill(vals[:paired], INVERSE_KEY_26, 26)

        codes[idx] = vals + base
        return codes.astype(np.uint32).tobytes().decode("utf-32-le", "surrogatepass")


def encrypt_text(text: str, password: str) -> str:
    return LetterCipher(password)(text)


def decrypt_text(text: str, password: str) -> str:
    return LetterCipher(password, decrypt=True)(text)


# ============================================================ Office (OOXML)

# Text runs: <w:t> (Word), <a:t> (PowerPoint, shapes), <t> (Excel), <m:t> ...
# Only elements whose local name is exactly "t", so <w:tab>, <w:tbl> and
# <w:instrText> (field codes) are never touched.
_TEXT_NODE = re.compile(r"(<((?:[\w.-]+:)?t)(?:\s[^>]*?)?(?<!/)>)([^<]*)(</\2>)")

_TEXT_PARTS = ("word/", "ppt/slides/", "ppt/notesSlides/", "ppt/diagrams/",
               "xl/sharedStrings", "xl/worksheets/", "xl/comments")


def _is_text_part(name: str) -> bool:
    return name.endswith(".xml") and name.startswith(_TEXT_PARTS)


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _office_check(password: str) -> bytes:
    tag = hmac.new(password.encode("utf-8"), OFFICE_MARK, hashlib.sha256).hexdigest()[:16]
    return OFFICE_MARK + b";check=" + tag.encode("ascii")


def _office_comment(path: Path) -> bytes:
    try:
        with zipfile.ZipFile(path) as z:
            return z.comment
    except (OSError, zipfile.BadZipFile):
        return b""


def _transform_office(src: Path, dst: Path, cipher: LetterCipher, comment: bytes) -> None:
    def fix(match: re.Match) -> str:
        plain = html.unescape(match.group(3))
        return match.group(1) + _xml_escape(cipher(plain)) + match.group(4)

    try:
        zin = zipfile.ZipFile(src)
    except zipfile.BadZipFile as exc:
        raise CipherError("This Office file is damaged or is not a real "
                          f"{src.suffix} file.") from exc
    buf = io.BytesIO()
    with zin, zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():  # same order, same compression settings
            data = zin.read(info.filename)
            if _is_text_part(info.filename):
                xml = data.decode("utf-8")
                data = _TEXT_NODE.sub(fix, xml).encode("utf-8")
            zout.writestr(info, data)
        zout.comment = comment
    dst.write_bytes(buf.getvalue())


# =============================================================== plain text

def _read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        enc = "utf-16"
    else:
        enc = "utf-8"
    try:
        return raw.decode(enc), enc
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"  # lossless for any bytes


# ========================================================== whole-file bytes

def _password_bytes(password: str, length: int) -> np.ndarray:
    pw = np.frombuffer(password.encode("utf-8"), dtype=np.uint8).astype(np.int64)
    reps = -(-length // pw.size)
    return (np.tile(pw, reps)[:length] + 1) % 256


def encrypt_bytes(plain: bytes, password: str) -> bytes:
    _check_password(password)
    data = np.frombuffer(plain, dtype=np.uint8).astype(np.int64)
    if data.size % 2:
        data = np.append(data, 0)  # pad; the real size is kept in the header
    out = (_hill(data, KEY_MATRIX, 256) + _password_bytes(password, data.size)) % 256
    return out.astype(np.uint8).tobytes()


def decrypt_bytes(cipher: bytes, password: str, original_size: int) -> bytes:
    _check_password(password)
    data = np.frombuffer(cipher, dtype=np.uint8).astype(np.int64)
    if data.size % 2:
        raise CipherError("Encrypted data is damaged (odd length).")
    data = (data - _password_bytes(password, data.size)) % 256
    return _hill(data, INVERSE_KEY_256, 256).astype(np.uint8).tobytes()[:original_size]


@dataclass
class Header:
    name: str
    size: int
    sha256: str  # HMAC-SHA256 of the content, keyed with the password


def _checksum(plain: bytes, password: str) -> str:
    return hmac.new(password.encode("utf-8"), plain, hashlib.sha256).hexdigest()


def read_encrypted_file(src: str | os.PathLike) -> tuple[Header, bytes]:
    with open(src, "r", encoding="utf-8") as f:
        lines = f.read().split("\n", 2)
    if len(lines) < 3 or lines[0].strip() != BYTES_MAGIC:
        raise CipherError("This file was not encrypted by this app.")
    try:
        meta = json.loads(lines[1])
        header = Header(name=str(meta["name"]), size=int(meta["size"]),
                        sha256=str(meta["sha256"]))
        cipher = base64.b64decode("".join(lines[2].split()), validate=True)
    except (ValueError, KeyError, TypeError) as exc:
        raise CipherError("The encrypted file is damaged.") from exc
    return header, cipher


# ================================================================ public API

def file_kind(path: str | os.PathLike) -> str:
    """'office', 'text' or 'binary' - how this file will be encrypted."""
    suffix = Path(path).suffix.lower()
    if suffix in OFFICE_EXTS:
        return "office"
    if suffix in TEXT_EXTS and not _starts_with_bytes_magic(Path(path)):
        return "text"
    return "binary"


def _starts_with_bytes_magic(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(BYTES_MAGIC)) == BYTES_MAGIC.encode("ascii")
    except OSError:
        return False


def is_encrypted_file(path: str | os.PathLike) -> bool:
    """Best guess whether `path` was made by this app (used to pick the mode).

    Office and whole-file outputs carry a marker. Plain text has no room for
    one, so for text the " - encrypted" file name is used as the hint.
    """
    p = Path(path)
    if _starts_with_bytes_magic(p):
        return True
    kind = file_kind(p)
    if kind == "office":
        return _office_comment(p).startswith(OFFICE_MARK)
    if kind == "text":
        return bool(_ENCRYPTED_SUFFIX.search(p.stem))
    return False


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    n = 1
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def encrypt_file(src: str | os.PathLike, password: str) -> Path:
    """Encrypt a file and return the path of the new encrypted file."""
    src = Path(src)
    _check_password(password)
    kind = file_kind(src)

    if kind == "office":
        if _office_comment(src).startswith(OFFICE_MARK):
            raise CipherError("This document is already encrypted. Choose Decrypt.")
        out = _unique_path(src.with_name(f"{src.stem} - encrypted{src.suffix}"))
        _transform_office(src, out, LetterCipher(password), _office_check(password))
        return out

    if kind == "text":
        text, enc = _read_text(src)
        out = _unique_path(src.with_name(f"{src.stem} - encrypted{src.suffix}"))
        out.write_bytes(encrypt_text(text, password).encode(enc))
        return out

    plain = src.read_bytes()
    header = Header(name=src.name, size=len(plain), sha256=_checksum(plain, password))
    body = base64.encodebytes(encrypt_bytes(plain, password)).decode("ascii")
    out = _unique_path(src.with_name(f"{src.name} - encrypted.txt"))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(BYTES_MAGIC + "\n")
        f.write(json.dumps(header.__dict__, ensure_ascii=False) + "\n")
        f.write(body)
    return out


def _decrypted_name(src: Path) -> Path:
    stem = _ENCRYPTED_SUFFIX.sub("", src.stem)
    return _unique_path(src.with_name(f"{stem} - decrypted{src.suffix}"))


def decrypt_file(src: str | os.PathLike, password: str) -> Path:
    """Decrypt a file made by encrypt_file and return the restored file's path."""
    src = Path(src)
    _check_password(password)

    if _starts_with_bytes_magic(src):
        header, cipher = read_encrypted_file(src)
        plain = decrypt_bytes(cipher, password, header.size)
        if not hmac.compare_digest(_checksum(plain, password), header.sha256):
            raise CipherError("Wrong password, or the encrypted file was modified.")
        original = Path(Path(header.name).name)  # never trust a path from the file
        out = _unique_path(src.with_name(f"{original.stem} - decrypted{original.suffix}"))
        out.write_bytes(plain)
        return out

    kind = file_kind(src)
    if kind == "office":
        comment = _office_comment(src)
        if not comment.startswith(OFFICE_MARK):
            raise CipherError("This document was not encrypted by this app "
                              "(or it was edited and re-saved after encryption).")
        if not hmac.compare_digest(comment, _office_check(password)):
            raise CipherError("Wrong password.")
        out = _decrypted_name(src)
        _transform_office(src, out, LetterCipher(password, decrypt=True), b"")
        return out

    if kind == "text":
        text, enc = _read_text(src)
        out = _decrypted_name(src)
        out.write_bytes(decrypt_text(text, password).encode(enc))
        return out

    raise CipherError("This file was not encrypted by this app.")
