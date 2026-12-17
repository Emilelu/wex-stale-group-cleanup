# WeX 失效群红包配置清理工具

面向 **WeXposed / 微X模块 2.43**（包名 `com.fkzhang.wechatxposed`）的离线清理方案。

微X 的设置界面里只有「屏蔽消息」提供“批量清除失效群配置”，抢红包设置页没有这个按钮。
红包的群级配置以 `<群ID>@chatroom_<key>` 的形式存放在微信数据目录的
`databases/FKZ_WX_DATA`（SQLite）中，因此可以用本工具按“当前仍在的群”批量删除已退群的配置行。

## 内容

- `docs/微X红包失效群配置清理方案.md`：完整方案，包括保留集来源、拉库/清理/回写命令、验证与回滚。
- `scripts/clean_wex_groups.py`：核心清理脚本（只删指定账号的 `@chatroom_*` 行，保留全局配置和其他账号；输出前 `VACUUM` 并做 `integrity_check`）。

## 快速用法

```bash
python scripts/clean_wex_groups.py --db cur.db --out cur_clean.db \
  --account <CURRENT_WXID> \
  --hash HashInfo.db --club FinderClub_01.db \
  --cmsg FKZ_WX_ChatroomMsg --blacklist FKZ_WX_BLACKLIST
```

把清理后的库写回前请：
1. 备份原 `FKZ_WX_DATA`；
2. 在微信锁屏/不在前台时停止微信进程，再 `cat new.db > 原库` 并删除 `-journal`；
3. 重新拉起微信 push/main 进程并回读关键开关。

详细步骤、命令和风险说明见文档；其他机型实测坑（账号目录过滤、notif_ 行保留、journal 回放等）见文档第 7 节。

## 注意

- 需要 Root；只改微X 的配置库，不碰微信聊天数据库。
- “仍然存在的群”通过明文 `HashInfo.db`、`FinderClub_01.db`、微X `ChatroomMsg`、`BLACKLIST` 取并集得到；保守处理但仍建议先备份，若发现误删可从备份恢复。
- 本仓库已脱敏：不含真实 wxid、群 ID、设备序列号、IP、IMEI 或聊天记录。
