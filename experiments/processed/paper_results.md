# Gust paper results

Commit and Open are in seconds. Verify uses each native driver and is in milliseconds.
Proof includes the commitment. Peak RSS is in GiB.

## Goldilocks, starting rate 1/2

| PCS | log₂ N | Commit | Open | Prove | Verify | Proof (KiB) | Peak RSS | Source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Gust[RS] | 20 | 0.02 | 0.09 | 0.10 | 1.42 | 170.70 | 0.04 | [paper measurement](../raw/paper-gust/rs-n20-r2-S2) |
| Gust[HFCRS] | 20 | 0.02 | 0.09 | 0.11 | 1.02 | 175.32 | 0.06 | [paper measurement](../raw/paper-gust/hfc-rs-n20-r2-S2-rank-one) |
| WHIR | 20 | 0.05 | 0.19 | 0.26 | 1.79 | 169.27 | 0.07 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n20) |
| BaseFold[RS] | 20 | 0.04 | 0.15 | 0.19 | 25.82 | 1,787.22 | 0.58 | [published archive](../raw/paper-archives/basefold.csv) |
| HyperFold[RS] | 20 | 0.04 | 0.11 | 0.16 | 15.17 | 1,166.53 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 22 | 0.06 | 0.22 | 0.28 | 1.82 | 205.75 | 0.22 | [paper measurement](../raw/paper-gust/rs-n22-r2-S2) |
| Gust[HFCRS] | 22 | 0.08 | 0.21 | 0.30 | 1.41 | 214.12 | 0.21 | [paper measurement](../raw/paper-gust/hfc-rs-n22-r2-S2-rank-one) |
| WHIR | 22 | 0.18 | 0.68 | 0.86 | 3.33 | 190.44 | 0.32 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n22) |
| BaseFold[RS] | 22 | 0.14 | 0.53 | 0.67 | 40.36 | 2,674.25 | 2.33 | [published archive](../raw/paper-archives/basefold.csv) |
| HyperFold[RS] | 22 | 0.12 | 0.40 | 0.53 | 21.45 | 1,760.01 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 24 | 0.28 | 0.77 | 1.05 | 2.23 | 237.31 | 0.92 | [paper measurement](../raw/paper-gust/rs-n24-r2-S2) |
| Gust[HFCRS] | 24 | 0.25 | 0.71 | 0.97 | 1.63 | 246.03 | 0.92 | [paper measurement](../raw/paper-gust/hfc-rs-n24-r2-S2-rank-one) |
| WHIR | 24 | 0.67 | 2.62 | 3.29 | 2.19 | 222.77 | 1.34 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n24) |
| BaseFold[RS] | 24 | 0.55 | 0.77 | 1.35 | 59.49 | 3,867.09 | 8.84 | [paper measurement](../raw/paper-native/basefold-rs-n24/attempt-001) |
| HyperFold[RS] | 24 | 0.38 | 1.37 | 1.75 | 30.40 | 2,569.46 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 26 | 1.41 | 3.03 | 4.44 | 2.64 | 273.93 | 3.76 | [paper measurement](../raw/paper-gust/rs-n26-r2-S2) |
| Gust[HFCRS] | 26 | 1.09 | 2.68 | 3.76 | 2.28 | 285.21 | 3.73 | [paper measurement](../raw/paper-gust/hfc-rs-n26-r2-S2-rank-one) |
| WHIR | 26 | 2.74 | 10.31 | 13.05 | 2.30 | 245.56 | 5.40 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n26) |
| BaseFold[RS] | 26 | 4.65 | 6.41 | 11.05 | 108.62 | 5,437.86 | 34.20 | [paper measurement](../raw/paper-native/basefold-rs-n26/attempt-001) |
| HyperFold[RS] | 26 | 1.55 | 5.04 | 6.59 | 42.31 | 3,622.63 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 28 | 6.58 | 12.25 | 18.82 | 3.07 | 305.84 | 15.11 | [paper measurement](../raw/paper-gust/rs-n28-r2-S2) |
| Gust[HFCRS] | 28 | 4.52 | 10.38 | 14.91 | 2.55 | 316.21 | 14.98 | [paper measurement](../raw/paper-gust/hfc-rs-n28-r2-S2-rank-one) |
| WHIR | 28 | 11.11 | 43.86 | 54.93 | 2.72 | 278.34 | 21.65 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n28) |
| BaseFold[RS] | 28 | 11.69 | 10.59 | 22.05 | 125.38 | 7,537.56 | 135.62 | [paper measurement](../raw/paper-native/basefold-rs-n28/attempt-001) |
| HyperFold[RS] | 28 | 6.51 | 19.62 | 26.13 | 57.97 | 5,012.91 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 30 | 29.99 | 49.68 | 79.67 | 3.66 | 343.97 | 60.48 | [paper measurement](../raw/paper-gust-n30/rs-n30-r2-S2) |
| Gust[HFCRS] | 30 | 19.62 | 41.48 | 61.10 | 3.27 | 360.31 | 59.98 | [paper measurement](../raw/paper-gust-n30/hfc-rs-n30-r2-S2-rank-one) |
| WHIR | 30 | 44.37 | 167.01 | 211.38 | 2.66 | 302.25 | 86.67 | [prior verified run](../raw/pcs-refresh-whir-r2/whir-n30) |
| BaseFold[RS] | 30 | -- | -- | -- | -- | -- | -- | [allocation_failure](../raw/paper-native/basefold-rs-n30/attempt-002/result.json) |
| HyperFold[RS] | 30 | 27.29 | 80.96 | 108.25 | 79.06 | 6,818.04 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |

