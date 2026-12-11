# 小牛电动车集成

面向 NIU 国内服的 Home Assistant 集成，domain 为 `niu_cn`，版本 `1.0.0`。

## 特点

- 仅连接国内服：`account.niu.com` / `app-api.niu.com`
- 直连访问，不读取环境网络设置，不使用代理
- 支持 34 个传感器、电池仓 A/B、TPMS 和最后行程相机
- 配置流、选项流、实体名称、错误提示和文档均为中文
- 采用 Home Assistant 最新实体命名与唯一 ID 规则

## 安装

1. 在 HACS 中添加仓库 `https://github.com/kylin7226/niu_cn`。
2. 搜索并安装“小牛电动车集成”。
3. 重启 Home Assistant，使新集成完成注册。
4. 进入“设置 → 设备与服务 → 添加集成”，搜索“小牛电动车集成”。

## 配置

填写国内服账号、密码和车辆序号。车辆序号从 `0` 开始，对应 App 中车辆列表顺序。

第二步选择监控传感器、轮询间隔和是否启用 TPMS。提交后集成会立即加载，无需额外重启。

## 选项

- 监控传感器：可随时增删，保存后自动重载
- 轮询间隔：默认 300 秒，范围 60–3600 秒
- 启用 TPMS：默认关闭；开启后才会请求 `/v5/tire_gauge/status`

连续失败时轮询间隔按 2 的幂退避，最多 8 倍；单接口失败保留上一轮数据，全部失败时实体不可用。token 超过 12 小时会自动重新登录。HTTP 429 会按 `Retry-After` 调整轮询间隔。

## 双电池

按电池仓 A/B 显示，不提供电池角色选项。电池仓 A 对应 `compartmentA`，电池仓 B 对应 `compartmentB`。单电池车辆没有 `compartmentB` 时，B 系列实体不可用。

## TPMS

TPMS 默认关闭，开启后新增 4 个传感器。胎压统一为 `kPa`，胎温统一为 `°C`，字段别名兼容大小写和常见变体。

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

## 传感器（34 个）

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
