1022 version：固定检索计划、一阶补取、Article全文替换子片段、大结构仅metadata

本目录位于 1019 version/1022 version，是独立的 demo 副本。
源码、前端和 data 从 1019 复制；原 1019 源码不修改。
Python 环境与 frontend/node_modules 沿用本机已安装依赖，.env 使用本目录副本。
内部证据版本：1022-evidence-v6-result-only-basis。
检索政策：1022-coverage-incremental-v3-first-hop。

启动
双击 start_1022_demo.command。
前端：http://127.0.0.1:5122/
后端：http://127.0.0.1:8022/health
启动脚本默认寻找工作区外已有的 eco-policy-agent/.venv/bin/python。
若移动本目录，可设置 POLICY_DEMO_PYTHON 为已安装依赖的 Python 路径。
仅检查源码来源：./start_1022_demo.command --check。

本次行为
1. Retrieval 承担扩大候选覆盖。程序根据原题、Explanation 和固定词表建立搜索计划：
   原题向量搜索、原题及解释的 BM25 搜索、定义/范围/例外等限定性搜索、
   Explanation 各子句的检索，以及适用时的固定同义表达。
   查询词不是新增编码规则；传给模型的完整原题与 Explanation 不被替换。
2. 初始搜索沿用用户的检索设置。后续计划查询直接执行所选向量/BM25/混合排序，
   不调用生成模型制定搜索计划，也不触发额外的模型改写或重排。
   同时在来源文件的 Article 原文中做本地词汇搜索，无需重新建立向量索引。
3. 每题仍默认最多3轮正式搜索，包含初次搜索；后续每轮最多2项计划查询。
   top_k 保持用户设置，原文词汇搜索每项最多补充4条；各路候选合并去重。
   为避开旧命中，底层排序会读取更深的候选窗口，再过滤已取得的 ID。
   单轮无新增也继续执行剩余不同查询；不因为已有支持条款、得分高或证据充分停搜。
4. Relevance 只对新检索候选做一次单条筛选，不再做整批证据组合评估。
   明确 irrelevant 且附理由才排除；低分、缺上下文、限制、例外及否定检查均可保留。
   同一原文后来再次被检索命中，不再筛选；元数据或关联变化也不重评旧候选。
   仅接口异常可在新会话中重试，最多3次；一旦收到回复，字段/解释遗漏或JSON问题不再重答。
5. 需要补取的候选保留，Relevance 在首次判断中列出具体定义、引用、范围或续文请求。
   成功补回的完整原文及其关联直接给 Judge，不再判断相关性。
   即便该原文先前被孤立判断为无关，只要后续被明确请求为上下文，也作为补充原文保留。
6. 只执行Relevance对当轮新检索候选提出的一阶补取请求，不再由程序自动生成依赖请求。
   补回Article的引用、完整原文中新出现的引用，以及Chapter目录里的具体Article均不继续展开。
   未读引用单列unfollowed_references；文字中的subject to等仅标记潜在依赖，不触发补取。
   每个请求执行一次；失败后保留缺口，不因新增原文或线索重新补取。
7. Chapter/Section等只返回目录和metadata，不根据目录自动选取范围/定义/例外Article。
   只有具体Article已被检索、或Relevance在当轮对检索候选提出了可验证的直接请求，才提供它。
   后续正式搜索发现的新候选，仍可提出自己的直接补取请求；补取本身不产生新请求。
   即使明确请求container_text，也仅提供metadata并记录metadata_only_body_unread，不重试此政策阻止的请求。
8. Judge 收到全部保留候选、补取原文、未完成请求、搜索覆盖与失败记录，再独立综合编码。
   三个Judge、Result输入隔离、原文绑定和输入预算继续使用；独立LLM依据核查只在Result最终编码后执行。
   补取无结果或接口失败不自动导致编码0/NA，也不删除已有相关原文。
9. 结束依据是搜索计划执行情况、正式搜索上限和补取处理状态。
   超过搜索上限的查询、失败查询与未取得的原文都明确记录。
   search_plan_completed 只表示本次计划完成，不保证全协定相关条款已经找全。
   search_coverage.agreement_exhaustive 固定为 false；实际原文覆盖仍由 verification_coverage 单独记录。
