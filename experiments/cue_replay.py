"""Independent speech from system TTS. No playback, chat or microphone."""
from pathlib import Path
import argparse
import json

from dashboard.plugin_api import ListenerCue
from experiments.acoustic_bias import synth

LONG = [
    "Last night the neighbors invited us over for dinner and we ended up talking about the garden and how much better the tomatoes are doing since we moved them out of the shade.",
    "We need to look at the first page together before we publish it because the chart at the bottom has a different scale and you might think the numbers went up when they actually went down.",
    "When I open the application for the first time it takes a few moments to load the pictures and then if I try to scroll through the pictures it keeps jumping back to the beginning.",
    "On Saturday we took the train out to the coast and walked along the beach for about an hour and then we found a little place that made the best sandwiches I have had in years.",
    "I am trying to explain to my students how the planets move around the sun and why some of them take so much longer to make a complete trip around it than others.",
    "I started working from the kitchen this morning and I could hear the children playing outside and it reminded me that I still needed to call my sister and ask about her new job.",
    "Before we make any decisions I want to hear what the other people on the team have to say about the schedule because it is going to be a busy month for all of us.",
    "I have a folder full of notes from the interviews we did in September and I would like to go through them again and see which of the ideas came up more than once.",
]
SHORT = ["Stop.", "Wait, make it shorter.", "What time is it?", "How many people are coming to dinner?"]


HELD = [
    "I just got off the phone with the printer and they said we can still send in the corrected pages as long as we give them enough time to print the covers separately.",
    "If you have time this afternoon we could go over the expenses from last month and see whether it makes sense to pay for a whole year of the service in advance.",
    "I really liked the first version of the presentation because you could tell how the idea developed and why the team decided to spend more time listening to customers.",
    "We used to put all the documents in a single directory but now everybody works on a separate copy and I keep losing track of which changes I have already reviewed.",
]


FRESH = [
    "The first part of the recording was clear but as soon as the train pulled into the station it got much harder to hear the person sitting across from me.",
    "We are going to visit my grandparents on Sunday and I promised to bring some of the bread we made together the last time they were here.",
    "I expected the second chart to look different because the team changed the way it counted the days when no one had opened the application.",
    "Every summer the family next door takes care of our plants and we look after their dog while they spend a few weeks with their cousins in the mountains.",
    "What I wanted to know before we moved on to the next exercise was whether it would make a difference if we changed the order of the two steps.",
    "I found the original notebook yesterday and it turns out we had already written down the answer on the page just before the one we were looking at.",
]
CONTROLS = ["Stop talking.", "No, just the first one.", "What color is it?",
            "Can you repeat that?", "Give me the answer in one sentence.",
            "Is the second version of the report ready for me to read yet?"]


def replay_packets(data, lead_ms):
    """Optional onset sweep replaces only the known 320 ms synthetic silence."""
    if lead_ms is not None:
        if data[:10240] != bytes(10240):
            raise ValueError("Expected synthetic lead-in")
        data = bytes(lead_ms * 32) + data[10240:]
        # Approximate the verified buffer delivered when Voice ID first passes.
        yield data[:25600]
        data = data[25600:]
    for i in range(0, len(data), 5120):
        yield data[i:i+5120]


def main(folder, held, fresh=False, lead_ms=None):
    folder.mkdir(parents=True, exist_ok=True)
    voices = ('Moira', 'Rishi', 'Tessa') if held else ('Samantha', 'Daniel', 'Karen')
    lines = HELD if held else LONG
    if fresh:
        voices, lines = ('Samantha', 'Daniel', 'Moira'), FRESH
    for voice in voices:
        for idx, line in enumerate(lines + (CONTROLS if fresh else SHORT)):
            path = folder / f"{'fresh-' if fresh else ''}{voice}{idx}.pcm"
            if not path.exists():
                path.write_bytes(synth(voice, line))
            data = path.read_bytes()
            cue = ListenerCue()
            scores = []

            def step(frame):
                score, future = ListenerCue.step(cue, frame)
                scores.append([round(score, 4), round(float(future), 4)])
                return score, future

            cue.step = step
            hits = []
            size = 0
            for packet in replay_packets(data, lead_ms):
                size += len(packet)
                age = cue.feed(packet)
                if age is not None:
                    hits.append(round(size/32000-age, 2))
            print(json.dumps(dict(voice=voice, idx=idx, control=idx >= len(lines), duration=size/32000,
                                  hits=hits, scores=scores)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--lead-ms', type=int, choices=(224, 320, 440))
    split = parser.add_mutually_exclusive_group()
    split.add_argument('--held', action='store_true')
    split.add_argument('--fresh', action='store_true')
    args = parser.parse_args()
    main(args.folder, args.held, args.fresh, args.lead_ms)
