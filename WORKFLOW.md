# Multisim 14（.ms14）文件编辑工作流

> 整理日期：2026-12-11
> 对象：用程序直接读写 NI Multisim 14.x 的电路文件 `.ms14`，在**不打开 Multisim** 的情况下改接线、加元件、改参数、改电位器和信号源设置，再交给用户在 Multisim 里验证。
> 来源项目：电子课实验二“路灯灯光控制”和实验一“传感器的放大电路设计”（三个放大电路）。
> 用途：以后任何 AI 拿到 `.ms14` 文件和实验要求，照这份文档就能做出同样的结果。

工具都在本文件夹：

| 路径 | 作用 |
|---|---|
| `scripts/ms14.py` | `.ms14` ⇄ XML 编解码（纯 Python，无依赖） |
| `scripts/msx.py` | XML 文本工具：按 ID 取块、读写属性、算引脚坐标、分配新 ID、ID 重映射 |
| `scripts/build_lib.py` | `Design`：从别的文件**复制元件**进来、画导线、建新网络、补齐元件编号表 |
| `scripts/edit_lib.py` | `Edit(Design)`：在用户画好的图上**删线、改接、加连接点、改值**；`set_pot()` 电位器；`set_fgen()` 信号源 |
| `scripts/validate.py` | 结构自检（引用、连线两端、节点与端口一致、PortID 等） |
| `scripts/wires.py` | 列出每根导线：ID、所属网络、两端接到哪个元件引脚或连接点、折点坐标 |
| `scripts/netlist.py` | 列出电路层的元件 → 端口 → 节点 |
| `scripts/geom.py` | 列出每个符号的变换矩阵和引脚绝对坐标 |
| `scripts/render.py` | 把图画成 SVG（元件框、引脚、导线、连接点、图纸边框），用来查越界和重叠 |
| `scripts/potscan.py` | 扫描若干文件里电位器的属性槽位（当初用来找“设定值存在哪”） |
| `scripts/gen_lib.py` | **从零生成**：空白图纸 + 器件库 + 自动布线，输入一份 JSON 描述，输出 `.ms14`（见第 10 节） |
| `scripts/compare_nets.py` | 比较两份设计的电气连接是否一致（不看布局、编号） |
| `library/` | 器件库：5 份真实 Multisim 文件（用户自己的实验文件）+ `parts.json`（器件类型 → 从哪份文件复制哪个元件） |
| `examples/gen_design1.json` | 从零生成实验一 Design1 的描述文件（已验证与原文件电气一致） |
| `examples/gen_allparts.json` | 器件库冒烟测试：15 种器件全部接一遍 |
| `examples/exp1_fix_l1.py` | 实验一的完整修改脚本（删线、改信号源接法、加旁路电容连线、改阻值、改信号源） |
| `examples/exp2_set_pots.py` | 实验二：改电位器设定 |
| `examples/exp2_make_modules.py` | 实验二：从参考文件复制元件、搭出模块 B/C/D 和最终版 |
| `sim/run.py` + `sim/*.lib` | ngspice 参考仿真（用同样的器件模型算出预期值，和用户在 Multisim 里的读数对照） |

所有脚本都用 `python3 -I` 运行（只依赖标准库）。

---

## 目录

0. 这份文档依据什么写成
1. 一次完整任务的标准流程
2. `.ms14` 文件格式
3. 常用操作怎么写（附代码）
4. 踩过的坑（症状 → 原因 → 修法）
5. Multisim 元件、仪器、分析的知识点
6. 验证：交付前和交付后
7. 和用户协作的方式
8. 两个实验的过程记录
9. 附录：命令速查
10. 从零生成 .ms14（没有原文件时）

---

## 0. 这份文档依据什么写成

| 来源 | 内容 | 可信度 |
|---|---|---|
| 本次会话记录 | 从拿到 `l2-Design1.ms14` 到实验一 Design3 测完的每一步，包括用户在 Multisim 里的截图反馈 | 高 |
| 用户反馈 | 打不开、崩溃、越界、电位器不生效、延时太长、示波器读数、交流扫描曲线等都是用户在 Multisim 14.3 实测后告诉的 | 高，是唯一的“真机”验证 |
| 回归测试 | 整理进仓库后，重新运行 `examples/` 里的脚本，输出与当时交付给用户的文件逐字节一致（随机 GUID 除外）；编解码往返一致 | 高 |
| 推断 | 格式里少数字段的含义（例如电位器 36/37 号槽位是什么开关）是对比文件猜出来的，只知道“这样写 Multisim 就认” | 中，文中标“推断” |

---

## 1. 一次完整任务的标准流程

