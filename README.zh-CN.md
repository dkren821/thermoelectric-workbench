# 热电研究台 · Thermoelectric Workbench

**[v0.3.1](CHANGELOG.md#031)** · [更新、回退与多站点监控](docs/updates.md#中文)　双击 Update-Workbench.cmd 手动检查。0.2.x 及更早版本的用户请先看迁移说明。

[English](README.md) · [完整计算教程](docs/workflow.zh-CN.md) · [27 阶段手册](docs/stages.zh-CN.md) · [作业查询](docs/monitor.zh-CN.md) · [在线演示](https://dkren821.github.io/thermoelectric-workbench/) · [MIT](LICENSE)

从晶体结构开始，为 QE、EPW、VASP 和 ShengBTE 准备输入、生成本地或 PBS、Slurm 运行脚本，检查程序输出，再把声子、收敛曲线和热电性能放进同一个工作台。材料模型、参数选择和实际运行由研究者控制。

[![合成晶胞的声子振型](docs/images/phonons.png)](https://dkren821.github.io/thermoelectric-workbench/#modes)

## 第一次使用

在项目根目录使用 Python 3.10 或更新版本。完整回放需安装分析依赖，离线查看和基础输入生成只需标准库。

```sh
python -m pip install -r requirements.txt
python tools/replay.py ../te-demo --open
```

输出请选**仓库外的新目录**。回放会读取双原子结构，准备三档 SCF 输入，用合成日志生成收敛曲线，再把输运数据、弛豫时间和晶格热导合成为工作台表格。打开 `workbench.html`，在 500 K 的中间浓度检查 **PF = 4 mW/(m·K²)，ZT = 1**。文件摘要见 `evidence.json`。本次回放的数值均为合成示例，回放不需要求解器、服务器账号或联网。

想在本机实际计算，可从[铝和硅的两个实算教程](docs/real.zh-CN.md)开始。铝用 ASE EMT 和 Phonopy 做有限位移。硅用 QE 逐阶段准备或显式单核运行，从 11 条记录生成能带、DOS、声子振动和作业报告。程序和赝势需单独准备。

硅算例完成后可接续 [QE 到 EPW 的交接和失败诊断](docs/epw.zh-CN.md)，检查波函数、微扰与输入卡。

仅看界面可用 `python tools/research.py --standalone --data examples --open`。Windows 也可双击 `打开科研工作台.cmd`。在线演示只包含固定的合成数据。

**[桌面版 V3](docs/monitor.zh-CN.md#桌面版-v3)**　双击 `Start-Desktop.cmd` 或运行 `python tools/update.py desktop --jobs`。可选装 [Windows 原生窗口](docs/monitor.zh-CN.md#windows-原生窗口)，未安装时使用本机浏览器。加 `--config ../station.local.json` 启用队列查询，使用 SSH 时再加 `--authorized-remote`。启动时不查询，点击「立即查询服务器」读取本人作业。

## 准备自己的计算

```sh
python tools/flow.py doctor --config config/local.example.json
python tools/flow.py plan epw-ibte
python tools/flow.py example scf ../scf.json
python tools/flow.py prepare ../scf.json --name tutorial --root ../te-runs
```

这几步只生成草稿。真实计算前请替换示例物种与参数，绑定获准使用的赝势及上游实物，核实方法和版本。参阅[环境配置与实际计算](docs/workflow.zh-CN.md)、[配置模板](config)和[原有 jobkit 输入工具](examples/README.md)。

| 目标 | 入口 |
| --- | --- |
| 选路线、准备输入、做收敛测试 | [计算教程](docs/workflow.zh-CN.md) · [27 阶段手册](docs/stages.zh-CN.md) · [技能索引](docs/skills.md) |
| 单独查询作业 | [只读监控](docs/monitor.zh-CN.md) · `python tools/flow.py serve --config config/local.example.json --open` |
| 导入输出、核查参数、科研出图 | [界面教程](docs/guide.zh-CN.md) · [记录目录](docs/records.md) · [分析脚本](docs/analysis.md) |
| 判断适用范围、升级私人安装 | [方法与限制](docs/methods.md) · [长期维护](docs/maintenance.zh-CN.md) · [测试](tests/README.md) |

仅主动启动本机 Python 服务后才会实时查询。日志、快照、作业号和路径请保存在私人目录。求解器及赝势由使用者按许可自行取得。工具不会替你提交、取消或重投作业。

[贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [引用](CITATION.cff) · [第三方声明](THIRD_PARTY_NOTICES.md)
