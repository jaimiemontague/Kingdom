"""Room conversations and small tabletop games. Hosts never take a visitor slot."""
from __future__ import annotations

from dataclasses import dataclass

from game.sim.determinism import get_rng


@dataclass(frozen=True)
class Host:
    portrait: int
    name: str
    trade: str
    greeting: str
    question: str
    reply: str
    follow_up: str
    ending: str
    pastime: str
    # Each stage gives the clue, the solution, and two plausible alternatives.
    stages: tuple[tuple[str, str, str, str], ...] = ()
    victory: str = ""
    game: str = "quiz"


BEERS = (
    ("Ploughman's Small Beer", "Light barley, fresh bread", "A little malt and a clean finish. A haymaker's breakfast, according to my father."),
    ("Heather Gruit", "Heather tips, sweet gale", "First honey, then a little bite of herbs. Smells like the moor after rain."),
    ("Hearth Brown Ale", "Toasted malt, hazelnut", "There's the toast. Wait a moment and you'll taste the burnt edge of the crust."),
    ("Juniper Farmhouse Ale", "Rye, juniper boughs", "Sharp as resin on the nose, all warm rye on the tongue. Mind the twig."),
    ("Abbey Strong Ale", "Dark malt, dried plum", "Plum and a little treacle. Best taken sitting down. You're in the right place."),
)

