# 小牛电动车集成

面向 NIU 国内服的 Home Assistant 集成，domain 为 `niu_cn`，版本 `1.0.0`。

## 特点

- 仅连接国内服：`account.niu.com` / `app-api.niu.com`
- 直连访问，不读取环境网络设置，不使用代理
- 支持 68 个传感器、电池仓 A/B、TPMS、电池健康、骑行统计和最后行程相机
- 车辆型号、产品类型、车辆图片 URL 随配置保存并用于设备信息
- 配置流、选项流、实体名称、错误提示和文档均为中文
- 采用 Home Assistant 最新实体命名与唯一 ID 规则

## API 参考

接口清单、字段说明与实测结果见 [docs/api-reference.md](docs/api-reference.md)。

## 开发与验证

AI 编码工具和其他贡献者修改项目前请阅读 [AGENTS.md](AGENTS.md)，其中包含不可变更约束、架构说明、新增传感器清单和提交前检查项。

最低支持 Home Assistant 版本为 `2024.11.0`。CI 使用 Python `3.12`，并依次运行 hassfest、HACS 校验和 `pytest -q`。本地可执行：

```bash
python3 -m pytest -q
python3 -m compileall -q custom_components tests
```

提交或推送、触发 CI 均应等待明确授权。

## 隐私与日志

账号、密码、token、refresh token、车架号、用户 ID、手机号、邮箱和签名参数不会写入日志、文档或测试数据。SN 仅用于设备标识，BMS ID 仅作为诊断属性展示，坐标经转换后作为实体状态/属性展示；真实值不写入日志或文档。登录密码按接口要求做 MD5 后传输，token 仅保存在内存中，过期后重新登录。

图片 URL 仅记录 host，不记录完整签名；相机失败时使用 60 秒冷却，避免高频重试。

## 故障排查

- `invalid_auth`：检查账号、密码和车辆序号。
- `rate_limited`：等待 `Retry-After` 或增大轮询间隔。
- `cannot_connect`：确认网络可直接访问国内服，且未设置代理环境。
- `1304` / `1306`：接口要求车主权限或 SN 未绑定，检查账号是否为车主。
- 实体长时间不可用：检查是否所有接口均失败，并查看 Home Assistant 日志中的脱敏错误摘要。

## 安装

1. 在 HACS 中添加仓库 `https://github.com/kylin7226/niu_cn`。
2. 搜索并安装“小牛电动车集成”。
3. 重启 Home Assistant，使新集成完成注册。
4. 进入“设置 → 设备与服务 → 添加集成”，搜索“小牛电动车集成”。

## 配置

填写国内服账号、密码和车辆序号。车辆序号从 `0` 开始，对应 App 中车辆列表顺序。

第二步选择监控传感器、轮询间隔和是否启用 TPMS。提交后集成会立即加载，无需额外重启。车辆型号、产品类型和图片 URL 从车辆列表读取并写入配置，型号同时作为设备 `model` 显示。

## 选项

- 监控传感器：可随时增删，保存后自动重载
- 轮询间隔：默认 300 秒，范围 60–3600 秒
- 启用 TPMS：默认关闭；开启且选择胎压/胎温传感器后才会请求 `/v5/tire_gauge/status`

骑行统计、电池健康和扩展车辆状态均为按需选择；未选择对应传感器时不会请求额外接口。连续失败时轮询间隔按 2 的幂退避，最多 8 倍；单接口失败保留上一轮数据，全部失败时实体不可用。token 超过 12 小时会自动重新登录。HTTP 429 会按 `Retry-After` 调整轮询间隔。

## 双电池

按电池仓 A/B 显示，不提供电池角色选项。电池仓 A 对应 `compartmentA`，电池仓 B 对应 `compartmentB`。单电池车辆没有 `compartmentB` 时，B 系列实体无数据。

## TPMS

TPMS 默认关闭；开启且选择胎压/胎温传感器后才会请求 `/v5/tire_gauge/status` 并创建对应实体。胎压统一为 `kPa`，胎温统一为 `°C`，字段别名兼容大小写和常见变体。当前真实样本为 `null`，`front/rear` 内部结构未验证，相关实体可能无数据。

## 骑行统计

提供日、周、月三个统计传感器，状态值为该周期里程（km）。属性包含统计日期/区间、平均速度、最高速度和骑行时间。接口 `sortby=1/2/3` 分别对应日/周/月，返回中的全 `null` 行会被过滤。

## 电池健康

选择健康传感器后会请求 `/v3/motor_data/battery_info/health`。状态值为最新健康结果，属性包含充电次数、健康颜色、记录时间和记录名称；故障数传感器属性包含故障列表。

## 车辆图片

`vehicle_image_url` 显示车辆列表中的 `index_scooter_img`。只接受 HTTPS 且 host 为 `img.niucache.com`、`app-api.niu.com`、`app-api.niucache.com` 的地址，并拒绝 `-fk` / overseas 路径。深色图片地址作为该实体的 `dark_image_url` 属性提供。