```
拿到 .ms14 + 实验要求
  │
  ├─ 1. 解码：ms14.py d  →  XML
  ├─ 2. 看懂现有电路：netlist.py / wires.py / geom.py / render.py
  ├─ 3. 对照实验要求列出“要改什么”，先告诉用户（发现原图接错要指出来）
  ├─ 4. 写修改脚本（Edit 或 Design），一个功能一个函数
  ├─ 5. validate.py：新文件的报错种类不能比原文件多
  ├─ 6. 编码：ms14.py c  →  .ms14
  ├─ 7. ngspice 算预期值（sim/run.py 照样子改电路）
  ├─ 8. 交付：分模块文件 + 最终文件 + 说明文档（检验方法、预期读数表）
  └─ 9. 用户在 Multisim 实测 → 按截图修 → 重复 4–8
```

要点：

- **用户的原文件是基准。** 只改需要改的地方，其余每个字节保持不动。`msx.py` 全部是文本级操作，不经过 XML 解析器重写，就是为了这一点。
- **分模块交付。** 实验二交了 A/B/C/D 四个模块加一个最终版。用户逐个打开，哪个出问题就知道是哪部分，定位非常快（ERC 崩溃就是这样定位到“复制进来的元件”的）。
- **说明文档必须带预期数值。** 用户拿读数对表，一眼就知道对不对。数值来自 ngspice 和手算。
- 文件放进用户仓库对应的实验文件夹，同时把修改脚本放到 `tools/`，方便以后重做。

---

## 2. `.ms14` 文件格式

### 2.1 外层：压缩容器

```
"MSMCompressedElectronicsWorkbenchXML"   36 字节签名
uint32 解压后总长度, uint32 0
重复：uint32 本块解压长度, uint32 本块压缩长度, 压缩数据（PKWARE DCL implode）
```

- 压缩算法是 PKWARE Data Compression Library 的 implode（不是 zip 的 deflate）。`ms14.py` 用纯 Python 实现了 explode 和 implode，块大小 900000。
- 用法：`python3 -I ms14.py d in.ms14 out.xml`（解码），`python3 -I ms14.py c in.xml out.ms14`（编码）。
- 编码时每一块都会自动解一遍核对；已验证“解码 → 编码 → 解码”逐字节一致，Multisim 14.3 能正常打开。

### 2.2 内层：XML 的三大部分

| 部分 | 内容 |
|---|---|
| 图纸对象 `<Objects>` | 元件符号 `CIIT…SymbolComp`、导线 `CIITLinkComp`、连接点 `CODPinComp Mobility="0"`、网络名文字 `CODNodeTextComp` |
| `<ReferencedComponents>` | 导线端点 `CODPinComp Mobility="1"` 的完整定义，以及所有导线、连接点、已连接的引脚的**存根** `<Item ID=".." Class=".."/>` |
| 电路层 `CiCircuit` 及其前面的 `Ci*` 项 | `CiComponent`（元件、参数、模型引用）、`CiPort`（引脚 → 所在节点）、`CiNode`（节点 → 端口列表）、`CiModel`（SPICE 模型或子电路文本） |

此外还有几张“账本”，加元件时都要补：

- `ComponentPins`：每个元件实例 GUID 的每个引脚，带 `lastnet`。
- `RefDesGUIDsForSave`、`CIRToInfoMap`、`RefDesPrefixUsageMap`：元件编号（R1、U3A…）的登记。
- `NetLabels`：每根导线的 `NetModifier` GUID 都要有一条 `CSchDesignNetLabel`。
- `CNetPropertyHandler`：每个新网络名一条带随机 `NI_EWB_NET_GUID` 的记录。

### 2.3 对象之间怎么互相引用

| 引用 | 写在哪 | 指向 |
|---|---|---|
| 导线两端 | `CIITLinkComp Connect1/Connect2` | 端点 `CODPinComp`（Mobility=1） |
| 端点连到什么 | 端点的 `<ConnectList>` | 元件引脚 `CIITPinConnectorComp` 或连接点 `CODPinComp`（Mobility=0） |
| 反向 | 引脚、连接点的 `<ConnectList>` | 连到它的所有端点（**双向都要写**） |
| 导线属于哪个网络 | `CIITLinkComp Node / NodeText` | `CiNode`；`CODNodeTextComp`，后者的 `<Links>` 列出本网络所有导线 |
| 符号 ↔ 元件 | 符号的 `CiComponent=`；元件的 `SymCompID=` | 互指 |
| 引脚符号 ↔ 端口 | `CIITPinSymbolComp PortID=` | 本元件的 `CiPort` |
| 端口 ↔ 节点 | `CiPort <Nodes>` 与 `CiNode <Ports>` | 互指 |