HOSTS = {
    "inn": Host(0, "Bram", "Barkeep", "Pull up a stool. Five casks on tap, and the dice are warm.",
                "What's good tonight?", "The Hearth Brown. I burnt the malt once and the regulars made me do it again.",
                "What was the first batch called?", "Smoke Damage. Didn't look quite right on the sign.", "Tavern dice", game="dice"),
    "castle": Host(1, "Maud", "High steward", "The crown may rest. The petitions never do.",
                   "Why two inkwells?", "Black for laws. Red for apologies. We go through more red.",
                   "Your last apology?", "I taxed every roof. The beekeepers sent me a hive.", "Hold court", (
                       ("The miller gets half of twelve loaves. The baker gets four. How many go to the crown?", "Two", "Four", "Six"),
                       ("The baker wants one of our two loaves back. Which decree leaves us an equal share?", "Split the pair", "Keep both", "Give both away"),
                   ), "A rare verdict. Nobody has thrown a loaf."),
    "blacksmith": Host(2, "Orin", "Master smith", "See the sparks? That's the steel telling me when to stop.",
                       "Who made your hammer?", "I did. My first master made me forge all my own tools.",
                       "With what hammer?", "Exactly. I spent a week working up the nerve to ask.", "Forge a blade",
                       victory="That's a fine edge. Stamp your mark beside mine.", game="forge"),
    "marketplace": Host(3, "Zahra", "Market keeper", "Look as long as you like. Haggling costs a smile.",
                        "What's your best bargain?", "Bought a locked chest for a copper. Sold it for twenty.",
                        "What was inside?", "The key. I heard it rattling. The buyer collects puzzles.", "Bargain hunt", (
                            ("You need six apples. Which lot gives the lowest price per apple?", "Three for 5g", "Two for 4g", "Six for 11g"),
                            ("Two lots at 5g each. Pay me 15g and take a 2g rebate. What's your change including the rebate?", "7 gold", "5 gold", "3 gold"),
                        ), "Count it again if you like. I think you've got the trade."),
    "warrior_guild": Host(4, "Holt", "Drillmaster", "Wooden swords on the left. Dentists on the right.",
                          "Where did you get that scar?", "A duel with a fierce opponent. Split my brow clean open.",
                          "Did you win?", "I had the low doorway raised. Call it a draw.", "Shield drill", (
                              ("Your shield covers one side. My blade swings at your left shoulder. Cover it!", "Guard left", "Guard right", "Sweep low"),
                              ("I overreach. Your shield has caught my blade. Take the opening without letting go.", "Shield bash", "Drop your shield", "Turn your back"),
                          ), "Solid footing. I felt that one in my boots."),
    "ranger_guild": Host(5, "Nell", "Fletcher", "A quiet bow and a loud kettle. That's a good morning.",
                         "Why the blue feathers?", "Easier to spot in the grass. I used green until I spent a whole summer looking for one arrow.",
                         "Ever find it?", "A wren did. Best roof beam in the hedge.", "Wind shot", (
                             ("One flag streams right. The wind will carry your arrow one ring. Where do you aim?", "One ring left", "Dead centre", "One ring right"),
                             ("Two flags point left. Each adds one ring of drift. Pick your mark.", "Two rings right", "Two rings left", "One ring right"),
                         ), "Two arrows in the same hole. Keep the feather."),
    "rogue_guild": Host(6, "Kit", "Locksmith", "Empty your pockets. Just checking my work.",
                        "Is anything safe here?", "The strongbox. It has three locks and only I know where the keys are.",
                        "Where are they?", "You tell me. You had them when you walked in.", "Pick a lock", (
                            ("Three keys. The right one is neither iron nor the colour of the moon.", "Brass", "Silver", "Iron"),
                            ("Now turn the dial. Start at 3, add 5, then go back two clicks.", "6", "8", "4"),
                        ), "Click. You can keep the lock. I have your purse."),
    "wizard_guild": Host(7, "Vesper", "Runesmith", "If the book bites, close it gently. It's teething.",
                         "What are you studying?", "An antidote for invisibility. My apprentice spilled a bottle on the cat.",
                         "How do you find the cat?", "A saucer of milk. You can see the whiskers for a moment.", "Rune memory",
                         victory="A perfect spell. Even the book is purring.", game="memory"),
    "temple": Host(8, "Elowen", "Keeper of roots", "Leave your boots at the door. The moss is new.",
                   "Why plant an oak indoors?", "The oak was here first. We built the walls around it.",
                   "And when it grows?", "I have a standing arrangement with the carpenter.", "Tend a seed", (
                       ("The acorn has split. A pale root is peeking out. Which way do you plant it?", "Root down", "Root up", "Leave it on stone"),
                       ("The soil is dry, the shoot is tender. How will you water it?", "A gentle drizzle", "Flood the pot", "Wait for winter"),
                   ), "A green shoot curls around your finger. You've made a friend."),
    "guardhouse": Host(9, "Bran", "Watch captain", "Have a turn at the signal bell. Kindly start with the small one.",
                       "What's the strangest alarm?", "Two spears in the fog, marching straight at the gate.",
                       "Did they surrender?", "A stag. He ate the flowers and left.", "Signal bells", (
                           ("One bell means all clear, two mean visitors, three mean danger. A friendly cart approaches.", "Ring twice", "Ring once", "Ring three times"),
                           ("The cart passes. The road is empty. Finish the watch.", "Ring once", "Ring twice", "Ring three times"),
                       ), "Clear and steady. I'd trust you with the big bell."),
    "herald_post": Host(10, "Pip", "Royal herald", "A fine day for a proclamation. I've been warming up since dawn.",
                        "Do you ever lose your voice?", "Once. I had to proclaim the spring fair with a chalkboard.",
                        "Did anyone come?", "Everyone. They'd never heard me so quiet.", "Finish the verse", (
                            ("Find the rhyme. 'Upon the wall, by candlelight, a watchman walks the ...'", "night", "road", "rampart"),
                            ("'And when the dawn begins to break, the baker brings a honey ...'", "cake", "loaf", "bun"),
                        ), "By royal decree, you shall take the second verse."),
    "trading_post": Host(11, "Idris", "Caravan master", "Tie a good knot and you'll only load the cart once.",
                         "What's your strangest cargo?", "A dozen geese. Promised the buyer they'd arrive without a feather out of place.",
                         "How did you manage?", "Walked behind them. They knew the way.", "Pack a cart", (
                             ("A cart holds 12 stone. There's a 7-stone chest aboard. Which sack fills it exactly?", "5 stone", "6 stone", "4 stone"),
                             ("Your pack mule carries half a cartload. How many 2-stone sacks can it carry?", "Three", "Two", "Four"),
                         ), "A balanced load and room on the seat for you."),
    "food_stand": Host(12, "Bess", "Cook", "Mind the pot. That stew's been bubbling longer than I've been married.",
                       "What's in the stew?", "Onions, mushrooms, a pinch of salt and a secret.",
                       "The secret?", "A second pinch of salt. Don't tell my sister.", "Cook a feast", (
                           ("A guest wants something meatless from the forest. Pick a filling.", "Mushrooms", "Rabbit", "Venison"),
                           ("The pie is golden and the guests are waiting. What keeps the crust crisp?", "Cool on a rack", "Wrap in wet cloth", "Pour broth on top"),
                       ), "A clean plate. That's the only review I trust."),
    "farm": Host(13, "Will", "Farmer", "If a goose asks, you haven't seen me.",
                 "Why hide from a goose?", "She's decided my straw hat is a fine place for a nest.",
                 "Why wear it then?", "I'm six feet tall. Safest eggs in the county.", "Sort the flock", (
                     ("Four heads and twelve legs in the pen. Just hens and sheep. How many sheep?", "Two", "Three", "One"),
                     ("One sheep leaves and two hens arrive. How many legs now?", "Twelve", "Ten", "Fourteen"),
                 ), "All accounted for. Even the one hiding behind me."),
    "house": Host(14, "Ada", "Storyteller", "Warm your hands. I know a story with three different endings.",
                  "Tell me the shortest one.", "Once a king asked a mouse for advice. The mouse whispered one word.",
                  "Which word?", "Cheese. The king took the hint and put on a splendid supper.", "Hearth riddles", (
                      ("I have a face and hands but no arms. What am I?", "A clock", "A portrait", "A glove"),
                      ("Feed me and I live. Give me a drink and I die. What am I?", "A fire", "A goat", "A rose"),
                  ), "Both right. Next time, you tell the story."),
}