10. 新证据版本使1019的 Relevance/Judge 缓存不能直接绕过本版流程。
    legacy_1019 参数仅供明确重放历史控制流程，demo 默认不使用；历史检索测试显式指定该参数。

成本边界
固定查询生成、本地原文搜索、去重、引用定位、覆盖记账和引用补取不增加生成模型调用。
新增候选仍需要 Relevance 阅读；更多相关原文也会增加 Judge/Result 的阅读量。
本次省去的是旧候选反复筛选、补取原文重新筛选、Relevance 全量组合评估及其修复调用。
不承诺总 token 必然下降；它取决于扩大检索后新增候选及相关原文的数量。
长 Explanation 可能形成超出默认3轮的查询计划；未执行项目明确列出，不作为已经完成。

主要改动
src/schema_to_workforce/rag/coverage_retrieval.py：固定计划、增量筛选、依赖补取和审计。
src/schema_to_workforce/agents/agents.py：screen_candidates，默认切换新检索政策。
src/schema_to_workforce/agents/multi_agent_workflow.py：分路检索、过滤旧命中、证据与精简缺口交付 Judge。
src/schema_to_workforce/rag/judge_inputs.py：Judge输入字段边界、来源事实、精简覆盖及分包缺口。
src/schema_to_workforce/rag/evidence_context.py：原文搜索排除旧命中、容器正文替换目录。
frontend/src/components/RetrievalProgress.vue：筛选量、补取直交状态、查询计划及未完成项目。
src/schema_to_workforce/rag/delivery_gaps.py：输出缺口记录和一次作答要求。
frontend/src/components/EvidenceAudit.vue：显示遗漏字段、解释与待核验记录。
frontend/src/views/Workflow.vue：不再显示 Relevance 的“证据不足，需补检索”作为新版总判定。

审计字段
retrieval_summary.screened_candidates：实际提交单条筛选的新候选数，不包含接口异常后的重试。
retrieval_summary.relevance_evaluations：新候选筛选批次，不是接口总调用数。
retrieval_summary.supplements_to_judges：保留下来、直接交给 Judge 的补取原文数。
evidence_attempts[].screened_chunk_ids：本批实际筛选的 ID。
evidence_attempts[].skip_reason：无新候选、补取直交或未返回原文。
search_coverage：计划查询状态、未执行/失败查询、筛选记录和补取 ID。
scope_requests：仍未成功处理的请求；context_retrieval_outcomes 保留实际工具状态。
screening_batches：各批单条筛选的原始输出，供逐条核对。

验证
后端：405 passed，3 skipped（原测试缺少样例PDF）。前端：38 passed；前端源码未改，沿用已通过的构建。
后端和前端完整测试、前端构建、源码检查、进程内接口检查见 validation_1022/。
新增 test_1022_retrieval.py 检查：已有支持后继续搜索、无关候选排除、旧命中不重筛、
补取不筛选、一阶引用停止、大结构仅目录、失败保留、覆盖上限及三个 Judge 完整接收材料。
历史测试对其原来的1019行为显式指定 legacy_1019，不能代替1022默认流程测试。
新增默认流程测试共19项；包含初次索引失败继续搜索，以及索引路径失败时保留原文词汇搜索结果。
模型回复均使用受控测试数据；未重新运行Qwen整份PDF，不发布新准确率或实际token降幅。

保存案例的离线重放：
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src ../../eco-policy-agent/.venv/bin/python scripts/verify_1022_retrieval.py
该案例冻结历史首次单条判断、从真实原文补取：5个子片段只筛选一次，补取2条Article全文；
全文替换全部5个子片段，向下仅交付2条完整Article，7条原始记录仍保存在审计中；
补取不再触发 Relevance，且不执行组合评估。报告为 saved_context_replay.json。
该重放刻意关闭正式追加搜索，只验证补取交付；报告明确保留未执行的搜索计划。
脚本可接受历史案例目录作为第一个参数，默认读取上一层1019目录中的保存案例。

本环境禁止本地端口绑定，无法实际打开5122/8022进行浏览器联调；
用 FastAPI TestClient 在进程内验证应用初始化、health 和数据库列表接口。
启动脚本源码来源检查及前端构建通过；端口限制见 http_smoke.json，进程内结果见 app_smoke.json。

