"""Reset an existing officer password interactively."""
import getpass
from app import app, db
from werkzeug.security import generate_password_hash

def main():
    email=input("Officer email: ").strip().lower()
    password=getpass.getpass("New password (at least 12 characters): ")
    if len(password)<12 or password!=getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords must match and contain at least 12 characters.")
    with app.app_context():
        conn=db()
        row=conn.execute("SELECT id FROM users WHERE email=? AND admin=1",(email,)).fetchone()
        if not row: raise SystemExit("No matching officer account.")
        conn.execute("UPDATE users SET password=? WHERE id=?",(generate_password_hash(password),row["id"]))
        conn.commit()
    print("Officer password updated.")

if __name__=="__main__": main()
