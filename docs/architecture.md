# Architecture

How Millwright is put together and why. The [README](../README.md) shows how to run it.

## From a reading to a closed job

1. Gateways send readings in batches to `POST /api/readings` with a shared key. A reading that
   arrives twice is stored once, so a gateway can safely send again after a lost connection.
2. Raw readings are kept for six hours. Five-minute summaries (count, sum, sum of squares, lowest,
   highest) are updated in the same transaction and kept. Trends and learning use the summaries.
3. Each new batch is judged. An abnormal machine gets one incident, and later symptoms are added to
   that incident instead of opening another.
4. Fifteen seconds after the last new symptom, a worker claims the incident, runs the agent and
   creates a work order. If more symptoms arrive before work has started, it diagnoses again and
   updates the same order.
5. A planner assigns a technician, who works through the steps and records the cause.
6. The next 20 readings decide. Normal closes the order. Abnormal puts it back in the technician's
   hands with a note.

## Detection

Almost every measurement follows the load: a pump at 90% draws more current and runs warmer than at
50%. A fixed band is then too wide in a calm shift or too narrow in a busy one.

For each sensor, Millwright fits a line through two weeks of five-minute averages, `value =
intercept + slope × load`. Values far from the line are dropped and the line is fitted again, so an
old incident does not become part of "normal". Then it watches the difference between reading and
line with an exponentially weighted average, and calls it drift when that average stays beyond five
standard deviations for three readings. The alarm limits from the manual are always checked too.

**Why not a neural network?** With one machine of a kind and two weeks of data there is too little to
learn from. The line can be drawn in a chart and explained to a technician in one sentence.

**Why not let the language model look at the readings?** It would be asked thousands of times an hour,
cost money each time, and could not guarantee the same answer twice.

Baselines are learned again once a day, but not while a machine has an open incident. Otherwise a
slow fault would teach the system that broken is normal.

## Diagnosis

The agent is a small LangGraph graph: search the manual, diagnose, check.

The manuals are split by section, and search ranks sections with BM25. Embeddings would add a model
to download and little else here: a manual has at most a dozen sections, and the question uses the
same words as the manual, because both name sensors the same way.

The check is plain code. It rejects a diagnosis when

- the named fault is not in this machine's manual,
- a quote is not in the section it cites,
- a part number does not appear in the manual,
- or steps, skills or a plausible working time are missing.

A rejected diagnosis goes back once with the list of objections. If the second one fails as well, or
the model cannot be reached after three attempts, the planner still gets a work order: "Unexplained
readings, inspect the machine". A broken machine is never hidden because the AI had a problem.

## Work orders

**Priority** is the machine's importance, one step less urgent as long as no alarm limit has been
reached. The model does not choose it.

**Suggested technicians** are ranked by how soon work could begin: travel time, hours of other work,
whether they are on shift, and a small bonus for knowing the machine. Someone without a needed skill
cannot be assigned at all. The planner sees the reasons and decides.

**Dismissing** an incident silences those sensors until they are back to normal. It is refused while
a reading is beyond an alarm limit.

## The queue is a table

A worker claims an incident with a single `UPDATE` that succeeds only if nobody else holds it. Claims
expire after two minutes, so a crashed worker loses nothing. There are a few diagnoses a day, not
thousands a second, so a message broker would be one more thing to run without solving a problem.

## Known limits

- The baseline is a straight line over the load. A machine with several operating modes would need
  one line for each.
- Weather is not an input. A heat wave widens the usual scatter but is not explained by it.
- Every gateway shares one key, and the data is not split between companies.
- Travel time is a straight-line distance with a road factor, not a route.
- The data, manuals and manufacturers are invented.
