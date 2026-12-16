from dataclasses import dataclass, field

from PIL import Image

#: Every shop image is 3:4. These are the widths written for each photo (never upscaled beyond the source).
RATIO = (3, 4)
WIDTHS = (480, 828, 1080, 1440)


class ProviderUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Rule:
    """How a kind of product is framed. Clothing fills the frame; smaller things sit in it with room around them."""

    fit: str  # "cover" crops to 3:4; "contain" places the whole photo on a matching background
    padding: float = 0.0  # share of the frame left around the photo when contained
    anchor_y: float = 0.5  # where a cover crop centres vertically (0 top, 1 bottom)
    label: str = ""


RULES = {
    "clothing": Rule("cover", anchor_y=0.45, label="Clothing: fill the frame"),
    "shoes": Rule("contain", padding=0.10, label="Shoes: whole pair, room around"),
    "bags": Rule("contain", padding=0.08, label="Bags: whole bag, room around"),
    "watches": Rule("contain", padding=0.14, label="Watches: centred, generous margin"),
    "jewellery": Rule("contain", padding=0.14, label="Jewellery: centred, generous margin"),
    "accessories": Rule("contain", padding=0.12, label="Accessories: centred, room around"),
}


def rule_for(group: str) -> Rule:
    return RULES.get(group, RULES["accessories"])


@dataclass
class Output:
    files: dict[int, bytes]  # width -> WebP bytes
    metadata: dict = field(default_factory=dict)


class Provider:
    name = ""
    label = ""
    unavailable_reason = ""

    def available(self) -> bool:
        return True

    def process(self, im: Image.Image, rule: Rule) -> Output:  # pragma: no cover - interface
        raise NotImplementedError
