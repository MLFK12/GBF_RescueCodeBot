gbf_raid_rescue

安装步骤

1 安装 Python 3.11 或更高版本
2 安装依赖 httpx websockets pillow
3 安装 NoneBot2 与 nonebot-adapter-onebot，使用 OneBot V11 协议
4 复制 gbf_raid_rescue 目录到 NoneBot 项目的 plugins 目录
5 准备游戏 Cookie 文件与游戏用户 ID，可执行 准备账号步骤 自动获取，或手动写入项目 .env
6 填写资料服务器地址 RAID_RESCUE_DATA_SERVER，以及 RAID_RESCUE_DATA_KEY_FILE 或 RAID_RESCUE_DATA_KEY
7 安装 Chromium 内核浏览器 Edge / Chrome / Chromium，自动探测失败时填写 RAID_RESCUE_BROWSER_PATH
8 重启 NoneBot
9 在群里发送 8 位救援码
10 在群里发送 @机器人 #救援统计 查看榜单

准备账号步骤

1 在 NoneBot 项目根目录执行 python plugins/gbf_raid_rescue/setup_account.py
2 脚本会打开独立浏览器窗口并跳到游戏登录界面，使用配置给本服务的游戏账号登录
3 登录成功后脚本自动读取 Cookie、游戏用户 ID 与版本，写入 Cookie 文件与项目 .env
4 脚本结束后自动关闭浏览器并删除临时浏览器配置，不影响日常浏览器和其他账号

必填配置

RAID_RESCUE_COOKIE_FILE  游戏 Cookie 文件路径
RAID_RESCUE_UID  游戏用户 ID
RAID_RESCUE_DATA_SERVER  远程资料服务器地址，例 http://SERVER:9877
RAID_RESCUE_DATA_KEY_FILE  资料服务器密钥文件路径
RAID_RESCUE_DATA_KEY  资料服务器密钥，与 RAID_RESCUE_DATA_KEY_FILE 二选一，文件优先

选填配置

RAID_RESCUE_DATA_DIR  资料本地留存目录，默认 data/gbf_raid_rescue
RAID_RESCUE_SYNC_ON_START  启动时是否检查资料更新，默认 false
RAID_RESCUE_SYNC_FORCE  是否强制重新拉取资料，默认 false
RAID_RESCUE_SYNC_TIMEOUT  资料拉取超时秒数，默认 30
RAID_RESCUE_SYNC_CONCURRENCY  资料拉取并发数，默认 8
RAID_RESCUE_COOKIE_WRITEBACK  是否把 Set-Cookie 回写 Cookie 文件，默认 true
RAID_RESCUE_VERSION_WRITEBACK  是否把 X-VERSION 回写 .env，默认 true
RAID_RESCUE_ENABLED  总开关，默认 true
RAID_RESCUE_GROUPS  启用的群号列表，默认留空，空表示全部群
RAID_RESCUE_REPEAT_SECONDS  同群同码去重秒数，默认 60
RAID_RESCUE_SEARCH_SLOTS  实时列表未命中时是否扫描搜索栏位，默认 false
RAID_RESCUE_VERSION  请求头 X-VERSION，留空时自动获取
RAID_RESCUE_TIMEOUT  游戏请求超时秒数，默认 10
RAID_RESCUE_PROCESS_INTERVAL  多条救援码处理间隔秒数，默认 1
RAID_RESCUE_REPEAT_CARD  已记录救援码是否再次制作卡片，默认 false
RAID_RESCUE_GAME_BASE  游戏站点地址
RAID_RESCUE_CDN_BASE  游戏素材 CDN 地址
RAID_RESCUE_USER_AGENT  游戏请求 User-Agent
RAID_RESCUE_RETRY_ATTEMPTS  瞬时网络错误重试次数，默认 3
RAID_RESCUE_RETRY_DELAY  重试间隔秒数，默认 1.5
RAID_RESCUE_KEEPALIVE_SECONDS  HTTP 连接 keep-alive 秒数，默认 30
RAID_RESCUE_HTTP_MAX_CONNECTIONS  HTTP 连接池最大连接数，默认 8
RAID_RESCUE_ENV_FILE  X-VERSION 写回的 .env 路径，留空时自动查找
RAID_RESCUE_STATS_ENABLED  是否启用统计与榜单，默认 true
RAID_RESCUE_DB_PATH  统计数据库路径，默认 data/raid_rescue.sqlite3
RAID_RESCUE_STATS_COMMAND  榜单命令名，默认 救援统计
RAID_RESCUE_STATS_ROWS  榜单显示行数，默认 10
RAID_RESCUE_STATS_FONT  榜单字体文件，默认 msyh.ttc
RAID_RESCUE_AVATAR_URL  QQ 头像接口地址，默认 https://q1.qlogo.cn/g
RAID_RESCUE_AVATAR_SIZE  QQ 头像尺寸，默认 100
RAID_RESCUE_STATS_LAYOUT  榜单布局 JSON，留空表示默认布局
RAID_RESCUE_DOCUMENT_TIMEOUT  卡片渲染文档等待超时秒数，默认 15
RAID_RESCUE_IMAGES_TIMEOUT  卡片渲染图片等待超时秒数，默认 10
RAID_RESCUE_CARD_UI_DIR  卡片模板目录，留空时使用包内 resources
RAID_RESCUE_BROWSER_PATH  浏览器可执行文件路径，自动探测失败时填写

资料回退步骤

1 未配置 RAID_RESCUE_DATA_SERVER 或密钥错误、拉取失败时，自动改用游戏实时数据与游戏 CDN 缩略图
2 此时卡片标题为游戏原文，不含翻译
3 缩略图按游戏素材名从游戏 CDN 获取，并缓存到资料目录的 cdn 目录

更新资料步骤

1 服务器更新 rescue_pack 下的 manifest json、shared json、quests 目录、images 目录
2 客户端设置 RAID_RESCUE_SYNC_FORCE=true 后重启 NoneBot
3 拉取成功后改回 false

排查步骤

1 日志出现 救援校验未完成 时检查 Cookie、UID 与 RAID_RESCUE_VERSION
2 日志出现 救援资料拉取失败 时检查 RAID_RESCUE_DATA_SERVER、密钥，以及服务器是否已有 manifest json、shared json、quests 目录、images 目录
3 日志出现 救援卡片渲染失败 时检查已安装 Edge、Chrome 或 Chromium，并正确设置 RAID_RESCUE_BROWSER_PATH
4 卡片无标题或无缩略图时重新执行 更新资料步骤

安全步骤

1 不要提交或分发 Cookie、RAID_RESCUE_UID、资料服务器密钥
2 分发前确认卡片模板与 CSS 素材的使用范围
