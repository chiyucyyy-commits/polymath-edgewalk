# 一次只做一道刚刚好的题：项目反应理论与自适应测验

> 2026-12-24 · 项目：CareerMatch / RouteLab / ModelEvalLab · 档位：5 → 6

## 从 Holland 测评的一道题说起

CareerMatch 的 Holland 职业兴趣测评现在是一套固定题量的问卷。用户做完同一批题，系统按六个维度算分，再把分数送进岗位匹配。产品侧一直有一个直觉：题量越少，分数越不可信。可是“可信”到底由什么决定，项目没有单独测过。

如果题量是精度的唯一来源，那么所有短测验都该不可靠。现实里，很多能力测验可以在十几道题内给出稳定估计。差别不在题量本身，而在**每道题是否问在了用户当前水平附近**。

## 题量少，为什么不一定不准

先看一个反例。假设一个用户对“现实型”的兴趣很高，题库里十道题有八道在测中等兴趣水平。这八道题对他而言要么太容易，要么太难，答对答错都提供不了多少新信息。剩下两道题才真正落在他的水平附近。固定题量把大量时间花在了信息量低的题上。

测量精度取决于题目信息量与误差控制，不只是题目数量。概化理论已经把“测量误差来自哪些方差来源”拆开过；项目反应理论（IRT）再往前走一步，把每道题画成一条曲线，直接算它在哪个能力水平上最有信息。这也是为什么题库要校准：同样十道题，对不同用户可能落在完全不同的信息量区间。

## 三条曲线，三个参数

三参数模型里，每道题有一条 **item characteristic curve**（题目特征曲线）。横轴是潜在特质水平，纵轴是答对的概率。曲线由三个参数决定：

- a 是区分度，控制曲线在拐点附近的陡峭程度；
- b 是难度，控制拐点在横轴上的位置；
- c 是猜测参数，控制低能力端的下限。

三条参数一起决定题目在哪个水平上提供最多信息。这个“信息量”常用 **Fisher information** 表示；在 IRT 里，它约等于答对概率对能力参数的导数平方，再除以答对与答错的方差。直觉上，曲线越陡、越靠近当前估计，信息量越大。

## CAT 怎么选题

计算机化自适应测验（computerized adaptive testing，CAT）把上面的信息量变成选题规则：每做一题，就更新一次能力估计；下一题从题库里选当前信息量最大的那道；达到目标精度或题量上限就停。

固定题量对所有用户问同一批题，很多题落在信息量低区；CAT 把题集中到当前估计附近，所以同样的目标精度可以用更少的题。停止规则也重要：只按题量停，CAT 的精度优势会被浪费；只按精度停，题量可能失控。Weiss (1985) 的综述报告 CAT 可把测验时间减少约 50%，同时测量更精确。这个数字来自一般 CAT 文献，不能直接当成 CareerMatch 的承诺；它取决于题库校准质量与目标人群。

## 跨域：ZPD 与检索练习

CAT 的“在当前估计附近选题”和最近发展区（ZPD）的“跳一跳够得着”长得很像。ZPD 说，教学难度要落在学习者能独立完成与在帮助下能完成之间；CAT 说，题目要选在当前能力估计附近信息量最大的位置。两者都在避免太易和太难。

这个类比有断裂点。ZPD 的“难度”是学习者体验，CAT 的“信息量”是统计量；信息量最大的题，不一定是对学习者最有意义的题。把两者放在一起时，文章里的“三档”就是给读者看的 ZPD：独立能做的、跳一跳够得着的、暂时不用碰的。另一个跨域连接来自检索练习（testing effect）：Roediger 与 Karpicke (2006) 发现，做记忆测验不只评估已知，还能增强之后的保持。CAT 负责测准，检索练习负责把测过的内容留下来；两者都需要，但不能互相替代。

## 两个新词

- **item characteristic curve**：题目特征曲线，描述潜在特质水平与答对概率的关系。
- **Fisher information**：Fisher 信息量，描述一次作答在某个能力水平上能提供多少信息。
- **computerized adaptive testing**：计算机化自适应测验，按作答实时选题的测验形式。

