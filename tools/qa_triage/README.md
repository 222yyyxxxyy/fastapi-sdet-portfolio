# qa-triage

`qa-triage` 是仓库内的 CI 增量摘要和门禁。它比较 JUnit，将新增失败、持续失败、恢复写入 Step Summary，有可比基线时可对新增失败返回 `1`。`qa_ci_artifacts.py` 在上传前脱敏归档。Allure 负责 HTML 报告、失败分类、附件与历史趋势。 [脱敏脚本](../../scripts/qa_ci_artifacts.py) · [运行约定](../../docs/conventions.md)

## 安装与测试

在仓库根目录执行以下命令。Conda 环境使用 Python 3.14，Python 包本身支持 3.11 及以上。环境依赖来自 conda-forge，`pip` 仅用于安装本地 CLI，构建使用环境内已有的 setuptools 和 wheel。

```powershell
conda env create --file tools/qa_triage/environment.yml
conda activate qa-triage
python -m pip install --no-deps --no-build-isolation -e tools/qa_triage
qa-triage --help
python -m pytest tools/qa_triage/tests
```

## 用法

在 Windows 上可用 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage` 分析最新本地归档，加 `-RunId <run_id>` 可指定一轮。入口自动选择可比基线，把 Markdown 和 JSON 写回该运行目录。基线要求见 [运行约定](../../docs/conventions.md)。

```powershell
# 合并报告，无基线
qa-triage --current artifacts/regression.xml

# 两份分项报告。目录中直接包含 API 和 UI XML
qa-triage --current artifacts/runs/20261225T060947836-local-regression --baseline artifacts/runs/20261225T060817910-local-regression --markdown tools/qa_triage/examples/real-regression.md --json tools/qa_triage/examples/real-regression.json

# 显式传入分项文件，只向标准输出写 JSON
qa-triage --current artifacts/api.xml artifacts/ui.xml --json -
```

各侧路径列表可包含多个文件和目录。目录只读取直属的 `.xml` 文件，扩展名大小写均可。输出中的路径如果位于当前工作目录下，则显示为相对路径，其余显示为绝对路径。文件输出为 UTF-8，会覆盖同名输出文件，父目录须已存在。默认向标准输出写 Markdown。指定 `--json -` 时默认只向标准输出写 JSON，可同时用 `--markdown <文件>` 保存 Markdown。

GitHub Actions 使用同源仓库、同分支上次成功运行的脱敏 JUnit。`--summary` 在 Markdown 中展示三类变化的计数和用例预览，完整用例清单保存在 `triage.json`。以下命令使用两份已脱敏的 JUnit 目录。 [工作流](../../.github/workflows/qa.yml)

```bash
code=0
qa-triage --current current --baseline baseline --summary --fail-on-new-failure \
  --json triage.json >> "$GITHUB_STEP_SUMMARY" || code=$?
(exit "$code")
```

缺少可比基线时传入 `--current` 和 `--summary`，展示本轮执行计数。CI 的成功基线中没有失败，因此持续失败和恢复可以通过手动传入历史故障 JUnit 演练。带 Allure 的流程已在本地复跑，云端待推送后验证。 [验收记录](../../docs/ACCEPTANCE.md#阶段-8a-allure-与增量门禁)

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 分析完成。默认即使测试失败也返回 0。 |
| `1` | 同时指定 `--fail-on-new-failure` 和 `--baseline`，且本次存在新增失败或错误。先写输出，再返回 1。 |
| `2` | 参数、输入或输出错误，例如路径不存在、XML 格式错误或文件无法写入。 |

合法且没有 `testcase` 的 XML 产生空报告警告，计 0 条。目录内没有 XML 或 XML 文件内容为空会报错。

## 比对规则与本地兼容输出

- 唯一标识取 JUnit `testcase` 的 `classname::name`，保留完整参数后缀。重复 ID 在各自一侧去重并告警，状态冲突依次保留错误、失败、跳过、通过。用例数按去重后的元素计算。
- 上次报告由调用者提供。建议取相同环境、套件和测试范围的上次完整运行。用例集合变化时提示范围差异。若目录名符合运行编号约定，也会提示环境或套件不同。范围不同时仍输出显式对比结果，适用于演练等需检查差异的场景。
- 新增失败包括本次失败或错误、上次未失败的用例，也包括首次出现即失败的用例。两次都失败或错误计为持续失败。上次失败或错误且本次通过才计为恢复。本次跳过单独列出。用例改名按新增和移除显示。同一用例可同时属于新增用例和新增失败。
- 无基线时 JSON 的 `baseline` 和 `changes` 为 `null`。有基线时，`changes` 的各分类以用例 ID 数组输出。计数 `failed` 和 `error` 分开，变化统计同时考虑两者。
- 默认 Markdown 和结构化 JSON 保留本地历史归档的诊断字段。CI Step Summary 使用精简 Markdown，分类和附件可在 Allure 中查看。
- 排查规则集中在 [analysis.py](src/qa_triage/analysis.py) 的 `FAILURE_RULES`。按异常类型、消息首行、错误正文、完整消息的顺序匹配。识别断言、超时、环境（如连接拒绝、数据库连接失败和浏览器启动失败）和未知。Playwright 断言消息中的等待时限会随断言保留。
- 从各报告的相邻目录读取 `server.log`、`playwright/**/trace.zip` 和 `playwright/**/*.png`。若 JUnit 用例属性指向同轮已有的截图或 trace，输出同时关联到该用例。其余文件按本轮列出。路径引用原始产物，复制输出后仍需保留对应的原始文件。

## 演练

[演练记录](examples/验证记录.md)列出阶段 1 真实故障、两轮正常回归、12 条历史报告和同范围模拟状态流转的命令、结果及 Markdown / JSON 文件。
