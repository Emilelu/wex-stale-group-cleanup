# 微X 红包「失效群配置」清理方案

> 适用：Android + Root（KernelSU）+ LSPosed + 微X模块 2.43（WeXposed，包名 `com.fkzhang.wechatxposed`）
> 示例已验证设备：Android 12 / WeChat 8.0.48 (2588)
> 编写日期：2026-12-17

---

## 1. 结论

- 微X 2.43 的 UI 里**只有「屏蔽消息」带「批量清除失效群配置」**，**抢红包设置页没有这个按钮**。
- 红包与屏蔽消息的群级配置都按 `<chatroomId>@chatroom_<key>` 存放在微信数据目录的 `databases/FKZ_WX_DATA`（SQLite）里，所以可以**离线清理**：
  - 用「微信当前仍存在的群集合」作为保留集；
  - 删除 `FKZ_WX_DATA.DATA` 中 `TAG` 属于已退群的所有 `<chatroomId>@chatroom_*` 行；
  - 只删群级行，**不动全局配置**；`VACUUM` 压缩后写回；
  - 重启微信加载新库。

---

## 2. 清理前事实（示例设备 实测）

| 项目 | 主微信（user 0） | 双开微信（user 999） |
|---|---|---|
| 微X 账号 wxid | `<WXID_MAIN>` | `<WXID_DUAL>` |
| 清理前群数 / 行数 | 2,103 群 / 24,045 行 | 2,225 群 / 25,760 行 |
| 清理前 DB 大小 | 2,879,488 B | 3,092,480 B |
| 清理后群数 / 行数 | 435 群 / 6,173 行（含 7 行 notif_ 保留） | 496 群 / 7,069 行（含 7 行 notif_ 保留） |
| 清理后 DB 大小 | 786,432 B | 892,928 B |
| 删除行数 | 17,872 | 18,691 |

保留的全局开关（清理前后不变）：`disable_wechat_ads_enable=false`、`wakelock_enable=true`。

---

## 3. 数据来源与保留集

### 3.1 群级配置所在

- 路径：`/data/user/<U>/com.tencent.mm/databases/FKZ_WX_DATA`（`<U>` = 0 或 999）
- 表：`DATA(_ID INTEGER PRIMARY KEY, ACCOUNT TEXT, TAG TEXT, TYPE TEXT, VALUE TEXT, DATA BLOB)`
- 群级键形如 `12345678901@chatroom_grab_red_packet_enable`、`..._rp_timeframe`、`..._grab_red_packet_delay` 等。
- 账号由 `ACCOUNT` 列区分（每套微信通常只有一个当前账号；若一键多号，按 `ACCOUNT` 分开处理）。

### 3.2 如何判断哪些群「还在」（保留集）

取以下来源的 `@chatroom` 集合**并集**（越多越保守）：

1. **`HashInfo.db`（最关键，明文 SQLite）**
   - 路径：`/data/user/<U>/com.tencent.mm/MicroMsg/<32位账号目录>/HashInfo.db`
   - 表：`HashUserNameMap(UserName, HashUserName, CommHashUserName, HardCodeHashUserName)`
   - 取 `UserName LIKE '%@chatroom'`。
   - 账号目录选择：`MicroMsg/` 下最近修改（mtime 最新）的 32 位目录（即当前登录账号目录）。
2. **`FinderClub_01.db`（明文）**
   - 同账号目录下，表 `ChatroomFinderClubInfo.roomId`，取 `LIKE '%@chatroom'`。
3. **微X `FKZ_WX_ChatroomMsg`（明文 SQLite）**
   - `/data/user/<U>/com.tencent.mm/databases/FKZ_WX_ChatroomMsg`
   - 表 `ChatroomMsg`，取 `DISTINCT CHATROOM WHERE CHATROOM LIKE '%@chatroom' AND ACCOUNT = '<当前wxid>'`。
4. **微X `FKZ_WX_BLACKLIST`（明文 SQLite）**
   - `/data/user/<U>/com.tencent.mm/databases/FKZ_WX_BLACKLIST`
   - 表 `BLACKLIST`，取 `USERNAME LIKE '%@chatroom'`（保守保留，避免误删黑名单里还在的群配置）。

> 说明：微信的 `EnMicroMsg.db` 是 SQLCipher 加密库，解密需要设备指纹/密钥，不建议走这条路；`HashInfo.db` 等明文库已经够用。示例设备 上 `HashInfo.db` 给出主号 523 个群、双开 514 个群，和实际规模一致。

### 3.3 判定规则

- 配置群集合 `C`：`SELECT DISTINCT TAG FROM DATA WHERE TAG LIKE '%@chatroom_%'` 中用正则 `^([^_]+@chatroom)_` 提取 groupId。
- 保留集 `K` = 上述 1–4 的并集。
- 删除：`ACCOUNT = <当前wxid>` 且 `TAG LIKE '<g>@chatroom_%'` 且 `g NOT IN K` 的所有行。
- 只删群级行；全局配置和其它账号的行保持原样。

