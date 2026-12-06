# Validation

[中文](results-zh.md)

Plan was fixed before looking at results. Not out of principle, but because I had already changed the estimator twice to make a curve look like a heart rate, and both times the result vanished under a stricter test.

## Chain

CSI ratio between two receive chains, `H0 / H1`. Same oscillator on both, so the random per-packet phase offset sits in numerator and denominator and cancels. What's left is differential path phase.

Then 30 Hz resample, Savitzky-Golay, bandpass, PCA across subcarriers, FFT.

Nothing is estimated from one subcarrier. Individual subcarriers sit at different points of the multipath pattern and some of them are near a fade at any moment.

## Statistic

Peak over median of the power spectrum in the band. Scale free, so it doesn't move when the overall signal level moves, which it does between captures.

## Null

Time shuffle, 1000 permutations. Samples reordered, amplitude distribution untouched, temporal structure gone. Statistic recomputed each time.

This is the null to use because the alternative hypothesis is a statement about temporal structure. Nothing else in the data is being claimed.

A shuffle flattens the spectrum, so the null peak/median sits around 5 to 10 for a few hundred bins. That's why the threshold is near 10 and not near 2.

## Tests

Six, Holm corrected.

| id | capture | band | peak | SNR | null 95% | raw p | Holm p |
|---|---|---|---|---|---|---|---|
| C1 | breath2, known 9 /min | 0.10-0.50 Hz | 8.6 /min | 77.3 | 10.5 | 0.001 | 0.006 |
| C2 | hb4, breath hold | 0.10-0.50 Hz | 11.0 /min | 2.8 | 9.8 | 0.934 | 0.934 |
| H1 | hr2, after squats | 0.80-2.00 Hz | 83.8 bpm | 31.2 | 12.1 | 0.001 | 0.006 |
| S1 | hr2 first 80 s | 0.80-2.00 Hz | 84.0 bpm | 21.2 | 11.1 | 0.001 | 0.006 |
| S2 | hr2 second 80 s | 0.80-2.00 Hz | 52.5 bpm | 14.5 | 11.1 | 0.010 | 0.030 |
| X | hb4, breath hold | 0.80-2.00 Hz | 66.9 bpm | 7.3 | 11.1 | 0.348 | 0.695 |

C1 first. A pipeline that finds nothing anywhere passes every null test, so the positive control has to work before the rest counts. SNR 77 says it does.

C2 is hb4 recorded during a breath hold. No respiration in the recording, nothing reported. The pipeline doesn't hallucinate a peak wherever it's pointed.

H1 is the point. 83.8 bpm after 25 squats.

S1 is half the data, 84.0, one bin off H1. S2 doesn't replicate and the reason isn't the algorithm: the second half is recovery, rate falling from about 100 to 60, and there is no single frequency to find in 80 s of that. The test assumes stationarity. It doesn't hold there.

X is not significant. hb4 is the weakest recording of the set, C2 already showed it has no respiration in it, and 7.3 against a 11.1 threshold is what a recording with little periodic content looks like.

## Subcarrier replication

250 columns split into ten disjoint groups, same statistic, 300 permutations each.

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

Three significant, all inside 83.5-86.4. Binomial for three or more out of ten at 0.05 is 0.012. The frequency agreement is more convincing than the count, though the groups aren't strictly independent since adjacent subcarriers see most of the same channel.

## A false positive, and why it looked real

Earlier version reported 62.7 bpm with standard deviation 2.2 across these same ten groups, and six antenna pairs agreeing within 0.4 bpm. It was wrong.

Anything modulating the whole channel at once lands in every subcarrier with the same phase relationship. AGC behaviour, a periodic scheduling pattern, a slow impedance drift. Ten groups cut from that agree perfectly and contain nothing cardiac. Agreement across subcarriers says the component is common, not that it's physiological.

The thing that separates the two cases is the null. 62.7 did not survive it. 83.8 does, at 31 against a 95th percentile of 12, and its amplitude moves when the subject does something that should move heart rate.

Two days went into the 62.7 version. Worth reading before writing a detector that reports subcarrier consensus as evidence.

## Missing piece

A reference measurement.

The strongest defensible statement: after exercise there is a periodic component at 83.8 bpm in the CSI, it survives a test calibrated on a known signal, and it repeats across half the recording and across subcarrier subsets.

Whether that component is the cardiac cycle, and how close its frequency is to a real heart rate, needs a simultaneous watch or strap. Never recorded one. The number is consistent with a heart rate and is not calibrated against one, and the actual accuracy is unknown rather than approximately known.
