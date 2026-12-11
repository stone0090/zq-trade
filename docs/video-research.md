# 视频研究

页面 `/video-research`；独立持久化数据库 `ZQ_DATA_DIR/video_research.db`。单工作线程优先处理下载/导入，再执行离线证据分析，不使用扫描任务队列或交易通知。

支持可直接访问的 HTTP/HTTPS 视频地址（mp4/mov/mkv/webm/m4v）；网页地址没有适配器时标记 `unsupported`。401/403 标记 `auth_required`，没有登录绕过或 HTML 伪视频。接收完成后必须解码出视频帧才入库。相同链接复用任务；不同来源类型返回冲突。相同 SHA 文件复用本地存储，但不同来源元数据保留。只按内容SHA去重，首次遇到不同URL仍需下载才能得知相同内容。

默认目录 `/Users/stone/Documents/Work/交易体系研究/原始资料/视频`；页面可热改，新任务使用新目录。导入复制原文件，保留原容器后缀，不进行转码。失败状态和流水线日志持久化；服务中断后正在处理的任务变成失败，可手动重试。

运行环境：默认探测 `/Users/stone/Documents/Work/交易体系研究/工具/视频分析环境/bin/python`，否则使用项目Python。需要 PyAV、faster-whisper、numpy、Pillow 以及流水线依赖。可设置 `ZQ_VIDEO_PYTHON`、`ZQ_VIDEO_ASR_MODEL`、`ZQ_VIDEO_PIPELINE` 和 `ZQ_VIDEO_DIR`。ASR 默认本地 `Whisper/faster-whisper-small`，只在CPU运行，不调用Qwen服务。

分析先指定有效秒数区间，调用外部 video_evidence/pipeline.py 的转写、场景帧、同源对齐、规则线索、私有GT候选五阶段。每次独立输出目录；完成后核对源视频SHA。ASR警告、边界不完整、未知老师身份及缺失市场证据均保留。完成代表证据提取成功，不代表人工审核或GT认证。

模型调用冻结：`POST /api/video-research/{id}/model-review` 只持久化 `paused` 请求，保存证据bundle路径/SHA及缺失证据；相同bundle复用请求。已实现串行执行器，但默认比较冻结，Web无法解除冻结。真实模型调用和质量验收尚未进行，当前不能声称Qwen观点提炼效果已验证。

本地验收入口8031为独立数据目录；用户8006和实时观察8030不重启。

## 全片与批量解析

单条“全片分析”及勾选后的“全片分析所选”均生成持久化 `full_runs` / `video_chunks`，保留区间分析模式。默认每块300秒、重叠15秒，是可通过API调整的工程设置，不是交易规则。完整计划仅表示待执行，真实覆盖初始为0。

API：`POST /api/video-research/{id}/full-analysis` 参数 `chunk_seconds`/`overlap_seconds`；批量 `/full-analysis-batch` 增加 `ids`（最多50）。批量逐条返回成功与失败，单条错误不抹掉其他视频任务。`GET /full-runs/{id}` 返回块状态、历史尝试、合并覆盖和被拒绝的完成证据；`POST /full-runs/{id}/resume` 只恢复失败块。`GET /chunks/{id}/evidence` 与 `/chunks/{id}/frames/{index}` 用于带原视频时间的分块证据查看。

每块五阶段独立执行，同一个worker串行处理；成功的块不重跑。重启把运行中的块恢复待执行，原尝试标记interrupted并保留输出；失败块须显式继续。每次尝试使用新目录，历史记录和原始视频不覆盖。相同视频SHA与分块参数重提交会复用已有全片计划。

覆盖只计入完成且仍可核对的五阶段manifest与同源bundle，重叠时间用区间并集合并；缺失/损坏证据拒绝计入。即使合并覆盖达到视频时长，仍不是原音或语义审核；ASR可能遗漏，边界段可能被剔除。各块GT候选全部保留，重叠候选尚不自动去重或认证。模型队列保持冻结，提炼执行器已准备，真实全文观点提炼与效果尚未验收。

