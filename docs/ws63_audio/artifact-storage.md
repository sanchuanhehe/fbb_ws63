# 构建产物的无损存储维护

2026-11-13，HEAD e8b8e3aa0。当前 M0～M5 goal 继续 ACTIVE。维护前无 SDK 构建或
WS63 实验进程；保留另一工程的 WS73E USB 监控进程。没有清理无关工作区修改。

`tools/ws63_audio/dedup_builds.py` 使用本机 Linux FIDEDUPERANGE，让 Btrfs 共享
已完成构建中内容相同文件的 extent。文件路径、inode、模式、属主、大小、mtime
和 SHA-256 保持；不保证 atime/ctime 不变。无 unlink、硬链接、替换、截断或数据
写入；后续写入由文件系统 COW 隔离。工具默认只读，`--apply` 明确启用共享。

仅处理明确 build 前缀中 manifest 已列出、属于当前用户、>=64KiB 的普通文件。
不接受符号链接或越界路径，先核对完整 build manifest，再按(size,SHA)分组；
内核对每段实际字节比较。每文件操作前后检查内容与文件身份，最后复核全部所选
manifest。非零内核状态、无进展、异常进展或证据变化均失败。运行中构建不得参与。
这些检查不是硬件验收；物理释放量不能从逻辑重复量或 statvfs 差直接推出。

原始结果均在 artifacts/ws63-audio，不修改旧报告：

| 目录 | 已核对构建 | 成功目标文件操作 | 逻辑重复字节 |
|---|---:|---:|---:|
| build-dedup-apply-20261113-r1 | 33 | 643 | 198824604 |
| build-dedup-expanded-apply-20261113-r1 | 402 | 2276 | 778325639 |

对应 scan 目录保存候选与输入 SHA；apply/result.json、operations.jsonl 保存内核
结果与操作。前两次 apply 发生在工具增加自身快照和 command/tool_sha256 字段之前，
不能声称原目录已经具备这些字段；内核共享实现没有因该元数据补充而改变。正式
工具今后的新输出保存 tool.py、精确命令及工具 SHA，旧结果保持原样。

每次结束已确认全部目标字节及文件身份不变。build-dedup-post-integrity-r1.json
另核对七份既有证据索引：8309、631、12951、628、4011、532、2252 项全部匹配。
schedule-lease 使用原 index-r2；原 index.json 纳入当时仍写 stdout 的历史失败保留。
这些是文件完整性检查，不重新授予任何固件或硬件通过结论。

两轮即时 statvfs 可用量分别131428352→153530368和254394368→328933376字节。
其后可用空间出现约88GiB，远大于本次逻辑重复量；没有证据将该全局变化归因于
本工具。空间已足够，不继续清理，也不删除原固件、UART、失败结果或复现入口。

测试使用模拟 ioctl 验证 ABI、内核差异/错误/零进展/异常长度、路径/符号链接、
前后内容及身份校验；4项通过，日志 build-dedup-tools-final-r1.log。真实 ioctl
结果仅是上表本机操作，不推断其他文件系统也支持。运行方法、依赖、输入输出
及无设备操作的边界见 tools/ws63_audio/README.txt。无需重新执行既有 apply。