- 数字 ID 全文件唯一。新 ID 用 `IdAlloc` 分配：从 700000000 起，每次加 8，并跳过所有已出现的值。
- 坐标单位：图纸是 A4 横向 1052 × 744，栅格为 9。导线只能横平竖直，端点坐标必须**正好等于**引脚坐标。引脚绝对坐标由 `msx.pins_of_symbol()` 算（符号变换 × 引脚变换 × 连接器变换 × 中心点）。
- 文本前缀：字符串属性值都带 `&amp;ASC`（普通文本）或 `&amp;UNI…_uc…`（带单位的显示文本）。改值时两处都要改，例如 `&amp;ASC5.1k"` 和 `&amp;UNI5.1k_uc103a9`。

---

## 3. 常用操作怎么写

先解码，再看清楚现有结构：

```bash
python3 -I scripts/ms14.py d design.ms14 d.xml
python3 -I scripts/wires.py d.xml      # 每根线：ID 网络 [起点接谁] -> [终点接谁] 折点
python3 -I scripts/netlist.py d.xml    # 元件 → 端口 → 节点
python3 -I scripts/geom.py d.xml       # 引脚绝对坐标、连接点坐标
python3 -I scripts/render.py d.xml d.svg   # 看布局
```

`wires.py` 的一行长这样，后面要用的导线 ID、网络 ID、连接点 ID 都从这里抄：

```
476017152 net 4 131534488 ['XFG1.1@(117,261)'] -> ['J113090400@(117,342)'] (117,261) (117,342)
```

### 3.1 改用户画好的图（`Edit`）

完整例子见 `examples/exp1_fix_l1.py`。

```python
import sys; sys.path.insert(0, 'scripts')
from edit_lib import Edit, set_pot

E = Edit(open('d.xml', newline='').read())      # newline='' 保留原换行
GND, N5 = '249165576', '252427368'               # CiNode 的 ID，从 wires.py 抄

E.delete_link('253367504')          # 删一根线：两端端点、反向引用、网络标签、NodeText 登记、存根全部清掉
E.delete_junction('112742480')      # 删一个已经没线连着的连接点
E.port_move(E.port('XFG1', '3'), None)   # 电路层：把信号源 "−" 端从原节点摘掉（悬空）
E.drop_stub_if_free(E.pin('XFG1', '3')[0])

# 新导线：折点列表，起点、终点各是 ('pin', 元件名, 引脚名) 或 ('junc', 连接点ID)
E.connect([(171, 234), (171, 414), (378, 414)], ('pin', 'XFG1', '2'), ('junc', '250172632'), GND, '0')
jp = E.new_junction((135, 234))     # 新连接点（三根线交汇处必须有）
E.connect([(135, 234), (153, 234)], ('junc', jp), ('pin', 'XFG1', '1'), N5, '5')
E.finish()                          # 写入存根；所有 connect 之后调用一次

E.set_lastnet('XFG1', '1', '5')     # ComponentPins 账本里的 lastnet（地、电源写 ''）
E.replace_in_comp('R4', [('&amp;ASC5K1"', '&amp;ASC5.1k"'), ('&amp;UNI5K1_uc103a9', '&amp;UNI5.1k_uc103a9')])
E.set_fgen(0.5e-3, 10e3)            # 函数发生器：正弦，峰值 0.5 mV，10 kHz
x = set_pot(E.x, 'R2', 75)          # 电位器设定 75 %
open('f.xml', 'w', newline='').write(x)
```

注意：

- `connect` 会自动把引脚所在端口移到指定节点，所以导线和电路层始终一致。
- 一根线删掉后，如果某个网络一根线都不剩，`Edit` 仍记得它的 NodeText（构造时缓存），可以继续往这个网络接线。
- 折点第一个和最后一个必须正好是引脚或连接点坐标，否则 `assert` 报错；坐标从 `wires.py` 或 `geom.py` 抄。

### 3.2 从别的文件复制元件进来（`Design`）

完整例子见 `examples/exp2_make_modules.py`。用户文件里没有的元件（万用表、开关、二极管、电容），从另一个**真实的 Multisim 14 文件**（“供体”）复制，不要手写。

```python
from build_lib import Design
D = Design(base_xml, [donor1_xml, donor2_xml])   # 后面的参数用来避开它们的 ID
c = D.clone(donor1_xml, 'C2', 'C1', delta=(dx, dy), src_tag='donor1', sym_text='C1')
# 想让某个引脚落在指定坐标：先 clone 一次读出引脚位置，算出 delta，再 clone 一次（见 place()）
net = D.new_net('7', template_node_id)           # 新网络；template 随便取一个现有 CiNode
D.wire([(666, 432), (666, 450)], ('pin', c, '1'), ('junc', jid), net)
D.commit(c, 'C1', None, 'C', 1)                  # 写入文件并补齐编号账本
D.finish_nets()
assert not D.pending
```

