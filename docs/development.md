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

From the repository root, use Python 3.10 or newer. The parallel runner
uses the standard library and the same test discovery as `python3 -m unittest`.

```sh
python3 -m tools.parallel_tests
```

The runner defaults to one worker per available CPU, up to the number of
nonempty suites. Use `python3 -m tools.parallel_tests -j 2` to select two workers.
Each module keeps its setup and teardown together. After each suite, the
runner reports the percentage of suites complete, the number of tests run
and the number of failed suites. Individual suites vary in duration.

For debugging, run `python3 -m unittest -v` sequentially or name one module,
such as `python3 -m unittest -v tests.test_starts`.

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
Three GitHub-hosted runners divide the unit tests by module. Each runner
uses its available CPUs. The required **CI passed** job checks that all
three succeeded before running the firmware and archive checks once.

To reproduce one group, use `python3 -m tools.parallel_tests --shard 1/3`
(or `2/3`, `3/3`). Discovery determines which tests run. The runner assigns
the longest modules first to the group with the least estimated work.
New modules use the median weight and removed modules are ignored.

[Suite timings](../tools/suite_seconds.json) are median seconds per module
from successful CI runs 398–404, rounded to tenths with a minimum of 0.1.
If group durations drift apart, refresh the estimates from the per-module
`Ran … tests in …s` lines in recent CI logs. The workflow needs no API token
or previous run to select tests.

To repeat the checks from the repository root, put LLVM's `llvm-mc`, `llvm-objcopy` and `llvm-nm` on PATH and run these commands.

```sh
python3 -m tools.parallel_tests
python3 -m tools.ci
python3 -m tools.release v0.0.0
```

The checks replay the example recordings and verify the packed SPARC programs in a temporary directory.
They need no hardware, ESP-IDF or OEM backup.
Run them before pushing to catch tracked `.bin`, `.elf`, `.o` and `images.h` files or the known uncompressed V1.1.7 table under another name.
CI runs after publication, so keep backups outside the repository.

CI also rebuilds the [reader candidate](experiments/startup.md#181-run-the-packed-reader-candidate-in-qemu)
in isolation and checks the packed checksum. The full QEMU comparison runs separately.

## Release the A4 touch program

Run [Release A4 touch firmware](../.github/workflows/release.yml) from `main` after testing the program on a reader.
Use a new version of the form `vX.Y.Z`.
Start with a preview and check the two SHA-256 hashes in the run summary against your local build of the same commit.

```sh
gh workflow run release.yml --ref main -f version=v0.2.0
```

The workflow runs CI, builds a source archive from the selected commit and assembles it in an empty directory.
It checks that the program matches the lab build, including the wire byte order and padding of all 22 pages.
The source asset contains the MIT license, `firmware/combined.s` and its includes.
To reproduce the package locally, run `python3 -m tools.release v0.2.0` at that commit with LLVM on PATH.
The archive and release notes appear under `build/release/`. Git includes
the commit ID in the archive. Recompute its hash after merging the packaging
changes, even if the packed program is unchanged.

To publish, check that `main` still points to the commit you tested and run again with publication enabled.

```sh
gh workflow run release.yml --ref main -f version=v0.2.0 -f publish=true
```

The workflow repeats the checks, refuses an existing tag and publishes the source archive with the hashes and GitHub’s generated change list.
Each run targets the commit selected when the run started.
When adopting a different program, update the entry point and file list in `tools/release.py` and check the reader’s assembly command and report format before releasing.

The release notes give the SHA-256 hashes of the source archive and the packed program.
Biblionaut checks for new releases separately. A maintainer updates the
pinned version and both hashes after the reader supports the new protocol.

### Upgrade from v0.2.0

The startup fix keeps the 22-page loader, signature, report and calibration
unchanged. Update the version and both hashes together. Test each reader
after a full power-off with USB disconnected. A GPIO3 reset can retain the
[register window](../REVERSE_ENGINEERING.md#startup-register-window)
from an earlier program. Check for an advancing counter, then try a page
turn in each direction and tap Home.

### Upgrade from v0.1.0

Keep readers on v0.1.0 until they can load and decode the new program.
The following values describe the live images on the A4 and A4 Lite.

| Reader requirement | v0.1.0 | v0.2.x |
|---|---|---|
| Assembly entry point | `firmware/recovery5.s` | `firmware/combined.s` |
| Numbered pages, 129 bytes each | 12 (1,548 bytes) | 22 (2,838 bytes) |
| Signature at `0xB0` | `0x47534C3D` | `0x47534C47` |
| Report at `0x80` | 8 bytes | 24 bytes in one burst |

Check that the scan counter at `0xB4` advances after startup. Follow the
[report layout](../REVERSE_ENGINEERING.md#multi-touch-report) to validate
the header copies and scan number. Discard inconsistent reads without
synthesizing a release. Track screen contacts by ID. The Home record
counts toward the total and can remain down after the last finger lifts.
On the Lite the bottom-center sensor has no marking.

Cancel an ambiguous screen gesture without completing a tap. Keep the
[30 ms fallback](../REVERSE_ENGINEERING.md#interrupt-driven-multi-touch-reads)
armed for contacts and cancellations until a clear report arrives.
See the [multi-touch experiments](experiments/multi-touch.md) for the
tests and their limits.
