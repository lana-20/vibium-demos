# Voiceover

One section per card. `build.py` speaks each with Kokoro's `af_heart` and
shows the card for as long as it speaks. A `[scene N]` line plays that
scene's recording, with its own sound.

## title
Your voice agent says it answered. Did anyone hear it?
This is Juniper, a voice barista. Most tests check what an agent shows on screen. This one checks what it says out loud, with Vibium's new say and listen commands.

## how
Say speaks into the page's microphone. Listen hears what the page plays, and returns the words, and how long the reply took.
There is no real microphone and no sound card. It runs in Firefox, and Vibium records the video.

## hear
One thing that confuses people. Watch a run live, and you hear Juniper, but never the customer.
That is by design. Say plays into a virtual microphone inside the page, not into your speakers. In this video, the customer's voice is mixed back in from Vibium's recording.

## scene1
First, an order that works. Listen hears the greeting. Say orders a large latte. Listen hears the reply, in under three seconds.
[scene 1]

## scene2
Now a planted bug. The agent shows its reply on screen, but plays nothing. A screenshot test passes. Listen hears silence, and fails.
[scene 2]

## scene3
Here the screen says large, and the voice says small. Only a test that listens can tell them apart.
[scene 3]

## scene4
This agent answers correctly, five seconds late. Listen measures the gap, so the latency budget fails.
[scene 4]

## verdict
Four scenes. A test that only reads the screen passes all four. A test that listens catches the three bugs.

## lesson
One lesson from building it. Keep speech recognition off the page's main thread. A busy main thread made the audio late, and every latency after it read seconds too long. Moving Whisper into a web worker fixed it.

## try
Say and listen are on Vibium's main branch today. The page, the script and every recording are in the demo.