`clone` 做的事：

- 给符号、元件、端口里定义的每个 ID 换新号，`PortID` 也一起换（漏了会让 ERC 崩溃，见 4.3）。
- 换新的 InstanceID 和电源符号 GUID。
- 断开所有引脚的连接，清空端口的节点。
- 供体用到的 `CiModel` 只复制一次，并登记到电路的 Models 列表。
- `delta` 用来平移符号；动画符号（LED 等）单独处理。

### 3.3 改参数

| 要改什么 | 怎么改 |
|---|---|
| 电阻、电容值 | `replace_in_comp` 或 `res_val`：`&amp;ASC旧值"` 和 `&amp;UNI旧值_uc…` 两处都换 |
| 电源电压 | VCC 元件里 `<Item Value="&amp;ASC5.0"/>` 和显示文字 `Output="&amp;ASC5.0V"` |
| 电位器设定 | `set_pot(x, 'R2', 40)`：属性槽 36、37 写 1，46 写百分比，并改符号旁的“50 %”文字 |
| 函数发生器 | `set_fgen(峰值, 频率)`：改它 `CiModel` 子电路里 `vfgen_src_positive` 和 `vfgen_src_negative` 两行 |

---

## 4. 踩过的坑

### 4.1 电位器设定改了不生效

- **症状**：只改了符号旁显示的“40 %”，打开后仍是 50 %。
- **原因**：显示文字只是缓存，Multisim 读的是 `CiComponent <Attributes>` 列表里的第 46 个槽位。没设定过的电位器，这个槽位是空的 `<Item/>`。
- **修法**：找一个电位器被调过的真实文件（用户的参考文件里有一个 0 %），用 `potscan.py` 对比，发现 36、37 号槽位是 `CiaDOUBLE 1`、46 号是百分比。三个都写上（`set_pot`）后生效。36/37 的具体含义属于推断。

### 4.2 元件跑到图纸外

- **症状**：用户截图里万用表在左边界外，延时电路超出下边界。
- **修法**：交付前一律用 `render.py` 出 SVG 看一眼（图纸 1052 × 744，虚线框是可用区），转成 PNG 发给自己检查。

### 4.3 电气规则检查（ERC）时 Multisim 崩溃

- **症状**：模块 A、C 正常；B、D 和最终版点 ERC 直接崩溃，但仿真能跑。
- **原因**：复制来的元件，其引脚符号 `CIITPinSymbolComp` 的 `PortID` 仍指向供体文件里的端口编号。仿真不用这个字段，ERC 会用，于是访问到不存在的端口。
- **修法**：`IdAlloc.ATTRS` 里加上 `PortID`，`remap_ids` 就会一并改写；`validate.py` 增加 `check_portids`。
- **教训**：复制对象时，所有“看起来像 ID 的数字属性”都要列进重映射表；不确定时 grep 一遍新块里的所有数字属性，确认每个都能在本文件里找到定义。

### 4.4 删导线后留下孤儿

- **症状**：脚本自检报“unresolved refs”。
- **原因**：
  - `<ReferencedComponents>` 里每根导线都有一个存根 `<Item ID=… Class="CIITLinkComp"/>`，删线时漏删了。
  - 删的是某个网络唯一的一根线时，它的 `NodeText` 也就查不到了，后面再往这个网络接线就丢了网络名。
- **修法**：`delete_link` 同时删存根、网络标签、`NodeText` 里的登记；`Edit` 构造时缓存“节点 → NodeText”；`connect` 新线时补存根。
- **检查**：存根数 = 导线数。

### 4.5 信号源接法：“+” 端输出成了 2 倍幅值

- **症状**：实验一原图里信号源 “−” 接地、COM 悬空，输出幅值是面板设定的 2 倍。
- **原因**：函数发生器 XFG1 的模型是两个源串联：
  - `vfgen_src_positive 3 2 …`（“+” 对 COM）
  - `vfgen_src_negative 2 1 …`（COM 对 “−”）
  - 子电路节点 1 2 3 = 引脚 “−” COM “+”。
  - 所以 “−” 接地时，“+” 对地是两个源相加。
- **修法**：**COM 接地，“−” 悬空，“+” 出信号**。

### 4.6 数值后缀

