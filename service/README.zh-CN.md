# EvoOntology 内网离线部署

Linux · CPython 3.10+ · 单工作区 · Streamable HTTP · 端口 8765

交付包只初始化空目录和随机凭据。没有业务映射、旧本体、历史运行数据、答案、模型或数据库账号。题库独立交付，放在建模 Agent 无法读取的位置。不要把整个交付目录作为建模资料。生产接入前先在测试环境验证。

## 1. 解压与断网自检

使用带 sqlite3、ssl、zlib、fcntl 的系统 Python，推荐用仍受维护的 Python 版本。无需在服务器上安装 Docker、pip 或从外网下载包。下面示例先以普通用户在存放两个压缩包和 SHA256SUMS 的目录执行。若仅导入服务包，可用 `grep 'evo-linux.tar.gz$' SHA256SUMS | sha256sum -c -` 只校验它。

```bash
sha256sum -c SHA256SUMS
tar -xzf evo-linux.tar.gz
cd evo-linux
python3 -V
python3 -B check.py
```

自检只使用系统临时目录、回环端口和运行时生成的虚构传感器记录。最终应显示 `Distinct tools exercised: 29`。此项测试确认接口可用，测试中的模拟分数没有业务含义。它不会初始化正式目录。

## 2. 建立空工作区

以下示例以已有的低权限服务用户运行。服务代码和数据分开保存。若先做个人测试，可以在解压目录使用下列命令，首次初始化只做一次。

```bash
STATE="$HOME/evo-state"
python3 -B gateway.py init --state "$STATE"
python3 -B gateway.py serve --state "$STATE"
```

最后一行在前台运行，仅监听 127.0.0.1:8765。另开终端进入同一解压目录，执行 `python3 -B check.py --live "$HOME/evo-state"`，首次应显示 `Active: None`。Ctrl+C 停止。再次启动只执行 serve。已有目录不会被 init 覆盖。不要把密钥或完整状态目录放在代码仓库或共享盘。

## 3. 内网 HTTPS 直连

准备目标网卡的内网 IPv4、可解析的 DNS 名称、内网 CA 签发的匹配证书链和服务用户可读的私钥。下面的 IP、DNS 和路径均为示例，请在内网替换。请仅允许受信的 Agent/运维网段访问 8765。Python 进程不会代改防火墙或 DNS。

```bash
STATE="$HOME/evo-state"
python3 -B gateway.py serve --state "$STATE" \
  --tls-ip 10.20.30.40 --port 8765 \
  --origin https://evo.intra.example:8765 \
  --cert /etc/evo/tls/fullchain.pem --key /etc/evo/tls/server.key
```

另一终端验证，客户端须信任所用 CA。系统已信任时可省略 --ca。仅指定你控制的本服务地址，验证脚本会用本机凭据请求该地址。

```bash
python3 -B check.py --live "$HOME/evo-state" \
  --origin https://evo.intra.example:8765 --ca /etc/evo/tls/ca.pem
```

也可由已有的同机 HTTPS 网关代理。此时 serve 仅传 --state 和 --origin 外部 HTTPS 地址，保持监听回环，网关转发到 http://127.0.0.1:8765，原样传递 Host（含非默认端口）、Authorization、MCP-Protocol-Version 和 Origin，允许最多 32 MiB 请求体，超时不短于 120 秒。不要对外转发任意本地文件。使用服务端 Agent，未对浏览器开放跨域调用。

## 4. 可选 systemd 常驻

使用示例单元前按实际环境调整。假设运维已建立独立的 evo 用户与组，在 /opt/evo-linux 放置解压后的代码，目录归运维所有，服务用户只读。Python 路径须与自检相同，证书目录需对 evo 可读。由运维执行下列命令。此例从全新的 /var/lib/evo-mcp/state 开始，切勿指向已用目录重做初始化。

```bash
sudo install -d -o evo -g evo -m 0700 /var/lib/evo-mcp
sudo -u evo /usr/bin/python3 -B /opt/evo-linux/gateway.py init --state /var/lib/evo-mcp/state
sudo install -m 0644 /opt/evo-linux/evo-mcp.service /etc/systemd/system/evo-mcp.service
sudoedit /etc/systemd/system/evo-mcp.service
```

