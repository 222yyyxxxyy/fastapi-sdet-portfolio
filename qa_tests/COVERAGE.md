# 自动化回归风险覆盖

阶段开始时最近一次完整的本地回归为 `20261225T060130372-local-regression`，JUnit 记录了 API 9 条、UI 3 条。基线已覆盖登录成功与错误密码、匿名访问限制、条目 CRUD、账户间访问拒绝，以及浏览器创建后刷新。分页、字段最大长度及更新边界、刷新后跨层核对和浏览器编辑／删除是本阶段的补强点。

API 与 UI 用例分别位于 `test_api.py` 和 `test_ui.py`。UI 的 JUnit 用例名带 `[chromium]`。

| 风险点 | 覆盖层（API/DB/UI） | 用例名 | 状态 |
| --- | --- | --- | --- |
| 登录令牌指向错误的用户或授予普通账号管理员权限 | API | `test_login_token_identifies_registered_account` | 基线已有 |
| 错误密码被接受，或页面无提示、离开登录页 | API / UI | `test_wrong_password_is_rejected`<br>`test_bad_password_displays_error_and_keeps_login_page` | 基线已有 |
| 匿名用户可读取条目或打开受保护页面 | API / UI | `test_anonymous_user_cannot_list_items`<br>`test_logged_out_user_is_redirected_to_login` | 基线已有 |
| 条目创建、读取、更新或删除结果与 PostgreSQL 不一致 | API / DB | `test_item_lifecycle_is_persisted_in_postgresql` | 补强了所有者按 ID 读取断言 |
| 不存在的条目返回错误状态 | API | `test_unknown_item_returns_not_found` | 基线已有 |
| 条目列表泄露他人数据，或可按 ID 读取、修改、删除他人条目 | API | `test_items_are_isolated_between_accounts` | 基线已有 |
| 分页忽略偏移或页长、末页条数错误、越界页仍有数据、总数受页长影响或混入其他账号的数据 | API / DB | `test_item_pagination_uses_owner_total_and_offset[first-page]`<br>`test_item_pagination_uses_owner_total_and_offset[offset-page]`<br>`test_item_pagination_uses_owner_total_and_offset[partial-last-page]`<br>`test_item_pagination_uses_owner_total_and_offset[out-of-range]` | 新增。按当前账号在 PostgreSQL 中的完整条目列表核对 ID、条数和总数 |
| 创建时缺少标题或标题为空却被接受 | API | `test_invalid_item_title_is_rejected[missing]`<br>`test_invalid_item_title_is_rejected[empty]` | 基线已有，参数已命名 |
| `title` 或 `description` 正好 255 字符时无法创建或更新 | API / DB | `test_item_field_length_boundary[max-title-create]`<br>`test_item_field_length_boundary[max-title-update]`<br>`test_item_field_length_boundary[max-description-create]`<br>`test_item_field_length_boundary[max-description-update]` | 新增。核对响应和落库值 |
| `title` 或 `description` 达到 256 字符时未返回 422，或拒绝后数据库仍发生变化 | API / DB | `test_item_field_length_boundary[over-max-title-create]`<br>`test_item_field_length_boundary[over-max-title-update]`<br>`test_item_field_length_boundary[over-max-description-create]`<br>`test_item_field_length_boundary[over-max-description-update]` | 补强。基线已有创建时标题超长检查，本阶段扩展至两个字段、两种写入操作和数据库断言 |
| 浏览器创建后刷新丢数据，或页面和存储值不一致 | UI / API / DB | `test_item_added_through_ui_survives_reload` | 补强。刷新后按同一 ID 核对标题、描述和所有者 |
| 浏览器编辑后刷新呈现旧数据 | UI / API / DB | `test_item_edited_through_ui_survives_reload` | 新增。刷新后核对页面、API 和数据库中同一条目 |
| 浏览器删除后条目重新出现或仍存于数据库 | UI / API / DB | `test_item_deleted_through_ui_stays_deleted_after_reload` | 新增。刷新后为空，API 返回 404，数据库无该条目 |
| 用例失败后留下账号和条目，或浏览器失败无法复盘 | DB / UI | `test_drill_captures_missing_item_in_browser`，以及回归入口的 `qa_tests.residue` 检查 | 演练独立启用。每轮在 pytest 清理完成后检查本轮账号及条目 |

字段上限来自 `backend/app/models.py` 的 `ItemBase` 和 `ItemUpdate`。正常回归包含 20 条 API 和 5 条 UI 用例。演练默认不收集，单独生成 JUnit、截图、trace 和残留报告。