## 相机

相机实体显示最后行程缩略图。仅访问 HTTPS 且 host 为 `app-api.niu.com` 或 `app-api.niucache.com` 的国内地址，仅接受 `/track/thumb/` 路径。图片会做签名、内容类型和大小校验，并缓存成功结果；失败后有 60 秒冷却，不跟随跨域重定向。

## 实体标识

- Config entry unique_id：`{sn}`
- Device identifier：`(niu_cn, sn)`
- Entity unique_id：`{sn}_{sensor_key}`
- 相机 unique_id：`{sn}_last_track_camera`
- 实体名称由翻译键和 `has_entity_name=True` 生成，代码不构造 entity_id

## 单位约定

单位遵循 Home Assistant 常用传感器约定，并符合国内使用习惯：速度 `km/h`，里程 `km`，行程距离 `m`，时间 `h` / `s`，温度 `°C`，胎压 `kPa`，经纬度 `°`。充电次数不带单位，使用天数使用 `d`。经纬度从 GCJ-02 转换为 WGS-84，零坐标不转换。

## 传感器（68 个）

| key | 名称 | 单位 |
|---|---|---|
| battery_charge | 电池电量 | `%` |
| is_connected | 电池连接状态 | — |
| times_charged | 充电次数 | — |
| temp_descr | 温度描述 | — |
| temperature | 电池温度 | `°C` |
| battery_grade | 电池等级 | `%` |
| current_speed | 当前速度 | `km/h` |
| scooter_connected | 车辆连接状态 | — |
| is_charging | 充电状态 | — |
| is_locked | 锁定状态 | — |
| time_left | 剩余时间 | `h` |
| estimated_mileage | 预估里程 | `km` |
| centre_ctrl_batt | 中控电池电量 | `%` |
| hdp | GPS 精度因子 | — |
| long | 经度 | `°` |
| lat | 纬度 | `°` |
| distance | 本次骑行距离 | `m` |
| riding_time | 本次骑行时间 | `s` |
| total_mileage | 总里程 | `km` |
| bind_days_count | 使用天数 | `d` |
| last_track_start_time | 最后行程开始时间 | — |
| last_track_end_time | 最后行程结束时间 | — |
| last_track_distance | 最后行程距离 | `m` |
| last_track_average_speed | 最后行程平均速度 | `km/h` |
| last_track_riding_time | 最后行程骑行时间 | — |
| last_track_thumb | 最后行程缩略图 | — |
| battery_charge_a | 电池仓 A 电量 | `%` |
| battery_charge_b | 电池仓 B 电量 | `%` |
| battery_grade_a | 电池仓 A 等级 | `%` |
| battery_grade_b | 电池仓 B 等级 | `%` |
| tire_pressure_front | 前轮胎压 | `kPa` |
| tire_pressure_rear | 后轮胎压 | `kPa` |
| tire_temperature_front | 前胎温度 | `°C` |
| tire_temperature_rear | 后胎温度 | `°C` |
| sku_name | 车型名称 | — |
| product_type | 产品类型 | — |
| vehicle_image_url | 车辆图片地址 | — |
| cycling_daily | 今日骑行里程 | `km` |
| cycling_weekly | 本周骑行里程 | `km` |
| cycling_monthly | 本月骑行里程 | `km` |
| is_acc_on | ACC 通电状态 | — |
| is_fortification_on | 设防状态 | — |
| head_light_status | 大灯状态 | — |
| is_cushion_lock_on | 坐垫锁状态 | — |
| battery_cang_lock | 电池仓锁状态 | — |
| alarm_sound_status | 报警音状态 | — |
| low_power_mode_value | 低电量模式 | — |
| cycling_model | 骑行模式 | — |
| battery_range | 续航里程 | `km` |
| charging_time | 充电时间 | — |
| shaking_value | 震动值 | — |
| location_type | 定位类型 | — |
| gps_status | GPS 状态 | — |
| gsm_status | GSM 状态 | — |
| last_gps_time | 最后 GPS 时间 | — |
| last_info_time | 最后信息时间 | — |
| estimated_mileage_ratio | 预估里程比例 | `%` |
| new_estimated_mileage_ratio | 新预估里程比例 | `%` |
| battery_fault_count_a | 电池仓 A 故障数 | — |
| battery_fault_count_b | 电池仓 B 故障数 | — |
| battery_health_a | 电池仓 A 健康结果 | — |
| battery_health_b | 电池仓 B 健康结果 | — |
| last_track_type | 最后行程类型 | — |
| last_track_date | 最后行程日期 | — |
| last_track_power_consumption | 最后行程耗电量 | — |
| last_track_meet_count | 最后行程相遇次数 | — |
| last_track_track_category | 最后行程分类 | — |
| last_track_mileage | 最后阶段里程 | `km` |

## 许可证

本项目采用 Apache License 2.0，详见 [LICENSE](LICENSE)。
