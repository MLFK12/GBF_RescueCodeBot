# gbf_raid_rescue

**简体中文** · [English](./README.en.md)

## 功能

- 监听群消息中的 8 位救援码，渲染游戏内样式救援卡片并发送 PNG
- 群内 `@机器人 #救援统计` 查看本群累计榜单
- 副本资料（标题、缩略图、回退表）从配置的远程资料服务器一次性拉取并本地留存
- 无本地资料时使用游戏实时数据与游戏 CDN 缩略图，标题保留原文
- 多条救援码排队处理，处理间隔可配，超出频率的救援码进入队列
- 已记录救援码默认只发一次，可配置再次制作卡片
- 提供账号登录脚本，自动获取 Cookie、游戏用户 ID 与版本

## 依赖

- Python 3.11 或更高版本
- NoneBot2 与 `nonebot-adapter-onebot`，使用 OneBot V11 协议
- Python 包 `httpx` `Pillow`
- (非必须)自动化账号登录需要 `websockets` 和 Chromium 内核浏览器 Edge / Chrome / Chromium 任一

## 安装步骤

1. 安装依赖

```bash
pip install httpx pillow
```

2. 安装 NoneBot2 与 OneBot V11 适配器
3. 复制目录 `gbf_raid_rescue` 到 NoneBot 项目的 `plugins` 目录
4. 复制 `.env.example` 的键写入项目 `.env`
5. 按下文“账号准备步骤”获取 Cookie 与游戏用户 ID
6. 填写必填配置，见配置表
7. 重启 NoneBot
8. 群内发送 8 位救援码
9. 群内发送 `@机器人 #救援统计` 查看榜单

## 账号准备步骤

1. 在 NoneBot 项目根目录执行

```bash
pip install websockets
python plugins/gbf_raid_rescue/setup_account.py
```

2. 脚本启动独立浏览器窗口并跳到游戏登录界面
3. 在该窗口用配置给本服务的游戏账号登录，不要使用日常浏览器
4. 登录成功后脚本自动读取 Cookie、游戏用户 ID 与版本
5. 脚本写入 Cookie 文件与项目 `.env` 的 `RAID_RESCUE_UID`、`RAID_RESCUE_VERSION`、`RAID_RESCUE_COOKIE_FILE`
6. 脚本结束后关闭浏览器并删除临时配置，不会影响日常浏览器与位置登录的其他账号

## 配置表

### 必填(可使用脚本登录替代填写)

| 键 | 说明 |
| --- | --- |
| `RAID_RESCUE_COOKIE_FILE` | 游戏 Cookie 文件路径 |
| `RAID_RESCUE_UID` | 游戏用户 ID |

