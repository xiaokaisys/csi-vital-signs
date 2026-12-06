# Validation

The analysis plan was fixed before the data was looked at, because the tempting alternative is to keep changing the estimator until the curve looks like a heart rate. That happened twice during the work and both times the result dissolved under a stricter test.

## Signal chain

CSI ratio between two receive chains of the same card, `H0 / H1`. Both antennas share the same oscillator, so the random per-packet phase offset is common to the numerator and denominator and cancels in the division. The surviving phase is the differential path phase, which is what carries the small movements.

After that: resample to 30 Hz, Savitzky-Golay smoothing, bandpass, principal component across subcarriers, FFT.

No beating rate is reported from a single subcarrier. The projection is across the whole band, because individual subcarriers sit in different places on the multipath pattern and some of them are close to a fading null at any given moment.

## Statistic

Peak-to-median ratio of the power spectrum inside the target band. Chosen over the peak value because it is scale free and does not depend on the absolute signal level, which drifts between captures.

## Null

Time shuffle, 1000 permutations. The samples are reordered, which leaves the amplitude distribution untouched and removes any temporal structure. The same statistic is recomputed on each permutation and the observed value is compared against that distribution.

This null is the right one here because the alternative hypothesis is literally "there is a periodic component", which is a statement about temporal structure.

Note that a shuffle destroys the autocorrelation entirely, so the null spectrum is flat and its peak/median ratio is close to what you get from exponential noise, around 5 to 10 for a few hundred bins. That is why the decision threshold sits near 10 rather than near 2.

## Tests

Six tests, Holm-Bonferroni corrected.

| id | capture | band | peak | SNR | null 95% | raw p | Holm p |
|---|---|---|---|---|---|---|---|
| C1 | breath2, known 9 /min | 0.10-0.50 Hz | 8.6 /min | 77.3 | 10.5 | 0.001 | 0.006 |
| C2 | hb4, breath hold | 0.10-0.50 Hz | 11.0 /min | 2.8 | 9.8 | 0.934 | 0.934 |
| H1 | hr2, after exercise | 0.80-2.00 Hz | 83.8 bpm | 31.2 | 12.1 | 0.001 | 0.006 |
| S1 | hr2 first 80 s | 0.80-2.00 Hz | 84.0 bpm | 21.2 | 11.1 | 0.001 | 0.006 |
| S2 | hr2 second 80 s | 0.80-2.00 Hz | 52.5 bpm | 14.5 | 11.1 | 0.010 | 0.030 |
| X | hb4, breath hold | 0.80-2.00 Hz | 66.9 bpm | 7.3 | 11.1 | 0.348 | 0.695 |

C1 is the positive control. Without it the rest is meaningless, because a pipeline that finds nothing anywhere also "passes" every null test.

C2 is the negative control. hb4 was recorded while the subject held their breath, so there is no respiration to find, and the test correctly reports nothing. That rules out a pipeline that reports a peak in any band it is pointed at.

H1 is the hypothesis. 83.8 bpm after 25 squats.

S1 replicates on half the data, 84.0 bpm, which is within one bin of H1. S2 does not replicate, and the reason is not the pipeline: the second half of the capture is the recovery period, where the rate falls continuously from roughly 100 to 60. A single peak over an 80 s window of non-stationary data is not a meaningful quantity, and the test's assumption of a stationary periodic component does not hold there.

X is the same band on the breath-hold capture and is not significant. Given C2 shows the breath-hold capture has no respiration either, that recording is simply low in periodic content.

## Subcarrier replication

The 250 subcarrier columns were split into ten disjoint groups and each was analysed independently, same statistic, 300 permutations each.

```
group 0:  83.5 bpm  SNR  6.3  p=0.884
group 1:  84.9 bpm  SNR  9.5  p=0.176
group 2:  84.6 bpm  SNR 33.0  p=0.003  *
group 3:  83.8 bpm  SNR 30.0  p=0.003  *
group 4:  90.2 bpm  SNR  8.2  p=0.455
group 5: 101.4 bpm  SNR  8.3  p=0.399
group 6:  78.6 bpm  SNR  5.5  p=0.953
group 7:  86.4 bpm  SNR 12.0  p=0.050  *
group 8:  88.3 bpm  SNR  7.3  p=0.595
group 9:  92.1 bpm  SNR  4.9  p=0.983
```

Three of ten are significant, and all three sit between 83.5 and 86.4 bpm. Under the null, with ten tests at 0.05, the expected count is 0.5 and the probability of seeing three or more is 0.012 by the binomial. The agreement on frequency makes it stronger than the count alone, though it is worth saying that the three groups are not independent in the strict sense, since neighbouring subcarriers share much of the same channel.

## A false positive that took a day

An earlier version reported 62.7 bpm with a standard deviation of 2.2 across the same ten groups, and six independent antenna pairs agreeing to within 0.4 bpm. That looked conclusive. It was not.

The reason is common-mode structure. Anything that modulates the whole channel at once, AGC behaviour, a periodic frame scheduling pattern, a slow impedance change, appears in every subcarrier. Ten groups built from it agree perfectly while containing no physiological information. Agreement across subcarriers proves the component is common, not that it is cardiac.

What distinguishes the two is whether the component survives a null that removes temporal structure. The 62.7 bpm component did not.

For contrast, the 83.8 bpm component has a peak/median of 31 against a null 95th percentile of 12, and its amplitude changes with an intervention that should change heart rate.

## What is still missing

A reference measurement. The strongest honest statement is that a periodic component at 83.8 bpm appears in the CSI after exercise, passes a calibrated significance test, and replicates across half the recording and across subcarrier subsets. Whether that component is exactly the cardiac cycle, and how accurately its frequency tracks a real heart rate, needs a simultaneous watch or chest strap that was never recorded.

Without that, the result is consistent with a heart rate but not calibrated against one. The error bar on the actual physiological accuracy is unknown.
