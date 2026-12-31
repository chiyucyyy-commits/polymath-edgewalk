# 一次只做一道刚刚好的题：项目反应理论与自适应测验

> 2026-12-24 · 项目：CareerMatch / RouteLab / ModelEvalLab · 档位：5 → 6

## 从 Holland 测评的一道题说起

CareerMatch 的 Holland 职业兴趣测评现在是一套固定题量的问卷。用户做完同一批题，系统按六个维度算分，再把分数送进岗位匹配。产品侧有一个很自然的想法：把题量砍掉两成，看看分数还稳不稳。

先做一个假设性的算术。假设每个维度有 10 道题，六个维度一共 60 道；现在想降到 40 道。如果只是从每个维度删掉几道题，剩下的题可能集中在某些兴趣水平上，某个用户做完 40 道，分数却比原来更不稳定。真正要问的是：这 40 道题是否问在了他当前水平附近；“40 道”本身不是答案。

## 题量少，为什么不一定不准

一个常见的直觉是：题量越少，测量越不准。这个直觉在“题目随机抽样”时成立；如果题目是按用户当前水平选的，结论就会变。

概化理论已经把测量误差拆成不同的方差来源：题目、评分者、场合、题目与人的交互。题量只是其中一个来源。IRT 再往前走一步，把每道题画成一条 **item characteristic curve**（题目特征曲线），直接算它在哪个能力水平上最有信息。Turner 等 (2010) 已经对 Holland 六主题自我效能感量表做过 IRT 分析，说明这套量表可以被放到题目级来检查[2]。

## 三条曲线，三个参数

三参数模型里，每道题有一条题目特征曲线。横轴是潜在特质水平 θ，纵轴是答对的概率。曲线由三个参数决定：

- a 是区分度，控制曲线在拐点附近的陡峭程度；
- b 是难度，控制拐点在横轴上的位置；
- c 是猜测参数，控制低能力端的下限。

写成一个式子，3PL 的答对概率是：

$$P(\theta) = c + \frac{1-c}{1+\exp(-a(\theta-b))}$$

假设一道 Holland“现实型”题目的参数是 a=1.2、b=0.5、c=0.2。θ=0.5 时，P=0.2+0.8/2=0.6；θ=-1 时，P≈0.2+0.8/(1+6.05)≈0.31；θ=2 时，P≈0.2+0.8/(1+0.165)≈0.89。曲线在 b 附近最陡，题目在这个区间最能区分人；到了低端，c 把曲线托住，答对概率不会掉到 0。

这个例子是假设的算术，不是 CareerMatch 的真实题目参数。它想说明的是：同一道题，对不同 θ 的用户提供的信息量不同。

3PL 的代价是校准难。Hulin 等 (1982) 的模拟研究显示，3PL 的题目参数在小样本下更不稳定；在他们的设置里，3PL 需要约 1,000 名考生、60 道题才能达到较高估计精度，而 2PL 在 500 人、30 题时对某些目的已足够[9]。CareerMatch 如果本地样本不到这个量级，先做 1PL/2PL 或离线模拟，不要直接上 3PL。

## CAT 怎么选题

**Fisher information**（Fisher 信息量）把这种“信息量”写成一个数。对 3PL，信息量大致等于答对概率对 θ 的导数平方，再除以 P(1-P)。直觉上，曲线越陡、越靠近当前估计，信息量越大。

**computerized adaptive testing**（CAT）把信息量变成选题规则：每做一题，就更新一次 θ 估计；下一题从题库里选当前信息量最大的那道；达到目标精度或题量上限就停。固定题量对所有用户问同一批题，很多题落在信息量低区；CAT 把题集中到当前估计附近，所以同样的目标精度可以用更少的题。

Weiss (1985) 的综述报告 CAT 可把测验时间减少约 50%，同时测量更精确[1]。这个数字来自一般 CAT 文献，不能直接当成 CareerMatch 的承诺；它取决于题库校准质量、目标人群与停止规则。停止规则也重要：只按题量停，CAT 的精度优势会被浪费；只按精度停，题量可能失控。

## 跨域：ZPD 与检索练习

