# AI Agent 工程实践 · 背包与商店

## 06～20　按篇运行

进入含 lab.py 的目录。Python 3.10+ 标准库即可，终端使用 UTF-8。分卷包累积包含此前实验，运行上限见包内 VOLUME.txt，源码目录包含全部篇目。

| 命令 | 用途 |
| --- | --- |
| python lab.py 06 至 09 | 依次观察变更分流、决策链与冲突、复盘去重、职责重叠 |
| python lab.py 10 至 13 | 依次观察工作空间、双路证据、检查点和授权模拟 |
| python lab.py 14 至 17 | 依次观察交易计划、故障注入、写入冲突和同号重放 |
| python lab.py 18 至 20 | 依次观察基准分、候选退化和接入自查 |
| python -m unittest discover -s tests | 验证当前包中的实验，包含故意引入的错误会被发现的断言 |

每次只输入一个篇号，例如 `python lab.py 15`。演示完整运行返回 0，故障分支的实际结果请查输出。商店每轮都新建内存 SQLite，程序退出后没有持久化状态。所有评测 CSV 都是教学记录，不代表任何模型实测。动作标签只用于评测，不授予命令权限。

memory 保存决定，knowledge 提供查阅方法，tasks 和 evidence 分别示范业务待办与改进候选。独立技能保留整个 skills 下的相应子目录，按需读取 SKILL.md 和 references。教学工程不会自动安装或注册技能。

## 第一卷基础实验

这组教学材料使用自行编写的单格库存模型。解压后在本目录打开终端。C# 和 Python 两部分可以分别运行，无需模型密钥、游戏引擎或外部业务服务。

## 00、01、04　重放同一笔拾取

准备 .NET 8 SDK 或兼容的 SDK 和 .NET 8 运行时，执行 `dotnet run -- fixed`。将 fixed 换成表中其他参数重复实验。返回 1 表示检测到故意引入的偏差，2 表示命令参数不正确。建议先执行 `dotnet build`，确认编译成功，再用 `dotnet run --no-build -- bug` 观察失败。

| 参数 | 实验 | 预期退出码 |
| --- | --- | ---: |
| bug | 错把请求量传给提示 | 1 |
| fixed | 按实际入包量提示 | 0 |
| blind | 把请求量写死成 5，只跑三条地面量为 5 的输入 | 0 |
| mutant | 同一处错误，增加只有一个苹果的输入 | 1 |
| stale | 容量升至 30，预览沿用 20 | 1 |
| upgrade | 预览和实际入包都使用 30 | 0 |

Program.cs 在内存将数量序列化再读回，预览用独立表达式计算。没有读取真实存档或驱动界面。短文中的 C# 片段为逐步教学版本，此处把所有对照放进同一个程序。

## 02　选择规则正文

Python 3.10 及以上。在独立虚拟环境安装 `python -m pip install PyYAML tiktoken==0.14.0`。首次计数可能需要联网下载分词表。不使用 --tokens 时只需要 PyYAML。也可用 uv run --with pyyaml --with tiktoken==0.14.0 python 代替下列命令中的 python。

```sh
python tools/context.py toast test --tokens
python tools/context.py editor --tokens
python tools/context.py unknown
```

前两项对比同一规则集的文本长度。最后一项应报缺失规则。主题由人选定，脚本只处理前置依赖。完整性检查可运行 `python -m unittest discover -s tools`。

## 03　独立使用 trace-value

将整个 skills/trace-value 目录复制到支持 Agent Skills 的客户端技能目录，或在会话中点名读取该目录下的 SKILL.md。其他几个路由候选只是练习用的描述。若仅需复核算术，用 Python 标准库即可。

```sh
python skills/trace-value/scripts/analyze.py 18 20 5 3 5
python skills/trace-value/scripts/analyze.py 18 20 5 3 2
```

第一个命令返回 1，第二个返回 0。脚本只核对提供的数字。

## 05　技能选择练习

在干净会话中只提供 evals/catalog.md 和 evals/tasks.csv 的一行提示。逐条记录答案，避免把答案表放入被测会话。可用 sample.csv 的副本记录观察，按 expected.csv 的标签定义人工标注，无法确认的列写 unknown。route 按执行顺序用 > 连接，多项动作按本组约定使用 patch-and-add-test。没有适合的技能填 none，必须先澄清填 clarify。保留实际回答和执行依据以便复核。

```sh
python evals/score.py evals/sample.csv
```

sample.csv 是人为构造的评分练习，含两处动作偏差和一项未知路由。评分只比对人工标签，不能证明客户端实际加载了技能，也不能证明行为已经完成。若观察动作超出评测字典，可直接填真实的其他标签，按不匹配处理。
