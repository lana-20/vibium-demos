# Voiceover

One section per segment. `build.py` speaks each with Kokoro's `af_heart`
and shows the section's card for as long as it speaks. Vibium is said
"VIBE-ee-um": `build.py` gives Kokoro the phonemes, captions keep the word.

- `[scene N]` plays scene N's recording, with its own sound.
- `[clip N a b]` plays scene N's recording from a to b seconds.
- `[music full]` lets the music play at full level under the card.

The music never plays over the customer or Juniper: inside a recording it
fills only the gaps between their lines, and it stays out of scene 2's
silence, which is the bug.

## coldopen
[clip 3 7.9 16.4]
The customer asked for a large latte. The screen says large latte. Juniper just said small. Would your tests notice?

## intro
[music full]
Can your test hear your voice agent? In the next four minutes, you will test a voice agent by ear, with two new Vibium commands. You will see an order that works, and three bugs that pass every screen check, and fail the moment a test listens.

## how
Meet the two commands. Vibium say turns text into speech, and plays it into the page's microphone. Vibium listen hears what the page plays, and gives you back the words, and the reply latency: how long the agent took to start answering.
No real microphone. No sound card. Vibium drives the browser and records the video.

## hear
Before we start, one thing that surprises people. If you watch a run live, you hear Juniper, but you never hear the customer.
That is by design. Say plays into a virtual microphone inside the page, not your speakers. In this video, we mix the customer's voice back in from Vibium's recording, so you can hear both sides.

## scene1
Scene one. The happy path. Listen hears the greeting. Say orders a large latte. Watch the terminal on the right: listen hears the reply, and checks it came back in under four seconds.
[scene 1]

## scene1-after
Every check passed. That's your baseline. Now let's break it.

## scene2
Scene two. The silent agent. Watch the conversation: the reply appears on screen. Now listen for it.
[scene 2]

## scene2-after
Nothing. The screen shows a reply, so a screenshot test passes. Listen heard silence, and failed. That silence was the bug.

## scene3
Scene three. Screen and voice disagree. Watch the order ticket, and listen to Juniper.
[scene 3]

## scene3-after
The ticket says large. Juniper said small. Only a test that listens can tell them apart.

## scene4
Scene four. The slow agent. Same words, same order. This time, watch the latency.
[scene 4]

## scene4-after
The right answer, but it took five and a half seconds to start. Listen measured it, so the latency check failed.

## verdict
Here's the scorecard. A screen-only test passes all four scenes. A test that listens catches all three bugs.

## lesson
One lesson from building this. Keep speech recognition off the page's main thread. A busy main thread made the audio late, and every latency after it read seconds too long. Moving Whisper into a web worker fixed it.

## try
Try it yourself. Open a page that asks for the microphone. Then run vibium say, and vibium listen, dash dash json. Say and listen are on Vibium's main branch today.

## outro
[music full]
So: say speaks into the page. Listen hears what it plays, and measures how fast. And a screenshot can't hear a silent agent, a wrong word, or a slow reply. The page, the script and every recording are in the vibium demos repo. Thanks for watching.
