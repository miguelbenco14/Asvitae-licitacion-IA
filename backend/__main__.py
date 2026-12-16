import argparse
import http.client
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from backend import db, server
from collectors import import_feed


def backup(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb"):
        pass
    try:
        with db.connect(source) as origin, db.connect(target) as copy:
            origin.backup(copy)
    except Exception:
        target.unlink()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description="ASVITAE Licitaciones IA")
    parser.add_argument("--db", type=Path, default=db.DEFAULT_DB, help="Ruta de la base de datos")
    commands = parser.add_subparsers(dest="command", required=True)
    web = commands.add_parser("serve", help="Abrir el buscador local")
    web.add_argument("--port", type=int, default=8765)
    feed = commands.add_parser("import", help="Actualizar el feed oficial de PLACSP")
    scope = feed.add_mutually_exclusive_group()
    scope.add_argument("--pages", type=int, default=3, help="Máximo de páginas de Atom (1 a 60)")
    scope.add_argument("--sample", type=int, help="Primeras entradas de la página inicial (1 a 1000)")
    commands.add_parser("status", help="Mostrar estado de la base de datos e importación")
    copy = commands.add_parser("backup", help="Crear una copia SQLite sin sobrescribir archivos")
    copy.add_argument("target", type=Path)
    args = parser.parse_args(argv)
    if args.command == "import" and not 1 <= args.pages <= 60:
        parser.error("--pages debe estar entre 1 y 60")
    if args.command == "import" and args.sample is not None and not 1 <= args.sample <= 1000:
        parser.error("--sample debe estar entre 1 y 1000")
    if args.command == "serve" and not 1 <= args.port <= 65535:
        parser.error("--port debe estar entre 1 y 65535")
    try:
        db.initialize(args.db)
        if args.command == "serve":
            server.serve(args.db, args.port)
        elif args.command == "import":
            print(json.dumps(import_feed.run(args.db, args.pages, sample_size=args.sample), ensure_ascii=False))
        elif args.command == "backup":
            backup(args.db, args.target)
            print(f"Copia creada en {args.target}")
        elif args.command == "status":
            print(json.dumps(db.overview(args.db), indent=2, ensure_ascii=False))
    except KeyboardInterrupt:
        return 130
    except ZoneInfoNotFoundError:
        print("Instala tzdata en el entorno de este proyecto antes de importar.", file=sys.stderr)
        return 1
    except (OSError, EOFError, http.client.HTTPException, sqlite3.Error, ValueError, ET.ParseError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
