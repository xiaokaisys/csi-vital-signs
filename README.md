# Wi-Fi CSI vital signs, no SDR

Respiration and heart rate measured from a single Intel AX211 Wi-Fi 6E card, running inside a KVM guest with the card passed through via vfio-pci. No software defined radio, no second radio, no extra hardware. The only other device in the loop is a phone acting as the access point.

## Hardware

ThinkPad T14p Gen2, Core Ultra 9 185H, 30 GB RAM. The Wi-Fi module is an AX211, PCI ID `8086:7e40` (Meteor Lake CNVi).

The card is detached from the host and bound to `vfio-pci`, then attached to an Ubuntu 22.04 guest. The PicoScenes install docs say the OS must be on real hardware and that virtualization is not supported. It works anyway, as long as the guest runs exactly the kernel the driver package was built for (6.5.0-15-generic) and the matching firmware and PNVM are present. Details in [docs/setup.md](docs/setup.md).

Traffic comes from an iPhone personal hotspot on 5.745 GHz. A 100 packet/s ping keeps the air busy, which gives roughly 90 CSI measurements per second at 1001 subcarriers and 4 streams, RSSI around -49 dBm with the phone in the open and -56 dBm with a body in the path.

## Results

### Respiration

Two captures, same person and link, different breathing rates.

| capture | peak | rate | peak / median |
|---|---|---|---|
| natural breathing | 0.1502 Hz | 9.0 /min | 415 |
| paced, 4 s per cycle | 0.2503 Hz | 15.0 /min | 233 |

The peak follows the instruction and the leakage at the other rate is 23 to 59 times lower. This is the control experiment that the heart rate work later leans on.

![respiration](figures/breath_compare.png)

### Heart rate

160 s capture. The subject sat still for 60 s, did 25 squats, then sat back down and stayed still.

Peak in the 0.8-2.0 Hz band is 83.8 bpm with peak/median 31.2. Time-shuffle permutation test over 1000 shuffles gives p = 0.001, which becomes p = 0.006 after Holm correction across six tests.

Controls that were run with the same code path:

| test | peak | SNR | null 95% | p |
|---|---|---|---|---|
| respiration band, known 9 /min capture | 8.6 /min | 77.3 | 10.5 | 0.001 |
| respiration band, breath-hold capture | 11.0 /min | 2.8 | 9.8 | 0.93 |
| heart band, exercise capture | 83.8 bpm | 31.2 | 12.1 | 0.001 |
| heart band, breath-hold capture | 66.9 bpm | 7.3 | 11.1 | 0.35 |

The first row is the positive control and has to pass, otherwise the test proves nothing. The second row is the negative control: during breath hold there is no respiration, and the test correctly finds nothing.

Replication: the first 80 s on their own give 84.0 bpm at p = 0.006. Splitting the 250 subcarrier columns into ten disjoint groups, three groups are individually significant and all three land between 83.5 and 86.4 bpm. Under the null you expect 0.5 significant groups out of ten.

![heart rate](figures/hr_final.png)

## What did not work

Heart rate during breath hold is 66.9 bpm at p = 0.35, not significant. Same link and same code, lower SNR. The breath-hold capture was taken with a body in the path, which costs about 7 dB, and the heart rate is lower than during exercise.

6 GHz is untested for sensing. The card tunes to 5955 MHz and `array_prepare_for_picoscenes` completes without error, but there is no 6E access point in range, so no frames were captured. Tuning works, sensing is unverified.

Subcarrier group agreement on its own is not evidence. Ten groups built from a common-mode artifact agree with each other just as well as ten groups built from a real signal, because the artifact is present in every subcarrier. This cost a day. What separates them is the permutation test against a null that has no temporal structure.

## Layout

```
code/       acquisition helpers and analysis scripts
figures/    result plots
data/       two small sample captures (5 GHz and 2.4 GHz ambient)
docs/       environment setup and the full validation write-up
```

`code/gexec.py` and `code/guest_pull.py` drive the guest over the QEMU guest agent, so nothing has to be installed inside it beyond qemu-guest-agent. `code/hr_paper.py` implements the pipeline from the Sensors 2024 heart rate paper (CSI ratio, Savitzky-Golay, rotational projection, HSR/CME subcarrier selection). `code/paper_validation.py` is the pre-registered protocol and produces the table above.

## Reproducing

You need the KVM passthrough working first; docs/setup.md has the whole sequence including the parts that fail silently.

Then, in the guest, with the phone hotspot connected and a ping running:

```
runuser -u kai -- PicoScenes '-i 5 --mode logger --output capture'
```

Copy the `.csi` out (guest_pull.py), then:

```
python code/paper_validation.py
```

The scripts expect the parsed arrays in `/mnt/vault/csi_cache`, which `hr_paper.load()` creates on first use from a `.csi` file.

## Caveats

No independent heart rate reference. The 83.8 bpm figure is consistent with an elevated rate after 25 squats, but it was never checked against a watch or chest strap, so the physiological attribution is inference, not measurement.

Single subject, single room, one link, one antenna pair. The B210-style multi-receiver setups in the literature get far better numbers.

The PicoScenes build in the apt repository is expired. It prints `Current build will expire in -286 days` and then refuses with `Current PicoScenes build is expired`. CSI logging still works, but a fresh install lands on an expired binary with no newer version available.

## License

Code MIT, figures CC BY 4.0.