CAT 的“在当前估计附近选题”和最近发展区（ZPD）的“跳一跳够得着”长得很像。维果茨基的 ZPD[7] 说，教学难度要落在学习者能独立完成与在帮助下能完成之间；CAT 说，题目要选在当前能力估计附近信息量最大的位置。两者都在避免太易和太难。Campione 等 (1984) 的摘要指出，对 ZPD 的评估能提供超出静态起点估计或标准能力测验的诊断信息；这跟 CAT 想做的事很像：用动态估计代替一次性分数[6]。

这个类比有断裂点。ZPD 的“难度”是学习者体验，CAT 的“信息量”是统计量；信息量最大的题，不一定是对学习者最有意义的题。ZPD 还包含社会互动与教师中介，CAT 是个体化的算法选题；CAT 负责测准，ZPD 负责教。把两者放在一起时，文章里的“三档”就是给读者看的 ZPD：独立能做的、跳一跳够得着的、暂时不用碰的。

另一个跨域连接来自检索练习（testing effect）。Roediger 与 Karpicke (2006) 发现，做记忆测验不只评估已知，还能增强之后的保持；在延迟测验上，先前测试组的保持明显好于重复学习组[8]。CAT 负责测准，检索练习负责把测过的内容留下来；两者都需要，但不能互相替代。文末的三个问题与 1/7/30 天复习，就是把这个连接落到读者身上。

## LLM 评测也在走同一条路

ModelEvalLab 的评测遇到同类问题：固定基准、平均分、题目质量参差。2023 年 Zhuang 等的 position paper 主张从静态评测转向自适应测验，用心理测量学估计题目参数与模型能力[3]。2025 年 Zhou 等用 IRT 检查 LLM 基准的题目质量，指出排行榜不一致与头部模型可分性差的问题，并尝试构造更小的基准[4]；Truong 等用题目难度预测与自适应选题，在 22 个自然语言基准、172 个模型上报告更可靠、更高效的评测[5]。

这里的关键是借用心理测量学的题目参数与信息量视角：哪些题在区分模型能力，哪些题在浪费评测预算。断裂点同样要写出来：LLM 的作答有随机性，题目可能泄漏，提示词会改变分布，IRT 的局部独立假设未必成立；这些工作多为 2025 年预印本，不能直接说 LLM 评测已经解决。

## 对 CareerMatch、RouteLab、ModelEvalLab 和智能体意味着什么

CareerMatch 可以先做离线模拟：用现有 Holland 作答比较固定题量与 CAT 的题量、六维分数相关和岗位排序一致性；在模拟通过前不改线上。这里要盯住三个指标：平均题量、六维分数与固定题量的 Spearman 相关、岗位排序的 NDCG@10 或名次相关。Holland 六维分别计分，单维 CAT 的题量预算不能直接跨维度共享；如果要做多维，先把它放进“暂时不用碰”的清单。

RouteLab 可以把“当前估计附近信息量最大”借到排线或难度推荐，但先用项目已有的 48 组路线数据验证，不要把 CAT 的题量收益直接当成学习收益。ModelEvalLab 可以把 IRT 当作检查基准题目质量的工具，先报告题目难度、区分度与局部独立检验，再决定是否用自适应评测；不要把平均分换成 IRT 分数而不报告两者。

智能体下次写认知拓展时，先跑 learning_ledger 去重，再记录 agent_gaps；如果知识库为空，明确写 bohrium.used=true（用了 wiki/paper/lkm）但 knowledge_bases=[]，不要把 wiki 搜索命中当成全文证据。本文的智能体注记：检索前不确定 3PL 的原始表述与 Holland 量表的 IRT 证据；检索后确认 Turner 等 (2010) 做过 Holland 六主题的 IRT 分析，但只读到摘要[2]；Birnbaum (1968) 的原始章节仍未核对。

## 三个反问

如果 CAT 用更少的题达到同样精度，为什么学校考试不都改成 CAT？

如果信息量最大的题不等于最有学习价值的题，CAT 还适合职业兴趣测评吗？

如果用户重测后分数变了，我们该把它解释成能力变化，还是题目选择变化？

