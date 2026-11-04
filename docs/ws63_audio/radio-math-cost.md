# 保持校验的运行期 radio 算术优化

2026-11-05，前基线b8c539b9。依据8fde50e6实际G305/T301预算记录：同ticket
观察→copy_begin181～678us（含可能抢占），部分PUBLISH失败在cutoff前仅剩约
192～312us；同次r1中Host进入后还耗404～1094us。最终ELF明确存在热路径64位
商余数调用，但这些区间不是纯CPU耗时，不能据此判定所有迟帧/拒绝的唯一根因。

## 更改及不变的契约

1. `core/audio_radio_time.c`：unproject仍先校验reference、generation、freshness、
   30bit规范化及完整int64有符号距离，仍先拒绝超出±1s的delta。只有该证明成立后
   才转换为int32并计算商/余数；负余数仍向下规范化。增加编译期范围断言，禁止将来
   直接扩大投影范围后发生静默窄化。输出、错误和失败不写目的对象的契约不变。
2. task_project的rate_error_ppm=0时，原ceil64项恒为0，直接取0；它仍表示未校准的
   offset-only模型，绝非完美时钟。非零率保持原64位乘法与向上取整，capture/参考
   一致性、距离、陈旧、低端/高端溢出、association/read项检查全部保留。
3. `core/audio_iob_collect.c`：通过原periodic检查并确认N=F=BN=FT=1之后，内部
   shift只需处理24bit reference和20bit period。先规范化有界signed32 offset与
   fine，再对30bit coarse相加；不用绝对微秒的64bit modulo/division。两次调用
   都在该范围证明后；未删除任何准入、选择、复制后或发布后复核。

没有修改priority、A8/R6、source phase2ms、1ms装载保护、2ms本地r1期限、无线14/13
几何、60ms播放缓存、credit/载荷池、标准线上报文、完成语义或验收器。
这是降低执行成本的实现变更，实际业务初选/更新与M0～M5保持未完成。

## 独立版本比较

`tools/ws63_audio/audit_radio_math.py NEW`从Git完整提交
8fde50e69743be492b0372abf59bd31152638780提取原始time/collection，与当前版分别
编译、重命名符号后放入同一ASan+UBSan可执行程序。头文件ABI及共享periodic parser
必须与原版一致，否则拒绝比较，不会悄悄使用修改后的参考。正式fixture在
`tests/radio_math_equivalence.c`，不链接到设备固件。

`radio-math-equivalence-20261105-r2`使用固定seed1673053497，100000组输入、
500000次五接口比较：返回码和所有定义字段无差异，失败时逐字节验证输出保持原样。
包括负floor、30bit回绕、39bit边界、非法维度、陈旧/代次/capture、接近0/UINT64_MAX
的TCXO、非125整倍数reference、最大encoded delay、零/非零/上界及非法rate、
association/read扩展。五接口成功比较数：unproject48329、project62375、
task_project37210、collect_at13887、collect_select8860。

r1未发生返回值/字段断言差异，但成功路径覆盖不足触发门槛失败；保留原始结果，
r2添加显式合法收集区间分层，不放宽比较或覆盖门槛。比较证明指定输入下与原代码
的语义相同，不独立证明原算法符合全部标准、物理时钟误差或硬件执行时间。

## 其它验证与构建

- `host-radio-math-20261105-r2` 202/202，
  `host-radio-math-pool-20261105-r1` 203/203 ASan+UBSan；不是两板验收。
- `radio-math-tools-20261105-r1.log` 147项工具测试，含最终ELF零分支反例；
  没有修改历史PHY/PCM观察器使当前轮通过。
- `build-radio-math-node1/2-20261105-r1`各424/424文件哈希匹配，各231份C/H与当前
  源码一致（含未链接的新增测试fixture）。node1在新增link checker前构建，
  `radio-math-node1-link-postbuild-20261105-r1.json`是独立后审计；node2由构建自动
  生成`radio-math-link-audit.json`。
- RV32的unproject/collect_at均无software64 divide/modulo调用。task_project保留
  一处非零率uint64除法，已核对rate字段offset4、beqz及a0/a1置零后跳到该调用的
  continuation。是指定call/branch见证，不是全部CFG或周期上界证明。
- node1 signed SHA256 `d7f2a86abb8235d2f814f6824f5d5e4fc39575f4636a426880ae4598ee9d9252`；
  node2 `fddf02639a2898438b6f4b5da6a87245d57193fde5a4975c9eba7f6b3b35cbb2`。
- `stack-radio-math-node1/2-20261105-r1`：静态组件SRAM129687/RW129659B不变；
  非SRAM代码/RO159115/159245B，比前版各减128B。OPEN2720/构造2880B保持，
  collection算术选定752B，投影中的SP仍unknown；不是整机RAM/栈峰值。

上述路径前缀均为`artifacts/ws63-audio/`，索引/提交收据在
`radio-math-evidence-20261105-r1/`。原ROM/Flash、失败记录及上一候选均保留。

```sh
python3 tools/ws63_audio/audit_radio_math.py NEW_EQUIVALENCE
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_wake_budget_evidence
```

这些命令只编译/读取Git及写artifacts，不烧录/复位。依赖Python3、Git、Clang、
普通C运行库；SDK构建额外使用既有venv/交叉工具链，必须串行。设备复测命令和完整
选项沿用wake-service-budget.md与两份manifest，源码提交后才烧录。

硬件待执行：先同G305/T301对照，再交换G301/T305；保留同token/ticket分段及
rejection分类、正常启停/资源、正式应用内容和丢帧。若仍失败继续查父相位与执行
预算，不通过改cache/期限或仅报告好样本宣称完成。真正AUTO/多SDU/安全恢复/
普通SLE/长测/外部时延及原M0～M5仍保持ACTIVE。