### 选填

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `RAID_RESCUE_DATA_SERVER` | 空 | 远程资料服务器地址，例 `http://SERVER:9877` |
| `RAID_RESCUE_DATA_KEY_FILE` / `RAID_RESCUE_DATA_KEY` | 空 | 资料服务器密钥，二选一，文件优先 |
| `RAID_RESCUE_DATA_DIR` | `data/gbf_raid_rescue` | 资料本地留存目录 |
| `RAID_RESCUE_COOKIE_WRITEBACK` | `true` | 是否把 Set-Cookie 回写 Cookie 文件 |
| `RAID_RESCUE_VERSION_WRITEBACK` | `true` | 是否把 X-VERSION 回写 .env |
| `RAID_RESCUE_SYNC_ON_START` | `false` | 启动时是否执行资料同步 |
| `RAID_RESCUE_SYNC_FORCE` | `false` | 是否强制重新拉取资料 |
| `RAID_RESCUE_SYNC_TIMEOUT` | `30` | 资料拉取超时秒数 |
| `RAID_RESCUE_SYNC_CONCURRENCY` | `8` | 资料拉取并发数 |
| `RAID_RESCUE_ENABLED` | `true` | 总开关 |
| `RAID_RESCUE_GROUPS` | 空 | 启用的群号列表，空表示全部群 |
| `RAID_RESCUE_REPEAT_SECONDS` | `60` | 同群同码去重秒数 |
| `RAID_RESCUE_SEARCH_SLOTS` | `false` | 实时列表未命中时是否扫描搜索栏位 |
| `RAID_RESCUE_VERSION` | 空 | 请求头 X-VERSION，留空时自动获取 |
| `RAID_RESCUE_TIMEOUT` | `10` | 游戏请求超时秒数 |
| `RAID_RESCUE_PROCESS_INTERVAL` | `1` | 多条救援码处理间隔秒数 |
| `RAID_RESCUE_REPEAT_CARD` | `false` | 已记录救援码是否再次制作卡片 |
| `RAID_RESCUE_GAME_BASE` | `https://game.granbluefantasy.jp/` | 游戏站点地址 |
| `RAID_RESCUE_CDN_BASE` | `https://prd-game-a-granbluefantasy.akamaized.net` | 游戏素材 CDN 地址 |
| `RAID_RESCUE_USER_AGENT` | 内置 Chrome UA | 游戏请求 User-Agent |
| `RAID_RESCUE_RETRY_ATTEMPTS` | `3` | 瞬时网络错误最大尝试次数，含首次 |
| `RAID_RESCUE_RETRY_DELAY` | `1.5` | 重试间隔秒数 |
| `RAID_RESCUE_KEEPALIVE_SECONDS` | `30` | HTTP 连接 keep-alive 秒数 |
| `RAID_RESCUE_HTTP_MAX_CONNECTIONS` | `8` | HTTP 连接池最大连接数 |
| `RAID_RESCUE_ENV_FILE` | 空 | X-VERSION 写回的 .env 路径 |
| `RAID_RESCUE_STATS_ENABLED` | `true` | 是否启用统计与榜单 |
| `RAID_RESCUE_DB_PATH` | `data/raid_rescue.sqlite3` | 统计数据库路径 |
| `RAID_RESCUE_STATS_COMMAND` | `救援统计` | 榜单命令名 |
| `RAID_RESCUE_STATS_ROWS` | `10` | 榜单显示行数 |
| `RAID_RESCUE_STATS_FONT` | `msyh.ttc` | 榜单字体文件 |
| `RAID_RESCUE_AVATAR_URL` | `https://q1.qlogo.cn/g` | QQ 头像接口地址 |
| `RAID_RESCUE_AVATAR_SIZE` | `100` | QQ 头像尺寸 |
| `RAID_RESCUE_STATS_LAYOUT` | 空 | 榜单布局 JSON，留空表示默认布局 |
| `RAID_RESCUE_CARD_UI_DIR` | 空 | 卡片素材目录，留空时使用包内 resources |
| `RAID_RESCUE_CARD_FONT` | `msyh.ttc` | 卡片字体文件 |

## 实现逻辑

### 模块组成

| 文件 | 职责 |
| --- | --- |
| `rescue.py` | 插件入口、配置、消息监听、去重、队列、游戏接口请求、资料同步与回退调度、统计与榜单命令 |
| `card.py` | 救援数据解析、标题与缩略图解析、游戏 CDN 图片回退 |
| `raid_painter.py` | 使用 Pillow 绘制救援卡片并输出 PNG |
| `catalog.py` | 读取本地留存的资料（manifest / shared / quests / images） |
| `sync.py` | 从资料服务器拉取资料、校验 sha256、写临时目录后替换 |
| `stats_db.py` / `storage.py` | 救援统计 SQLite 存储与榜单查询 |
| `stats_card.py` | 榜单图片渲染与列布局 |
| `command.py` | `#` 命令匹配规则 |
| `setup_account.py` | 账号登录脚本，获取 Cookie / UID / 版本 |
| `resources/` | 卡片底图、图集与职业图标 |

### 消息处理链

```text
群消息
  -> accepts 规则：被允许的群、非机器人、文本中包含 8 位十六进制救援码
  -> respond：同机器人同群同码在 RAID_RESCUE_REPEAT_SECONDS 内去重
  -> 入队
  -> worker：按 RAID_RESCUE_PROCESS_INTERVAL 间隔依次取出处理
  -> _handle_rescue
       1 校验救援码
       2 判断是否已记录
       3 并发写入统计与拉取实时救援数据
       4 生成卡片 PNG
       5 发送图片
```

### 救援码校验

