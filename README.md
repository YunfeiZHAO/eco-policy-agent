# DCA 1201version

基于 1129 的 DCA 政策文本编码工作流，分离 Judge 意见与最终审核职责。

Judge 提供编码、理由、原文引用、范围检查记录和具体疑点；Result 综合原文及 Judge 意见给出最终编码与理由。后置程序核验和轻量 LLM 逻辑复核附加审核状态，保留 Result 原始编码与理由。

1201 保留 1129 的提示词、检索、Relevance、原文补取和后置审核算法。具体变化见 [README_1201.txt](README_1201.txt)；Result 与 0/null 规则见 [README_1129.txt](README_1129.txt)。

## 安装与启动

需要 Python 3.12 或更新版本、Node.js/npm，以及至少一个模型服务商的 API key。在仓库根目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
npm --prefix frontend ci
cp .env.example .env
```

编辑本地 `.env`，填写所用服务商的 API key。macOS 上双击 **打开1201测试.command**，或执行：

```bash
./start_1201_demo.command
```

启动脚本使用本仓库的 `.venv`；也可通过 `POLICY_DEMO_PYTHON` 指定已有 Python 环境。使用期间保持启动终端开启。

- 前端：<http://127.0.0.1:5201/>
- 后端检查：<http://127.0.0.1:8201/health>，应返回 `demo_version: "1201"`。

通过前端创建数据库并导入自己的材料。此源码发布包不包含本地 API key、数据库、运行历史、研究 PDF、缓存或虚拟环境。

## 验证

```bash
./start_1201_demo.command --check
PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_1201_judge_opinion.py tests/test_1129_advisory_review.py tests/test_coding_basis.py tests/test_1022_result_only_basis.py tests/test_result_inputs.py tests/test_compact_inputs.py
npm --prefix frontend test -- --reporter=dot
npm --prefix frontend run build
```

上述后端测试使用模拟模型回复；历史数据重放用例在本地历史文件不存在时跳过。原始 1201 验证记录保存在 `validation_1201/`，对应本地版本创建时的源码；本次上传副本仅更新首页说明、忽略规则和启动入口的环境路径选择，核心工作流源码保持原样。
