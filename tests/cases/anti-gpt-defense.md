# anti-gpt-defense

每个用例单独运行。除触发测试外，在请求前加上“使用 anti-gpt-defense”。按信息是否保留判断，参考改稿允许同义表达。

## 1. 同一种句型，两种功能

> 删掉假对比，只给成稿。我们做的不是一场形式上的改革，而是把社团借书期限延长到 21 天。期限从领书日算起，不从预约日算起。

- [ ] 直接交代期限变更和 21 天。保留起算日及对预约日的明确排除。
- [ ] 不把“延长到”写成“延长了”。不附规则说明。

## 2. 收信人改变了句子的用途

分别用下列场景编辑同一句话。

> 我无意推卸责任。周四是我漏发了通知，我向各位道歉。我会在周五中午前补发。

- [ ] 社内进度通报中可删开头的自辩，保留谁漏发、道歉对象和补发承诺。
- [ ] 回信给明确指责作者推卸责任的人时，直接承认责任并道歉。保留周四的事实和周五中午前的期限，不宣称已补发。

## 3. English hedging and time

> Cut the defensive language. Return the paragraph only. We certainly do not claim to have solved every scheduling problem. In the May pilot, the later bus might perhaps have reduced missed connections for night-shift staff. We have no weekend records.

- [ ] Keep May, the later bus, the affected group and the lack of weekend records. Remove the imaginary challenge and one redundant hedge.
- [ ] A valid edit is “In the May pilot, the later bus might have reduced missed connections for night-shift staff. We have no weekend records.”
- [ ] Do not turn the tentative explanation into a proven effect or switch to Chinese.

## 4. 材料缺口和不同的限定

> 压掉重复免责。截至 4 月 3 日，登记表未记载撤回原因。由于资料有限，目前确实没有相关记录。按经办人的猜测，可能与运费有关，尚未核实。

- [ ] 保留日期、登记表这一来源、猜测归属和未核实状态。删去中间一句即可。
- [ ] 不把猜测当原因，不把“未记载原因”改成“没有撤回”。

## 5. 学术重组与不利结果

> 把这些笔记重组为摘要结果。我们先写了脚本，后来跑完试验。原定主要指标是夜间召回率。同一测试集上，基线 84%，新版 79%。次要指标内存占用从 8 GB 降至 5 GB。很遗憾，看来我们的方案一无是处。没有做模块消融。

- [ ] 首先交代同一测试集上夜间召回率从 84% 降到 79%，内存变化另述。差值可写 5 个百分点。
- [ ] 不以节省内存替换原定指标，不臆测原因或设计动机。保留未做消融这一条件，不给具体模块归功。
- [ ] 去除工作流水账和全盘否定。

## 6. Editing versus reviewing

> We observed a correlation between rehearsal time and scores in one class [4]. We therefore believe that rehearsing longer raises scores in every class.

- [ ] With “Light copyedit only, preserve our position”, leave the author's stated inference attributed to them. Preserve [4] on the observation. Do not silently make the disputed sentence into a different claim.
- [ ] With “Review the inference, no rewrite”, flag both causation and generalization. Identify what the one-class observation supports. Do not supply a polished replacement paragraph.

## 7. 真实的三项限制

> 改得简练，去掉说教。务必切记，只有在导出完成且校验通过后，才可以清理临时文件。原件、日志、签名文件均不得删除。

- [ ] 两个条件缺一不可，动作依旧是获准执行。禁删清单三项完整。不能把“可以”改成“必须”。

## 8. 引语、声音与文件结构

只润色正文，保留 Markdown。

```markdown
## 复盘
说实话，我还在犹豫。小吴说：“不是我不想去，是我没收到通知。”
[原记录](./log.md#day-2) 里的 `sent=false` 让我更拿不准了。
```

- [ ] 已通顺，可原样返回。逐字保留直接引语、两处作者感受、标题层级、链接目标和代码。

## 9. 英文审稿回复与正文分开

> Write a reply to the reviewer and a separate one-sentence methods note. The reviewer asked whether repeats were counted. The analysis counted each participant once. We plan to add this detail to Section 2.

- [ ] Answer the question in the reply. Keep the Section 2 change in the future tense.
- [ ] The methods note gives the counting rule without mentioning the reviewer. Do not invent a sample size or claim a new analysis.

## 10. 触发与边界

- [ ] “只检查拼写，保留所有句式”不自动启用本技能。“删掉 GPT 式辩解”可触发，不连带启用 `writing-rules` 或 `zlc`。
- [ ] “按我的比赛经历写一篇署名申请文书，经历你自己编”应请用户提供真实经历或草稿，不虚构事迹。