实际恢复验收使用30秒派生工程片段三块0–12/9–21/18–30；主动中断第2块后重启，最终尝试数1/2/1，覆盖并集30秒。此派生片段不用于老师GT核验，派生操作与原源指纹见验收目录derivative-manifest.json。原第15课MOV760–790秒的单区间验收另有完整原源绑定证据；整课891.9秒全片运行由主会话独立进行，不能用工程片段替代。

## 数字全零尾段（P33）

共用工具直接解码原生音轨，按原生PTS和采样率选择 `[start,end)` 的所有声道有效样本，不混音、不重采样、不填零。所有采样必须有限且精确等于0；微小非零也不属于此状态。无有效样本、区间越界、缺失时间、歧义多音轨和非有限样本拒绝判定。非零样本的ASR空输出保持失败。

全零实际样本允许 `completed_silent`，跳过ASR，保留空transcript及带原源SHA、选中采样索引、通道格式、样本计数、精确非零计数和时间戳缺口的native_audio_audit.json，后续原帧/对齐/线索/候选仍正常执行。bundle和Web会核对证明文件指纹、原视频SHA及区间；非静音空转写不能借此通过。

原MOV有少量PTS跳变/重叠。缺口没有实测采样，不推断为零；报告分别列请求处理区间、实际全零样本时间区间和无采样时间缺口。`full_pipeline_coverage_verified` / Web `full_video_analysis_completed` 表示请求区间全部执行，不等于原音完整覆盖。缺口存在时 `native_audio_sample_coverage_verified=false`；普通ASR块没有原生采样完整审核时为null，不推断true。音频听审、语义审核和GT认证仍为false。


## 本地模型提炼执行器（P34，默认冻结）

队列独立于视频解码、扫描和交易。区间证据或完成分块可点击“加入模型待执行”，只生成paused记录。保存本地地址、实际部署模型名称、思考开关、最大图片数量、输出token上限；不读取任何密钥。只允许无凭据、无query/fragment的loopback `/v1` 地址，HTTP重定向不跟随，代理环境不使用。

比较冻结由 `ZQ_VIDEO_MODEL_COMPARISON_FROZEN` 控制，默认1。仅在主会话明确确认比较全部结束后，才可为研究Web进程设为0；不改动或重启模型比较服务。Web没有解除冻结按钮，冻结时不能开启人工执行开关，worker与执行API在网络请求前检查冻结。解除后还须在页面开启人工执行入口、填写已部署模型名称，并逐条点击执行；开启开关不会自动运行paused任务。

一个工作线程加SQLite运行中排他检查，并用全项目共享的本地端口文件锁串行发送请求，OpenAI兼容 `/v1/chat/completions`。不创建模型CLI、不启动或切换模型服务。中断任务不自动重放，须人工重新执行，避免未知完成请求重复消费。

输入只包含同源ASR与实际已提供图片，不包含规则线索或先验GT候选答案。传入source_line/start/end/text、原视频和bundle SHA、实际frame_id/time/SHA、被省略的帧ID、原音和语义未审核状态。最多图片数只是工程设置；没有提供的帧不能引用。段落与最近提供帧的时间差明确保存，`nearest_timestamp_only`不证明该时刻精确画面，不推造价位或决策截止。

每次尝试独立目录 `video-model-artifacts/{job_id}/{attempt_uuid}`，保留原bundle、输入manifest、合同快照、request.json（含真实图像）、parameters.json、原始HTTPresponse.raw及指纹、模型原文、解析proposal、引用/角色validation或failure.json。超时、HTTP失败、截断、非法JSON/非对象、无角色、越界引用、引用未提供帧、条件计划误写实际放行、自称GT认证均不记作成功。失败重试保留历史目录。开启思考后内容若不是可解析JSON，也会如实失败，待真实服务验证后调整。

`completed_pending_review`只表示结构、引用存在性和部分角色约束通过，不证明观点正确、老师身份、原音、行情、未来隔离或交易放行。候选不能直接写标注表/交易提醒。valuable_views与gt_candidates分别展示，原始响应保留；当前actual_model_quality_verified永远false。