输出遗漏处理更新
输出交付政策：1022-output-gaps-v1-no-reanswer。
Result 交付版本：1022-result-delivery-v11-no-reanswer。
本次修改前的1022源码、前端、测试和清单保存在 validation_1022/before_missing_field_handoff/。

- Prompt 明确要求一次给出全部必需字段、真实来源选择和解释；不能确认的信息允许明确留空。
- Relevance 收到回复后不因遗漏解释、评分格式或JSON问题重答。原始回复和 delivery_gaps 保留。
  明确无关但没有给出理由的候选也保留；不替模型编造相关性理由或补取理由。
- Relevance 的字段缺口通过 context_retrieval.delivery_gaps 交给 Judge，原文完整保留。
- Judge 不再修复范围字段。原始编码、已有解释、provided_chunk_ids 和 delivery_gaps 交给 Result。
  部分原文没有解释时，Result 仍收到这些原文，不因只有少数来源编号出现就丢弃其他材料。
- Result 一次返回，不再补交引用、分歧解释、范围说明或其他字段。遗漏记入 delivery_gaps；
  引文错误另外保留为 unverified_citations，不能作为已核验引用。已有来源支持的编码可保留待审。
- 分包阅读阶段也不因漏写解释再读一遍；原包原文保守保留，并标注 reader 的交付缺口。
  保留后的完整原文若仍超出预算，明确记录输入问题，不截断原文、不伪造“已覆盖”。
- 独立依据核查仅由Result执行正常的语义判断，不因交付字段错误再次核查；Judge不再启动此核查。
  真实来源已经选定、仅说明/解释遗漏时保留已有判断并待审；程序不生成缺失的事实或解释。
  主文依据不存在、来源编号错误、引文虚构、明确缺关键事实或依赖外部假设，仍不能标成支持通过。
- 传给 Result 的缺口限于 Judge 自身输出；Relevance 的分析结论仍不作为 Result 的事实或指令。
- result_repair_count 固定为0，judge_delivery_attempts 和核查 delivery_attempts 只有首次回复。
  一次正常依据核查、必要分包和真实接口异常重试，不属于字段修复重答。
- 新增 test_1022_output_gaps.py 的13项检查，以及 test_coding_basis.py 的6项真实核查流程检查；
  旧的“第二次回答补字段”测试已改为验证首次回答保留、零修复调用和错误记录。
- legacy_1019 明确选择的历史控制流程仍供旧记录重放；其旧证据组接口不属于demo默认运行路径。

本次不调用Qwen，不声称测得实际token节省或新的准确率。

Article交付与大结构metadata规则更新
本次修改前的1022源码、前端和测试保存在 validation_1022/before_article_handoff/。
交付政策：1022-article-handoff-v1-fulltext-replaces-fragments。

1. 已有chunk够用时不主动补齐所属Article。Relevance明确无关的候选仍排除。
2. 需要补齐某条Article时，完整正文一次读取。多个子chunk提出相同请求时复用同一条全文。
   全文取得后，替换下游属于该Article、且文字确实能对应到全文的所有子chunk。
3. 当全文与子chunk同时被检索命中，只筛选全文；后续又命中已被全文覆盖的片段，不再筛选。
   如果新检索得到的是既有候选所属Article的全文，直接作为全文升级，不重跑Relevance。
4. 去重依据包括来源文件和条文节点；不同文件、不同章节的同编号Article不会混为一条。
   归属不明、跨Article混合片段、片段文字无法对应全文、或同节点全文相互冲突时，
   保留材料并记录article_handoff_notes，避免为了去重而丢掉尚未确认的内容。
5. 父子替换同时更新补取请求来源ID及context_for关系，保留original_chunk_id供追溯。
   子chunk原文、首次判断和缺口仍在本地审计，不作为独立正文重复输入Judge或Result。
6. Chapter/Section/Title等只返回metadata和标题目录，包括位置、下属Article编号标题、
   container_body_available与container_body_provided=false；不能把目录文本当成适用规则。
   明确需要的Article仍可按独立目标读取。普通提及不自动追取正文。
7. 大结构自身引言可能影响判断时，记录正文未读取及定位信息。
   container_text请求不会取得正文，其失败状态视为政策终止，不随新增材料反复重试。
   已索引的大结构自身正文也会在进入Relevance前转为目录；不会用旧正文升级目录占位。
