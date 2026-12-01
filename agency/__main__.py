import argparse
import logging
from pathlib import Path
import time

from .config import Config
from .db import Store
from .distribution import metrics_job, publication_job, report_job, tick
from .jobs import run_once
from .production import script_job
from .render import render_job


def handlers():
    from .postiz import draft_job
    return {"script": script_job, "render": render_job, "publication": publication_job,
            "metrics": metrics_job, "report": report_job, "postiz_draft": draft_job}


def main():
    parser = argparse.ArgumentParser(description="Yapay Zekâ Destekli Medya Ajansı")
    commands = parser.add_subparsers(dest="command", required=True)
    web = commands.add_parser("web", help="Yerel yönetim arayüzünü başlat")
    web.add_argument("--port", type=int, default=8000)
    worker = commands.add_parser("worker", help="Kayıtlı iş akışı görevlerini çalıştır")
    worker.add_argument("--once", action="store_true")
    demo = commands.add_parser("demo", help="Yalıtılmış, çevrimdışı bir örnek oluştur")
    demo.add_argument("--output", type=Path, default=Path("data/demo"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.command == "demo":
        from .demo import generate_demo
        output, video = generate_demo(args.output.resolve(), handlers())
        print(f"{output} | {video['seconds']} s | {video['encoder']}")
        return
    config = Config.from_env()
    store = Store(config)
    if args.command == "web":
        from .web import create_app
        create_app(store).run(host="127.0.0.1", port=args.port)
    else:
        registry = handlers()
        next_tick = 0.0
        try:
            while True:
                if time.monotonic() >= next_tick:
                    tick(store)
                    next_tick = time.monotonic() + 30
                worked = run_once(store, registry)
                if args.once:
                    break
                if not worked:
                    time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