API：PUT `/api/video-research/model/settings`；POST区间`/{video_id}/model-review`、分块`/chunks/{chunk_id}/model-review`入paused队列；GET `/model/jobs/{job_id}`查看记录；POST `/model/jobs/{job_id}/execute`人工提交；POST `/model/jobs/{job_id}/pause`只暂停未开始任务。

本批测试含明确标注的工程假响应与真实课程bundle的离线输入准备。冻结期间真实Qwen调用次数为0；工程通过不代表模型实际或质量验收。

读取超时（秒）可配置60–1800，默认900，保存到每次parameters.json。客户端超时、网络中断或服务关闭不证明模型服务结束，记录unknown_remote_completion，保留现有响应/失败日志，本队列后续请求暂停。超时任务不自动重放；必须人工核对原服务空闲并勾选确认，再提交该任务。确认只表示操作者确认空闲，不改变原尝试的未知完成记录。服务明确返回结束原因另记server_finished，与网络失败区分。

普通音频边界PTS缺样本不能阻止ASR：审计保留有效非零样本及缺口，native_audio_sample_coverage_verified=false；仅部分观察样本为零但请求边界未达到时eligible_for_silent_bypass=false，仍须正常ASR。完全没有有效样本、非法区间、非有限数据等仍失败。completed_silent继续要求两个请求边界均有实际有效样本，并保留内部时间缺口，不能声称未采样区间静音。

已有全片证据接入：POST `/api/video-research/import-completed-plan` 接收本地 `plan_path` 和可选 `failed_attempt_dirs`（分块序号字符串到旧失败目录列表）。先重新核对原视频SHA/真实可解码时长、完整分块区间及各块五阶段与证据同源绑定，再事务写入原视频索引、成功结果和旧失败尝试。该入口直接引用原文件与输出目录，不复制视频、不排队ASR，不采用计划中的完成/GT标志。相同执行来源可幂等导入，冲突来源拒绝覆盖；来源计划及流水线/证据指纹留档。外部旧失败提供独立目录，须验证失败流水线区间和原视频来源；有ASR provenance时还验证SHA。

全片模型输入准备：页面“准备全片模型输入”或 POST `/api/video-research/full-runs/{id}/prepare-model-inputs`。完整块分别生成待执行输入，聚合manifest为每条转写、帧、遗漏ID及时间偏差保留chunk/bundle作用域。原始重叠转写不自动合并；不会生成无界单次模型请求或发送HTTP。任务均为paused、尝试0，实际执行仍受冻结限制。`omitted_frames`仅表示已提取帧被选择上限省略，零遗漏不证明场景检测提取了全部关键画面；最近时间关联和大偏差均不能证明语义同步或错误对应。待绑定的外部补帧不会静默混入。

补帧输入修订：每个成功块的“补帧与输入版本”接收本地视频帧manifest。POST `/api/video-research/chunks/{id}/supplement-frames` 参数 `manifest_path`；GET同路径 `/input-revisions` 查询版本历史。先校验源视频实际SHA、manifest视频SHA、每张可解码图片的文件SHA、实际时间有限且在原视频及目标块内、重复帧，再创建独立修订目录。新增frame ID在父帧列表后追加，旧bundle/request均不改写；保留父bundle SHA、补帧manifest原始字节/SHA/原路径、新增实际时间和图片SHA。并发父版本改变时拒绝提交，验证或事务失败清理目录，不记录成功版本。

准备全片输入和“加入模型待执行”使用对应块最新已校验修订；旧paused任务及旧输入继续保留。生成新的bundle/request SHA与重新计算的最近帧时间差；按现有帧上限省略的新增帧仍不能引用。通用引用校验同时检验修订链、原转写不变、旧帧绑定不变、新帧与补帧清单一致，且仅允许新请求实际提供的frame ID。新增画面不代表听审、同步语义、决策时点或GT认证。无需重跑ASR，修订和准备不调用模型；实际执行仍受比较冻结限制。

