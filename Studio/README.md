# EAR Studio — local Mac companion

This prototype sits alongside the iOS app and runs independently. It uses Python and CPU inference, macOS file dialogs, and a local HTML report. No account or audio upload. It does not edit the source.

## Run

Install Apple Silicon Python 3.12 from python.org if needed. In Terminal, change to the extracted Studio folder and run `bash Launch.command`. The first run installs packages into ~/Library/Application Support/EAR Studio/env-0.2. Use WAV, AIFF or FLAC, mono or stereo at 32 kHz or higher. The browser opens the result. Find HTML and JSON in ~/EAR Reports.

- **Analyze mix** streams the whole track. Band shares and side energy use 20 Hz–16 kHz Welch power estimates. Correlation is full-band and uncentered. RMS is relative to full scale. Cues rank changes in level and band power over adjacent three-second windows. They do not classify song sections.
- **Inspect stems** adds SCNet estimates for vocals, bass, drums and other. Drum accents are local amplitude peaks, not drum classifications. Source leakage affects all measurements. The default excerpt is the highest mean-power ten seconds starting on a whole second.
- **Compare** adds StemFX proposals from your mix toward a second track. Pick musically similar excerpts for a useful comparison. The output cannot identify original plug-ins or prove an effect was used. No effects are rendered.

Model modes install PyTorch and download about 330 MB of SHA-256 checked weights to ~/.cache/ear-studio. Allow several GB for dependencies and several minutes for inference. SoX may print a missing executable warning during import. This analyzer skips effects rendering. If model processing fails after measurement, check the report for details.

## Choose exact excerpts

After running a model mode, use the same environment from this folder. Start times are whole seconds, source first.

```bash
py="$HOME/Library/Application Support/EAR Studio/env-0.2/bin/python"
"$py" ear.py mix.wav --stems --starts 30
"$py" ear.py mix.wav reference.wav --starts 30 48
"$py" -m unittest
```

Compare keeps the default overlap. Inspect stems uses one padded window per ten seconds to reduce CPU and memory load. Its estimates can differ from the overlapping upstream default. Model inference was developed on Linux CPU. Apple Silicon and the Mac launcher need device testing.

[StemFX](https://github.com/barry-mir/stemfx) · [SCNet checkpoint source](https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/tag/v1.0.17)
