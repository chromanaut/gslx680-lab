# Experiment index

[Lab overview](../../README.md) · [Offline replay](../replay.md) · [Reader setup](../reader.md) · [Controller reference](../../REVERSE_ENGINEERING.md)

Choose a procedure to run an experiment or open its findings to see what we measured.
The numbers match [FINDINGS.md](../../FINDINGS.md).

- **Scan engine** · [OEM startup](#oem-scans-and-register-setup) · [Buffers and cache](#scan-buffers-and-cache-behavior) · [Independent scans](#independent-scans-and-single-touch-coordinates) · [Startup timing](#startup-timing-and-calibration)
- **Reader behavior** · [Interrupts and wake](#report-timing-interrupts-and-wake) · [Lift recovery](#baseline-drift-startup-and-lift-recovery) · [Home](#home-and-the-bottom-bezel)
- **Multi-touch** · [Detection and noise](#two-finger-detection-noise-and-scan-timing) · [Finger IDs](#coordinates-and-finger-ids) · [Reports and gestures](#multi-touch-reports-and-gestures)

## Reader setup

Start with the counter test. Keep USB connected and skip the flash commands printed by ESP-IDF.
Only experiments 2–5, 7–15 and the optional OEM comparison in 22 need a local V1.1.7 backup.

| Procedure | Findings |
|---|---|
| [1. Test the connection with the SPARC counter](../reader.md#1-test-the-connection-with-the-sparc-counter) | [Independent execution](../../FINDINGS.md#1-independent-execution) |

## OEM scans and register setup

| Procedure | Findings |
|---|---|
| [2. Record and replay a touch session](startup.md#2-record-and-replay-a-touch-session) | [OEM acquisition](../../FINDINGS.md#2-oem-acquisition) |
| [3. Observe the scan engine after a software restart](startup.md#3-observe-the-scan-engine-after-a-software-restart) | [Can the scan engine keep running after software restart?](../../FINDINGS.md#3-can-the-scan-engine-keep-running-after-software-restart) |
| [4. Watch the scan buffers during OEM processing](startup.md#4-watch-the-scan-buffers-during-oem-processing) | [Which buffer changes during live acquisition?](../../FINDINGS.md#4-which-buffer-changes-during-live-acquisition) |
| [5. Compare scan registers before and after restart](startup.md#5-compare-scan-registers-before-and-after-restart) | [Which scan settings change after restart?](../../FINDINGS.md#5-which-scan-settings-change-after-restart) |
| [6. Set and restore scan registers](startup.md#6-set-and-restore-scan-registers) | [Can we set the scan registers without the OEM program?](../../FINDINGS.md#6-can-we-set-the-scan-registers-without-the-oem-program) |
| [7. Separate the last two startup writes](startup.md#7-separate-the-last-two-startup-writes) | [Which write advances the scan index?](../../FINDINGS.md#7-which-write-advances-the-scan-index) |

## Scan buffers and cache behavior

| Procedure | Findings |
|---|---|
| [8. Check what the CPU can see before the frame handler runs](buffers.md#8-check-what-the-cpu-can-see-before-the-frame-handler-runs) | [What does the ASI 2 write change?](../../FINDINGS.md#8-what-does-the-asi-2-write-change) |
| [9. Check whether the buffers keep updating](buffers.md#9-check-whether-the-buffers-keep-updating) | [Is one ASI 2 write enough?](../../FINDINGS.md#9-is-one-asi-2-write-enough) |
| [10. See which words change](buffers.md#10-see-which-words-change) | [Which words change?](../../FINDINGS.md#10-which-words-change) |
| [11. Test whether reading the counter changes the result](buffers.md#11-test-whether-reading-the-counter-changes-the-result) | [Does reading the counter change the result?](../../FINDINGS.md#11-does-reading-the-counter-change-the-result) |
| [12. Find the boundaries of the changing block](buffers.md#12-find-the-boundaries-of-the-changing-block) | [Where does the changing block move?](../../FINDINGS.md#12-where-does-the-changing-block-move) |
| [13. Check how often the same block changes](buffers.md#13-check-how-often-the-same-block-changes) | [How often do the same words change?](../../FINDINGS.md#13-how-often-do-the-same-words-change) |
| [14. Test whether ordinary reads can replace repeated ASI 2 writes](buffers.md#14-test-whether-ordinary-reads-can-replace-repeated-asi-2-writes) | [Can ordinary reads replace repeated ASI 2 writes?](../../FINDINGS.md#14-can-ordinary-reads-replace-repeated-asi-2-writes) |
| [15. Test whether the first ASI 2 write is needed](buffers.md#15-test-whether-the-first-asi-2-write-is-needed) | [Does the probe need the first ASI 2 write?](../../FINDINGS.md#15-does-the-probe-need-the-first-asi-2-write) |

## Independent scans and single-touch coordinates

| Procedure | Findings |
|---|---|
| [16. Capture raw scans without an OEM backup](coordinates.md#16-capture-raw-scans-without-an-oem-backup) | [Can we acquire scans without the OEM program?](../../FINDINGS.md#16-can-we-acquire-scans-without-the-oem-program) |
| [17. Check scan coverage](coordinates.md#17-check-scan-coverage) | [Which registers extend scan coverage?](../../FINDINGS.md#17-which-registers-extend-scan-coverage) |
| [18. Record touches without an OEM backup](coordinates.md#18-record-touches-without-an-oem-backup) | [Do independent scans follow a finger?](../../FINDINGS.md#18-do-independent-scans-follow-a-finger) |
| [19. Compare single-touch coordinates](coordinates.md#19-compare-single-touch-coordinates) | [How close are the estimates to OEM reports?](../../FINDINGS.md#19-how-close-are-the-estimates-to-oem-reports) |
| [20. Read coordinates from the controller](coordinates.md#20-read-coordinates-from-the-controller) | [Can the controller calculate touch coordinates?](../../FINDINGS.md#20-can-the-controller-calculate-touch-coordinates) |

## Report timing, interrupts and wake

| Procedure | Findings |
|---|---|
| [21. Measure compact report delivery](interrupts.md#21-measure-compact-report-delivery) | [How fast can the reader receive coordinates?](../../FINDINGS.md#21-how-fast-can-the-reader-receive-coordinates) |
| [22. Test the touch interrupt](interrupts.md#22-test-the-touch-interrupt) | [Can the controller signal a new report?](../../FINDINGS.md#22-can-the-controller-signal-a-new-report) |
| [23. Read on interrupt and recover a missed release](interrupts.md#23-read-on-interrupt-and-recover-a-missed-release) | [Can the reader stop polling while idle?](../../FINDINGS.md#23-can-the-reader-stop-polling-while-idle) |
| [24. Wake the reader from light sleep](interrupts.md#24-wake-the-reader-from-light-sleep) | [Can touch wake the reader from light sleep?](../../FINDINGS.md#24-can-touch-wake-the-reader-from-light-sleep) |
| [196. Check reader wake on battery](interrupts.md#196-check-reader-wake-on-battery) | [Does touch wake the marked A4 on battery?](../../FINDINGS.md#196-does-touch-wake-the-marked-a4-on-battery) |

## Baseline drift, startup and lift recovery

| Procedure | Findings |
|---|---|
| [25. Check the fixed baseline](recovery.md#25-check-the-fixed-baseline) | [Does the fixed baseline stay clear at idle?](../../FINDINGS.md#25-does-the-fixed-baseline-stay-clear-at-idle) |
| [26. Time controller startup](recovery.md#26-time-controller-startup) | [How long does controller startup take?](../../FINDINGS.md#26-how-long-does-controller-startup-take) |
| [27. Start with a finger on the screen](recovery.md#27-start-with-a-finger-on-the-screen) | [What happens with a finger down at startup?](../../FINDINGS.md#27-what-happens-with-a-finger-down-at-startup) |
| [28. Recover after lifting a finger held through startup](recovery.md#28-recover-after-lifting-a-finger-held-through-startup) | [Can the controller recover when the finger lifts?](../../FINDINGS.md#28-can-the-controller-recover-when-the-finger-lifts) |
| [29. Test quick retaps and long holds](recovery.md#29-test-quick-retaps-and-long-holds) | [When does lift recovery miss a tap?](../../FINDINGS.md#29-when-does-lift-recovery-miss-a-tap) |
| [30. Test six-scan lift recovery](recovery.md#30-test-six-scan-lift-recovery) | [Do six stable scans and a longer search prevent missed taps?](../../FINDINGS.md#30-do-six-stable-scans-and-a-longer-search-prevent-missed-taps) |
| [31. Test channels that settle one scan later](recovery.md#31-test-channels-that-settle-one-scan-later) | [Can a channel join the correction one scan later?](../../FINDINGS.md#31-can-a-channel-join-the-correction-one-scan-later) |
| [32. Test five-scan lift recovery](recovery.md#32-test-five-scan-lift-recovery) | [Does five-scan recovery catch quick retaps?](../../FINDINGS.md#32-does-five-scan-recovery-catch-quick-retaps) |

## Home and the bottom bezel

| Procedure | Findings |
|---|---|
| [33. Separate the A4 Home sensor from the bottom row](home.md#33-separate-the-a4-home-sensor-from-the-bottom-row) | [Does Home use the same channel on the A4 and Lite?](../../FINDINGS.md#33-does-home-use-the-same-channel-on-the-a4-and-lite) |
| [34. Report Home and the screen independently](home.md#34-report-home-and-the-screen-independently) | [Can the controller report Home and a screen point together?](../../FINDINGS.md#34-can-the-controller-report-home-and-a-screen-point-together) |
| [35. Distinguish Home presses from slides](home.md#35-distinguish-home-presses-from-slides) | [Can a reader distinguish Home presses from slides?](../../FINDINGS.md#35-can-a-reader-distinguish-home-presses-from-slides) |
| [36. Recover the bezel and screen after a held start](home.md#36-recover-the-bezel-and-screen-after-a-held-start) | [Does lift recovery work with independent Home reports?](../../FINDINGS.md#36-does-lift-recovery-work-with-independent-home-reports) |
| [37. Check the same recovery program on the Lite](home.md#37-check-the-same-recovery-program-on-the-lite) | [Does the Lite recover both regions?](../../FINDINGS.md#37-does-the-lite-recover-both-regions) |

## Two-finger detection, noise and scan timing

| Procedure | Findings |
|---|---|
| [38. Find two fingers on the screen](peaks.md#38-find-two-fingers-on-the-screen) | [Can the screen resolve two fingers?](../../FINDINGS.md#38-can-the-screen-resolve-two-fingers) |
| [39. Measure the idle cycle](peaks.md#39-measure-the-idle-cycle) | [Should we subtract the screen median?](../../FINDINGS.md#39-should-we-subtract-the-screen-median) |
| [40. Compare local noise correction](peaks.md#40-compare-local-noise-correction) | [Can local correction reduce noise?](../../FINDINGS.md#40-can-local-correction-reduce-noise) |
| [41. Check moving touches against known positions](peaks.md#41-check-moving-touches-against-known-positions) | [Does noise reduction improve position accuracy?](../../FINDINGS.md#41-does-noise-reduction-improve-position-accuracy) |
| [42. Measure the scan budget](peaks.md#42-measure-the-scan-budget) | [Do the two-contact calculations fit in one scan?](../../FINDINGS.md#42-do-the-two-contact-calculations-fit-in-one-scan) |
| [43. Find screen peaks on the controller](peaks.md#43-find-screen-peaks-on-the-controller) | [Can the controller find two peaks in a live scan?](../../FINDINGS.md#43-can-the-controller-find-two-peaks-in-a-live-scan) |
| [44. Check the heartbeat at a byte rollover](peaks.md#44-check-the-heartbeat-at-a-byte-rollover) | [Can one heartbeat read combine two scans?](../../FINDINGS.md#44-can-one-heartbeat-read-combine-two-scans) |

## Coordinates and finger IDs

| Procedure | Findings |
|---|---|
| [45. Follow two fingers through a change of strength](tracking.md#45-follow-two-fingers-through-a-change-of-strength) | [Can we keep finger IDs when the stronger contact changes?](../../FINDINGS.md#45-can-we-keep-finger-ids-when-the-stronger-contact-changes) |
| [46. Test crossings, merges and ambiguous lifts](tracking.md#46-test-crossings-merges-and-ambiguous-lifts) | [When do finger IDs become ambiguous?](../../FINDINGS.md#46-when-do-finger-ids-become-ambiguous) |
| [47. Verify both coordinates on the controller](tracking.md#47-verify-both-coordinates-on-the-controller) | [Can the controller calculate both screen coordinates?](../../FINDINGS.md#47-can-the-controller-calculate-both-screen-coordinates) |
| [48. Track finger IDs on the controller](tracking.md#48-track-finger-ids-on-the-controller) | [Can the controller keep finger IDs?](../../FINDINGS.md#48-can-the-controller-keep-finger-ids) |

## Multi-touch reports and gestures

| Procedure | Findings |
|---|---|
| [49. Read two fingers and Home in one burst](multi-touch.md#49-read-two-fingers-and-home-in-one-burst) | [Can one read carry two fingers and Home?](../../FINDINGS.md#49-can-one-read-carry-two-fingers-and-home) |
| [50. Time the combined touch program](multi-touch.md#50-time-the-combined-touch-program) | [Does the combined touch program fit in one scan?](../../FINDINGS.md#50-does-the-combined-touch-program-fit-in-one-scan) |
| [51. Follow live fingers and Home](multi-touch.md#51-follow-live-fingers-and-home) | [Do finger IDs survive live gestures?](../../FINDINGS.md#51-do-finger-ids-survive-live-gestures) |
| [52. Read multi-touch reports on interrupt](multi-touch.md#52-read-multi-touch-reports-on-interrupt) | [Can interrupts deliver multi-touch reports?](../../FINDINGS.md#52-can-interrupts-deliver-multi-touch-reports) |
| [53. Reset with a clear panel or a finger held down](multi-touch.md#53-reset-with-a-clear-panel-or-a-finger-held-down) | [Does multi-touch survive a controller reset?](../../FINDINGS.md#53-does-multi-touch-survive-a-controller-reset) |
| [77. Compare one-scan and three-scan taps](multi-touch.md#77-compare-one-scan-and-three-scan-taps) | [Does one scan deliver a complete tap?](../../FINDINGS.md#77-does-one-scan-deliver-a-complete-tap) |
| [78. Check tap delivery on the marked A4](multi-touch.md#78-check-tap-delivery-on-the-marked-a4) | [Does the marked A4 deliver one-scan taps?](../../FINDINGS.md#78-does-the-marked-a4-deliver-one-scan-taps) |
| [190. Measure delivery across one clear scan](multi-touch.md#190-measure-delivery-across-one-clear-scan) | [Can a timeout catch a single clear scan?](../../FINDINGS.md#190-can-a-timeout-catch-a-single-clear-scan) |
| [191. Delay the release read](multi-touch.md#191-delay-the-release-read) | [How much delay hides a one-scan release?](../../FINDINGS.md#191-how-much-delay-hides-a-one-scan-release) |
| [192. Compare a 24 ms release timeout](multi-touch.md#192-compare-a-24-ms-release-timeout) | [Does a 24 ms timeout preserve the release?](../../FINDINGS.md#192-does-a-24-ms-timeout-preserve-the-release) |
| [193. Compare both release timeouts on the marked A4](multi-touch.md#193-compare-both-release-timeouts-on-the-marked-a4) | [Does the shorter wait also work on the marked A4?](../../FINDINGS.md#193-does-the-shorter-wait-also-work-on-the-marked-a4) |
| [194. Check release timing in the reader](multi-touch.md#194-check-release-timing-in-the-reader) | [Can the Lite still read both releases during page turns?](../../FINDINGS.md#194-can-the-lite-still-read-both-releases-during-page-turns) |
| [195. Repeat the reader test on the marked A4](multi-touch.md#195-repeat-the-reader-test-on-the-marked-a4) | [Does the marked A4 catch both releases under reader load?](../../FINDINGS.md#195-does-the-marked-a4-catch-both-releases-under-reader-load) |

## Startup timing and calibration

| Procedure | Findings |
|---|---|
| [54. Compare counter and report cadence](startup.md#54-compare-counter-and-report-cadence) | [How often does the OEM program report?](../../FINDINGS.md#54-how-often-does-the-oem-program-report) |
| [55. Replay short baselines](startup.md#55-replay-short-baselines) | [How short a baseline should we try?](../../FINDINGS.md#55-how-short-a-baseline-should-we-try) |
| [56. Test retaps after short calibration](startup.md#56-test-retaps-after-short-calibration) | [Do retaps survive short calibration?](../../FINDINGS.md#56-do-retaps-survive-short-calibration) |
| [57. Compare first and edge taps](startup.md#57-compare-first-and-edge-taps) | [Does short calibration preserve first and edge taps?](../../FINDINGS.md#57-does-short-calibration-preserve-first-and-edge-taps) |
| [58. Model taps during calibration](startup.md#58-model-taps-during-calibration) | [Can one early tap affect the next?](../../FINDINGS.md#58-can-one-early-tap-affect-the-next) |
| [59. Test calibration overlap on the controller](startup.md#59-test-calibration-overlap-on-the-controller) | [Can a single pulse produce two presses?](../../FINDINGS.md#59-can-a-single-pulse-produce-two-presses) |
| [60. Compare paired samples with the ordinary mean](startup.md#60-compare-paired-samples-with-the-ordinary-mean) | [Can paired samples prevent split taps?](../../FINDINGS.md#60-can-paired-samples-prevent-split-taps) |
| [61. Extend a touch through calibration](startup.md#61-extend-a-touch-through-calibration) | [How long can a touch overlap calibration?](../../FINDINGS.md#61-how-long-can-a-touch-overlap-calibration) |
| [62. Test second-lowest calibration with real touches](startup.md#62-test-second-lowest-calibration-with-real-touches) | [Does second-lowest calibration survive real starts?](../../FINDINGS.md#62-does-second-lowest-calibration-survive-real-starts) |
| [63. Retap after second-lowest calibration](startup.md#63-retap-after-second-lowest-calibration) | [Does second-lowest calibration preserve quick retaps?](../../FINDINGS.md#63-does-second-lowest-calibration-preserve-quick-retaps) |
| [64. Replay lift recovery](startup.md#64-replay-lift-recovery) | [Can nearby electrodes help recover a split hold?](../../FINDINGS.md#64-can-nearby-electrodes-help-recover-a-split-hold) |
| [65. Retry after a retap](startup.md#65-retry-after-a-retap) | [Can a second check reject a rebound?](../../FINDINGS.md#65-can-a-second-check-reject-a-rebound) |
| [66. Test neighbor support](startup.md#66-test-neighbor-support) | [Can two neighbors distinguish a light touch from a rebound?](../../FINDINGS.md#66-can-two-neighbors-distinguish-a-light-touch-from-a-rebound) |
| [67. Record the neighborhood after a retap](startup.md#67-record-the-neighborhood-after-a-retap) | [What do the eight neighbors see after a retap?](../../FINDINGS.md#67-what-do-the-eight-neighbors-see-after-a-retap) |
| [68. Follow the starting touch](startup.md#68-follow-the-starting-touch) | [Can the recorder follow a held touch?](../../FINDINGS.md#68-can-the-recorder-follow-a-held-touch) |
| [69. Replay the five-scan gap](startup.md#69-replay-the-five-scan-gap) | [Can five clear scans be enough for a retap?](../../FINDINGS.md#69-can-five-clear-scans-be-enough-for-a-retap) |
| [70. Confirm a provisional correction](startup.md#70-confirm-a-provisional-correction) | [Can the return confirm an early correction?](../../FINDINGS.md#70-can-the-return-confirm-an-early-correction) |
| [71. Time the returning signal](startup.md#71-time-the-returning-signal) | [Can timing separate a returning finger from a rebound?](../../FINDINGS.md#71-can-timing-separate-a-returning-finger-from-a-rebound) |
| [72. Measure local rises at idle](startup.md#72-measure-local-rises-at-idle) | [How often do nearby electrodes rise together at idle?](../../FINDINGS.md#72-how-often-do-nearby-electrodes-rise-together-at-idle) |
| [73. Hide one row of neighbors](startup.md#73-hide-one-row-of-neighbors) | [Can missing neighbors make a real tap disappear in replay?](../../FINDINGS.md#73-can-missing-neighbors-make-a-real-tap-disappear-in-replay) |
| [74. Shorten centered retaps](startup.md#74-shorten-centered-retaps) | [What if a centered retap returns sooner?](../../FINDINGS.md#74-what-if-a-centered-retap-returns-sooner) |
| [75. Measure centered retaps](startup.md#75-measure-centered-retaps) | [What did the A4 report on real short retaps?](../../FINDINGS.md#75-what-did-the-a4-report-on-real-short-retaps) |
| [76. Separate onset and continuation](startup.md#76-separate-onset-and-continuation) | [Can we relax the rebound check after a tap starts?](../../FINDINGS.md#76-can-we-relax-the-rebound-check-after-a-tap-starts) |
| [79. Compare neighbor rises at onset](startup.md#79-compare-neighbor-rises-at-onset) | [Can the size of a neighboring rise rule out a false press?](../../FINDINGS.md#79-can-the-size-of-a-neighboring-rise-rule-out-a-false-press) |
| [80. Wait one scan on ambiguous presses](startup.md#80-wait-one-scan-on-ambiguous-presses) | [Can one more scan confirm an ambiguous tap?](../../FINDINGS.md#80-can-one-more-scan-confirm-an-ambiguous-tap) |
| [81. Isolate the four-scan gap](startup.md#81-isolate-the-four-scan-gap) | [Why did the four-scan retap disappear?](../../FINDINGS.md#81-why-did-the-four-scan-retap-disappear) |
| [82. Measure the first scan after a proposal](startup.md#82-measure-the-first-scan-after-a-proposal) | [How large are the first rises after lift?](../../FINDINGS.md#82-how-large-are-the-first-rises-after-lift) |
| [83. Hold and lift without retapping](startup.md#83-hold-and-lift-without-retapping) | [Can a lift alone look like a retap?](../../FINDINGS.md#83-can-a-lift-alone-look-like-a-retap) |
| [84. Replay an early edge report](startup.md#84-replay-an-early-edge-report) | [Can an early edge report hide a later tap?](../../FINDINGS.md#84-can-an-early-edge-report-hide-a-later-tap) |
| [85. Pause recovery during contact](startup.md#85-pause-recovery-during-contact) | [Can recovery resume after another contact?](../../FINDINGS.md#85-can-recovery-resume-after-another-contact) |
| [86. Exclude the area around a contact](startup.md#86-exclude-the-area-around-a-contact) | [Does distance protect recovery from a second touch?](../../FINDINGS.md#86-does-distance-protect-recovery-from-a-second-touch) |
| [87. Pair center retaps with a second contact](startup.md#87-pair-center-retaps-with-a-second-contact) | [Can a real bottom tap interfere with a center retap?](../../FINDINGS.md#87-can-a-real-bottom-tap-interfere-with-a-center-retap) |
| [88. Check neighbors after distant recovery](startup.md#88-check-neighbors-after-distant-recovery) | [Can neighboring sensors distinguish a retap from a rebound?](../../FINDINGS.md#88-can-neighboring-sensors-distinguish-a-retap-from-a-rebound) |
| [89. Lift after a bottom tap](startup.md#89-lift-after-a-bottom-tap) | [Does a bottom tap cause a false press after lift?](../../FINDINGS.md#89-does-a-bottom-tap-cause-a-false-press-after-lift) |
| [90. Record the full grid through lift](startup.md#90-record-the-full-grid-through-lift) | [Does distant recovery work across the full grid?](../../FINDINGS.md#90-does-distant-recovery-work-across-the-full-grid) |
| [91. Test distant recovery on the controller](startup.md#91-test-distant-recovery-on-the-controller) | [Does the SPARC implementation match distant recovery?](../../FINDINGS.md#91-does-the-sparc-implementation-match-distant-recovery) |
| [92. Move one reading before lift](startup.md#92-move-one-reading-before-lift) | [Can a nearby contact prevent recovery?](../../FINDINGS.md#92-can-a-nearby-contact-prevent-recovery) |
| [93. Check distant recovery on the Lite](startup.md#93-check-distant-recovery-on-the-lite) | [Can the Lite keep up with distant recovery?](../../FINDINGS.md#93-can-the-lite-keep-up-with-distant-recovery) |
| [94. Repeat the bottom tap with live recovery](startup.md#94-repeat-the-bottom-tap-with-live-recovery) | [Does the Lite recover real retaps after a bottom tap?](../../FINDINGS.md#94-does-the-lite-recover-real-retaps-after-a-bottom-tap) |
| [95. Subtract the screen median during recovery](startup.md#95-subtract-the-screen-median-during-recovery) | [Can median subtraction suppress extra reports during a hold?](../../FINDINGS.md#95-can-median-subtraction-suppress-extra-reports-during-a-hold) |
| [96. Vary one held finger before lift](startup.md#96-vary-one-held-finger-before-lift) | [Can a firmer hold or small slide hide the next tap?](../../FINDINGS.md#96-can-a-firmer-hold-or-small-slide-hide-the-next-tap) |
| [97. Check raw support for a restored retap](startup.md#97-check-raw-support-for-a-restored-retap) | [Can a raw neighbor confirm the missed retap?](../../FINDINGS.md#97-can-a-raw-neighbor-confirm-the-missed-retap) |
| [98. Compare neighbor rises with waiting](startup.md#98-compare-neighbor-rises-with-waiting) | [Can simultaneous rises confirm a retap on its first scan?](../../FINDINGS.md#98-can-simultaneous-rises-confirm-a-retap-on-its-first-scan) |
| [99. Check retaps against the last clear scan](startup.md#99-check-retaps-against-the-last-clear-scan) | [Can a retap end on time after a rebound?](../../FINDINGS.md#99-can-a-retap-end-on-time-after-a-rebound) |
| [100. Check Home and nearby contacts](startup.md#100-check-home-and-nearby-contacts) | [Can Home or a nearby contact still hide a retap?](../../FINDINGS.md#100-can-home-or-a-nearby-contact-still-hide-a-retap) |
| [101. Remove the raw neighbor cutoff](startup.md#101-remove-the-raw-neighbor-cutoff) | [Can simultaneous rises replace the raw neighbor cutoff?](../../FINDINGS.md#101-can-simultaneous-rises-replace-the-raw-neighbor-cutoff) |
| [102. Require a rise on an uncorrected neighbor](startup.md#102-require-a-rise-on-an-uncorrected-neighbor) | [Can a rise on an uncorrected neighbor reject rebounds?](../../FINDINGS.md#102-can-a-rise-on-an-uncorrected-neighbor-reject-rebounds) |
| [103. Retain the previous clear scan](startup.md#103-retain-the-previous-clear-scan) | [Can the previous clear scan save the next tap?](../../FINDINGS.md#103-can-the-previous-clear-scan-save-the-next-tap) |
| [104. Pause screen recovery during Home](startup.md#104-pause-screen-recovery-during-home) | [Can screen recovery resume after Home?](../../FINDINGS.md#104-can-screen-recovery-resume-after-home) |
| [105. Check a neighbor after Home](startup.md#105-check-a-neighbor-after-home) | [Can a neighbor reject rebounds after Home?](../../FINDINGS.md#105-can-a-neighbor-reject-rebounds-after-home) |
| [106. Retain the reference after a partial rise](startup.md#106-retain-the-reference-after-a-partial-rise) | [Can a partial rise preserve the next tap?](../../FINDINGS.md#106-can-a-partial-rise-preserve-the-next-tap) |
| [107. Check lifts without a retap](startup.md#107-check-lifts-without-a-retap) | [Can recovery report a touch when no retap follows?](../../FINDINGS.md#107-can-recovery-report-a-touch-when-no-retap-follows) |
| [108. Check distant recovery without Home](startup.md#108-check-distant-recovery-without-home) | [Can distant recovery require an uncorrected neighbor?](../../FINDINGS.md#108-can-distant-recovery-require-an-uncorrected-neighbor) |
| [109. Measure recorded rebounds](startup.md#109-measure-recorded-rebounds) | [Do real readings resemble the simulated rebounds?](../../FINDINGS.md#109-do-real-readings-resemble-the-simulated-rebounds) |
| [110. Recheck the four-scan gap](startup.md#110-recheck-the-four-scan-gap) | [Can four stable scans recover both centered taps?](../../FINDINGS.md#110-can-four-stable-scans-recover-both-centered-taps) |
| [111. Shorten Lite retap gaps](startup.md#111-shorten-lite-retap-gaps) | [Does the four-scan rule transfer to Lite taps?](../../FINDINGS.md#111-does-the-four-scan-rule-transfer-to-lite-taps) |
| [112. Pair center retaps on the marked A4](startup.md#112-pair-center-retaps-on-the-marked-a4) | [Can a bottom tap also interrupt recovery on the marked A4?](../../FINDINGS.md#112-can-a-bottom-tap-also-interrupt-recovery-on-the-marked-a4) |
| [113. Check second-lowest calibration on the Lite](startup.md#113-check-second-lowest-calibration-on-the-lite) | [Does second-lowest calibration work on the A4 Lite?](../../FINDINGS.md#113-does-second-lowest-calibration-work-on-the-a4-lite) |
| [114. Compare recovery combinations](startup.md#114-compare-recovery-combinations) | [Which recovery rules work together?](../../FINDINGS.md#114-which-recovery-rules-work-together) |
| [115. Test a rise below threshold](startup.md#115-test-a-rise-below-threshold) | [Can a rise below threshold recover the marked retap?](../../FINDINGS.md#115-can-a-rise-below-threshold-recover-the-marked-retap) |
| [116. Record gentle retaps on the marked A4](startup.md#116-record-gentle-retaps-on-the-marked-a4) | [Does the older reference help on fresh A4 retaps?](../../FINDINGS.md#116-does-the-older-reference-help-on-fresh-a4-retaps) |
| [117. Check neighbor support before retaining a partial rise](startup.md#117-check-neighbor-support-before-retaining-a-partial-rise) | [Can an uncorrected neighbor confirm a partial rise?](../../FINDINGS.md#117-can-an-uncorrected-neighbor-confirm-a-partial-rise) |
| [118. Test peak growth after a partial rise](startup.md#118-test-peak-growth-after-a-partial-rise) | [Does peak growth confirm a partial rise?](../../FINDINGS.md#118-does-peak-growth-confirm-a-partial-rise) |
| [119. Test neighbor growth after a partial rise](startup.md#119-test-neighbor-growth-after-a-partial-rise) | [Can rising neighbors confirm a retap when the peak falls?](../../FINDINGS.md#119-can-rising-neighbors-confirm-a-retap-when-the-peak-falls) |
| [120. Measure neighboring rises after real lifts](startup.md#120-measure-neighboring-rises-after-real-lifts) | [How often do neighbors rise together after real lifts?](../../FINDINGS.md#120-how-often-do-neighbors-rise-together-after-real-lifts) |
| [121. Repeat gentle retaps on the A4 Lite](startup.md#121-repeat-gentle-retaps-on-the-a4-lite) | [Do gentle Lite retaps need the partial retry?](../../FINDINGS.md#121-do-gentle-lite-retaps-need-the-partial-retry) |
| [122. Isolate the Guard correction paths](startup.md#122-isolate-the-guard-correction-paths) | [Does Guard need both correction paths?](../../FINDINGS.md#122-does-guard-need-both-correction-paths) |
| [123. Replay nearby recovery with one state](startup.md#123-replay-nearby-recovery-with-one-state) | [Can one recovery state reproduce the nearby path?](../../FINDINGS.md#123-can-one-recovery-state-reproduce-the-nearby-path) |
| [124. Check single recovery on the Lite](startup.md#124-check-single-recovery-on-the-lite) | [Can the controller pause and resume one recovery history?](../../FINDINGS.md#124-can-the-controller-pause-and-resume-one-recovery-history) |
| [125. Check the rise criteria on the controller](startup.md#125-check-the-rise-criteria-on-the-controller) | [Can the controller recover a retap using neighboring rises?](../../FINDINGS.md#125-can-the-controller-recover-a-retap-using-neighboring-rises) |
| [126. Replay complete scans through contact tracking](startup.md#126-replay-complete-scans-through-contact-tracking) | [Can a recovered tap introduce another finger?](../../FINDINGS.md#126-can-a-recovered-tap-introduce-another-finger) |
| [127. Compare support for weaker peaks](startup.md#127-compare-support-for-weaker-peaks) | [How should we check weaker peaks on recovered scans?](../../FINDINGS.md#127-how-should-we-check-weaker-peaks-on-recovered-scans) |
| [128. Check secondary peaks in QEMU](startup.md#128-check-secondary-peaks-in-qemu) | [Can the controller reject unsupported second fingers?](../../FINDINGS.md#128-can-the-controller-reject-unsupported-second-fingers) |
| [129. Time secondary peak checks](startup.md#129-time-secondary-peak-checks) | [Can we measure the time left after checking secondary peaks?](../../FINDINGS.md#129-can-we-measure-the-time-left-after-checking-secondary-peaks) |
| [130. Check live two-finger recovery](startup.md#130-check-live-two-finger-recovery) | [Can the Lite keep both fingers after a held start?](../../FINDINGS.md#130-can-the-lite-keep-both-fingers-after-a-held-start) |
| [131. Compare mixed raw and corrected contacts](startup.md#131-compare-mixed-raw-and-corrected-contacts) | [Can we recover a second finger beside a visible one?](../../FINDINGS.md#131-can-we-recover-a-second-finger-beside-a-visible-one) |
| [132. Replay fixed calibration errors through joins and lifts](startup.md#132-replay-fixed-calibration-errors-through-joins-and-lifts) | [Which finger keeps its ID when the other lands?](../../FINDINGS.md#132-which-finger-keeps-its-id-when-the-other-lands) |
| [133. Compare clear readings for a second finger](startup.md#133-compare-clear-readings-for-a-second-finger) | [Can an earlier clear reading recover the stationary finger?](../../FINDINGS.md#133-can-an-earlier-clear-reading-recover-the-stationary-finger) |
| [134. Follow a confirmed finger through weaker support](startup.md#134-follow-a-confirmed-finger-through-weaker-support) | [Can a confirmed finger survive a loss of neighbor support?](../../FINDINGS.md#134-can-a-confirmed-finger-survive-a-loss-of-neighbor-support) |
| [135. Transfer measured startup offsets](startup.md#135-transfer-measured-startup-offsets) | [Does continuity help with measured startup offsets?](../../FINDINGS.md#135-does-continuity-help-with-measured-startup-offsets) |
| [136. Record close and wide holds](startup.md#136-record-close-and-wide-holds) | [Do close fingers drop out at full scan rate?](../../FINDINGS.md#136-do-close-fingers-drop-out-at-full-scan-rate) |
| [137. Trace gentle center returns](startup.md#137-trace-gentle-center-returns) | [Why does the gentle center hold disappear in replay?](../../FINDINGS.md#137-why-does-the-gentle-center-hold-disappear-in-replay) |
| [138. Replay gentle taps at full scan rate](startup.md#138-replay-gentle-taps-at-full-scan-rate) | [Can a gentle tap disappear at full scan rate?](../../FINDINGS.md#138-can-a-gentle-tap-disappear-at-full-scan-rate) |
| [139. Check sustained center holds](startup.md#139-check-sustained-center-holds) | [Can a sustained hold end early in replay?](../../FINDINGS.md#139-can-a-sustained-hold-end-early-in-replay) |
| [139. Live hold comparison](startup.md#139-live-hold-comparison) | [What happened on the Lite?](../../FINDINGS.md#139-live-follow-up-on-the-a4-lite) |
| [140. Replay slow approaches](startup.md#140-replay-slow-approaches) | [Can a slow approach keep the last clear reading?](../../FINDINGS.md#140-can-a-slow-approach-keep-the-last-clear-reading) |
| [141. Check slow lifts on the Lite](startup.md#141-check-slow-lifts-on-the-lite) | [Does Bridge delay release?](../../FINDINGS.md#141-does-bridge-delay-release) |
| [142. Replay abrupt returns after a held start](startup.md#142-replay-abrupt-returns-after-a-held-start) | [Can an older reading recover the missed pair?](../../FINDINGS.md#142-can-an-older-reading-recover-the-missed-pair) |
| [143. Stress second contacts beside one finger](startup.md#143-stress-second-contacts-beside-one-finger) | [When does one finger look like two?](../../FINDINGS.md#143-when-does-one-finger-look-like-two) |
| [144. Confirm new second contacts](startup.md#144-confirm-new-second-contacts) | [What does one scan of confirmation cost?](../../FINDINGS.md#144-what-does-one-scan-of-confirmation-cost) |
| [145. Compare spatial support for a second finger](startup.md#145-compare-spatial-support-for-a-second-finger) | [Can spatial support recover a weakening second finger?](../../FINDINGS.md#145-can-spatial-support-recover-a-weakening-second-finger) |
| [146. Replay recorded noise beside a bottom hold](startup.md#146-replay-recorded-noise-beside-a-bottom-hold) | [Does recorded noise pass the second-finger check?](../../FINDINGS.md#146-does-recorded-noise-pass-the-second-finger-check) |
| [147. Separate lift correction from retap confirmation](startup.md#147-separate-lift-correction-from-retap-confirmation) | [Can better lift correction recover the missed A4 retaps?](../../FINDINGS.md#147-can-better-lift-correction-recover-the-missed-a4-retaps) |
| [148. Sweep the lift correction margin](startup.md#148-sweep-the-lift-correction-margin) | [How much lift margin can interrupted starts retain?](../../FINDINGS.md#148-how-much-lift-margin-can-interrupted-starts-retain) |
| [149. Delay the stronger lift correction](startup.md#149-delay-the-stronger-lift-correction) | [Does waiting prevent a persistent false touch?](../../FINDINGS.md#149-does-waiting-prevent-a-persistent-false-touch) |
| [150. Check a rising neighbor against startup](startup.md#150-check-a-rising-neighbor-against-startup) | [Can a rising neighbor distinguish a retap from a return to zero?](../../FINDINGS.md#150-can-a-rising-neighbor-distinguish-a-retap-from-a-return-to-zero) |
| [151. Check the baseline when a finger appears](startup.md#151-check-the-baseline-when-a-finger-appears) | [Can we check the startup baseline only on the first report?](../../FINDINGS.md#151-can-we-check-the-startup-baseline-only-on-the-first-report) |
| [152. Compare negative drops with recorded starts](startup.md#152-compare-negative-drops-with-recorded-starts) | [Do the constructed drops resemble idle noise?](../../FINDINGS.md#152-do-the-constructed-drops-resemble-idle-noise) |
| [153. Audit active contacts after lift](startup.md#153-audit-active-contacts-after-lift) | [Does the smaller lift margin preserve active contacts?](../../FINDINGS.md#153-does-the-smaller-lift-margin-preserve-active-contacts) |
| [154. Check the paused lift correction in SPARC](startup.md#154-check-the-paused-lift-correction-in-sparc) | [Does the controller reproduce the smaller lift margin?](../../FINDINGS.md#154-does-the-controller-reproduce-the-smaller-lift-margin) |
| [155. Time the paused lift search](startup.md#155-time-the-paused-lift-search) | [Does the paused lift search fit in one scan?](../../FINDINGS.md#155-does-the-paused-lift-search-fit-in-one-scan) |
| [156. Check live returns on the marked A4](startup.md#156-check-live-returns-on-the-marked-a4) | [Can the marked A4 recover a gentle return after an interruption?](../../FINDINGS.md#156-can-the-marked-a4-recover-a-gentle-return-after-an-interruption) |
| [157. Vary the age of the clear reference](startup.md#157-vary-the-age-of-the-clear-reference) | [How long must the clear reference survive?](../../FINDINGS.md#157-how-long-must-the-clear-reference-survive) |
| [158. Combine quiet readings before a return](startup.md#158-combine-quiet-readings-before-a-return) | [Does combining quiet readings make recovery less sensitive to timing?](../../FINDINGS.md#158-does-combining-quiet-readings-make-recovery-less-sensitive-to-timing) |
| [159. Retry a quiet reference after a brief contact](startup.md#159-retry-a-quiet-reference-after-a-brief-contact) | [Can we retry a brief contact without reporting two presses?](../../FINDINGS.md#159-can-we-retry-a-brief-contact-without-reporting-two-presses) |
| [160. Audit short taps under confirmation](startup.md#160-audit-short-taps-under-confirmation) | [Does confirmation lose recorded short taps?](../../FINDINGS.md#160-does-confirmation-lose-recorded-short-taps) |
| [161. Compare the cost of saved references](startup.md#161-compare-the-cost-of-saved-references) | [Can two quiet readings replace the median?](../../FINDINGS.md#161-can-two-quiet-readings-replace-the-median) |
| [162. Check quiet snapshots in SPARC](startup.md#162-check-quiet-snapshots-in-sparc) | [Can the controller save the right quiet grids?](../../FINDINGS.md#162-can-the-controller-save-the-right-quiet-grids) |
| [163. Time quiet snapshots on the Lite](startup.md#163-time-quiet-snapshots-on-the-lite) | [Do quiet snapshots fit between scans on the Lite?](../../FINDINGS.md#163-do-quiet-snapshots-fit-between-scans-on-the-lite) |
| [164. Check support from the older grid](startup.md#164-check-support-from-the-older-grid) | [When does an older grid support a missed touch?](../../FINDINGS.md#164-when-does-an-older-grid-support-a-missed-touch) |
| [165. Check the eight-scan Wait rule](startup.md#165-check-the-eight-scan-wait-rule) | [Does waiting preserve a slow touch on the controller?](../../FINDINGS.md#165-does-waiting-preserve-a-slow-touch-on-the-controller) |
| [166. Check confirmed retry and time it on the Lite](startup.md#166-check-confirmed-retry-and-time-it-on-the-lite) | [Can a retry recover a gentle hold without an extra press?](../../FINDINGS.md#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press) |
| [167. Check confirmed retry on live input](startup.md#167-check-confirmed-retry-on-live-input) | [Does confirmed retry match live input on the Lite?](../../FINDINGS.md#167-does-confirmed-retry-match-live-input-on-the-lite) |
| [168. Separate the neighbor tests for new and continuing touches](startup.md#168-separate-the-neighbor-tests-for-new-and-continuing-touches) | [Should the neighbor test change after first contact?](../../FINDINGS.md#168-should-the-neighbor-test-change-after-first-contact) |
| [169. Compare missed touches with partial rebounds](startup.md#169-compare-missed-touches-with-partial-rebounds) | [Can a single scan distinguish a tap from a rebound?](../../FINDINGS.md#169-can-a-single-scan-distinguish-a-tap-from-a-rebound) |
| [170. Repeat the weak neighbor check](startup.md#170-repeat-the-weak-neighbor-check) | [Can two weak scans confirm a tap?](../../FINDINGS.md#170-can-two-weak-scans-confirm-a-tap) |
| [171. Wait one scan for full neighbor support](startup.md#171-wait-one-scan-for-full-neighbor-support) | [Does waiting for a full rise recover the tap safely?](../../FINDINGS.md#171-does-waiting-for-a-full-rise-recover-the-tap-safely) |
| [172. Compare recovery on identical recordings](startup.md#172-compare-recovery-on-identical-recordings) | [What does confirmed retry improve after a held start?](../../FINDINGS.md#172-what-does-confirmed-retry-improve-after-a-held-start) |
| [173. Check a corrected point beside a raw point](startup.md#173-check-a-corrected-point-beside-a-raw-point) | [Can Wide recover the missing second finger?](../../FINDINGS.md#173-can-wide-recover-the-missing-second-finger) |
| [174. Hold a separate reference for the second point](startup.md#174-hold-a-separate-reference-for-the-second-point) | [Can a separate reference recover both missed joins?](../../FINDINGS.md#174-can-a-separate-reference-recover-both-missed-joins) |
| [175. Compare neighbor support before and during a join](startup.md#175-compare-neighbor-support-before-and-during-a-join) | [Does earlier neighbor support distinguish a hidden finger from noise?](../../FINDINGS.md#175-does-earlier-neighbor-support-distinguish-a-hidden-finger-from-noise) |
| [176. Check the shape of a first touch](startup.md#176-check-the-shape-of-a-first-touch) | [Can a flat peak identify a false first touch?](../../FINDINGS.md#176-can-a-flat-peak-identify-a-false-first-touch) |
| [177. Measure quiet readings after a lift](startup.md#177-measure-quiet-readings-after-a-lift) | [Does the panel report a new touch after a lift?](../../FINDINGS.md#177-does-the-panel-report-a-new-touch-after-a-lift) |
| [178. Repeat gentle and normal holds on the Lite](startup.md#178-repeat-gentle-and-normal-holds-on-the-lite) | [Does a gentle hold split again on the Lite?](../../FINDINGS.md#178-does-a-gentle-hold-split-again-on-the-lite) |
| [179. Test abrupt returns against the saved grid](startup.md#179-test-abrupt-returns-against-the-saved-grid) | [Can the saved quiet grid recover an abrupt hold?](../../FINDINGS.md#179-can-the-saved-quiet-grid-recover-an-abrupt-hold) |
| [180. Compare reader gestures after held starts](startup.md#180-compare-reader-gestures-after-held-starts) | [Which recovery rule should the reader try?](../../FINDINGS.md#180-which-recovery-rule-should-the-reader-try) |
| [181. Run the packed reader candidate in QEMU](startup.md#181-run-the-packed-reader-candidate-in-qemu) | [Does the packed reader candidate match replay?](../../FINDINGS.md#181-does-the-packed-reader-candidate-match-replay) |
| [182. Run the reader candidate on the Lite](startup.md#182-run-the-reader-candidate-on-the-lite) | [Does the reader candidate work on the A4 Lite?](../../FINDINGS.md#182-does-the-reader-candidate-work-on-the-a4-lite) |
| [183. Repeat the reader check on the marked A4](startup.md#183-repeat-the-reader-check-on-the-marked-a4) | [Does the marked A4 match the Lite?](../../FINDINGS.md#183-does-the-marked-a4-match-the-lite) |
| [184. Measure swipe continuity on the Lite](tracking.md#184-measure-swipe-continuity-on-the-lite) | [Do swipes split on the A4 Lite?](../../FINDINGS.md#184-do-swipes-split-on-the-a4-lite) |
| [185. Record downward swipes across the full grid](tracking.md#185-record-downward-swipes-across-the-full-grid) | [Why do downward swipes split on the marked A4?](../../FINDINGS.md#185-why-do-downward-swipes-split-on-the-marked-a4) |
| [186. Replay swipe continuation against lifts and retaps](tracking.md#186-replay-swipe-continuation-against-lifts-and-retaps) | [Can motion keep swipes continuous without joining taps?](../../FINDINGS.md#186-can-motion-keep-swipes-continuous-without-joining-taps) |
| [187. Test continuation on new swipes and immediate taps](tracking.md#187-test-continuation-on-new-swipes-and-immediate-taps) | [Can a swipe swallow the next tap?](../../FINDINGS.md#187-can-a-swipe-swallow-the-next-tap) |
| [188. Check the return from weak to strong contact](tracking.md#188-check-the-return-from-weak-to-strong-contact) | [Can a strong return distinguish a tap from a swipe?](../../FINDINGS.md#188-can-a-strong-return-distinguish-a-tap-from-a-swipe) |
| [189. Test release delivery between a swipe and a tap](tracking.md#189-test-release-delivery-between-a-swipe-and-a-tap) | [Can a release get lost between a swipe and a tap?](../../FINDINGS.md#189-can-a-release-get-lost-between-a-swipe-and-a-tap) |
| [197. Replay weak taps after downward swipes](tracking.md#197-replay-weak-taps-after-downward-swipes) | [Can neighboring electrodes distinguish a weak tap?](../../FINDINGS.md#197-can-neighboring-electrodes-distinguish-a-weak-tap) |
| [198. Compare tap onsets with swipe returns](tracking.md#198-compare-tap-onsets-with-swipe-returns) | [Can tighter limits preserve both taps and swipes?](../../FINDINGS.md#198-can-tighter-limits-preserve-both-taps-and-swipes) |
| [199. Test movement direction on weak returns](tracking.md#199-test-movement-direction-on-weak-returns) | [Can direction separate a tap from a continuing swipe?](../../FINDINGS.md#199-can-direction-separate-a-tap-from-a-continuing-swipe) |