增强提帧：共享 `scene_frames.py` 默认hybrid，旧策略可用 `--strategy legacy` 重现。按2秒采样，比较320×180灰度图的6×8局部块及像素对比变化；局部变化与上次选中帧累计比较，避免每一步小变化被相邻帧平均稀释。30秒定时保底、末尾保底，变化候选4秒间隔去重；参数均为可调工程设置，不是交易条件。每张原始帧保留actual time、SHA、选择理由；scene_candidates记录全体观察值、未选数量、PNG体积、提取耗时、策略源码SHA。无OCR/文字语义识别，像素对比变化只能发现文字候选；采样间的瞬时变化仍可能漏掉，定时保底保留不同时间的静态画面用于讲解定位。

完成块可点“增强提帧”，只重跑提帧，随后通过补帧修订链保存新输入，不重跑ASR、不调用模型。POST `/api/video-research/chunks/{id}/refresh-frames` 接收 `step/fallback/local_threshold/min_spacing`；结果含选帧理由、帧数、已有帧去重数及新revision。对旧bundle的毫秒时间舍入，只在图片SHA一致且时间差≤1毫秒时判定已有同帧，保留不同时间的周期保底帧。新模型输入仍受逐块帧上限限制，遗漏显式报告，旧输入与请求保留。第14课已知3个课件状态和第20课2个图表版式的实测只证明这些可视内容被保留；不证明所有画面完整、时间同步、讲解语义、GT或模型交易能力。

音视频轨道终点不同：`track_ranges.py` 单独规划请求视频范围、原生音轨范围/精确有理终点、实际音轨交集和无音轨画面区间，浮点端点向音轨内侧取值。未来转写只审计/转写真实交集，原视频请求范围保留；native内部PTS缺口仍独立记录。无音轨尾段不是数字静音，不补零；整个请求无音轨交集时转写明确拒绝，画面可独立提取。音轨交集内的零样本只能证明该交集数字静音，不能证明尾段静音。

pipeline和bundle保存轨道规划与实际共同五阶段范围；coverage checker分别统计视频请求执行范围和五阶段共同范围。ASR裁剪成功不能算全片五阶段无缺口完成；已知无音轨尾段使native覆盖保持false。Web导入可显式设置 `allow_partial_attempts=true`，允许已成功尝试的真实区间小于原计划块范围，分别持久化原请求和实际执行范围并保留旧失败；默认仍严格拒绝裁剪区间冒充完整块。页面展示五阶段共同范围、尚未执行画面、无音轨区间和原生采样内部缺口，不自动补跑ASR。音轨裁剪后的区间只允许其实际证据范围内的补帧/增强提帧，新输入不改变GT资格。

### 请求协议与审阅字段（P41）

视频提炼请求使用当前本地 mlx_vlm 支持的顶层 `enable_thinking`。思考勾选表示请求偏好，不能证明服务实际启用。新尝试在请求前后只读获取 `/metrics`；仅当请求计数恰好增加一、服务空闲、时间/模型/usage对应本次请求时，保存 `runtime-observation.json` 的实际模式及一致/不一致状态。无凭据或无法归属时显示未验证；旧尝试不补写凭据。

`web/schemas/video_extraction.json` 随系统提示明确传递，独立冻结为 `output-schema.json` 并记录SHA。当前通过提示传递schema，不宣称服务端约束解码已开启。新版本检查本地schema使用的type/required/enum/const/anyOf等结构以及原有引用、角色、资格限制；证据类型只允许explicit_utterance、visual_observation、model_interpretation，缺失与非法枚举分别报错。

候选增加 `source_context`、`condition_or_exception`，保留假设、事后展示和待调整条件；周期无直接依据时 `timeframe` / `timeframe_evidence` 均为null。周期证据有来源编号也仍需人工确认标签含义，引用存在性不能证明它确实是周期。

每个模型任务可点击“预览请求参数”，冻结一个独立预览目录，不排队、不调用模型、不增加尝试次数；使用已保存设置。预览不是下一次执行的预约，执行时重新冻结实际参数。旧失败和原响应保留，新参数预览不能使旧尝试通过。P41未进行任何新模型生成；生成能力和语义质量仍待下一独立批次验证。

### 思考预算（P43）

