# 单位表与换算口径（Units）

版本 `1.2.0`。单位先归一书写（μ→u、·/×→*、上标→^n、空格→乘号），再按量纲解析。

> 本文件由 `scripts/render_docs.py` 生成。

## SI 前缀

| 前缀 | 倍数 |
|---|---|
| `f` | 1e-15 |
| `p` | 1e-12 |
| `n` | 1e-09 |
| `u` | 1e-06 |
| `m` | 0.001 |
| `c` | 0.01 |
| `d` | 0.1 |
| `k` | 1000 |
| `g` | 1e+09 |
| `t` | 1e+12 |

## 仿射单位（温度）

| 单位 | 公式 |
|---|---|
| `c` | `T[K] = T[C] + 273.15` |
| `celsius` | `T[K] = T[Celsius] + 273.15` |
| `f` | `T[K] = (T[F] + 459.67) x 5/9` |
| `fahrenheit` | `T[K] = (T[Fahrenheit] + 459.67) x 5/9` |

## 复合单位示例

`W m-1 K-1` → `W*m^-1*K^-1` → 量纲 `M1 L1 T-3 K-1`；`mS/cm` → 前缀 m + S 除以 cm → 与 `S/cm` 同量纲，系数 1；`mAh g-1` → `mAh*g^-1`，其中 `Ah` 按 3600 C 计。

## 指标 → 量纲类别 → 规范单位

| 指标键 | 中文 | 量纲类别 | 规范单位 | 合理区间（仅提示，不裁剪） |
|---|---|---|---|---|
| `band_gap` | 带隙 | energy_per_particle | `eV` | 0–15 |
| `electrical_conductivity` | 电导率 | conductivity | `S/cm` | 1e-12–1e+06 |
| `resistivity` | 电阻率 | resistivity | `ohm*cm` | 1e-08–1e+15 |
| `youngs_modulus` | 杨氏模量 | pressure | `GPa` | 0.001–1200 |
| `hardness` | 硬度 | pressure | `GPa` | 0.01–120 |
| `thermal_conductivity` | 热导率 | thermal_conductivity | `W/(m*K)` | 0.0001–5000 |
| `melting_point` | 熔点 | temperature | `K` | 100–4500 |
| `lattice_constant` | 晶格常数 | length | `angstrom` | 1.5–30 |
| `particle_size` | 粒径 | length | `nm` | 0.2–100000 |
| `density` | 密度 | density | `g/cm^3` | 0.05–25 |
| `specific_capacity` | 比容量 | capacity | `mAh/g` | 1–5000 |
| `current_density` | 电流密度 | current_density | `mA/cm^2` | 0.0001–2000 |
| `voltage` | 电压 | voltage | `V` | -5–100 |
| `efficiency` | 效率 | fraction | `%` | 0–100 |
| `seebeck` | 塞贝克系数 | seebeck | `uV/K` | -2000–2000 |
| `zt` | 热电优值 | dimensionless | `1` | 0–10 |
| `dielectric_constant` | 介电常数 | dimensionless | `1` | 1–1e+06 |
| `magnetic_moment` | 磁矩 | magnetic_moment | `uB` | 0–30 |
| `coercivity` | 矫顽力 | magnetic_field | `Oe` | 0–100000 |
| `saturation_magnetization` | 饱和磁化强度 | magnetization | `emu/g` | 0–300 |
| `concentration` | 浓度 | concentration | `mol/L` | 0–50 |
| `ph` | pH | dimensionless | `1` | -2–16 |
| `surface_area` | 比表面积 | specific_area | `m^2/g` | 0.01–4000 |
| `onset_potential` | 起始电位 | voltage | `V` | -5–10 |
| `transmittance` | 透过率 | fraction | `%` | 0–100 |
| `reflectance` | 反射率 | fraction | `%` | 0–100 |
| `absorption_coefficient` | 吸收系数 | absorption | `1/cm` | 1e-06–1e+08 |
| `wavelength` | 波长 | length | `nm` | 0.05–1e+06 |
| `frequency` | 频率 | frequency | `Hz` | 0.001–1e+15 |
| `time` | 时间 | time | `h` | 1e-06–1e+06 |
| `pressure` | 压力 | pressure | `MPa` | 1e-09–100000 |
| `temperature` | 温度 | temperature | `K` | 1–5000 |
| `specific_energy` | 比能量 | specific_energy | `Wh/kg` | 0.1–5000 |
| `coulombic_efficiency` | 库仑效率 | fraction | `%` | 0–120 |
| `retention` | 容量保持率 | fraction | `%` | 0–120 |
| `thermal_expansion` | 热膨胀系数 | thermal_expansion | `1/K` | 0–0.001 |
| `sheet_resistance` | 方阻 | sheet_resistance | `ohm/sq` | 1e-06–1e+12 |
| `mobility` | 迁移率 | mobility | `cm^2/(V*s)` | 1e-06–1e+06 |
| `carrier_concentration` | 载流子浓度 | carrier_concentration | `1/cm^3` | 1e-06–1e+24 |

## 量纲类别

| 类别 | 规范单位 |
|---|---|
| `energy_per_particle` | `eV` |
| `conductivity` | `S/cm` |
| `resistivity` | `ohm*cm` |
| `pressure` | `GPa` |
| `thermal_conductivity` | `W/(m*K)` |
| `temperature` | `K` |
| `length` | `nm` |
| `density` | `g/cm^3` |
| `capacity` | `mAh/g` |
| `current_density` | `mA/cm^2` |
| `voltage` | `V` |
| `fraction` | `%` |
| `seebeck` | `uV/K` |
| `dimensionless` | `1` |
| `magnetic_moment` | `uB` |
| `magnetic_field` | `Oe` |
| `magnetization` | `emu/g` |
| `concentration` | `mol/L` |
| `specific_area` | `m^2/g` |
| `absorption` | `1/cm` |
| `frequency` | `Hz` |
| `time` | `h` |
| `specific_energy` | `Wh/kg` |
| `thermal_expansion` | `1/K` |
| `sheet_resistance` | `ohm/sq` |
| `mobility` | `cm^2/(V*s)` |
| `carrier_concentration` | `1/cm^3` |
| `unknown` | `None` |
