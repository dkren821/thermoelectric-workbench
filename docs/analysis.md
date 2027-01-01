# Local analysis recipes · 本地分析

Run the commands at the repository root. Use an empty working directory for new outputs. All examples here use synthetic data. The command-line tools produce candidates for inspection. They never launch a solver.

## Convert one isotropic trace slice

For the bundled ten-column example, positive N denotes holes. N is the signed number of carriers per cell. The hypothetical cell volume is 100 Å³. All three electron points use the same 10 fs constant transport time and a scalar lattice conductivity of 1.2 W/(m·K) at 500 K.

```sh
mkdir scratch
python -B -X utf8 tools/trace.py examples/trace.txt scratch/transport.csv --material Synthetic --model M1 --volume-a3 100 --positive-means p --carrier n --temperature 500 --tau-fs 10 --kl-conv 1.2 --verified-scalar
python -B -X utf8 tools/research.py --standalone --data scratch --open
```

Open **输运分析**. At 10¹⁹ cm⁻³ the result is ZT = 1. The CSV preserves a source digest and row number. Each point has its own chemical potential. No interpolation or fit is used. A different CSV name requires manual import.

The input contract is exactly ten numeric fields per row, in this order. A line starting with `#` is a comment.

| Column | Required interpretation |
| --- | --- |
| 1–4 | Chemical potential in Ry, temperature in K, signed N per cell, DOS |
| 5–8 | S in V/K, σ/τ in S/(m·s), Hall coefficient, **closed-circuit** κ₀/τ in W/(m·K·s) |
| 9–10 | Heat capacity and susceptibility, unused |

Check the source program, output version, normalization and thermal convention before declaring `--verified-scalar`. This flag records your assertion through the output status. No numerical test can establish that an arbitrary trace has those semantics. Use this recipe only for a scalar isotropic system. A trace average of a general anisotropic tensor does not justify this approximation. Different temperatures and channels require separate runs. Do not supply a lifetime inferred from a linewidth or a mobility-derived estimate as a constant transport time.

## Structure, elasticity and band samples

The following commands use NumPy. Install [the numerical dependencies](../requirements.txt) in a separate Python environment if needed.

```sh
python -B -X utf8 tools/materials.py strain examples/cubic.vasp scratch/axial --axis x --step 0.005
python -B -X utf8 tools/materials.py strain examples/cubic.vasp scratch/elastic --axis elastic --step 0.01
python -B -X utf8 tools/materials.py elastic examples/elastic.csv scratch/moduli.json
```

- **Strain** accepts a positive scalar scale, a right-handed cell, an explicit species line and Direct coordinates without extra flags. Seven axial cells use offsets −3 to +3 times the step in the chosen Cartesian direction. The elastic option produces ± engineering strains for xx, yy, zz, yz, zx and xy. The shear is split between symmetric matrix entries. Inspect `deformation.json`. The only simulation inputs produced are trial POSCARs.
- **Elasticity** takes a symmetric, positive-definite 6 × 6 stiffness CSV in GPa, with engineering shear and row/column order xx, yy, zz, yz, zx, xy. Convert the units and reorder both axes before using a table from an engine. For the [isotropic example](../examples/elastic.csv) the Hill bulk and shear moduli are 100 and 60 GPa, Young’s modulus is 150 GPa and Poisson’s ratio is 0.25. Compare the [elastic tensor conventions](https://docs.materialsproject.org/methodology/materials-methodology/elasticity).
- **Born tensors** require one electronic dielectric block and one effective-charge block in an authorized local output. A separately labeled ionic contribution is ignored, not added to the electronic response. Ionic-only files and multiple electronic blocks are rejected. Provide the exact atom count and specify `--order raw` to keep printed entries or `--order transpose` to transpose each charge tensor. Inspect [VASP's axis convention](https://www.vasp.at/wiki/index.php/Born_effective_charges) and the receiving program first. The tool reports the charge-sum residual and writes all ions. Match the cell, symmetry reduction and atom order yourself.
- **Band samples** use a static, single-spin-column [EIGENVAL](https://www.vasp.at/wiki/index.php/EIGENVAL) paired with the exact [POSCAR](https://www.vasp.at/wiki/index.php/POSCAR). Point and band indices start at 1. Select a straight segment around one extremum. The conversion uses reciprocal vectors including 2π. Inspect crossings, degeneracy and the fitting interval.

For the latter two conversions, replace the file names and choices below with your own verified data.

```sh
python -B -X utf8 tools/materials.py born case/OUTCAR scratch/BORN --atoms 2 --order raw
python -B -X utf8 tools/materials.py band case/EIGENVAL scratch/band-samples.csv --cell case/POSCAR --band 4 --first 1 --center 4 --last 7
```

The low-level band command writes two columns for independent analysis. To carry material, model, direction, carrier, band and source hashes into the workbench use the [mass command](workflow.md). The same tutorial covers batch conversion of trace + τ(T) + CONV and checked RTA mode sums.

## 在工作台接续

1. 把 `mass.csv` 或 `strain.csv` 放入单独目录，使用 `--standalone --data` 读取。在“输运分析 → 质量与形变势”查看局部拟合和残差。建议下载界面模板补齐材料、模型、方向、通道、证据和状态。质量表也可用 [flow.py mass](workflow.zh-CN.md) 生成，核心数值列为 `k_invA,energy_eV`。形变势表需要 `strain,edge_eV`，应变为无量纲分数，带边必须先按统一物理参考对齐。建议比较多个拟合窗口。
2. 用 [calc_mobility.py](../.dsh/skills/thermoelectric/scripts/README.md) 在三维标量形变势模型适用时计算迁移率和弛豫时间。分开电子、空穴和不同方向的参数，记录单位、版本和散射假设。
3. 读取 ShengBTE 温度张量时，把 `BTE.KappaTensorVsT_CONV` 或 `BTE.KappaTensorVsT_RTA` 放入 `--data` 目录，进入“科研图谱”查看各方向并导出 CSV 或图形。[合成张量表](../examples/BTE.KappaTensorVsT_CONV)已包含在示例中。迭代次数、网格和截断需单独核对。更细的累积热导率和散射率图依赖已整理好的数值表，详见[本地指南](../tools/research_lab/README.md)。

These recipes implement a limited set of explicit formats. They do not automate potential alignment, select band edges, derive all mode-resolved tables, or establish scientific validity. See [method limits](methods.md).
