import argparse
from pathlib import Path
from threading import Event, Thread

from .store import Store, StudioError, enqueue, import_topics
from .worker import run_once, work


def main():
    parser = argparse.ArgumentParser(description="Yerel AI Video Stüdyosu")
    commands = parser.add_subparsers(dest="command", required=True)
    web = commands.add_parser("web", help="Türkçe yerel stüdyo")
    web.add_argument("--port", type=int, default=8000)
    web.add_argument("--no-worker", action="store_true")
    worker = commands.add_parser("worker", help="Video kuyruğunu işle")
    worker.add_argument("--once", action="store_true")
    load = commands.add_parser("import", help="JSON konularını SQLite'a ekle")
    load.add_argument("file", type=Path)
    batch = commands.add_parser("batch", help="İçe aktarma kimliklerini üretime al")
    batch.add_argument("ids", nargs="+")
    args = parser.parse_args()
    store = Store()
    try:
        if args.command == "web":
            from .studio_web import create_app
            stop = Event()
            if not args.no_worker:
                Thread(target=work, args=(store, stop), daemon=True).start()
            try:
                create_app(store).run(host="127.0.0.1", port=args.port, use_reloader=False)
            finally:
                stop.set()
        elif args.command == "worker":
            run_once(store) if args.once else work(store)
        elif args.command == "import":
            with args.file.open("rb") as stream, store.connection(write=True) as db:
                print(import_topics(db, stream.read(4_000_001)))
        elif args.command == "batch":
            with store.connection(write=True) as db:
                ids = []
                for key in args.ids:
                    row = db.execute("SELECT id FROM studio_topics WHERE identity=?", (f"json:{key}",)).fetchone()
                    if not row:
                        raise StudioError(f"Konu bulunamadı: {key}")
                    ids.append(row["id"])
                print(enqueue(db, ids))
    except (StudioError, OSError) as exc:
        parser.exit(2, f"{exc}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
