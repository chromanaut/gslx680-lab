"""Update the Biblionaut source and packed-program pins for a published A4 release."""

import argparse
from pathlib import Path
import re

from release import version


def replace_once(text, pattern, replacement):
    result, count = re.subn(pattern, lambda match: replacement, text)
    if count != 1:
        raise ValueError(f"expected one occurrence of {pattern!r}, found {count}")
    return result


def update(root, tag, source_hash, program_hash):
    version(tag)
    if not all(re.fullmatch("[a-f0-9]{64}", digest) for digest in (source_hash, program_hash)):
        raise ValueError("expected two SHA-256 digests")
    pin = root / "app/firmware/gslx680.cmake"
    text = pin.read_text()
    match = re.search(r'set\(gsl_version "(v[0-9.]+)"\)', text)
    if not match:
        raise ValueError("could not find Biblionaut's GSLX680 pin")
    old = version(match.group(1))
    if tuple(map(int, tag[1:].split("."))) <= tuple(map(int, old[1:].split("."))):
        raise ValueError(f"{tag} must be newer than {old}")
    text = replace_once(text, re.escape(f'set(gsl_version "{old}")'), f'set(gsl_version "{tag}")')
    text = replace_once(text, r'"[0-9a-f]{64}" gsl_archive\)', f'"{source_hash}" gsl_archive)')
    text = replace_once(text, r'gsl_hash STREQUAL "[0-9a-f]{64}"', f'gsl_hash STREQUAL "{program_hash}"')
    docs = root / "docs/eegoreada4.md"
    third = root / "THIRD_PARTY.md"
    link = "https://github.com/chromanaut/gslx680-lab/releases/tag/"
    page = replace_once(docs.read_text(), re.escape(f"gslx680-a4-{old}.tar.gz"), f"gslx680-a4-{tag}.tar.gz")
    page = replace_once(page, re.escape(f"[gslx680-lab {old}]({link}{old})"), f"[gslx680-lab {tag}]({link}{tag})")
    attribution = replace_once(third.read_text(), re.escape(f"program {old}]({link}{old})") +
                               r"(?: \(experiment \d+, commit `[0-9a-f]+`\))?", f"program {tag}]({link}{tag})")
    pin.write_text(text)
    docs.write_text(page)
    third.write_text(attribution)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("tag", type=version)
    parser.add_argument("source_hash")
    parser.add_argument("program_hash")
    args = parser.parse_args()
    update(args.reader, args.tag, args.source_hash, args.program_hash)
