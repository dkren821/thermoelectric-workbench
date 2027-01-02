# Running and watching jobs

[简体中文](monitor.zh-CN.md) · [Workflow](workflow.md) · [Profiles](../config)

## Choose where the commands run

Run the Python tools on your workstation. A profile with an empty `ssh_host` reads the local scheduler, or local run metadata when the scheduler is local. To read a remote scheduler, put **only an SSH config alias** in your private profile. Use the SSH client, key agent and host verification already approved by your site. Confirm the host key separately. Never paste a password, private key, login address or token into a profile or page.

Start with [local](../config/local.example.json), [Torque PBS](../config/pbs.example.json) or [Slurm](../config/slurm.example.json). Copy only the relevant example. Keep private profiles outside Git. On Linux use `cp config/slurm.example.json ../station.local.json`. From PowerShell use `Copy-Item config/slurm.example.json ../station.local.json`. The JSON below is an example for monitoring a PBS site via a **fictitious** SSH alias. Change IDs and paths or leave jobs empty to discover your queue.

~~~json
{
  "scheduler": "pbs",
  "pbs_style": "select",
  "pbs_discovery": "qselect",
  "ssh_host": "research-alias",
  "history": true,
  "refresh_seconds": 60,
  "timeout": 15,
  "tail_lines": 30,
  "jobs": [
    {"id": "1234", "stage": "scf", "log": "/scratch/example/scf/run.log"},
    {"id": "1235", "stage": "vasp-relax", "log": "/scratch/example/relax/OUTCAR"}
  ]
}
~~~

Only use a trusted profile. The service reads the profile once. Restart it to change hosts or paths. Working directories and log locations can identify a researcher. Share neither raw snapshots nor the private local URL. For remote access, observe local approval, VPN, queue and refresh policies. If a connection is lost, turn off polling, stop the service, and verify access separately.

## Get a view without running a calculation

~~~sh
python tools/flow.py doctor --config ../station.local.json
python tools/flow.py serve --config ../station.local.json --open
~~~

The first command checks JSON and local executable resolution without invoking a solver or SSH. The second prints a private loopback URL ending in `#jobs`. Use that URL in your own browser if launching fails. For PBS and Slurm, click **立即查询服务器** to read the queue. The `serve` command reads `local` records on first open. `refresh_seconds` sets polling after the first query. Use zero or choose **关闭** for manual mode. The timer stops when leaving the page. Ctrl+C stops the service. Use a single tab. Only fixed read operations are available. The server checks Host and Origin and binds to 127.0.0.1.

## Desktop V3

Choose a command from the project root. The first opens local example data. The others require your own approved profiles.

~~~sh
python tools/update.py desktop --data examples
python tools/update.py desktop --jobs --config ../station.local.json --authorized-remote
python tools/update.py desktop --jobs --profile a=../pbs.local.json --profile b=../slurm.local.json --authorized-remote --cache ../watch-state
~~~

- On Windows append `--jobs --config "absolute path to your profile" --authorized-remote` to the target of a shortcut to `Start-Desktop.cmd`. Omit `--authorized-remote` when using local commands. In **作业查询 → 服务器队列** click **立即查询服务器** to query all configured sites once. Filtering by site only changes the display. The page does not contact a cluster on startup, navigation or F5. Polling is off until you choose an interval.
- A failed read stops polling and retains the last observation with its timestamp. Job IDs are scoped to the site. Disappearing active jobs are unknown. Historical terminal records remain visible. Inspect the exit code, program markers, convergence and scientific validity separately.
- Connect any required VPN using your site's procedures. Optional `--require-local-ip` followed by your assigned local VPN IP requires a successful local bind before the query. This does not verify remote reachability or replace required site checks.
- `--cache` points to a pre-existing `flow.py watch --state` directory. **本地监控 → 读取本地缓存** reads it without starting a watcher. You can also import `teflow/jobs-1` and `teflow/fleet-1` files. Manual query history lasts for the session. Export a private snapshot or use the [background watcher](updates.md) for continuity. Only listed remote logs are read. Local jobs can also use `run.log` in a specified work directory.
- Use `--root` and `--data` as in the offline viewer. The same 27 stages, project records, plots, phonons and transport analysis are available. Profiles and directories are fixed at startup. Close the native window to stop the service or press Ctrl+C in browser mode. `--browser` always opens the browser. The offline launcher remains available.

### Windows build

