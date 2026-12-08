# 剧灵

本仓面向 Windows 桌面使用。保持启动入口集中在 `frontend/desktop/`，不要恢复独立 Web 启动器、CI、测试套件或文档站。

## 结构

- `frontend/src/main.tsx` 挂载 React，`App.tsx` 装配应用级 Provider，`router/` 注册路由。`views/<业务域>/` 放页面及页面专属模块，`views/workspace/` 放工作区页面。`components/` 放跨页面共享组件，`api/` 按业务域封装请求，`api/client.ts` 统一鉴权、错误和 SSE。`stores/` 管理跨页面状态，`utils/` 放纯辅助逻辑。页面可依赖共享模块，共享模块不得反向依赖页面。前端使用 pnpm。
- `backend/app/main.py` 装配 FastAPI。`app/routers/` 处理 HTTP 协议，`app/schemas/` 定义接口数据，`app/services/<业务域>/` 组织业务规则、资源与事务，`app/config/` 管理配置，`app/models/` 定义 ORM，`app/db/` 管理连接、会话和仓储，`app/utils/` 放通用辅助代码。生成供应商、自定义端点和对象存储适配放在 `app/integrations/`。Alembic 版本保留在 `backend/alembic/`，共用迁移辅助放在 `app/db/migration_helpers.py`。模型目录和市场的独立 uv workspace 包分别放在 `app/services/catalog/core/` 和 `app/services/market/core/`，各自构建 wheel。
- `backend/app/agent_harness/` 管理 Agent 会话、Skills 发现、运行与取消，供应商适配放在 `providers/`，SDK 配置放在 `profile/.claude/`。`backend/app/mcp_server/` 负责远程和内嵌 MCP 协议及安装指南模板，`backend/app/tools/` 持有共享工具契约及执行逻辑。仓库根 `skills/<技能名>/` 存放技能、关联子 Agent、参考资料和资源。按内容模式编写的 `SKILL.<模式>.md` 同步时选定一个版本并写为 `SKILL.md`。wheel 将 Skills 打包到内置 profile 的 `.claude/skills/`，项目同步继续使用相同的目标路径。外部 `JULING_PROFILE_DIR` 沿用 Claude profile 布局。
- `frontend/desktop/` 放 Electron 窗口、子进程生命周期与 Windows 启动器构建。Vite 静态资源放在 `frontend/public/`，ComfyUI 工作流文件放在 `backend/app/integrations/custom_provider/comfyui/workflows/`。
- `projects/`、`third_party/`、`LICENSES/`：用户数据、第三方组件和许可证，保持路径稳定。

通用控件优先复用 Ant Design。`frontend/src/components/ui/ant-provider.tsx` 统一注入主题和语言。保留依赖原生语义或已有组合契约的控件，例如文件选择、工作区键盘分栏、危险确认的默认焦点及嵌套浮层。迁移这些控件前验证等价的键盘、焦点和无障碍行为。

## 验证

构建入口为 `frontend/desktop/build.ps1`。前端修改运行 `pnpm --dir frontend build`；后端修改检查 Python 语法、生产模块导入与 Alembic 迁移发现；桌面生命周期修改应实际确认窗口加载和关闭后服务退出。测试代码已按用户要求移除，不要重新生成测试文件。

## 保留边界

保留用户数据、`.env`、凭据、数据库迁移、运行时提示词及第三方声明。供应商端点的连接测试是产品功能，不属于已删除的自动化测试。依赖变更同时更新对应锁文件。使用中文简洁回复，不创建重复脚本或无用文档。
