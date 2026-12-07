1024version — Relevance与Result要求精简版

来源：DCA_agent仓库latest-1023-framework分支已上传的完整快照，提交9075b47b77b3ed520dee1acb1f145289b04a9b8a。
本版没有使用1022 version中此前暂停、未完成的Judge修改。旧目录不作改动。

当前版本
- evidence_version: 1024-evidence-v1-compact-requirements
- requirements_version: 1024-requirements-v1-relevance-result
- result_delivery_version: 1024-result-delivery-v1-selected-scope

改动
1. Relevance只要求context_status、一个简短reasoning和具体context_requests。
   总体相关性与必要范围影响解释一次；补取理由写在对应请求中，不再强制重复missing_evidence。
   score/confidence作为旧格式可选字段兼容；不由程序捏造评分或把未提供的分数视为无关。
   取消单独scope_check报告要求；若模型主动提供旧格式位置、引文或引用目标，仍检查明确的来源事实错误。
2. Relevance不再携带完整的最终0/NA编码报告规则。保留完整问题、Explanation、必要条件、
   反向证据、定义和例外的筛选约束，以及“搜索未命中不等于不存在”。补取仍需具体目标和必要性。
3. Result完整输出规范只发送一份。保留一次synthesis_reasoning；final_answer/answer/code_explanation
   可直接复用模型已有文字用于展示，不生成新的判断理由，不强制额外摘要、证据说明和稳健性段落。
4. Result继续阅读全部交付原文；scope_checks只强制覆盖所选引用、必要证据组成员及负面检查原文。
   未选用候选不要求逐条写报告。所用依据的适用范围、重要引用、组合关系和缺失材料仍须说明。
   有编码分歧仍需独立评估分歧；编码0仍需区分明确否定与完整范围内未发现。
5. 旧格式模型输出仍可接受；解释遗漏继续记录为delivery_gaps，不要求重答。
   模型未提供可选confidence时不再显示默认50%，由界面省略该指标。

保持的设置
- 三轮正式检索、固定搜索计划、候选数量、query expansion策略和Relevance最多8路并行均保持原样。
- 不是5/15/30检索改版，也没有改成Relevance批量判断。
- 一阶补取、Article全文替换子chunk、章节metadata策略和实际原文交付保持原样。
- 三个Judge实现保持原样；仅Result执行最终独立依据核查。
- Qwen输出上限仍为8192，输入预算仍为原保守估算；本次不属于预算或空消息异常专项修复。
- 未重新切割/重建索引；size和overlap未改，现有本地data已复制供此版本使用。

验证
后端416 passed、3 skipped（缺少测试样例PDF）；前端38 passed；前端构建通过。
新增10个要求精简测试覆盖完整流程、调用角色、来源保留、补取请求、缺口、例外、编码0及旧格式兼容。
原1019受保护92个文件哈希未变。Judge AST、检索/扩展、最终核查及模型预算文件与上传版一致。
启动检查确认加载的是本目录源码。

离线请求比较
使用已保存15题的真实原文包及固定模型回复，在隔离进程中分别调用旧/新请求构造器；真实模型调用为0。
Relevance 423份请求：10270292 -> 4515377 UTF-8字节，减少56.03%。
Result 15份请求：2136525 -> 1955670 UTF-8字节，减少8.46%。
报告：validation_1024/requirements_replay.json。
这不是实际Token、费用、速度或新编码准确率。未模拟提示词改变后的模型决策与补取/缺口变化。
1022版14/15、4483083 Token等数字是历史基线，不能标记为1024版实测。

启动
macOS可双击start_1024_demo.command；前端http://127.0.0.1:5124/，后端http://127.0.0.1:8024/health。
启动脚本优先使用POLICY_DEMO_PYTHON，随后使用本目录.venv；本机没有该环境时回退到原共享Python环境。
新环境可先安装uv，然后执行uv sync --extra dev以及npm --prefix frontend ci，并在.env配置自己的密钥。
服务器也可设置PYTHONPATH=src，使用.venv/bin/python -m uvicorn schema_to_workforce.backend.app:app --host 0.0.0.0 --port 8024。
只检查源码：./start_1024_demo.command --check。

后续实跑入口
run_1024_pdf1_benchmark.command默认写入新的runs/pdf1_qwen_1024_v1_benchmark，不混入旧运行结果。
支持--prepare-only只准备，以及--question-ids 1.1.1,1.2.1,1.7.1选择题目；实际执行会调用Qwen。
保留原始PDF/标准答案工作簿和1019完整基线的既有相对路径，具体见原benchmark脚本。
需求精简完成时未启动真实Qwen；后续单题实跑见末尾。未上传GitHub，未启动常驻服务。
旧版运行原始记录在archives/*.tar.xz；历史说明保留在README_1022.txt和archives/中。

1.pdf仅1.1.1审计入口
运行run_1024_pdf1_111.command，只选择1.1.1。输出至runs/pdf1_qwen_1024_v1_111/。
audit_111.html包含各阶段及逐次模型输入输出；tokens_and_time.json汇总API返回的输入/输出Token、各角色用量、工作流耗时与含准备的启动耗时。
连接失败时保留network_check.json与启动计时；无模型调用不能报告为完成编码或Token节省。

首次真实单题结果（2026-10-25）
1.pdf / 1.1.1已完成：输入237119、输出8881、总246000 Token，32次模型调用均有usage。
完整成功启动141.6834秒，其中工作流103.8907秒；此前DNS失败准备19.594秒单列。
三个Judge及Result建议1（标准答案1）；最终依据核查模型回复supported，但程序发现结构metadata被当成实质依据，且引用了未提供编号，将核查验收为unverifiable，最终未发布编码。
按最终输出计本题未答，不能记为正确。此单题不能证明整体准确率保持，也不能判断提示词变化的因果影响。
相对1022同题完整执行316869 Token、129.4828秒，本次Token减少22.37%、工作流耗时减少19.76%。
原始记录和人工审计摘要：runs/pdf1_qwen_1024_v1_111/audit_review.html；逐条筛选及交付原文另有CSV。

第二、三题真实Qwen结果（2026-10-25）
仅运行1.2.1和1.7.1；第一题未重跑。最终编码均为2，均与标准答案一致；第二题保留范围/引用说明待复核标记，第三题无待复核标记。
1.2.1：输入159606、输出9476、合计169082 Token，34次模型调用，工作流91.4406秒。
1.7.1：输入145114、输出7211、合计152325 Token，34次模型调用，工作流66.3587秒。
两题合计321407 Token，68次调用全部返回usage且无记录错误；工作流157.7993秒，含准备的完整启动196.23秒。
审计：runs/pdf1_qwen_1024_v1_q2q3/audit_review.html；统计：同目录tokens_and_time.json；逐次模型输入输出与筛选CSV保留。
连同第一题，当前前三题总567407 Token、工作流261.69秒，最终编码正确2/3，第一题未发布。不能将这些数值当作完整15题指标。
