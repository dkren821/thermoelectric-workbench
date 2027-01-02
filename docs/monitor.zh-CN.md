# 独立作业查询与服务器配置

[English](monitor.md) · [计算教程](workflow.zh-CN.md) · [配置模板](../config)

## 在哪台机器上查

可以在能调用调度器的机器上运行 Python，也可以在本机通过系统 SSH 客户端只读查询。远程模式只在私人配置里写 **SSH 配置别名**。登录方式、密钥代理和主机指纹核对由站点及 SSH 客户端负责。不要在配置或网页里填写密码、密钥、服务器地址或令牌。

从[本地](../config/local.example.json)、[Torque PBS](../config/pbs.example.json) 或 [Slurm](../config/slurm.example.json) 中选一份。Linux 可执行 `cp config/slurm.example.json ../station.local.json`，PowerShell 可执行 `Copy-Item config/slurm.example.json ../station.local.json`。把私人文件保存在 Git 仓库外。下面使用虚构别名说明如何查 PBS。按自己的环境替换编号与日志路径。jobs 留空时仍会查询本人队列。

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

配置来自受信任的本机文件。服务启动时读取一次，更换站点、日志路径或公用账号后要重新启动。只在获准的时段与账号范围内查询，遵守站点 VPN 和轮询频率限制。连接中断先关闭自动刷新和本机服务，核实授权与网络后再操作。

## 不进入计算流程直接查询

~~~sh
python tools/flow.py doctor --config ../station.local.json
python tools/flow.py serve --config ../station.local.json --open
~~~

第一条只检查配置和本机命令，不运行求解器或 SSH。第二条显示带随机路径的本机地址。自动打开失败时将完整地址复制到自己的浏览器，勿分享。PBS 和 Slurm 要点击「立即查询服务器」才开始。`serve` 的 `local` 模式首次打开时读取本机记录。首次手动查询后按配置的 `refresh_seconds` 刷新，设为 0 可关闭。也可在「自动刷新」手动选择间隔，离开页面会停止。建议只开一个标签页。按 Ctrl+C 停止服务。服务仅监听 127.0.0.1，校验 Host 和 Origin，仅提供固定读取操作。

## 桌面版 V3

在项目根目录运行。第一条打开离线分析示例，第二条使用自己已核准的 SSH 配置，第三条显示多个站点并接入现有后台监控。按需任选一条。

~~~sh
python tools/update.py desktop --data examples
python tools/update.py desktop --jobs --config ../station.local.json --authorized-remote
python tools/update.py desktop --jobs --profile a=../pbs.local.json --profile b=../slurm.local.json --authorized-remote --cache ../watch-state
~~~

