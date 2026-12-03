# 运行数据约定

代理根据材料进行专业分析并实际生成Markdown；run.json是输出核验记录，不是要求使用者手工填的问卷。此结构补充原模板，不能替代完整方法字段。

顶层字段：

- schema_version: 1；enterprise_id：匿名代号；mode：fictional或private；status：draft、pending_evidence、reviewed。
- sources: [{id,title,locator,kind,category}]。kind区分original、user_context、historical_output、fictional；category标明业务结果、正式评估、行为访谈、校准、主管评价、同事反馈、本人陈述等来源类型。Ready Now必须有明确的至少两种category，不能用两个文件名代替两类证据；独立性另行人工核查。来源引用限本次授权材料。
- standards: [{id,version,role,strategy,capability,behavior,experience,source_ids,state}]。state为draft或human_confirmed。
- people: [{id,current_role,target_standard_id,willingness}]。
- evidence: [{id,person_id,source_id,locator,kind,level,observation,standard_ids,period}]。kind为fact、inference或missing；level为一级/二级/三级/待核实；历史产物的概括未经原始核验不能标一级fact。
- judgments: [{id,person_id,standard_id,standard_version,evidence_ids,readiness,confidence,reason,counterevidence,missing,human_confirmed,confirmation_role,checks}]。confidence为高/中/低/未知；checks为performance_stable、capability_fit、similar_complexity、willingness、risk_controlled布尔值。Ready Now须human_confirmed=true且上述全部true，引用不少于两种来源类型和一条一级事实。确认角色是来源中的角色，不是代理自行签署。
- plans: [{id,version,previous_id,person_id,standard_id,evidence_ids,goal,gap,task,deliverable,criteria,support,authority,owner,due,next_action,state}]。完整版本快照；state为draft或human_confirmed。
- reviews: [{id,plan_id,next_plan_id,evidence_ids,diagnosis,decision,reason,status}]。decision为adjust、retain或pending；status为observed或pending_evidence；observed需要本轮已录入证据，至少有一条超出原计划引用快照的新证据；发生时间和是否真为本轮观察仍需核查来源。adjust要有新版本且内容实质变化，retain要有具体证据与保留理由，pending不得编结果。
- metrics: [{name,value,numerator,denominator,period,source_ids,limitation}]。无数据value=null；不能写0代替未知。
- artifacts: ["01_config.md", "02_standards.md", "03_cards.md", "04_calibration.md", "05_succession.md", "06_idp.md", "07_reviews.md", "08_changes.md", "09_dashboard.md", "10_index.md"]。这些文件须真实存在且有实质内容。

对同一对象保留旧判断及旧计划，新判断写明替代关系和证据变化，不能把历史Ready Now视为当前有效。来源撤回/更正、标准版本改变或意愿变化时标记旧判断失效，并在报告列明。校准会、继任风险地图、流动和指标的详细内容按原方法写进对应报告；JSON仅核验关键链路。

验证器检查结构、引用和部分门槛，不自动判断材料真假、跨来源独立性、判断质量或客户数据是否可公开。这些需要人工和独立审查。真实任务没有执行反馈时，允许完整的方案产物加pending_evidence状态，此时“流程可继续”不等于“真实闭环效果已验证”。

## 业务问题驱动的运行记录

业务基础字段从 schema_version=2 起使用。完整人才盘点用版本3，另见[个人报告约定](personal-reports.md)；上述字段保留，另加下列信息。字段由代理生成，使用者无需填JSON。版本1用于兼容已有案例，不视为已具备这些约束。

- business_case: {id,question,business_owner,decision_due_day,horizon_days,source_ids}。所有day相对模拟或实际T0，日期基准在报告写清；不得将模拟时间当作实际发生日期。
- positions: [{id,standard_id,need_by_day,coverage_status,interim_owner,interim_state,origin_risk,source_ids}]。coverage_status为unknown、proposed、confirmed；interim_state为not_arranged、proposed、approved。origin_risk说明调出候选人的原岗位风险。确认覆盖必须有当前有效、可立即接任的已确认人选，或有到位期限前获批的临时覆盖行动。
- judgments补position_id、readiness_code、readiness_days、willingness_status、availability_status、assessment_state。readiness_code为ready_now、one_two_years、three_four_years、long_term、unknown、not_ready；文字说明仍给人阅读。readiness_days未知用null，不硬猜；可立即接任为0。意愿为agreed、declined、conditional、unknown，可释放性为available、not_available、conditional、unknown。assessment_state为active或superseded。Ready Now须意愿agreed且可释放available，旧有检查也全部满足。
- actions: [{id,position_id,person_id,action_type,owner,accountable,due_day,state,acceptance_criteria,source_ids,plan_id}]。person_id允许null；类型为development、interim_cover、search、evidence。state为proposed、approved、in_progress、completed；后三者必须有approval_source_id，completed还需completion_evidence_ids。计划关联须对应同一人才。提出负责人不代表对方接受；建议写proposed。
- 已确认标准和判断补confirmation_source_id，指向授权材料中真实或明确模拟的确认记录；标准还须confirmation_role。确认标准不等于确认人才或任务。
- metrics的数值指标补metric_type（ratio或count）、period和scope。ratio的value为0至1，等于numerator/denominator；分母为零时value=null并说明原因。未知值注明limitation。面向人的报告可换算百分比，但保持口径一致。

每轮索引首段记录T0、当前轮次、最近反馈、未决问题与下一步，支持暂停后继续。标准变更时用新的标准ID和version保留旧标准，旧判断指向旧标准并标superseded；避免改写旧标准导致历史引用失真。目标岗位改变时计划补target_change_reason，并重新核对证据适用性。反馈后的新计划须引用触发修订的证据。
