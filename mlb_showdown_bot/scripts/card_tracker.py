"""
Local web app for the character cards: team rosters, every card made, and what's been printed.

Pick cards to build a print PDF, then mark them printed once the physical prints look good (saved to
`character_print_log.json` - commit it to keep it). Refresh the page to pick up new cards.

Rosters are the `<owner>_team.txt` files in the repo root: lines like `ss -- black panther`, with a
blank line between the lineup, the starters and the relievers.

    .venv/bin/python -m mlb_showdown_bot.scripts.card_tracker
"""
import argparse
import threading
import webbrowser
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from .print_character_cards import (
    CARDS_FOLDER, PAPER_SIZES, PRINT_FOLDER, PRINT_LOG_PATH, CardLibrary, PrintSheet, normalize_name,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PAGE_PATH = Path(__file__).resolve().parent / "templates" / "card_tracker.html"
FIRST_TEAM = "lewis"  # BEING FINISHED FIRST

# Roster spellings that differ from the name printed on the card (both sides normalized).
ALIASES = {
    "jimmynuetron": "jimmyneutron",
    "rupenzel": "rapunzel",
    "dinospin": "spinthedino",
}


@dataclass
class RosterSlot:
    position: str
    name: str
    card: str | None  # NAME ON THE MATCHING CARD, NONE IF IT STILL NEEDS ONE


@dataclass
class Team:
    owner: str
    groups: list[list[RosterSlot]]

    @classmethod
    def from_file(cls, path: Path, card_names: dict[str, str]) -> "Team":
        """`card_names` maps a normalized name to the name on the card."""
        groups: list[list[RosterSlot]] = [[]]
        for line in path.read_text().splitlines():
            if not line.strip():
                groups.append([])
                continue
            position, separator, name = line.partition("--")
            if not separator:
                print(f"Skipping line in {path.name} (expected 'pos -- name'): {line}")
                continue
            name = name.strip()
            key = normalize_name(name)
            groups[-1].append(RosterSlot(position.strip().upper(), name, card_names.get(ALIASES.get(key, key))))
        return cls(owner=path.stem.removesuffix("_team").title(), groups=[g for g in groups if g])

    @classmethod
    def load_all(cls, folder: Path, card_names: dict[str, str]) -> list["Team"]:
        paths = sorted(folder.glob("*_team.txt"), key=lambda p: (p.stem != f"{FIRST_TEAM}_team", p.stem))
        return [cls.from_file(path, card_names) for path in paths]


def create_app(log_path: Path = PRINT_LOG_PATH) -> Flask:
    app = Flask(__name__, static_folder=None)

    # FILES ARE RE-READ ON EVERY REQUEST, SO NEW CARDS AND ROSTER EDITS SHOW UP ON REFRESH
    def library() -> CardLibrary:
        return CardLibrary(log_path=log_path)

    def requested_cards(cards: CardLibrary) -> list:
        # get_json REJECTS NON-JSON BODIES, SO ANOTHER WEBSITE CAN'T POST A PLAIN FORM HERE
        names = (request.get_json() or {}).get("names") or []
        try:
            return cards.find(",".join(names))
        except ValueError as e:
            abort(400, description=str(e))

    @app.get("/")
    def page():
        return send_file(PAGE_PATH)

    @app.get("/api/state")
    def state():
        cards = library().cards
        teams = Team.load_all(REPO_ROOT, {normalize_name(c.name): c.name for c in cards})
        return jsonify(
            teams=[asdict(team) for team in teams],
            cards=[
                {
                    "name": c.name,
                    "number": c.set_number,
                    "basedOn": c.based_on,
                    "printed": c.printed_on,
                    # THE MODIFIED TIME BUSTS THE BROWSER CACHE WHEN A CARD IS RE-RENDERED
                    "image": f"/cards/{c.image_path.name}?v={int(c.image_path.stat().st_mtime)}",
                }
                for c in cards
            ],
        )

    @app.get("/cards/<filename>")
    def card_image(filename: str):
        return send_from_directory(CARDS_FOLDER, filename)

    @app.post("/api/sheet")
    def sheet():
        cards = requested_cards(library())
        paper = request.get_json().get("paper", "letter")
        if paper not in PAPER_SIZES:
            abort(400, description=f"Unknown paper size: {paper}")
        path = PRINT_FOLDER / "card_sheet.pdf"
        PrintSheet(PAPER_SIZES[paper]).save(cards, path)
        return send_file(path, mimetype="application/pdf", max_age=0)

    @app.post("/api/printed")
    def printed():
        cards = library()
        cards.record_printed(requested_cards(cards), date.today().isoformat())
        return jsonify(ok=True)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8777)
    parser.add_argument("--no-open", action="store_true", help="Don't open the browser")
    args = parser.parse_args()

    url = f"http://127.0.0.1:{args.port}"
    if not args.no_open:
        threading.Timer(1, webbrowser.open, [url]).start()
    print(f"Card tracker: {url}  (Ctrl+C to stop)")
    create_app().run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
