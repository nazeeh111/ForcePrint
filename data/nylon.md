# Can one stiffness multiplier predict a different design?

This supplementary replay uses reported static stiffnesses of printed **nylon** cantilevers. It tests a scaling rule across nominal shapes. The source has internal inconsistencies, so these results describe the published numbers only. No measurements here qualify a PLA target, an unfamiliar printer or a one-print procedure.

## Source and reuse

Alexander Almeida, George Andrews, Devina Jaiswal and Kazunori Hoshino. [The Actuation Mechanism of 3D Printed Flexure-Based Robotic Microtweezers](https://doi.org/10.3390/mi10070470). *Micromachines* 10(7), 470 (2019). © 2019 the authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [CSV](nylon.csv) selects and reformats values from [section 2.1 and Tables 1–2](https://www.mdpi.com/2072-666X/10/7/470). This repository contributes the analysis.

- Section 2.1 gives the nominal dimensions of six PA2200 nylon designs, three cantilevers per design. The reported height maps to section width `b`, with thickness `t` in the bending plane.
- Table 2 supplies one force–displacement regression slope `k_N_m` per design, the reported modulus `E1` and an expected modulus of 1700 MPa. There are no individual slopes or raw traces in these tables. Neither specimen-level uncertainty nor a same-machine, same-lot pairing can be recovered.
- Table 1 provides the measured dimensions used solely for a consistency check. We use the outer thickness `t1` and omit the authors’ adjusted thickness. No measurement on the target enters calibration or prediction.

## Replay

Run `python3 external_replay.py` from the repository root and check `python3 -m unittest -v test_external`. The [output](../transfer/nylon-replay.csv) retains all 30 ordered pairs of distinct designs. Each pair uses a single design-level calibration slope. These comparisons reuse designs and are dependent.

With nominal dimensions in mm and modulus in MPa, equation (1) gives the nominal slope in N/m as `k0 = 1000 × 1700 × b × t³ / (4 L³)`. Fit `alpha = k_cal / k0_cal`, predict `alpha × k0_test`, and divide the absolute difference from the reported target slope by that reported slope. The assumed modulus cancels. This diagnostic applies the 10% threshold to a relative **slope** error. A full first-loading curve cannot be scored from these summaries.

Design 1 predicts 30.66 N/m for design 2 against 20.6 N/m reported, an error of 48.85%. Across all pairs, 0 of 30 fall within tolerance and the median error is 81.73%. Even the six comparisons confined to designs 1–3 miss the threshold.

## Source consistency

The two last columns check the reported modulus using measured dimensions and the reported target slope. Applying equation (1) in reverse, `E1 = 4 L³ k / (1000 b t1³)`. For design 4, 40.0 × 5.14 × 1.00 mm and 39.0 N/m imply 1942 MPa, versus 796 MPa in Table 2. The corresponding comparisons for designs 5 and 6 are 2307 versus 961 and 2325 versus 961 MPa. Summary-level inversion may differ from specimen-level calculations. Without individual measurements we cannot resolve these discrepancies. We preserve the published inputs unchanged and exclude this replay from model selection and primary trial counts.
