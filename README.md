# EvoOntology 内网部署与自研 Agent 接入

在内网用四份指标字典从零构建本体。上传表格、逐行读取和语义分析由宿主 Agent 完成。EvoOntology 管理本体版本、校验、检索、轨迹和进化流程。服务端不含模型、原始 Excel、预建业务本体、数据库账号或运行密钥。

## 直接从源码打镜像

**无需下载 tar.gz、wheel 或运行 pip。** [内网 AI / 联网 MCP 操作步骤](DEPLOY.md) · [源码文件清单](SOURCE.sha256) · [Dockerfile](Dockerfile) · [Compose](compose.yaml)

```bash
git clone --filter=blob:none --sparse https://github.com/timeagent4-lang/evoontology-intranet.git
cd evoontology-intranet
git sparse-checkout set service agent
sha256sum -c SOURCE.sha256
docker compose build evo
docker compose up -d --no-build --wait
docker compose exec -T evo python -B check.py --live /data/state
```

基础镜像默认为 python:3.10-slim。内网可预载镜像或用 PYTHON_IMAGE 指定内网仓库地址。初始为全新工作区，默认仅通过宿主机 127.0.0.1:8765 提供服务。跨机访问请按 [部署说明](DEPLOY.md) 配置 EVO_ORIGIN 和 HTTPS 反向代理。镜像不包含题库，也不自动建模。

## 接入 Agent

1. 使用上述容器或按 [Linux 原生部署手册](service/README.zh-CN.md) 启动服务。
2. 在自研 Agent 中按 [MCP 示例](agent/agent-config.example.json) 注册 `evo-semantic`，选择 Streamable HTTP，连接内网的 `https://<域名>:8765/mcp`。从凭据库注入令牌。
3. 将 [远程建模指令](agent/build-ontology.remote.md) 全文作为建模 Agent 的任务指令加载。它包含官方 build-ontology 技能和五份参考资料，已适配固定工作区。无需再启用同名 stdio 服务。
4. 打开一个干净的建模会话，上传四份 Excel，按下方三个阶段操作。发布后用只读账号访问 `/explorer`。

自检使用临时生成的虚构数据，最后应显示 `Distinct tools exercised: 29`。初始化后工作区为空。远程建模使用 admin.key，普通问数只使用 reader.key 的两个检索工具。viewer.key 仅用于图谱登录。密钥在目标机器初始化时生成。

## 给建模 Agent 的三段指令

### 1. 核对文件

> 只调用 list_versions 和只读附件工具。先确认无激活版本和未发布草稿。完整逐行读取我上传的四份 Excel，逐表报告文件、sheet、原表头、有效行数、编码去重数、空值、首尾行号和跨表同名情况。只读到附件摘要或检索片段时停下。不要写入、发布或使用评测题。

### 2. 构建草稿

> 按远程建模指令，仅用这四份表配置 rolling_trajectory，禁止导入历史。先 configure_ontology_project，再查 ontology_workflow_status。生成有原行依据的种子问题，准备工作负载。构建术语、映射、关系、约束和证据，按来源逐行核对。请宿主合并分批记录，一次性保存 ontology_v0，校验并标注，抽查四个来源。列出未映射、歧义和待复核项，停在未激活状态。

首次空库在项目配置前查工作流状态可能报缺少 project.json。服务器已绑定工作区，调用时省略 workspace。未激活草稿需以管理身份显式指定版本查询。不要重复写入同一个版本 ID。

### 3. 复核后发布

> 核对 ontology_v0 仍是待发布的版本。重新校验，若通过，调用 publish_ontology_build，传 version 为 ontology_v0、open_browser 为 false。再查 list_versions 确认激活状态，抽查语义检索并给出 /explorer 地址。不要启动进化。

## 文件与边界

- [Agent 使用说明](service/AGENT.zh-CN.md) 解释授权、工具调用、查询与轨迹。实际取数依赖宿主授权的数据工具。字典无法证明真实值、物理列名和业务公式。
- [服务适配源码](service/) 包含远程 MCP、HTTPS、权限校验和大图浏览。官方核心和依赖均已展开，可直接使用 Python 3.10+ 运行 `python3 -B service/check.py`。
- [评测题库说明](evaluation/README.md) 对应 offline/evo-questions-140.tar.gz，题面与答案分离，未提供参考编码或答案。请将题库与建模会话隔离，首版冻结后再解压。回放结果不等于问数准确率。
- 上游为 [ruc-datalab/EvoOntology 379f611](https://github.com/ruc-datalab/EvoOntology/tree/379f61144bd7a3351819b828194ec91d86e2bb6d)，上游许可见 [LICENSE.evoontology](LICENSE.evoontology)。官方运行源码及第三方许可见 service/official 和 service/vendor。