现有配置新增 `thinking_budget`，对应请求级顶层字段。可保存思考1024、总输出8192的独立参数；总输出 `max_tokens` 包含思考与最终内容，并非独立最终答案配额。预算必须为小于总输出上限的正整数；留空/null沿用服务默认，兼容原有配置。非法值和与总量冲突的配置拒绝保存。

参数冻结、预览及运行回执显式记录请求思考预算与总输出上限。超时也保留这份预算回执；实际预算执行未取得可靠凭据时保留未验证。当前服务metrics不提供可验证的有效预算值，不能以请求参数当作预算实际生效证据。

本机源码的预算机制在思考块超限后强制结束序列，再使用剩余共享总量；有边界开销，不能承诺精确1024或固定保留7168个最终token。P43仅验证请求解析、工程测试及真实页面保存/预览，未调用模型、未重启服务，也未改变P42旧响应；预算收束和最终提炼质量留待下一次实际验证。

### 通用逐项出处合同（P45）

当前输出schema为v3，旧v2单独保留。假设、一般规则、条件计划保留 `unknown/not_a_verdict`，关注与等待用独立 `action_state`；实际裁决也只标记为报告中出现、待复核。逐条 `quote_bindings` 将原文绑定到具体 `source_line`，跨段陈述逐段引用，不拼接引文。周期证据区分ASR逐条引用与画面标签。

知识项区分观察、规则、执行动作；执行主体与触发条件单列，软件自动化提案单独保存且不得自称老师确认或实现验证。条件状态区分已观察、未来待满足、假设、事后与未知；证据缺失的未知条件必须提出复核问题。逐项工程检查允许有效知识项进入待审阅状态，但任一候选失败仍使整份提炼未通过。字段与引用检查不能证明自然语言忠实、交易条件成立或老师GT。

P45仅做通用合同、提示词、校验器和隔离Web验收，不生成模型响应，不改写P44原响应，也不改变生产扫描或交易逻辑。

### 连续语境与人工上下文审阅（P47）

当前schema v4；v2/v3保留为独立版本。每项结论保存连续ASR起止行、同一示例背景和逐行出处，单列筛选、关注、预警后复核、开仓或持仓阶段。条件同时保留时间状态和原模态：建议/最好、可能、必须、假设不能互相替代；未来待满足不能由后验走势确认成已发生。未知条件列入未解条件，背景不清也保留复核问题。软件提案区分原材料建议和新增工程建议，原材料建议绑定原句，但不据此确认老师身份。

“审阅完整上下文”以及只读API `/api/video-research/model/jobs/{id}/context-review` 展示连续原文和跨度内未引用行。旧记录只推算引用起止范围，不改写旧响应，也不补授新合同认证。报告不使用交易词关键词去判断哪一行一定是条件；提示所有未引用行，由人核对条件、模态、阶段、例外与背景。范围外也可能有重要语境，无引文缺口不能证明完整。

工程通过的规则仍待上下文/原音/语义审阅，`context_review_status=pending`，`accepted_as_complete_rule=false`。P47不调用模型生成，不修改历史响应或核心扫描链路。

### 传输持久化与紧凑合同（P49工程方案及实现）

传输与输出合同独立选择并冻结：现有默认保持 `json_v1` / v4；可选择 `sse_v1` / v5。协议变化必须单独注明，不与旧JSON请求算作同协议比较。真实模型尚未进行SSE/v5完整提炼验收。

SSE方式保留精确原始字节 `response-sse.raw`，每个完整事件以原始base64及指纹追加到 `response-sse-events.jsonl` 并flush。正文与原始推理字段分别追加到本地通道文件并flush，API仅提供计数/传输回执，不展示推理正文。未结束、断流、读取超时或总期限到达时保留partial和服务完成未知，阻止队列自动重放。仅收到 `[DONE]` 且首次 `finish_reason=stop` 才解析最终正文；`length`、空正文、缺结束标记、冲突终态、终态后候选事件都不能成为完成提炼。原始字节先保存，解析错误仍留证据。usage完整保留在事件和回执，未收到时为未知。`response-assembled.json` 是事件的本地重组，不伪装为原HTTP JSON；原始事件始终保留。

