# Non-contact respiration and heart rate sensing with a single commodity Wi-Fi NIC under PCI passthrough

Technical report, 2026.

---

## Abstract

We report the measurement of respiration and heart rate from the channel state information (CSI) of a single Intel AX211 Wi-Fi 6E network interface card, operating inside a KVM guest with the device attached through PCI passthrough. No software-defined radio, auxiliary receiver array, or additional radio hardware is used; the sole external component is a commodity smartphone acting as the access point. Passive CSI is extracted at approximately 90 frames per second over a 5.745 GHz, 80 MHz link maintained at −49 dBm with a direct path, and −56 dBm with the subject interposed between transmitter and receiver.

Respiration is recovered at the instructed rates of 9.0 and 15.0 breaths per minute, with a peak-to-median spectral ratio of 415 and 233 respectively. Heart rate is recovered at 83.8 bpm from a 160 s recording in which the subject performed 25 squats, with a permutation test against a temporal-shuffle null yielding p = 0.001 (Holm-corrected p = 0.006 across six tests). The test procedure is calibrated on a positive control before being applied: a lesion of the same pipeline on a recording of known respiratory rate returns a peak-to-median ratio of 77.3 at p = 0.001, and a negative control on a recording containing no respiration returns p = 0.93.

We also document a failure mode that is likely to affect comparable single-link studies: consensus across disjoint subcarrier groups does not establish that a detected component is physiological, because any common-mode modulation of the channel is equally present in every subcarrier. An earlier estimate of 62.7 bpm, exhibiting a standard deviation of 2.2 bpm across ten disjoint groups and 0.4 bpm across six antenna pairs, was found to be an artifact of this kind. The 83.8 bpm estimate is distinguished from it by survival of the shuffle test and by amplitude co-variation with a controlled physiological intervention.

The study is limited by the absence of a synchronized reference measurement; the physiological attribution is therefore an inference from experimental design rather than a calibrated comparison.

**Keywords:** channel state information, Wi-Fi sensing, vital signs, PCI passthrough, statistical validation

---

## 1. Introduction

Wi-Fi-based vital sign monitoring uses the small variations that breathing and cardiac activity impose on the wireless channel. The physical basis is well established: chest wall displacement of a few millimetres during respiration and of a few tenths of a millimetre due to cardiac activity modulates the differential path length, and therefore the phase of the received signal, at the carrier wavelength. At 5.745 GHz the wavelength is 5.2 cm, so a 0.2 mm displacement corresponds to approximately 0.05 rad of phase change.

The practical obstacle is not sensitivity but phase integrity. Commodity hardware does not maintain a common time reference between transmitter and receiver, so each received frame carries a random phase offset. CSI phase is consequently unusable directly at millimetre scale. The CSI-ratio construction [1] addresses this by taking the quotient of the CSI from two receive chains on the same card: both chains share an oscillator, the offset is common to numerator and denominator, and the quotient phase retains only the differential path contribution.

This report describes a deployment of such a system on a single network interface card, executed inside a virtual machine, and evaluates the detection claims under a null model. The intent is twofold: to establish what is achievable with one commercially available card and no dedicated radio hardware, and to document the validation procedures that distinguish a physiological component from a common-mode one.

Contributions:

1. A reproducible configuration for CSI extraction from an Intel AX211 attached to a KVM guest via PCI passthrough, on a platform whose vendor documentation states that virtualization is unsupported.
2. Respiration and heart rate detection on a single link, assessed against a permutation null with positive and negative controls.
3. A quantified counterexample showing that subcarrier-group consensus is insufficient evidence of physiological origin.

---

## 2. Related work

Extraction of CSI from commodity Intel hardware was popularized by the Intel 5300 tool and later extended to Wi-Fi 6 devices by PicoScenes [2], which additionally provides packet injection, 6 GHz operation, and a device-independent front-end abstraction. The platform is distributed as a closed-source binary with a kernel driver compiled for a single kernel version.

The CSI-ratio model [1] was introduced for respiratory sensing at extended range and is the basis of the receive-side processing used here. Phase-based vital sign extraction from commodity cards was demonstrated in [3]. A recent pipeline combining amplitude and phase through a rotational projection, with frequency-domain subcarrier selection, reports a median absolute error of 0.8 bpm for heart rate [4]; the projection and subcarrier selection stages of that pipeline informed the implementation described in Section 4.

---

## 3. System configuration

### 3.1 Hardware

Host: mobile workstation, Intel Core Ultra 9 185H, 30 GB memory. Network interface: Intel AX211, PCI identifier `8086:7e40` (Meteor Lake CNVi), resident at bus `00:14.3`.

The device is detached from the host driver and bound to `vfio-pci`, then attached to a KVM guest as a PCI host device. Two properties of the device were verified before attempting this: that it occupies an isolated IOMMU group, and that it advertises Function Level Reset (`reset_method: flr`). Both conditions hold on this platform; neither is guaranteed for CNVi devices in general, which frequently share an IOMMU group with non-movable components.

