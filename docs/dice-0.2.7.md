# Core 0.2.7 dice report

## Gameplay

Each attempt draws a discard count with Python's secrets.randbelow(6) + 1. It generates and discards that many complete pairs, then draws two fresh dice. Each die uses its own secrets.randbelow(6) + 1 call. An attempt with n discards therefore takes 2n + 3 calls. Only opening doubles cause another attempt, including a fresh discard count. Ordinary doubles can repeat without limit.

The roller receives only the opening flag. Both seats, passes and stored self-play use the same path. No roll follows a game-winning move. Discards remain local to the roller. History, prompts and experience see only accepted pairs. Resume and replay read recorded dice. Offline paired benchmarks and trainer evaluations retain their separate seeded streams for reproducible comparisons.

The change specifies how randomness is consumed. It makes no claim of improved cryptographic security or mathematical fairness.

## Method

Run python tools/check_dice.py with Core 0.2.7 installed. Each run calls engine.roll() one million times with the real random source. These are ordinary rolls, since excluding opening doubles would change the distribution. Positions A and B alternate outside the roller. The counters contain no discarded values.

The Pearson tests compare position against ordered pair (2 by 36), then one ordered pair against the next (36 by 36) separately for A to B and B to next A. The directions use 500,000 and 499,999 transitions respectively. P-values are unadjusted. The tests share data and should not be treated as independent replications.

The initial position comparison gave p = 0.0425, below the nominal 0.05 threshold. A second independent million-roll run was made to investigate it. The difference did not recur. Neither direction showed significant transition dependence in either sample at 0.05. These observations cannot prove independence. The implementation also has no access to seat or prior outcomes.

## Sample 1

166,362 doubles (16.6362%). Counts by face and ordered pair follow. Pair rows give the first die and columns the second.

| Measure | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| Die 1 | 166,159 | 166,994 | 166,903 | 165,896 | 167,103 | 166,945 |
| Die 2 | 166,823 | 166,555 | 167,145 | 166,773 | 166,064 | 166,640 |
| Doubles | 27,708 | 27,717 | 27,617 | 27,671 | 27,773 | 27,876 |

| Measure | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 27,708 | 27,608 | 27,508 | 27,708 | 27,817 | 27,810 |
| 2 | 27,898 | 27,717 | 28,377 | 27,785 | 27,529 | 27,688 |
| 3 | 27,599 | 28,185 | 27,617 | 27,864 | 27,702 | 27,936 |
| 4 | 27,844 | 27,622 | 27,736 | 27,671 | 27,390 | 27,633 |
| 5 | 27,975 | 27,676 | 27,955 | 28,027 | 27,773 | 27,697 |
| 6 | 27,799 | 27,747 | 27,952 | 27,718 | 27,853 | 27,876 |

| Test | Chi-square | df | p |
|---|---:|---:|---:|
| Position vs pair | 50.62944 | 35 | 0.0424651 |
| A to B | 1276.61382 | 1225 | 0.14873277 |
| B to next A | 1261.481192 | 1225 | 0.22865742 |

## Sample 2

167,101 doubles (16.7101%). Counts by face and ordered pair follow. Pair rows give the first die and columns the second.

| Measure | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| Die 1 | 167,489 | 166,412 | 166,062 | 166,556 | 166,859 | 166,622 |
| Die 2 | 166,462 | 166,468 | 166,796 | 166,581 | 166,946 | 166,747 |
| Doubles | 27,871 | 28,114 | 27,695 | 27,833 | 27,775 | 27,813 |

| Measure | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 27,871 | 27,758 | 28,218 | 27,780 | 27,981 | 27,881 |
| 2 | 27,492 | 28,114 | 27,746 | 27,528 | 27,961 | 27,571 |
| 3 | 27,766 | 27,648 | 27,695 | 27,527 | 27,782 | 27,644 |
| 4 | 27,937 | 27,426 | 27,822 | 27,833 | 27,606 | 27,932 |
| 5 | 27,577 | 27,706 | 27,783 | 28,112 | 27,775 | 27,906 |
| 6 | 27,819 | 27,816 | 27,532 | 27,801 | 27,841 | 27,813 |

| Test | Chi-square | df | p |
|---|---:|---:|---:|
| Position vs pair | 37.611416 | 35 | 0.35049304 |
| A to B | 1205.67604 | 1225 | 0.64765156 |
| B to next A | 1247.815432 | 1225 | 0.31862086 |