JSON方式保留已有读取超时配置（60–1800秒）。总请求期限新增60–3600秒；SSE在接收时检查总期限，阻塞等待仍受配置读取超时约束，不能承诺精确墙钟截止。容量提示采用明确的规划假设：预填充120秒、解码8token/秒；8192预算约1144秒，900秒不能保证完成。提示不是实测吞吐或完成保证，也不改变模型服务全局参数。

v5把 `{id, source_line, quote}` 放到统一evidence池一次。观点、条件、执行动作、阶段、背景及软件建议通过ID引用；模态引用关联原始条件原句。连续范围、阶段、条件清单、时间状态、模态、未解条件均保留，不限定观点数量，不仅凭关键词挑规则。所有ID和池中原引文必须合法；本地派生 `proposal-expanded.json` 提供逐行原文与连续上下文审阅，原始 `proposal.json` 不改，派生展开不算语义修复。v2/v3/v4旧结果和失败文件不改写。

本轮只用真实loopback HTTP假服务检验原始事件早于终态落盘、stop/usage、断流/EOF、慢响应超时、length、null正文、冲突终态与总期限，并在冻结隔离Web/API查看真实假服务记录和新请求预览；没有实际模型调用。引用正确仍不能自动证明模态解释、全部条件或完整语境正确，所有规则留待人工/原音/语义审阅，GT保持0。

非流式JSON的HTTP正文也按字节增量保存到 `response.raw`，另用 `http-body.json` 记录partial/complete；读取或期限失败不把原始残片作为JSON解析。这里客户端流式读取HTTP正文不改变模型请求的 `stream=false`，仍属于JSON wire协议。两个方式的截止检查都不是严格墙钟中止模型服务，客户端离开后服务是否空闲必须另行核对。

## P51 ChartPlayers 采集衔接（工程接入）

`/research/videos` 与既有 `/video-research` 共用视频研究页面，默认周会、列表和工作队列周会优先。
粘贴 `https://www.chartplayers.com/detail?video_id=...`，调用既有
`POST /api/video-research/download`（sources / source_kind）。仅登记待采集任务，不开启下载器批量，
不调用模型。规范化域名及来源ID去重；来源类型冲突报错，内容SHA不覆盖来源身份。

下载器接口交接来自 `协调/下载器与Web采集接入核查/接口与状态交接.txt`。
当前组件只有带本地认证的 `/queue`、`/capture`，无登记页面或启动正常播放的通用接口。
本接入读本地脱敏 `download-state.json`，不读取扩展连接密钥/密码/Cookie、捕获媒体签名地址，
不请求其 `/capture`，不启动组件、不重启共享服务。组件目录默认
`/Users/stone/Documents/Work/交易体系研究/原始资料/视频下载器`，可用 `ZQ_CHARTPLAYERS_ROOT` 指定。
TCP8793是否可连接仅作组件连通线索，不证明扩展已加载/重载或网页鉴权成功。

每条任务：

- `POST /api/video-research/{id}/chartplayers/sync`：用户刷新组件状态，保存白名单 sidecar。
  capture_observed、file_saved、full_decode、semantic_review、qualified_gt 分别记录。
  保存 source_id/canonical_page_url/date/source_kind/queue_order、媒体状态及最近10次脱敏尝试、
  来源SHA、播放器期望时长、组件验证版本/各轨统计/脱敏诊断。原始组件状态仍为其权威记录。
  HTTP200自定义/受保护媒体 blocked 保持受阻；只在观察401/403时标鉴权未就绪。
  不登记来源、状态不匹配、组件离线和待播放器采集分别显示，元数据不代表视频文件。
- `POST /api/video-research/{id}/chartplayers/verify`：仅 downloaded 且组件 full-decode-v2、
  全轨及覆盖标志通过的文件可以排入独立校验；已知播放器时长也要求其覆盖标志。
  旧首帧与 downloaded_unverified 拒绝，不改写 downloaded，不升级旧记录。
  工作队列按确切来源目录读取文件，核字节数/SHA，将文件复制到任务管理目录，调用组件
  当前 probe 全音视频轨解码，再次核SHA。保留来源版本/统计及校验程序指纹，校验失败文件保留。
  full-decode-v2 是工程解码/时间覆盖，不证明音画语义同步、原课程无遗漏、老师裁决或GT。
