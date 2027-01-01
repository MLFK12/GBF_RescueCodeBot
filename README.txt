碧蓝幻想救援卡片    本地安装与配置

01  安装
02  登录
03  选择群和字体
04  群内使用
05  调整发卡间隔
06  设置榜单
07  同步副本资料
08  排查问题

在项目根目录执行 python 命令
将 RAID_RESCUE_ 开头的设置写进项目的 .env
已有同名设置时修改原行，保存后重启 NoneBot
按需从同目录的 .env.example 复制其他设置

01  安装

    准备 Python 3.11 或更高版本、NoneBot2 和 OneBot v11 适配器
    把 gbf_raid_rescue 文件夹放进 plugins 目录，在 NoneBot 中加载
    激活机器人使用的 Python 环境，执行

    python -m pip install httpx Pillow

02  登录（任选一种）

    使用脚本
    安装 Edge、Chrome 或 Chromium，依次执行

    python -m pip install websockets
    python plugins/gbf_raid_rescue/setup_account.py

    在新窗口里登录游戏，等待终端提示“配置已写入项目 .env”
    登录过期后重新执行第二条命令

    使用已有 Cookie
    将下面的文件路径和游戏 UID 换成实际值

    RAID_RESCUE_COOKIE_FILE=data/raid_rescue_cookie.txt
    RAID_RESCUE_UID=12345678

    妥善保管 Cookie、.env 和资料服务器密钥

03  选择群和字体

    把示例群号换成实际群号，启用全部群时填写 []
    将字体改为本机支持中日文的字体文件路径

    RAID_RESCUE_GROUPS=[123456789,987654321]
    RAID_RESCUE_CARD_FONT=msyh.ttc
    RAID_RESCUE_STATS_FONT=msyh.ttc

04  群内使用

    查卡片     在群里发送一个有效的 8 位救援码
    查榜单     在同一条消息中 @ 机器人并输入 #救援统计

05  调整发卡间隔

    允许同群间隔一分钟再次发送同一码的卡片

    RAID_RESCUE_REPEAT_CARD=true
    RAID_RESCUE_REPEAT_SECONDS=60

    将查询间隔设为 1 秒，请求超时设为 10 秒

    RAID_RESCUE_PROCESS_INTERVAL=1
    RAID_RESCUE_TIMEOUT=10

06  设置榜单

    启用统计、显示前十名、设置命令和数据库路径

    RAID_RESCUE_STATS_ENABLED=true
    RAID_RESCUE_STATS_ROWS=10
    RAID_RESCUE_STATS_COMMAND=救援统计
    RAID_RESCUE_DB_PATH=data/raid_rescue.sqlite3

    只关闭统计和榜单，设置 RAID_RESCUE_STATS_ENABLED=false
    关闭整个插件，设置 RAID_RESCUE_ENABLED=false

07  同步副本资料（可选）

    填入实际服务器地址，需要鉴权时再填密钥文件路径

    RAID_RESCUE_DATA_SERVER=https://example.com
    RAID_RESCUE_DATA_KEY_FILE=data/raid_rescue.key

    首次下载时重启 NoneBot
    更新已有资料时，先同时开启下列两项，再重启 NoneBot

    RAID_RESCUE_SYNC_ON_START=true
    RAID_RESCUE_SYNC_FORCE=true

    更新成功后将两项改回 false

08  排查问题

    无回复              检查插件加载状态、群号和总开关
    救援校验未完成      换一个有效的新码，核对游戏 UID，重新登录
    救援码已记录        换码或按 05 开启重复发卡
    救援资料拉取失败    核对资料服务器地址和密钥
    救援卡片生成失败    检查字体路径和 resources/raid-rescue-game/assets/
    查榜无回复          检查本群记录和统计开关，@ 机器人后重试