- Multisim 里 `m` = 毫（10⁻³），`M` = 兆（10⁶）。实验一 Design2 的 R5 写成 `1m`，实际是 1 mΩ，应为 `1M`。
- `5K1` 这种写法有歧义，统一写成 `5.1k`。

### 4.7 F5 反复弹出直流工作点报告

- **原因**：上一次做了 DC Operating Point 分析后，“运行”按钮绑定到了这个分析上。
- **修法**：Simulate → Analyses → Interactive Simulation，切回交互仿真，再按 F5。

### 4.8 仿真时间 ≠ 真实时间

- **症状**：实验二延时熄灭看起来要等很久。
- **原因**：仿真比实时慢。
- **修法**：看窗口右下角的仿真时间来判断延时长短。实验二中，用户要求把 C1 从 10 µF 改成 1 µF，等待时间缩短到原来的 1/10。

### 4.9 Multisim 打开文件后重新编号节点

- **症状**：脚本里节点叫 4，用户界面里叫 5；交流扫描的表达式写成了“输入 / 输出”，读到的是增益的倒数（AD620 读到 0.436 = 1/2.29）。我当时误把倒数曲线在高频的上翘判断成“模型假尖峰”，这个判断是错的。
- **修法**：
  - 节点号永远以用户界面为准：选项 → 电路图属性 → 网络名称 → 全部显示。
  - 说明文档里写上**自检**：中频读数应等于理论增益；读到它的倒数，就是分子分母写反了。
- **教训**：读到“非物理”的曲线时，先怀疑表达式、接线和节点号，再怀疑模型。

### 4.10 不要逐字节对比来判断“对不对”

`validate.py` 跑用户的原文件，本身就会报一些 Multisim 自己写出来的“问题”，例如：

- VCC、地符号的 SymCompID 不一致；
- 引用了 `'0'`；
- 多个 VCC 或地符号各自成网。

这些都是正常的。判断标准是：**修改后的文件不出现原文件没有的报错种类**。

---

## 5. Multisim 元件、仪器、分析的知识点

### 5.1 仪器引脚

| 仪器 | 引脚号 → 含义 |
|---|---|
| 函数发生器 XFG1 | 1 = “+”，2 = COM，3 = “−”。正常用法：COM 接地，“+” 出信号 |
| 示波器 XSC1 | 1 = A+，2 = B+，4 = A−，5 = B−，3/6 = 外触发。A−、B− 都接地 |
| 万用表 XMM | 1 = +，2 = −；面板里选 V/A 和 直流/交流 |

函数发生器的设置存在它的 `CiModel` 子电路文本里：

```
vfgen_src_positive 3 2 dc 0 ac A sin(0 A F 0)
vfgen_src_negative 2 1 dc 0 ac A sin(0 A F 0)
```

A = 峰值，F = 频率，用 `%.18e` 格式写。

### 5.2 教用户读数时要讲清的几点

- **示波器读峰峰值**：
  - 先按 F6 暂停，把 T1 拖到波峰、T2 拖到波谷。
  - 读数表里 **T2−T1 那一行**就是两路的峰峰值，两者相除即增益。
  - 不能用单点读数相除：输出常带直流偏移，例如 AD620 有约 0.23 mV。
- **波形一直在动**：触发设为 None 时会这样。改成触发通道 A 或 B、上升沿、电平 0、Normal 或 Auto；或者直接 F6 暂停。
- **交流扫描（AC Sweep）**：
  - 实验一三个电路统一用 0.01 Hz～100 MHz、十倍频、每十倍频 50 点、纵轴线性。
  - 输出页添加表达式 `V(输出)/V(输入)`，节点号按界面显示的来。
- **游标读截止频率**：
  - Grapher View 里先点幅频图，再点 Cursor → Show cursors。
  - 在游标上右键 → Set Y_Value =>，输入“中频增益 × 0.707”，此时游标的 x 就是 fH（或 fL）。
- **输入电阻**：
  - 在信号源 “+” 和放大器输入之间串一个已知电阻 Rs。
  - 增益不变，所以输出缩小的比例等于输入缩小的比例：Ri = Vo′ / (Vo − Vo′) × Rs。
  - 也可以用“半压法”：调电位器使输出减半，此时 Ri = Rs。
- **输出电阻**：
  - 在输出端对地接 1 kΩ 负载，Ro = (Vo / VoL − 1) × 1 kΩ。
  - 算出略为负数是读数误差，记为 Ro ≈ 0。
- **接线检查**：两根线交叉处有红色圆点才算连接，没有圆点就只是跨过。元件压在导线上也不算连接。

### 5.3 器件模型

`sim/*.lib` 是从用户的 Multisim 文件里提取的 2N2222、IRF540、AD620 模型，名字改成了简单名称。

