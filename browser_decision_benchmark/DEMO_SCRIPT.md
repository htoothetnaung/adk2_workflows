# Five-minute team walkthrough

1. Load **Browser research · Verify completion**, open **Test Agent**.
   Say: “This is not another intent router. The decision happens after the
   browser Agent claims it has done the work.”
2. Choose the product-details task and Agent-only variant. Close the runner for
   a moment: no verifier exists in this actual graph. Reopen it. Say: “A click
   succeeding does not prove we found the full title, UPC, price and stock.”
3. Choose OpenAI, Gemini or Jev. Show the native ClassifierNode's three outgoing
   edges and `answer_key=browser_completion`. Say: “The model judges the evidence;
   the graph—not generated prose—decides finish, repair or blocked.”
4. With a valid OpenAI key, run the task. Watch the real screenshot, actions,
   proposed fields and independent grade. A rejected claim loops back to the
   same browser Agent, with the same action limits. Do not promise a rejection
   in every run: the Agent may be correct on the first attempt.
5. Inspect the saved run, then replay the same captured evidence across all four
   verifiers. Explain why this separates verifier performance from different
   browsing trajectories. Keep DOM/text and image tracks separate; Jev is text.
6. Choose Repeated benchmark: all nine tasks, all variants, three repetitions,
   seed 17 and US$5. Show the sample counts, broad/narrow confidence intervals,
   actual usage and estimated cost per successful task. Start only after the
   provider smoke tests pass. One showcase is not evidence of a winning provider.

## Current rehearsal limitation

The November 4 OpenAI key was rejected with HTTP 401 (invalidated). Do not present
those failures as poor model accuracy. Gemini and Jev accepted real captured text;
Gemini accepted the screenshot. These are only integration smoke checks. Replace
the OpenAI server key and restart before presenting an end-to-end live task.

The value proposition to test is **whether independent evidence checking avoids
false completion at an acceptable incremental cost**, not that classifiers can
browse or that ordinary LLMs cannot verify. Keeping the Agent for action planning
and using a typed decision only at a narrow checkpoint is the architectural point.
