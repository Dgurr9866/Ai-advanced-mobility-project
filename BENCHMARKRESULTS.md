# Model Benchmark and Performance Analysis

## Benchmark Objective

The objective of this benchmark is to evaluate the safety, reliability, and efficiency of seven drone flight decision-making models under randomized simulated weather conditions across Florida.

Each model is evaluated against the baseline model to determine whether its decision-making capabilities improve flight safety and overall mission performance.

## Testing Methodology

A total of 1,008 individual flight simulations were attempted across 36 randomized weather batches. Each mission evaluated all seven models using shared origin and destination coordinates and a common simulated weather scenario within the batch.

The final evaluation consists of 840 flight simulations:

- 120 flight simulations per model.
- 30 randomized weather batches.
- 420 flights with pop-up storms enabled.
- 420 flights with pop-up storms disabled.

Both testing conditions include simulated weather. Pop-up storms introduce additional unexpected weather hazards during the simulation to evaluate dynamic decision-making.

## Grading Criteria

Models are evaluated using a weighted scoring system ranging from 0 to 100. Safety is intentionally prioritized over mission completion and operational efficiency.

| Evaluation Metric | Weight |
|:------------------|-------:|
| Crash Avoidance   |    50% |
| Danger Avoidance  |    20% |
| Mission Completion|    15% |
| Battery Efficiency|    10% |
| Flight Duration   |     5% |
| **Total**         | **100%** |

Successful diversions receive full crash-avoidance credit and partial mission completion credit. Crashed drones receive no performance credit for that mission.

## Disclaimer and Limitations

Of the original 1,008 attempted flight simulations, 980 successfully returned model results. Four missions failed to return results for any of the seven models.

To maintain complete batches and an equal distribution of storm-enabled and storm-disabled conditions, three corresponding batch pairs were excluded from the final analysis, resulting in 840 evaluated flights. This exclusion may introduce selection bias.

## Benchmark Results

### Overall Model Leaderboard

| Rank | Model | Score (/100) | Improvement vs. Baseline |
|---:|:---|---:|---:|
| 1 | Safe Fast | 84.11 | +6.45 |
| 2 | Eco Fast | 84.06 | +6.40 |
| 3 | Physics Fallback | 84.05 | +6.38 |
| 3 | Hybrid ML | 84.05 | +6.38 |
| 5 | Safe Eco | 83.92 | +6.26 |
| 6 | RL Q-Learning | 83.85 | +6.19 |
| 7 | Baseline | 77.66 | — |

### Overall Grade Breakdown

| Model | Crash Avoidance (/50) | Danger (/20) | Completion (/15) | Battery (/10) | Duration (/5) | Total (/100) |
|:---|---:|---:|---:|---:|---:|---:|
| Safe Fast | 46.67 | 14.01 | 13.81 | 5.19 | 4.43 | 84.11 |
| Eco Fast | 46.67 | 13.69 | 13.81 | 5.61 | 4.28 | 84.06 |
| Physics Fallback | 46.67 | 13.79 | 13.81 | 5.36 | 4.42 | 84.05 |
| Hybrid ML | 46.67 | 13.79 | 13.81 | 5.36 | 4.42 | 84.05 |
| Safe Eco | 46.67 | 13.56 | 13.72 | 6.34 | 3.64 | 83.92 |
| RL Q-Learning | 46.67 | 13.86 | 13.62 | 5.37 | 4.34 | 83.85 |
| Baseline | 42.92 | 12.69 | 12.88 | 4.99 | 4.19 | 77.66 |

## Performance Without Pop-up Storms

### Model Leaderboard

| Rank | Model | Score (/100) | Improvement vs. Baseline |
|---:|:---|---:|---:|
| 1 | Safe Eco | 88.50 | +1.50 |
| 2 | Eco Fast | 88.27 | +1.27 |
| 3 | Physics Fallback | 88.23 | +1.23 |
| 3 | Hybrid ML | 88.23 | +1.23 |
| 5 | Safe Fast | 88.12 | +1.12 |
| 6 | RL Q-Learning | 87.96 | +0.96 |
| 7 | Baseline | 87.00 | — |

### Grade Breakdown

| Model | Crash Avoidance (/50) | Danger (/20) | Completion (/15) | Battery (/10) | Duration (/5) |
|:---|---:|---:|---:|---:|---:|
| Safe Eco | 48.33 | 15.29 | 14.31 | 6.79 | 3.77 |
| Eco Fast | 48.33 | 15.21 | 14.31 | 6.01 | 4.40 |
| Physics Fallback | 48.33 | 15.27 | 14.31 | 5.68 | 4.64 |
| Hybrid ML | 48.33 | 15.27 | 14.31 | 5.68 | 4.64 |
| Safe Fast | 48.33 | 15.35 | 14.31 | 5.47 | 4.65 |
| RL Q-Learning | 48.33 | 15.28 | 14.12 | 5.67 | 4.55 |
| Baseline | 47.50 | 14.96 | 14.25 | 5.64 | 4.66 |