## Goldilocks, starting rate 1/4

| PCS | log₂ N | Commit | Open | Prove | Verify | Proof (KiB) | Peak RSS | Source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Gust[RS] | 20 | 0.02 | 0.08 | 0.10 | 1.75 | 146.23 | 0.05 | [paper measurement](../raw/paper-gust-r4/rs-n20-r4-S2) |
| Gust[HFCRS] | 20 | 0.05 | 0.13 | 0.17 | 1.19 | 149.60 | 0.06 | [paper measurement](../raw/paper-gust-r4/hfc-rs-n20-r4-S2-rank-one) |
| WHIR | 20 | 0.09 | 0.30 | 0.39 | 2.17 | 120.15 | 0.14 | [prior verified run](../raw/pcs-refresh-whir-r4/whir-n20) |
| BaseFold[RS] | 20 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 20 | 0.07 | 0.18 | 0.25 | 7.49 | 702.68 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 22 | 0.08 | 0.21 | 0.29 | 2.14 | 177.00 | 0.23 | [paper measurement](../raw/paper-gust-r4/rs-n22-r4-S2) |
| Gust[HFCRS] | 22 | 0.10 | 0.21 | 0.31 | 1.71 | 180.44 | 0.23 | [paper measurement](../raw/paper-gust-r4/hfc-rs-n22-r4-S2-rank-one) |
| WHIR | 22 | 0.31 | 0.98 | 1.29 | 2.48 | 133.44 | 0.61 | [prior verified run](../raw/pcs-refresh-whir-r4/whir-n22) |
| BaseFold[RS] | 22 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 22 | 0.19 | 0.61 | 0.80 | 10.12 | 997.28 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 24 | 0.37 | 0.74 | 1.11 | 2.59 | 203.53 | 0.94 | [paper measurement](../raw/paper-gust-r4/rs-n24-r4-S2) |
| Gust[HFCRS] | 24 | 0.34 | 0.68 | 1.03 | 1.98 | 208.12 | 0.93 | [paper measurement](../raw/paper-gust-r4/hfc-rs-n24-r4-S2-rank-one) |
| WHIR | 24 | 1.17 | 3.62 | 4.78 | 2.70 | 156.59 | 2.56 | [prior verified run](../raw/pcs-refresh-whir-r4/whir-n24) |
| BaseFold[RS] | 24 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 24 | 0.75 | 2.17 | 2.93 | 13.62 | 1,373.88 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 26 | 1.75 | 3.06 | 4.80 | 3.10 | 234.62 | 3.78 | [paper measurement](../raw/paper-gust-r4/rs-n26-r4-S2) |
| Gust[HFCRS] | 26 | 1.45 | 2.64 | 4.09 | 2.64 | 241.05 | 3.74 | [paper measurement](../raw/paper-gust-r4/hfc-rs-n26-r4-S2-rank-one) |
| WHIR | 26 | 4.61 | 14.71 | 19.32 | 2.91 | 170.53 | 10.30 | [prior verified run](../raw/pcs-refresh-whir-r4/whir-n26) |
| BaseFold[RS] | 26 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 26 | 3.16 | 8.52 | 11.67 | 17.77 | 1,823.90 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 28 | 8.21 | 14.08 | 22.97 | 3.57 | 261.43 | 15.12 | [paper measurement](../raw/paper-gust-r4/rs-n28-r4-S2) |
| Gust[HFCRS] | 28 | 5.95 | 10.28 | 16.23 | 2.98 | 268.68 | 15.00 | [paper measurement](../raw/paper-gust-r4/hfc-rs-n28-r4-S2-rank-one) |
| WHIR | 28 | 18.83 | 61.49 | 80.32 | 3.20 | 194.37 | 41.27 | [prior verified run](../raw/pcs-refresh-whir-r4/whir-n28) |
| BaseFold[RS] | 28 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 28 | 13.15 | 32.59 | 45.74 | 23.46 | 2,401.67 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| Gust[RS] | 30 | 37.68 | 50.18 | 87.85 | 4.24 | 294.23 | 60.51 | [paper measurement](../raw/paper-gust-n30-r4/rs-n30-r4-S2) |
| Gust[HFCRS] | 30 | 26.82 | 41.34 | 68.16 | 4.83 | 304.61 | 60.01 | [paper measurement](../raw/paper-gust-n30-r4/hfc-rs-n30-r4-S2-rank-one) |
| WHIR | 30 | 88.56 | 363.21 | 451.77 | 1.83 | 208.72 | 165.16 | [prior verified run](../raw/pcs-refresh-whir-r4-retry/whir-n30) |
| BaseFold[RS] | 30 | -- | -- | -- | -- | -- | -- | unavailable |
| HyperFold[RS] | 30 | 51.03 | 134.59 | 185.62 | 31.30 | 3,122.05 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |

## M127, starting rate 1/2

| PCS | log₂ N | Commit | Open | Prove | Verify | Proof (KiB) | Peak RSS | Source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Gust[HFC] | 20 | 0.12 | 0.11 | 0.24 | 2.20 | 218.96 | 0.08 | [paper measurement](../raw/paper-gust/hfc-n20-r2-S2-rank-one) |
| HyperFold[QA] | 20 | 0.07 | 0.15 | 0.22 | 11.96 | 991.89 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 20 | 0.05 | 0.17 | 0.24 | 19.26 | 1,518.47 | 0.77 | [published archive](../raw/paper-archives/basefold.csv) |
| Brakedown | 20 | 0.08 | 0.02 | 0.10 | 81.80 | 3,093.03 | 0.18 | [audited archive](../raw/paper-archives/brakedown.csv) |
| Quasar D3 | 20 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 22 | 0.48 | 0.34 | 0.80 | 2.68 | 256.62 | 0.35 | [paper measurement](../raw/paper-gust/hfc-n22-r2-S2-rank-one) |
| HyperFold[QA] | 22 | 0.15 | 0.54 | 0.69 | 15.33 | 1,392.37 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 22 | 0.29 | 0.69 | 0.99 | 25.56 | 2,118.28 | 3.11 | [published archive](../raw/paper-archives/basefold.csv) |
| Brakedown | 22 | 0.23 | 0.03 | 0.26 | 157.20 | 5,217.72 | 0.43 | [audited archive](../raw/paper-archives/brakedown.csv) |
| Quasar D3 | 22 | 0.04 | 0.08 | 0.11 | 30.04 | 2,521.25 | 0.24 | [audited archive](../raw/paper-archives/quasar-d3.csv) |
| Gust[HFC] | 24 | 1.88 | 1.31 | 3.17 | 3.17 | 291.12 | 1.48 | [paper measurement](../raw/paper-gust/hfc-n24-r2-S2-rank-one) |
| HyperFold[QA] | 24 | 0.58 | 1.77 | 2.35 | 20.06 | 1,875.65 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 24 | 1.83 | 0.79 | 2.65 | 40.65 | 2,872.47 | 11.68 | [paper measurement](../raw/paper-native/basefold-qa-n24/attempt-001) |
| Brakedown | 24 | 0.81 | 0.08 | 0.89 | 311.16 | 9,400.41 | 1.24 | [paper measurement](../raw/paper-native/brakedown-n24/attempt-002) |
| Quasar D3 | 24 | 0.14 | 0.16 | 0.30 | 38.59 | 3,080.67 | 0.95 | [paper measurement](../raw/paper-native/quasar-d3-n24/attempt-001) |
| Gust[HFC] | 26 | 8.47 | 4.13 | 12.59 | 4.00 | 331.51 | 5.98 | [paper measurement](../raw/paper-gust/hfc-n26-r2-S2-rank-one) |
| HyperFold[QA] | 26 | 2.35 | 6.48 | 8.83 | 25.79 | 2,481.96 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 26 | 5.99 | 6.86 | 12.92 | 70.56 | 3,753.50 | 45.47 | [paper measurement](../raw/paper-native/basefold-qa-n26/attempt-001) |
| Brakedown | 26 | 4.32 | 0.20 | 4.52 | 648.80 | 17,701.09 | 3.97 | [paper measurement](../raw/paper-native/brakedown-n26/attempt-002) |
| Quasar D3 | 26 | 0.99 | 0.43 | 1.43 | 48.64 | 3,810.50 | 3.81 | [paper measurement](../raw/paper-native/quasar-d3-n26/attempt-001) |
| Gust[HFC] | 28 | 31.55 | 14.92 | 46.47 | 4.68 | 365.04 | 23.98 | [paper measurement](../raw/paper-gust/hfc-n28-r2-S2-rank-one) |
| HyperFold[QA] | 28 | 10.16 | 25.35 | 35.51 | 32.47 | 3,198.33 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 28 | 20.86 | 12.05 | 32.24 | 139.38 | 4,841.41 | 180.44 | [paper measurement](../raw/paper-native/basefold-qa-n28/attempt-001) |
| Brakedown | 28 | 20.82 | 0.64 | 21.44 | 1,340.48 | 34,237.78 | 13.94 | [paper measurement](../raw/paper-native/brakedown-n28/attempt-002) |
| Quasar D3 | 28 | 6.85 | 1.77 | 8.62 | 61.62 | 4,733.33 | 15.34 | [paper measurement](../raw/paper-native/quasar-d3-n28/attempt-001) |
| Gust[HFC] | 30 | 137.47 | 59.59 | 197.06 | 5.71 | 408.08 | 95.99 | [paper measurement](../raw/paper-gust-n30/hfc-n30-r2-S2-rank-one) |
| HyperFold[QA] | 30 | 37.18 | 104.36 | 141.54 | 42.33 | 4,082.04 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 30 | -- | -- | -- | -- | -- | -- | [allocation_failure](../raw/paper-native/basefold-qa-n30/attempt-002/result.json) |
| Brakedown | 30 | 129.86 | 2.69 | 132.58 | 3,350.15 | 67,246.47 | 51.90 | [audited archive](../raw/paper-archives/brakedown.csv) |
| Quasar D3 | 30 | -- | -- | -- | -- | -- | -- | unavailable |

