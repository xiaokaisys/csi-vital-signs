# Validation

Protocol fixed before looking at results. I'd already changed the estimator twice to make a curve look the way I wanted, and both versions fell apart under a stricter test.

[中文](results-zh.md)

## Chain

CSI ratio `H0 / H1` between the two receive chains. Same oscillator, so the per-packet random phase offset is in numerator and denominator and cancels. Left with differential path phase.

30 Hz resample, Savitzky-Golay, bandpass, PCA across subcarriers, FFT. Nothing from a single subcarrier, some of them sit at a fade.

## Statistic and null

Peak over median of the band spectrum. Scale free, doesn't move when the signal level moves.

Null is a time shuffle, 1000 permutations. Reordering leaves the amplitude distribution untouched and removes temporal structure, which is the only thing being claimed.

Shuffled spectra are flat, so null peak/median lands around 5-10 for a few hundred bins. Threshold near 10.

## Six tests, Holm corrected

| id | capture | band | peak | SNR | null 95% | raw p | Holm p |
|---|---|---|---|---|---|---|---|
| C1 | breath2, known 9 /min | 0.10-0.50 Hz | 8.6 /min | 77.3 | 10.5 | 0.001 | 0.006 |
| C2 | hb4, breath hold | 0.10-0.50 Hz | 11.0 /min | 2.8 | 9.8 | 0.934 | 0.934 |
| H1 | hr2, after squats | 0.80-2.00 Hz | 83.8 bpm | 31.2 | 12.1 | 0.001 | 0.006 |
| S1 | hr2 first 80 s | 0.80-2.00 Hz | 84.0 bpm | 21.2 | 11.1 | 0.001 | 0.006 |
| S2 | hr2 second 80 s | 0.80-2.00 Hz | 52.5 bpm | 14.5 | 11.1 | 0.010 | 0.030 |
| X | hb4, breath hold | 0.80-2.00 Hz | 66.9 bpm | 7.3 | 11.1 | 0.348 | 0.695 |

C1 first. A pipeline that finds nothing anywhere passes every null test, so the positive control has to work before the rest means anything. 77.3.

C2 is the breath-hold recording. No respiration in it, nothing reported.

H1 is the claim. 83.8 after 25 squats.

S1 is half the data, 84.0. S2 fails, and it should: the second half is recovery, rate falling from about 100 to 60. No single frequency in 80 s of that. The test assumes stationarity and there isn't any.

X fails. Weakest recording of the four, and C2 already showed it has no respiration in it either.

## Subcarrier groups

250 columns split ten ways, disjoint, same statistic, 300 permutations each.

```
0   83.5 bpm  SNR  6.3  p=0.884
1   84.9 bpm  SNR  9.5  p=0.176
2   84.6 bpm  SNR 33.0  p=0.003  *
3   83.8 bpm  SNR 30.0  p=0.003  *
4   90.2 bpm  SNR  8.2  p=0.455
5  101.4 bpm  SNR  8.3  p=0.399
6   78.6 bpm  SNR  5.5  p=0.953
7   86.4 bpm  SNR 12.0  p=0.050  *
8   88.3 bpm  SNR  7.3  p=0.595
9   92.1 bpm  SNR  4.9  p=0.983
```

Three pass, all between 83.5 and 86.4. Binomial for 3 or more of 10 at 0.05 is 0.012. They aren't strictly independent, neighbouring subcarriers see most of the same channel, so treat that number as optimistic.

## The 62.7 that wasn't

An earlier version reported 62.7 bpm, sd 2.2 across these ten groups, and six antenna pairs within 0.4 bpm of each other. Wrong.

Anything that modulates the whole channel lands in every subcarrier with the same phase relationship. AGC behaviour, a scheduling period, slow impedance drift. Ten groups cut from that agree perfectly and carry nothing cardiac. Agreement says the component is common, not that it's physiological.

62.7 didn't survive the shuffle. 83.8 does, at 31 against a 95th percentile of 12, and it changes amplitude when the subject does something that should change heart rate.

Two days on the 62.7 version.

## Missing

A reference measurement.

Defensible: after exercise there's a periodic component at 83.8 bpm, it survives a test calibrated on a known signal, it repeats on half the recording and on subcarrier subsets.

Whether it's the cardiac cycle and how close to a real rate needs a watch or strap recorded at the same time. Never did. The number is consistent with a heart rate and uncalibrated against one, so the error is unknown rather than approximately known.
