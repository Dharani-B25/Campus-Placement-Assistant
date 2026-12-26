"""Copy the existing SQLite database into an empty MySQL 8 database.

Requires MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD and MYSQL_DATABASE.
The source file is opened read-only. No existing target tables are overwritten.
"""
import argparse
import sqlite3
from pathlib import Path
from enhancements import migrate
from mysql_compat import raw_connect

def quote(name):
    return "`"+name.replace("`","``")+"`"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",default=str(Path(__file__).with_name("placement.db")))
    args=parser.parse_args()
    source=sqlite3.connect(Path(args.source).resolve().as_uri()+"?mode=ro",uri=True)
    local=sqlite3.connect(":memory:")
    source.backup(local); source.close()
    migrate(local)
    tables=[r[0] for r in local.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    target=raw_connect()
    try:
        with target.cursor() as cur:
            cur.execute("SHOW TABLES")
            if cur.fetchall(): raise SystemExit("Target must be an empty database. Nothing was changed.")
            foreign=[]; indexes=[]
            for table in tables:
                info=local.execute("PRAGMA table_info("+quote(table)+")").fetchall()
                idx=local.execute("PRAGMA index_list("+quote(table)+")").fetchall()
                indexed=set()
                for entry in idx:
                    cols=[r[2] for r in local.execute("PRAGMA index_info("+quote(entry[1])+")")]
                    indexed.update(cols)
                    indexes.append((table,bool(entry[2]),cols))
                definitions=[]
                for _,name,typ,notnull,default,pk in info:
                    typ=typ.upper()
                    if "INT" in typ: mt="INT"
                    elif any(x in typ for x in ("REAL","FLOAT","DOUBLE")): mt="DOUBLE"
                    elif "BLOB" in typ: mt="LONGBLOB"
                    elif default=="CURRENT_TIMESTAMP": mt="DATETIME"
                    elif name in indexed: mt="VARCHAR(191)"
                    elif default is not None and default.startswith("'"): mt="VARCHAR(1024)"
                    else: mt="LONGTEXT"
                    d=quote(name)+" "+mt
                    if pk: d+=" PRIMARY KEY"+(" AUTO_INCREMENT" if name=="id" and mt=="INT" else "")
                    elif notnull: d+=" NOT NULL"
                    if default is not None: d+=" DEFAULT "+default
                    definitions.append(d)
                cur.execute("CREATE TABLE "+quote(table)+" ("+",".join(definitions)+") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
                for _,seq,parent,child,dest,*_ in local.execute("PRAGMA foreign_key_list("+quote(table)+")"):
                    foreign.append((table,child,parent,dest))
            for i,(table,unique,cols) in enumerate(indexes):
                if not cols or any(c is None for c in cols): continue
                cur.execute("CREATE "+("UNIQUE " if unique else "")+"INDEX "+quote("ix_migrated_"+str(i))+
                            " ON "+quote(table)+" ("+",".join(map(quote,cols))+")")
            for table in tables:
                rows=local.execute("SELECT * FROM "+quote(table)).fetchall()
                if rows:
                    cur.executemany("INSERT INTO "+quote(table)+" VALUES ("+",".join(["%s"]*len(rows[0]))+")",rows)
            target.commit()
            for i,(table,child,parent,dest) in enumerate(foreign):
                cur.execute("ALTER TABLE "+quote(table)+" ADD CONSTRAINT "+quote("fk_migrated_"+str(i))+
                    " FOREIGN KEY ("+quote(child)+") REFERENCES "+quote(parent)+" ("+quote(dest)+")")
            print("Copied",len(tables),"tables. Verify counts before switching the application.")
    finally:
        target.close(); local.close()

if __name__=="__main__": main()
