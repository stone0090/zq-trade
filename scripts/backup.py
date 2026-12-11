"""Verified local snapshots and restore into a new, empty data directory."""
from contextlib import closing
import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from web import config


def digest(path):
    checksum=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):checksum.update(block)
    return checksum.hexdigest()


def verify_backup(directory):
    directory=Path(directory).resolve()
    manifest=json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema_version')!=1:raise ValueError('不支持的备份格式')
    if not {'zqtrade.db','labeled_cases.csv'}.issubset(manifest.get('files',{})):
        raise ValueError('备份缺少数据库或标注文件')
    if any(relative not in manifest['files'] for relative in manifest.get('charts',{}).values()):
        raise ValueError('图表清单与文件清单不一致')
    for relative,expected in manifest['files'].items():
        path=(directory/relative).resolve()
        if not path.is_relative_to(directory) or not path.is_file():raise ValueError('备份文件缺失或路径无效')
        if digest(path)!=expected:raise ValueError(f'备份校验失败: {relative}')
    database=directory/'zqtrade.db'
    with closing(sqlite3.connect(f'{database.as_uri()}?mode=ro',uri=True)) as conn:
        if conn.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('数据库备份损坏')
        if conn.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('数据库关联不完整')
    return manifest


def create_backup(destination):
    destination=Path(destination).resolve()
    if destination.exists():raise ValueError('备份目录已存在，请使用新目录')
    if not config.DB_PATH.is_file():raise ValueError('数据库尚不存在')
    destination.mkdir(parents=True,mode=0o700)
    manifest={'schema_version':1,'created_at':datetime.now().isoformat(),'files':{},'charts':{},'missing_charts':[]}
    try:
        target=destination/'zqtrade.db'
        with closing(sqlite3.connect(f'{config.DB_PATH.as_uri()}?mode=ro',uri=True)) as source,closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
        from web.services.export import _write_labels_csv
        with closing(sqlite3.connect(target)) as conn:
            conn.execute('PRAGMA journal_mode=DELETE')
            conn.row_factory=sqlite3.Row
            _write_labels_csv(conn,destination/'labeled_cases.csv')
            tables=['stocks']
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='scan_results'").fetchone():tables.append('scan_results')
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_reviews'").fetchone():tables.append('release_reviews')
            rows=conn.execute(' UNION '.join('SELECT chart_path FROM '+table+' WHERE chart_path IS NOT NULL' for table in tables)).fetchall()
        for row in rows:
            source=Path(row['chart_path']).resolve()
            if not source.is_file():
                manifest['missing_charts'].append(str(source));continue
            if not source.is_relative_to(config.CHARTS_DIR.resolve()):
                raise ValueError('图表路径不在当前图表目录中')
            relative='charts/'+digest(source)[:16]+'_'+source.name
            target=destination/relative;target.parent.mkdir(exist_ok=True)
            shutil.copy2(source,target)
            manifest['charts'][row['chart_path']]=relative
        for path in destination.rglob('*'):
            if path.is_file():manifest['files'][path.relative_to(destination).as_posix()]=digest(path)
        (destination/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        verify_backup(destination)
        return manifest
    except Exception:
        # Preserve a partial backup for inspection; absence of a valid manifest makes restore reject it.
        raise


def restore_backup(source,destination):
    source=Path(source).resolve();destination=Path(destination).resolve()
    manifest=verify_backup(source)
    if destination.exists() and any(destination.iterdir()):raise ValueError('恢复目标必须是新目录或空目录，不能覆盖现有数据')
    destination.mkdir(parents=True,exist_ok=True,mode=0o700)
    chart_dir=destination/'charts';chart_dir.mkdir(exist_ok=True)
    database=destination/'zqtrade.db';shutil.copy2(source/'zqtrade.db',database)
    with closing(sqlite3.connect(database)) as conn:
        conn.row_factory=sqlite3.Row
        for old_path,relative in manifest['charts'].items():
            output=chart_dir/Path(relative).name;shutil.copy2(source/relative,output)
            conn.execute('UPDATE stocks SET chart_path=? WHERE chart_path=?',(str(output),old_path))
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='scan_results'").fetchone():
                conn.execute('UPDATE scan_results SET chart_path=? WHERE chart_path=?',(str(output),old_path))
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_reviews'").fetchone():
                conn.execute('UPDATE release_reviews SET chart_path=? WHERE chart_path=?',(str(output),old_path))
        conn.commit()
        from web.services.export import _write_labels_csv
        _write_labels_csv(conn,destination/'labeled_cases.csv')
        conn.execute("UPDATE projection_state SET synced_version=version WHERE name='labels_csv'")
        conn.commit()
    return database


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    create=commands.add_parser('create');create.add_argument('--output',type=Path)
    verify=commands.add_parser('verify');verify.add_argument('source',type=Path)
    restore=commands.add_parser('restore');restore.add_argument('source',type=Path);restore.add_argument('--target-data-dir',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.command=='create':
            destination=args.output or config.DATA_DIR/'backups'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            manifest=create_backup(destination)
            print(f'备份已验证: {destination}（{len(manifest["charts"])} 张图表，{len(manifest["missing_charts"])} 张缺失）')
        elif args.command=='verify':
            verify_backup(args.source);print('备份校验通过')
        else:
            print(f'已恢复到新目录: {restore_backup(args.source,args.target_data_dir)}')
    except (ValueError,OSError,sqlite3.Error,KeyError) as exc:
        parser.exit(1,f'{exc}\n')

if __name__=='__main__':main()
