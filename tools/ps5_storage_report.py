#!/usr/bin/env python3
"""Record a PS5 storage compatibility observation without accessing the console."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat


REFERENCES = {
    "m2-expansion-slot": "https://www.playstation.com/en-us/support/hardware/ps5-install-m2-ssd/",
    "usb-extended-storage": "https://www.playstation.com/en-us/support/hardware/ps5-extended-storage/",
    "host-portable-volume": "https://github.com/Liamsitbon/OtherOS-For-PS5",
}
STORAGE_SUPPORT = {
    "m2-expansion-slot": {
        "official_use": "PS5 and PS4 game storage, including launch from supported M.2 SSDs",
        "guest_os_boot": "no officially supported boot route",
    },
    "usb-extended-storage": {
        "official_use": "PS5 game archive and playable PS4 game storage",
        "guest_os_boot": "no officially supported boot route",
    },
    "host-portable-volume": {
        "official_use": "Mounted file storage on a separate VM host",
        "guest_os_boot": "available through a host VM with suitable guest media and firmware",
    },
}


def read_observation(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report, dict) or type(report.get("schema")) is not int or report["schema"] != 1:
        raise ValueError(f"{path} is not a schema-1 storage report.")
    for field in ("system_version", "model", "storage"):
        value = report.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{path} has an invalid {field}.")
    if report["storage"] not in STORAGE_SUPPORT:
        raise ValueError(f"{path} has an unknown storage type.")
    observation = report.get("observation")
    if not isinstance(observation, dict) or observation.get("result") not in ("untested", "passed", "failed"):
        raise ValueError(f"{path} has an invalid observation result.")
    evidence = observation.get("evidence")
    if not isinstance(evidence, str) or (observation["result"] != "untested" and not evidence.strip()):
        raise ValueError(f"{path} has invalid observation evidence.")
    if "evidence_file" in observation:
        attachment = observation["evidence_file"]
        if not isinstance(attachment, dict):
            raise ValueError(f"{path} has invalid evidence file metadata.")
        name, size, digest = (attachment.get(key) for key in ("name", "bytes", "sha256"))
        if (not isinstance(name, str) or not name or type(size) is not int or size < 0
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            raise ValueError(f"{path} has invalid evidence file metadata.")
    return report


def fingerprint(path):
    digest = hashlib.sha256()
    length = 0
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f"{path} must be a regular file.")
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            length += len(chunk)
        after = os.fstat(stream.fileno())
        if (length != before.st_size or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError(f"{path} changed while reading it. Save a stable copy and retry.")
    return {"name": path.name, "bytes": length, "sha256": digest.hexdigest()}


def verify_evidence(report_path, evidence_path):
    recorded = read_observation(report_path)["observation"].get("evidence_file")
    if recorded is None:
        raise ValueError(f"{report_path} does not contain an evidence file fingerprint.")
    current = fingerprint(evidence_path)
    if any(current[key] != recorded[key] for key in ("bytes", "sha256")):
        raise ValueError("The evidence file does not match the recorded size and SHA-256.")
    return {"verified": True, "evidence_file": recorded}


def compare(before_path, after_path):
    before, after = map(read_observation, (before_path, after_path))
    if before["model"].casefold() != after["model"].casefold() or before["storage"] != after["storage"]:
        raise ValueError("Compare observations for the same PS5 model and storage type.")
    return {
        "schema": 1,
        "model": before["model"],
        "storage": before["storage"],
        "before": {"system_version": before["system_version"], "observation": before["observation"]},
        "after": {"system_version": after["system_version"], "observation": after["observation"]},
        "result_changed": before["observation"]["result"] != after["observation"]["result"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-version", help="Version shown in PS5 Console Information.")
    parser.add_argument("--model", help="Console model as shown on its label.")
    parser.add_argument("--storage", choices=STORAGE_SUPPORT)
    parser.add_argument("--result", choices=("untested", "passed", "failed"))
    parser.add_argument("--evidence", help="What was tested, with the observed outcome.")
    parser.add_argument("--evidence-file", type=Path, help="Record a log file's size and SHA-256.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), type=Path,
                      help="Compare two reports for the same PS5 model and storage type.")
    mode.add_argument("--verify-evidence", nargs=2, metavar=("REPORT", "FILE"), type=Path,
                      help="Check a file against a saved storage report.")
    parser.add_argument("--output", type=Path, help="Write JSON to a new file.")
    args = parser.parse_args()

    try:
        if args.compare or args.verify_evidence:
            observation_args = (args.system_version, args.model, args.storage, args.result,
                                args.evidence, args.evidence_file)
            if any(value is not None for value in observation_args):
                parser.error("Comparison and verification cannot be combined with observation arguments.")
            if args.compare:
                report = compare(*args.compare)
            else:
                report = verify_evidence(*args.verify_evidence)
        else:
            report = create_observation(args, parser)
        payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(payload)
        else:
            print(payload, end="")
    except (OSError, ValueError) as error:
        parser.exit(2, f"ps5_storage_report: {error}\n")


def create_observation(args, parser):
    version = (args.system_version or "").strip()
    model = (args.model or "").strip()
    result = args.result or "untested"
    evidence = (args.evidence or "").strip()
    if not version or not model or not args.storage:
        parser.error("Provide --system-version, --model, and --storage to record an observation.")
    if result != "untested" and not evidence:
        parser.error("A test result requires evidence.")
    observation = {"result": result, "evidence": evidence}
    if args.evidence_file:
        observation["evidence_file"] = fingerprint(args.evidence_file)
    return {
        "schema": 1,
        "system_version": version,
        "model": model,
        "storage": args.storage,
        "documented_support": STORAGE_SUPPORT[args.storage],
        "source": REFERENCES[args.storage],
        "observation": observation,
    }


if __name__ == "__main__":
    main()