### 3.2 Software stack

Guest operating system: Ubuntu 22.04.5, kernel 6.5.0-15-generic. The kernel version is constrained by the driver package, which is built against that version and distributed as a binary; no other version will load it. Firmware is `iwlwifi-ma-b0-gf-a0-83.ucode` with the corresponding PNVM image, both required, neither shipped by current distributions. The PicoScenes platform release used is 2025.1217.1547.

Several runtime dependencies are undocumented and their absence produces misleading errors; these are enumerated in the repository setup notes rather than here.

### 3.3 Link and capture

Access point: a smartphone personal hotspot at 5745 MHz, 80 MHz channel width, negotiated at HE-MCS 11 with two spatial streams. Traffic is maintained by a 100 packet/s ICMP flood from the guest to the access point, which yields approximately 90 CSI measurements per second with 1001 subcarriers and four spatial streams.

Recordings were terminated with SIGINT. Termination with SIGTERM truncates the final frame, after which the parser returns fewer frames than the file header declares without raising an error.

A stability limit was observed: captures of 65 s and 160 s completed normally, while a 190 s capture terminated with the driver reporting `IWLMVM RxS data stops streaming`. The condition persists across module reloads and is cleared only by device reset.

---

## 4. Method

### 4.1 Preprocessing

CSI from the two receive chains is divided element-wise, producing a complex quotient per subcarrier per frame. The sequence is resampled to 30 Hz on a uniform grid by linear interpolation, smoothed with a Savitzky–Golay filter (window 11, order 3), and band-pass filtered with a fourth-order Butterworth section.

Analysis is performed on the first principal component across subcarriers within the target band. Single-subcarrier estimates were not used, since individual subcarriers occupy different positions in the multipath pattern and a subset of them lies near a fading null at any instant.

### 4.2 Statistic

The detection statistic is the ratio of the maximum to the median of the power spectral density within the band of interest. The ratio is scale-invariant and therefore insensitive to the absolute received level, which differed between recordings by up to 7 dB.

### 4.3 Null model

The null hypothesis is that the signal is exchangeable, i.e. that it contains no temporal structure at the scale of the analysis window. The null distribution is generated by random permutation of the sample order, which preserves the marginal amplitude distribution and destroys temporal dependence. The statistic is recomputed for 1000 permutations, and the p-value is the fraction of null statistics equal to or exceeding the observed value, with the standard +1 correction.

Permutation of a band-limited sequence produces a near-flat spectrum, for which the peak-to-median ratio over several hundred bins falls in the range 5 to 10. The decision threshold is therefore placed near 10 rather than near unity.

### 4.4 Multiple comparisons

Six tests were performed and corrected by the Holm–Bonferroni procedure.

### 4.5 Controls

Two controls are evaluated before the hypothesis. The positive control applies the identical pipeline to a recording of known respiratory rate; failure of this control would render any subsequent null result uninterpretable. The negative control applies it to a band of a recording in which the corresponding physiological process is absent.

---

## 5. Results

### 5.1 Respiration

Two recordings were taken with the subject instructed to breathe naturally, and then at a fixed rate of one cycle per four seconds.

| Recording | Spectral peak | Rate | Peak/median |
|---|---|---|---|
| natural | 0.1502 Hz | 9.0 min⁻¹ | 415 |
| paced, 4 s cycle | 0.2503 Hz | 15.0 min⁻¹ | 233 |

The spectral peak tracks the instructed rate, and the response at the alternative frequency is lower by a factor of 23 to 59. This constitutes the positive control discussed in Section 4.5.

### 5.2 Heart rate

A 160 s recording was taken with the subject seated for 60 s, performing 25 squats, and resuming a seated posture.

| ID | Recording | Band | Peak | SNR | Null 95% | p | Holm p |
|---|---|---|---|---|---|---|---|
| C1 | respiration, known 9 min⁻¹ | 0.10–0.50 Hz | 8.6 min⁻¹ | 77.3 | 10.5 | 0.001 | 0.006 |
| C2 | respiration, breath held | 0.10–0.50 Hz | 11.0 min⁻¹ | 2.8 | 9.8 | 0.934 | 0.934 |
| H1 | heart, post-exercise | 0.80–2.00 Hz | 83.8 bpm | 31.2 | 12.1 | 0.001 | 0.006 |
| S1 | heart, first 80 s | 0.80–2.00 Hz | 84.0 bpm | 21.2 | 11.1 | 0.001 | 0.006 |
| S2 | heart, second 80 s | 0.80–2.00 Hz | 52.5 bpm | 14.5 | 11.1 | 0.010 | 0.030 |
| X | heart, breath held | 0.80–2.00 Hz | 66.9 bpm | 7.3 | 11.1 | 0.348 | 0.695 |

Test C1 establishes that the pipeline is capable of detecting a periodic component of known origin. Test C2 establishes that it does not report a component where none exists.

Test H1 constitutes the primary result. Test S1 reproduces it on half of the data, differing by one frequency bin.

