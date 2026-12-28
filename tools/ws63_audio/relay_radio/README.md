# WS63 G/T 双角色无线证据

从仓库根运行，依赖系统 Python 3.10+、原有音频审计模块、artifacts/ws63-audio
中的 20261206 两次双端 UART 与 20261217 DUE，以及四个对应的 DUE、SERVICE
SDK 构建。输入路径和散列固定在代码中。程序均离线，只读原件，不复位、
烧录、采集或打开设备。归档不全时直接报错，不改用其他窗口。

```sh
d=tools/ws63_audio/relay_radio
python3 -IB "$d/test_relay_quality.py"
python3 -IB "$d/relay_quality.py"
python3 -IB "$d/link_review.py"
```

后两个命令向标准输出写 JSON。前者按角色、方向和本地代次拆分生成、描述符、
正式交付和消费，后者在真实 ELF 核对原厂表、控制入口、码段和 4 MHz 新旧字段。
存档结果见 artifacts/ws63-audio/relay-radio-evidence-20261228。

`opportunity_fold.py` 是测试用的逐事件计数契约。每项需有同一方向和事件的
独立身份。缺频道、缺描述符、无描述符、多描述符分别处理。未接入实测频点，
不能用它将图上允许的频点或 RSSI 推断成该事件实际使用的信道。

方格 G 与 309 T 的 FT2 P0 对照用 `python3 -IB tools/ws63_audio/relay_radio/p0_channels.py --events`。
依赖原 UART、P0 的 52 份方格对象及独立 census 封条，省略 --events 只输出汇总 JSON。
`test_p0_channels.py` 复核事件轴、票据和归还。两条命令均离线，不接入设备。
每一行按 T 事件分列 RXPD、编程票、实际归还票列表，保留无归还与多票归还。
projected_mhz 是按子链 SED 的条件推演，不能当作已实测的收发信道。
