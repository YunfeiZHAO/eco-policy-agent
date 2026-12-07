1129version — Result 独立编码与后置审查

目标路径：/Users/wangyin/Documents/Research/agent_for_policy/1129version
基于当前 1127version，仅修改 Result 编码权、后置审查、0/null 规则及对应显示。

启动：双击 打开1129测试.command，保持启动终端开启。
前端：http://127.0.0.1:5129/
后端：http://127.0.0.1:8029/health
命令行：./start_1129_demo.command；只检查版本：./start_1129_demo.command --check
Python 优先使用本目录 .venv，其次使用同级 eco-policy-agent/.venv；可用 POLICY_DEMO_PYTHON 指定。

运行顺序
1. Result 根据问题、编码规则、原文和 Judge 意见给出最终编码及理由。
2. Python 核对编码选项、引用编号、原文匹配、目录来源、具体材料缺口与运行异常。
3. 逻辑复核 LLM 读取同一问题、规则、原文、Result 原始输出和程序核对记录。
   只检查已有论证的前提及推导，不独立编码，不提出替代编码，不重写理由。
   输出仅 status=no_concern|concern|unable_to_assess 和 reason。
4. 固定规则合并：已发现具体风险优先需要人工审核；无已知风险但检查未完成为核验未完成；两项均完成且无疑点为可信。
5. 编码及理由始终保留 Result 原始输出。核验字段异常、网络失败、预算不足不撤销编码。

编码语义
0：Result 根据当前取得材料和题目规则作出的否定判断，不宣称全文已穷尽。
普通局部检索、未提供整份协定不再独立触发报警或阻止编码 0。
null/no_relevant_evidence：Result 认定没有通过 Relevance 的原文。
null/missing_required_material：有相关材料，但判断依赖尚未取得的关键材料；Result 必须说明材料、影响和定位目标。
正文已支持编码，但存在可能影响范围或例外的补充引用：保留编码，记录具体待审问题。
后置审查不能把已有编码改成 null，也不能推断材料缺失就自动编码 0。

数据与记录
result_decision 和 result_original_output 保存 Result 原始判断及回复。
post_review.fixed_checks 保存固定核验；post_review.logic_review 保存原始逻辑复核回复。
post_review.status 为 trusted/needs_review/incomplete，审查异常单独记录。
basis_validation 是 post_review 的兼容字段，已不具有撤销编码的作用。
历史记录不会自动重新编码；本版本规则适用于新运行/重新执行 Result 的运行。
复制的历史数据库保留原始来源路径和历史结果，未对已有文档索引或历史答案做迁移重写。

范围
保留三轮检索后统一 Relevance、最多一批一阶补取、Article 原文替换及跨 Article 原文保留策略。
未改变 PDF/表格解析、检索排序或其他工作流的算法。
已持久化的前端旧提示词中的标准“完整覆盖才能编码 0”规则块会被替换；其他自定义分析内容保留。
原 1127 文件不修改，新的端口与版本名称用于区分两个版本。

验证
validation_1129 保存离线测试、构建、版本检查和变更清单。
历史无纸化贸易案例使用保存的 Result 原始回复进行程序重放，并模拟轻量复核回复，验证编码 2 和原理由不会被多余字段清空。
这些测试验证程序与报告契约，不是重新请求真实模型判定条款；本次未调用付费编码/复核 API。
旧版撤码规则的测试原件保存在 validation_1129/test_coding_basis_1127_historical.txt。
