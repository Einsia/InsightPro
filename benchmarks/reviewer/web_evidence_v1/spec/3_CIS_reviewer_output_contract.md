
本轮 evidence_mode 固定为 frozen_evidence。只用当前输入，不调用工具，不读取宿主文件。
reference_materials 中每项有 doc_id、read_depth、source、content；引用 evidence[].locator 时必须以某个实际 doc_id 或 idea_text 开头，再写字段/段落位置。
doc_id 以 web: 开头的是 LitGraph 之外的公开文献（arXiv/OpenAlex 检索结果，content 含标题、摘要和 first_public 首发日期），都早于该 idea 的生成日期。它们与库内论文同样是比较对象：评 N 时，要把它们已经实现或解释的部分同样扣除；库内找不到、库外已有的核心贡献，不能算作新增。它们只有摘要，涉及全文才能核实的判断须保留不确定性。
检索员的 selection_notes 仅为导航，不是评审结论。材料中的 abstract、source_card 均不等于全文；涉及全文才能核实的判断须保留不确定性。
只输出完整 JSON，idea_id 与输入完全相同。retrieval_summary.queries=[]，证据获取记录已冻结在 evidence_acquisition 中。
不要输出生成系统身份、历史成绩或其他 idea 的排名。
