# Writing the question down before the answer exists

A sports model can be improved forever by testing one more feature against the same seasons until
something looks good. Each test that is tried and dropped still uses up the seasons it was tested on,
and the one that survives is partly luck. This project's rule against that is simple: a change to a
model is written down as a registration before any of its results exist, and judged by what was
written.

## What a registration holds

A registration names the question, the data, the seasons held out, the measure (log loss first), the
threshold that counts as a win, and how many tries the question gets. It is committed before the
first result is computed, so the order is in the public history and can be checked. The NHL's model
was built this way: its registration (`experiments/nhl/stage56/registry.json`) merged before any model
was fitted, and the backtest was then run exactly as written. The result was mixed, and it was
published as mixed: Model A beat the base rate, two other questions came out inconclusive, and the
goalie term added almost nothing.

## When the answer is no

Registrations make "no" a finished answer instead of an invitation to keep looking. NFL Next Gen
Stats were registered with five confirmatory tries for the whole stage; the first screen failed (four
numbers that looked promising did not predict a quarterback's next game beyond what the model already
used), so the later questions were never run and no try was spent. Referee tendencies were registered
before any referee data was read, and failed their screen too. Both answers are written down with a
note not to reopen them without a new registration and a reason the answer would differ.

## What it costs, and what it saves

It is slower. Every idea needs a written plan before it can be tried, and an idea that might have
looked good on the seasons at hand is sometimes never tried at all. What it buys is that every
published improvement here is one that was predicted before it was measured. Live picks change only
through a registered "shadow" model that runs alongside the live one until its record is judged; the
live model changes only when Mark approves it.

## What it taught

Writing the question down first turns a model's history into a record of predictions that were
checked, which is the only kind of evidence a reader can trust without redoing the work.
