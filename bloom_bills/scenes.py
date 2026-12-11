"""Registry mapping scene identifiers to their Scene classes."""

from .gameover import GameOverScene, ShelfScene
from .index import IndexScene
from .packs import PacksScene
from .records import RecordsScene
from .round import RoundScene
from .shop import ShopScene
from .summary import SummaryScene
from .title import TitleScene
from .victory import VictoryScene

SCENES = {
    "title": TitleScene,
    "index": IndexScene,
    "records": RecordsScene,
    "packs": PacksScene,
    "round": RoundScene,
    "summary": SummaryScene,
    "shop": ShopScene,
    "gameover": GameOverScene,
    "victory": VictoryScene,
    "shelf": ShelfScene,
}
