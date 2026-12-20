# Development and releases

[Lab overview](../README.md) · [Experiment index](experiments/README.md)

## Python layout

Run commands from the repository root. The [reader runner](../run.py)
and [interactive viewer](../view.py) remain directly executable with Python.
The other commands use module names, so no package installation is needed.

| Directory | Contents | Example |
|---|---|---|
| [lab](../lab/) | Signal analysis, report decoding and replay commands | `python3 -m lab.starts examples/starts-idle-a4.log.gz` |
| [lab/templates](../lab/templates/) | HTML templates for offline replays | `python3 view.py examples/two-finger-touch.log.gz two-finger.html` |
| [tests](../tests/) | Unit tests and recording checks | `python3 -m unittest tests.test_starts` |
| [tools](../tools/) | Firmware assembly, CI and release packaging | `python3 -m tools.ci` |

## Run the tests

From the repository root, use Python 3.10 or newer to run the unit tests.

```sh
python3 -m unittest
```

## Document an experiment

1. Add the next numbered procedure to the relevant guide in `docs/experiments/`.
   Include the build requirements, commands from the repository root and what to look for.
   Give the offline replay first when a saved recording is available.
2. Record the observations and limits under the same number in [FINDINGS.md](../FINDINGS.md).
   Link to the findings from the procedure. Put new register or protocol details in [REVERSE_ENGINEERING.md](../REVERSE_ENGINEERING.md).
3. Link the procedure and its findings from the [experiment index](experiments/README.md).
   If the topic needs a new guide, start one alongside the others. Keep the root README focused on getting started.

## Continuous integration

[CI](../.github/workflows/ci.yml) runs on pull requests to `main` and pushes to `main`.
To repeat the checks from the repository root, put LLVM's `llvm-mc` and `llvm-objcopy` on PATH and run these commands.

```sh
python3 -m unittest -v
python3 -m tools.ci
```

The checks replay the example recordings and verify the packed SPARC programs in a temporary directory.
They need no hardware, ESP-IDF or OEM backup.
Run them before pushing to catch tracked `.bin`, `.elf`, `.o` and `images.h` files or the known uncompressed V1.1.7 table under another name.
CI runs after publication, so keep backups outside the repository.

## Release the A4 touch program

Run [Release A4 touch firmware](../.github/workflows/release.yml) from `main` after testing the program on a reader.
Use a new version of the form `vX.Y.Z`.
Start with a preview and check the two SHA-256 hashes in the run summary against your local build of the same commit.

```sh
gh workflow run release.yml --ref main -f version=v0.1.1
```

The workflow runs CI, builds a source archive from the selected commit and assembles it in an empty directory.
It checks that the program matches the lab build, including the wire byte order and padding of all twelve pages.
The source asset contains the MIT license, `firmware/recovery5.s` and its includes.
To reproduce the package locally, run `python3 -m tools.release v0.1.1` at that commit with LLVM on PATH.
The archive and release notes appear under `build/release/`.

To publish, check that `main` still points to the commit you tested and run again with publication enabled.

```sh
gh workflow run release.yml --ref main -f version=v0.1.1 -f publish=true
```

The workflow repeats the checks, refuses an existing tag and publishes the source archive with the hashes and GitHub’s generated change list.
Each run targets the commit selected when the run started.
When adopting a different program, update the entry point and file list in `tools/release.py` and check the reader’s assembly command and report format before releasing.

The release notes give the SHA-256 hashes of the source archive and the packed program.
Biblionaut checks for new releases separately. A maintainer updates its version and both hashes by hand.
