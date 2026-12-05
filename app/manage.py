import argparse
import getpass
import os
from datetime import date
from pathlib import Path
from pprint import pprint

from .store import encode, init, session
from .ingest import ingest
from .forecasting import train, forecast, evaluate

def main():
    parser=argparse.ArgumentParser(description="Начальная настройка и фоновые задания ИС")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    user=sub.add_parser("user")
    user.add_argument("login")
    user.add_argument("role",choices=["specialist","admin"])
    task=sub.add_parser("run")
    task.add_argument("action",choices=["import","train","forecast","score"])
    task.add_argument("value",help="Путь к файлу, дата YYYY-MM-DD либо ID прогноза")
    task.add_argument("--meter",default="M01")
    task.add_argument("--actor",required=True,help="Существующая служебная учётная запись")
    args=parser.parse_args()
    if args.command=="init":
        init()
    elif args.command=="user":
        password=os.getenv("INITIAL_PASSWORD") or getpass.getpass("Пароль: ")
        if len(password)<10:
            parser.error("Введите пароль длиной от 10 символов.")
        with session() as db:
            db.execute("INSERT INTO app_user VALUES (?,?,?) ON CONFLICT(login) DO UPDATE SET secret=excluded.secret, role=excluded.role",
                       (args.login,encode(password),args.role))
            db.audit(args.login,"account.configured","local administrator")
    elif args.action=="import":
        file=Path(args.value)
        pprint(ingest(args.actor,file.name,file.read_bytes()))
    elif args.action=="score":
        pprint(evaluate(args.actor,args.value))
    else:
        fn=train if args.action=="train" else forecast
        pprint(fn(args.actor,args.meter,date.fromisoformat(args.value)))

if __name__=="__main__":
    main()
