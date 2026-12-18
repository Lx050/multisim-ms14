# 实验四：一键生成与 Multisim 验收

## 生成十进制和八进制版

1. 准备之前可运行的原生三端 XFG、单数码管十六进制底稿。不用重新接电路，不要把十进制成品、元件供体或 .cir 当底稿。脚本针对本文档的底稿图纸布局及 U1～U8 编号，不是任意原理图的通用布线器。底稿不公开上传。
2. 在仓库根目录打开终端。确认 `scripts/build_lab4.py` 和 `library/实验4--元件.ms14` 存在。供体用仓库版即可，不用另改。
3. 运行下面这一行。把引号中的「基础版.ms14」换成你实际的文件路径，其他值不动。输出目录不存在会创建，已有同名输出会报错，不会覆盖原件或成品。

```text
python -I scripts/build_lab4.py --baseline "基础版.ms14" --mode both --output-dir "out-lab4"
```

如果 Windows 终端只识别 Python Launcher，把开头 `python` 换为 `py -3`；macOS/Linux 也可以用 `python3`。参数 `--mode both` 同时生成两个文件；只生成一个时，把 `both` 换成 `decimal` 或 `octal`。不传 `--donor` 使用仓库里的 74LS160D 供体。

成功后，终端会列出 `out-lab4/lab4-decimal.ms14`、`out-lab4/lab4-octal.ms14`，以及静态检查通过。脚本先核对原始接线，再比较新增诊断、仪器参数、封装编解码和输出位权。若报布局不匹配，请换回对应的原生底稿，不要强行跳过校验。仍须完成下一节。

## 八进制在 Windows Multisim 实跑

1. 启动 Windows Multisim，点顶部 **File → Open**，进入刚才的输出目录，打开 `lab4-octal.ms14`。先不要点 Run；若当前正在仿真，先点顶部红色 **Stop**。
2. 在图纸左边双击 **XFG1**，在仪器面板选 **Square wave（方波）**，即方形波形图标。按标签核对：**Frequency** 数值填 `44`、单位选 **Hz**（不要选 fHz）；**Duty cycle** 填 `50 %`；**Amplitude** 填 `1.25 Vp`；**Offset** 填 `+1.25 V`。选中方波后，点击 [**Set Rise/Fall Time**](https://www.ni.com/docs/en-US/bundle/multisim/page/topics/function-generator-settings.html)，把弹窗里的**上升时间**和**下降时间**分别设为 `10 ns`（若字段单位固定为秒，则两项都填 `0.000000010 s`）。确认并关闭弹窗，再关闭仪器面板。其他选项和接线不动。
3. 在图纸左边双击 **XFG2**，同样选 **Square wave（方波）**。**Frequency** 数值填 `1`、单位选 **Hz**；**Duty cycle** 填 `1 %`；**Amplitude** 填 `1.25 Vp`；**Offset** 填 `+1.25 V`。点 **Set Rise/Fall Time**，**上升时间**和**下降时间**各为 `10 ns`（若字段单位固定为秒，则两项都填 `0.000000010 s`）。确认并关闭弹窗，再关闭仪器面板。其他选项和接线不动。
4. 点顶部 **Simulate → Analyses and Simulation**，如果此前在跑扫描，切回 **Interactive Simulation**。点绿色 **Run**。观察至少两个仿真秒，不看刚启动的一瞬间。高位在左下，低位在右上；按高位、低位读，44 Hz 理论显示八进制 **13**。
5. 点红色 **Stop**，双击 **XFG1**，只改 **Frequency** 数字，单位仍是 **Hz**，其余保持。改成 `32` 后运行，理论 **10**；再停下，改成 `64` 后运行，理论 **20**。原实验可能有相邻计数跳动，尤其在进位边界；记下主要读数和偶发值。最后用 **File → Save As** 另存已验证版，不覆盖仓库底稿。
6. 若 44 Hz 没有主要显示 13，先停仿真，双击 **XFG1** 再核对 **Frequency**：数值 `44`、单位 **Hz**。然后在顶部菜单点 [**View（视图）→ SPICE Netlist Viewer**](https://www.ni.com/docs/en-US/bundle/multisim/page/topics/view-menu.html)（不在 **Tools**）。若网表显示 XFG1 的周期字段，44 Hz 对应约 `0.02273 s`；如果没有列出这个字段，以 XFG1 面板为准，也可用示波器量连续两个上升沿之间的时间。随后按 [排错表](experiment-03-04.md#从症状追回证据) 从输入、四分频、计数、锁存到显示逐级查。

已完成：用原生底稿生成两个文件，回读结构及关键接线与先前交付版一致，八进制可单独生成，错误底稿及覆盖旧文件会被拒绝。**未完成：Windows Multisim 的交互仿真实测**。这里的 13、10、20 是理论验收值。
