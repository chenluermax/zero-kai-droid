"""Offline structural checks only. The device-specific signing identity is not distributed."""

from pathlib import Path
import struct
import sys


QA = Path(__file__).resolve().parents[2] / "qa"
sys.path[:0] = [str(QA), str(QA / "n2")]

from candidate_package import digest_text, sha256
from profile import CheckError, checked_path, require


CERT_SHA = None
APK_LIMIT = 4 << 20


def pinned(raw, expected, label):
    require(digest_text(expected) and sha256(raw) == expected,
            "public_digest", label, "bytes differ from the pinned SHA-256")
    return raw


def read_apk(path, expected):
    with checked_path(path).open("rb") as stream:
        raw = stream.read(APK_LIMIT + 1)
    require(0 < len(raw) <= APK_LIMIT, "public_apk_size", path, "APK exceeds the bounded read")
    return pinned(raw, expected, path)


def take_field(data):
    require(len(data) >= 4, "public_v2_field", "APK v2", "truncated length prefix")
    length, = struct.unpack_from("<I", data)
    require(length <= len(data) - 4, "public_v2_field", "APK v2", "field exceeds its enclosing record")
    return data[4:4 + length], data[4 + length:]


def v2_certificate(value):
    signers, trailing = take_field(value)
    signer, other_signers = take_field(signers)
    require(not trailing and not other_signers, "public_v2_signers", "APK v2", "expected one signer")
    signed_data, _remaining_signer = take_field(signer)
    _digests, after_digests = take_field(signed_data)
    certificates, _attributes = take_field(after_digests)
    certificate, other_certificates = take_field(certificates)
    require(bool(certificate) and not other_certificates and sha256(certificate) == CERT_SHA,
            "public_v2_certificate", "APK v2", "expected the single pinned public certificate")


def sdk_evidence(args, profile):
    raise CheckError("private_inputs", "SDK", "this source snapshot does not provide signing evidence", missing=True)