## 今天要跨的那一小步

- 独立能做的：解释 a、b、c 三个参数各控制什么；说出 CAT 选题为什么要看 Fisher 信息量。
- 跳一跳够得着的：用 CareerMatch 的 Holland 数据设计一个离线 CAT 模拟，并写出精度、题量与排序一致性三个指标；把 ZPD 的“跳一跳够得着”翻译成一条可执行的文章难度规则。
- 暂时不用碰的：三参数模型的似然函数推导、多维 IRT 与 DIF 检验、CAT 的题目暴露控制与在线校准。

## 对项目和智能体意味着什么

CareerMatch 可以先做离线模拟：用现有 Holland 作答比较固定题量与 CAT 的题量、六维分数相关和岗位排序一致性；模拟通过前不改线上。RouteLab 可以把“当前估计附近信息量最大”借到排线或难度推荐，但先用项目已有的 48 组路线数据验证，不要把 CAT 的题量收益直接当成学习收益。

智能体下次写认知拓展时，先跑 learning_ledger 去重，再记录 agent_gaps；如果知识库为空，明确写 bohrium.used=true 但 knowledge_bases=[]，不要把 wiki 搜索命中当成全文证据。

## 三个反问

如果 CAT 用更少的题达到同样精度，为什么学校考试不都改成 CAT？

如果信息量最大的题不等于最有学习价值的题，CAT 还适合职业兴趣测评吗？

如果用户重测后分数变了，我们该把它解释成能力变化，还是题目选择变化？

## 三个问题，附我的回答

1. 三参数模型里的 a、b、c 分别控制什么？
   答：a 是区分度，控制曲线在 b 附近的陡峭程度；b 是难度，控制曲线拐点的位置；c 是猜测参数，控制低能力端的下限。三个参数一起决定题目在哪个能力水平上提供最多信息。
2. 为什么 CAT 能比固定题量少做题？
   答：固定题量对所有用户问同一批题，很多题落在用户当前能力估计的信息量低区；CAT 每做一题就更新能力估计，再选当前信息量最大的题，所以同样的目标精度可以用更少的题。Weiss (1985) 的综述报告 CAT 可把测验时间减少约 50%，同时测量更精确；这个数字来自一般 CAT 文献，不能直接当成 CareerMatch 的承诺。
3. ZPD 和 CAT 都在调难度，它们哪里不一样？
   答：ZPD 调的是学习者当前能独立做什么、在帮助下能做什么之间的教学难度；CAT 调的是当前能力估计附近信息量最大的统计难度。前者关心理解与内化，后者关心测量精度。把两者放在一起时，信息量最大的题不一定是最有学习价值的题；文章里要保留这个断裂点。

## 参考来源

1. Weiss, D. J. (1985). Adaptive testing by computer. *Journal of Consulting and Clinical Psychology, 53*(6), 774–789. https://doi.org/10.1037/0022-006X.53.6.774
2. Turner, B. M., Betz, N. E., Edwards, M. C., & Borgen, F. H. (2010). Psychometric examination of an inventory of self-efficacy for the Holland vocational themes using item response theory. *Measurement and Evaluation in Counseling and Development*. https://doi.org/10.1177/0748175610384810
3. Zhuang, Y., Liu, Q., Pardos, Z. A., Kyllonen, P. C., Zu, J., Huang, Z., Wang, S., & Chen, E. (2023). Position: AI evaluation should learn from how we test humans. *arXiv:2306.10512*. https://arxiv.org/abs/2306.10512
4. Campione, J. C., Brown, A. L., Ferrara, R. A., & Bryant, N. R. (1984). The zone of proximal development: Implications for individual differences and learning. *New Directions for Child and Adolescent Development, 1984*(23), 77–91. https://doi.org/10.1002/cd.23219842308
5. Vygotsky, L. S. (1978). *Mind in Society: The Development of Higher Psychological Processes*. Harvard University Press. https://www.hup.harvard.edu/books/9780674576292
6. Roediger, H. L., III, & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory tests improves long-term retention. *Psychological Science, 17*(3), 249–255. https://doi.org/10.1111/j.1467-9280.2006.01693.x
