#!/usr/bin/env python3
"""«الطبيب الذي غسل يديه» — the Semmelweis story, in the owner's own voice.

  python explainers/semmelweis/make.py            # silent, to check the drawings
  python explainers/semmelweis/make.py --voice    # Chatterbox, voice from assets/voice/ref_user.wav
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("VOICE_REF", "assets/voice/ref_user.wav")
# this voice drifts at high expressiveness: calmer settings keep it on script
os.environ.setdefault("CB_EXAGGERATION", "0.5")
os.environ.setdefault("CB_CFG", "0.5")
os.environ.setdefault("CB_TEMPERATURE", "0.7")
sys.path.insert(0, str(HERE.parent))
import lib  # noqa: E402

TITLE = "الطبيب الذي غسل يديه"

SCENES = [
    "طَبِيبٌ عَرَفَ كَيْفَ يُنْقِذُ آلَافَ الْأُمَّهَاتِ، فَسَخِرُوا مِنْهُ، وَانْتَهَى فِي مَصَحَّةٍ عَقْلِيَّةٍ.",
    "فِيِينَّا، عَامَ أَلْفٍ وَثَمَانِمِئَةٍ وَسَبْعَةٍ وَأَرْبَعِينَ: فِي جَنَاحِ الْأَطِبَّاءِ، "
    "كَانَتْ أُمٌّ مِنْ كُلِّ عَشْرٍ تَمُوتُ بَعْدَ الْوِلَادَةِ.",
    "أَمَّا فِي جَنَاحِ الْقَابِلَاتِ الْمُجَاوِرِ، فَكَانَ الْمَوْتُ أَقَلَّ بِكَثِيرٍ. فَمَا الْفَرْقُ؟",
    "لَاحَظَ الطَّبِيبُ زِيمِلْفَايْس أَنَّ الْأَطِبَّاءَ يَأْتُونَ مِنْ تَشْرِيحِ الْجُثَثِ إِلَى غُرَفِ الْوِلَادَةِ، "
    "دُونَ غَسْلِ أَيْدِيهِمْ.",
    "فَأَلْزَمَهُمْ بِغَسْلِهَا بِمَحْلُولِ الْكُلُورِ، فَهَبَطَتِ الْوَفَيَاتُ إِلَى نَحْوِ وَاحِدٍ فِي الْمِئَةِ.",
    "لَكِنَّهُمْ سَخِرُوا مِنْهُ، فَالْجَرَاثِيمُ لَمْ تَكُنْ مَعْرُوفَةً بَعْدُ، "
    "وَمَاتَ فِي مَصَحَّةٍ قَبْلَ أَنْ يُنْصِفَهُ الْعِلْمُ.",
    "حِينَ تَغْسِلُ يَدَيْكَ الْيَوْمَ، تَذَكَّرْ زِيمِلْفَايْس. تَابِعْنَا لِقِصَصٍ أَكْثَرَ.",
]

if __name__ == "__main__":
    sys.exit(lib.main(HERE, TITLE, SCENES, "semmelweis"))