## M127, starting rate 1/4

| PCS | log₂ N | Commit | Open | Prove | Verify | Proof (KiB) | Peak RSS | Source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Gust[HFC] | 20 | 0.13 | 0.10 | 0.24 | 2.55 | 181.30 | 0.10 | [paper measurement](../raw/paper-gust-r4/hfc-n20-r4-S2-rank-one) |
| HyperFold[QA] | 20 | 0.09 | 0.21 | 0.31 | 6.67 | 657.43 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 20 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 20 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 20 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 22 | 0.50 | 0.27 | 0.77 | 3.23 | 215.03 | 0.39 | [paper measurement](../raw/paper-gust-r4/hfc-n22-r4-S2-rank-one) |
| HyperFold[QA] | 22 | 0.29 | 0.75 | 1.04 | 8.78 | 882.53 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 22 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 22 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 22 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 24 | 2.02 | 0.99 | 3.01 | 3.71 | 242.69 | 1.51 | [paper measurement](../raw/paper-gust-r4/hfc-n24-r4-S2-rank-one) |
| HyperFold[QA] | 24 | 1.12 | 2.73 | 3.86 | 11.11 | 1,158.14 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 24 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 24 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 24 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 26 | 9.38 | 4.00 | 13.80 | 4.89 | 276.76 | 6.01 | [paper measurement](../raw/paper-gust-r4/hfc-n26-r4-S2-rank-one) |
| HyperFold[QA] | 26 | 4.77 | 10.43 | 15.20 | 13.95 | 1,483.12 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 26 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 26 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 26 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 28 | 36.80 | 15.27 | 52.07 | 5.76 | 304.98 | 24.02 | [paper measurement](../raw/paper-gust-r4/hfc-n28-r4-S2-rank-one) |
| HyperFold[QA] | 28 | 20.42 | 41.60 | 62.02 | 18.72 | 1,840.11 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 28 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 28 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 28 | -- | -- | -- | -- | -- | -- | unavailable |
| Gust[HFC] | 30 | 165.76 | 59.36 | 225.12 | 6.99 | 339.95 | 96.03 | [paper measurement](../raw/paper-gust-n30-r4/hfc-n30-r4-S2-rank-one) |
| HyperFold[QA] | 30 | 82.75 | 172.22 | 254.97 | 22.05 | 2,290.74 | -- | [published archive](../raw/paper-archives/hyperfold.csv) |
| BaseFold[QA] | 30 | -- | -- | -- | -- | -- | -- | unavailable |
| Brakedown | 30 | -- | -- | -- | -- | -- | -- | unavailable |
| Quasar D3 | 30 | -- | -- | -- | -- | -- | -- | unavailable |

## Rate-shifting ablation