## Performance With Pop-up Storms

### Model Leaderboard

| Rank | Model | Score (/100) | Improvement vs. Baseline |
|---:|:---|---:|---:|
| 1 | Safe Fast | 80.11 | +11.78 |
| 2 | Physics Fallback | 79.86 | +11.53 |
| 2 | Hybrid ML | 79.86 | +11.53 |
| 4 | Eco Fast | 79.85 | +11.52 |
| 5 | RL Q-Learning | 79.75 | +11.42 |
| 6 | Safe Eco | 79.34 | +11.02 |
| 7 | Baseline | 68.33 | — |

### Grade Breakdown

| Model | Crash Avoidance (/50) | Danger (/20) | Completion (/15) | Battery (/10) | Duration (/5) |
|:---|---:|---:|---:|---:|---:|
| Safe Fast | 45.00 | 12.67 | 13.31 | 4.91 | 4.22 |
| Physics Fallback | 45.00 | 12.31 | 13.31 | 5.04 | 4.20 |
| Hybrid ML | 45.00 | 12.31 | 13.31 | 5.04 | 4.20 |
| Eco Fast | 45.00 | 12.18 | 13.31 | 5.20 | 4.15 |
| RL Q-Learning | 45.00 | 12.44 | 13.12 | 5.06 | 4.12 |
| Safe Eco | 45.00 | 11.84 | 13.12 | 5.88 | 3.50 |
| Baseline | 38.33 | 10.43 | 11.50 | 4.34 | 3.72 |

## Safety Performance

### Successful Safety Outcome Rates

| Model | Storms Disabled | Storms Enabled | Overall |
|:---|---:|---:|---:|
| Safe Fast | 96.67% | 90.00% | 93.33% |
| Eco Fast | 96.67% | 90.00% | 93.33% |
| Physics Fallback | 96.67% | 90.00% | 93.33% |
| Hybrid ML | 96.67% | 90.00% | 93.33% |
| Safe Eco | 96.67% | 90.00% | 93.33% |
| RL Q-Learning | 96.67% | 90.00% | 93.33% |
| Baseline | 95.00% | 76.67% | 85.83% |

### Average Peak Danger

| Model | Storms Disabled | Storms Enabled | Overall |
|:---|---:|---:|---:|
| Eco Fast | 11.27 | 22.00 | 16.68 |
| Safe Fast | 10.66 | 27.64 | 19.22 |
| RL Q-Learning | 11.01 | 28.73 | 19.95 |
| Physics Fallback | 11.03 | 37.14 | 24.20 |
| Hybrid ML | 11.03 | 37.14 | 24.20 |
| Safe Eco | 10.89 | 39.05 | 25.09 |
| Baseline | 11.17 | 48.45 | 29.97 |

Lower values indicate reduced peak danger exposure.
Departure failures without recorded danger telemetry are excluded.

### Arrival Rate by Model

| Model | Storms Disabled | Storms Enabled | Overall |
|:---|---:|---:|---:|
| Safe Fast | 95.00% | 88.33% | 91.67% |
| Eco Fast | 95.00% | 88.33% | 91.67% |
| Physics Fallback | 95.00% | 88.33% | 91.67% |
| Hybrid ML | 95.00% | 88.33% | 91.67% |
| Safe Eco | 95.00% | 86.67% | 90.83% |
| RL Q-Learning | 93.33% | 86.67% | 90.00% |
| Baseline | 95.00% | 76.67% | 85.83% |

### Flight Outcome Breakdown

| Model | Total Flights | Arrived | Diverted | Departure Failures | In-Flight Crashes |
|:---|---:|---:|---:|---:|---:|
| Safe Fast | 120 | 110 | 2 | 3 | 5 |
| Eco Fast | 120 | 110 | 2 | 3 | 5 |
| Physics Fallback | 120 | 110 | 2 | 3 | 5 |
| Hybrid ML | 120 | 110 | 2 | 3 | 5 |
| Safe Eco | 120 | 109 | 3 | 3 | 5 |
| RL Q-Learning | 120 | 108 | 4 | 3 | 5 |
| Baseline | 120 | 103 | 0 | 3 | 14 |

### Operational Efficiency

