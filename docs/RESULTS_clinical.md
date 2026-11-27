# Kairo clinical report

Target: sepsis onset; a patient counts as warned if an alarm fires within 12 h before onset. 6 h snooze after each alarm.

## internal (hospital A)

AUROC — Kairo 0.812 · NEWS2 0.642 · qSOFA 0.575

### Same alarm burden, who warns more septic patients?

| rule                 |   alarms/pt-day |   score warned |   Kairo warned |   score false-alarm pts |   Kairo false-alarm pts |
|:---------------------|----------------:|---------------:|---------------:|------------------------:|------------------------:|
| NEWS2 >= 5           |            2.07 |           0.80 |           0.93 |                    0.79 |                    0.91 |
| NEWS2 >= 7           |            0.90 |           0.51 |           0.74 |                    0.50 |                    0.46 |
| qSOFA >= 2 (partial) |            0.48 |           0.23 |           0.58 |                    0.33 |                    0.19 |

### Fairness (Kairo at default threshold 0.623)

| group        |   patients |   septic |   AUROC |   warned |   alarms/pt-day |   false-alarm pts |
|:-------------|-----------:|---------:|--------:|---------:|----------------:|------------------:|
| age <45      |        457 |       42 |    0.84 |     0.62 |            0.48 |              0.18 |
| age 45-64    |       1095 |       99 |    0.82 |     0.62 |            0.49 |              0.19 |
| age 65-79    |       1050 |       83 |    0.79 |     0.59 |            0.53 |              0.25 |
| age 80+      |        448 |       41 |    0.80 |     0.56 |            0.57 |              0.24 |
| female       |       1286 |      105 |    0.81 |     0.61 |            0.49 |              0.21 |
| male         |       1764 |      160 |    0.81 |     0.59 |            0.54 |              0.22 |
| medical ICU  |        794 |       83 |    0.79 |     0.59 |            0.60 |              0.27 |
| surgical ICU |        822 |       33 |    0.79 |     0.45 |            0.25 |              0.11 |

## external (hospital B)

AUROC — Kairo 0.760 · NEWS2 0.672 · qSOFA 0.569

### Same alarm burden, who warns more septic patients?

| rule                 |   alarms/pt-day |   score warned |   Kairo warned |   score false-alarm pts |   Kairo false-alarm pts |
|:---------------------|----------------:|---------------:|---------------:|------------------------:|------------------------:|
| NEWS2 >= 5           |            1.33 |           0.71 |           0.78 |                    0.60 |                    0.99 |
| NEWS2 >= 7           |            0.49 |           0.41 |           0.51 |                    0.29 |                    0.32 |
| qSOFA >= 2 (partial) |            0.31 |           0.21 |           0.40 |                    0.24 |                    0.13 |

### Fairness (Kairo at default threshold 0.623)

| group        |   patients |   septic |   AUROC |   warned |   alarms/pt-day |   false-alarm pts |
|:-------------|-----------:|---------:|--------:|---------:|----------------:|------------------:|
| age <45      |       3387 |      200 |    0.75 |     0.39 |            0.28 |              0.09 |
| age 45-64    |       7709 |      427 |    0.76 |     0.39 |            0.28 |              0.10 |
| age 65-79    |       6582 |      386 |    0.77 |     0.40 |            0.31 |              0.11 |
| age 80+      |       2322 |      129 |    0.74 |     0.33 |            0.22 |              0.11 |
| female       |       9268 |      495 |    0.77 |     0.40 |            0.27 |              0.10 |
| male         |      10732 |      647 |    0.75 |     0.38 |            0.30 |              0.11 |
| medical ICU  |       6923 |      390 |    0.74 |     0.31 |            0.27 |              0.13 |
| surgical ICU |       6982 |      428 |    0.77 |     0.42 |            0.33 |              0.13 |
