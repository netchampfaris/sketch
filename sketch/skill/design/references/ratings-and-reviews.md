# Scores and reviews


## When to use

Anything several people rate: interview panels, vendor bids, grant
applications, design critiques, product reviews. The page answers, in order:
what is the score, how sure is it (how many have rated, how they split), how
does it break down, and what did people say.

## The decisions

- **The score leads**, large (`text-[36px] font-semibold`), stars under it,
  then "3 reviews". A distribution of 5 to 1 under that: `Progress` bars with
  the count on the right.
- **Each criterion is a row**: name, a `Progress` bar, the average, in a grid
  so the bars line up (`grid-cols-[minmax(0,10rem)_1fr_2rem]`).
- **Who has rated**: "Panel" with "3 of 4 submitted", each person with their
  verdict `Badge` and score; the missing one reads "Pending".
- **Reviews** under a `Divider`, titled with a count `Badge`: face, name, the
  note, and the stars and time on the right.
- Gray bars only. Colour goes to the verdict (`green` pass, `red` no).

## Install

`add_block('score-summary')` copies `ScoreSummary.vue` with sample reviews of
a supplier bid. Props: `reviews` (name, score, verdict, when, note, criteria
scores), `panel` (who should rate), `criteria` (row names), `max`.

## States

- **First use**: no reviews yet: the panel list with every person "Pending"
  and one line, "Scores show once the first review is in". No zero score.
- **Long text**: notes wrap (`text-p-base`); names truncate.
- **Many items**: show 5 reviews and a "Show all 23" ghost button.

## On a phone

The score block stacks above the criteria and panel; review rows put the
stars under the time.

## Make it yours

What is scored, the criteria, the verdict words, whether stars or a 1 to 10
number. Keep the order: score, spread, breakdown, who, what they said.