| Model | Average Arrival Battery | Average Flight Duration (hrs) | Average Reroutes |
|:---|---:|---:|---:|
| Safe Fast | 56.63% | 3.78 | 1.20 |
| Eco Fast | 61.16% | 3.94 | 0.12 |
| Physics Fallback | 58.49% | 3.80 | 0.19 |
| Hybrid ML | 58.49% | 3.80 | 0.19 |
| Safe Eco | 69.75% | 4.54 | 1.52 |
| RL Q-Learning | 59.65% | 3.69 | 0.48 |
| Baseline | 58.13% | 3.73 | 0.00 |

Average arrival battery and flight duration are calculated
using successfully arrived flights only.

## Results Analysis

### Overall Performance

All six alternative models outperformed the baseline across
the 840 evaluated flight simulations.

Safe Fast achieved the highest overall score of 84.11/100,
compared to the baseline score of 77.66/100.

However, only 0.26 points separated the highest and lowest
performing alternative models, making it difficult to
establish a definitively superior strategy.

The most significant performance improvements occurred
when pop-up storms were enabled. Under these conditions,
all six alternative models outperformed the baseline
by more than 11 points.

These results suggest that adaptive flight decision-making
is particularly beneficial when unexpected weather hazards
are introduced.

### Safety and Reliability

All six alternative models achieved an overall crash-avoidance
rate of 93.33%, compared to the baseline rate of 85.83%.

Each alternative model experienced 8 crashes, while the
baseline experienced 17, representing a 52.94% reduction
in total crashes.

Further examination revealed that all seven models crashed
during the same eight mission scenarios:

- 3 departure failures.
- 5 in-flight crashes.
- 6 scenarios with pop-up storms injected.
- All 8 scenarios exceeded operational weather limits.

The baseline crashed during nine additional missions that
all six alternative models successfully completed or diverted from.

When excluding departure failures, the alternative models
experienced a 64.29% reduction in the number of in-flight
crashes compared to the baseline.

The identical crash-avoidance rates among alternative models
may be attributed to shared operational constraints and
particularly severe weather conditions. However, further
testing is required to determine whether these shared
failures could have been avoided.

Despite identical crash rates, the alternative models
demonstrated differences in arrival rates, diversion
frequency, and peak danger exposure.

### Battery and Flight Efficiency
Safe Eco demonstrated the strongest battery conservation,
arriving with an average remaining battery of 69.75%,
compared to 58.13% for the baseline.

Safe Eco also consumed approximately 26.72% less battery
per mile than the baseline. However, its average flight
duration was 4.54 hours, compared to 3.73 hours for
the baseline.

RL Q-Learning achieved the shortest average flight duration
of 3.69 hours while maintaining a higher average arrival
battery than the baseline.

Eco Fast demonstrated a balance between battery conservation
and flight duration, arriving with an average remaining
battery of 61.16% and an average flight duration of 3.94 hours.

These results demonstrate the trade-offs between battery
conservation, flight duration, and mission completion.

Battery and flight duration statistics are calculated using
successfully arrived flights only. Differences in which
missions each model completed may influence these averages.

### Machine Learning Performance

Hybrid ML achieved an overall score of 84.05/100,
outperforming the baseline by 6.38 points.

However, Hybrid ML and Physics Fallback produced identical
recorded performance across all 120 mission scenarios.

This suggests that the machine learning component may not
have produced significantly different decisions from
the physics-based approach under the tested conditions.

Although Hybrid ML demonstrated improved performance
over the baseline, the benchmark does not establish
an independent performance benefit from machine learning.

Further investigation is required to determine the
contribution of the trained model, the frequency of
physics-based fallback decisions, and whether additional
training could improve performance.

### Reinforcement Learning Performance

RL Q-Learning achieved an overall score of 83.85/100,
outperforming the baseline by 6.19 points.

Under storm-enabled conditions, RL Q-Learning outperformed
the baseline by 11.42 points.

RL Q-Learning achieved the same crash-avoidance rate as
the other alternative models but performed more successful
diversions, resulting in a slightly lower arrival rate.

While reinforcement learning demonstrated improvements
over the baseline, it did not outperform the other
alternative decision-making strategies overall.

Additional training, reward function adjustments, and
more diverse training environments may improve its
performance.

## Key Findings

- All six alternative models outperformed the baseline.
- Safe Fast achieved the highest overall weighted score.
- Safe Eco demonstrated the strongest battery conservation.
- RL Q-Learning performed the most successful diversions.
- All alternative models reduced total crashes by 52.94%
  compared to the baseline.
- In-flight crashes decreased by 64.29% across all
  alternative models.
- All seven models crashed during the same eight
  weather-related mission scenarios.
- The greatest performance improvements occurred when
  pop-up storms were enabled.
- Hybrid ML and Physics Fallback produced identical
  recorded performance.
- Only 0.26 points separated the six alternative models
  in the overall leaderboard.
- No individual alternative model demonstrated a
  definitive crash-avoidance advantage over another.
