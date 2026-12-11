# NIU 国内服 API 参考与参数遍历记录

探测日期：2026-12-11。文档版本：1.1。本文只覆盖国内服 `account.niu.com` / `app-api.niu.com`，不含国际服、`-fk` 域名和代理方案。账号、token、SN、车架号、用户 ID、坐标、图片签名等敏感值均未记录。

[返回 README](../README.md)

## 1. API 性质

NIU 没有面向开发者的公开官方 API 文档。现有接口来自官方 App 抓包与逆向，可能随 App 版本变化。本插件只使用只读遥测接口，不实现远程控制。

参考过的公开逆向项目：

- [volkerschulz/NIU-API](https://github.com/volkerschulz/NIU-API)
- [cascha42/niu-info](https://github.com/cascha42/niu-info)
- [bonnee/niu-app-api](https://github.com/bonnee/niu-app-api)

## 2. 通用认证规则

| 项目 | 值 |
|---|---|
| 登录 | `POST https://account.niu.com/v3/api/oauth2/token` |
| 数据域名 | `https://app-api.niu.com` |
| 登录参数 | `account`、`password=MD5(明文密码)`、`grant_type=password`、`scope=base`、`app_id` |
| 有效 `app_id` | `niu_ktdrr960` |
| token 使用 | 后续请求 Header `token: <access_token>` |
| token 过期 | 响应给出 `token_expires_in`；插件按 12 小时主动刷新 |
| 语言 / 时区 | `zh-CN` / `Asia/Shanghai` |
| 网络 | 直连，不读取代理环境变量 |

返回结构通常为：

```json
{ "status": 0, "desc": "成功", "trace": "成功", "data": {} }
```

`status=0` 成功，非 0 为业务错误。HTTP `401/403` 为鉴权失败，`429` 为限流，`404` 为接口不存在或已下线。

## 3. 参数遍历结果

本次按已知请求参数完整遍历，共 30 次请求，未触发 HTTP 429。结果如下。

### 3.1 登录参数

| 变体 | 结果 | 分析 |
|---|---|---|
| 手机号 + 内置 `app_id` | `status=0` | 可用 |
| 邮箱 + 内置 `app_id` | `status=0` | 可用；账号字段既接受手机号也接受邮箱 |
| 手机号 + 内置 `app_id` + `countryCode=86` | `status=0` | 可用；`countryCode` 非必需 |
| 手机号 + key 文件 `api key` 作为 `app_id` | `status=10007` | 无效的应用 ID |
| 邮箱 + key 文件 `api key` 作为 `app_id` | `status=10007` | 同上 |
| `grant_type=refresh_token` + `refresh_token` | `status=0` | 刷新令牌可用，返回新 token 与用户信息 |

**结论：**登录账号支持手机号/邮箱；`countryCode` 可省略；key 文件中的 `api key` 不是 `app_id`；插件当前使用手机号/邮箱 + 内置 `app_id` + `grant_type=password` 是正确的。插件目前未使用 refresh token 刷新，而是到期后重新登录。

### 3.2 车辆列表参数

| 接口 | 参数 | 结果 | 分析 |
|---|---|---|---|
| `GET /v5/scooter/list` | 仅 token Header | `status=0` | 无其它已知参数 |
| `POST /motoinfo/list` | `masterOnly=0` | `status=0` | 返回 1 辆车 |
| `POST /motoinfo/list` | `masterOnly=1` | `status=0` | 返回同 1 辆车；本账号无差异 |

### 3.3 车辆状态请求格式

| 接口 | 参数形式 | 结果 | 分析 |
|---|---|---|---|
| `GET /v3/motor_data/battery_info` | `sn` | `status=0` | 使用 Header token |
| `GET /v5/scooter/motor_data/index_info` | `sn` | `status=0` | 使用 Header token |
| `GET /v3/motor_data/index_info` | `sn` | `status=0` | 旧路径也可返回，但字段少于 v5 |
| `GET /v5/tire_gauge/status` | `sn` | `status=0` | 返回 `data.front`、`data.rear` |
| `GET /v3/motor_data/battery_info/health` | `sn` | `status=0` | 返回电池健康数据 |
| `POST /motoinfo/overallTally` | JSON `{"sn": ...}` | `status=0` | 正确调用方式 |
| `POST /motoinfo/overallTally` | 表单 `sn` + `token` | `status=1301` | 参数错误；该接口必须用 JSON |

**注意：**首次探测时部分实时接口返回 `1304/1306/1001`，本次完整遍历在相同账号下全部成功，说明这些错误具有临时性，可能与车辆状态同步、会话或服务端状态有关，不能据此判定接口永久不可用。

### 3.4 行程列表参数

| 变体 | 结果 | 分析 |
|---|---|---|
| v5 `index=0 pagesize=10` | `status=0` | 返回 4 条行程、`track_mileage` 2 条 |
| v5 `index=0 pagesize=50` | `status=0` | 返回 4 条行程、`track_mileage` 4 条 |
| v5 `index=1 pagesize=10` | `status=0` | 返回 4 条行程、`track_mileage` 2 条 |
| v5 `index=1 pagesize=50` | `status=0` | 返回 4 条行程、`track_mileage` 4 条 |
| v3 `index=0/1 pagesize=10/50` | 全部 `status=1304` | 此操作需车主权限；4 组参数均失败 |

**结论：**v5 路径 `/v5/track/list/v2` 是当前可用路径；`pagesize` 影响 `track_mileage` 数组长度（10→2，50→4），本账号 `index` 未改变行程条数；v3 路径 `/v3/motor_data/track` 与参数值无关，始终返回权限错误。

由 v5 行程列表取得 `trackId` 与 `date` 后，补测 `POST /motoinfo/track/detail`（`sn`、`trackId`、`date`）返回 `1304`，当前账号无权限读取轨迹详情。

### 3.5 骑行统计参数

`sortby` 只接受 `1`、`2`、`3`，三种值均返回 `status=0`。

| `sortby` | `date` 格式 | 含义 | 返回示例含义 |
|---|---|---|---|
| `1` | `YYYYMMDD` | 按日 | 当天骑行时间、里程、最高速度、平均速度 |
| `2` | `YYYYMMDD/YYYYMMDD` | 按周 | 一周区间统计 |
| `3` | `YYYYMMDD/YYYYMMDD` | 按月 | 一月区间统计 |

每组返回 4 条记录，最后一条各字段为 `null`，应视为空行/汇总占位，不能直接作为统计实体。

### 3.6 消息与固件

| 接口 | 参数 | 结果 |
|---|---|---|
| `POST /v3/msg/card_lists` | `sn` + `token` 表单 | `status=0`，`data.items=[]` |
| `GET /motorota/getfirmwareversion` | `sn` | HTTP 404 |

## 4. 实际返回字段

以下字段均来自本次成功响应；敏感值已脱敏。

### 4.1 登录

`data.token`：

`access_token`、`refresh_token`、`token_expires_in`、`refresh_token_expires_in`。

`data.user`：

`user_id`、`mobile`、`email`、`country_code`、`nick_name`、`real_name`、`last_name`、`identification_code`、`birthdate`、`gender`、`avatar`、`thumb_avatar`、`profession`、`income`、`car_owners`、`purpose`、`sign`、`background`、`height`、`weight`。

### 4.2 车辆列表 v5

`data.items[]`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `sn_id` | string | 车辆 SN |
| `scooter_name` | string | 用户自定义名称 |
| `isDefault` | bool | 默认车辆 |
| `sku_name` | string | 销售型号，例：`MT 动力版 活力橙` |
| `product_type` | string | 实测 `native` |
| `carframe_id` | string | 车架号 |
| `isMaster` | bool | 是否车主 |
| `is_first_access` | bool | 是否首次访问 |
| `expire_time` | int | `0` 表示未过期 |
| `index_scooter_img` / `index_scooter_img_dark` | string | 车辆图片 URL |

插件已接入 `sku_name`、`product_type`、`index_scooter_img`：`sku_name` 用作设备型号，图片地址受 HTTPS 与国内 host 白名单校验，深色图片作为属性提供。

### 4.3 车辆列表 legacy

`data[]` 实测字段：

`sn`、`specialEdition`、`vehicleColorImg`、`vehicleLogoImg`、`vehicleTypeId`、`indexHeaderBg`、`scootorImg`、`batteryInfoBg`、`myPageHeaderBg`、`listScooterImg`、`name`、`frameNo`、`engineNo`、`isSelected`、`isMaster`、`bindNum`、`renovated`、`bindDate`、`isShow`、`isLite`、`gpsTimestamp`、`infoTimestamp`、`productType`、`process`、`brand`、`isDoubleBattery`、`type`。

其中 `bindDate`、`gpsTimestamp`、`infoTimestamp` 实测为字符串，不是公开文档中的整数。

`features[]` 每项：`featureName`、`isSupport`、`switch_status`。实测包含 `gpsSwitch`、`alartArea`、`acc_show` 等功能开关。

### 4.4 总里程

`data`：`totalMileage`（km，实测为浮点数）、`bindDaysCount`（d，整数）。

插件映射为 `total_mileage`、`bind_days_count`。

### 4.5 车辆索引 `GET /v5/scooter/motor_data/index_info`

实际字段比公开逆向文档更多：

| 字段 | 类型 | 单位/说明 | 插件映射 |
|---|---|---|---|
| `isCharging` | int | 0/1 | `is_charging` |
| `lockStatus` | int | 锁车状态 | `is_locked` |
| `isAccOn` | int | ACC 状态 | `is_acc_on` |
| `isFortificationOn` | string | 设防状态 | `is_fortification_on` |
| `isConnected` | bool | 车辆连接 | `is_connected`、`scooter_connected` |
| `postion.lat` / `postion.lng` | string | 坐标，上游拼写为 `postion` | `lat`、`long`，GCJ-02 → WGS-84 |
| `hdop` | int | GPS 精度因子 | `hdp` |
| `time` | string | 时间戳 | 未接入 |
| `batteries.compartmentA` | object | `{bmsId,isConnected,batteryCharging,gradeBattery}` | 电池仓 A/B；`bmsId` 作为 `is_connected.bms_id` / `bms_id_b` 属性 |
| `leftTime` | string | h | `time_left` |
| `estimatedMileage` | int | km | `estimated_mileage` |
| `estimatedMileageRatio` / `newEstimatedMileageRatio` | int | 里程比例 | `estimated_mileage_ratio` / `new_estimated_mileage_ratio` |
| `gpsTimestamp` / `infoTimestamp` | string | 时间戳 | `last_gps_time` / `last_info_time` |
| `nowSpeed` | int | km/h | `current_speed` |
| `shakingValue` | int | 震动值 | `shaking_value` |
| `locationType` | int | 定位类型 | `location_type` |
| `batteryDetail` | bool | 是否有电池详情 | 未接入 |
| `battery_dynamic` | string | 电池动态 | 未接入 |
| `centreCtrlBattery` | int | % | `centre_ctrl_batt` |
| `ss_protocol_ver` | int | 协议版本 | 未接入 |
| `ss_online_sta` | string | 在线状态 | 未接入 |
| `gps` / `gsm` | int | GPS/GSM 状态 | `gps_status` / `gsm_status` |
| `lastTrack.ridingTime` | int | s | `riding_time` |
| `lastTrack.distance` | int | m | `distance` |
| `lastTrack.time` | int | 时间戳 | `is_connected.time` 属性 |
| `is_cushion_lock_on` | bool | 坐垫锁状态 | `is_cushion_lock_on` |
| `is_tire_gauge_connected` | bool | TPMS 连接状态 | 未接入 |
| `frontend_tire_gauge_value` / `backend_tire_gauge_value` | int | TPMS 原始值 | 未接入 |
| `front_wheel_pressure` / `back_wheel_pressure` | int | 轮压 | 未接入 |
| `front_wheel_status` / `back_wheel_status` | object | `power_low`、`pressure_low`、`pressure_high`、`temperature_low`、`temperature_high`、`leak`、`communication_failure`、`paired`、`connected` | 未接入 |
| `front_wheel_id` / `back_wheel_id` | string | 车轮传感器 ID | 未接入 |
| `battery_cang_lock` | bool | 电池仓锁 | `battery_cang_lock` |
| `cycling_model` | string | 骑行模式 | `cycling_model` |
| `alarm_sound_status` | bool | 报警音 | `alarm_sound_status` |
| `charging_time` | string | 充电时间 | `charging_time` |
| `battery_range` | string | 续航 | `battery_range` |
| `low_power_mode_value` | string | 低电模式 | `low_power_mode_value` |
| `head_light_status` | string | 大灯状态 | `head_light_status` |
| `ecu_bt_status` | int | ECU 蓝牙状态 | 未接入 |
| `dash_cam_status` | object | `sentry_switch`、`abnormal` | 未接入 |

`GET /v3/motor_data/index_info` 返回字段较少：没有 v5 的 TPMS、车灯、坐垫锁、电池仓锁等扩展字段；`isFortificationOn` 为 int，`lastTrack.time` 为 string。插件应使用 v5 路径。

### 4.6 电池信息 `GET /v3/motor_data/battery_info`

`data.batteries.compartmentA`：

`items[]`（`{x,y,z}` 点位数组）、`totalPoint`、`bmsId`、`isConnected`、`batteryCharging`、`chargedTimes`、`temperature`、`temperatureDesc`、`energyConsumedTody`、`gradeBattery`。

`data` 顶层：`isCharging`、`centreCtrlBattery`、`batteryDetail`、`estimatedMileage`。

实测值：`batteryCharging=52`、`chargedTimes="17"`、`temperature=10`、`temperatureDesc="normal"`、`gradeBattery="98.3"`、`totalPoint=478`。本车 `isDoubleBattery=false`，无 `compartmentB`。

### 4.7 电池健康 `GET /v3/motor_data/battery_info/health`

`data.isDoubleBattery`：`false`。

`data.batteries.compartmentA`：

| 字段 | 说明 |
|---|---|
| `bmsId` | BMS ID |
| `isConnected` | 连接状态 |
| `gradeBattery` | 电池等级 |
| `faults[]` | 故障列表，实测为空 |
| `healthRecords[]` | `{result,chargeCount,color,time,name}` |

注意：公开文档写的是顶层 `faults` / `healthRecords`，实际在 `batteries.compartmentA` 下。插件已接入该接口：`faults` 数量映射为 `battery_fault_count_a/b`，最新 `healthRecords[0].result` 映射为 `battery_health_a/b`，其余健康记录字段作为实体属性。

### 4.8 TPMS `GET /v5/tire_gauge/status`

本次实际返回：

```json
{ "data": { "front": null, "rear": null }, "status": 0 }
```

说明：

- 接口可用，但本车未连接 TPMS 传感器，前后轮数据均为 `null`。
- 实际响应结构与插件当前别名表不同。插件当前读取 `pressureFront`、`frontPressure`、`temperatureFront` 等扁平字段；实际接口使用 `data.front` / `data.rear`。
- `GET /v5/scooter/motor_data/index_info` 另返回 `is_tire_gauge_connected`、`front_wheel_pressure`、`back_wheel_pressure`、`front_wheel_status`、`back_wheel_status` 等 TPMS 相关字段。
- 如需接入实际 TPMS，应补做有 TPMS 硬件车辆的响应采样，再扩展解析逻辑；当前不能凭空假设 `front` / `rear` 内部结构。

### 4.9 行程列表 `POST /v5/track/list/v2`

`data.items[]`：

| 字段 | 类型 | 单位/说明 | 插件映射 |
|---|---|---|---|
| `id` | int | 记录 ID | 未接入 |
| `trackId` | string | 轨迹 ID | 相机内部使用 |
| `startTime` | int | 毫秒时间戳 | `last_track_start_time` |
| `endTime` | int | 毫秒时间戳 | `last_track_end_time` |
| `distance` | int | m | `last_track_distance` |
| `avespeed` | float | km/h | `last_track_average_speed` |
| `ridingtime` | int | s | `last_track_riding_time` |
| `type` | string | 实测 `complete` | `last_track_type` |
| `date` | int | `YYYYMMDD` | `last_track_date` |
| `startPoint.lng` / `startPoint.lat` | string | 起点坐标，脱敏 | 未接入 |
| `lastPoint.lng` / `lastPoint.lat` | string | 终点坐标，脱敏 | 未接入 |
| `track_thumb` | string | 缩略图 URL | `last_track_thumb` / 相机 |
| `power_consumption` | int | 耗电 | `last_track_power_consumption` |
| `meet_count` | int | 相遇次数 | `last_track_meet_count` |
| `sn` | string | 车辆 SN | 未接入 |
| `sku_name` | string | 车型名 | 该接口字段未使用；车型名称接入自车辆列表 |
| `trackCategory` | int | 轨迹分类 | `last_track_track_category` |

`data.track_mileage[]`：`date`（`YYYYMMDD`）、`mileage`（里程）。插件映射为 `last_track_mileage`，状态取首条 `mileage`，属性保留全部记录。

公开逆向文档还记录 `startPoint.speed`、`startPoint.battery`、`startPoint.mileage`、`startPoint.date`，本次响应未出现。

### 4.10 骑行统计 `GET /v3/motor_data/cycling_statistics`

`data.items[]`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `AvgSpeed` | string | 平均速度 |
| `date` | string | 日期或区间 |
| `everdayMileage` | string | 每日/每周期里程；实际拼写为 `everdayMileage`，公开文档写作 `everydayMileage` |
| `maxSpeed` | string | 最高速度 |
| `ridingTime` | string | 骑行时间 |

最后一条记录各字段为 `null`，插件会过滤。插件将该接口映射为 `cycling_daily` / `cycling_weekly` / `cycling_monthly`，状态为 `everdayMileage`，属性包含 `date`、`AvgSpeed`、`maxSpeed`、`ridingTime`。

### 4.11 消息卡片

`data.items` 实测为空数组。公开文档字段：`msgNo`、`msgId`、`sn`、`change_status`、`mainCate`、`subCate`、`motorName`、`motorType`、`weight`、`title`、`image`、`url`、`niuYouNo`、`feedbackId`、`repairsNo`、`time`。

## 5. 插件传感器与原始字段映射

### 5.1 遥测与行程

| 传感器 key | 来源接口 | 原始字段 | 单位 |
|---|---|---|---|
| battery_charge | 电池信息 / 车辆索引 | `batteries.compartmentA.batteryCharging` | % |
| is_connected | 车辆索引 v5 | `isConnected` | — |
| times_charged | 电池信息 | `compartmentA.chargedTimes` | — |
| temp_descr | 电池信息 | `compartmentA.temperatureDesc` | — |
| temperature | 电池信息 | `compartmentA.temperature` | °C |
| battery_grade | 电池信息 / 车辆索引 | `compartmentA.gradeBattery` | % |
| current_speed | 车辆索引 v5 | `nowSpeed` | km/h |
| scooter_connected | 车辆索引 v5 | `isConnected` | — |
| is_charging | 车辆索引 v5 | `isCharging` | — |
| is_locked | 车辆索引 v5 | `lockStatus` | — |
| time_left | 车辆索引 v5 | `leftTime` | h |
| estimated_mileage | 车辆索引 v5 | `estimatedMileage` | km |
| centre_ctrl_batt | 车辆索引 v5 | `centreCtrlBattery` | % |
| hdp | 车辆索引 v5 | `hdop` | — |
| long / lat | 车辆索引 v5 | `postion.lng` / `postion.lat` | ° |
| distance / riding_time | 车辆索引 v5 | `lastTrack.distance` / `lastTrack.ridingTime` | m / s |
| total_mileage / bind_days_count | 总里程 | `totalMileage` / `bindDaysCount` | km / d |
| last_track_start_time / end_time | 行程列表 v5 | `startTime` / `endTime` | — |
| last_track_distance | 行程列表 v5 | `distance` | m |
| last_track_average_speed | 行程列表 v5 | `avespeed` | km/h |
| last_track_riding_time | 行程列表 v5 | `ridingtime` | HH:MM:SS |
| last_track_thumb | 行程列表 v5 | `track_thumb` | — |
| battery_charge_a / b | 电池信息 | `compartmentA/B.batteryCharging` | % |
| battery_grade_a / b | 电池信息 | `compartmentA/B.gradeBattery` | % |
| tire_pressure_front / rear | TPMS | 当前别名表 | kPa |
| tire_temperature_front / rear | TPMS | 当前别名表 | °C |
| last_track_type / date | 行程列表 v5 | `type` / `date` | — |
| last_track_power_consumption | 行程列表 v5 | `power_consumption` | — |
| last_track_meet_count | 行程列表 v5 | `meet_count` | — |
| last_track_track_category | 行程列表 v5 | `trackCategory` | — |
| last_track_mileage | 行程列表 v5 | `track_mileage[0].mileage` | km |

相机实体 `last_track_camera` 使用 `track_thumb`。

### 5.2 车辆元数据与扩展状态

| 传感器 key | 来源接口 | 原始字段 | 单位 |
|---|---|---|---|
| sku_name | 车辆列表 v5 | `sku_name` | — |
| product_type | 车辆列表 v5 | `product_type` | — |
| vehicle_image_url | 车辆列表 v5 | `index_scooter_img` | — |
| is_acc_on | 车辆索引 v5 | `isAccOn` | — |
| is_fortification_on | 车辆索引 v5 | `isFortificationOn` | — |
| head_light_status | 车辆索引 v5 | `head_light_status` | — |
| is_cushion_lock_on | 车辆索引 v5 | `is_cushion_lock_on` | — |
| battery_cang_lock | 车辆索引 v5 | `battery_cang_lock` | — |
| alarm_sound_status | 车辆索引 v5 | `alarm_sound_status` | — |
| low_power_mode_value | 车辆索引 v5 | `low_power_mode_value` | — |
| cycling_model | 车辆索引 v5 | `cycling_model` | — |
| battery_range | 车辆索引 v5 | `battery_range` | km |
| charging_time | 车辆索引 v5 | `charging_time` | — |
| shaking_value | 车辆索引 v5 | `shakingValue` | — |
| location_type | 车辆索引 v5 | `locationType` | — |
| gps_status / gsm_status | 车辆索引 v5 | `gps` / `gsm` | — |
| last_gps_time / last_info_time | 车辆索引 v5 | `gpsTimestamp` / `infoTimestamp` | — |
| estimated_mileage_ratio | 车辆索引 v5 | `estimatedMileageRatio` | % |
| new_estimated_mileage_ratio | 车辆索引 v5 | `newEstimatedMileageRatio` | % |

### 5.3 骑行统计与电池健康

| 传感器 key | 来源接口 | 原始字段 | 单位 |
|---|---|---|---|
| cycling_daily | 骑行统计 `sortby=1` | `everdayMileage` | km |
| cycling_weekly | 骑行统计 `sortby=2` | `everdayMileage` | km |
| cycling_monthly | 骑行统计 `sortby=3` | `everdayMileage` | km |
| battery_fault_count_a / b | 电池健康 | `batteries.compartmentA/B.faults` 长度 | — |
| battery_health_a / b | 电池健康 | `batteries.compartmentA/B.healthRecords[0].result` | — |

## 6. 分析结论

1. **参数遍历已完成。** 所有已知请求参数及合理取值组合均已覆盖；未知路径/未公开参数不在范围内。
2. **调用格式很关键。** `overallTally` 必须用 JSON；表单 `sn+token` 返回 `1301`。v3 行程接口无论参数如何都返回 `1304`。
3. **v5 是当前主路径。** `/v5/scooter/motor_data/index_info` 字段远多于 v3，且包含 TPMS、车灯、坐垫锁、电池仓锁等扩展状态。
4. **TPMS 解析需要修正。** 实际 `/v5/tire_gauge/status` 返回 `front`/`rear`，与插件当前扁平别名表不一致；本车值为 `null`，无法推断非空结构。
5. **骑行统计字段拼写不同。** 实际字段是 `everdayMileage`，插件已按该拼写解析为日/周/月三个传感器。
6. **错误码具有临时性。** 首次探测的 `1304/1306/1001` 在完整遍历中变为成功，说明服务端状态/会话可能影响结果；插件的失败保留策略是合理的。
7. **新增字段已接入。** 车辆元数据、扩展车辆状态、骑行统计、电池健康和行程扩展字段均已加入按需传感器；敏感字段与未知结构字段仍未接入。
8. **没有远程控制端点。** 已检查接口与公开逆向资料均为只读遥测，没有经过验证的锁车、解锁、鸣笛、闪灯、报警、寻车或固件升级控制接口。

## 7. 错误码速查

| 错误码 | 含义 |
|---|---|
| `0` | 成功 |
| `1001` | 未知错误；首次探测曾返回 `version` 相关 `TypeError` |
| `1301` | 参数错误；例如 `sortby` 非 1/2/3、整体里程用了表单格式 |
| `1304` | 此操作需车主权限 |
| `1306` | 未绑定该 SN |
| `10007` | 无效的应用 ID |
| HTTP 401/403 | 鉴权失败，插件清除 token 并重新登录 |
| HTTP 429 | 限流，按 `Retry-After` 调整轮询 |
| HTTP 404 | 接口不存在或已下线 |

## 8. 维护与安全规范

### 8.1 文档更新策略

- 新增或修改接口前，先低频探测并把脱敏结果写入本文第 2–4 节。
- 参数未遍历完整时，必须说明已覆盖哪些取值、哪些未覆盖；不要写成“全部参数已验证”。
- 字段含义、单位或枚举值未经验证时，标为“未验证”，不得猜测。
- 新增传感器时同步更新第 5 节映射、第 6 节结论、README 传感器表和相关测试。
- 修改请求格式、错误码或白名单时同步更新第 2 节和第 7 节。

### 8.2 凭据与探测安全

- 账号信息只从本地 `key` 文件读取，不进入仓库、文档、日志、测试数据或提交信息。
- 探测结果中的 token、refresh token、SN、车架号、用户 ID、手机号、邮箱、坐标和图片签名必须脱敏。
- 探测需保持低频，遇到 HTTP 429 立即停止并记录 `Retry-After`，不要重试绕过限流。
- 探测脚本属于临时工具，不提交到仓库；只保留结论与脱敏字段说明。

### 8.3 与代码的同步关系

- `const.py` 是 API URI、传感器 key、默认值和白名单的唯一代码来源。
- `api.py` 是唯一请求入口，统一处理 token、UA、超时、响应大小、HTTP 状态与业务状态；登录接口按 token 结构校验，不依赖业务 `status` 字段。
- API 请求禁用重定向，响应按流式读取并限制大小；异常消息不回显服务端原始内容或完整 URL。
- `coordinator.py` 决定按需请求分组和失败保留策略；新增数据源不得破坏单接口失败隔离。
- `sensor.py` 中的单位、状态类和属性必须与本文字段说明一致。
- 翻译、图标、README、测试和本文必须一起变更；AI 修改流程见 [AGENTS.md](../AGENTS.md)。

### 8.4 仍需验证的字段

- TPMS `/v5/tire_gauge/status` 的真实非空 `front` / `rear` 结构未采样，当前别名表不能据此推断。
- `dash_cam_status`、`ecu_bt_status`、`battery_dynamic`、`ss_protocol_ver` 等字段含义未验证，暂不接入。
- 车架号、车轮传感器 ID 属于敏感字段，不接入实体；BMS ID 仅作为 `is_connected.bms_id` / `bms_id_b` 诊断属性展示，坐标经转换后由 `lat` / `long` 传感器及 `is_connected.latitude` / `longitude` 属性提供，真实值均不写入日志、文档或测试数据。
- 消息卡片实测为空，固件版本接口返回 404，均不作为实体来源。
