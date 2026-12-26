"""
Build an HTML page showing each character team: the cards already made and the ones still needed.

Reads every `<owner>_team.txt` in the repo root (lines like `ss -- black panther`, with a blank line
between hitters, starters and relievers) and matches each name against the saved character cards.

    .venv/bin/python -m mlb_showdown_bot.scripts.team_viewer           # build and open
    .venv/bin/python -m mlb_showdown_bot.scripts.team_viewer lewis     # just one team
"""
import argparse
import html
import os
import re
import webbrowser
from dataclasses import dataclass
from pathlib import Path

from .build_character_card import DEFAULT_OUTPUT_FOLDER, list_characters, load_state

REPO_ROOT = Path(__file__).resolve().parents[2]
CARDS_FOLDER = Path(DEFAULT_OUTPUT_FOLDER)
OUTPUT_PATH = CARDS_FOLDER.parent / "teams.html"

# Roster spellings that differ from the name printed on the card (both sides normalized).
ALIASES = {
    "jimmynuetron": "jimmyneutron",
    "rupenzel": "rapunzel",
    "dinospin": "spinthedino",
}

PAGE_STYLE = """
body { font-family: system-ui, sans-serif; background: #111827; color: #f9fafb; margin: 24px; }
h2 { margin: 32px 0 4px; }
.grid { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 16px; }
figure { margin: 0; width: 200px; }
figure img, .missing { width: 200px; aspect-ratio: 5 / 7; border-radius: 8px; box-sizing: border-box; }
figure img { object-fit: contain; }
.missing { display: flex; align-items: center; justify-content: center; text-align: center; padding: 12px;
           border: 2px dashed #f59e0b; color: #f59e0b; font-size: 20px; }
figcaption { margin-top: 6px; font-size: 14px; color: #9ca3af; }
"""


def normalize(name: str) -> str:
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return ALIASES.get(key, key)


@dataclass
class RosterSlot:
    position: str
    name: str
    image: Path | None

    def to_html(self) -> str:
        name = html.escape(self.name.title())
        if self.image:
            src = html.escape(Path(os.path.relpath(self.image, OUTPUT_PATH.parent)).as_posix())
            body = f'<a href="{src}"><img src="{src}" alt="{name}"></a>'
        else:
            body = f'<div class="missing">{name}<br>needs a card</div>'
        return f"<figure>{body}<figcaption>{html.escape(self.position.upper())} · {name}</figcaption></figure>"


@dataclass
class Team:
    owner: str
    groups: list[list[RosterSlot]]

    @classmethod
    def from_file(cls, path: Path, card_images: dict[str, Path]) -> "Team":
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
            groups[-1].append(RosterSlot(position.strip(), name, card_images.get(normalize(name))))
        return cls(owner=path.stem.removesuffix("_team").title(), groups=[g for g in groups if g])

    @property
    def slots(self) -> list[RosterSlot]:
        return [slot for group in self.groups for slot in group]

    @property
    def missing(self) -> list[RosterSlot]:
        return [slot for slot in self.slots if not slot.image]

    @property
    def summary(self) -> str:
        return f"{self.owner}: {len(self.slots) - len(self.missing)} of {len(self.slots)} cards made"

    def to_html(self) -> str:
        grids = "".join(f'<div class="grid">{"".join(s.to_html() for s in group)}</div>' for group in self.groups)
        return f"<h2>{html.escape(self.summary)}</h2>{grids}"


def find_card_images() -> dict[str, Path]:
    """Map normalized character name -> card image, using the saved sidecars."""
    images = {}
    for slug in list_characters(str(CARDS_FOLDER)):
        state = load_state(str(CARDS_FOLDER), slug)
        image = CARDS_FOLDER / f"{slug}.jpg"
        # A custom output filename marks a side render (test/variant), not the character's card.
        if image.exists() and not state.get("output_filename"):
            images[normalize(state["character_name"])] = image
    return images


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("owner", nargs="?", help="Only show this team, ex: 'lewis'")
    parser.add_argument("--no-open", action="store_true", help="Build the page without opening it")
    args = parser.parse_args()

    paths = sorted(REPO_ROOT.glob(f"{args.owner.lower() if args.owner else '*'}_team.txt"))
    if not paths:
        parser.error("No matching *_team.txt file in the repo root")
    # Lewis's team is being finished first.
    paths.sort(key=lambda p: p.stem != "lewis_team")

    card_images = find_card_images()
    teams = [Team.from_file(path, card_images) for path in paths]

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        f'<!DOCTYPE html><meta charset="utf-8"><title>Character teams</title><style>{PAGE_STYLE}</style>'
        + "".join(team.to_html() for team in teams)
    )

    for team in teams:
        print(team.summary)
        for slot in team.missing:
            print(f"  needs: {slot.position.upper():3} {slot.name}")
    print(f"Saved {OUTPUT_PATH}")

    if not args.no_open:
        webbrowser.open(OUTPUT_PATH.as_uri())


if __name__ == "__main__":
    main()