- ngspice 的结果和 Multisim 基本一致，可以作为“预期值”写进说明文档。
- 用户的实测值：AD620 增益 2.29、2.295，示波器峰峰值 227.7 µV / 99.2 µV，都和 ngspice 一致。

---

## 6. 验证：交付前和交付后

**交付前（自己做）**

1. `validate.py 新.xml --ref 供体.xml`：
   - 没有比原文件更多的报错种类；
   - `PortID check: OK`；
   - 没有从供体泄漏过来的 GUID。
2. 存根数 = 导线数；每个新连接点至少连了两根线。
3. `render.py` 出图，确认元件都在图纸内、导线没有斜线、引脚都连上了。
4. 编码后再解码，确认逐字节一致（`ms14.py` 编码时已自动检查）。
5. ngspice 算出静态工作点、增益、输入输出电阻、截止频率，写进说明文档的预期表。

**交付后（让用户做，按顺序）**

1. 能否打开；如果报错，报错原文是什么。
2. 看图：元件位置、连线、参数、电位器百分比是否正常。
3. 工具 → 电气规则检查：不崩溃，没有 Error。
4. 仿真 → 分析 → 直流工作点：把读数和说明文档里的预期表对照（这是最客观的一步）。
5. 交互仿真、示波器、交流扫描：读数和预期表对照。

---

## 7. 和用户协作的方式

- 全程用中文。用户是学生，对 Multisim 操作不熟：
  - 每一步写到“点哪个菜单、填什么数、读哪一行”；
  - 给出预期数值，让用户自己能判断对不对。
- 用户发截图时：先说结论（对或不对），再说下一步。
- 发现自己之前说错了，直接承认并更正，同时更新仓库里的说明文档。
- 交付物放在用户的作业仓库 `Lx050/-` 中，分别是 `实验一/` 和 `实验二/`，每个实验包括：
  - `.ms14` 文件（实验二是分模块文件加最终版）；
  - `实验X说明.md`：改了什么、怎么检验、预期数值、报告用的表；
  - `tools/`：本次用到的修改脚本。
- 不确定的地方（例如格式字段的含义）直接说“这是推断，请打开验证”，并告诉用户需要反馈什么。

---

## 8. 两个实验的过程记录

### 8.1 实验二 路灯灯光控制（LM393 比较器 + 电桥 + 人体感应延时）

1. **要求**：按实验书的步骤补全用户的 `l2-Design1.ms14`，包括：
   - 电位器设定；
   - 电桥电压测量用的万用表；
   - “天黑灯亮”逻辑；
   - 人体感应延时电路：开关、二极管、电容、电阻和第二片 LM393。
2. **做法**：
   - 写了 `exp2_set_pots.py` 改电位器。
   - 写了 `exp2_make_modules.py`，从两个参考文件复制元件，分别生成模块 B、C、D 和最终版。
3. **用户反馈与修正**：
   - 越界：重新布局。
   - 电位器不生效：改写 36、37、46 号槽位。
   - B、D 两个模块 ERC 崩溃：重映射 PortID。
   - F5 弹报告：切回交互仿真。
   - 延时长：C1 改为 1 µF。
4. **最终实测**：V(8) = 2.50 V，V(7) = 34 mV，V(3) = 64 mV；ERC 不崩溃；延时熄灭正常（1 µF 时约 5.4 s 仿真时间）。

### 8.2 实验一 传感器的放大电路设计（三个电路）

用户上传了 `l1-Design1/2/3.ms14` 和实验书。我核对原图后修正如下（`exp1_fix_l1.py`）：

| 文件 | 电路 | 修正 |
|---|---|---|
| Design1 | 2N2222 共射，VCC 12 V，输入 10 kHz、1 mVpp | 信号源改成 COM 接地；输入同时接示波器 A 和 C1；发射极接旁路电容 C2；R4 由 `5K1` 改为 `5.1k`；R5 由 1k 改为 10k，用于半压法测 Ri |
| Design2 | IRF540 场效应管，VCC 20 V，输入 1 kHz、1 mVpp | 信号源改成 COM 接地；接示波器；R5 由 `1m` 改为 `1M`；VCC 由 5 V 改为 20 V |
| Design3 | AD620 仪表放大器，±5 V，R2 为 51 k 电位器调到 75 %，输入 1 Hz、0.1 mVpp | 只改信号源设置 |

ngspice 预期值（写在用户仓库 `实验一/实验一说明.md`）：

- **共射**：
  - 增益约 136（反相），接 1 kΩ 负载后约 28.7；
  - Ri ≈ 2.9 kΩ，Ro ≈ 3.7 kΩ；
  - fL ≈ 46 Hz，fH ≈ 6.9 MHz。
