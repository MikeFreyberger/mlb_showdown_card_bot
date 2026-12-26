"""
CLI for printing the fictional character cards made with `build_character_card.py`, and for keeping
track of which ones have already been printed.

Commands:
  status   List every card, and whether it's been printed yet.
  picker   Build a browsable web page of every card (tap to pick up to nine, copies a list of names).
  sheet    Lay cards out nine to a page, at real card size, as a PDF ready for a print shop.
  printed  Record cards as printed. Run this only once the physical prints came out well.

Every card in the `character_cards` output folder is picked up automatically. What's been printed is
saved in `character_print_log.json`, which is committed so it carries over between sessions.

EX:
  python mlb_showdown_bot/scripts/print_character_cards.py sheet --cards "Hulk, Toothless, Aslan"
  python mlb_showdown_bot/scripts/print_character_cards.py printed --cards "Hulk, Toothless, Aslan"

Only needs Pillow. It deliberately doesn't import `build_character_card`, which would pull in the
whole card generation stack.
"""

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SCRIPTS_FOLDER = Path(__file__).resolve().parent
CARDS_FOLDER = SCRIPTS_FOLDER / "output" / "character_cards"
PRINT_FOLDER = SCRIPTS_FOLDER / "output" / "print"  # GITIGNORED
PRINT_LOG_PATH = SCRIPTS_FOLDER / "character_print_log.json"
PICKER_TEMPLATE_PATH = SCRIPTS_FOLDER / "templates" / "character_card_picker.html"


def normalize_name(name: str) -> str:
    """Loose key so 'Mr. Incredible', 'mr incredible' and 'Mr_Incredible' all match."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


@dataclass
class CharacterCard:
    name: str
    number: int
    set_number: str
    based_on: str
    image_path: Path
    printed_on: list[str] = field(default_factory=list)


class CardLibrary:
    """Every character card on disk, joined with the log of what's been printed."""

    def __init__(self, cards_folder: Path = CARDS_FOLDER, log_path: Path = PRINT_LOG_PATH) -> None:
        self.log_path = log_path
        self.runs: list[dict] = json.loads(log_path.read_text())["runs"] if log_path.exists() else []
        self.cards = sorted((self._load(p) for p in cards_folder.glob("*.json")), key=lambda c: (c.number, c.name))

    def _load(self, sidecar_path: Path) -> CharacterCard:
        state = json.loads(sidecar_path.read_text())
        image_path = sidecar_path.with_suffix(".jpg")
        if not image_path.exists():
            raise ValueError(f"{sidecar_path.name} has no matching image ({image_path.name})")
        name = state["character_name"]
        set_number = state.get("set_number") or ""
        number = re.match(r"\d+", set_number)
        return CharacterCard(
            name=name,
            number=int(number.group()) if number else sys.maxsize,  # UNNUMBERED CARDS GO LAST
            set_number=set_number,
            based_on=f"{state['base_name']}, {state['base_year']}",
            image_path=image_path,
            printed_on=[r["date"] for r in self.runs if normalize_name(name) in map(normalize_name, r["cards"])],
        )

    @property
    def unprinted(self) -> list[CharacterCard]:
        return [c for c in self.cards if not c.printed_on]

    def find(self, names: str) -> list[CharacterCard]:
        """Look up a comma separated list of names, keeping the order given."""
        by_name = {normalize_name(c.name): c for c in self.cards}
        requested = [n.strip() for n in names.split(",") if n.strip()]
        missing = [n for n in requested if normalize_name(n) not in by_name]
        if missing or not requested:
            raise ValueError(f"No card found for: {', '.join(missing) or '(empty list)'}. Run `status` to see every card.")
        return [by_name[normalize_name(n)] for n in requested]

    def record_printed(self, cards: list[CharacterCard], printed_on: str) -> None:
        self.runs.append({"date": printed_on, "cards": [c.name for c in cards]})
        self.log_path.write_text(json.dumps({"runs": self.runs}, indent=2) + "\n")


