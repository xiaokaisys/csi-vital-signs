# CSI vitals, one Wi-Fi card

AX211 passed into a KVM guest. iPhone as the AP. Breathing and heart rate off the CSI. No SDR.

[中文](README.zh-CN.md)

## What it needs

- Guest kernel `6.5.0-15-generic`. Only version PicoScenes compiles its driver for. Closed, can't rebuild.
- Firmware API 83 plus the PNVM that goes with it. Ubuntu ships 89. Neither file is in any current distro, links in docs/setup.md.
- All eight `.ko` out of the driver deb. `iwlwifi.ko` alone leaves you with a bound card and no interface.

Rest of the setup, including the parts that fail without saying anything: [docs/setup.md](docs/setup.md).

## Breathing

Two takes, same link, ~90 CSI frames/s, 1001 subcarriers, 4 streams.

```
natural        0.1502 Hz   9.0 /min   peak/median 415
paced 4 s      0.2503 Hz  15.0 /min   peak/median 233
```

Peak moves with the instruction, leakage into the other rate 23-59x lower. ![breath](figures/breath_compare.png)

## Heart rate

160 s take. 60 s sitting, 25 squats, sit back down.

```
83.8 bpm   peak/median 31.2   shuffle p=0.001   Holm p=0.006
```

Same code, three controls:

```
resp band, 9/min take      SNR 77.3   p=0.001
resp band, breath hold     SNR  2.8   p=0.93
HR band,   breath hold     SNR  7.3   p=0.35
```

First 80 s alone give 84.0 bpm. Three of ten disjoint subcarrier groups pass on their own, all between 83.5 and 86.4. ![hr](figures/hr_final.png)

## Doesn't work

**Breath hold.** p=0.35. Body in the path costs about 7 dB on this link and the resting rate is lower. That's enough.

**6 GHz.** Tunes to 5955, `array_prepare_for_picoscenes` comes back clean. No 6E AP here, zero frames captured. Tuning verified, sensing not.

**Subcarrier agreement.** A common-mode artifact produces ten agreeing groups just as readily as a real signal does. Two days went into a 62.7 bpm number that was exactly this. Section in [docs/results.md](docs/results.md).

## Files

```
code/gexec.py, guest_pull.py   drive the guest over qemu-guest-agent
code/hr_paper.py               Sensors 2024 pipeline
code/paper_validation.py       fixed protocol, prints the tables
data/                          two small ambient captures
docs/                          setup + validation
```

## Running

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
python code/paper_validation.py
```

Parsed arrays cache to `/mnt/vault/csi_cache` on first use. Stop captures with SIGINT; SIGTERM truncates the file and the parser doesn't complain.

## Caveat

No reference heart rate. 83.8 bpm is what a post-squat rate should look like, never checked against a watch. Error is unknown, not "approximately 1 bpm".

The PicoScenes build in the apt repo is expired, `-286 days`. Logging still works. New installs land on it with nothing newer available.

MIT for code, CC BY 4.0 for figures.
