# AGENTS.md

本文件用于指导 AI 编码工具和其他贡献者修改 `niu_cn` 项目。修改代码前先阅读本文件、`README.md`、`docs/api-reference.md` 和 `tests/`，并先给出修订清单，得到确认后再动手。

## 1. 项目身份

- 目录：`custom_components/niu_cn/`
- Domain：`niu_cn`
- 中文名：`小牛电动车集成`
- 当前版本：`1.0.0`
- 定位：面向 NIU 国内服的 Home Assistant 云轮询集成
- 支持平台：仅 `sensor` 与 `camera`
- 当前规模：68 个传感器 + 1 个最后行程相机

这是独立项目。不要读取、迁移、兼容或引用其他 NIU 集成的配置与实体历史；不要实现 config entry 或 entity registry 迁移；不要保留旧 entity_id、区域、启用状态或用户名称。

## 2. 不可变更约束

以下约束由代码、测试和文档共同保证，任何修改都不得突破：

1. 只连接国内服：
   - 登录：`https://account.niu.com`
   - API：`https://app-api.niu.com`
   - 缩略图：`app-api.niu.com`、`app-api.niucache.com`
   - 车辆图片：`img.niucache.com`、`app-api.niu.com`、`app-api.niucache.com`
2. 不加入代理，不读取代理环境变量，不使用 PySocks，不引入 `proxy`、`region`、`intl`、`international`、`overseas`、`-fk` 路径或逻辑。
3. 不实现远程控制；当前 API 只做只读遥测，不猜测 lock/unlock/horn/flash/alarm/find/control 等端点。
4. 不新增未经抓包或用户确认的 API 路径；新增接口必须先低频探测并记录脱敏结果。
5. 不把账号、密码、token、refresh token、车架号、用户 ID、手机号、邮箱或签名参数写入日志、文档或测试数据；SN 用于设备标识，BMS ID 和坐标仅作为设计内的实体状态/属性展示，真实值不写入日志或文档。
6. 日志只记录错误类型和脱敏摘要；不得把完整请求、响应或 URL 签名写入日志。
7. API 与相机均不跟随重定向；图片 URL 必须 HTTPS、国内 host 白名单，并拒绝 `-fk` / overseas 路径；相机需校验内容类型、魔数和大小。
8. 配置流、选项流、错误提示、实体名称、README 和 API 文档保持中文；`en.json` 仅作翻译一致性配套。
9. 实体名称由 translation key 与 `has_entity_name=True` 生成；代码不要直接构造中文 entity_id 或写死中文实体名。
10. 默认电池按电池仓 A/B 显示；不要引入内置/驱动电池角色选项。
11. TPMS 默认关闭；只有启用且选择胎压/胎温传感器后才请求 `/v5/tire_gauge/status`。
12. 当前 TPMS 别名表与真实 `data.front`/`data.rear` 结构不同，且样本为 `null`；没有新硬件样本前不要假设其内部结构。
13. 不添加 config entry 迁移、entity registry 迁移或 `MIGRATION.md`。
14. 不把项目发布为其他集成的更新版本，不修改 domain、中文名、仓库地址或 HACS 名称，除非用户明确要求。

## 3. 代码结构

| 路径 | 职责 |
|---|---|
| `custom_components/niu_cn/const.py` | 域名、配置键、API URI、默认值、白名单、传感器键名和中文标签 |
| `custom_components/niu_cn/api.py` | 登录、请求封装、错误处理、URL 校验、数据提取助手 |
| `custom_components/niu_cn/coordinator.py` | 会话寿命、按需请求分组、缓存、退避、限流和数据读取 |
| `custom_components/niu_cn/config_flow.py` | 配置流、重配置流、选项流和输入校验 |
| `custom_components/niu_cn/sensor.py` | 68 个传感器定义、单位、状态与属性计算 |
| `custom_components/niu_cn/camera.py` | 最后行程缩略图的安全获取、校验和缓存 |
| `custom_components/niu_cn/entity.py` | 设备信息、`has_entity_name=True` 和唯一标识 |
| `custom_components/niu_cn/__init__.py` | 集成入口、首刷、平台转发、卸载清理 |
| `custom_components/niu_cn/strings.json` | 中文界面与实体名主翻译源 |
| `custom_components/niu_cn/translations/zh-Hans.json` | 中文翻译镜像 |
| `custom_components/niu_cn/translations/en.json` | 英文翻译镜像，键集必须与主翻译一致 |
| `custom_components/niu_cn/icons.json` | 实体图标 |
| `tests/` | 身份、翻译、单位、唯一 ID、配置流、协调器、相机安全与扩展字段回归测试 |
| `docs/api-reference.md` | API 参数遍历、字段说明、传感器映射和安全结论 |
| `README.md` | 用户安装、配置、选项、传感器表和隐私/验证说明 |