Optional on Windows x64 with .NET Framework 4.8, WebView2 Runtime and PowerShell. The browser path requires no SDK. From the source folder, follow the [PowerShell steps](monitor.zh-CN.md#windows-原生窗口) to obtain the pinned Microsoft SDK, verify the three DLL hashes and compile locally. `python tools/desktop.py --check` clicks a simulated query in a hidden window with no cluster access. Success returns 0. The launcher selects an installed shell by its source digest under `%LOCALAPPDATA%\TEWorkbench\V3`. Rebuild in the newly selected version if the shell source changes. Earlier builds remain available for rollback. The public ZIP contains sources only, with no executables, DLLs or private profiles.

## Inspect and import snapshots

Filter by state, ID, name, stage or directory. Click a job ID to see the exit code, resources, last activity, reported errors and log excerpt. A failed refresh keeps the previous timestamp and shows a warning. A local scheduler query is still a real read. The static demo and ordinary offline snapshots do not poll.

If a browser cannot contact a loopback service, save a fresh snapshot on the machine that can read the queue, transfer the file privately, and import it in **作业查询 → 导入作业快照**.

~~~sh
python tools/flow.py snapshot --config ../station.local.json ../first.jobs.json
python tools/research.py --standalone --jobs ../first.jobs.json --open
~~~

Choose a new file for each capture. Reloading HTML only reloads embedded data. **历史作业** displays archived records. To test without a scheduler, run [the synthetic replay](../examples/mini/README.md) and open **作业查询**. For a completed local script use `{"scheduler":"local","jobs":[{"id":"case1","workdir":"runs/case1","stage":"scf"}]}`. A local workdir is relative to the profile. An explicit local log is also relative to the profile. Remote logs must be absolute POSIX paths. Only registered logs are tailed, never paths inferred from remote output.

## Settings and units

| Key | Meaning |
| --- | --- |
| scheduler, run_root | local, pbs or slurm. Run tree relative to profile. CLI --root is relative to the caller. Use a private fresh run name. |
| ranks, nodes, threads | Total MPI processes, node count and OpenMP threads per rank. Use equal ranks per node. Local accepts one node. |
| queue, walltime, memory_mb | Optional queue/partition, positive HH:MM:SS, memory per node in scheduler MB. Zero omits the memory request. Torque requests the aggregate. Slurm and PBS select request per node. Verify site policies and units. |
| launcher | List of literal arguments, e.g. ["mpirun","-np","{ranks}"]. Multiple ranks require that placeholder. Site-specific affinity and pools are separate decisions. |
| executables, environment | Map canonical executable names to a single executable path on the compute host. Environment values are literal strings written to run.sh. Use a trusted wrapper for module loading, do not put shell commands or credentials here. |
| pbs_style, pbs_discovery | torque uses nodes/ppn. select uses select/ncpus/mpiprocs. Query with qselect or set qstat for Torque-style user tables. |
| commands | Optional absolute paths to qselect, qstat, squeue and sacct, preserving the program name. Use real scheduler tools, not compatibility shims. |
| ssh_host, history | SSH alias for queries only. Empty means same machine. History is optional. It needs accounting access and site retention. |
| jobs | At most 100 pinned records with id and optional name, stage, workdir and log. Use full IDs for arrays. Other owned jobs may also appear. |
| refresh_seconds, timeout, tail_lines | 0 or 15–86400 seconds between queries, 1–120 seconds per command, last 1–200 lines of up to 64 KiB per log. Limit remote logs to a few important jobs. |

CLI overrides for prepare and sweep include --scheduler, --root, --ranks, --threads, --queue, --memory-mb and --walltime. Changing scheduler does not translate MPI arguments. Start from its own profile.

## What counts as evidence

- **PBS** discovers the current account with id, uses qselect -u or qstat -u and then qstat -f, and discards rows without a matching owner. The first 300 active IDs are inspected. Finished C/F requires an exit code for completed or failed. A deletion message can indicate cancellation. E is exiting. PBS select with history can query qstat -xf for specified absent jobs if enabled by the site. Torque may purge jobs. Missing evidence stays unknown. See [Torque qstat](https://docs.adaptivecomputing.com/torque/6-1-1/adminGuide/Content/topics/torque/commands/qstat.htm).
- **Slurm** uses [squeue](https://slurm.schedmd.com/squeue.html) for live jobs. Optional [sacct](https://slurm.schedmd.com/sacct.html) uses selected IDs or the default accounting window. Allocation rows supply state and exit code. A batch step can supply MaxRSS. Live rows take priority. Missing accounting, cancelled, failed, queued, running and unknown have distinct meanings. Allocation CPU count is not actual CPU utilization.
- **Local** reads run.json, run.started and run.status. On Linux a matching process ID and start tick can indicate running. Without proof of liveness or exit, status stays unknown. An exit code of zero only describes the script.
- **Solver** evidence is separate. A line such as “Completed 2 of 5 steps” supplies a count. An iteration index or walltime alone never supplies a percentage. EPW requires its own timing footer. An IBTE message may refer to a single channel. A log tail can miss earlier failures. Use full-file inspect, then the stage-specific convergence and model checks. No report here grants scientific approval.

SSH uses noninteractive mode, strict host-key verification and no forwarding. A failed query cannot submit anything. Review private logs before export, even with basic secret-line filtering. The browser has no submit, cancel, arbitrary-command or arbitrary-path endpoint.