---

## 4. 操作步骤（设备需 Root）

> 以下 `<SERIAL>` 为 adb 序列号，`<U>` 为 0 或 999，`<WXID>` 为当前微X `ACCOUNT`，`<ACCT_DIR>` 为当前账号 MicroMsg 目录。

### 4.1 备份（必须）

```bash
adb -s <SERIAL> shell "su -c 'cp /data/user/<U>/com.tencent.mm/databases/FKZ_WX_DATA /data/local/tmp/backup_wex_${U}_before_staleclean.db; chmod 600 /data/local/tmp/backup_wex_${U}_before_staleclean.db'"
```

同时备份 `HashInfo.db` 等只读来源更好；不改它们，只读即可。

### 4.2 拉取当前 WeX 库与明文群库到主机

```bash
cd /tmp/wexclean
# 当前 WeX 库
adb -s <SERIAL> shell "su -c 'cp /data/user/<U>/com.tencent.mm/databases/FKZ_WX_DATA /data/local/tmp/cur.db; cp /data/user/<U>/com.tencent.mm/databases/FKZ_WX_ChatroomMsg /data/local/tmp/cm.db; cp /data/user/<U>/com.tencent.mm/databases/FKZ_WX_BLACKLIST /data/local/tmp/bl.db; chmod 666 /data/local/tmp/cur.db /data/local/tmp/cm.db /data/local/tmp/bl.db'"
for f in cur.db cm.db bl.db; do adb -s <SERIAL> pull /data/local/tmp/$f $f; done
# 账号目录：取最近修改的 MicroMsg/<32hex>
ACCT=$(adb -s <SERIAL> shell "su -c 'ls -td /data/user/<U>/com.tencent.mm/MicroMsg/*/'" | tr -d '\r' | grep -E '/[0-9a-f]{32}/$' | head -1)
adb -s <SERIAL> shell "su -c 'base64 '$ACCT'HashInfo.db'" | tr -d '\r\n' | base64 -d > hash.db
adb -s <SERIAL> shell "su -c 'base64 '$ACCT'FinderClub_01.db'" | tr -d '\r\n' | base64 -d > club.db
adb -s <SERIAL> shell "su -c 'rm -f /data/local/tmp/cur.db /data/local/tmp/cm.db /data/local/tmp/bl.db'"
```

> 用 `base64` 而非直接 `adb shell cat` 是为了避免 Windows/PTY 把二进制里的 `0x0A` 转成 CRLF 破坏数据库。
> 注意：`MicroMsg/` 下可能有 `last_avatar_dir/` 等非账号目录，**必须过滤 32 位十六进制目录**；上面用 `grep -E '/[0-9a-f]{32}/$'` 过滤。
> 另外 `FKZ_WX_DATA` 可能带 `-journal`（SQLite rollback journal）：只拷主库可能拿到未回放状态。最稳妥是先停微信再拷库；或把主库和 `-journal` 一起拷到主机，用 sqlite3 打开一次让 SQLite 自动回放后再分析。

### 4.3 在主机上执行清理脚本

保存为 `clean_wex_groups.py`：

