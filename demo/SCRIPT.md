# Five-minute demonstration script

Uses cases 3, 1, 6 and 5 of the [demo package](README.md), all simulated. Rehearse once with `python demo/run_demo.py --check`.

**Set up:** start `streamlit run roguetrace/dashboard/lab.py`. In the sidebar keep *From the test suite*, 16 ONUs and method RogueTrace V1.2.
Leave *Show the true cause* off. Choosing a scenario shows its name, so set up case 1 and collapse the sidebar before people look.
Text in quotes is spoken; the rest is what to do.

## 0:00 The problem (45 s)

Show the network picture on *Live investigation*.

> "This is a passive optical network. One fibre leaves the operator's exchange, a splitter divides the light, and here 16 homes share it. On the way back
> they take turns: each home's device, called an ONU, may only transmit in its own time slot. A rogue ONU transmits outside its slot and
> damages somebody else's data. Everything you see is a simulation. No real network was used."

## 0:45 Why it is hard (30 s)

> "Three things make it hard. The damaged data belongs to an innocent neighbour, not to the culprit. The fault comes and goes, so silence during a test proves little.
> And the usual test is to switch customers off, which hurts people who did nothing wrong."

## 1:15 Probabilities change with evidence (60 s)

Case 1: *random intermittent*, seed 900005. Move the replay slider to 0, 1, 2.

> "RogueTrace keeps a probability for every explanation, including a broken fibre and no fault at all. At first nobody stands out. It watches, and every
> ONU that gets hit becomes less likely to be the culprit, because a device does not collide with itself. After two tests, two ONUs have never been hit: 10 and 14.
> A fault on the shared fibre is still possible."

## 2:15 Choosing the next test, and its price (60 s)

Move to test 3 and scroll to *How the planner chose*. Then go to test 4.

> "Each possible test is scored: how much will it teach, minus what it costs customers. Tests above a hard safety limit are removed first.
> Here the best choice is to switch off both suspects. The interference stops, so it is one of the two. Next it switches off only ONU 10.
> There is a collision, and ONU 14 is the victim. So it is not 14."

Move to the last test.

> "It names ONU 10 only after a confirmation: off, on, and the interference comes back. The whole investigation cost 58 seconds of service, counted over all ONUs. Only 16 of those
> hit a healthy customer."

## 3:15 Other faults look the same (35 s)

Case 3: *drop fault*, seed 900001. Replay test 1, then test 2.

> "After one test the system is 75% sure that ONU 10 is a rogue. It is wrong, and it does not accuse anyone yet. It changes the slot order and looks again.
> ONU 9 is still the one being damaged. That points to ONU 9's own fibre. Nobody is accused and nobody lost service."

## 3:50 When it cannot decide (35 s)

Case 6: *non obedient*, seed 900002. Show the result row.

> "This device ignores the command to switch off, so no remote test can prove its guilt. The system does not guess. It stops, says why, and hands a person
> its best lead, ONU 8. In our study it could name only 2% of such rogues."

Optional: turn on *Show the true cause* and say that this is the evaluation view, which the method never sees.

## 4:25 Results and honest limits (35 s)

Open *Evaluation results*.

> "Over a thousand simulated cases per size, it was correct in 78, 76 and 66% at 16, 32 and 64 ONUs, against about 53% for our earlier version. It interrupts far fewer
> customers but takes two to three and a half times as long. Its biggest weakness: a rogue that watches our tests can frame an innocent customer. That happened in
> 35 to 57% of attack cases. So a person must check physical evidence before anyone is cut off. The next step is recorded data from a laboratory."

## If there are questions

- **Show the attack:** case 5, *attack framer*, seed 900003. The method names ONU 7 with near certainty; the true cause is ONU 14.
- **Is it AI?** The core is Bayesian inference and planning. A learned alarm is included, but it was no more accurate than a simple threshold, so the threshold is the default.
- **Is it ready for a real network?** No. It has never been connected to one.
- **"Correct" includes cases without a rogue.** Counting only cases closed with the right cause, the figures are 71, 67 and 56%.