8. 这些更改仅涉及读取与交付，不修改已有索引、不重新切割，不改变现有size和overlap。
   overlap产生的同条文子片段在全文取得后一起替换；没有全文时仍保留需要的检索片段。

新审计字段
- article_replacements：子chunk ID到完整Article ID的映射。
- chunks[].replaced_by：被全文替换，区别于明确无关而排除。
- metadata.replaces_chunk_ids：全文所替换的子chunk，供审计追溯。
- article_handoff_notes：无法安全替换的原因。
- unread_container_bodies：仅提供大结构metadata时的正文未读记录。
- retrieval_summary.replaced_fragments / metadata_containers：替换数与大结构目录数。
- evidence_attempts[].new_raw_results：原始新候选数；new_results排除已被全文覆盖的子片段。

验证与成本
新增test_1022_article_handoff.py共19项检查，包含真实700/120切割及词级重叠片段的全文替换、
3个片段只读取1次Article、三个Judge和Result只接收全文、晚到子片段不重筛、
跨文件/章节不误合并、混合片段保留、metadata导航不展开正文以及container_text请求终止。
原有“可以读取Chapter引言”的测试已改为检查正文未读、metadata保留。
本地查表、缓存、去重、父子替换不增加生成模型调用。
每个下游请求中同一Article正文只提供一份，并不表示多个Agent共用一次阅读Token。
三个Judge和Result各自消耗输入和输出Token；只有Result再启动最终独立依据核查，必要分包另计。
本次未调用Qwen，不发布新准确率或实际token节省比例。

一阶补取更新
本次修改前快照：validation_1022/before_first_hop/。
政策：1022-relevance-requests-first-hop-only；context_hop_limit固定为1。

- Relevance列出检索候选所需的直接全文、引用、定义、范围等具体请求。
- 每轮新候选的请求一次成批执行，补取原文直接交给Judge，不重筛、不递归、不重试旧请求。
- 每轮正式搜索最多一批补取，默认最多3轮正式搜索，因此补取批次自然不超过3；
  这是流程推导出的边界，不是将引用链任意截断为3层。补取深度始终只有一阶。
- 初次片段补齐所属Article也是一次直接补取；该全文中新出现的引用不再跟进。
- 自动subject to依赖追踪和Chapter目录自动选Article都已关闭。
- 后续正式搜索仍执行；若独立找到下一条Article，可正常作为检索候选处理。
- 只接受当前被筛选候选作为请求来源；对补取原文发起的追加请求保存在拒绝审计中。
- Judge收到一阶政策和未读引用，判断哪些缺口影响编码；不能可靠编码时记录review_gaps或待复核。
  Judge返回补取建议也不会启动新一轮检索或补取。
- 未读引用状态：beyond_first_hop（补取中新发现）、not_requested_by_relevance（未请求）、
  first_hop_unresolved（已请求但未取得）；已独立取得完整全文的引用不再标成未读。
- 新增test_1022_first_hop.py共10项检查，包括13条Article连续引用只补1批、
  同轮多目标、循环引用、各搜索轮独立一阶请求、失败不重试、请求来源限制、
  补齐全文后不追新引用，以及三个Judge缺Article 3时保留缺口且不启动补取。
- 使用模拟回复验证流程，没有调用真实Qwen；不报告编码准确率或实际Token节省幅度。

连续13条Article引用的受控重放见validation_1022/first_hop_chain.json：仅1批直接补取，
Relevance仅1批筛选，下游只收到Article 1和2，Article 3作为未读后续引用记录。

Judge输入精简更新
输入政策：1022-judge-inputs-v1-sources-and-gaps。
修改前快照：validation_1022/before_judge_input/。

1. Judge不再接收完整Resolver报告、Relevance报告或分解阶段的整包审计。
   原始报告仍保存在工作流各阶段与本地记录，程序不会修改或删除它们。
2. 不发送完整查询计划、搜索词、逐次成功补取日志、内部版本号或子chunk替换映射。
   搜索仅交付完成状态、未执行/失败数量及覆盖局限；一阶补取政策保留。
3. 保留完整原题、Explanation和编码选项；自定义Judge提示词遗漏占位符时，程序补入完整任务。
4. 所有保留的Article/片段正文逐字保留；每条输入一份。来源、页码、层级、完整状态及引用
   目标保留；引用提供短选择编号及真实ID。原文绑定和引用完整性检查继续使用原始metadata。
