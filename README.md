# 基于大语言模型的深度学习框架跨语言语义缺陷检测工具

是一个面向深度学习框架的跨语言语义缺陷检测原型工具。本项目利用大语言模型（LLM）从历史 bug-fix patch 或 CWE 漏洞规则中抽取可迁移的缺陷语义，再在目标深度学习框架仓库中检索相关源码上下文，构造语义桥中间表示（Semantic Bridge IR, SBIR），并基于该表示判断目标代码中是否存在相似的跨语言、跨层级风险点。

当前实现主要以 PyTorch 为目标分析对象，重点关注 Python API、C++ dispatcher、ATen/c10 内核、CUDA kernel 等层次之间的语义传播问题。项目不是简单复现某个已修复漏洞，而是尝试回答：一个历史修复或通用 CWE 规则中包含的缺陷模式，是否可能在深度学习框架的其它代码路径中再次出现。

## 项目特点

- 基于 LLM 的漏洞知识抽取：支持从 bug-fix patch 和 CWE 描述中总结缺陷语义。
- 面向深度学习框架：默认优先检索 PyTorch 的 `aten/src/ATen`、`c10`、`torch` 等关键目录。
- 跨语言语义分析：覆盖 Python、C/C++、CUDA 代码，关注 API 到底层内核之间的数据、控制、设备、类型、别名等传播关系。
- 语义桥中间表示：将源码实体、传播类型、约束条件、代码证据统一组织为 SBIR，便于后续分析和人工复核。
- 可追踪输出：保存每个 LLM 阶段的 prompt、中间结果、检索上下文、SBIR 和最终漏洞判断。

## 工作流程

Phoenix 的主流程由 `phoenix/main.py` 编排：

```text
输入数据
  ├── patch: 历史 bug-fix patch
  └── cwe: CWE 漏洞规则描述
        ↓
LLM 生成漏洞语义摘要
        ↓
LLM 生成 Identifier Plan
        ↓
在目标仓库中检索相关函数 / 类上下文
        ↓
LLM 构造 Semantic Bridge IR
        ↓
LLM 基于 SBIR 生成漏洞分析结论
```

最终分析结论会被归一到以下几类：

```text
vulnerable       存在较明确的漏洞证据
suspicious       存在可疑风险，需要人工复核
not_vulnerable   当前上下文下未发现漏洞
inconclusive     证据不足，无法判断
```

## SBIR 简介

SBIR 是 Phoenix 使用的语义桥中间表示，用来描述一次潜在风险从源实体到目标实体的传播过程。它不是最终漏洞报告，而是将跨语言代码证据组织成结构化分析对象。

概念上，一个语义桥可表示为：

```text
B ::= <E_src, E_dst, T, Phi, Gamma>

E     ::= language.entity[.field]
T     ::= data | alias | grad | dtype | device | control
Phi   ::= dtype / shape / device / requires_grad / alias / ptr / size / index / bounds 等约束
Gamma ::= 文件、函数、语言边界、调用上下文、代码片段等证据
```

当前主流程会对检索到的代码上下文分别生成 SBIR。每个输入最多使用 `MAX_CONTEXTS_PER_SOURCE = 10` 个上下文。

## 目录结构

```text
.
├── phoenix/                    核心源码
│   ├── main.py                 CLI 入口和主流程编排
│   ├── LLM.py                  OpenAI 兼容 LLM 客户端封装
│   ├── llm_component.py        Prompt + LLM 组件基类
│   ├── summarizer.py           patch / CWE 摘要生成
│   ├── identifier_extractor.py Identifier Plan 生成与解析
│   ├── context_retriever.py    目标仓库源码检索和上下文抽取
│   ├── sbir_builder.py         SBIR 生成与规范化
│   ├── vulnerability_analyzer.py
│   ├── schema.py               数据结构定义
│   ├── targets/                目标仓库适配层
│   └── utils/                  文件、patch 清洗、准备流程等工具
├── prompts/                    各阶段 LLM prompt 模板
├── database/                   patch / CWE 输入数据
│   ├── PRs.csv
│   ├── PRs_curated_20.csv
│   ├── patch_database/
│   └── cwe_database/
├── llm_config/                 模型配置和本地 API key
├── output/                     LLM 阶段输出和 prompt 记录
├── results/                    最终分析结果
└── pyproject.toml              Python 项目和依赖配置
```