- Windows 可把 `Start-Desktop.cmd` 的快捷方式目标末尾加上 `--jobs --config "配置文件的绝对路径" --authorized-remote`。以后双击入口，在「作业查询 → 服务器队列」点击「立即查询服务器」。不使用 SSH 时省略 `--authorized-remote`。本机调度命令和 `local` 运行目录也支持读取。
- 只使用自己核准的配置。别名 `a`、`b` 只作显示。点击一次查询所有已选站点，筛选只改变显示。启动、切页和 F5 不读远程。自动刷新默认关闭，显式选间隔才启用。失联后暂停刷新，保留旧记录及其核实时间。同号作业按站点区分。活动作业出队标未知，已结束的历史记录保留。调度结束、程序结束、收敛与科学有效性要分开判断。
- 需要 VPN 时先按本站规则连接。可加 `--require-local-ip` 和 VPN 分配的本机地址，查询前检查该地址能否在本机绑定，失败则不发起 SSH。这仅检查本机地址，无法证明远程可达。站点若有强制预检，仍须走本站入口。
- `--cache` 指向已有 `flow.py watch --state` 目录。点「本地监控 → 读取本地缓存」或导入 `teflow/jobs-1`、`teflow/fleet-1` 文件。查看缓存不启动后台程序。手动查询记录仅在当前会话有效，跨会话追溯请主动导出，或使用[独立监控](updates.md#中文)。缓存和导出含私人信息。日志只读取配置中明确列出的路径，`local` 作业也可从指定工作目录读取 `run.log`。
- `--root` 和 `--data` 对应离线版项目目录和分析数据目录。使用相同的 27 阶段流程、记录、图谱、声子与输运分析。站点和目录参数在启动时固定，页面不能指定任意命令。浏览器模式用 Ctrl+C 关闭服务，原生窗口退出时自动停止。`--browser` 强制使用浏览器。原 `Start-Workbench.cmd` 保留离线入口。

### Windows 原生窗口

可选。需要 Windows x64、.NET Framework 4.8、WebView2 Runtime 和 PowerShell。Python 与浏览器模式不需要此构建。下载指定的 Microsoft WebView2 SDK 到新临时目录，或使用自行核验的同版本 SDK 解压目录。构建脚本核对三份 DLL 的 SHA-256，产物位于本机 `%LOCALAPPDATA%\TEWorkbench\V3`，不写入仓库。以下命令从源码目录运行。

~~~powershell
$sdk = Join-Path $env:TEMP ("te-sdk-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $sdk | Out-Null
$v = '1.0.3856.49'
Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$v/microsoft.web.webview2.$v.nupkg" -OutFile "$sdk/sdk.zip"
Expand-Archive -LiteralPath "$sdk/sdk.zip" -DestinationPath "$sdk/files"
./tools/Build-Desktop.ps1 -Sdk "$sdk/files"
python tools/desktop.py --check
~~~

自检在隐藏窗口点击合成队列，不连接服务器。成功退出码为 0。启动器按所选版本的窗口源码摘要寻找构建。更新后若窗口源码变化，请在新版本目录构建一次。旧构建保留以便回退。公开 ZIP 只含源码，不含 EXE、DLL 或个人配置。

## 查看和导入快照

按状态筛选，或输入作业号、名称、阶段和目录搜索。点击作业号查看退出码、资源、报错和末段日志。刷新失败时保留上次数据与时间，并显示警告。本机地址不要转发。在线演示及普通离线快照不会轮询。

若浏览器无法直接用该服务，在可查队列的机器上生成新快照，经允许的方式传回，然后点击「作业查询 → 导入作业快照」。也可以直接把快照嵌入新离线页。

~~~sh
python tools/flow.py snapshot --config ../station.local.json ../first.jobs.json
python tools/research.py --standalone --jobs ../first.jobs.json --open
~~~

每次换新文件名。刷新离线网页只会重读原快照。「历史作业」展示已归档记录。无调度器时可用[合成回放](../examples/mini/README.md)体验查询。本地脚本的示例配置为 `{"scheduler":"local","jobs":[{"id":"case1","workdir":"runs/case1","stage":"scf"}]}`。本机工作目录和显式日志路径都相对配置文件解析。远程日志必须写核实过的 POSIX 绝对路径。只追踪配置里点名的日志，不根据调度器回显自行选文件。

## 字段与单位

| 字段 | 解释 |
| --- | --- |
| scheduler、run_root | 取 local、pbs 或 slurm。计算目录相对配置文件，命令行 --root 相对当前目录。每次使用新名称。 |
| ranks、nodes、threads | MPI 总进程数、节点数和每进程的 OpenMP 线程数。进程平均分到节点，本地为单节点。 |
| queue、walltime、memory_mb | 队列或分区可留空。墙时用正 HH:MM:SS。内存为每节点调度器 MB，0 表示省略。Torque 用总量，Slurm 和 PBS select 按节点。须核实本站单位。 |
| launcher | 参数数组，例如 ["mpirun","-np","{ranks}"]。多进程必须含该占位符。绑核和池数按实际程序核实。 |
| executables、environment | 可执行文件名到计算节点上单个程序路径的映射。环境值按原文写入 run.sh。加载模块请使用受信任的包装程序，勿放入 shell 指令或凭据。 |
| pbs_style、pbs_discovery | torque 生成 nodes/ppn，select 生成 select/ncpus/mpiprocs。发现本人作业用 qselect，兼容 Torque 用户表时可改 qstat。 |
| commands | qselect、qstat、squeue、sacct 的绝对路径，文件名保持一致。确认是所需调度器的真实程序。 |
| ssh_host、history | 只读查询用的 SSH 别名，留空表示在当前机器执行。历史记录取决于记账权限和保留周期。 |
| jobs | 最多登记 100 个作业。id 必填，name、stage、workdir、log 可选。数组作业建议填完整任务号。本人其他在队作业仍可见。 |
| refresh_seconds、timeout、tail_lines | 刷新间隔为 0 或 15 至 86400 秒，单命令超时 1 至 120 秒，读取末尾最多 64 KiB，保留 1 至 200 行。远程建议只追踪少量关键日志。 |

prepare 和 sweep 可用 --scheduler、--root、--ranks、--threads、--queue、--memory-mb 和 --walltime 覆盖配置。换调度器时请同时核实 MPI 启动参数。

## 如何读状态

- **PBS** 先核对当前账号，用 qselect -u 或 qstat -u 得到本人作业，再以 qstat -f 读取明细，过滤归属不符的记录。至多查前 300 个在队编号。C/F 结合退出码判断已结束或失败，明确的删除信息可标为取消。E 仍在退出。PBS select 开启 history 时，可对点名且已离队的作业查 qstat -xf。Torque 现场记录可能很快消失，证据不足显示未知。参考 [Torque qstat](https://docs.adaptivecomputing.com/torque/6-1-1/adminGuide/Content/topics/torque/commands/qstat.htm)。
- **Slurm** 用 [squeue](https://slurm.schedmd.com/squeue.html) 查看在队作业，可选 [sacct](https://slurm.schedmd.com/sacct.html) 查询指定作业或默认记账窗口。主记录提供状态和退出码，batch 步可能提供 MaxRSS。在队记录优先。分配的 CPU 数不能当实际利用率。记账不可用时保留在队记录并提示。
- **本地** 读取 run.json、run.started 和 run.status。在 Linux 本机可通过进程号与启动时刻共同判断运行中。缺活跃或退出证据时为未知。退出码为零只证明脚本正常退出。
- **科研程序** 单独判读。明确写出 Completed 2 of 5 steps 才展示对应的完成量。不会把迭代次数、上限或墙时折算成进度。EPW 要看自己的计时收尾，IBTE 声明可能只覆盖单个通道。日志末尾可能漏掉早期报错。请再用 inspect 读完整文件，按相应阶段核查收敛和模型适用性。

SSH 使用非交互模式，严格核实主机密钥并关闭转发。日志只做基础敏感行过滤，快照仍可能暴露路径和科研数据。任何查询都没有提交、取消或重投功能。