- **场效应管**：
  - 增益约 606，接 1 kΩ 负载后约 54.7；
  - Ro ≈ 10 kΩ；
  - Ri 随频率变化很大（米勒效应）。
- **AD620**：
  - 增益 G = 1 + 49.4k / RG：75 % 时 2.29，25 % 时 4.88，100 % 时 1.97；
  - Ri = 10 kΩ（由输入端对地的 R1 决定），Ro ≈ 0；
  - fH ≈ 1 MHz。

用户在 Multisim 里已完成 Design3 的全部测量，读数都和预期一致：

- 增益 2.29；
- 带负载增益 2.295，Ro ≈ 0；
- 串 10 kΩ 测得 Ri ≈ 10 kΩ；
- 交流扫描平台 2.2915。

Design1、Design2 的测量步骤已经写给用户，测量由用户继续进行。

---

## 9. 附录：命令速查

```bash
cd multisim-ms14
python3 -I scripts/ms14.py d in.ms14 work/d.xml          # 解码
python3 -I scripts/wires.py work/d.xml                    # 看导线
python3 -I scripts/netlist.py work/d.xml                  # 看网表
python3 -I scripts/render.py work/d.xml work/d.svg        # 出图
python3 -I my_fix.py                                      # 自己的修改脚本（照 examples/ 写）
python3 -I scripts/validate.py work/d.xml work/f.xml      # 原文件和新文件都跑，对比报错种类
python3 -I scripts/ms14.py c work/f.xml out.ms14          # 编码
cd sim && python3 -I run.py                               # ngspice 参考值（需 apt install ngspice）
```

SVG 转 PNG（可选，自己看图用；用 Playwright 截图）：

```bash
node -e "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();await p.goto('file://'+process.argv[1]);await p.screenshot({path:process.argv[2],fullPage:true});await b.close()})()" $PWD/work/d.svg work/d.png
```

**重现本次结果**：
- 把用户的原文件解码到工作目录；
- 运行 `python3 -I examples/exp1_fix_l1.py 工作目录`（或实验二的两个脚本）；
- 输出与当时交付的文件一致（随机 GUID 除外，已回归验证）。
- 注意：`examples/` 里的导线、节点 ID 是那几份具体文件里的，换文件要重新用 `wires.py` 查。

---

## 10. 从零生成 .ms14（没有原文件时）

用户只给电路图或实验要求、手里没有 `.ms14` 时，用 `scripts/gen_lib.py` 生成。

### 10.1 原理

1. **空白图纸**：`make_blank()` 拿一份真实文件（默认 `library/exp1_design1.ms14`），删掉所有元件、导线、连接点、网络、模型和各张账本里的条目，只保留 Multisim 自己的图纸设置。这样不用手写那一大堆设置。
2. **器件库**：每种器件都从真实文件里复制（`Design.clone`），所以符号、引脚、模型都是 Multisim 原生的。`library/parts.json` 记录器件类型到“哪份文件的哪个元件”的对应关系。
3. **自动布线**：
   - 两个引脚的网络画一根折线。
   - 三个及以上的引脚：中间的引脚旁放连接点，依次串起来。
   - 每根线在若干 L 形、Z 形候选路径里打分选最好的：穿过元件体、压到别的引脚或连接点、和已有导线重叠都会被重罚，交叉轻罚。
4. **电源和地**：写在 `vcc` / `vee` / `gnd` 里的引脚，各自就近画一个电源或地符号（和 Multisim 里手画的习惯一样），会自动避开已有元件。
5. **参数**：阻值、容值（`value`）、电源电压（`supplies`）、电位器百分比（`pots`）、信号源（`fgen` = [峰值, 频率]）。

### 10.2 器件库现有类型