- 使用 Cookie、`RAID_RESCUE_UID`、`X-VERSION` 请求 `POST /quest/battle_key_check`
- 返回 409 且提示输出格式时，访问游戏首页重新获取 `X-VERSION` 后重试一次
- `X-VERSION` 为空时启动首次校验前自动获取
- 从 `redirect` 中解析 `raid_id`、`quest_id`、`quest_type`、`select_bp`、`is_from_party`、`entry_type`
- 校验失败（error、popup、无法解析重定向）只记录日志“救援校验未完成”

### 实时救援数据获取

- 并发读取 `rest/quest/assist_list/0` 与 `rest/quest/assist_list/1`，按 `multi_raid_id` 匹配
- 同时读取 `quest/content/supporter_raid/<raid_id>/...` 页面，流式读取到 `prt-supporter-list` 标记即中断，并截断用于解析
- 列表命中时用列表字段生成卡片，否则解析页面字段
- 可选 `RAID_RESCUE_SEARCH_SLOTS=true` 继续扫描用户搜索栏位

### 标题与缩略图解析

- 优先使用本地资料库：`boss_pages` 中文标题、英文回退链、召唤石名称表
- 没有对应译名时，使用游戏实时数据中的原文标题
- 缩略图按 quest_id 取资料库图片，取不到时按游戏素材名从游戏 CDN 下载并缓存到资料目录 `cdn/quests`
- 回退标题不做翻译，保留原文

### 卡片渲染

- 从 `resources/raid-rescue-game/assets` 读取底图、图集与职业图标
- 使用 Pillow 在内存中绘制卡片，输出 606×162 PNG，附带救援留言时为 606×192
- 启动时预热素材与字体，运行期复用缓存，每张卡片使用独立画布

### 已记录救援码与二次制卡

- 救援码校验成功后，若统计启用，写入 `rescue_codes` 表并累计 `user_quest_counts`
- 同一个救援码全局只计一次首见，后续重复发送不重复计数
- 默认 `RAID_RESCUE_REPEAT_CARD=false`：已记录救援码再次出现时跳过制卡并写日志
- 设为 `true` 时，超过同群同码去重间隔后再发都按当下状态重新制卡，统计仍只计一次
- 统计关闭时用进程内已见集合做同样判定

### 资料同步与回退

- 本地资料目录包含 `manifest.json`、`shared.json`、`quests/`、`images/quests/`
- 本地资料不存在或启动时强制刷新，向资料服务器请求 `manifest`、`shared` 与各副本原子文件
- 按清单校验副本文件与图片的 SHA-256，全部成功后用临时目录替换原资料目录
- 资料已存在且未强制刷新时，运行时不访问资料服务器
- 无本地资料时，使用游戏实时数据与游戏 CDN 缩略图作为回退

### 统计与榜单

- 记录字段：群号、用户、救援码、quest_id、副本标题、首次时间
- `@机器人 #救援统计` 查询当前群累计次数前十
- 榜单按总次数、首次达到时间、用户 ID 排序，同分先达到者在前
- 榜单布局可通过 `RAID_RESCUE_STATS_LAYOUT` 的 JSON 覆盖（列、位置、字号、格式串）
- 榜单渲染使用 Pillow，不依赖浏览器

### 登录脚本

- 脚本自动探测浏览器，启动带独立临时配置的浏览器窗口并打开游戏登录页
- 不连接日常浏览器的调试端口，不复用日常浏览器配置
- 轮询 `window.Game.userId` 判断登录完成
- 通过 CDP 读取 `granbluefantasy.jp` 域 Cookie（含 HttpOnly），并用该 Cookie 取 `X-VERSION`
- 写入 Cookie 文件与项目 `.env`，结束后关闭浏览器并删除临时配置

### 请求与连接

- 游戏接口与资料拉取均使用 `trust_env=False` 的 httpx 客户端，不走系统或环境变量代理
- 游戏请求复用常驻客户端与 keep-alive 连接
- 瞬时网络错误（连接断开、协议错误）按 `RAID_RESCUE_RETRY_ATTEMPTS` 与 `RAID_RESCUE_RETRY_DELAY` 重试
- `RAID_RESCUE_COOKIE_WRITEBACK` 与 `RAID_RESCUE_VERSION_WRITEBACK` 控制是否自动回写本地文件

