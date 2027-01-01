# 随盒 · Carefree Box

> **2027-01-01 选定 F 为主设计方向。** [外形、三维试用与结构验证](form/README.md)。下载 [外观构建](https://github.com/NopantsNobra/carefree-box/actions/workflows/form.yml) 的 carefree-form-study，打开 forms.html 并选择「试用 F」。A/B/C 仍可对比。当前只确认布局方向，继续零采购。

> **2026-12-31 重新立项评估，全部硬件暂停采购。** 旧清单、设计决定和测试仅作对照。需求评估、交互试用、软硬件模拟和逐项采购必要性论证完成前，连首块主控也不买。进入 [零采购试用台](rethink/index.html)。

**[独立评估、P0–P3、硬件对照及采购论证](rethink/README.md)** · [联合验证结果](evidence/verification-rethink.json)

下载仓库后直接打开 `rethink/index.html`，也可从 [试用版构建](https://github.com/NopantsNobra/carefree-box/actions/workflows/zero-buy.yml) 下载试用台与带预算试算的离线评估报告。

**[F 主方案 · 拨杆、双键与旋钮](form/README.md)** · [外观预览构建](https://github.com/NopantsNobra/carefree-box/actions/workflows/form.yml) · 仅供比较，不用于开孔或制板。

真实需求手记与练习分别统计。优先试已有键盘，盲操或物理断麦确有必要时再单独论证。任何模拟结果均不会自动批准采购。

## V3.1 历史基线

有线桌面物理控制盒：5 个保持式三位开关、8 颗 RGB 光效、Windows 声音/屏幕/投影/重启及麦克风物理隐私目标。V3.1 封存为 **PCB 前工作台对照**，不是已验收产品。

- [产品沟通手册](01-智能桌面控制盒-沟通手册-V3.1.md) · [开发手册](02-智能桌面控制盒-开发手册-V3.1.md) · [硬件提案](03-智能桌面控制盒-硬件设计提案-V3.1.md)
- [PRD 工作包](05-智能桌面控制盒-PRD拆解书-V3.1.md) · **[旧台架 BOM 与接线（D-14，暂停）](hardware/BENCH_BOM_WIRING.md)** · [历史采购清单](06-智能桌面控制盒-M2台架采购清单-V3.1.md)
- [离线交互原型](prototype/index.html) · [宿主程序](host_agent/README.md) · [Pico 固件](firmware/README.md)
- **[电路仿真报告](hardware/simulation/README.md)** · **[PCB 前评审包](hardware/PRE_PCB.md)** · [台架验收单](hardware/BENCH_TESTS.md) · [证据门禁](hardware/gate.json)

- **[合成音频、麦克风电平及三维预装配](hardware/PREBUY_REVIEW.md)** · **[个人 DIY 低返工 / 零采购路线](hardware/DIY_PREBUY.md)**

## 验证入口

```sh
python -m unittest discover -s . -t . -p 'test_*.py' -v
sh scripts/test_firmware.sh
python scripts/virtual_bench.py # 真实 C 固件 + Python 宿主，需 cc
python scripts/prebuy_models.py # 结构包络与音频时钟模型
python scripts/simulate_bench.py # 需要 libngspice0
python scripts/check_mic_path.py # SEN0526 与 AXC 候选，需 libngspice0
python scripts/assembly.py --out /tmp/carefree-assembly # 需 cadquery==2.7.0
sh scripts/test_usb.sh /path/to/pico-sdk/lib/tinyusb # SDK 2.1.1 的子模块
python scripts/check_pcb_gate.py
```

软件测试只能证明协议和逻辑，不代表 Windows 实机操作、真实电路、电流、隐私隔离或制造通过。台架默认不执行 Windows 操作、不启用 LED 电源及麦克风；真实重启禁用。门禁明确保留物理/评审阻塞，全部具备证据才进入 PCB 布线。