| 类型 | 器件 | 来源 |
|---|---|---|
| `RES_H` / `RES_V` | 电阻，横放 / 竖放（引脚 1 在左 / 上） | 实验一 |
| `CAP_H` / `CAP_V` | 电容，横放 / 竖放 | 实验一 |
| `POT_H` / `POT_V` | 电位器，横放 / 竖放 | 实验一、二 |
| `NPN_2N2222` | 三极管 2N2222（C/B/E） | 实验一 |
| `NMOS_IRF540` | MOS 管 IRF540（D/G/S） | 实验一 |
| `INA_AD620` | 仪表放大器 AD620 | 实验一 |
| `CMP_LM393` | 比较器 LM393 的 A 单元 | 实验二 |
| `LED_V`、`DIODE_1N4001_V`、`SPDT` | LED、二极管、单刀双掷开关 | 实验二 |
| `XFG`、`XSC`、`XMM` | 函数发生器、示波器、万用表 | 实验一、二 |
| `VCC`、`VEE`、`GND` | 电源、负电源、地 | 实验一 |
| `RELAY_EDR201A05_H`、`RELAY_NC_H` | 继电器 EDR201A05（常开）、常闭继电器符号（C1/C2/L1/L2，横放） | 实验三 |
| `ISRC_V` | 独立电流源（竖放） | 实验三 |
| `ZENER_1N4733A_V`、`ZENER_1N4735A_V` | 齐纳二极管 1N4733A（5.1 V）、1N4735A（6.2 V），竖放 | 实验三 |
| `CMP_LM339`、`OPAMP_LM358` | 比较器 LM339、运放 LM358 的 A 单元 | 实验三 |

**缺器件时**：
- 请用户在 Multisim 里新建一个文件，放上缺的元件（方向摆成需要的样子），保存发来。
- 把它放进 `library/`，在 `parts.json` 里加一行：`donor` 写文件名（不带 `.ms14`），`comp` 写元件名，`refdes` 写编号，`prefix` 写编号前缀，`pins` 写引脚名。
- 元件的方向固定为原文件里的方向（生成器目前不做旋转），需要横竖两种就各放一个。

### 10.3 描述文件怎么写

见 `examples/gen_design1.json`：

```json
{
  "parts": [ {"type": "RES_V", "name": "R1", "at": [378, 414], "value": "10k"}, ... ],
  "nets":  { "base": ["R5.2", "R2.2", "R1.1", "Q1.B"], ... },
  "vcc": ["R2.1", "R4.1"],
  "gnd": ["R1.2", "R3.2", "XFG1.2", "XSC1.4", "XSC1.5"],
  "supplies": {"VCC": 12},
  "pots": {"R5": 0},
  "fgen": [0.0005, 10000]
}
```

- `at` 是元件**第一个引脚**的坐标，必须是 9 的倍数。图纸 1052 × 744，可用区约 27～1025 × 27～717。
- 布局建议：信号从左到右；电源在上、地在下；元件之间留 3～5 格（27～45）。
- 函数发生器 `XFG1.2`（COM）接地，`XFG1.1`（+）出信号；示波器 `XSC1.4`、`XSC1.5` 接地（见 5.1）。
- 值的写法：`5.1k`、`10u`、`1M`（`m` 是毫，见 4.6）。

运行：

```bash
python3 -I scripts/gen_lib.py 描述.json 输出.ms14     # 打印网络名 -> 节点号
python3 -I scripts/validate.py 输出.xml               # 想自检就先输出 .xml 再编码
python3 -I scripts/render.py 输出.xml 输出.svg        # 看布局
```

### 10.4 生成后的检查

1. `validate.py`：只允许出现 `unresolved refs ['0']`（用户原文件也有）；`PortID check: OK`。
2. `compare_nets.py`：生成结果的电气连接和描述文件一致（`examples/gen_allparts.json` 的测试就是这么做的）。如果是重画已有电路，直接和原文件比。
3. `render.py` 出图看一眼：没有穿过元件的线，电源符号没有压在元件上。不满意就调 `at` 坐标再生成。
4. 交给用户在 Multisim 里按第 6 节检验。

### 10.5 已验证到什么程度

- `examples/gen_design1.json` 从零生成的 Design1：
  - 与用户原文件**电气连接完全一致**（`compare_nets.py`：8 个网络相同）；
  - 元件值、12 V 电源、电位器 0 %、信号源 1 mVpp / 10 kHz 都已写入；
  - 自检无新增报错。
- 15 种器件的冒烟测试：连接与描述完全一致，自检无新增报错。
- **还没有在 Multisim 里打开验证**：文件已放在用户仓库 `实验一/l1-Design1_从零生成测试.ms14`，等用户反馈。验证通过后在这里补一条记录。

### 10.6 只能输出文字的 AI 怎么办

`.ms14` 是二进制文件，压缩包也是。不能运行代码的 AI 两种格式都输出不了，所以压缩包解决不了这个问题。

做法：
- 让它只输出**描述文件（JSON 文本）**。
- 用户在自己电脑上运行一条命令转换：`python gen_lib.py 描述.json 输出.ms14`（Windows 可用 `py -3`）。
  - 前提：装了 Python 3（只用标准库），并把本文件夹 `multisim-ms14/` 下载到本地。
- 能运行代码的 AI，直接运行这条命令生成文件。

压缩包只用于**一次交付多个文件**（分模块文件、最终版、说明文档）。