_GUIDE = Host(15, "Wren", "Trail guide", "Keep the lantern low. We can read the ground from here.",
              "Why the hood?", "You can see a lantern a mile off. No sense showing who's carrying it.",
              "Aren't you afraid of the dark?", "It's the things with lanterns I worry about.", "Read the trail", (
                  ("Two sets of prints cross. A boot cuts through a paw print. Which was here last?", "The boot", "The paw", "Both together"),
                  ("The heel sinks deep, the toes point east. Which way was the walker facing?", "East", "North", "West"),
              ), "Well tracked. You take the lantern.")


def host_for(kind: str) -> Host:
    if kind.startswith("temple_"):
        kind = "temple"
    return HOSTS.get("castle" if kind == "palace" else kind, _GUIDE)


class RoomGame:
    """A private seeded stream keeps games at the table out of simulation RNG."""

    def __init__(self, host, round_number):
        self.host = host
        self.rng = get_rng(f"interior:{host.name}:{round_number}")
        self.finished = self.won = False
        self.stage = 0
        self.total = 0
        self.hint = ""
        if host.game == "dice":
            self.rival = self.rng.randint(5, 7)
            self.roll()
        elif host.game == "forge":
            self.targets = self.rng.sample(range(4, 10), 3)
            self.answers = ["Pump bellows  +3", "Cool  -1", "Strike"]
            self.temper()
        elif host.game == "memory":
            self.runes = ["Sun", "Tide", "Ivy", "Ash"]
            self.spell = self.rng.choices(self.runes, k=5)
            self.reveal()
        else:
            self.deal()

    def win(self):
        self.finished = self.won = True
        self.prompt = self.host.victory

    def reveal(self):
        self.stage = 0
        self.answers = ["Hide the runes"]
        self.prompt = "Remember this spell in order.    " + "  /  ".join(self.spell)

    def recite(self, index):
        if self.answers == self.runes:
            if self.runes[index] != self.spell[self.stage]:
                self.reveal()
                self.hint = "The spell fizzles. Try again."
                return
            self.stage += 1
            if self.stage == len(self.spell):
                self.win()
                return
        self.hint = ""
        self.answers = self.runes
        self.prompt = f"Speak rune {self.stage + 1} of {len(self.spell)}. Which one comes next?"

    def temper(self, index=None):
        self.hint = ""
        if index == 0:
            self.total = min(12, self.total + 3)
        elif index == 1:
            self.total = max(0, self.total - 1)
        elif index == 2:
            if self.total == self.targets[self.stage]:
                self.stage += 1
                if self.stage == len(self.targets):
                    self.win()
                    return
                self.total //= 2
                self.hint = "Good strike!"
            else:
                self.hint = "Too cold!" if self.total < self.targets[self.stage] else "Too hot!"
        self.prompt = (f"Strike {self.stage + 1} of 3. Bring the metal to heat {self.targets[self.stage]}, "
                       f"then strike. Current heat is {self.total}.")

    def deal(self):
        clue, *answers = self.host.stages[self.stage]
        self.prompt = f"{self.stage + 1} / {len(self.host.stages)}    {clue}"
        self.rng.shuffle(answers)
        self.answers = answers

    def roll(self):
        self.die = self.rng.randint(1, 6)
        self.total += self.die
        self.prompt = (f"You have {self.total}. Bram has {self.rival} plus one hidden die. "
                       "Closest to 12 wins. Over 12 busts. Ties go to Bram. No stakes.")
        self.answers = ["Roll again", "Hold"]
        if self.total >= 12:
            self.settle()

    def settle(self):
        self.finished = True
        self.rival += self.rng.randint(1, 6)
        self.won = self.total <= 12 and (self.total > self.rival or self.rival > 12)
        outcome = "You win!" if self.won else ("Bust!" if self.total > 12 else "Bram wins!")
        self.prompt = f"{outcome} You scored {self.total}. Bram had {self.rival}."

    def choose(self, index):
        if self.finished:
            return
        if self.host.game == "forge":
            self.temper(index)
        elif self.host.game == "memory":
            self.recite(index)
        elif self.host.game == "dice":
            if index == 0:
                self.roll()
            else:
                self.settle()
        elif self.answers[index] == self.host.stages[self.stage][1]:
            self.hint = ""
            self.stage += 1
            if self.stage == len(self.host.stages):
                self.win()
            else:
                self.deal()
        else:
            self.hint = "Almost. Try another answer."
            self.answers.pop(index)
