# CSI vitals with one Wi-Fi card

AX211 inside a KVM guest, phone as the access point. Respiration and heart rate read out of the channel state information. No SDR, no second radio.

[中文版](README.zh-CN.md)

## The short version

The card sits at `0000:00:14.3` and gets passed through to an Ubuntu 22.04 guest. Guest kernel has to be 6.5.0-15-generic, because that is the only version the PicoScenes driver package ships for and the driver is closed. The firmware has to be API 83 together with the PNVM matching it, and Ubuntu ships neither. Full sequence, plus the failure modes that don't announce themselves, in [docs/setup.md](docs/setup.md).

Traffic comes from a ping at 100 packets per second to an iPhone hotspot on 5745 MHz. That yields about 90 CSI frames per second, 1001 subcarriers, 4 streams.

## Respiration

Two recordings, same person, same link, different breathing rates.

| | peak | rate | peak/median |
|---|---|---|---|
| natural | 0.1502 Hz | 9.0 /min | 415 |
| paced, 4 s cycle | 0.2503 Hz | 15.0 /min | 233 |

The peak goes where the instruction went, and the leakage into the other rate is 23 to 59 times lower. Everything after this leans on it being right.

![respiration](figures/breath_compare.png)

## Heart rate

160 s recording. 60 s sitting, 25 squats, sit back down.

83.8 bpm, peak/median 31.2. Shuffle test p = 0.001, Holm over six tests p = 0.006.

The controls are the part that matters:

| control | SNR | p |
|---|---|---|
| respiration band, known 9 /min recording | 77.3 | 0.001 |
| respiration band, breath-hold recording | 2.8 | 0.93 |
| heart band, breath-hold recording | 7.3 | 0.35 |

First row has to pass or the test proves nothing. Second row is a recording where no respiration exists, and the test finds none. Third is the same band on a capture with less periodic content in it, and it also fails, which is consistent.

First 80 s alone give 84.0 bpm. Three of ten disjoint subcarrier groups pass on their own, all landing between 83.5 and 86.4.

![heart rate](figures/hr_final.png)

## Where it doesn't work

**Breath hold.** p = 0.35. A body in the path costs about 7 dB on this link and the resting rate is lower than the post-exercise one. That is enough to lose it.

**6 GHz.** Tuning to 5955 MHz works, `array_prepare_for_picoscenes` completes without error. But there is no 6E access point here and not a single frame was captured. I know the radio tunes there and nothing else.

**Subcarrier agreement.** Ten groups built from a common-mode artifact agree with each other exactly as well as ten groups built from a real signal. I lost a day to a 62.7 bpm result that turned out to be this. It's the middle section of [docs/results.md](docs/results.md) and probably the most useful thing in this repo.

## Layout

```
code/       acquisition helpers and analysis
figures/    result plots
data/       two small ambient captures, for making the parsers run
docs/       setup notes, and the validation write-up
```

`code/gexec.py` and `code/guest_pull.py` talk to the guest over the QEMU guest agent, so nothing needs installing inside it. `code/hr_paper.py` is the Sensors 2024 pipeline: CSI ratio, Savitzky-Golay, rotational projection, HSR/CME subcarrier selection. `code/paper_validation.py` runs the fixed protocol and prints the table above.

## Running it

KVM passthrough first, docs/setup.md, including the parts that fail silently.

Then in the guest, phone connected, ping running:

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

Pull the file out with `guest_pull.py`, then

```
python code/paper_validation.py
```

Parsed arrays get cached under `/mnt/vault/csi_cache` on first use.

## Caveats

No reference heart rate. 83.8 bpm is what you'd expect after 25 squats, but it was never checked against a watch or a strap, so "this is the cardiac cycle" is inference. The measurement error against a true rate is unknown.

One subject, one room, one link, one antenna pair. The multi-receiver setups that get 1 bpm numbers have hardware this doesn't.

The PicoScenes build currently in the apt repo is expired. It prints `Current build will expire in -286 days` and then refuses with `Current PicoScenes build is expired`. Logging still works. New installs land on an expired binary with nothing newer available.

## License

MIT for the code, CC BY 4.0 for the figures.