将服务单元中的网卡地址、域名、证书和 Python 路径改为实际值。确认状态目录与上一步完全一致，再启动。

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now evo-mcp
sudo systemctl status evo-mcp --no-pager
sudo -u evo /usr/bin/python3 -B /opt/evo-linux/check.py --live /var/lib/evo-mcp/state \
  --origin https://evo.intra.example:8765 --ca /etc/evo/tls/ca.pem
```

服务停止用 `sudo systemctl stop evo-mcp`。升级前停服务，备份整个状态目录并限制访问权限。恢复时同时恢复相匹配的代码、状态和凭据。切勿多进程或多个 Agent 并发改写同一个建模工作区。每套独立环境使用自己的目录和端口。

## 5. 连接 Agent 并从零构建

详细流程见 [AGENT.zh-CN.md](AGENT.zh-CN.md)。先在平台配置远程工具，再加载官方技能，最后将内网映射文件的只读权限提供给建模 Agent。

| 入口 | 身份 | 用途 |
| --- | --- | --- |
| POST /mcp | Bearer，对应 reader.key | 日常 Agent，仅两个已发布版语义工具 |
| POST /mcp | Bearer，对应 admin.key | 受控维护 Agent，全部 29 个工具，含发布和版本切换 |
| GET /explorer | HTTP Basic，用户 viewer，密码为 viewer.key 文件内容 | 当前版只读图谱，未发布时返回 409 |
| GET /healthz | 无 | 检查服务进程是否响应，不代表本体已发布 |

密钥在 init 时分别生成，文件权限为 600。用内网密钥管理渠道配置，不要直接粘贴到聊天或工单。可以在停服后以三个不同的新随机值逐个替换密钥文件并保持权限，然后重启，更新客户端。管理凭据可以读取工作区、切换版本及修改状态，应与普通用户隔离。需要个人级审计、SSO、限流或多租户隔离时，在企业网关实施，独立部署工作区。

## 6. 发布后再回放

将独立题包解压到评测人员目录。服务不会自动加载它。以下命令在服务主机执行，需要有权访问状态目录，脚本只请求版本列表和语义解析，不写入工作区。使用 systemd 时将 --state 改为实际目录。

```bash
python3 -B replay.py --state "$HOME/evo-state" \
  --questions /path/to/evo-questions/questions.json --out "$HOME/replay-v0.jsonl" \
  --origin https://evo.intra.example:8765 --ca /etc/evo/tls/ca.pem
```

默认固定开始时的激活版本，按题面逐题调用 resolve_semantics，生成新的 JSONL。只测一组可加 --group legacy、validation、transfer、novel 或 guard。仅回环启动时省略 --origin 和 --ca。输出可能包含内网实际映射，须按内部数据管理。此基线不经过 LLM 拆解、不执行真实数据库查询、不计算准确率。做端到端评测要让宿主 Agent 逐题运行，另由内网人员维护独立答案并打分。与旧实验的评分不直接可比。

## 7. 组件边界

- official/ 为 ruc-datalab/EvoOntology 1.1.0 的 git 归档，提交 379f61144bd7a3351819b828194ec91d86e2bb6d。官方核心、三个技能、原生 stdio、文档和上游测试均保留。上游公开测试样例不加载为服务数据。可选论文 benchmark 的模型、数据、评测环境及额外依赖不在本次服务运行范围内。
- gateway.py 为本地适配，复用官方分派器，增加固定工作区、权限区分、单写者锁、请求限制、HTTPS 和 stateless Streamable HTTP。支持 2025-03-26、2025-06-18、2025-11-25。同步 POST 返回 JSON，通知返回 202，GET /mcp 返回 405，不提供长连接推送。服务器禁用弹出浏览器，拒绝覆盖已有版本。SQLite 仅允许已注册任务在状态目录 sqlite/ 下的只读回放。该目录默认空白。
- ui/ 为本地大图浏览适配。官方原始多版本 HTML 仍保留在工作区中。lib/ 包含纯 Python wheel，直接离线加载，许可证保留在各 wheel 内。sdk_check.py 是可选开发验证，需另有官方 Python MCP SDK，服务器运行与离线验收不需要它。
- 模型和业务数据都在内网配置。本服务没有通用聊天问数首页，也不提供自动读取 Excel、模型推理或生产数据库连接器。图谱、工作区、轨迹、回放结果都应视为内网资料。