## 环境要求

建议环境：

- Python 3.12 或更高版本
- `uv`
- `rg`（ripgrep，可选但推荐，用于更快的源码检索）
- 一个本地 PyTorch 仓库作为待分析目标
- 可访问 OpenAI 兼容 Chat Completions 接口的 LLM API key

安装依赖：

```bash
uv sync
source .venv/bin/activate
```

如果需要安装 pre-commit hook：

```bash
pre-commit install
```

准备待分析的 PyTorch 仓库，例如：

```bash
git clone https://github.com/pytorch/pytorch.git /mnt/data/pytorch
```

也可以使用已有的本地 PyTorch 仓库，只需要在运行时通过 `--repo-path` 指向该路径。

## 配置 LLM

模型参数配置在：

```text
llm_config/model_config.yaml
```

示例：

```yaml
deepseek-chat:
  url: "https://api.deepseek.com/"
  temperature: 1.0
  max_tokens: 8192
```

API key 配置在本地文件：

```text
llm_config/llm_keys.yaml
```

示例：

```yaml
deepseek-chat: "your-api-key"
gpt-5.3-codex: "your-api-key"
```

`llm_keys.yaml` 包含密钥，不应提交到版本库。当前 `CloudLLM` 使用 OpenAI 兼容的 `chat.completions.create` 接口，已支持 DeepSeek、Kimi、名称中包含 `openai` 的模型配置，以及 `gpt-*` 形式的 OpenAI 模型名；Google 和 Anthropic 分支目前还未实现。

## 输入数据

### Patch 数据源

Patch 模式读取 CSV 中的 commit 信息，并从 `database/patch_database` 下读取或生成对应 patch：

```text
database/
├── PRs.csv
└── patch_database/
    ├── raw_patch/
    └── clean_patch/
```

CSV 至少需要包含 `commit_hash` 字段；如果包含 `identifier` 字段，当 LLM 未能生成有效检索词时会作为备用 identifier 使用。

运行时，Phoenix 会优先读取：

```text
database/patch_database/clean_patch/<commit前7位>.patch
```

如果 clean patch 不存在，则会从目标 PyTorch 仓库中通过 `git show <commit>` 获取 raw patch，再清洗后保存。

Patch 模式还会从 diff 中提取 touched files，并在后续检索中排除这些已修改文件。这样做是为了避免直接命中已修复位置，而是用历史修复经验去寻找其它代码区域中的相似风险。

### CWE 数据源

CWE 模式读取：

```text
database/cwe_database/*.md
```

文件名会作为 `source_id`，例如 `cwe-125.md` 对应 `cwe-125`。这类输入用于把通用 CWE 漏洞规则转化为面向深度学习框架的检索和分析任务。

## 运行方法

所有命令建议在项目根目录执行，并使用模块方式启动：

```bash
python -m phoenix.main --help
```

不要直接运行 `python phoenix/main.py`，否则相对导入可能失败。

### 分析一个 patch

```bash
python -m phoenix.main \
  --repo-path /mnt/data/pytorch \
  --model-name deepseek-chat \
  --data-source patch \
  --pr-csv database/PRs.csv \
  --break-numbers 1
```

### 分析 CWE 数据

```bash
python -m phoenix.main \
  --repo-path /mnt/data/pytorch \
  --model-name deepseek-chat \
  --data-source cwe \
  --break-numbers 3
```

### 分析 curated patch 数据集

```bash
python -m phoenix.main \
  --repo-path /mnt/data/pytorch \
  --model-name deepseek-chat \
  --data-source patch \
  --pr-csv database/PRs_curated_20.csv \
  --patch-subdir patch_database/curated_20 \
  --patch-output-subdir patches_curated_20 \
  --break-numbers 20
```

### 运行前清理输出并更新目标仓库

```bash
python -m phoenix.main \
  --repo-path /mnt/data/pytorch \
  --model-name deepseek-chat \
  --data-source patch \
  --with-prepare
```

