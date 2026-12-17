#!/usr/bin/env python3
"""Remove stale per-chatroom config rows from WeXposed's FKZ_WX_DATA SQLite DB.

Only rows belonging to the given ACCOUNT whose TAG is `<chatroom>@chatroom_*`
and whose chatroom is not in the keep set are deleted. Global config rows and
other accounts are left untouched. The output DB is VACUUMed.
"""
import argparse
import os
import re
import shutil
import sqlite3


def chatrooms_from_hash(path):
    if not path or not os.path.exists(path):
        return set()
    con = sqlite3.connect(path)
    try:
        return {r[0] for r in con.execute(
            "select UserName from HashUserNameMap where UserName like '%@chatroom'")}
    finally:
        con.close()


def chatrooms_from_club(path):
    if not path or not os.path.exists(path):
        return set()
    con = sqlite3.connect(path)
    try:
        return {r[0] for r in con.execute(
            "select roomId from ChatroomFinderClubInfo where roomId like '%@chatroom'")}
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--db', required=True, help='Path to FKZ_WX_DATA pulled from the phone')
    ap.add_argument('--out', required=True, help='Output cleaned SQLite DB path')
    ap.add_argument('--account', required=True, help='Current WeX ACCOUNT (wxid)')
    ap.add_argument('--hash', default='', help='Path to HashInfo.db')
    ap.add_argument('--club', default='', help='Path to FinderClub_01.db')
    ap.add_argument('--cmsg', default='', help='Path to FKZ_WX_ChatroomMsg')
    ap.add_argument('--blacklist', default='', help='Path to FKZ_WX_BLACKLIST')
    args = ap.parse_args()

    keep = set()
    keep |= chatrooms_from_hash(args.hash)
    keep |= chatrooms_from_club(args.club)
    if args.cmsg and os.path.exists(args.cmsg):
        con = sqlite3.connect(args.cmsg)
        try:
            keep |= {r[0] for r in con.execute(
                "select distinct CHATROOM from ChatroomMsg "
                "where CHATROOM like '%@chatroom' and ACCOUNT=?", (args.account,))}
        finally:
            con.close()
    if args.blacklist and os.path.exists(args.blacklist):
        con = sqlite3.connect(args.blacklist)
        try:
            keep |= {r[0] for r in con.execute(
                "select distinct USERNAME from BLACKLIST where USERNAME like '%@chatroom'")}
        except sqlite3.Error:
            pass
        finally:
            con.close()

    if not keep:
        raise SystemExit('keep set is empty; refusing to clean (check the source DB paths)')

    shutil.copyfile(args.db, args.out)
    con = sqlite3.connect(args.out)
    try:
        cur = con.cursor()
        accounts = [r[0] for r in cur.execute('select distinct ACCOUNT from DATA')]
        if args.account not in accounts:
            raise SystemExit(f'account {args.account!r} not in DB accounts: {accounts}')
        rows = cur.execute(
            "select _ID, TAG from DATA where ACCOUNT=? and TAG like '%@chatroom_%'",
            (args.account,)).fetchall()
        ids = []
        for rid, tag in rows:
            m = re.match(r'^([^_]+@chatroom)_', tag)
            if not m:
                # e.g. notif_<chatroom>@chatroom_* notification settings: keep
                continue
            if m.group(1) not in keep:
                ids.append((rid,))
        before = cur.execute('select count(*) from DATA').fetchone()[0]
        cur.executemany('delete from DATA where _ID=?', ids)
        con.commit()
        after = cur.execute('select count(*) from DATA').fetchone()[0]
        cur.execute('VACUUM')
        con.commit()
        groups = cur.execute(
            "select count(distinct substr(TAG,1,instr(TAG,'_')-1)) from DATA "
            "where ACCOUNT=? and TAG like '%@chatroom_%'", (args.account,)).fetchone()[0]
        integrity = cur.execute('pragma integrity_check').fetchone()[0]
        print(f'account={args.account} keep={len(keep)} deleted_rows={len(ids)} '
              f'rows {before}->{after} groups_now={groups} integrity={integrity} '
              f'size={os.path.getsize(args.out)}')
    finally:
        con.close()


if __name__ == '__main__':
    main()