```python
#!/usr/bin/env python3
import argparse, re, sqlite3, shutil, os

def chatrooms_from_hash(p):
    if not p or not os.path.exists(p): return set()
    c = sqlite3.connect(p)
    return {r[0] for r in c.execute(
        "select UserName from HashUserNameMap where UserName like '%@chatroom'")}

def chatrooms_from_club(p):
    if not p or not os.path.exists(p): return set()
    c = sqlite3.connect(p)
    return {r[0] for r in c.execute(
        "select roomId from ChatroomFinderClubInfo where roomId like '%@chatroom'")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True)          # 拉下来的 FKZ_WX_DATA
    ap.add_argument('--out', required=True)
    ap.add_argument('--account', required=True)     # 当前 wxid
    ap.add_argument('--hash', default='')
    ap.add_argument('--club', default='')
    ap.add_argument('--cmsg', default='')
    ap.add_argument('--blacklist', default='')
    a = ap.parse_args()

    keep = set()
    keep |= chatrooms_from_hash(a.hash)
    keep |= chatrooms_from_club(a.club)
    if a.cmsg and os.path.exists(a.cmsg):
        c = sqlite3.connect(a.cmsg)
        keep |= {r[0] for r in c.execute(
            "select distinct CHATROOM from ChatroomMsg where CHATROOM like '%@chatroom' and ACCOUNT=?", (a.account,))}
    if a.blacklist and os.path.exists(a.blacklist):
        c = sqlite3.connect(a.blacklist)
        try:
            keep |= {r[0] for r in c.execute(
                "select distinct USERNAME from BLACKLIST where USERNAME like '%@chatroom'")}
        except sqlite3.Error:
            pass

    shutil.copyfile(a.db, a.out)
    con = sqlite3.connect(a.out)
    cur = con.cursor()
    accounts = [r[0] for r in cur.execute("select distinct ACCOUNT from DATA")]
    if a.account not in accounts:
        raise SystemExit(f"account {a.account} not in {accounts}")
    rows = cur.execute(
        "select _ID, TAG from DATA where ACCOUNT=? and TAG like '%@chatroom_%'", (a.account,)).fetchall()
    del_ids = []
    for rid, tag in rows:
        m = re.match(r'^([^_]+@chatroom)_', tag)
        if not m:          # 例如 notif_<群>@chatroom_* 通知设置，不匹配就跳过
            continue
        if m.group(1) not in keep:
            del_ids.append((rid,))
    before = cur.execute("select count(*) from DATA").fetchone()[0]
    cur.executemany("delete from DATA where _ID=?", del_ids)
    con.commit()
    after = cur.execute("select count(*) from DATA").fetchone()[0]
    cur.execute("VACUUM")
    con.commit()
    groups = cur.execute(
        "select count(distinct substr(TAG,1,instr(TAG,'_')-1)) from DATA where ACCOUNT=? and TAG like '%@chatroom_%'",
        (a.account,)).fetchone()[0]
    print(f"account={a.account} keep={len(keep)} deleted_rows={len(del_ids)} rows {before}->{after} groups_now={groups}")
    print("integrity:", cur.execute("pragma integrity_check").fetchone()[0])
    print("size:", os.path.getsize(a.out))
    con.close()

if __name__ == '__main__':
    main()
```

运行（每个 user 各执行一次）：

```bash
python clean_wex_groups.py --db cur0.db --out cur0_clean.db \
  --account <WXID> \
  --hash hash0.db --club club0.db --cmsg cm0.db --blacklist bl0.db
```

检查输出：`deleted_rows`、`groups_now`、`integrity: ok`、文件大小。**先确认 `keep` 数量合理**（应接近当前真实群数，而不是 0 或异常小）。

### 4.4 回写设备并重启微信进程（无需重启手机）

确保屏幕熄灭/锁屏，微信不在前台：

```bash
adb -s <SERIAL> push cur0_clean.db /data/local/tmp/_clean0.db
adb -s <SERIAL> shell "su -c 'chmod 666 /data/local/tmp/_clean0.db; \
  for pid in \$(ps -A -o PID,NAME | awk \"\\\$2 ~ /^com\\\\.tencent\\\\.mm/ {print \\\$1}\"); do kill -9 \$pid 2>/dev/null; done; \
  sleep 1; \
  cat /data/local/tmp/_clean0.db > /data/user/0/com.tencent.mm/databases/FKZ_WX_DATA; \
  rm -f /data/user/0/com.tencent.mm/databases/FKZ_WX_DATA-journal /data/local/tmp/_clean0.db; \
  /system/bin/am startservice --user 0 -n com.tencent.mm/.ipcinvoker.wx_extension.service.PushProcessIPCService; \
  sleep 2; \
  /system/bin/am startservice --user 0 -n com.tencent.mm/.plugin.appbrand.keepalive.AppBrandKeepAliveService; \
  sleep 5; ps -A -o USER,PID,NAME | grep com.tencent.mm'"
```

双开（user 999）同理，把 `--user 0` 换成 `--user 999`，路径换成 `/data/user/999/...`。

> 用 `cat new.db > 原文件` 而不是 `cp`/`mv`：保持原文件的属主（u0_aXX / u999_aXX）、权限（0660）和 SELinux 标签不变；删除 `-journal` 防止旧事务回滚。

### 4.5 验证

```bash
# 回读：行数/群数/关键开关
adb -s <SERIAL> shell "su -c 'cp /data/user/0/com.tencent.mm/databases/FKZ_WX_DATA /data/local/tmp/_chk.db; chmod 666 /data/local/tmp/_chk.db'"
adb -s <SERIAL> pull /data/local/tmp/_chk.db _chk.db
python - <<'PY'
import sqlite3
con=sqlite3.connect('_chk.db')
print(con.execute("select count(*) from DATA").fetchone())
print(con.execute("select count(distinct substr(TAG,1,instr(TAG,'_')-1)) from DATA where TAG like '%@chatroom_%'").fetchone())
print(con.execute("select TAG,VALUE from DATA where TAG in ('disable_wechat_ads_enable','wakelock_enable')").fetchall())
PY
```

### 4.6 回滚

若发现某个仍在的群丢失专属红包配置：