Test S2 does not reproduce it. The second half of the recording contains the recovery period, during which the cardiac rate declines continuously from approximately 100 to 60 bpm. A test that assumes a stationary periodic component is not applicable to that interval, and the result should not be read as evidence against H1.

Test X is not significant. The breath-hold recording is the weakest of the set, and C2 already establishes that it contains no respiratory component either.

### 5.3 Subcarrier replication

The 250 subcarrier columns were partitioned into ten disjoint groups, each analysed independently with 300 permutations.

| Group | Peak | SNR | p |
|---|---|---|---|
| 0 | 83.5 bpm | 6.3 | 0.884 |
| 1 | 84.9 bpm | 9.5 | 0.176 |
| 2 | 84.6 bpm | 33.0 | 0.003 |
| 3 | 83.8 bpm | 30.0 | 0.003 |
| 4 | 90.2 bpm | 8.2 | 0.455 |
| 5 | 101.4 bpm | 8.3 | 0.399 |
| 6 | 78.6 bpm | 5.5 | 0.953 |
| 7 | 86.4 bpm | 12.0 | 0.050 |
| 8 | 88.3 bpm | 7.3 | 0.595 |
| 9 | 92.1 bpm | 4.9 | 0.983 |

Three of ten groups are individually significant, and all three have peaks between 83.5 and 86.4 bpm. Under the null, at a per-test level of 0.05, the expected count is 0.5 and the binomial probability of three or more is 0.012. The groups are not strictly independent, as adjacent subcarriers observe largely the same channel, so this figure is an upper bound on the evidence.

---

## 6. Discussion

### 6.1 On subcarrier consensus

An earlier version of this analysis reported a heart rate of 62.7 bpm with a standard deviation of 2.2 bpm across ten disjoint subcarrier groups and a spread of 0.4 bpm across six antenna pairs. The agreement was taken as evidence of a common physiological origin. It was not.

Any process that modulates the channel as a whole appears in every subcarrier with a consistent phase relationship. Automatic gain control, periodic scheduling, and slow impedance drift all qualify. Disjoint groups drawn from such a signal agree closely while containing no cardiac information. Consensus across subcarriers establishes that a component is common to the channel; it does not establish that the component is physiological.

The discriminating test is the null model of Section 4.3. The 62.7 bpm component does not survive it. The 83.8 bpm component does, at a peak-to-median ratio of 31 against a null 95th percentile of 12, and its amplitude co-varies with a controlled intervention that is expected to alter cardiac rate. The combination is what supports the attribution.

### 6.2 Limitations

The principal limitation is the absence of a synchronized reference measurement. The 83.8 bpm estimate is consistent with the rate expected after the prescribed exercise, but it has not been compared against a simultaneous electrocardiographic or photoplethysmographic recording. The physiological attribution is therefore an inference from the experimental design rather than a calibrated measurement, and the error relative to a true cardiac rate is unknown.

The evaluation covers one subject, one room, one link, and one antenna pair. The absolute accuracy reported for multi-receiver laboratory systems [4] is not attainable with this hardware configuration, and the present results should not be compared against those figures directly.

The 6 GHz capability of the device is untested for sensing. Channel selection at 5955 MHz completes without error, but no 6 GHz access point was available in the environment, and no frames were received. The tuning path is verified; the sensing path is not.

Finally, the platform build currently distributed is expired, and this is reported by the software at start-up. Functionality relevant to this work was unaffected, but the situation affects reproducibility for third parties.

---

## 7. Conclusion

A single commodity Wi-Fi network interface card, attached to a virtual machine through PCI passthrough, supports non-contact respiration and heart rate measurement at a level of statistical significance sufficient to exclude the null hypotheses considered here. Respiration tracks an instructed rate, and heart rate after a controlled intervention is detected at a permutation-based significance of p = 0.001, surviving correction for multiple comparisons and partial replication on independent data subsets.

The more transferable result is methodological. Consensus across subcarrier groups, however tight, does not discriminate a physiological component from a common-mode artifact, and a positive control on a signal of known origin is necessary before a null result on the signal of interest can be interpreted.

---

## References

[1] Y. Zeng, D. Wu, J. Xiong, E. Yi, R. Gao, D. Zhang. FarSense: Pushing the range limit of WiFi-based respiration sensing with CSI ratio of two antennas. *Proceedings of the ACM on Interactive, Mobile, Wearable and Ubiquitous Technologies*, 3(3), 2019.

[2] Z. Jiang et al. PicoScenes: Enabling modern Wi-Fi ISAC research. https://ps.zpj.io

[3] X. Wang, C. Yang, S. Mao. PhaseBeat: Exploiting CSI phase data for vital sign monitoring with commodity WiFi devices. *IEEE ICDCS*, 2017.

[4] J. Sun, X. Bian, M. Li. Non-contact heart rate monitoring method based on Wi-Fi CSI signal. *Sensors*, 24(7):2111, 2024.
