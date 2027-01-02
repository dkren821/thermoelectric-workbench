# Thermoelectric Workbench · 热电研究台

**[v0.3.1](CHANGELOG.md#031)** · [Updates, rollback and multi-site monitoring](docs/updates.md) · Use Update-Workbench.cmd to check manually. Users of 0.2.x and earlier need a one-time side-by-side install.

[简体中文](README.zh-CN.md) · [Calculation tutorial](docs/workflow.md) · [27 stages](docs/stages.md) · [Job monitor](docs/monitor.md) · [Offline demo](https://dkren821.github.io/thermoelectric-workbench/) · [MIT](LICENSE)

Prepare reproducible inputs for QE, EPW, VASP and ShengBTE, inspect scheduler and solver evidence separately, then follow a plotted value back to its inputs. The command line generates local, PBS and Slurm scripts for review. You choose the material model and run the external programs.

[![Phonon viewer showing synthetic displacements](docs/images/phonons.png)](https://dkren821.github.io/thermoelectric-workbench/#modes)

## First run

Use Python 3.10+ from the project root. The offline viewer and input generator only need the standard library. Install the analysis dependencies for the complete synthetic replay.

```sh
python -m pip install -r requirements.txt
python tools/replay.py ../te-demo --open
```

Use a **new directory outside the checkout**. The replay starts with a two-site structure, prepares three SCF candidates, reads synthetic logs, combines a trace with relaxation time and lattice conductivity, and builds `workbench.html` plus `evidence.json`. At 500 K check **PF = 4 mW/(m·K²), ZT = 1** on the middle concentration. No solver, credentials, submissions or network access are required during replay. The replay values are synthetic.

For a standard-library preview, run `python tools/research.py --standalone --data examples --open`. Windows users can also double-click `Start-Workbench.cmd`. The [English UI guide](docs/guide.md) maps the Chinese controls.

**[Desktop V3](docs/monitor.md#desktop-v3)** · Run `python tools/update.py desktop --jobs` or double-click `Start-Desktop.cmd`. The same analysis and monitoring pages open in the [optional Windows window](docs/monitor.md#windows-build) or a local browser. Add `--config ../station.local.json` to enable queue reads and `--authorized-remote` for SSH. Click **立即查询服务器** to query. No scheduler runs at startup.

## Run a small calculation locally

[Two tested recipes](docs/real.md) cover Al finite displacements with ASE EMT and Phonopy, and a Si workflow using Quantum ESPRESSO. The Si recipe prepares one stage at a time, can explicitly run on one local core, and builds an offline report from 11 completed runs. Solver programs and potentials are obtained separately.

After the silicon calculation, [prepare the QE to EPW handoff](docs/epw.md) and review a real example of incomplete solver output.

## Start your own calculation

```sh
python tools/flow.py doctor --config config/local.example.json
python tools/flow.py plan epw-ibte
python tools/flow.py example scf ../scf.json
python tools/flow.py prepare ../scf.json --name tutorial --root ../te-runs
```

This prepares a **draft**. Replace the artificial species and all model settings, bind the hashes of your own assets and verify upstream files before execution. [Windows, Linux and server setup](docs/workflow.md) · [Profile examples](config) · [Input-only jobkit](examples/README.md)

| Task | Entry point |
| --- | --- |
| Choose a route, prepare inputs, scan parameters | [Calculation tutorial](docs/workflow.md) · [Stage reference](docs/stages.md) · [Workflow skills](docs/skills.md) |
| Query jobs independently | [Read-only monitor](docs/monitor.md) · `python tools/flow.py serve --config config/local.example.json --open` |
| Import outputs and export figures | [UI walkthrough](docs/guide.md) · [Local records](docs/records.md) · [Analysis](docs/analysis.md) |
| Review assumptions or update a private installation | [Methods](docs/methods.md) · [Maintenance](docs/maintenance.md) · [Checks](tests/README.md) |

The published demo shows a fixed synthetic dataset. Live queries require the explicitly started local Python service. Snapshots may contain paths, logs and research data. Keep them private. Obtain solvers and potentials from authorized sources. The project supplies no credentials or scheduler mutation commands.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Citation](CITATION.cff) · [Third-party notices](THIRD_PARTY_NOTICES.md)