`--with-prepare` 会调用准备流程，清理历史输出并更新目标仓库。该选项会影响已有运行结果，使用前请确认不再需要旧的 `output/` 和 `results/` 内容。

### 关闭 identifier 检索

```bash
python -m phoenix.main \
  --repo-path /mnt/data/pytorch \
  --model-name deepseek-chat \
  --data-source patch \
  --no-with-identifier
```

关闭后，流程不会生成 Identifier Plan，也不会检索目标仓库上下文。此模式通常只适合调试 prompt；由于缺少真实代码证据，最终分析可信度会下降。

## 常用参数

```text
--repo-path              待扫描目标仓库路径，默认 /mnt/data/pytorch
--model-name             使用的 LLM 模型名称，默认 deepseek-chat
--prompt-template-dir    prompt 模板目录，默认 prompts/
--database-path          输入数据目录，默认 database/
--data-source            输入类型：patch 或 cwe
--pr-csv                 patch 数据源使用的 CSV 文件
--patch-subdir           patch 文件所在子目录，默认 patch_database
--patch-output-subdir    patch 输出分类名，默认 patches
--break-numbers          本次处理多少条输入，默认 1
--with-prepare           运行前准备工作区并更新目标仓库
--with-identifier        是否生成 identifier 并检索源码上下文，默认开启
--no-with-identifier     关闭 identifier 检索
```

## 输出说明

`output/` 保存每个 LLM 阶段的 prompt 和中间输出，主要用于调试、复现和检查模型响应：

```text
output/<data_type>/<source_id>/
├── summary.md
├── summary2identifier.md
├── identifier_plan.json
├── identifier.md
├── semantic_bridge_ir/
└── vulnerability_analysis/
```

`results/` 保存最终分析链路结果，适合后续统计和人工审查：

```text
results/<data_type>/<source_id>/LLMIR/
├── summary.md
├── extracted_context.md
├── semantic_bridge_irs.json
├── vulnerability_analyses.md
├── run_status.json
└── bridge_001/
    ├── semantic_bridge_ir.json
    └── vulnerability_analysis.md
```

其中 `run_status.json` 会记录每个阶段的执行状态、检索到的上下文数量、使用的上下文数量、SBIR 数量和每个 bridge 的漏洞判断。

## Prompt 模板

Prompt 模板位于 `prompts/`：

```text
prompts/
├── patch2summary.md
├── cwe2summary.md
├── summary2identifier.md
├── patch2semantic_bridge.md
└── semantic_bridge2analysis.md
```

各文件分别对应：

- `patch2summary.md`：从 bug-fix patch 生成漏洞语义摘要。
- `cwe2summary.md`：从 CWE 描述生成漏洞语义摘要。
- `summary2identifier.md`：从摘要和原始输入生成源码检索计划。
- `patch2semantic_bridge.md`：结合输入、摘要和代码上下文生成 SBIR。
- `semantic_bridge2analysis.md`：基于 SBIR 生成漏洞分析结论。

## 开发和调试

查看 CLI 参数：

```bash
python -m phoenix.main --help
```

格式化和 lint 依赖由 `pyproject.toml` 中的 Ruff 配置管理。项目根目录中的 `test_semantic_bridge.py` 和 `test_vulnerability_analysis_pipeline.py` 是早期实验脚本，部分导入路径可能已不匹配当前主流程；推荐以 `phoenix.main` 作为当前运行入口。

如果需要调试某个阶段，优先查看对应输入的 `output/<data_type>/<source_id>/`，其中保存了实际发送给 LLM 的 prompt 和阶段输出。

## 注意事项

- Phoenix 是研究原型，不应把 LLM 输出直接视为最终安全结论。
- `vulnerable` 或 `suspicious` 结果必须结合 `extracted_context.md`、`semantic_bridge_ir.json` 和 `vulnerability_analysis.md` 人工复核。
- CWE 输入表示风险假设，不代表目标仓库中一定存在具体漏洞。
- Patch 输入会排除该 patch 已修改文件，目的是寻找未修改区域中的相似缺陷，而不是验证原始修复位置。
- `llm_config/llm_keys.yaml`、`output/`、`results/`、本地 `.venv/` 等内容通常不应提交到版本库。