## 风险提示

### 账号与风控

- 插件使用游戏账号 Cookie 自动请求游戏接口，属于标签跳转类的访问
- 高频请求、批量处理救援码、关闭处理间隔或调小间隔可能触发风控
- 建议使用与主账号分离的独立小号，保持默认的 `RAID_RESCUE_PROCESS_INTERVAL` 与重试配置
- 不要在同一时间用同一账号进行大量并发请求
- 关于风控问题，本插件目前未出现由于此行为导致的账号问题，如有状况会在此处给出

### 凭据安全

- Cookie、`RAID_RESCUE_UID` 与资料服务器密钥等同于账号凭据，不要提交到仓库或分享给他人
- `.env` 与 Cookie 文件应限制本地访问权限，避免暴露在共享目录
- Cookie 泄漏后应立即在游戏端退出登录并重新生成，更换 Cookie 文件内容
- 登录脚本会在本机临时浏览器配置中保留登录态，脚本结束后会自动删除该配置

### 浏览器与自动化

- 仅账号登录脚本依赖本机 Chromium 内核浏览器，卡片渲染不依赖浏览器
- 登录脚本会打开可见浏览器窗口，需要本人手动登录，不要在不信任的环境运行
- 不要将脚本改为连接日常浏览器的调试端口，避免影响日常浏览与账号

### 资料与第三方

- 资料服务器可能由第三方部署，其内容完整性、可用性与合法性由服务器提供者负责
- 资料服务器为本项目上层的一个项目，目前仍处完善阶段，暂不放出内容
- 回退模式下标题为原文、缩略图来自游戏 CDN，但事实上除了初次访问，速度不会有太大差异
- 卡片素材来自游戏客户端，请勿再分发或商用

### 行为与群聊

- 默认失败只记录日志、不在群内发送提示文本
- 多条救援码按队列顺序处理，处理间隔内会等待，不依赖即时响应
- 已记录救援码默认不再出卡，需要重复出卡请设置 `RAID_RESCUE_REPEAT_CARD=true`
- 同一救援码全局只计一次，跨群转发不会重复计数

## 资料与回退

1. 无本地资料时，使用游戏实时数据与游戏 CDN 缩略图
2. 回退时卡片标题为游戏原文，不含翻译
3. 回退缩略图按游戏素材名从游戏 CDN 获取，仅初次缓存到资料目录的 `cdn` 目录
4. 已有本地资料时，更新需同时设置 `RAID_RESCUE_SYNC_ON_START=true` 和 `RAID_RESCUE_SYNC_FORCE=true`

## 更新资料步骤

> [!CAUTION]
> 同步会整体替换 `RAID_RESCUE_DATA_DIR` 并清理同名的 `.old` 目录，请使用专用目录

1. 服务器更新 `rescue_pack` 下的 `manifest.json`、`shared.json`、`quests/`、`images/`
2. 客户端设置 `RAID_RESCUE_SYNC_ON_START=true` 和 `RAID_RESCUE_SYNC_FORCE=true` 后重启 NoneBot
3. 拉取成功后将两项改回 `false`

## 排查步骤

1. 日志 `救援校验未完成` 时检查 Cookie、UID 与 `RAID_RESCUE_VERSION`
2. 日志 `救援资料拉取失败` 时检查 `RAID_RESCUE_DATA_SERVER`、密钥以及服务器资料文件
3. 日志 `救援卡片生成失败` 时检查 `RAID_RESCUE_CARD_FONT` 和 `RAID_RESCUE_CARD_UI_DIR` 下的 `assets/` 目录
4. 卡片无标题或无缩略图时重新执行“更新资料步骤”

## 许可

- 代码采用 MIT 许可，见 LICENSE
- 卡片素材版权归原权利人所有，不在上述许可范围内

## 安全提示

- 不要提交或分发 Cookie、`RAID_RESCUE_UID`、资料服务器密钥
- 登录脚本使用独立临时浏览器配置，不会影响日常浏览器与其他账号
- 分发前确认卡片素材的使用范围

### 免责声明

- 本项目仅供学习与个人使用，与游戏官方及平台无关联
- 使用本项目产生的一切结果不由本插件开发者承担