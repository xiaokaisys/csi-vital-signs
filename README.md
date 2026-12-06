# CSI vital signs on a single commodity NIC

Technical report: [docs/paper.md](docs/paper.md) · [中文版](docs/paper-zh.md)

Respiration and heart rate measured from the channel state information of one Intel AX211, attached to a KVM guest by PCI passthrough. No software-defined radio, no auxiliary receiver, no additional radio hardware. The only other device in the loop is a smartphone acting as the access point.

Reported results:

- Respiration at instructed rates of 9.0 and 15.0 min⁻¹, peak-to-median spectral ratio 415 and 233.
- Heart rate at 83.8 bpm following a controlled exercise intervention, permutation test p = 0.001, Holm-corrected p = 0.006 across six tests.
- The test procedure is calibrated on a positive control before use; a negative control on a recording containing no respiration returns p = 0.93.

## Repository

| path | |
|---|---|
| `docs/paper.md`, `docs/paper-zh.md` | the report, English and Chinese |
| `docs/setup.md`, `docs/setup-zh.md` | build notes, including the steps that fail without reporting it |
| `docs/results.md`, `docs/results-zh.md` | validation detail and the artifact analysis |
| `code/` | acquisition helpers and analysis scripts |
| `data/` | two short ambient captures |
| `figures/` | result plots |

## Status

No synchronized reference measurement was recorded. The physiological attribution rests on the experimental protocol and the calibration of the detection procedure, not on a comparison against a simultaneously measured cardiac rate. See Section 6.2 of the report.
