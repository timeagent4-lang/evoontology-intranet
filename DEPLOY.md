# 从纯文本源码构建 EvoOntology 内网镜像

只需要 Linux 容器环境、Docker Compose v2 和一份本机可用的 Python 基础镜像。已用 python:3.10-slim 实测。服务使用 Python 标准库 sqlite3、ssl、fcntl 和随仓库提供的依赖。镜像构建期间禁用 RUN 步骤联网，不访问 PyPI。基础镜像需要提前导入或来自内网镜像仓库。

## 1. 获取源码，任选一种方式

### 使用 Git 的机器

```bash
git clone --filter=blob:none --sparse https://github.com/timeagent4-lang/evoontology-intranet.git
cd evoontology-intranet
git sparse-checkout set service agent
sha256sum -c SOURCE.sha256
```

### 仅有联网 MCP

给有文件写入能力的 Agent 发送下面这段指令。不要把返回的 HTML 详情页或截断摘要写进源码。

> 仓库 timeagent4-lang/evoontology-intranet。先解析 main 的提交 SHA，固定本次版本。读取根目录 SOURCE.sha256，每行由 SHA256、两个空格、相对路径组成。使用 GitHub 文件接口或 https://raw.githubusercontent.com/timeagent4-lang/evoontology-intranet/<提交SHA>/<相对路径> 获取完整原文，按相对路径保存到全新目录，保留原始 UTF-8 字节及换行，支持空文件。清单本身保存为 SOURCE.sha256。不要获取 offline、evaluation、评测题、Excel 或历史本体。对长文件使用可直接写盘的下载工具，绝不凭摘要重写。检查 sha256sum -c SOURCE.sha256 全部通过后，按 DEPLOY.md 在本地构建。只运行合成数据自检，不读取或输出密钥，不推送镜像到外网，不自动发布本体。

若 MCP 只能返回片段，不能保存原始字节，可在获准联网且有 Python 3.10+ 的中转机上，从同一提交取得 [fetch_source.py](fetch_source.py) 和 [SOURCE.sha256](SOURCE.sha256)，放在同一目录审阅后运行下列命令。将生成的 evo-source 目录通过内网许可的文件渠道转入。该脚本需要能直接访问 raw.githubusercontent.com，它不会自动调用 MCP。

```bash
python3 fetch_source.py --ref <替换为完整40位提交号> --out evo-source
cd evo-source
sha256sum -c SOURCE.sha256
```

清单用于核对传输完整性。若文件获取跨越多个提交，重新固定同一提交下载。更新自有源码时，通过仓库根目录的 `python3 make_manifest.py` 重新生成清单，勿将部署状态或私有数据加入清单。

## 2. 构建与启动

在含 Dockerfile 和 compose.yaml 的源码根目录执行。若使用内网基础镜像，先设置 `export PYTHON_IMAGE=registry.example.internal/library/python:3.10-slim`，替换为内网有权限的真实地址。建议在环境内固定镜像摘要。

```bash
docker compose build --no-cache evo
docker compose up -d --no-build --wait
docker compose ps
docker compose exec -T evo python -B check.py --live /data/state
curl -fsS http://127.0.0.1:8765/healthz
```

构建时会运行 29 个工具的隔离自检。首次启动会在命名卷内初始化空白状态，验证应出现 `reader=2 admin=29` 和 `Active: None`。不会自动读取附件、导入旧本体或触发问数。发布前 /explorer 需要鉴权，登录后返回 409 表示暂无激活版本。

不使用 Compose 时可运行以下等价命令，任选一种启动方式即可。

```bash
docker build --network=none --build-arg PYTHON_IMAGE="${PYTHON_IMAGE:-python:3.10-slim}" -t evoontology-intranet:local .
docker run -d --name evo-mcp --restart unless-stopped -p 127.0.0.1:8765:8765 \
  -e EVO_ORIGIN="${EVO_ORIGIN:-}" -v evo_state:/data evoontology-intranet:local
```

## 3. 接入自研 Agent

- 同一宿主机可用 `http://127.0.0.1:8765/mcp`。同机其他容器里的 127.0.0.1 指向容器自身，使用下方网关地址。容器内服务监听 0.0.0.0，默认只向宿主回环地址映射端口。不要把不可信服务接入同一 Docker 网络。
- 跨主机用已有的同机 HTTPS 反向代理。在 compose.yaml 同目录创建 .env，只写一行 `EVO_ORIGIN=https://evo.intra.example`，换成实际域名和可选端口，无尾斜杠，不带 /mcp。重新运行 `docker compose up -d --no-build --wait`。反向代理到 http://127.0.0.1:8765，保留 Host 含非默认端口、Origin、Authorization、MCP-Protocol-Version，支持 32 MiB 请求体，超时建议至少 120 秒。限制客户端来源并配置受信任证书。不要直接在局域网传输明文密钥。
- 在服务器端通过授权的运维流程，从容器 /data/state/ 取出 admin.key、reader.key、viewer.key，分别放入内部凭据库。严禁把密钥交给大模型、写到聊天、日志、镜像或 Git。远程 MCP 使用 Bearer。建模身份使用 admin，问数身份使用 reader，浏览器用 Basic 账号 viewer。
- Agent 平台配置见 [连接示例](agent/agent-config.example.json) 和 [建模指令](agent/build-ontology.remote.md)。使用浏览器通过同源 /explorer 查看发布版本。模型推理、Excel 逐行解析和真实数据库取数仍由宿主提供。

## 4. 维护与范围

状态根目录是命名卷中的 /data/state，UID 10001。服务用单实例独占锁。更换镜像时保留同一项目名和命名卷，停服务备份卷后再升级。使用 `docker compose down` 停止且保留卷，切勿误用 -v。镜像中没有题库、插件测试数据、业务字典和凭据。

[源码清单](SOURCE.sha256) 包含运行、建模和部署所需的文本文件。service/official 为官方 379f611 运行核心、可视化资源、三个技能的 Markdown 文档及使用指南，省略上游论文评测工程、插件重复副本和宣传媒体。service/vendor 为 fastjsonschema 2.22.3、waitress 3.0.2、gunicorn 27.0.1 的纯 Python 分发文件，许可证随对应 dist-info 目录保留。原有 offline 目录仅用于旧交付方式，构建和校验均不依赖它。
