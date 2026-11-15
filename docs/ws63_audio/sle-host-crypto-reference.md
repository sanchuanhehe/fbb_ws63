# SLE Host 密钥计算与 Controller ECC 边界

2026-11-15，接续ac3f519b；goal ACTIVE，scope16b2及未修订M0～M5保持。

当前SLE调用点使用Host共享的公私钥缓存、`smp_ecdh_dh_key_reserv`及`mp_*`计算。
Controller的144B请求／129B工作区是另一条原生队列边界。**Controller ECC计数为0，
不能解释成SLE没有ECDH，也不应为了填该计数从Host硬调Controller。** 此为静态调用点
区分，不是ROM全局不可达证明、算法known-answer、内核free或安全回连通过。

## 本机直接证据

新增固定库 `src/protocol/bt/host/bt/ws63-liteos-app/libbt_host.a` SHA-256
`a3d5ae2b862c35a86c9e66d61ee1637fa2be816688ac0b6a4d9e11946e52ec30`。
GLE Host `b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0`、
common `c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5`、
Controller `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。

| 原对象／函数／偏移 | 直接观察 | 工程影响及未证明项 |
|---|---|---|
| gle_sm_key.c.obj generate_pub_pri_keys +4/+26/+44 | 调Host global private/public getter并复制到SLE记录 | 不读取、打印或另存密钥；缓存存在不证明算法结果或持久化 |
| gle_sm_proc.c.obj gle_sm_dhkey_check +18 | 调smp_ecdh_dh_key_reserv | 所查SLE DH路径走Host reserve，不用Controller144B计数作为其覆盖指标 |
| smp_reserv.c.obj public_key_reserv +a/+16/+32/+4a | mp_var_init→mp_seckey→mp_pubkey→mp_var_free | 同步调用路径；没有证明所有内部malloc/free结果或跨线程关闭 |
| 同对象 dh_key_reserv +8/+4c/+66 | mp_var_init→mp_dhkey→mp_var_free | 仍须核对原Host owner、scratch和释放结果，不把void返回当kernel成功 |
| global_public_key_calc +16/+18/+36 | 先写状态1、调reserve、后写2 | 这是另一全局计算状态；不能套Controller g_ecc_state的0/1意义 |
| ecc_calc_check +14/+26 | 状态1时循环调用osDelay，常量100000 | 本次未解释其单位或做最坏耗时保证；不得在实时Host路径额外调用它作为轮询门禁 |
| gle_sm_link_key_generate +90 | 调smp_cmac_reverse | 链路密钥生成与Controller会话KDF属于不同阶段，不能混同统计 |

现有`audit_service_abi.py --security`扩展同一提取流程，增加上述共享Host库和具体函数；
4库均先核SHA，按唯一对象/精确.text函数抽取，保留重定位及命令，不另造重复提取工具。
正式 `abi-sle-host-crypto-20261115-r2` 共102函数，7项指定调用点独立复核；1109工具测试
通过。没有应用C、SDK构建、设备操作或新算法验收。手工探索首个命令错选函数所属对象
导致objdump失败，保留部分目录；正式工具按nm唯一owner选择，不复用错误抽取结果。

## 接续策略

保留2eb53b6d Controller ECC门禁和NOT_EXERCISED结果，既不虚报其非空硬件通过，也不把
填满该队列作为所有SLE协议工作的长期前置。Host mp_*内部内存、全局缓存计算、旧SMP
事件及generation复用仍需关闭证据；一次鉴权／安全自动恢复guard继续保持。

下一先复用既有child-only错误密钥注入，保持父密钥、320B/10ms、r1/缓存/credit/无线不变，
复测当前安全任务/消息/密钥副本及正常父退出。区分启动未达媒体与实际媒体被拒收；
未生成PCM、没有错误载荷注入或没有故障退休，不能称完整数据面安全负例通过。
原正常判据/历史FAIL不修改，不把预期故障转成正常PCM成功。随后继续标准启停、正常
参数更新/AUTO、高stereo低时延、发现历史、恢复与完整M0～M5，不以参考审计代替它们。

```sh
python3 tools/ws63_audio/audit_service_abi.py FRESH --security
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
```

原始输出、7项复核及命令在`artifacts/ws63-audio/sle-host-crypto-reference-20261115-r1/`，
index SHA-256 `4e10f15a765fa6bfc88170ec119e6df11f89e2b422f502bcb81069350f35f279`；
release-binding关联本地源码提交。无第三方、长测、校准E2E或完整安全接受声明。