## 4. 修改流程

1. 先只读检查相关代码、测试与文档，列出受影响文件和目标清单。
2. 说明实现方案和验证方式，等待用户确认后再改代码。
3. 修改时只做当前任务需要的范围，不顺手重构无关逻辑。
4. 任何新增数据点都必须完成端到端链路：API → coordinator → sensor/attribute → 翻译 → 图标 → README → API 文档 → 测试。
5. 修改完成后运行本地验证；若 CI 需要触发，先得到用户明确授权。
6. 提交和推送只在用户明确要求时执行；提交前检查 `git status`，不要把 `key`、缓存或临时探测文件加入提交。

## 5. 新增传感器清单

新增传感器时逐项检查：

- `const.py`：在 `SENSOR_NAMES_ZH` 增加 key 与中文名；如需要新数据来源，增加 URI、传感器类型和 key 集合。
- `api.py`：增加只读 API 方法，沿用 `_request()` 的错误、token、UA 和 size 校验。
- `coordinator.py`：把 key 加入正确请求分组，增加缓存与 getter；单接口失败保留上一轮数据。
- `sensor.py`：增加 `NiuSensorDescription`，设置正确单位、状态类、图标、`value_fn` / `attributes_fn`。
- `strings.json`、`translations/zh-Hans.json`、`translations/en.json`、`icons.json`：键集必须一致。
- `README.md`：更新传感器数量和表格；必要时补使用说明。
- `docs/api-reference.md`：更新第 5 节映射和第 6 节结论。
- `tests/test_ids.py`：更新数量与单位表。
- `tests/test_translations.py`：更新实体名数量。
- `tests/test_extended_fields.py` 或新增测试：覆盖取值、属性、空值和过滤逻辑。

## 6. API 变更规则

- 只使用 `NiuAPI._request()` 发请求，不要绕过 token、UA、超时、响应大小和业务状态检查。
- `401/403` 触发鉴权失效；`429` 触发限流退避；业务 `status != 0` 转为 `NiuConnectionError` 或 `NiuAuthError`。
- 所有新 URL 必须来自国内服白名单；新增 host 前必须确认属于 NIU 国内服并更新测试与文档。
- 探测真实接口时低频访问，避免触发 429；探测结果先脱敏再落盘。
- 字段含义不明时先写入文档“未验证”，不要臆测Enum值或单位。
- 时间戳、数值字符串和空行必须在读取层统一处理，不要在实体里分散硬编码转换。

## 7. 本地验证

在项目根目录执行：

```bash
python3 -m pytest -q
python3 -m compileall -q custom_components tests
```

CI（`.github/workflows/hassfest.yaml`）依次执行：

1. Home Assistant hassfest
2. HACS integration 校验
3. `pytest -q`（Python 3.12）

提交前至少确认：

- `python3 -m pytest -q` 通过
- 翻译、图标、传感器数量一致
- README、API 文档与代码行为一致
- 无凭据、token、坐标、签名参数或临时探测文件进入变更
- `git status --short` 中只包含预期文件

## 8. 禁止事项

- 不要加入代理、国际服、`-fk`、overseas 路径或远程控制能力。
- 不要读取旧集成配置或实现迁移。
- 不要改中文名、domain、仓库地址，除非用户明确要求。
- 不要绕过 `strings.json` 直接构造实体中文名称。
- 不要猜测 TPMS `front`/`rear` 的非空结构。
- 不要把敏感值写入日志、文档、测试数据或提交信息。
- 不要自动提交、推送、创建 PR 或触发 CI，除非用户明确要求。