## 三个问题，附我的回答

1. 三参数模型里的 a、b、c 分别控制什么？
   答：a 是区分度，控制曲线在 b 附近的陡峭程度；b 是难度，控制曲线拐点的位置；c 是猜测参数，控制低能力端的下限。三个参数一起决定题目在哪个能力水平上提供最多信息。用上面的假设例子，a=1.2、b=0.5、c=0.2，θ=0.5 时答对概率是 0.6；θ 越接近 b，曲线越陡，题目越能区分人。
2. 为什么 CAT 能比固定题量少做题？
   答：固定题量对所有用户问同一批题，很多题落在用户当前能力估计的信息量低区；CAT 每做一题就更新能力估计，再选当前信息量最大的题，所以同样的目标精度可以用更少的题。Weiss (1985) 的综述报告 CAT 可把测验时间减少约 50%，同时测量更精确；这个数字来自一般 CAT 文献，不能直接当成 CareerMatch 的承诺。
3. ZPD 和 CAT 都在调难度，它们哪里不一样？
   答：ZPD 调的是学习者当前能独立做什么、在帮助下能做什么之间的教学难度；CAT 调的是当前能力估计附近信息量最大的统计难度。前者关心理解与内化，后者关心测量精度。把两者放在一起时，信息量最大的题不一定是最有学习价值的题；文章里要保留这个断裂点。

下一篇的难度按这三题调整：3 题全对且自评至少 4，下一篇升一档，讲多维 IRT 的直觉；2 题对或自评 3，同档补一个 Holland 题目反例；不超过 1 题对或自评不超过 2，退回“题目特征曲线”重讲，先不碰 CAT。这个规则写在 `learning_session.json` 的 `adaptation.difficulty_rule` 里，下一次写文章时先读它。

## 参考来源

1. Weiss, D. J. (1985). Adaptive testing by computer. *Journal of Consulting and Clinical Psychology, 53*(6), 774–789. https://doi.org/10.1037/0022-006X.53.6.774
2. Turner, B. M., Betz, N. E., Edwards, M. C., & Borgen, F. H. (2010). Psychometric examination of an inventory of self-efficacy for the Holland vocational themes using item response theory. *Measurement and Evaluation in Counseling and Development, 43*(3), 188–198. https://doi.org/10.1177/0748175610384810
3. Zhuang, Y., Liu, Q., Pardos, Z. A., Kyllonen, P. C., Zu, J., Huang, Z., Wang, S., & Chen, E. (2023). Position: AI evaluation should learn from how we test humans. *arXiv:2306.10512*. https://arxiv.org/abs/2306.10512
4. Zhou, H., Huang, H., Zhao, Z., Han, L., Wang, H., Chen, K., Yang, M., Bao, W., Dong, J., Xu, B., Zhu, C., Cao, H., & Zhao, T. (2025). Lost in benchmarks? Rethinking large language model benchmarking with item response theory. *arXiv:2505.15055*. https://arxiv.org/abs/2505.15055
5. Truong, S., Tu, Y., Liang, P., Li, B., & Koyejo, S. (2025). Reliable and efficient amortized model-based evaluation. *arXiv:2503.13335*. https://arxiv.org/abs/2503.13335
6. Campione, J. C., Brown, A. L., Ferrara, R. A., & Bryant, N. R. (1984). The zone of proximal development: Implications for individual differences and learning. *New Directions for Child and Adolescent Development, 1984*(23), 77–91. https://doi.org/10.1002/cd.23219842308
7. Vygotsky, L. S. (1978). *Mind in Society: The Development of Higher Psychological Processes*. Harvard University Press. https://www.hup.harvard.edu/books/9780674576292
8. Roediger, H. L., III, & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory tests improves long-term retention. *Psychological Science, 17*(3), 249–255. https://doi.org/10.1111/j.1467-9280.2006.01693.x
9. Hulin, C. L., Lissak, R. I., & Drasgow, F. (1982). Recovery of two- and three-parameter logistic item characteristic curves: A Monte Carlo study. *Applied Psychological Measurement, 6*(3), 249–260. https://doi.org/10.1177/014662168200600301