5. Chapter/Section仅提供标题位置、结构标志及正文未读状态；Judge不再读取整份导航目录。
   完整目录仍留在本地审计；相关Article自身仍作为独立原文交付。
6. 必要原文未取得、后续引用未读、解释/字段遗漏、定位歧义及无法合并等具体缺口保留。
   失败和拒绝的请求只保留定位与问题；原始模型回复、堆栈和重复过程记录不送入模型。
   即使某个来源没有交付任何chunk，其来源不可用状态仍保留，不能据缺失推断无关。
   固定程序仅选字段及精确去重，不生成判断理由，也不判断某条缺口是否重要。
7. 原文覆盖保留scope_id、标题位置、完整状态、应读/已提供/未提供数量和来源健康信息。
   去掉可继续补取的Article候选目录及冗长的缺失节点ID列表；仍禁止据不完整覆盖断言不存在。
8. 超预算时按完整原文分包，每包重新构建来源和缺口；其他包独有缺口不反复发送，
   跨包引用明确标为当前未提供。全局和来源不明的缺口保留，分包不能继承整章完整性。
   Judge不再使用通用coverage目录压缩器重建大目录；必要事实超限时由预算拦截，不能静默丢弃。
9. 三个Judge、Result输入隔离、Result最终依据核查、一阶补取、正式搜索及索引配置均继续使用。

验证：新增test_1022_judge_inputs.py共17项，覆盖巨型审计不进入提示词、所有缺口类别保留、
失败/拒绝请求、真实引用与位置核验、覆盖收据、目录移除、自定义任务完整性、分包及输入预算。
后端完整405项通过、3项因缺少示例PDF跳过；前端38项通过。未修改前端源码。
保存案例比较：scripts/verify_1022_judge_inputs.py，报告validation_1022/judge_input_replay.json。
使用冻结的首次Relevance回复及真实原文，同样的2条Article全文保持不变；每个Judge的用户提示词
从约44.3KB降至约30.3KB，UTF-8字节减少约31.6%；Resolver整包为0，交接区块约8.1KB降至1.2KB。
该重放关闭正式追加搜索，保存输入没有编码选项；只比较同样条件下的请求构造。
字节数不是模型Token数；没有调用真实Qwen，不报告实际Token/费用降幅或编码准确率变化。

仅Result独立依据核查更新
流程政策：1022-result-only-basis-v1。
修改前快照：validation_1022/before_result_only_basis/。

- 三个Judge各自给出原始编码、解释、原文选择及具体缺口，直接交给Result综合判断。
- Judge不再调用独立LLM依据核查；普通JSON回复、格式异常回复及每个分包都遵守此规则。
- Judge输出标记basis_verification=not_run、code_validated=false，不能伪装成已经通过独立核查。
  模型自行填写的basis_validation不作为程序核查结果；原始回复仍完整保留在审计中。
- 原文ID绑定、引用与位置校验、原文复制和输出缺口检查继续在本地执行；错误记录不触发重答。
- Result仍独立阅读原文和所有Judge意见；给出最终编码后，保留原有LLM依据核查和处理规则。
  核查不支持最终编码或未完成时，最终输出仍可暂空并记录待复核；不给最终编码时不启动核查。
- “保留一次最终核查”指只保留Result这一道核查。输入超预算时，原有依据核查仍可能分包调用，
  本次没有通过截断原文或丢弃分包来强行限制为一个API请求。
- 未分包且三个Judge都给出编码时，减少3次额外核查调用；其他正式搜索和一阶补取逻辑不变。
- 证据版本更新，旧版已被核查后改写的Judge缓存不会直接绕过本版流程。

新增tests/test_1022_result_only_basis.py共9项检查：三个Judge不核查、不自证通过，
原文与位置错误仍检查，格式异常及分包不触发核查，完整流程保留不同Judge意见，
Result支持/不支持最终编码及不编码时的调用情况。
受控完整流程（6个新候选、无分包）：Decompose 1 + Relevance 6 + Judge 3 + Result 1 + 最终核查1 = 12。
若Result不给编码，则11次；Judge三个不同编码2/1/0及各自理由均实际到达Result。
调用记录见validation_1022/result_only_basis_calls.json；模型回复为模拟数据，真实LLM调用为0。
不报告实际Token节省比例或准确率变化。