```bash
# 先停微信（同 4.4 的 kill 命令），然后：
adb -s <SERIAL> pull /data/local/tmp/backup_wex_0_before_staleclean.db backup.db
adb -s <SERIAL> push backup.db /data/local/tmp/_restore.db
adb -s <SERIAL> shell "su -c 'cat /data/local/tmp/_restore.db > /data/user/0/com.tencent.mm/databases/FKZ_WX_DATA; rm -f /data/user/0/com.tencent.mm/databases/FKZ_WX_DATA-journal /data/local/tmp/_restore.db'"
# 再按 4.4 的 am startservice 重新拉起 push/main
```

---

## 5. 风险与注意事项

1. **保留集可能不完整**：`HashInfo.db` 如果只覆盖最近联系/活跃的群，可能误删少配置。因此：严格先备份；保留集取并集（并加入微X黑名单、`ChatroomMsg` 的群）；优先用当前账号目录；若设备上 `HashInfo.db` 的 `@chatroom` 数量异常小（例如 < 100 而实际群很多），先停下核查。
2. **只删群级行**：不要动 `TAG` 不以 `@chatroom_` 结尾的行，也不要修改全局开关。示例设备 上我们保留了 `disable_wechat_ads_enable=false`、`wakelock_enable=true`。
3. **不要用旧备份整库覆盖当前库**：清理前先读当前库；备份只在回滚时用。若重新用旧备份，会把后来手工关掉的“去广告”等开关又带回 `true`。
4. **多账号**：若 `DATA` 中有多个 `ACCOUNT`，脚本只处理 `--account` 指定的账号；其它账号行保持不动。每个账号要各自匹配对应的群目录/来源；搞不清时先只清当前账号。
5. **微X 会回填配置**：以后在群里触发抢红包设置时可能再次生成该群的键，这是正常现象；属于微X行为，不是清理失败。
6. **操作时机**：务必在微信不在前台/锁屏时执行 kill 和写库，避免数据竞争；写完立即拉起 push 和主进程，避免漏消息。
7. **不涉及微信聊天记录**：全程只改 `FKZ_WX_DATA`（微X配置库）和可重生成的日志/缓存，不删微信聊天数据库。

---

## 6. 示例设备 执行记录（参考）

- 保留集来源大小：主号 `HashInfo` 523 群、`FinderClub` 369、`ChatroomMsg` 471、黑名单 19；并集与配置的交集 = 435 群。
- 双开：`HashInfo` 514、`FinderClub` 387、`ChatroomMsg` 474；交集 = 496 群。
- 清理命令结果（跳过 `notif_` 非匹配行）：
  - 主号：`deleted_rows=17872 rows 24045->6173 groups_now=435 size=786432`，`integrity=ok`；另保留 7 行 `notif_<群>@chatroom_*`。
  - 双开：`deleted_rows=18691 rows 25760->7069 groups_now=496 size=892928`，`integrity=ok`；另保留 7 行 `notif_<群>@chatroom_*`。
- 备份：`/data/local/tmp/backup_wex0_before_staleclean.db`、`/data/local/tmp/backup_wex999_before_staleclean.db`。

---

## 7. 其他机型踩坑（K30P 反馈，2026-12-17）

1. **账号目录过滤**：`MicroMsg/` 下存在 `last_avatar_dir/` 等非 32 位 hex 目录，`ls -td MicroMsg/*/ | head -1` 可能选错，导致拿不到 `HashInfo.db`/`FinderClub_01.db`。必须用正则过滤 32 位十六进制目录（见 4.2 的 `grep -E '/[0-9a-f]{32}/$'`）。
2. **`notif_` 行不能误删**：存在 `<群>@chatroom_*` 之外的 `notif_<群>@chatroom_*`（群通知设置）行。清理条件里遇到不匹配正则的 TAG 必须 `continue` 跳过，不能因为“不匹配”就删除；否则会误删通知设置。
3. **rollback journal**：`FKZ_WX_DATA-journal` 可能非空（例如 512 B / 524,288 B）。备份与拉取时要么先停微信让 SQLite 收尾，要么连 `-journal` 一起拷贝并用 sqlite3 打开回放；不要只拷主库直接分析/覆盖。清理前用回放后的 `VACUUM INTO` 做一致性快照最稳。
4. **kill 后进程可能自拉起**：正式写库前需二次 `kill -9` 并确认 `ps` 中已无 `com.tencent.mm*`，再写库。
5. **`HashInfo.db` 可能不是最新**：其 mtime 可能落后数周（例如 2026-11-27），未必包含最近新加的群；已并入 `ChatroomMsg`（mtime 较新）、`FinderClub`、`BLACKLIST`。若发现某个现役群丢了专属配置，可用备份回滚。
6. **全局 `rp_custom_list` 未动**：它是全局配置（加密 VALUE 很长，可能含旧群 ID），本轮清理只处理群级 `@chatroom_*` 行；如需继续瘦身，要单独解密/重加密并验证语义后再处理。