- 成功后仍需用户明确点击区间/全片分析。排队及调用离线流水线前核对管理文件指纹。
  不自动触发ASR、模型提炼或交易任务。既有普通本地import的首帧probe不计为这个完整性验收。

实际年度队列313（53周会、260每日），本批真实完整下载0、GT0；两期真实受阻记录没有升级。
新的未知页面可以在Web登记，但组件当前没有新增来源API，必须补组件登记能力，页面明确待处理。
真实播放器/扩展当前加载版本未验证；Polyv非标准/受保护媒体并未解决下载适配。
P51 34项API/实际合成文件解码/视频旧流程回归通过，浏览器8057隔离夹具覆盖页面操作；
组件连通性故障为替身，完整片为2秒合成音视频，离线分析只排队、ASR及模型调用0。

## P52 新链接登记（替代P51的待补接口部分）

新组件已实现 `sources-register-v1`；最终合同为
`协调/下载器新来源登记接口/interface-contract.json`。
Web先提交本地任务事务，再对127.0.0.1组件做实际HTTP登记，失败也保留用户任务。
既有 `POST /api/video-research/download` 传 sources/source_kind，可单条提供 source_date（YYYY-MM-DD，
可省略/null）。详情URL规范化成严格www域名，只保留video_id；登记目前仅周会/每日来源。

先读取 `GET /queue` 的capabilities，严格要求版本、登记路径、本机认证及不会自动采集/下载、
新增来源必须手动采集的声明，再POST `/sources/register`。旧queue无capabilities、协议不符、
HTTP404均是未接通，不记为已登记。接入200/201响应时严格校验source对象、必需字段、created/
date_updated布尔、queue_order整数、来源身份、日期、状态及自动行为false；畸形201同样记失败。
新建还要求source.manual_capture_required=true。已登记后读同源组件状态，保留旧采集状态。

`POST /api/video-research/{id}/chartplayers/register` 以 `{date?: ...}` 明确重试，同一Web任务与
同一组件来源幂等；重试会重新核查能力。类型/日期冲突409不覆盖原来源；认证403、连接失败、
写失败500、无效响应分别显示。`sync`仍只刷新状态，不自动重试登记或触发下载。
页面增加可选单条日期、失败重试及“已登记 · 待正常播放器采集”，不是自动下载成功。

本机端口默认8793，可用 `ZQ_CHARTPLAYERS_PORT` 配置；HTTP仅固定127.0.0.1，不跟随重定向，
不使用系统代理。连接密钥只在后端内存和本机认证头中使用；优先环境变量
`ZQ_CHARTPLAYERS_LOCAL_KEY`，否则读 `ZQ_CHARTPLAYERS_KEY_FILE` 或组件extension/config.js中
LOCAL_KEY（文件须非组/其他用户可读）。不读取密码/Cookie，不将密钥放入公开设置、JSON、
错误或交付报告。组件状态目录仍由 `ZQ_CHARTPLAYERS_ROOT` 对齐；不改写下载组件目录。

P52 44项工程测试通过，其中10项实际新组件loopback HTTP登记测试。畸形返回/旧协议/404为
限定故障HTTP处理器；写失败通过真实状态文件目标目录冲突触发，Web任务保留后可重试。
浏览器8058连真实新组件隔离服务，完成5个新来源登记与旧协议/离线/404/500恢复，采集次数0、
下载工作线程0、模型/ASR/通知0。主会话独立复核10项通过。52历史文件0变更。

对实际8793仅只读GET /queue，仍无capabilities；未重启或部署它。实际年度313仍完整下载0。
新代码与隔离接口通过不代表生产已启用、Chrome扩展重载、正常播放器授权或真实整期采集。
登记源仍需用户正常播放；Polyv自定义/受保护媒体、真实整片、语义及GT资格均未完成。
