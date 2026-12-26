"""Small DB-API adapter for the application's parameterized SQLite queries."""
import os
import re
import sqlite3

class Row(dict):
    def __getitem__(self,key):
        if isinstance(key,int): return list(self.values())[key]
        return super().__getitem__(key)

class Result:
    def __init__(self,cursor):
        self.lastrowid=cursor.lastrowid
        self.rowcount=cursor.rowcount
        self.rows=[Row(zip((c[0] for c in cursor.description),r)) for r in cursor.fetchall()] if cursor.description else []
        self.pos=0
        cursor.close()
    def fetchone(self):
        if self.pos>=len(self.rows): return None
        r=self.rows[self.pos]; self.pos+=1; return r
    def fetchall(self):
        r=self.rows[self.pos:]; self.pos=len(self.rows); return r
    def __iter__(self): return iter(self.fetchall())

def raw_connect():
    import pymysql
    return pymysql.connect(host=os.environ["MYSQL_HOST"],port=int(os.environ.get("MYSQL_PORT","3306")),
        user=os.environ["MYSQL_USER"],password=os.environ.get("MYSQL_PASSWORD",""),
        database=os.environ["MYSQL_DATABASE"],charset="utf8mb4",autocommit=False,
        connect_timeout=10)

class Connection:
    def __init__(self): self.raw=raw_connect()
    def execute(self,sql,args=()):
        import pymysql
        sql=sql.replace("date('now','localtime')","CURDATE()")
        sql=re.sub(r"INSERT\s+OR\s+IGNORE\s+INTO","INSERT IGNORE INTO",sql,flags=re.I)
        sql=re.sub(r"INSERT\s+OR\s+REPLACE\s+INTO","REPLACE INTO",sql,flags=re.I)
        sql=sql.replace("?","%s")
        cur=self.raw.cursor()
        try:
            cur.execute(sql,args)
            return Result(cur)
        except pymysql.err.IntegrityError as e:
            cur.close()
            raise sqlite3.IntegrityError(str(e)) from e
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self): self.raw.close()

def connect(): return Connection()
