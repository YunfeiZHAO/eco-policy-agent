1127version — 基于1024version的检索、补取和原文保留更新

用户指定安装位置：
/Users/wangyin/Documents/Research/agent_for_policy/1127version

当前构建位置：/private/tmp/1127version
本次会话的文件系统沙箱拒绝创建指定目标目录。因此代码、测试和发布文件先在临时目录完成。
可在自己的终端运行本目录 install_to_requested_path.command，安装器只向上述精确目录复制；目标已存在时拒绝覆盖。
安装后双击 start_1127_demo.command。前端5127，后端8027，避免与1024版的5124/8024混淆。
原1024代码及既有文件保持不变。新版本复制了原有数据、配置与历史记录，未改动原库。

一、正式检索和Relevance
1. 先执行原来的三轮正式检索，查询计划、每轮任务上限和检索参数保持原逻辑。
2. 三轮候选汇总、去重。可确定为同一Article且被全文完整覆盖的子片段，在筛选前合并。
3. Relevance统一筛选，仍逐chunk调用模型、最多8路并行，不是把所有候选放进一次模型请求。
4. Relevance仍以needs_context和具体请求决定补取；仅执行一批直接请求。
5. 补回材料不重筛、不追新引用。多个请求涉及同一完整Article时复用原文和关联，实际提取一次。
6. 首次检索包含在三轮预算内。计划超出预算的查询仍明确记录，不宣称全文穷尽或自动证明不存在。

二、原chunk自身的补齐和替换
1. 单Article且可可靠定位：可以按需补全文；只有同来源、同Article且原片段文字全部被全文覆盖时才能替换。
2. 无法确定所属Article、只定位到上层结构：原文保留，不扩取整章，不转换成目录。
3. 跨Article、跨章节等混合chunk：原文保留，不自动补齐其涉及的多个Article，不做整块替换。
4. article_location_reviews记录“无法确定所属 Article”或跨结构信号，blocking=false。
5. 信号仅用于复审，程序不据此改编码或阻断流程。被禁止的自我补齐不作为必须解决的补取缺口交给Judge。
6. 旧位置版本的节点编号不被盲目复用；重新依据原文和结构定位。不能可靠对应时保留原文。

三、引用补取是另外一条路径
原chunk明确引用且Relevance认为需要的目标：
- Article：保留原chunk，另加被引用Article的全文。
- Chapter/Section/Title/Part/Module/Annex/Schedule等：保留原chunk，另加目标标题、结构目录，不获取其整段正文。
- 定义请求：沿用确切源术语、可核实唯一目标的限制。
单Article全文可以覆盖其他同Article子片段，不能因只覆盖混合chunk的一部分而删除整个chunk。
补取失败和真正的材料缺口继续保留原有审查逻辑；复审标记自身不是编码门槛。

四、标题解析
支持Article 7-03、7.03、常见Unicode连字符、编号周围空格、大小写、全角数字、Art.及部分常见语言标签，
以及标题标签与编号分行/跨页、连字符编号分行、字母后缀和bis/ter/quater等常见后缀。
普通行内引用（如Article 7-03 shall apply）不得被当作新标题。
正文存储不做上述字符规范化；规范化仅用于结构识别。
不宣称覆盖所有协定写法：不可靠的定位保留原文并进入非阻断复审信号。

五、界面和兼容
- 1127版本标识、新启动入口、5127/8027端口。
- 时间线区分搜索收集、统一筛选、单批补取。
- 展示独立的Article定位复审信号。
- EVIDENCE_VERSION和位置metadata版本已更新；旧Relevance/Judge缓存不直接复用。
- 默认retrieval_policy为search_then_screen；coverage_incremental保留为新流程API别名。
- legacy_1019仅保留历史回放能力，不是默认流程。
- README_1022/1024、旧脚本、历史runs和验证目录仅作历史材料。

六、验证
后端：440 passed，4 skipped。
跳过项：3项没有其要求的样本PDF；1项1013历史数据库配置快照不完整。
另有1条原有测试返回布尔值的pytest警告，不是本次功能失败。
前端：40 passed。
生产构建通过；现有单个bundle较大的构建提示仍保留。
启动入口--check通过，确认加载1127源代码、证据版本和检索策略。
新增25项后端测试覆盖本次需求；实际协定PDF的解析/分块完整性测试也通过。
未运行真实模型对照，不声称实测节省token、耗时或提高编码准确率。

七、主要文件
src/schema_to_workforce/rag/coverage_retrieval.py — 先检索、后筛选、单批补取
src/schema_to_workforce/rag/evidence_context.py — 原文保留、可靠定位、补取复用
src/schema_to_workforce/utils/treaty_structure.py — 标题编号和引用解析
src/schema_to_workforce/rag/article_handoff.py — 仅单Article的无损全文替换
src/schema_to_workforce/rag/compact_requirements.py — 与新流程一致的Relevance要求
src/schema_to_workforce/rag/judge_inputs.py — 复审标记不成为必须解决的补取缺口
frontend/src/components/EvidenceAudit.vue — 非阻断复审信号
frontend/src/components/RetrievalProgress.vue — 新流程进度
validation_1127/ — 测试输出、变更清单、原版本完整性核对