| PCS | log₂ N | Schedule | Queries | Commit | Open | Verify | Proof (KiB) | Peak RSS | Paired samples |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gust[RS] | 24 | S0 | 869 | 0.28 | 0.69 | 1.74 | 440.41 | 0.92 | 3 |
| Gust[RS] | 24 | S2 | 380 | 0.28 | 0.77 | 2.23 | 237.31 | 0.92 | 3 |
| Gust[RS] | 28 | S0 | 1087 | 6.64 | 11.14 | 2.59 | 632.96 | 15.11 | 3 |
| Gust[RS] | 28 | S2 | 407 | 6.58 | 12.25 | 3.07 | 305.84 | 15.11 | 3 |
| Gust[HFCRS] | 24 | S0 | 905 | 0.26 | 0.63 | 1.58 | 460.00 | 0.92 | 3 |
| Gust[HFCRS] | 24 | S2 | 397 | 0.25 | 0.71 | 1.63 | 246.03 | 0.92 | 3 |
| Gust[HFCRS] | 28 | S0 | 1140 | 4.49 | 9.24 | 2.34 | 667.49 | 14.98 | 3 |
| Gust[HFCRS] | 28 | S2 | 427 | 4.52 | 10.38 | 2.55 | 316.21 | 14.98 | 3 |
| Gust[HFC] | 24 | S0 | 891 | 2.40 | 0.98 | 2.81 | 561.69 | 1.48 | 3 |
| Gust[HFC] | 24 | S2 | 386 | 1.88 | 1.31 | 3.17 | 291.12 | 1.48 | 3 |
| Gust[HFC] | 28 | S0 | 1118 | 31.58 | 11.42 | 3.78 | 791.23 | 23.98 | 3 |
| Gust[HFC] | 28 | S2 | 414 | 31.55 | 14.92 | 4.68 | 365.04 | 23.98 | 3 |

## Generic non-foldable QA

| PCS | log₂ N | Schedule | Queries | Commit | Open | Verify | Proof (KiB) | Peak RSS | Paired samples |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gust[QA] | 20 | S0 | 1563 | 0.02 | 0.09 | 8.95 | 557.26 | 0.04 | 3 |
| Gust[QA] | 20 | S2 | 676 | 0.02 | 0.09 | 8.66 | 281.91 | 0.04 | 3 |
| Gust[QA] | 22 | S0 | 2092 | 0.05 | 0.21 | 34.43 | 731.47 | 0.22 | 3 |
| Gust[QA] | 22 | S2 | 714 | 0.06 | 0.24 | 33.92 | 338.28 | 0.22 | 3 |
| Gust[QA] | 24 | S0 | 2090 | 0.23 | 0.69 | 179.39 | 937.84 | 0.92 | 3 |
| Gust[QA] | 24 | S2 | 714 | 0.24 | 0.80 | 179.71 | 393.44 | 0.93 | 3 |
| Gust[QA] | 26 | S0 | 2643 | 1.12 | 2.65 | 814.43 | 1,157.77 | 3.76 | 3 |
| Gust[QA] | 26 | S2 | 770 | 1.12 | 3.07 | 815.17 | 464.96 | 3.76 | 3 |
| Gust[QA] | 28 | S0 | 2683 | 5.02 | 10.75 | 3,512.73 | 1,417.59 | 15.11 | 3 |
| Gust[QA] | 28 | S2 | 812 | 5.04 | 12.70 | 3,502.39 | 543.05 | 15.11 | 3 |
| Gust[QA] | 30 | S0 | -- | -- | -- | -- | -- | -- |  |
| Gust[QA] | 30 | S2 | 889 | 22.99 | 55.44 | 15,448.92 | 640.30 | 60.52 | 0 |

## Single-core verification at \(2^{24}\)

| PCS | Field | Verify (ms) | Timing boundary |
| --- | --- | ---: | --- |
| Gust[RS] | Goldilocks | 2.24 | wire proof with fixed public parameters |
| Gust[HFCRS] | Goldilocks | 1.64 | wire proof with fixed public parameters |
| WHIR | Goldilocks | 1.78 | native transcript verification |
| BaseFold[RS] | Goldilocks | 68.72 | native proof transcript |
| HyperFold[RS] | Goldilocks | 30.31 | decoded evaluation proof |
| Gust[HFC] | M127 | 3.17 | wire proof with fixed public parameters |
| HyperFold[QA] | M127 | 20.10 | decoded evaluation proof |
| BaseFold[QA] | M127 | 41.94 | native proof transcript |
| Brakedown | M127 | 382.31 | native proof transcript |
| Quasar D3 | M127 | 36.95 | native proof transcript |
