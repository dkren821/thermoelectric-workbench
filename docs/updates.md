# Updates and fleet monitoring · 版本更新与多站点监控

## English

**Moving from 0.2.x or earlier.** Those copies cannot check for updates. Once a new version is published, download the named workbench ZIP and SHA256SUMS.txt from [official releases](https://github.com/dkren821/thermoelectric-workbench/releases). Compare SHA-256 with `Get-FileHash` or `sha256sum`. Extract to a fresh directory. Keep your old folder. For a clone, fetch a reviewed official tag, then use `git worktree add --detach ../workbench-031 v0.3.1` when that tag exists. Do not overlay folders or use automatic source archives as update packages.

Open **Update-Workbench.cmd** or use the commands below. Check and install contact GitHub only on request. Startup displays the last known newer release without network access. Use the **original launcher** after installing. Each root has its own selection under `~/.te-workbench/installs/`. Direct commands inside old folders stay pinned to that folder. Keep run directories, private profiles, notes and custom code in place. Pass explicit paths to the selected version, review relative paths and port local code separately. Nothing is silently migrated, executed during install, or deleted.

~~~sh
python -B tools/update.py status
python -B tools/update.py check
python -B tools/update.py install
python -B tools/update.py launch
python -B tools/update.py flow --version
python -B tools/update.py flow plan epw-ibte
python -B tools/update.py rollback
~~~

Only approve a switch after active calculations and readers are idle. No process or queue is controlled. The installer requires a stable official release, HTTPS, both GitHub asset digests and the checksum file. These detect corruption, not a compromised publisher. ZIP installs alongside the previous build. Git fetches the official tag, checks every blob against the verified ZIP and creates a detached worktree without changing your branch. Rollback changes the launcher selection only. After a failure, use the previous launcher or run `python tools/research.py --standalone --open` in a retained folder. Never reuse a failed extraction directory.

**One cache per monitoring scope.** Use distinct site labels and trusted profiles. Reuse [the scheduler configuration](../config/), one or more job IDs and optional log paths per profile. A snapshot input is an existing teflow/jobs-1 JSON file. Only add `--authorized-remote` for approved SSH queries. Keep SSH credentials outside the repository. Local scheduler commands also require permission. Launching the workbench never starts monitoring.

~~~sh
python -B tools/flow.py watch once --profile lab=/path/lab.json --snapshot other=/path/other.jobs.json
python -B tools/flow.py watch start --profile lab=/path/lab.json --interval 300 --notify
python -B tools/flow.py watch show
python -B tools/flow.py watch stop
~~~

Use `run` in a terminal, `start` for a local background process or `once` for one sample. Specify the same `--state DIR` on every command for an alternate private cache. The default is `~/.te-workbench/monitor`. A single writer owns each cache. Keep the site labels and state directory stable across restarts. Start again with the same sources after confirming access. Cache replacement is atomic. Last observed rows, source timestamps and up to 150 changes survive interruption. A missing job or stale source is unconfirmed. The process cannot query while the computer is asleep or offline. A stopped watcher never modifies the queue. CLI output and local events are always available. Desktop notices are best effort on Windows and with notify-send. A scheduler state, an exit code, a solver marker and numerical convergence have different meanings. Scientific acceptance always needs review. Protect all local caches including log excerpts as private data.

## 中文

**从 0.2.x 或更早版本迁移**　旧版没有更新器。正式版发布后从[官方发布页](https://github.com/dkren821/thermoelectric-workbench/releases)获取带版本号的工作台 ZIP 和 SHA256SUMS.txt，用 `Get-FileHash` 或 `sha256sum` 对照后解压到新目录。保留原目录。Git 用户可在标签发布后取回正式标签，用 `git worktree add --detach ../workbench-031 v0.3.1` 新建工作树。不要覆盖解压。

双击 `Update-Workbench.cmd`，回车检查，等计算空闲后按 Y 确认，或按 R 回退。跨平台命令见上方示例。离线启动只提示已知新版。安装时核验官方稳定版、两个附件的 GitHub 摘要及校验单。Git 版额外核对标签全部文件。校验无法替代发布者身份审查。切换只影响原启动器及其 `flow` 子命令，原目录直接执行的脚本仍使用原版本。保留原配置、科研数据、历史结果、自定义文件及版本目录。用显式路径引用数据与配置，按需手动迁移自己的扩展。失败后可直接使用旧目录。

**多服务器监控**　每个站点一份可信配置，可指定多个作业号和日志。每个源用不同名字，固定同一组名字与私有缓存目录。上方命令依次示例单次读取、后台运行、本机查询、停止本地监控。前台运行用 `run`。只有获准的远程查询才添加 `--authorized-remote`。默认缓存位于 `~/.te-workbench/monitor`，可用 `--state DIR` 指定独立目录。每个目录限一个写入者，缓存包含日志，请勿公开。近期 150 条事件保留在本机，系统通知受平台和通知设置影响。关机、休眠及网络中断期间无法持续查控。恢复后先 `show`，核实后按原配置重新 `start`。失联、出队或缺日志都需核实，不得自动重投。程序结束、收敛与科学判定分别查看。

## Maintainers · 维护者

Use semantic versions. Update VERSION, CITATION.cff and CHANGELOG.md. Review `tools/release-files.txt` separately. Run `python -B tests/test_upgrade_watch.py` and `python -B tools/package_release.py --candidate ../candidate-031` in a trusted public checkout. Review the new files and checksums. After a separate authorization, build from the actual local tag with `python -B tools/package_release.py --tag v0.3.1 ../release-031`. Upload only the resulting ZIP, demo HTML and SHA256SUMS.txt to that tag's GitHub Release. Include the migration notice above. The packager never uploads anything.

版本遵循主版本、次版本、修订号。先更新上述版本文件与变更日志，单独审核公开文件白名单。候选包只取白名单文件。获得发布授权后按正式标签重新构建并对照校验单。发布说明保留上面的旧版迁移提示。禁止将本机私有配置、缓存、科研记录、站点文件或整个开发目录打包。
