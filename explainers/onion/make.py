#!/usr/bin/env python3
"""«ليش البصل بيبكّينا؟» — explainer in Syrian Arabic.

  python explainers/onion/make.py            # silent, to check the drawings
  python explainers/onion/make.py --voice    # Chatterbox voice (assets/voice/ref_male.wav)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lib  # noqa: E402

TITLE = "ليش البصل بيبكّينا؟"

# Syrian dialect; light diacritics only where the reading is ambiguous.
SCENES = [
    "شِي مَرّة سألت حالَك: لَيش كِلّ ما تقطّع بصلة، بتِدمَع عيونَك؟",
    "البَصلة مليانة خلايا صغيرة، فيها مواد كبريتيّة، وإنزيمات قاعدة بمكان لحالها.",
    "بَس لمّا تقطّعها بالسكّينة، الخلايا بتِنفِتح، والمواد بتِختِلط بالإنزيمات.",
    "وبيطلع غاز خفيف بيطير لفوق، لحدّ ما يوصل لعيونك.",
    "العين بتحِسّ إنّو في شي عم يزعِجها، فبتفرِز دموع لتغسلو وتحمي حالها.",
    "الحل؟ حُط البصلة بالبرّاد شوي قبل ما تقطّعها، واستعمل سكّينة حادّة، وخلّي الشبّاك مفتوح.",
    "عجبك الشرح؟ تابعنا لتعرف أكتر.",
]

if __name__ == "__main__":
    sys.exit(lib.main(HERE, TITLE, SCENES, "onion"))
