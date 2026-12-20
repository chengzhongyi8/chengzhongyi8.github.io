# Academic Homepage Agent 使用说明

本项目的 Academic Homepage Agent 运行在 GitHub Actions，不依赖本地电脑开机。它定期检查作者的 ORCID、OpenAlex 和 Crossref 记录，补充个人学术主页中的论文信息，并在通过自动质量检查后直接提交到 `main`，最终由 GitHub Pages 工作流部署。

## 定时任务

工作流文件：`.github/workflows/academic-homepage.yml`

```text
每周日 19:00（北京时间）
GitHub Actions 表达式：0 11 * * 0（UTC）
```

也可以从 GitHub Actions 页面手动运行。`workflow_dispatch` 预留了 `instruction` 输入框，用于后续接入 Codex provider 的自然语言维护指令。

## 系统架构

```text
ORCID ─┐
       ├─ 身份确认与论文发现 ─┐
OpenAlex ─┘                  ├─ DOI 合并与 Crossref 元数据补全
                             └─ content/publications.bib
                                      │
                         npm run build + health_check.py
                                      │
                             自动生成报告并提交 main
                                      │
                             自动合并到 main
                                      │
                         GitHub Pages 部署 workflow
```

### 数据源策略

- ORCID `0000-0001-8029-3517`：个人身份和作品发现的主要入口。
- OpenAlex：交叉核对作者身份、标题、期刊和卷页信息。
- Crossref：按 DOI 补充期刊、卷、期、页码/文章号和出版日期。
- OpenAlex：同步每篇论文的 `cited_by_count`，并重建主页左侧的引用地图。
- API 均为公开接口，默认不使用付费服务。

## 安全合并规则

1. DOI 是首选匹配键。
2. 没有 DOI 时，仅使用规范化标题做唯一匹配。
3. 现有 BibTeX 的作者字段、作者顺序、`#` 共同第一作者标记和 `*` 通讯作者标记不会被 API 覆盖。
4. 同名作者、标题冲突和缺少作者列表的记录不会自动收录。
5. 新论文的作者角色标记可以写入 `agent/author_overrides.json`。
6. `Under review`、`In revision` 等记录只有在可靠 DOI 和标题/作者匹配后才会提出正式发表更新。

## 主要文件

- `agent/config.json`：ORCID、站点 URL、API 请求配置。
- `agent/author_overrides.json`：新论文的作者角色覆盖规则。
- `agent/sync.py`：论文同步、去重、元数据补全和变更报告。
- `agent/health_check.py`：BibTeX、TOML、资源、页面、内部链接和外部链接检查。
- `agent/instruction.py`：后续 Codex/natural-language provider 的接口边界。
- `agent/update_site_metadata.py`：更新中英文页脚的最近更新时间。
- `agent/update_citation_map.py`：按 OpenAlex citing works 重建引用地图。
- `reports/academic-homepage/`：随内容变更提交的审计报告。
- `content/publications.bib`：网站实际使用的论文主数据文件。

每周运行还会更新 `citations`、`citation_source` 和 `citation_updated` 字段，并同步 `public/citation_map.html`。引用地图使用 OpenAlex 的引用论文作者机构坐标生成，不需要付费地理编码 API。

## 本地运行

在项目根目录执行：

```bash
# 只做离线解析和报告，不访问外部 API
python3 agent/sync.py --offline --report-path /tmp/academic-homepage-report.md

# 在线同步并写入论文文件
python3 agent/sync.py --apply --report-path /tmp/academic-homepage-report.md

# 构建站点
npm ci
npm run build

# 检查内容和生成页面
python3 agent/health_check.py --network --report-path /tmp/academic-homepage-health.md
```

正式工作流在写入 PR 前会执行 `npm run build` 和完整自检。只要自检失败，就不会自动合并，也不会触发正式网站部署。

## 自动提交和部署

每次出现安全内容变化时，工作流会：

1. 在临时工作区写入论文和报告；
2. 自动执行构建、内容一致性、资源和链接检查；
3. 检查通过后直接提交到 `main`；
4. 显式调用 `.github/workflows/deploy.yml`，重新构建 `out/` 并部署 GitHub Pages。

工作流会显式触发部署，是因为由 `GITHUB_TOKEN` 产生的提交不应依赖再次触发工作流的隐含行为。

如果本次没有安全变更，工作流不会产生空提交，但会将同步报告和检查报告保存为 Actions artifact。

## 后续 Codex 接入

`agent/instruction.py` 已提供自然语言指令入口。后续接入 Codex 时，只需增加一个 provider，将指令转换为限定范围的内容补丁，仍然必须经过现有构建和健康检查。建议 provider 只允许修改：

- `content/` 和 `content_zh/` 下的内容文件；
- `agent/author_overrides.json`；
- 报告文件。

网站组件、字体、布局和配色不应由自动维护任务修改。
