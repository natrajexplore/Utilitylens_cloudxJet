# Notice: what the MIT licence covers

The [MIT licence](LICENSE) covers the original code and documentation of UtilityLens only.
It gives no rights in the hackathon data.

**Not covered by MIT; provided for hackathon demonstration only under Section 4(b) of the
data licence:**

- the ability distances fitted to the data: the 8 rows marked `calibrated` in
  `src/utilitylens/abilities.yaml`;
- the setup-grouping defaults tuned on the data: the values marked `A13 tuned` in
  `src/utilitylens/setups.py`;
- the results computed from the data that appear in the documentation, screenshots and
  demo video.

The data is owned by GRID eSports GmbH, Riot Games, Inc. and Cloud9 Esports, Inc., as set
out in the [data licence](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md).
No data files are stored in this repository. The scripts that produce the values above are
`scripts/calibrate_landing.py` and `scripts/tune_setups.py`; they read your own local copy.
