# 到期守卫与失步重获同步：接收器静止阶段的归属

2026-11-06，前序133687e41561aca59ec9b89d1559ea798f1d558a，goal ACTIVE。
M0～M5、批准的stereo5ms/4MHz/AUTO/≤30ms及现有隔离候选均保留。

## 缺口和修正

`due_owned()`旨在优先派发**已在周期接收器内持有**的帧；普通`work()`负责失步、
停止接收器及重获同步后的`receive_init()`。原守卫只检查`rx.timed`，没有检查
`rx.initialized`。停止的周期接收器仍保留timed字段；此时
`audio_periodic_next_delivery()`返回STATE，守卫调用fail并进入关闭，普通恢复路径
来不及重新初始化。这不是无线丢包或内存容量不足，也不是所有自动恢复问题的根因。

最小修正仅将未初始化接收器归入原BUSY分支，交还普通生命周期处理。没有复活旧帧、
跳过父连接/终止/安全检查、改动2ms/r1/播放目标、释放仍在途的TX或宣告恢复成功。
外部poll_due仍保持Host/忙锁/代次门控，正常work继续重新检查同步、初始化及资源。

## 独立复现和结果

既有模型把R1/source观察和held-RX/channel checkpoints分开编译，漏掉这一组合。
新增`held_receiver_loss_reacquisition_with_r1_observer`，复用完整
`test_service_timing.c`中两种G/T方向的失步、旧RX epoch、重获同步和既有生命周期断言；
不重写另一套模拟状态机。目标用相同定义编译真实service channel、timing及radio planner。

以133687e4的Git源码快照，仅追加新测试目标，得到：

- `artifacts/ws63-audio/due-recovery-before-20261106-r1`：ASan+UBSan构建通过，
  定向CTest失败，断言为恢复后的`!s.radio_lost && s.rx.initialized`。
- `artifacts/ws63-audio/due-recovery-after-20261106-r1`：只增加上述initialized守卫，
  相同定向CTest通过。原始RED/错误日志完整保留，不改写为通过。

两目录`replay.py`、`result.json`保存精确命令、基线提交和文件哈希；SDK头文件独立保存。
这是**主机设备边界模型**，不是实机无线失步/远端复位/5秒恢复验收。正在开发的分段
观测工作区另有259项ASan+UBSan通过，因包含未提交功能，不能算成本提交同版全量证明。
本阶段没有烧录、复位或打断任何硬件实验。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
# 或在已有独立模型构建内，只执行新增组合：
ctest --test-dir BUILD -R '^held_receiver_loss_reacquisition_with_r1_observer$' --output-on-failure
```

主机工具只生成本地构建/输出，不操作设备。阶段证据索引及提交receipt位于
`artifacts/ws63-audio/due-recovery-evidence-20261106-r1/`。
后续分段观测候选必须重新构建，再做两板正式回调、代次、STOP和资源账目核查；
实际失步注入、持续PCM、安全/SLE、正常更新/AUTO、长测和完整M0～M5继续未完成。
