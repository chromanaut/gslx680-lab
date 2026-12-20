# Scan buffers and cache behavior

[Experiment index](README.md#scan-buffers-and-cache-behavior) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Build with a [local V1.1.7 backup](startup.md#2-record-and-replay-a-touch-session) for all the probes in this guide.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 8. Check what the CPU can see before the frame handler runs

Use the build from [experiment 7](startup.md#7-separate-the-last-two-startup-writes).
No touches are needed.
Run both commands with fresh log filenames.

```sh
python run.py a4lite captures/nop.txt --visibility nop
python run.py a4lite captures/asi2.txt --visibility asi2
```

Both runs count the words in each buffer that differ from the startup fill.
The first run executes a no-op between counts.
The second executes the ASI 2 write from the start of the OEM frame handler.
Both immediately repeat the count with interrupts still masked.

Compare the **Before** and **After** lines in each run.
Check that the scan index and change count stayed the same and the frame counter stayed at zero.
[On our Lite](../../FINDINGS.md#8-what-does-the-asi-2-write-change), only the second run reached 75 words in each buffer during that comparison.

## 9. Check whether the buffers keep updating

Use the build from [experiment 8](#8-check-what-the-cpu-can-see-before-the-frame-handler-runs) or rebuild with your local backup.
Leave the reader still and the screen clear to reduce variation between runs.

```sh
python run.py a4lite captures/once.txt --freshness once
python run.py a4lite captures/each.txt --freshness each
```

Both runs write through ASI 2 before the first recorded read.
Only the second repeats the write before every subsequent read.
Look for **Changes in 15 transitions** at the end of each run.
The first column counts changes in the buffer selected by the new scan index.
The second counts changes in the other buffer.

[On our Lite](../../FINDINGS.md#9-is-one-asi-2-write-enough), the first word stayed fixed in both buffers with `once`.
With `each`, the selected buffer’s first word and sum changed at every step.
Individual sample values can vary between runs.

## 10. See which words change

Use the build from [experiment 9](#9-check-whether-the-buffers-keep-updating) or rebuild with your local backup.
Keep the screen clear for both runs.

```sh
python run.py a4lite captures/map-once.txt --word-map once
python run.py a4lite captures/map-each.txt --word-map each
```

Each run captures five scans, then shows four comparisons.
The index line tells you which buffer the scan selected.
The number beside A or B counts how many words changed since the preceding scan.
Read the map left to right from word 0 to 74.
A `#` marks a change and a `.` marks an equal value.

With `once`, [our Lite](../../FINDINGS.md#10-which-words-change) showed a block of eight changes in B.
With `each`, changes span nearly the whole selected buffer.

## 11. Test whether reading the counter changes the result

Use the build from [experiment 10](#10-see-which-words-change) or rebuild with your local backup.
Leave the screen clear for all three runs.

```sh
python run.py a4lite captures/counter-frame.txt --counter-read frame
python run.py a4lite captures/counter-skip.txt --counter-read skip
python run.py a4lite captures/counter-shift.txt --counter-read shift
```

All three runs write through ASI 2 once.
Before each pass through the buffers, `frame` reads the frame counter at `0x0500`.
The `skip` run omits that read and `shift` reads `0x0520` instead.

Compare the two **B** lines where the index selects B in each run.
[On our Lite](../../FINDINGS.md#11-does-reading-the-counter-change-the-result), the eight `#` marks disappeared with `skip` and moved eight places to the right with `shift`.

## 12. Find the boundaries of the changing block

Build with your local backup as in [experiment 2](startup.md#2-record-and-replay-a-touch-session).
Keep the screen clear.
Each command starts the touch controller ten times and takes about 40 seconds on our Lite.

```sh
python run.py a4lite captures/lines-forward.txt --line-sweep forward
python run.py a4lite captures/lines-reverse.txt --line-sweep reverse
```

The first run tests every aligned word from `0x04FC` through `0x0520`.
The second visits the same addresses in reverse order.
In the final table, **Read** gives the hexadecimal address and the A and B columns list the decimal word positions that changed.
A dash means no changes.

Compare the **3 → 0** and **1 → 2** rows for each address.
[On our Lite](../../FINDINGS.md#12-where-does-the-changing-block-move), B showed the same eight positions throughout `0x0500–0x051C`.
Look one word beyond either end to see the block move.

## 13. Check how often the same block changes

Use the build from [experiment 12](#12-find-the-boundaries-of-the-changing-block) or rebuild with your local backup.
Keep the screen clear for about a minute per run.

```sh
python run.py a4lite captures/period-forward.txt --period-sweep forward
python run.py a4lite captures/period-reverse.txt --period-sweep reverse
```

Each run tests 16 addresses from `0x0000` through `0x0F00` in steps of 256 bytes.
The controller restarts at each address.
In the final table, compare the **A changed words** and **B changed words** columns across addresses.
A dash means the buffer stayed fixed for that transition.

Start with `0000` and `0100`, then look for the same word positions four addresses later at `0400` and `0500`.
[On our Lite](../../FINDINGS.md#13-how-often-do-the-same-words-change), that pattern repeated every 1 KiB in both directions.

## 14. Test whether ordinary reads can replace repeated ASI 2 writes

Build with your local backup as in [experiment 2](startup.md#2-record-and-replay-a-touch-session).
Keep the screen clear for all three runs.

```sh
python run.py a4lite captures/eviction-control.txt --eviction control
python run.py a4lite captures/eviction-lines.txt --eviction lines
python run.py a4lite captures/eviction-repeat.txt --eviction repeat
```

All three runs issue one ASI 2 write before the first recorded scan.
Before each buffer read, `control` reads the same address 20 times and `lines` reads 20 addresses chosen to displace older samples.
The `repeat` run uses the same address as `control` and repeats the ASI 2 write on every scan.

Check **Changed channels (0-140)** for the buffer named on the **Index** line.
[On our Lite](../../FINDINGS.md#14-can-ordinary-reads-replace-repeated-asi-2-writes), the count was zero with `control` and 141 with both `lines` and `repeat`.
The last cache line contains only channels beyond that range, so you may see 141 changed channels even when only nine lines show changes.

## 15. Test whether the first ASI 2 write is needed

Build with your local backup as in [experiment 2](startup.md#2-record-and-replay-a-touch-session).
Keep the screen clear for each run.

```sh
python run.py a4lite captures/initial-fixed-only.txt --eviction fixed-only
python run.py a4lite captures/initial-lines-only.txt --eviction lines-only
python run.py a4lite captures/initial-lines.txt --eviction lines
python run.py a4lite captures/initial-control.txt --eviction control
```

The two `-only` probes skip the initial ASI 2 write.
Compare `lines-only` with `lines` for the 20 predicted conflicts, then `fixed-only` with `control` for 20 reads of the same address.

**First record** counts words that differ from the startup fill in each buffer.
**Changed channels (0-140)** shows whether the mapped channels keep updating.
[On our Lite](../../FINDINGS.md#15-does-the-probe-need-the-first-asi-2-write), all four probes saw 75 words per buffer on the first check.
Only the two probes reading predicted conflicts saw subsequent changes.