@dataclass
class PrintSheet:
    """A 3x3 grid of 2.5 x 3.5 in cards, centered on a portrait page with cut marks in the margins.

    The page resolution is derived from the card images, so their pixels are placed 1:1 and never
    resampled. The images are a hair wider than 2.5 x 3.5, so ~0.003in is trimmed off each side.
    """
    page_size: tuple[float, float]

    COLS = 3
    ROWS = 3
    CARD_WIDTH = 2.5
    CARD_HEIGHT = 3.5
    PER_PAGE = COLS * ROWS

    def save(self, cards: list[CharacterCard], path: Path) -> int:
        """Write the PDF and return its page count."""
        with Image.open(cards[0].image_path) as first:
            self.card_px_height = first.height
        self.dpi = self.card_px_height / self.CARD_HEIGHT
        self.card_px_width = round(self.CARD_WIDTH * self.dpi)
        pages = [self._page(cards[i:i + self.PER_PAGE]) for i in range(0, len(cards), self.PER_PAGE)]
        path.parent.mkdir(parents=True, exist_ok=True)
        pages[0].save(path, "PDF", resolution=self.dpi, save_all=True, append_images=pages[1:], quality=95)
        return len(pages)

    def _page(self, cards: list[CharacterCard]) -> Image.Image:
        page = Image.new("RGB", tuple(round(side * self.dpi) for side in self.page_size), "white")
        left = (page.width - self.COLS * self.card_px_width) // 2
        top = (page.height - self.ROWS * self.card_px_height) // 2
        for i, card in enumerate(cards):
            row, col = divmod(i, self.COLS)
            position = (left + col * self.card_px_width, top + row * self.card_px_height)
            page.paste(self._card_image(card), position)
        self._draw_margins(page, left, top)
        return page

    def _card_image(self, card: CharacterCard) -> Image.Image:
        image = Image.open(card.image_path).convert("RGB")
        if image.height != self.card_px_height:
            image = image.resize((round(image.width * self.card_px_height / image.height), self.card_px_height), Image.LANCZOS)
        trim = (image.width - self.card_px_width) // 2
        return image.crop((trim, 0, trim + self.card_px_width, self.card_px_height))

    def _draw_margins(self, page: Image.Image, left: int, top: int) -> None:
        draw = ImageDraw.Draw(page)
        gap, length, stroke = round(0.04 * self.dpi), round(0.2 * self.dpi), max(1, round(self.dpi / 144))
        right, bottom = page.width - left, page.height - top
        for col in range(self.COLS + 1):
            x = left + col * self.card_px_width
            draw.line((x, top - length, x, top - gap), "black", stroke)
            draw.line((x, bottom + gap, x, bottom + length), "black", stroke)
        for row in range(self.ROWS + 1):
            y = top + row * self.card_px_height
            draw.line((left - length, y, left - gap, y), "black", stroke)
            draw.line((right + gap, y, right + length, y), "black", stroke)

        # SCALE REMINDER RUNS UP THE LEFT MARGIN, WHERE THERE'S ROOM ON EVERY PAPER SIZE
        text = "Print at 100% / actual size. Each card should measure 2.5 x 3.5 in."
        font = ImageFont.load_default(size=round(0.1 * self.dpi))
        label = Image.new("RGB", (round(font.getlength(text)), round(0.14 * self.dpi)), "white")
        ImageDraw.Draw(label).text((0, 0), text, "black", font)
        label = label.rotate(90, expand=True)
        # CENTERED ON THE MIDDLE CARD, CLEAR OF THE CUT MARKS ABOVE AND BELOW IT
        page.paste(label, (left - round(0.2 * self.dpi), (page.height - label.height) // 2))


PAPER_SIZES = {
    "letter": (8.5, 11),
    "tabloid": (11, 17),  # MUCH WIDER MARGINS, FOR SHOPS THAT WON'T PRINT CLOSE TO THE EDGE
}


class CardPicker:
    """Static web page for browsing the cards. Works opened from disk or published as an artifact."""

    IMAGE_WIDTH = 860

    def __init__(self, library: CardLibrary) -> None:
        self.library = library

    def save(self, folder: Path) -> Path:
        shutil.rmtree(folder / "cards", ignore_errors=True)
        (folder / "cards").mkdir(parents=True)
        for card in self.library.cards:
            image = Image.open(card.image_path).convert("RGB")
            image.thumbnail((self.IMAGE_WIDTH, image.height), Image.LANCZOS)
            image.save(folder / "cards" / card.image_path.name, quality=84, optimize=True)

        cards = [
            {"name": c.name, "number": c.set_number, "basedOn": c.based_on, "image": f"cards/{c.image_path.name}", "printed": c.printed_on}
            for c in self.library.cards
        ]
        data = json.dumps(cards).replace("<", "\\u003c")
        index_path = folder / "index.html"
        index_path.write_text(PICKER_TEMPLATE_PATH.read_text().replace("__CARDS__", data))
        return index_path


def print_status(library: CardLibrary) -> None:
    for card in library.cards:
        status = f"printed {', '.join(card.printed_on)}" if card.printed_on else "NOT PRINTED"
        print(f"{card.set_number:>6}  {card.name:<20} {status}")
    print(f"\n{len(library.cards) - len(library.unprinted)} of {len(library.cards)} printed, {len(library.unprinted)} to go")


def main() -> None:
    parser = argparse.ArgumentParser(description="Print character cards, and track which are done.")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="List every card and whether it's been printed")

    picker = commands.add_parser("picker", help="Build the card picker web page")
    picker.add_argument("--output-folder", type=Path, default=PRINT_FOLDER / "picker")

    sheet = commands.add_parser("sheet", help="Build a print-ready PDF, nine cards to a page")
    which = sheet.add_mutually_exclusive_group(required=True)
    which.add_argument("--cards", help="Comma separated names, in the order they should appear. Repeat a name for extra copies.")
    which.add_argument("--unprinted", action="store_true", help="Every card that hasn't been printed yet")
    sheet.add_argument("--paper", choices=PAPER_SIZES, default="letter")
    sheet.add_argument("--output", type=Path, default=PRINT_FOLDER / "card_sheet.pdf")

    printed = commands.add_parser("printed", help="Record cards as printed")
    printed.add_argument("--cards", required=True, help="Comma separated names")
    printed.add_argument("--date", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD (default: today)")

    args = parser.parse_args()

    try:
        library = CardLibrary()
        if args.command == "status":
            print_status(library)
        elif args.command == "picker":
            print(f"Open {CardPicker(library).save(args.output_folder)}")
        elif args.command == "sheet":
            cards = library.unprinted if args.unprinted else library.find(args.cards)
            if not cards:
                raise ValueError("Every card has already been printed")
            page_count = PrintSheet(PAPER_SIZES[args.paper]).save(cards, args.output)
            print(f"{len(cards)} cards on {page_count} page(s): {args.output}")
            if empty := -len(cards) % PrintSheet.PER_PAGE:
                print(f"{empty} empty spot(s) on the last page")
        elif args.command == "printed":
            library.record_printed(library.find(args.cards), args.date.isoformat())
            print_status(CardLibrary())
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