本次最终验证：后端405 passed、3 skipped（缺少样例PDF）；前端38 passed。
源码来源检查、进程内health/数据库接口及Python语法检查通过；前端源码未修改。
原1019受保护的92个文件哈希保持一致；未重建索引、未修改size和overlap。

1.pdf最新框架实跑与Token对比入口
双击run_1022_pdf1_benchmark.command，或在本目录执行该文件。
默认输出：runs/pdf1_qwen_1022_v6_benchmark/；重复启动会恢复已有记录，不重复执行已完成题目。
使用Qwen3.6-27B、原始15题及codebook，top_k=5、hybrid_alpha=0.5、3个Judge。
复用最近完整15题运行的169个chunk索引，验证PDF、题目、索引内容相同，不重新切割。
完整15题基线：1019-evidence-v9-source-basis，8/15，API报告输入6876470、输出441204、合计7317674 Token。
另将更新的1019-evidence-v11-result-isolation的7题复跑单列，只比较相同7题，不能当作完整15题基线。
标准答案只由评分进程读取，不传入推理子进程。主指标只计最终发布编码，0/NA/NE等价，
已运行但最终编码为空按未答处理；未运行题不计分。历史空值视0指标仅作为单独辅助列。
记录每次实际ChatAgent.step的角色、输入输出、API usage和错误，汇总输入/输出/总Token及角色调用数。
数据见comparison.html、comparison.csv、comparison.json；逐题模型审计在各题目录。
发生无usage错误时不能从日志精确核算其费用，也不会把没有跑完的15题报告为节省Token。
最初受限执行环境无法解析Qwen域名；之后由用户本机终端完成3+12题真实调用。
完整15题结果见末尾合并报告；旧15题入口的中断记录单独保留，未再运行模型。

首次真实Qwen前三题结果（2026-10-23）
运行目录：runs/pdf1_qwen_1022_v6_first3/；仅1.1.1、1.2.1、1.7.1，完成后自动结束。
标准答案及最终发布编码均为1、2、2；3/3一致，前两题仍有引用/范围解释或证据组交付待复核标记。
本次完整执行：输入876531、输出51457、合计927988 Token，共98次实际模型step且均返回usage。
最近完整15题旧版1019-v9中同样三题：2/3一致，输入1082045、输出69881、合计1151926 Token，115次调用。
完整三题可比用量减少223938 Token（19.44%）；并非每题都减少，主要节省来自1.2.1。
此前中断尝试另有已知236969 Token和1个没有返回usage的请求；包含该尝试，累计已知1164957 Token，
另加未知请求用量。这不能作为“累计实际花费减少19.44%”的结论。
已按归档call_id分开完整执行和中断记录，保留原始日志。当前报告comparison.html/csv/json均列出两种口径。
使用真实API usage，无估算Token。仅有Result最终核查3次，Judge无额外核查；Relevance实际82次调用。
最近7题复跑只与本次重合1.1.1；该旧版同样答1，已单列对比，不混成完整三题基线。

完整15题真实Qwen合并结果（2026-10-23）
前三题3/3，剩余12题11/12，合计14/15（93.33%）；5.7标准答案为0，实际未编码，按未答计错。
完整执行输入4205569、输出277514、合计4483083 Token，499次模型step均有usage。
同15题1019-v9基线8/15（53.33%），7317674 Token、691次调用；新框架Token减少38.74%。
10题有待复核标记，其中9题编码与标准一致；编码一致不代表全部引用/范围说明检查通过。
按Qwen3.6-27b新加坡人民币牌价，输入4.49652元/百万、输出26.97912元/百万，完整执行约26.40元。
旧版按相同单价约42.82元，费用减少约16.43元（38.36%）；未扣免费额度或优惠，不是实际账单。
此前中断尝试已知236969 Token、约1.39元；累计已知4720052 Token、约27.78元，另1个请求用量未知。
完整报告：runs/pdf1_qwen_1022_v6_all15_report/comparison.html；同目录提供CSV、JSON及官方价格快照。
重建报告：scripts/summarize_1022_pdf1_all15.py，仅处理日志、不调用模型。
