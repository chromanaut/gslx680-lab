# Replay without hardware

[Lab overview](../README.md) · [Experiment index](experiments/README.md) · [Log format](../FINDINGS.md#reading-the-data)

Use Python 3.10 or newer from the repository root. The [recordings](../examples/) work
without ESP-IDF, LLVM or a firmware backup. Pick the commands for the data you want.

## Heatmaps

Each `view.py` command creates a new offline HTML file. Skip any you already generated
or choose a fresh output name. Open the file locally and select a peak or scrub through the recording.

```sh
python3 view.py examples/controller.log.gz controller.html
python3 view.py examples/common-idle.log.gz common-idle.html
python3 view.py examples/two-finger-touch.log.gz two-finger.html
python3 view.py examples/independent-touch.log.gz independent-touch.html
python3 view.py examples/paired.log.gz paired.html
python3 view.py examples/sweeps.log.gz sweeps.html
python3 view.py examples/bezel.log.gz bezel.html
```

| Replay | What to look for |
|---|---|
| `controller.html` | The ring marks [positions calculated by the controller](experiments/coordinates.md#20-read-coordinates-from-the-controller). |
| `common-idle.html` | [Watch the idle cycle](experiments/peaks.md#39-measure-the-idle-cycle) and subtract the screen median. |
| `two-finger.html` | [Compare the live report with two offline estimates](experiments/peaks.md#38-find-two-fingers-on-the-screen) during a pinch. |
| `independent-touch.html` | Follow a [position estimated from raw scans](experiments/coordinates.md#18-record-touches-without-an-oem-backup). |
| `paired.html` | [Compare the estimate with OEM reports](experiments/coordinates.md#19-compare-single-touch-coordinates) from a separate recording. |
| `sweeps.html` and `bezel.html` | Check the [channel order and bottom-center sensor](../FINDINGS.md#2-oem-acquisition). |

For interactive replays of [finger crossings](experiments/tracking.md#46-test-crossings-merges-and-ambiguous-lifts)
and [live gestures with Home](experiments/multi-touch.md#51-follow-live-fingers-and-home), use the commands in those experiments.

## Taps during calibration

Run `python3 -m lab.boundary_model` to [compare baseline lengths](experiments/startup.md#58-model-taps-during-calibration)
on the same recorded A4 and Lite noise. Both taps are simulated.
Use `python3 -m lab.boundary_model --overlap` to [vary how long the first touch overlaps calibration](experiments/startup.md#61-extend-a-touch-through-calibration).

## Lift recovery

Run `python3 -m lab.lift_replay` to [compare stability limits](experiments/startup.md#64-replay-lift-recovery)
on recorded retaps and the holds that follow them.
Run `python3 -m lab.lift_rebound` to [retry after release](experiments/startup.md#65-retry-after-a-retap)
and simulate a late rebound on one electrode.
Run `python3 -m lab.lift_support` to [test neighbor support](experiments/startup.md#66-test-neighbor-support)
on light holds and simulated disturbances.
[Experiment 69](experiments/startup.md#69-replay-the-five-scan-gap)
compares earlier corrections on short retaps and simulates a rebound
on one electrode.
Run `python3 -m lab.retap_confirm` to [check the returning signal](experiments/startup.md#70-confirm-a-provisional-correction)
against simultaneous rebounds on neighboring electrodes.
Run `python3 -m lab.retap_timing` to [compare onset and sustained support](experiments/startup.md#71-time-the-returning-signal)
with delayed and simultaneous disturbances.
Run `python3 -m lab.idle_rises` to [measure local rises](experiments/startup.md#72-measure-local-rises-at-idle)
in untouched recordings and around retaps.
Run `python3 -m lab.retap_coverage` to [hide a row of neighbors](experiments/startup.md#73-hide-one-row-of-neighbors)
and compare the result with the A4's recorded corrections.
Run `python3 -m lab.centered_retaps` to [shorten the clear gap](experiments/startup.md#74-shorten-centered-retaps)
in six retaps with complete neighborhoods.
Pass `examples/centered-retaps-a4.log.gz` to the same command to
[compare eight physical retaps](experiments/startup.md#75-measure-centered-retaps).
Run `python3 -m lab.retap_continuation` to [test continued contact](experiments/startup.md#76-separate-onset-and-continuation)
after a real tap or a simulated rebound.
Run `python3 -m lab.retap_onset` to [compare neighbor rises](experiments/startup.md#79-compare-neighbor-rises-at-onset)
at the start of a tap or a simulated disturbance.
Run `python3 -m lab.retap_delay` to [delay ambiguous presses](experiments/startup.md#80-wait-one-scan-on-ambiguous-presses)
and compare missed taps, delays and false reports.
Run `python3 -m lab.four_scan` to [isolate the four-scan gap](experiments/startup.md#81-isolate-the-four-scan-gap)
and test the same timing with simulated disturbances.
Run `python3 -m lab.post_lift` to [measure the first scan after a proposal](experiments/startup.md#82-measure-the-first-scan-after-a-proposal)
and compare the recorded rises with a simulated false press.
Run `python3 -m lab.early_contact` to [replay an early edge report](experiments/startup.md#84-replay-an-early-edge-report)
and check later retaps at the original spot.
Run `python3 -m lab.pause_recovery` to [pause recovery during contact](experiments/startup.md#85-pause-recovery-during-contact)
and compare retaps, lift controls and simulated false presses.
Run `python3 -m lab.distant_recovery` to [exclude nearby electrodes](experiments/startup.md#86-exclude-the-area-around-a-contact)
and compare disturbances near and far from the earlier press.
Run `python3 -m lab.second_contact examples/second-contact-a4lite.log.gz` to
[score paired center retaps](experiments/startup.md#87-pair-center-retaps-with-a-second-contact)
with and without a bottom-screen tap on the Lite.
Run `python3 -m lab.recovery_rebounds` to [check neighboring signals](experiments/startup.md#88-check-neighbors-after-distant-recovery)
on recorded retaps and simulated rebounds.
Run `python3 -m lab.second_lift examples/second-lift-a4lite.log.gz` to
[check for false presses after lift](experiments/startup.md#89-lift-after-a-bottom-tap)
without a deliberate retap.
Run `python3 -m lab.grid_recovery examples/grid-lifts-a4lite.log.gz` to
[compare full-grid recovery with four recorded rows](experiments/startup.md#90-record-the-full-grid-through-lift).
With LLVM and `qemu-system-sparc`, run `python3 -m tools.distant_sim` to
[check the experimental controller programs](experiments/startup.md#91-test-distant-recovery-on-the-controller).
Run `python3 -m lab.nearby` to
[test how a nearby contact affects the next tap](experiments/startup.md#92-move-one-reading-before-lift).
Replay the [Lite timing checks](experiments/startup.md#93-check-distant-recovery-on-the-lite)
with `python3 -m lab.held examples/distant-replay-a4lite.log.gz` for fixed
inputs or `python3 -m lab.held examples/distant-idle-a4lite.log.gz` for idle.
Run `python3 -m lab.grid_recovery --distant examples/distant-lifts-a4lite.log.gz`
to [compare live Lite retaps with ordinary replay](experiments/startup.md#94-repeat-the-bottom-tap-with-live-recovery).
Run `python3 -m lab.held_noise` to
[check median subtraction during held starts](experiments/startup.md#95-subtract-the-screen-median-during-recovery).
Run `python3 -m lab.held_movement` to
[compare steady holds, firmer presses and slides](experiments/startup.md#96-vary-one-held-finger-before-lift).
Run `python3 -m lab.guarded_retaps` to
[check raw support for missed retaps and simulated false presses](experiments/startup.md#97-check-raw-support-for-a-restored-retap).
Run `python3 -m lab.retap_rises` to
[compare simultaneous rises with waiting for a second scan](experiments/startup.md#98-compare-neighbor-rises-with-waiting).
Run `python3 -m lab.retap_release` to
[check delayed releases against the last clear scan](experiments/startup.md#99-check-retaps-against-the-last-clear-scan).
Run `python3 -m lab.retap_home` to
[check Home and nearby contacts during recovery](experiments/startup.md#100-check-home-and-nearby-contacts).
Run `python3 -m lab.retap_rise_only` to
[compare retaps and rebounds without the raw neighbor cutoff](experiments/startup.md#101-remove-the-raw-neighbor-cutoff).
Run `python3 -m lab.retap_neighbor_rise` to
[test an uncorrected neighbor's rise against simulated rebounds](experiments/startup.md#102-require-a-rise-on-an-uncorrected-neighbor).
Run `python3 -m lab.retap_reference` to
[check retaps after one or more rejected readings](experiments/startup.md#103-retain-the-previous-clear-scan).
Run `python3 -m lab.home_pause` to
[compare closing and pausing screen recovery during Home](experiments/startup.md#104-pause-screen-recovery-during-home).
Run `python3 -m lab.home_neighbor` to
[check a neighboring electrode after Home](experiments/startup.md#105-check-a-neighbor-after-home).
Run `python3 -m lab.partial_rise` to
[test retaps after a partial rise](experiments/startup.md#106-retain-the-reference-after-a-partial-rise).
Run `python3 -m lab.no_retap` to
[check for reports after lift without a retap](experiments/startup.md#107-check-lifts-without-a-retap).
Run `python3 -m lab.distant_neighbor` to
[test a neighbor check for distant recovery without Home](experiments/startup.md#108-check-distant-recovery-without-home).
Run `python3 -m lab.rebound_margins` to
[compare measured movement with simulated returns to zero](experiments/startup.md#109-measure-recorded-rebounds).
Run `python3 -m lab.four_scan_rise` to
[recheck both missed centered taps after four stable scans](experiments/startup.md#110-recheck-the-four-scan-gap).
Run `python3 -m lab.four_scan_lite` to
[test measured Lite taps at shorter gaps](experiments/startup.md#111-shorten-lite-retap-gaps).
Run `python3 -m lab.second_contact examples/second-contact-a4.log.gz` to
[compare paired center retaps on the marked A4](experiments/startup.md#112-pair-center-retaps-on-the-marked-a4).
See [experiment 113](experiments/startup.md#113-check-second-lowest-calibration-on-the-lite)
to replay startup, edge taps, held starts and retaps on the Lite.
Use [experiment 114](experiments/startup.md#114-compare-recovery-combinations)
to compare recovery rules on recorded contacts and simulated disturbances.
Run `python3 -m lab.below_threshold` to
[test a rise starting below threshold](experiments/startup.md#115-test-a-rise-below-threshold).
Run `python3 -m lab.grid_onsets examples/grid-onsets-a4.log.gz` to
[compare gentle marked A4 retaps with the onset rules](experiments/startup.md#116-record-gentle-retaps-on-the-marked-a4).
Run `python3 -m lab.partial_witness` to
[check a rising neighbor before retaining a partial rise](experiments/startup.md#117-check-neighbor-support-before-retaining-a-partial-rise).
Run `python3 -m lab.partial_growth` to
[test peak growth after a partial rise](experiments/startup.md#118-test-peak-growth-after-a-partial-rise).
Run `python3 -m lab.partial_neighbors` to
[test neighbor growth after a partial rise](experiments/startup.md#119-test-neighbor-growth-after-a-partial-rise).
Run `python3 -m lab.post_lift_neighbors` to
[measure neighboring rises after real lifts](experiments/startup.md#120-measure-neighboring-rises-after-real-lifts).
Run `python3 -m lab.gentle_retaps examples/grid-onsets-a4lite.log.gz` to
[compare Guard and Two24 on gentle Lite retaps](experiments/startup.md#121-repeat-gentle-retaps-on-the-a4-lite).
Run `python3 -m lab.guard_paths` to
[isolate the Guard correction paths](experiments/startup.md#122-isolate-the-guard-correction-paths).
Run `python3 -m lab.single_recovery` to
[replay nearby recovery with one state](experiments/startup.md#123-replay-nearby-recovery-with-one-state).

Run `python3 -m lab.held examples/single-replay-a4lite.log.gz` to
[check single recovery on the Lite](experiments/startup.md#124-check-single-recovery-on-the-lite).

Run `python3 -m lab.held examples/rise-replay-a4lite.log.gz` to
[check the rise criteria on the controller](experiments/startup.md#125-check-the-rise-criteria-on-the-controller).

Run `python3 -m lab.rise_tracking` to
[follow recovered taps through contact tracking](experiments/startup.md#126-replay-complete-scans-through-contact-tracking).
With LLVM and QEMU, run `python3 -m tools.distant_sim --full-grids` to check the controller.

Run `python3 -m lab.peak_support` to
[compare support for weaker peaks](experiments/startup.md#127-compare-support-for-weaker-peaks).

With LLVM and QEMU, run `python3 -m tools.distant_sim --secondary` to
[check secondary peaks in the controller](experiments/startup.md#128-check-secondary-peaks-in-qemu).

Run `python3 -m lab.held examples/secondary-replay-a4lite.log.gz` to
[replay the Lite timing checks](experiments/startup.md#129-time-secondary-peak-checks).
With LLVM and QEMU, run `python3 -m tools.distant_sim --secondary-timing`
to verify the fixed inputs and timing slots in simulation.

Run `python3 -m lab.held examples/secondary-pairs-a4lite.log.gz` to
[compare live two-finger returns with the untouched reference](experiments/startup.md#130-check-live-two-finger-recovery).

Run `python3 -m lab.mixed_peaks` to
[compare second-finger recovery rules](experiments/startup.md#131-compare-mixed-raw-and-corrected-contacts)
on the same Lite rounds, masked pairs and injected spikes.

Run `python3 -m lab.mixed_traces` to
[follow finger IDs through joins and lifts](experiments/startup.md#132-replay-fixed-calibration-errors-through-joins-and-lifts)
with a simulated calibration error held fixed for each gesture.

Run `python3 -m lab.clear_reference` to
[compare clear readings for a second finger](experiments/startup.md#133-compare-clear-readings-for-a-second-finger)
through missed holds, joins and delayed disturbances.

Run `python3 -m lab.pair_continuity` to
[compare how long a confirmed contact persists](experiments/startup.md#134-follow-a-confirmed-finger-through-weaker-support)
during movement, staggered lifts and lingering disturbances.

Run `python3 -m lab.bank_replay` to
[transfer measured startup offsets](experiments/startup.md#135-transfer-measured-startup-offsets)
across Lite gestures and compare both lift orders.

Run `python3 -m lab.close_holds` to
[compare close and wide two-finger holds](experiments/startup.md#136-record-close-and-wide-holds)
after a center-held Lite startup.

Run `python3 -m lab.gentle_center` to
[trace the first missed center touch](experiments/startup.md#137-trace-gentle-center-returns)
and compare the effect of skipping one or two reference updates.

Run `python3 -m lab.gentle_rate` to
[replay full-rate gentle taps](experiments/startup.md#138-replay-gentle-taps-at-full-scan-rate)
with interrupted startups from the same reader.

Run `python3 -m lab.gentle_holds` to
[check sustained holds for early release](experiments/startup.md#139-check-sustained-center-holds)
across four recorded startups, or pass a `secondary-gentle` log to score a live run.

Run `python3 -m lab.slow_approach` to [compare the eight recorded holds](experiments/startup.md#140-replay-slow-approaches)
with two offline recovery rules. Use `--control` with the hold or center
replay command for the [single-finger control](experiments/startup.md#139-live-hold-comparison).

Run `python3 -m lab.slow_lifts` to
[compare slow lifts and both lift orders](experiments/startup.md#141-check-slow-lifts-on-the-lite)
on six Lite trials. Run `python3 -m lab.lift_fades` for the 80 simulated releases.

Run `python3 -m lab.clear_history` to
[replay the missed center hold and second finger](experiments/startup.md#142-replay-abrupt-returns-after-a-held-start).
Run `python3 -m lab.history_controls` to check the same rules against earlier inputs.

Run `python3 -m lab.false_pairs` to
[check for false second touches](experiments/startup.md#143-stress-second-contacts-beside-one-finger).
Run `python3 -m lab.pair_controls` for the recorded gestures and simulated lifts.

Run `python3 -m lab.confirm_pairs` to
[compare one-scan confirmation rules](experiments/startup.md#144-confirm-new-second-contacts).
Run `python3 -m lab.confirm_controls` for join timing, IDs and releases.

Run `python3 -m lab.pair_shape` to
[compare spatial support for a second finger](experiments/startup.md#145-compare-spatial-support-for-a-second-finger).
Add `--controls` to replay gestures and lifts.

Run `python3 -m lab.recorded_noise` to
[check recorded noise and lift signals beside a simulated bottom hold](experiments/startup.md#146-replay-recorded-noise-beside-a-bottom-hold).

Run `python3 -m lab.retap_deficit` to
[trace missed retaps through lift correction and second-finger confirmation](experiments/startup.md#147-separate-lift-correction-from-retap-confirmation).

Run `python3 -m lab.margin_sweep` to
[compare lift margins after interrupted starts](experiments/startup.md#148-sweep-the-lift-correction-margin).
Use `--controls` for retaps and fades or `--lifts` for two-finger releases.

Run `python3 -m lab.deferred_margin` to
[check delayed lift correction against short retaps and persistent drops](experiments/startup.md#149-delay-the-stronger-lift-correction).
Use `--controls` and `--lifts` separately for the longer comparisons.

Run `python3 -m lab.neighbor_baseline` to
[check rising neighbors against startup and measured idle noise](experiments/startup.md#150-check-a-rising-neighbor-against-startup).
Use `--controls`, `--quick` and `--lifts` for the gesture comparisons.

Run `python3 -m lab.onset_baseline` to
[check whether a brief rise can leave a false finger down](experiments/startup.md#151-check-the-baseline-when-a-finger-appears).
Use `--joins` to inspect missed confirmations and `--controls`,
`--quick` and `--lifts` for the other gesture comparisons.

Run `python3 -m lab.drop_coverage` to
[compare constructed drops with full-grid idle and held starts](experiments/startup.md#152-compare-negative-drops-with-recorded-starts).

Run `python3 -m lab.active_audit` to
[check active fingers, positions and releases after held starts](experiments/startup.md#153-audit-active-contacts-after-lift).

Run `python3 -m tools.distant_sim --margin` to
[compare the paused lift correction with Python in QEMU](experiments/startup.md#154-check-the-paused-lift-correction-in-sparc).

Run `python3 -m lab.held examples/margin-replay-a4lite.log.gz` to
[check the Lite’s remaining scan time during paused lift recovery](experiments/startup.md#155-time-the-paused-lift-search).

Run `python3 -m lab.margin_live` to
[compare interrupted center holds on the marked A4 and Lite](experiments/startup.md#156-check-live-returns-on-the-marked-a4).

Run `python3 -m lab.reference_age` to
[check how an older clear reading affects the missed A4 hold](experiments/startup.md#157-vary-the-age-of-the-clear-reference).
Add `--controls` to compare idle and held starts on both readers.

Run `python3 -m lab.reference_window` to
[compare means and medians of quiet readings](experiments/startup.md#158-combine-quiet-readings-before-a-return).
Add `--controls` to check seven settings against Wait on both readers.

Run `python3 -m lab.reference_retry` to
[compare immediate and confirmed retries](experiments/startup.md#159-retry-a-quiet-reference-after-a-brief-contact).
Add `--controls` to check for changes across both readers.

Run `python3 -m lab.short_taps --recorded` to
[check short tap coverage under confirmation](experiments/startup.md#160-audit-short-taps-under-confirmation).
Omit `--recorded` to vary the timing of constructed returns.

Run `python3 -m lab.reference_cost` to
[compare saved references and timing sensitivity](experiments/startup.md#161-compare-the-cost-of-saved-references).
Add `--controls` to check every sampling offset against the recorded starts.

Run `python3 -m tools.distant_sim --snapshots` to
[check saved quiet grids and unchanged reports in QEMU](experiments/startup.md#162-check-quiet-snapshots-in-sparc).

Run `python3 -m lab.held examples/snapshot-replay-a4lite.log.gz` to
[check the Lite’s saved grids and compare copy waits](experiments/startup.md#163-time-quiet-snapshots-on-the-lite).
Replay `examples/snapshot-control-a4lite.log.gz` with the same command for the original margin program.

Run `python3 -m lab.snapshot_support` to
[find returns supported by an older grid](experiments/startup.md#164-check-support-from-the-older-grid).
Use `python3 -m tools.distant_sim --snapshot-support` to verify the controller decisions in QEMU.

Run `python3 -m lab.approach_wait` to
[compare the margin and Wait reports on recorded gestures](experiments/startup.md#165-check-the-eight-scan-wait-rule).
Use `python3 -m tools.distant_sim --approach-wait` to verify the controller in QEMU.

Run `python3 -m lab.confirmed_retry` to
[compare confirmed retry with Wait](experiments/startup.md#166-check-confirmed-retry-and-time-it-on-the-lite).
Use `python3 -m tools.distant_sim --confirmed-retry` for QEMU and
`python3 -m lab.held examples/retry-replay-a4lite.log.gz` for the Lite timing run.

Run `python3 -m lab.retry_live` to
[compare live Lite returns against Wait](experiments/startup.md#167-check-confirmed-retry-on-live-input).
Use `python3 -m lab.held examples/retry-idle-a4lite.log.gz` for the untouched trials.

Run `python3 -m lab.neighbor_gates` to
[compare the neighbor test at onset and during a hold](experiments/startup.md#168-separate-the-neighbor-tests-for-new-and-continuing-touches).
Add `--controls both` for all recorded starts or `--disturbances` for simulated drops and rises.

Run `python3 -m lab.rebound_shape` to
[compare missed Lite touches with simulated returns](experiments/startup.md#169-compare-missed-touches-with-partial-rebounds).
Add `--sweep` to test partial and staggered returns over recorded idle windows.

Run `python3 -m lab.rebound_sequence` to
[follow the same electrodes through a tap and a rebound](experiments/startup.md#170-repeat-the-weak-neighbor-check).
Add `--controls` for recorded starts or `--disturbances` for simulated returns.

Run `python3 -m lab.weak_grace` to
[check one extra scan after two weak rises](experiments/startup.md#171-wait-one-scan-for-full-neighbor-support).
Add `--controls` for recorded starts or `--disturbances` for simulated returns and delayed pulses.

Run `python3 -m lab.recovery_audit` to
[compare five-scan recovery with confirmed retry](experiments/startup.md#172-compare-recovery-on-identical-recordings).
Use `--device a4` or `--device a4lite` to select one reader and `--detail` for individual starts.

Run `python3 -m lab.mixed_wide` to
[check for a second finger beside one raw point](experiments/startup.md#173-check-a-corrected-point-beside-a-raw-point).
Use `--noise` for recorded controls or `--stress` for simulated disturbances.

Run `python3 -m lab.mixed_reference` to
[compare reference grids for the second point](experiments/startup.md#174-hold-a-separate-reference-for-the-second-point).
Use `--noise` and `--stress` separately for the same controls as Wide.

Run `python3 -m lab.mixed_arrival` to
[compare neighbor support across a join](experiments/startup.md#175-compare-neighbor-support-before-and-during-a-join).
Use `--noise` for recorded controls or `--stress` to vary disturbance timing.

Run `python3 -m lab.plateau` to
[check the shape of a first touch](experiments/startup.md#176-check-the-shape-of-a-first-touch).
Use `--profiles` to vary the six early inputs or `--disturbances`
and `--stress` separately for the earlier rebound and timing trials.

Run `python3 -m lab.quiet_margin` to
[measure quiet readings after a lift](experiments/startup.md#177-measure-quiet-readings-after-a-lift).
Use `--transfers` for idle recordings with measured corrections
or `--synthetic` for constructed rebounds.

Run `python3 -m lab.retry_holds` to
[compare gentle and normal holds](experiments/startup.md#178-repeat-gentle-and-normal-holds-on-the-lite)
against the original split contact on the Lite.

Run `python3 -m lab.abrupt_retry` to
[test abrupt returns against the saved grid](experiments/startup.md#179-test-abrupt-returns-against-the-saved-grid).
Use `--audit` for all 95 starts or `--stress` for short and long drops.

Run `python3 -m lab.reader_comparison` to
[compare reader gestures after held starts](experiments/startup.md#180-compare-reader-gestures-after-held-starts).
Use `--detail` for individual gestures or `--stress` for constructed rebounds.

Run `python3 -m tools.reader_sim` to
[check the packed reader candidate in QEMU](experiments/startup.md#181-run-the-packed-reader-candidate-in-qemu).
Use `--all` for the full controls and both readers' recordings.

## Terminal reports

These logs contain no heatmap data. Each command prints a summary of one recording.

### Release delivery between contacts

Replay the [Lite swipes and constructed returns](experiments/tracking.md#189-test-release-delivery-between-a-swipe-and-a-tap).
`first` reads the first clear and `second` misses it. `alternate`
also misses it but changes IDs between published contacts. The last
seven columns count lost taps by the original gap in scans.

```sh
python3 -m lab.held examples/swipe-delivery-idle-a4lite.log.gz
python3 -m lab.swipe_delivery
python3 -m unittest tests.test_swipe_delivery
```

### Direction at a weak return

Run the [direction comparison](experiments/tracking.md#199-test-movement-direction-on-weak-returns).
The replay checks the original control windows, then prints the
number of rejected one-unit offsets at each swipe return. The
last four columns in the final table count taps joined to swipes.
`original` preserves the tap's position and `aligned` moves it by
whole electrode pitches. Both use constructed timing.

```sh
python3 -m lab.swipe_direction
python3 -m unittest tests.test_swipe_direction
```

### Tap onsets and swipe returns

Replay the [tap comparison](experiments/tracking.md#198-compare-tap-onsets-with-swipe-returns).
For joins remaining after the weight check, `within` counts taps
inside the three independent swipe maxima. `witness` requires
one swipe return to cover all three at once. `single` counts
one-scan taps and `next` counts second scans rising more than
128 above the last weak weight. Neither changes the replay.

```sh
python3 -m lab.held examples/tap-idle-a4.log.gz
python3 -m lab.swipe_tap_onsets
python3 -m unittest tests.test_swipe_tap_onsets
```

### Weak taps after downward swipes

Replay the [marked A4 experiment](experiments/tracking.md#197-replay-weak-taps-after-downward-swipes).
The first eight lines describe the actual gestures. The remaining
counts compare earlier controls and constructed returns. Each
source column counts joins for one recorded input in cue order.

```sh
python3 -m lab.held examples/swipe-weak-idle-a4.log.gz
python3 -m lab.swipe_weak
python3 -m unittest tests.test_swipe_weak
```

### Strong returns after weak contact

Compare [time limits and buffered return checks](experiments/tracking.md#188-check-the-return-from-weak-to-strong-contact).
The final four columns count nearby merges at each recorded Lite
tap strength, with geometry and timing held fixed.

```sh
python3 -m lab.swipe_return
python3 -m unittest tests.test_swipe_return
```

### Swipes followed by taps

Compare [fresh Lite recordings and controlled tap placements](experiments/tracking.md#187-test-continuation-on-new-swipes-and-immediate-taps).
Each gap lists the original and remaining clear scans. The command
without a log tests synthetic taps following recorded marked A4 strokes.

```sh
python3 -m lab.held examples/swipe-holdout-idle-a4lite.log.gz
python3 -m lab.swipe_holdout examples/swipe-paced-a4lite.log.gz
python3 -m lab.swipe_holdout --right examples/swipe-right-a4lite.log.gz
python3 -m lab.swipe_holdout --pilot examples/swipe-holdout-a4lite.log.gz
python3 -m lab.swipe_holdout
```

### Swipe continuation and release

Compare [three continuation rules](experiments/tracking.md#186-replay-swipe-continuation-against-lifts-and-retaps)
on recorded swipes, retaps and starts. The summary counts changed
starts (`changed`) separately from added active scans (`added`).

```sh
python3 -m lab.swipe_continuation
python3 -m unittest tests.test_swipe_continuation
```

### Full-grid swipes on the marked A4

Check the [quiet runs and 12 downward swipes](experiments/tracking.md#185-record-downward-swipes-across-the-full-grid).
Compare fixed cutoffs with a lower cutoff during an active stroke.

```sh
python3 -m lab.held examples/swipe-grid-idle-a4.log.gz
python3 -m lab.swipe_grid examples/swipe-grid-a4.log.gz
```

### Swipe continuity on the Lite

Check the [swipe and flick trials](experiments/tracking.md#184-measure-swipe-continuity-on-the-lite)
for clear scans between contacts, extra points and Home overlaps.

```sh
python3 -m lab.candidate_live examples/candidate-swipe-idle-a4lite.log.gz
python3 -m lab.swipes examples/candidate-{swipes,flicks}-a4lite.log.gz
```

### Reader candidate on the Lite

Check [startup and GPIO9 delivery](experiments/startup.md#182-run-the-reader-candidate-on-the-lite)
for the unmodified 37-page candidate.

```sh
python3 -m lab.candidate_live examples/candidate-{idle,touch}-a4lite.log.gz
```

### Reader candidate on the marked A4

Compare the [marked A4 run](experiments/startup.md#183-repeat-the-reader-check-on-the-marked-a4)
with the Lite using the same checks for both readers.

```sh
python3 -m lab.candidate_live examples/candidate-{idle,touch}-a4{,lite}.log.gz
```

### Second-lowest calibration on the marked A4

```sh
python3 -m lab.starts examples/starts-second-idle-a4.log.gz
python3 -m lab.first_taps examples/first-taps-second-touch-a4.log.gz
python3 -m lab.starts examples/starts-second-home-a4.log.gz
python3 -m lab.starts examples/starts-second-center-a4.log.gz
```

### Report timing, interrupts and wake

```sh
python3 -m lab.compact examples/compact.log.gz
python3 -m lab.compact examples/compact-idle.log.gz
python3 -m lab.irq examples/irq-touch.log.gz
python3 -m lab.irq examples/irq-oem.log.gz
python3 -m lab.reader examples/reader-idle.log.gz
python3 -m lab.reader examples/reader-touch.log.gz
python3 -m lab.reader examples/reader-missing.log.gz
python3 -m lab.delivery examples/delivery-normal-a4.log.gz
python3 -m lab.delivery examples/delivery-missing-a4lite.log.gz
python3 -m lab.delivery examples/delivery-taps-a4.log.gz
python3 -m lab.delivery examples/delivery-taps-missing-a4.log.gz
python3 -m lab.delivery examples/delivery-taps-skip-a4.log.gz
python3 -m unittest tests.test_delivery
python3 -m lab.delivery examples/delivery-single-clear-a4lite.log.gz
python3 -m lab.delivery examples/delivery-single-clear-missing-a4lite.log.gz
python3 -m unittest tests.test_single_clear
python3 -m lab.delivery examples/delivery-delay-up-a4lite.log.gz
python3 -m lab.delivery examples/delivery-delay-down-a4lite.log.gz
python3 -m unittest tests.test_release_delay
python3 -m lab.delivery examples/delivery-single-clear-24-a4lite.log.gz
python3 -m lab.delivery examples/delivery-delay-up-24-a4lite.log.gz
python3 -m lab.delivery examples/delivery-delay-down-24-a4lite.log.gz
for mode in single-clear single-clear-24 delay-up delay-up-24 delay-down-24 delay-down
do
  python3 -m lab.delivery "examples/delivery-$mode-a4.log.gz"
done
python3 -m unittest tests.test_release_timeout
python3 -m lab.reader_load examples/reader-load-24-a4lite.log.gz
python3 -m lab.reader_load examples/reader-load-24-a4.log.gz
python3 -m unittest tests.test_reader_load
python3 -m lab.wake examples/wake-control.log.gz
python3 -m lab.wake examples/wake-periodic.log.gz
python3 -m lab.wake examples/wake-contact.log.gz
python3 -m lab.wake examples/wake-touch.log.gz
python3 -m lab.reader_wake --partial examples/reader-wake-partial-a4.log.gz
python3 -m lab.reader_wake examples/reader-wake-a4.log.gz
python3 -m unittest tests.test_reader_wake
```

### Idle drift and false touches

```sh
python3 -m lab.reader examples/reader-idle-30m.log.gz
python3 -m lab.drift examples/drift-idle.log.gz
python3 -m lab.drift examples/drift-touch.log.gz --around 554
```

### Home presses and slides

```sh
python3 -m lab.drift examples/a4-bezel-idle.log.gz
python3 -m lab.drift examples/a4-bezel-touch.log.gz --contacts
python3 -m lab.drift examples/a4-independent-bezel-idle.log.gz
python3 -m lab.drift examples/a4-independent-bezel-touch.log.gz --contacts
python3 -m lab.home examples/a4-independent-bezel-touch.log.gz
python3 -m lab.home examples/lite-home-idle.log.gz
python3 -m lab.home examples/lite-home-touch.log.gz
```

### Startup and lift recovery

```sh
python3 -m lab.boot examples/boot.log.gz
python3 -m lab.held examples/held-idle.log.gz
python3 -m lab.held examples/held-touch.log.gz
python3 -m lab.held examples/recovery-idle.log.gz
python3 -m lab.held examples/recovery-touch.log.gz
python3 -m lab.held examples/recovery-window.log.gz --compare
python3 -m lab.held examples/six-idle.log.gz
python3 -m lab.held examples/six-window.log.gz --compare
python3 -m lab.held examples/join-idle.log.gz
python3 -m lab.held examples/join-window.log.gz --compare
python3 -m lab.held examples/five-idle.log.gz
python3 -m lab.held examples/five-window.log.gz --compare
python3 -m lab.held examples/short-idle-a4.log.gz
python3 -m lab.held examples/short-retaps-a4.log.gz
python3 -m lab.held examples/short-retaps-a4-repeat.log.gz
python3 -m lab.held examples/second-idle-a4.log.gz
python3 -m lab.held examples/second-retaps-a4.log.gz
python3 -m lab.held examples/neighborhood-idle-a4-edge.log.gz
python3 -m lab.held examples/neighborhood-idle-a4.log.gz
python3 -m lab.held examples/neighborhood-touch-a4.log.gz
python3 -m lab.held examples/neighborhood-touch-a4-higher.log.gz
python3 -m lab.held examples/follow-idle-a4.log.gz
python3 -m lab.held examples/follow-touch-a4.log.gz
python3 -m lab.held examples/centered-idle-a4.log.gz
python3 -m lab.held examples/centered-retaps-a4.log.gz
python3 -m lab.held examples/lift-control-idle-a4.log.gz
python3 -m lab.lift_control examples/lift-control-a4.log.gz
python3 -m lab.lift_control examples/lift-control-repeat-a4.log.gz
python3 -m lab.first_taps examples/first-taps-idle-a4.log.gz
python3 -m lab.first_taps examples/first-taps-touch-a4.log.gz
python3 -m lab.boundary examples/boundary-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-touch-a4.log.gz
python3 -m lab.boundary examples/boundary-paired-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-paired-touch-a4.log.gz
python3 -m lab.boundary examples/boundary-overlap-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-overlap-touch-a4.log.gz
```

### Screen and bezel recovery

```sh
python3 -m lab.held examples/combined-idle.log.gz
python3 -m lab.held examples/combined-touch.log.gz
python3 -m lab.held examples/lite-combined-idle.log.gz
python3 -m lab.held examples/lite-combined-touch.log.gz --compare
python3 -m lab.held examples/lite-combined-boundary.log.gz --compare
python3 -m lab.held examples/lite-combined-center.log.gz --compare
```
