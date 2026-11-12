"""Validate and store the browser's normalized PNG artwork."""

import hashlib
import struct
import zlib

from .schema import ValidationError
from .storage import replace_file


MAX_BYTES = 12 * 1024 * 1024
MAX_DIMENSION = 2048
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png(raw):
    if not raw.startswith(PNG_SIGNATURE) or len(raw) > MAX_BYTES:
        raise ValidationError("Expected a PNG image up to 12 MB")
    offset = len(PNG_SIGNATURE)
    width = height = channels = 0
    compressed = bytearray()
    ended = False
    while offset + 12 <= len(raw):
        length, kind = struct.unpack_from(">I4s", raw, offset)
        end = offset + 8 + length
        if end + 4 > len(raw):
            break
        data = raw[offset + 8:end]
        checksum, = struct.unpack_from(">I", raw, end)
        if zlib.crc32(data, zlib.crc32(kind)) != checksum:
            raise ValidationError("PNG checksum does not match")
        if offset == len(PNG_SIGNATURE):
            if kind != b"IHDR" or length != 13:
                raise ValidationError("PNG is missing its image header")
            width, height, depth, color, compression, filters, interlace = struct.unpack(">IIBBBBB", data)
            if (
                not 1 <= width <= MAX_DIMENSION or not 1 <= height <= MAX_DIMENSION
                or depth != 8 or color not in (2, 6) or any((compression, filters, interlace))
            ):
                raise ValidationError("Expected an 8-bit RGB or RGBA PNG up to 2048 by 2048")
            channels = 3 if color == 2 else 4
        elif kind == b"IDAT":
            compressed.extend(data)
        elif kind == b"IEND":
            ended = length == 0 and end + 4 == len(raw)
            break
        elif kind[:1].isupper() and kind != b"PLTE":
            raise ValidationError("PNG contains an unsupported critical chunk")
        offset = end + 4
    if not ended or not compressed:
        raise ValidationError("PNG image data is incomplete")
    row_size = width * channels + 1
    expected = row_size * height
    decoder = zlib.decompressobj()
    try:
        pixels = decoder.decompress(compressed, expected + 1)
    except zlib.error as error:
        raise ValidationError("PNG image data is corrupt") from error
    if (len(pixels) != expected or not decoder.eof or decoder.unused_data
            or any(value > 4 for value in pixels[::row_size])):
        raise ValidationError("PNG scanlines do not match the image header")


def describe_png(raw, kind):
    validate_png(raw)
    digest = hashlib.sha256(raw).hexdigest()
    return f"{kind}-{digest}", {"kind": kind, "filename": f"{digest}.png"}


class Artwork:
    def __init__(self, directory):
        self.directory = directory

    def save(self, raw, kind):
        asset_id, asset = describe_png(raw, kind)
        self.directory.mkdir(exist_ok=True)
        replace_file(self.directory / asset["filename"], raw)
        return asset_id, asset

    def load(self, filename):
        path = (self.directory / filename).resolve()
        if path.parent != self.directory.resolve() or path.suffix.lower() != ".png":
            raise FileNotFoundError(filename)
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        validate_png(raw)
        return raw
