"""Editable presentation tags backed by immutable universe membership evidence."""
import uuid
from datetime import datetime


def sync(conn):
    from web.services.index_universe import INDEXES,current_id
    from web.services.proxy_universe import ID
    conn.execute('CREATE TABLE IF NOT EXISTS universe_source_tags(source_key TEXT PRIMARY KEY,tag_id TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS universe_source_tag_seeds(source_key TEXT NOT NULL,stock_id TEXT NOT NULL,PRIMARY KEY(source_key,stock_id))')
    groups={}
    ident=current_id(conn)
    if ident:
        for code,info in INDEXES.items():
            ids=[r[0] for r in conn.execute('SELECT stock_id FROM universe_index_memberships WHERE import_id=? AND index_code=?',(ident,code))]
            if ids:groups[code]=(info[0],ids)
    ids=[r[0] for r in conn.execute('SELECT p.stock_id FROM universe_proxy_memberships p JOIN universe_proxy_imports i ON i.universe_id=p.universe_id WHERE i.active=1 AND p.universe_id=?',(ID,))]
    if ids:groups[ID]=('标普500（IVV持仓待核）',ids)
    for key,(name,ids) in groups.items():
        row=conn.execute('SELECT tag_id FROM universe_source_tags WHERE source_key=?',(key,)).fetchone()
        if row:continue  # A deleted tag stays deleted; renaming never recreates the old name.
        tag=conn.execute('SELECT id FROM tags WHERE name=?',(name,)).fetchone()
        tid=tag[0] if tag else str(uuid.uuid4())
        if not tag:conn.execute('INSERT INTO tags(id,name,created_at) VALUES(?,?,?)',(tid,name,datetime.now().isoformat()))
        conn.execute('INSERT INTO universe_source_tags VALUES(?,?)',(key,tid))
    for row in conn.execute('SELECT source_key,tag_id FROM universe_source_tags').fetchall():
        key,tid=row
        if not tid:continue
        if not conn.execute('SELECT 1 FROM tags WHERE id=?',(tid,)).fetchone():
            conn.execute('UPDATE universe_source_tags SET tag_id=NULL WHERE source_key=?',(key,));continue
        for sid in groups.get(key,('',[]))[1]:
            if conn.execute('SELECT 1 FROM universe_source_tag_seeds WHERE source_key=? AND stock_id=?',(key,sid)).fetchone():continue
            conn.execute('INSERT OR IGNORE INTO stock_tags(stock_id,tag_id) VALUES(?,?)',(sid,tid))
            conn.execute('INSERT INTO universe_source_tag_seeds VALUES(?,?)',(key,sid))


def ids_for_stock(conn,sid):
    return [r[0] for r in conn.execute('SELECT st.tag_id FROM stock_tags st JOIN universe_source_tags u ON u.tag_id=st.tag_id WHERE st.stock_id=?',(sid,))]


def labels(conn,keys):
    return {r['source_key']:r['name'] for r in conn.execute('SELECT u.source_key,t.name FROM universe_source_tags u JOIN tags t ON t.id=u.tag_id') if r['source_key'] in keys}
