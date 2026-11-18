#!/usr/bin/env python3
"""Fingerprints of a file for the Safe Creative API v3 (Python 3.8+, standard library only).

Computes the SHA-1 and SHA-256 (and, on request, MD5 and SHA-512) of the exact bytes of FILE (or of standard input with "-"), in
lowercase hexadecimal. Never "compute" a hash by reasoning: run this.

Uses:
  * find out whether a file is already registered: GET /works?sha1=<sha1> (or md5=<md5>);
  * check that an upload received the right bytes: the `sha1` of GET /uploads/{upload_id} once `ready`;
  * the `hashes` block of a hash-only Evidence certificate (POST /evidence/files): file_name, size, md5, sha1, sha256,
    sha512, printed ready to paste with --evidence.

    python3 sc_hash.py song.mp3                 # sha1 and sha256, one per line
    python3 sc_hash.py --alg sha1 song.mp3      # only the SHA-1 hex, for GET /works?sha1=
    python3 sc_hash.py --json --md5 song.mp3    # {"file_name", "size", "sha1", "sha256", "md5"}
    python3 sc_hash.py --evidence contract.pdf  # {"hashes": {"file_name", "size", "md5", "sha1", "sha256", "sha512"}}
"""
import argparse
import hashlib
import json
import os
import sys

ALGORITHMS = ("sha1", "sha256", "md5", "sha512")
EVIDENCE_ALGORITHMS = ("md5", "sha1", "sha256", "sha512")


def fingerprints(stream, algorithms=("sha1", "sha256")):
    """Returns ({alg: hex}, size) reading the stream once, in 1 MB chunks."""
    hashers = {alg: hashlib.new(alg) for alg in algorithms}
    size = 0
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        size += len(chunk)
        for h in hashers.values():
            h.update(chunk)
    return {alg: h.hexdigest() for alg, h in hashers.items()}, size


def file_fingerprints(path, algorithms=("sha1", "sha256")):
    with open(path, "rb") as f:
        return fingerprints(f, algorithms)


def main(argv=None):
    parser = argparse.ArgumentParser(description="SHA-1 and SHA-256 (and MD5) of a file, in lowercase hex.")
    parser.add_argument("file", help='file to hash, or "-" for standard input')
    parser.add_argument("--alg", choices=ALGORITHMS, help="print only this digest (hex)")
    parser.add_argument("--md5", action="store_true", help="also compute the MD5 (GET /works accepts md5=)")
    parser.add_argument("--json", action="store_true", help="print file_name, size and the digests as JSON")
    parser.add_argument("--evidence", action="store_true",
                        help='print the "hashes" body of POST /evidence/files (file_name, size, md5, sha1, sha256, sha512)')
    args = parser.parse_args(argv)
    if args.evidence:
        algorithms = EVIDENCE_ALGORITHMS
    elif args.alg:
        algorithms = (args.alg,)
    else:
        algorithms = ("sha1", "sha256", "md5") if args.md5 else ("sha1", "sha256")
    try:
        if args.file == "-":
            digests, size = fingerprints(sys.stdin.buffer, algorithms)
            name = None
        else:
            digests, size = file_fingerprints(args.file, algorithms)
            name = os.path.basename(args.file)
    except OSError as e:
        sys.exit(f"sc_hash: {e}")
    if args.evidence:
        hashes = {"file_name": name, "size": size}
        hashes.update({alg: digests[alg] for alg in EVIDENCE_ALGORITHMS})
        print(json.dumps({"hashes": hashes}))
    elif args.json:
        out = {"file_name": name, "size": size}
        out.update(digests)
        print(json.dumps(out))
    elif args.alg:
        print(digests[args.alg])
    else:
        for alg in algorithms:
            print(f"{alg}  {digests[alg]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
